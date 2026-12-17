"""Côté volontaire : demande une tâche au chef d'orchestre, vérifie le fait avec l'IA locale, renvoie les preuves.
Rien ne part sans invitation : il faut CYCLE_DONNEES\\chef.json ({"adresse", "cle"}), écrit par « chef.py inviter ».
Seuls partent des liens de pages publiques, la phrase qui prouve le fait et une courte note.

  python volontaire.py faire [nombre]   fait jusqu'à [nombre] tâches (1 par défaut), s'arrête si le PC sert à autre chose
  python volontaire.py test             contrôle complet avec un vrai chef local, sans IA ni recherche web"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE / "cycle"), str(RACINE / "app"), str(RACINE / "chef")]
import connaissances as C  # noqa: E402
import qwen_tri  # noqa: E402
import qwen_verif  # noqa: E402


LECTURE_MAX = 4_000_000  # un lot de 500 faits (texte 2 000 + note 600 signes chacun) peut dépasser 1 Mo
ECHEANCE_S = 120         # durée totale d'un échange, pas seulement d'une lecture


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):  # la clé ne doit pas suivre vers une autre adresse
        return None


class Client:
    def __init__(self, adresse, cle):
        u = urlparse(adresse)
        if u.scheme != "https" and not (u.scheme == "http" and maison(u.hostname)):
            raise ValueError("adresse du chef : https obligatoire hors de la maison")
        self.adresse, self.cle = adresse.rstrip("/"), cle
        self.ouvreur = urllib.request.build_opener(SansRedirection)

    def envoyer(self, chemin, **d):
        req = urllib.request.Request(self.adresse + chemin, json.dumps(d).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.cle}"})
        fin, brut = time.monotonic() + ECHEANCE_S, b""
        with self.ouvreur.open(req, timeout=30) as r:
            while len(brut) <= LECTURE_MAX and (bloc := r.read1(65536)):
                brut += bloc
                if time.monotonic() > fin:  # un chef qui goutte-à-goutte ne bloque pas le passage (seuil vérifié à chaque bloc)
                    raise OSError("réponse trop lente")
        if len(brut) > LECTURE_MAX:
            raise OSError("réponse trop grosse")
        return json.loads(brut)


def maison(hote):
    return hote in ("localhost", "127.0.0.1", "::1")  # une IP privée du réseau ne passe pas : le http en clair reste sur ce PC


def verifier(serveur, fait):
    """Réponse à envoyer au chef, ou None si la recherche web est en panne (la tâche est alors rendue)."""
    confs = []  # rempli par chercher_preuves : (lien, niveau, « … Citation : « phrase » »)
    s = qwen_verif.chercher_preuves(serveur, {**fait, "statut": "non_verifie", "preuve": "", "note": ""}, fait, confs)
    if s["note"].startswith("Recherche web impossible"):
        return None
    preuves = [{"url": url, "citation": m[1]} for url, _, note in confs if (m := re.search(r"Citation : « (.*) »$", note, re.S))]
    return {"preuves": preuves[:4], "conflit": s["statut"] == "conflit", "note": s["note"][:600]}


def faire_une(client, serveur):
    """« rien », « rendue », ou la réponse du chef : « recu », « deja_recu », « trop_tard »."""
    t = client.envoyer("/tache")["tache"]
    if not t:
        return "rien"
    reponse = verifier(serveur, t["fait"]) if t.get("genre") == "verifier_fait" else None
    if reponse is None:
        client.envoyer("/rendre", id=t["id"], jeton=t["jeton"])
        return "rendue"
    return client.envoyer("/reponse", id=t["id"], jeton=t["jeton"], **reponse)["resultat"]


def faire(nombre):
    import garde
    invitation = json.loads((C.donnees() / "chef.json").read_text(encoding="utf-8"))
    client = Client(invitation["adresse"], invitation["cle"])
    if raison := garde.raison_pause(C.reglages()):
        print(f"pause : {raison}")
        return "pause"
    if not client.envoyer("/etat")["pour_toi"]:
        print("rien à faire")  # l'IA n'est pas chargée pour rien
        return "rien"
    proc, serveur = qwen_tri.demarrer()
    r = "rien"
    try:
        for _ in range(nombre):
            if raison := garde.raison_pause(C.reglages()):
                print(f"pause : {raison}")
                return "pause"
            r = faire_une(client, serveur)
            print(r, flush=True)
            if r in ("rien", "rendue"):
                return r
        return r
    finally:
        proc.kill()
        proc.wait()


def test():
    import tempfile
    import threading

    import chef as K
    page = "Le port par défaut est 25565 partout, sauf si on le change."
    phrase = "Le port par défaut est 25565 partout"
    for adresse in ("http://exemple.org", "ftp://127.0.0.1", "http://8.8.8.8", "http://172.16." + "0.5", "http://10.0." + "0.2:8080", "http://[fe80::1]"):
        try:
            Client(adresse, "x")
        except ValueError:
            continue
        raise AssertionError(adresse)
    assert maison("localhost") and maison("::1") and not maison("172.16." + "0.5") and not maison("::ffff:10.0." + "0.1") and not maison(None)
    import http.server

    class Gros(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b" " * (LECTURE_MAX + 10))

        def log_message(self, *a):
            pass
    gros = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gros)
    threading.Thread(target=gros.serve_forever, daemon=True).start()
    try:
        Client(f"http://127.0.0.1:{gros.server_address[1]}", "x").envoyer("/x")
        raise AssertionError("réponse trop grosse acceptée")
    except OSError:
        pass
    finally:
        gros.shutdown()
        gros.server_close()
    vrais = C.recherche_web, qwen_verif.qwen_doc.telecharger, qwen_tri.brut
    with tempfile.TemporaryDirectory() as d:
        c = K.Chef(d)
        s = K.serveur(c, port=0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        adresse = f"http://127.0.0.1:{s.server_address[1]}"
        try:
            c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre"}])
            moi = Client(adresse, c.inviter("ana"))

            def code(client, chemin, **x):
                try:
                    client.envoyer(chemin, **x)
                    return 200
                except urllib.error.HTTPError as e:
                    e.close()
                    return e.code
            assert code(Client(adresse, "fausse"), "/tache") == 401 and code(moi, "/rien") == 404
            assert code(moi, "/reponse", id="1", jeton="x", preuves=[]) == 400 and code(moi, "/reponse") == 400
            assert code(moi, "/reponse", id=2**70, jeton="x", preuves=[]) == 400
            assert code(moi, "/reponse", note="x" * 70_000) == 413

            def panne(*a, **k):
                raise OSError("recherche en panne")
            C.recherche_web = panne
            assert moi.envoyer("/etat")["pour_toi"] == 1 and "detail_volontaires" not in moi.envoyer("/etat")
            assert faire_une(moi, "") == "rendue" and c.etat()["taches"]["a_faire"] == 1  # panne web : rien n'est conclu
            C.recherche_web = lambda *a, **k: [{"url": "https://minecraft.wiki/w/Server"}]
            qwen_verif.qwen_doc.telecharger = lambda url: page
            qwen_tri.brut = lambda *a, **k: json.dumps({"verdict": "confirme", "citation": phrase, "raison": "écrit", "elements": []})
            assert faire_une(moi, "") == "recu" and faire_une(moi, "") == "rien"
            assert c.controler_une(lambda url: page)
            assert moi.envoyer("/etat")["pour_toi"] == 0 and faire_une(moi, "") == "rien" and not c.validee()  # jamais ses propres faits
            autre = Client(adresse, c.inviter("bob"))
            assert faire_une(autre, "") == "recu" and c.controler_une(lambda url: page)
            f = c.validee()[0]
            assert f["statut"] == "verifie" and f["preuve"] == "https://minecraft.wiki/w/Server" and phrase in f["note"], f
        finally:
            C.recherche_web, qwen_verif.qwen_doc.telecharger, qwen_tri.brut = vrais
            s.shutdown()
            s.server_close()
            c.db.close()
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    elif sys.argv[1:2] == ["faire"]:
        faire(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    else:
        raise SystemExit(__doc__)
