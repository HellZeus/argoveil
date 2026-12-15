"""Téléchargement des modèles : reprise après coupure, vérification, sans clé ni compte.

telecharger(entree, dossier, avance) : télécharge tous les fichiers d'une entrée de catalogue.json
dans <dossier>/<id du modèle>/ (les noms comme mmproj-F16.gguf existent chez plusieurs modèles).
Chaque fichier est écrit en .part, repris par l'en-tête Range s'il a été coupé, vérifié (taille, puis
sha256 si connu), puis renommé. Un fichier déjà complet et bon n'est pas retéléchargé.
Pour annuler : supprimer le dossier du modèle.
"""
import hashlib
import http.client
import http.server
import os
import shutil
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request

MARGE_OCTETS = 200 * 2**20  # place gardée libre en plus du téléchargement
BLOC = 1024 * 1024
DELAI_RESEAU = 30


class ErreurTelechargement(Exception):
    """Message déjà écrit en français simple, prêt à montrer à la personne."""


def _sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        while bloc := f.read(BLOC):
            h.update(bloc)
    return h.hexdigest()


def _fichier_bon(chemin, f):
    if not os.path.isfile(chemin) or os.path.getsize(chemin) != f["taille"]:
        return False
    return not f.get("sha256") or _sha256(chemin) == f["sha256"]


def _verifier_url(url):
    p = urllib.parse.urlparse(url)
    if p.scheme != "https" and not (p.scheme == "http" and p.hostname in ("127.0.0.1", "localhost")):
        raise ErreurTelechargement("Adresse refusée (il faut une adresse https) : " + url)


def _un_fichier(f, destination, avance_octets):
    """Télécharge un fichier ; avance_octets(n) reçoit les octets reçus."""
    _verifier_url(f["url"])
    part = destination + ".part"
    deja = os.path.getsize(part) if os.path.exists(part) else 0
    if deja > f["taille"]:  # reste d'un autre fichier : on repart de zéro
        os.remove(part)
        deja = 0
    if deja < f["taille"]:
        req = urllib.request.Request(f["url"], headers={"User-Agent": "CycleConnaissances"})
        if deja:
            req.add_header("Range", "bytes=%d-" % deja)
        try:
            with urllib.request.urlopen(req, timeout=DELAI_RESEAU) as r:
                if deja and r.status != 206:
                    deja = 0  # le serveur ne gère pas la reprise : on recommence ce fichier
                    avance_octets(-os.path.getsize(part))
                with open(part, "ab" if deja else "wb") as out:
                    while bloc := r.read(BLOC):
                        out.write(bloc)
                        avance_octets(len(bloc))
        except urllib.error.HTTPError as e:
            if e.code == 416 and deja:  # déjà tout reçu, la vérification dira si c'est bon
                pass
            else:
                raise ErreurTelechargement("Le serveur a refusé le téléchargement de %s (erreur %d). Réessayez plus tard." % (f["nom"], e.code))
        except (urllib.error.URLError, socket.timeout, http.client.HTTPException, ConnectionError, OSError) as e:
            raise ErreurTelechargement("La connexion internet s'est coupée pendant %s (%s). Ce qui est reçu est gardé : relancez, ça reprendra là où ça s'est arrêté." % (f["nom"], getattr(e, "reason", e)))
    if os.path.getsize(part) != f["taille"]:
        raise ErreurTelechargement("Le fichier %s est incomplet (%d sur %d octets). Relancez : ça reprendra." % (f["nom"], os.path.getsize(part), f["taille"]))
    if f.get("sha256") and _sha256(part) != f["sha256"]:
        os.remove(part)  # contenu faux : inutile de le reprendre
        raise ErreurTelechargement("Le fichier %s est abîmé (empreinte sha256 différente). Il a été effacé, relancez pour le retélécharger." % f["nom"])
    os.replace(part, destination)


def telecharger(entree, dossier, avance=lambda fait_octets, total_octets: None):
    """Renvoie le dossier du modèle. Lève ErreurTelechargement avec un message clair."""
    cible = os.path.join(dossier, entree["id"])
    os.makedirs(cible, exist_ok=True)
    fichiers = entree["fichiers"]
    total = sum(f["taille"] for f in fichiers)
    # octets déjà là (complets ou en .part) : seuls les restants demandent de la place
    restant = 0
    for f in fichiers:
        d = os.path.join(cible, f["nom"])
        if os.path.isfile(d) and os.path.getsize(d) == f["taille"]:
            continue
        restant += f["taille"] - (os.path.getsize(d + ".part") if os.path.exists(d + ".part") else 0)
    libre = shutil.disk_usage(cible).free
    if restant + MARGE_OCTETS > libre:
        raise ErreurTelechargement("Pas assez de place sur ce disque : il faut encore %.1f Go et il en reste %.1f Go. Choisissez un autre disque ou libérez de la place."
                                   % ((restant + MARGE_OCTETS) / 2**30, libre / 2**30))
    fait = [0]
    for f in fichiers:
        d = os.path.join(cible, f["nom"])
        if _fichier_bon(d, f):
            fait[0] += f["taille"]
            avance(fait[0], total)
            continue
        base = fait[0]
        part = d + ".part"
        fait[0] = base + (os.path.getsize(part) if os.path.exists(part) else 0)
        avance(fait[0], total)

        def recu(n, f=f):
            fait[0] += n
            avance(fait[0], total)
        try:
            _un_fichier(f, d, recu)
        finally:
            fait[0] = base + f["taille"] if os.path.isfile(d) else fait[0]
    return cible


# ---------------------------------------------------------------- test

def _serveur(donnees, coupure):
    """Petit serveur local avec Range. coupure['octets'] = n : coupe la connexion après n octets, une fois."""
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            debut = 0
            r = self.headers.get("Range")
            if r:
                debut = int(r.split("=")[1].rstrip("-"))
            corps = donnees[debut:]
            self.send_response(206 if r else 200)
            self.send_header("Content-Length", str(len(corps)))
            if r:
                self.send_header("Content-Range", "bytes %d-%d/%d" % (debut, len(donnees) - 1, len(donnees)))
            self.end_headers()
            n = coupure.pop("octets", None)
            if n is not None:
                self.wfile.write(corps[:n])
                self.wfile.flush()
                self.connection.shutdown(socket.SHUT_RDWR)  # coupure simulée
                return
            self.wfile.write(corps)

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def _test():
    donnees = os.urandom(3 * BLOC + 12345)
    sha = hashlib.sha256(donnees).hexdigest()
    coupure = {}
    s = _serveur(donnees, coupure)
    url = "http://127.0.0.1:%d/m.gguf" % s.server_address[1]
    dossier = tempfile.mkdtemp(prefix="essai_tel_")
    try:
        entree = {"id": "essai", "fichiers": [{"url": url, "nom": "m.gguf", "taille": len(donnees), "sha256": sha}]}
        final = os.path.join(dossier, "essai", "m.gguf")
        # 1. coupure à 1,5 Mo puis reprise
        coupure["octets"] = BLOC + BLOC // 2
        try:
            telecharger(entree, dossier)
            raise SystemExit("ECHEC : la coupure n'a pas été vue")
        except ErreurTelechargement as e:
            print("coupure vue :", e)
        part = final + ".part"
        assert 0 < os.path.getsize(part) < len(donnees), "le .part doit rester"
        reçu = os.path.getsize(part)
        suivi = []
        telecharger(entree, dossier, lambda a, b: suivi.append((a, b)))
        assert os.path.getsize(final) == len(donnees) and _sha256(final) == sha and not os.path.exists(part)
        assert suivi[0][0] >= reçu and suivi[-1] == (len(donnees), len(donnees)), suivi[-1]
        print("reprise OK : %d octets déjà reçus, fichier final bon" % reçu)
        # 2. déjà complet : rien à refaire (le serveur est coupé, ça planterait sinon)
        s.shutdown(); s.server_close()
        telecharger(entree, dossier)
        print("fichier complet non retéléchargé : OK")
        # 3. mauvais sha256 refusé
        s2 = _serveur(donnees, {})
        mauvais = {"id": "mauvais", "fichiers": [{"url": "http://127.0.0.1:%d/m" % s2.server_address[1], "nom": "x.gguf",
                                                  "taille": len(donnees), "sha256": "0" * 64}]}
        try:
            telecharger(mauvais, dossier)
            raise SystemExit("ECHEC : mauvais sha256 accepté")
        except ErreurTelechargement as e:
            print("mauvais sha256 refusé :", e)
        assert not os.path.exists(os.path.join(dossier, "mauvais", "x.gguf")) and not os.path.exists(os.path.join(dossier, "mauvais", "x.gguf.part"))
        s2.shutdown()
        # 4. place insuffisante
        gros = {"id": "gros", "fichiers": [{"url": url, "nom": "g.gguf", "taille": 10**15}]}
        try:
            telecharger(gros, dossier)
            raise SystemExit("ECHEC : manque de place non vu")
        except ErreurTelechargement as e:
            print("place insuffisante vue :", e)
        # 5. réseau absent : message clair
        try:
            telecharger({"id": "off", "fichiers": [{"url": url, "nom": "o.gguf", "taille": 10}]}, dossier)
            raise SystemExit("ECHEC : réseau coupé non vu")
        except ErreurTelechargement as e:
            print("réseau absent vu :", e)
        # 6. adresse non https refusée
        try:
            telecharger({"id": "h", "fichiers": [{"url": "http://exemple.invalid/a", "nom": "a", "taille": 1}]}, dossier)
            raise SystemExit("ECHEC : http accepté")
        except ErreurTelechargement as e:
            print("http refusé :", e)
        print("telechargement.py : tests OK")
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        _test()
    else:
        print("Usage : python -I telechargement.py test (le téléchargement se lance depuis le logiciel)")
