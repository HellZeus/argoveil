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
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

MARGE_OCTETS = 200 * 2**20  # place gardée libre en plus du téléchargement
BLOC = 1024 * 1024
DELAI_RESEAU = 30
ADRESSE_MORTE = "Un fichier n'est plus disponible en ligne. Mets Argoveil à jour, ou réessaie plus tard."
DELAIS_REPRISE = (5, 15, 45, 135, 405)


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


class _Redirections(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _verifier_url(newurl)
        suite = super().redirect_request(req, fp, code, msg, headers, newurl)
        if suite is not None:
            suite.method = req.get_method()
        return suite


def _adresse_morte(url):
    ouvrir = urllib.request.build_opener(_Redirections()).open
    entetes = {"User-Agent": "CycleConnaissances"}
    for methode in ("HEAD", "GET"):
        if methode == "GET":
            entetes["Range"] = "bytes=0-0"
        req = urllib.request.Request(url, headers=entetes, method=methode)
        try:
            with ouvrir(req, timeout=4):
                return False
        except urllib.error.HTTPError as e:
            e.close()
            if methode == "HEAD" and e.code in (403, 405, 501):
                continue
            return e.code in (404, 410)
        except (OSError, http.client.HTTPException):
            return False  # la connexion peut revenir au moment du téléchargement


def verifier_adresses(lots):
    """Vérifie tous les fichiers à recevoir, avant le premier téléchargement."""
    urls = set()
    for entree, dossier in lots:
        for f in entree["fichiers"]:
            cible = os.path.join(dossier, entree["id"], f["nom"])
            part = cible + ".part"
            if _fichier_bon(cible, f) or (os.path.isfile(part) and os.path.getsize(part) == f["taille"]):
                continue
            _verifier_url(f["url"])
            urls.add(f["url"])
    if urls:
        with ThreadPoolExecutor(max_workers=4) as pool:
            if any(pool.map(_adresse_morte, urls)):
                raise ErreurTelechargement(ADRESSE_MORTE)


def _faire_valider_par_windows(url):
    """Windows ajoute seul une racine de certificat manquante quand il valide lui-même une adresse ; le Python d'Argoveil ne lit que
    les racines déjà là (vu le 22/12 : nouvelle chaîne Let's Encrypt de GitHub refusée sur un PC). L'empreinte de chaque fichier reste contrôlée."""
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", "Invoke-WebRequest -UseBasicParsing -Method Head -Uri $env:ARGOVEIL_URL | Out-Null"],
                       env={**os.environ, "ARGOVEIL_URL": url}, capture_output=True, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        pass


def _un_fichier(f, destination, avance_octets):
    """Télécharge et vérifie un fichier. Garde sa partie reçue entre les essais."""
    _verifier_url(f["url"])
    part = destination + ".part"
    nom, taille = f["nom"], f["taille"]
    windows_essaye = False
    for delai in (0, *DELAIS_REPRISE):
        # Le rappel vérifie aussi le bouton Arrêter, même sans octet reçu.
        for _ in range(delai * 4):
            avance_octets(0)
            time.sleep(0.25)
        avance_octets(0)
        deja = os.path.getsize(part) if os.path.exists(part) else 0
        if deja > taille:
            os.remove(part)
            avance_octets(-deja)
            deja = 0
        if deja == taille and os.path.isfile(part):
            break
        req = urllib.request.Request(f["url"], headers={"User-Agent": "CycleConnaissances"})
        if deja:
            req.add_header("Range", "bytes=%d-" % deja)
        try:
            # contexte neuf à chaque essai : l'ouvreur commun de Python garde les racines lues au premier appel, pas celle que Windows vient d'ajouter
            with urllib.request.urlopen(req, timeout=DELAI_RESEAU, context=ssl.create_default_context()) as r:
                reprendre = deja and r.status == 206
                if reprendre and not r.headers.get("Content-Range", "").startswith(f"bytes {deja}-"):
                    raise ErreurTelechargement(f"Le serveur a envoyé une mauvaise partie de {nom}.")
                with open(part, "ab" if reprendre else "wb") as out:
                    if deja and not reprendre:
                        avance_octets(-deja)
                    while bloc := r.read1(BLOC):
                        out.write(bloc)
                        avance_octets(len(bloc))
        except urllib.error.HTTPError as e:
            e.close()
            if e.code in (404, 410):
                raise ErreurTelechargement(ADRESSE_MORTE) from None
            probleme = f"Le serveur a refusé le téléchargement de {nom} (erreur {e.code})."
            if not 500 <= e.code < 600:
                raise ErreurTelechargement(probleme) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead) as e:
            raison = getattr(e, "reason", e)
            if isinstance(raison, ssl.SSLCertVerificationError):
                if windows_essaye:
                    raise ErreurTelechargement(f"Le certificat du serveur de {nom} est refusé.") from None
                windows_essaye = True
                _faire_valider_par_windows(f["url"])
            probleme = f"La connexion s'est coupée pendant le téléchargement de {nom}."
        else:
            recu = os.path.getsize(part)
            if recu == taille:
                break
            if recu > taille:
                os.remove(part)
                raise ErreurTelechargement(f"Le fichier {nom} est plus gros que prévu. Il a été effacé.")
            probleme = f"Le fichier {nom} est incomplet ({recu} sur {taille} octets)."
    else:
        raise ErreurTelechargement(probleme + " Ce qui est reçu est gardé. Relance pour reprendre.")
    if f.get("sha256") and _sha256(part) != f["sha256"]:
        os.remove(part)  # contenu faux : inutile de le reprendre
        raise ErreurTelechargement(f"Le fichier {nom} est abîmé (empreinte différente). Il a été effacé. Relance pour le télécharger.")
    os.replace(part, destination)


def telecharger(entree, dossier, avance=lambda fait_octets, total_octets: None, *, verifier=True):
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
        raise ErreurTelechargement("Pas assez de place sur ce disque : il faut encore %.1f Go et il en reste %.1f Go. Choisis un autre disque ou libère de la place."
                                   % ((restant + MARGE_OCTETS) / 2**30, libre / 2**30))
    if verifier:
        verifier_adresses([(entree, dossier)])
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

        def do_HEAD(self):
            self.send_response(405 if self.path == "/absent" else 200)
            self.end_headers()

        def do_GET(self):
            if self.path == "/absent":
                self.send_error(404 if self.headers.get("Range") == "bytes=0-0" else 400)
                return
            debut = 0
            r = self.headers.get("Range")
            if r:
                debut = int(r.split("=")[1].rstrip("-"))
                coupure["reprise"] = debut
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
    global DELAIS_REPRISE
    donnees = os.urandom(3 * BLOC + 12345)
    sha = hashlib.sha256(donnees).hexdigest()
    coupure = {}
    s = _serveur(donnees, coupure)
    url = "http://127.0.0.1:%d/m.gguf" % s.server_address[1]
    dossier = tempfile.mkdtemp(prefix="essai_tel_")
    delais, DELAIS_REPRISE = DELAIS_REPRISE, (0,) * len(DELAIS_REPRISE)
    try:
        entree = {"id": "essai", "fichiers": [{"url": url, "nom": "m.gguf", "taille": len(donnees), "sha256": sha}]}
        final = os.path.join(dossier, "essai", "m.gguf")
        absent = {**entree["fichiers"][0], "nom": "absent.gguf", "url": url.rsplit("/", 1)[0] + "/absent"}
        try:
            telecharger({**entree, "fichiers": entree["fichiers"] + [absent]}, dossier)
            raise AssertionError("l'adresse absente est passée")
        except ErreurTelechargement as e:
            assert str(e) == ADRESSE_MORTE and not os.listdir(os.path.dirname(final))
        # 1. coupure à 1,5 Mo puis reprise automatique
        coupure["octets"] = BLOC + BLOC // 2
        suivi = []
        telecharger(entree, dossier, lambda a, b: suivi.append((a, b)))
        assert os.path.getsize(final) == len(donnees) and _sha256(final) == sha and not os.path.exists(final + ".part")
        assert coupure["reprise"] == BLOC + BLOC // 2 and suivi[-1] == (len(donnees), len(donnees)), suivi
        print("reprise automatique : OK")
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
        # 7. certificat refusé : Windows est sollicité une fois, puis un nouvel essai ; refusé encore = message clair
        global _faire_valider_par_windows
        vrai_ouvrir, vrai_windows, appels = urllib.request.urlopen, _faire_valider_par_windows, []
        refus = urllib.error.URLError(ssl.SSLCertVerificationError("racine absente"))
        s3 = _serveur(donnees, {}); url3 = "http://127.0.0.1:%d/c.gguf" % s3.server_address[1]
        try:
            _faire_valider_par_windows = appels.append
            contextes = []
            urllib.request.urlopen = lambda *a, **k: contextes.append(k.get("context")) or ((_ for _ in ()).throw(refus) if len(appels) == 0 else vrai_ouvrir(*a, **k))
            telecharger({"id": "cert", "fichiers": [{"url": url3, "nom": "c.gguf", "taille": len(donnees), "sha256": sha}]}, dossier)
            assert appels == [url3] and _sha256(os.path.join(dossier, "cert", "c.gguf")) == sha
            assert len(contextes) >= 2 and all(isinstance(c, ssl.SSLContext) for c in contextes) and contextes[0] is not contextes[1]  # racines relues au nouvel essai
            urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(refus)
            try:
                telecharger({"id": "cert2", "fichiers": [{"url": url3, "nom": "c.gguf", "taille": 10}]}, dossier)
                raise SystemExit("ECHEC : certificat refusé non vu")
            except ErreurTelechargement as e:
                assert "certificat" in str(e) and appels == [url3, url3], (e, appels)
            print("certificat refusé : Windows sollicité une fois puis nouvel essai : OK")
        finally:
            urllib.request.urlopen, _faire_valider_par_windows = vrai_ouvrir, vrai_windows
            s3.shutdown()
        print("telechargement.py : tests OK")
    finally:
        DELAIS_REPRISE = delais
        shutil.rmtree(dossier, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        _test()
    else:
        print("Usage : python -I telechargement.py test (le téléchargement se lance depuis le logiciel)")
