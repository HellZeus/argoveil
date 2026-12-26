"""Mise à jour : regarde à chaque ouverture de la fenêtre, et toutes les 6 heures, la dernière version publiée sur GitHub, la télécharge et la contrôle toute seule,
puis prévient par une notification Windows. Rien n'est installé sans le clic de la personne, sauf si elle a coché « maj_auto » : Argoveil regarde
alors avant chaque nouvelle tâche, et installe la nouvelle version avant de la prendre. L'installation
se fait sans fenêtre et Argoveil se rouvre tout seul, avec les mêmes données. version.json : « depot » vide = pas encore de version publique, aucune demande ne part.
Test : python -I maj.py test"""
import hashlib
import html
import json
import os
import base64
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ICI = Path(__file__).resolve().parent
API, SITE = "https://api.github.com", "https://github.com"
ATTENTE = 6 * 3600
ENTRE_DEUX = 600  # 10 minutes au moins entre deux demandes, même si la fenêtre est rouverte sans arrêt
_reveil, _dernier = threading.Event(), {"essai": -ENTRE_DEUX}
MAXI = 4 * 1024 ** 3  # shortcut: installateur de 4 Go au plus, à revoir si les modèles y entrent un jour
ETAT = {"version": "", "nouvelle": None, "texte": "", "pourcent": None, "fichier": None, "code": "", "installe": False}
DETACHE = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)  # pas DETACHED_PROCESS : PowerShell ne démarre plus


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


def derniere(depot):
    """Numéro de la dernière version, lu dans l'adresse où GitHub renvoie « latest » : sans la limite de 60 demandes par heure de son API."""
    with urllib.request.urlopen(urllib.request.Request(f"{SITE}/{depot}/releases/latest", headers={"User-Agent": "Argoveil"}, method="HEAD"), timeout=5) as r:
        return r.geturl().rsplit("/", 1)[-1]


def avant_tache(dossier):
    """Case « maj_auto », juste avant une nouvelle tâche : s'il y a une version plus récente, la télécharge, la contrôle et l'installe. Vrai si l'installation
    est lancée. Sinon (rien de neuf, pas d'internet, fichier abîmé) la tâche part. Une version n'est essayée seule qu'une fois : ratée, elle attend le clic."""
    v, essai = ici(), Path(dossier) / "essai_auto.txt"
    if ETAT["installe"]:
        return True
    if not v.get("depot") or ETAT["pourcent"] is not None:
        return False
    try:
        tag = derniere(v["depot"])
        if rang(tag) <= rang(v["version"]) or essai.is_file() and essai.read_text(encoding="utf-8") == tag:
            return False
        if time.monotonic() - _dernier.get("rate", -ENTRE_DEUX) < ENTRE_DEUX:  # fichier abîmé ou coupé : pas retéléchargé sans arrêt
            return False
        n = regarder(v["depot"], v["version"])
        if not n:
            return False
        ETAT.update(nouvelle=n, fichier=None, texte="", pourcent=0)
        _dernier["rate"] = time.monotonic()
        ETAT["fichier"] = str(telecharger(n, dossier))
        essai.write_text(tag, encoding="utf-8")
    except (OSError, ValueError):
        return False
    finally:
        ETAT["pourcent"] = None
    return agir("installer", dossier)


def ps(texte):
    """Texte entre apostrophes pour PowerShell."""
    return "'" + str(texte).replace("'", "''") + "'"


def lancer_ps(script):
    """PowerShell caché et détaché : il survit à la fermeture d'Argoveil. -EncodedCommand : aucun souci d'accents ni de guillemets."""
    commande = ["powershell.exe", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand",
                base64.b64encode(script.encode("utf-16-le")).decode()]
    try:
        subprocess.Popen(commande, creationflags=DETACHE | 0x01000000, close_fds=True)  # 0x01000000 : sortir du groupe de la tâche planifiée
    except OSError:
        subprocess.Popen(commande, creationflags=DETACHE, close_fds=True)


def script_installation(fichier, app, python, args):
    """Installe sans fenêtre dans le même dossier, puis relance Argoveil avec les mêmes données (fenêtre ouverte)."""
    relance = " ".join(f'"{a}"' for a in ["-X", "utf8", str(Path(app) / "app" / "serveur.py"), *args])
    return (f"Start-Sleep -Seconds 3\n"
            f"Start-Process -Wait -FilePath {ps(fichier)} -ArgumentList {ps(f'/SILENT /SUPPRESSMSGBOXES /NORESTART /DIR="{app}"')}\n"
            f"Start-Process -FilePath {ps(python)} -ArgumentList {ps(relance)} -WorkingDirectory {ps(app)}\n")


def toast(titre, texte, lien="", bouton=""):
    """Notification Windows ; un clic ouvre « lien ». Sans effet si Windows la refuse."""
    x = lambda t: html.escape(str(t), quote=True)  # noqa: E731
    xml = (f'<toast launch="{x(lien)}" activationType="protocol">' if lien else "<toast>") + (
        f'<visual><binding template="ToastGeneric"><text>{x(titre)}</text><text>{x(texte)}</text></binding></visual>'
        + (f'<actions><action content="{x(bouton)}" activationType="protocol" arguments="{x(lien)}"/></actions>' if bouton else "") + "</toast>")
    lancer_ps("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null\n"
              "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null\n"
              f"$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml({ps(xml)})\n"
              "$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'\n"
              "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show([Windows.UI.Notifications.ToastNotification]::new($x))\n")


def notifier(version, lien, langue="fr"):
    """Nouvelle version prête ; un clic l'installe puis relance Argoveil."""
    if langue == "en":
        return toast(f"Argoveil {version} is ready", "Click to install it: Argoveil closes and reopens by itself.", lien, "Install now")
    toast(f"Argoveil {version} est prêt", "Clique pour l'installer : Argoveil se ferme et se rouvre tout seul.", lien, "Installer maintenant")


def fenetre_ouverte():
    """Argoveil continue en fond quand sa fenêtre est fermée : rouvrir l'icône ne le redémarre pas. On regarde donc aussi à chaque ouverture."""
    if time.monotonic() - _dernier["essai"] > ENTRE_DEUX:
        _reveil.set()


def un_tour(oui, dossier=None):
    """Une demande. Une version plus récente que celle déjà téléchargée la remplace. Renvoie l'attente avant la suivante."""
    v = ici()
    if not (v.get("depot") and oui()) or ETAT["pourcent"] is not None or ETAT["installe"]:
        return ATTENTE
    _dernier["essai"] = time.monotonic()
    try:
        n = regarder(v["depot"], v["version"])
    except (OSError, ValueError):
        return ENTRE_DEUX  # pas d'internet, ou rien de publié : on réessaie bientôt
    if n and n["version"] != (ETAT["nouvelle"] or {}).get("version"):
        ETAT.update(nouvelle=n, fichier=None, texte="")
    if ETAT["nouvelle"] and not ETAT["fichier"] and dossier is not None:
        ETAT["pourcent"] = 0
        fil(dossier)
    return ATTENTE


def a_regarder(version):
    """La base commune annonce une version plus récente que celle d'ici et que celle déjà trouvée : ne pas attendre les 6 heures (une demande toutes les 10 minutes au plus)."""
    connue = (ETAT["nouvelle"] or ici())["version"]
    return rang(version) > rang(connue) and time.monotonic() - _dernier["essai"] > ENTRE_DEUX


def veiller(oui, dossier=None, port=None, annonce=lambda: "", langue=lambda: "fr"):
    """Tourne en fond : une demande au démarrage, à l'ouverture de la fenêtre, puis toutes les 6 heures, ou dès que la base commune
    annonce une version (« annonce() », lue chaque minute). « oui() » dit si la personne accepte
    encore cet avis. Une version trouvée est téléchargée et contrôlée tout de suite, puis annoncée par une notification (une fois par version)."""
    annoncee = ""
    while True:
        _reveil.clear()
        attente = un_tour(oui, dossier)
        n = ETAT["nouvelle"]
        if n and ETAT["fichier"] and port and annoncee != n["version"]:
            annoncee = n["version"]
            ETAT["code"] = ETAT["code"] or secrets.token_hex(16)
            notifier(n["version"], f"http://127.0.0.1:{port}/maj/installer?code={ETAT['code']}", langue())
        fin = time.monotonic() + attente
        while not _reveil.wait(min(60, max(0, fin - time.monotonic()))) and time.monotonic() < fin and not a_regarder(annonce()):
            pass


def fil(dossier):
    try:
        ETAT.update(fichier=str(telecharger(ETAT["nouvelle"], dossier)), texte="", pourcent=None)
    except (OSError, ValueError) as e:
        ETAT.update(texte=f"La mise à jour n'a pas pu être téléchargée : {e}.", pourcent=None)


def agir(action, dossier):
    if action == "telecharger" and ETAT["nouvelle"] and ETAT["pourcent"] is None and not ETAT["fichier"]:
        ETAT.update(pourcent=0, texte="")
        threading.Thread(target=fil, args=(dossier,), daemon=True).start()
    elif action == "installer" and ETAT["fichier"] and not ETAT["installe"]:
        app = ICI.parent
        args = [a for a in sys.argv[1:] if a != "--discret"]  # mêmes données qu'avant ; la fenêtre se rouvre
        lancer_ps(script_installation(ETAT["fichier"], app, sys.executable, args))
        ETAT["installe"] = True
        return True
    return False


def code_valide(code):
    """Code à usage unique du lien de la notification (sans lui, une page web ne peut pas lancer l'installation)."""
    import hmac
    return bool(ETAT["code"]) and isinstance(code, str) and hmac.compare_digest(code.encode(), ETAT["code"].encode())


def public():
    n = ETAT["nouvelle"]
    return {"version": ici()["version"], "nouvelle": n and {k: n[k] for k in ("version", "notes", "taille")}, "texte": ETAT["texte"], "pourcent": ETAT["pourcent"],
            "prete": bool(ETAT["fichier"]), "installe": ETAT["installe"]}


def test():
    import tempfile
    from unittest.mock import patch
    from http.server import BaseHTTPRequestHandler, HTTPServer
    global API, SITE
    assert rang("v0.10.0") > rang("0.9.9") and rang("1.0.0") == rang("1") and rang("2.0-beta") == () and rang("0.1") > rang("0")
    contenu, rep = b"installateur" * 1000, {}

    class Faux(BaseHTTPRequestHandler):
        def do_HEAD(self):  # comme GitHub : « latest » renvoie vers l'adresse de la dernière version
            renvoi = self.path.endswith("/latest") and rep
            self.send_response(302 if renvoi else 200 if rep else 404)
            if renvoi:
                self.send_header("Location", f"/a/b/releases/tag/{rep['tag_name']}")
            self.end_headers()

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
        # une version encore plus récente remplace celle qui attendait ; rouvrir la fenêtre réveille la veille, mais pas deux fois de suite
        rep.update(tag_name="v0.3", assets=[{**fichier, "name": "Argoveil3.exe", "browser_download_url": fichier["browser_download_url"].replace("v0.2", "v0.3")}])
        with patch.dict(globals(), ici=lambda: {"version": "0.1", "depot": "a/b"}):
            assert un_tour(lambda: False, d) == ATTENTE and ETAT["nouvelle"]["version"] == "0.2"
            fenetre_ouverte()
            assert _reveil.is_set()
            _reveil.clear()
            assert un_tour(lambda: True, d) == ATTENTE and ETAT["nouvelle"]["version"] == "0.3" and ETAT["fichier"].endswith("Argoveil3.exe"), ETAT
            fenetre_ouverte()
            assert not _reveil.is_set()
            # la base commune annonce une version : on regarde, sauf si elle est déjà trouvée, plus vieille, illisible, ou si on vient de demander
            assert not a_regarder("0.4")
            with patch.dict(_dernier, essai=-ENTRE_DEUX - 1):
                assert a_regarder("0.4") and not any(a_regarder(x) for x in ("0.3", "0.2", "", None, "https://x.example"))
                tours = []

                def tour(*a):  # 1er tour : rien de neuf ; l'annonce déclenche le 2e bien avant les 6 heures
                    tours.append(1)
                    if len(tours) == 2:
                        raise StopIteration
                    return ATTENTE
                with patch.dict(globals(), un_tour=tour), patch.object(_reveil, "wait", lambda s: False):
                    try:
                        veiller(lambda: True, annonce=lambda: "0.4")
                    except StopIteration:
                        pass
                assert len(tours) == 2
            rep.clear()  # panne : la version prête est gardée, nouvel essai bientôt
            assert un_tour(lambda: True, d) == ENTRE_DEUX and public()["prete"]
    s_ = script_installation(r"C:\x\Argoveil-0.2.exe", r"D:\Mon Argo'veil", r"D:\Mon Argo'veil\python\pythonw.exe", [r"E:\données"])
    assert "-FilePath 'C:\\x\\Argoveil-0.2.exe'" in s_ and "/DIR=\"D:\\Mon Argo''veil\"" in s_, s_
    assert "'\"-X\" \"utf8\" \"D:\\Mon Argo''veil\\app\\serveur.py\" \"E:\\données\"'" in s_, s_
    ETAT["code"] = "abc"
    assert code_valide("abc") and not code_valide("abd") and not code_valide(None)
    # sans clic, avant une tâche : rien de neuf, panne ou fichier changé = la tâche part ; version neuve = installée, une seule fois
    with tempfile.TemporaryDirectory() as d, patch.dict(globals(), ici=lambda: {"version": "0.1", "depot": "a/b"}), patch(f"{__name__}.lancer_ps") as lance:
        d = Path(d)
        ETAT.update(nouvelle=None, fichier=None, installe=False, pourcent=None)
        rep.clear()
        assert not avant_tache(d)
        rep.update(tag_name="v0.1", assets=[fichier])
        assert not avant_tache(d) and ETAT["nouvelle"] is None
        rep.update(tag_name="v0.2", assets=[{**fichier, "digest": "sha256:" + "0" * 64}])
        assert not avant_tache(d) and not lance.called and ETAT["pourcent"] is None
        rep.update(assets=[fichier])
        assert not avant_tache(d)  # raté à l'instant : pas retéléchargé tout de suite
        _dernier["rate"] = -ENTRE_DEUX
        assert avant_tache(d) and lance.call_count == 1 and avant_tache(d) and lance.call_count == 1
        ETAT.update(installe=False)  # Argoveil rouvert dans l'ancienne version : l'installation a raté, il n'insiste pas
        assert not avant_tache(d) and lance.call_count == 1
    s.shutdown()
    print("test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
