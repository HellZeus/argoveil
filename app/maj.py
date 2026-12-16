"""Avis de mise à jour : regarde une fois par jour la dernière version publiée sur GitHub, la télécharge si la personne clique.
Rien n'est installé sans son clic. version.json : « depot » vide = pas encore de version publique, aucune demande ne part.
Test : python -I maj.py test"""
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ICI = Path(__file__).resolve().parent
API, SITE = "https://api.github.com", "https://github.com"
ATTENTE = 86400
MAXI = 4 * 1024 ** 3  # shortcut: installateur de 4 Go au plus, à revoir si les modèles y entrent un jour
ETAT = {"version": "", "nouvelle": None, "texte": "", "pourcent": None, "fichier": None}


def ici():
    try:
        return json.loads((ICI / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": "0", "depot": ""}


def rang(v):
    """« v0.10.1 » → (0, 10, 1) ; une version d'essai (« 1.0-beta ») ou illisible ne passe jamais devant."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", str(v).strip())
    if not m:
        return ()
    r = [int(x) for x in m[1].split(".")]
    while r and not r[-1]:
        r.pop()
    return (0, *r)


def demander(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Argoveil", "Accept": "application/vnd.github+json"}), timeout=20)


def regarder(depot, version):
    """Renvoie {version, notes, nom, url, empreinte, taille} si une version plus récente et complète est publiée, sinon None."""
    with demander(f"{API}/repos/{depot}/releases/latest") as r:
        d = json.loads(r.read(2_000_000))
    if not rang(d.get("tag_name")) or rang(d["tag_name"]) <= rang(version):
        return None
    for a in d.get("assets") or []:
        e = re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
        if re.fullmatch(r"[\w.-]+\.exe", a.get("name") or "") and e and str(a.get("browser_download_url")).startswith(f"{SITE}/{depot}/releases/download/"):
            return {"version": str(d["tag_name"]).lstrip("v"), "notes": str(d.get("body") or "")[:1500], "nom": a["name"],
                    "url": a["browser_download_url"], "empreinte": e[1], "taille": int(a.get("size") or 0)}
    return None  # pas de fichier sûr à proposer : on n'annonce rien


def telecharger(n, dossier):
    """Télécharge, puis compare à l'empreinte donnée par GitHub : un fichier abîmé ou changé est jeté."""
    dossier.mkdir(parents=True, exist_ok=True)
    partiel, h, fait = dossier / (n["nom"] + ".part"), hashlib.sha256(), 0
    try:
        with demander(n["url"]) as r, partiel.open("wb") as f:
            while bloc := r.read(1 << 20):
                fait += len(bloc)
                if fait > MAXI:
                    raise ValueError("fichier trop gros")
                f.write(bloc)
                h.update(bloc)
                ETAT["pourcent"] = min(99, int(100 * fait / (n["taille"] or fait)))
        if h.hexdigest() != n["empreinte"]:
            raise ValueError("le fichier reçu n'est pas celui qui a été publié")
        os.replace(partiel, dossier / n["nom"])
        return dossier / n["nom"]
    finally:
        partiel.unlink(missing_ok=True)


def veiller(oui):
    """Tourne en fond : une demande au démarrage, puis une par jour. « oui() » dit si la personne accepte encore cet avis."""
    while True:
        v = ici()
        if v.get("depot") and oui() and not ETAT["fichier"]:
            try:
                ETAT["nouvelle"] = regarder(v["depot"], v["version"])
            except (OSError, ValueError):
                pass  # pas d'internet, ou rien de publié : on réessaie demain
        time.sleep(ATTENTE)


def fil(dossier):
    try:
        ETAT.update(fichier=str(telecharger(ETAT["nouvelle"], dossier)), texte="", pourcent=None)
    except (OSError, ValueError) as e:
        ETAT.update(texte=f"La mise à jour n'a pas pu être téléchargée : {e}.", pourcent=None)


def agir(action, dossier):
    if action == "telecharger" and ETAT["nouvelle"] and ETAT["pourcent"] is None and not ETAT["fichier"]:
        ETAT.update(pourcent=0, texte="")
        threading.Thread(target=fil, args=(dossier,), daemon=True).start()
    elif action == "installer" and ETAT["fichier"]:
        os.startfile(ETAT["fichier"])


def public():
    n = ETAT["nouvelle"]
    return {"version": ici()["version"], "nouvelle": n and {k: n[k] for k in ("version", "notes", "taille")}, "texte": ETAT["texte"], "pourcent": ETAT["pourcent"], "prete": bool(ETAT["fichier"])}


def test():
    import tempfile
    from http.server import BaseHTTPRequestHandler, HTTPServer
    global API, SITE
    assert rang("v0.10.0") > rang("0.9.9") and rang("1.0.0") == rang("1") and rang("2.0-beta") == () and rang("0.1") > rang("0")
    contenu, rep = b"installateur" * 1000, {}

    class Faux(BaseHTTPRequestHandler):
        def do_GET(self):
            corps = json.dumps(rep).encode() if "/releases/latest" in self.path else contenu
            self.send_response(200 if rep else 404)
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *a):
            pass
    s = HTTPServer(("127.0.0.1", 0), Faux)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    API = SITE = f"http://127.0.0.1:{s.server_port}"
    try:
        regarder("a/b", "0.1")
        raise AssertionError("404 attendu")
    except urllib.error.HTTPError:
        pass
    fichier = {"name": "Argoveil.exe", "digest": "sha256:" + hashlib.sha256(contenu).hexdigest(), "size": len(contenu), "browser_download_url": f"{SITE}/a/b/releases/download/v0.2/Argoveil.exe"}
    rep.update(tag_name="v0.2", body="Nouveau", assets=[fichier])
    n = regarder("a/b", "0.1")
    assert n["version"] == "0.2" and regarder("a/b", "0.2") is None and regarder("a/b", "0.3") is None
    for faux in ({"digest": None}, {"name": "../x.exe"}, {"browser_download_url": "https://ailleurs.example/x.exe"}):
        rep["assets"] = [{**fichier, **faux}]
        assert regarder("a/b", "0.1") is None, faux
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        assert telecharger(n, d).read_bytes() == contenu
        (d / "Argoveil.exe").unlink()
        try:
            telecharger({**n, "empreinte": "0" * 64}, d)
            raise AssertionError("empreinte fausse acceptée")
        except ValueError:
            assert not list(d.iterdir())
        # du clic à « prête »
        ETAT.update(nouvelle=n, pourcent=None, fichier=None)
        agir("telecharger", d)
        for _ in range(50):
            if ETAT["fichier"]:
                break
            time.sleep(.1)
        assert public()["prete"] and "url" not in public()["nouvelle"]
    s.shutdown()
    print("test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
