"""Vérificateur automatique du serveur : un volontaire Argoveil sans carte graphique ni écran.
Lancé par argoveil-verif.timer : demande des tâches au chef local, charge le petit modèle seulement s'il y a du travail,
enchaîne les tâches (VERIF_TACHES ou VERIF_MINUTES au plus, puis rechargement aussitôt) et libère la mémoire quand il n'y a plus rien à faire.

  python3 -I verif_vps.py              un passage
  python3 -I verif_vps.py test         contrôle sans modèle ni réseau"""
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ICI = Path(__file__).resolve().parent
CODE = Path(os.environ.get("ARGOVEIL_CODE", "/opt/argoveil/code"))
sys.path[:0] = [str(CODE / "cycle"), str(CODE / "app"), str(CODE / "chef")]
LLAMA = ICI / "llama" / "llama-server"
MODELE = ICI / "modele" / "Qwen3-4B-Q4_K_M.gguf"
MODELE_SENS = ICI / "modele" / "Qwen3-Embedding-0.6B-Q8_0.gguf"  # recherche par le sens : choisit les passages utiles de chaque page
FILS = int(os.environ.get("VERIF_FILS", "1"))  # 1 cœur sur 4 : le chef et le site gardent les autres
TACHES = int(os.environ.get("VERIF_TACHES", "20"))
MINUTES = int(os.environ.get("VERIF_MINUTES", "50"))
PORT = int(os.environ.get("VERIF_PORT", "18090"))  # moteur du modèle ; celui du sens est PORT + 1. Ports fixes : le service systemd n'a le droit de se lier qu'à eux (SocketBindAllow)


def cle_fichier():
    """Clé API aléatoire dans un fichier 0600 du dossier d'état du vérificateur (jamais sur la ligne de commande) ; (clé, fichier).
    Le compte du site (autre compte, même machine) ne peut ni lire ce fichier ni donner du travail au moteur sans la clé."""
    dossier = Path(os.environ.get("CYCLE_DONNEES") or ICI)
    cle, fichier = secrets.token_urlsafe(32), dossier / f"moteur_{secrets.token_hex(6)}.cle"
    fd = os.open(fichier, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)  # créé en 0600 : jamais lisible un instant par un autre compte
    with os.fdopen(fd, "w", encoding="ascii") as f:
        f.write(cle + "\n")
    return cle, fichier


def demarrer(sens=False):
    """llama-server sur le processeur, port libre de cette machine, avec sa clé API (--api-key-file) ; (processus, url).
    Le fichier de la clé est effacé dès que le moteur est prêt (il l'a lue au démarrage ; la clé reste active). Tous nos appels portent « Authorization: Bearer »."""
    import sens as moteur  # sens.CLES[url] : la clé que sens.requete() joint à chaque appel vers ce moteur
    port = PORT + (1 if sens else 0)
    try:
        socket.create_connection(("127.0.0.1", port), timeout=1).close()
        raise RuntimeError(f"le port {port} est déjà pris par un autre programme : le moteur n'est pas lancé")  # jamais envoyer la clé à quelqu'un d'autre
    except OSError:
        pass  # personne n'écoute : le port est libre
    nom = (MODELE_SENS if sens else MODELE).stem  # nom que le moteur donne à son modèle (--alias) : on le vérifie avant de s'en servir
    options = (["-m", str(MODELE_SENS), "--embedding", "--pooling", "last", "-c", "2048", "-b", "1024", "-ub", "1024"] if sens
               else ["-m", str(MODELE), "-c", "6144", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--reasoning", "off", "--jinja"])
    # --cache-ram 0 : sinon llama.cpp garde jusqu'à 8 Go d'anciennes demandes en mémoire (mesuré : 4 Go pris au 1er essai)
    cle, fichier_cle = cle_fichier()
    url = f"http://127.0.0.1:{port}"
    try:
        proc = subprocess.Popen([str(LLAMA), *options, "--cache-ram", "0", "--api-key-file", str(fichier_cle), "--alias", nom, "--host", "127.0.0.1", "--port", str(port),
                                 "-t", str(FILS), "-np", "1", "-lv", "0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        moteur.CLES[url] = cle
        debut = time.time()
        while time.time() - debut < 600:
            if proc.poll() is not None:
                raise RuntimeError("le modèle s'est arrêté au chargement")
            try:
                with urllib.request.urlopen(moteur.requete(url, "/health"), timeout=2):
                    pass
            except OSError:
                time.sleep(2)
                continue
            try:  # prêt : est-ce bien NOTRE moteur (même clé, même modèle) et pas un faux service sur ce port ?
                with urllib.request.urlopen(moteur.requete(url, "/v1/models"), timeout=5) as r:
                    noms = [m.get("id") for m in json.loads(r.read(100_000)).get("data", []) if isinstance(m, dict)]
            except (OSError, ValueError, AttributeError) as e:
                proc.kill()
                raise RuntimeError("le moteur ne répond pas comme prévu (/v1/models)") from e
            if nom not in noms:
                proc.kill()
                raise RuntimeError(f"ce n'est pas le bon moteur sur le port {port} (modèle attendu : {nom})")
            return proc, url
        proc.kill()
        raise TimeoutError("modèle trop long à charger")
    finally:
        fichier_cle.unlink(missing_ok=True)  # prêt, en panne ou trop long : la clé ne reste pas sur le disque


def travail_possible(client):
    """Vrai s'il y a quelque chose à faire. « /etat » à zéro ne suffit pas : on tente aussi « /tache » (un prêt de membre repris par la confiance, une tâche qui vient de redevenir libre) ;
    la tâche prêtée reste au vérificateur, qui la retrouve au passage suivant de la boucle."""
    return bool(client.envoyer("/etat")["pour_toi"] or client.envoyer("/tache")["tache"])


def passage():
    import volontaire as V
    invitation = json.loads((Path(os.environ["CYCLE_DONNEES"]) / "chef.json").read_text(encoding="utf-8"))
    client = V.Client(invitation["adresse"], invitation["cle"], profil="potato")  # pas de carte graphique : que du texte
    if not travail_possible(client):
        print("rien à faire")  # le modèle n'est pas chargé pour rien
        return "rien"
    import sens
    debut = time.time()
    proc, url = demarrer()
    proc_sens = None
    if MODELE_SENS.is_file():
        proc_sens, url_sens = demarrer(sens=True)  # sa clé est déjà dans sens.CLES : sens.serveur() et sens.requete() la joignent
        sens._etat.update(essai=True, url=url_sens, proc=None)  # sens.serveur() le rend au lieu de chercher une carte graphique
    print(f"modèles chargés en {time.time() - debut:.0f} s (sens : {'oui' if proc_sens else 'non'})", flush=True)
    r, n = "rien", 0
    try:
        while n < TACHES and time.time() - debut < MINUTES * 60:
            t0 = time.time()
            r = V.faire_une(client, url)
            n += 1
            print(f"{r} ({time.time() - t0:.0f} s)", flush=True)
            if r in ("rien", "rendue"):
                break
    finally:
        for p in (proc, proc_sens):
            if p:
                p.kill()
                p.wait()
    print(f"{n} tâche(s) en {(time.time() - debut) / 60:.1f} min")
    return r


def test():
    assert FILS >= 1 and TACHES >= 1 and MINUTES >= 1
    assert LLAMA.name == "llama-server" and MODELE.suffix == ".gguf" == MODELE_SENS.suffix
    import sens
    sens._etat.update(essai=True, url="http://127.0.0.1:1", proc=None)
    assert sens.serveur() == "http://127.0.0.1:1"  # la recherche par le sens passe bien par notre modèle
    import volontaire as V  # le code d'Argoveil se charge bien sous Linux
    assert callable(V.faire_une)
    # clé API des moteurs : fichier 0600 donné à --api-key-file (jamais sur la ligne de commande), effacé une fois le moteur prêt, jointe à chaque appel (santé comprise)
    import tempfile
    from unittest import mock
    vus = {}

    class Faux:
        def __init__(self, cmd, **k):
            f = Path(cmd[cmd.index("--api-key-file") + 1])
            vus.update(cmd=cmd, fichier=f, cle=f.read_text(encoding="ascii").strip(), mode=f.stat().st_mode & 0o777)

        def poll(self):
            return None
    appels, modeles = [], {}

    class Pret:
        def __init__(self, corps=b"{}"):
            self.corps = corps

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self, n=-1):
            return self.corps

        def close(self):
            pass

    def reponse(req, timeout):
        appels.append(req)
        if req.full_url.endswith("/health"):
            if sum(r.full_url.endswith("/health") for r in appels) == 1:
                raise OSError("pas encore")
            assert vus["fichier"].exists()  # pas encore effacé : le moteur vient d'être lancé
            return Pret()
        assert req.full_url.endswith("/v1/models")
        return Pret(json.dumps({"data": [{"id": modeles["nom"](vus["cmd"])}]}).encode())
    libre = mock.Mock(side_effect=ConnectionRefusedError)  # personne n'écoute sur le port du moteur
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, mock.patch.dict(os.environ, {"CYCLE_DONNEES": d}), mock.patch.object(subprocess, "Popen", Faux), \
            mock.patch.object(time, "sleep"), mock.patch.object(urllib.request, "urlopen", side_effect=reponse), mock.patch.object(socket, "create_connection", libre):
        sens.CLES.clear()
        modeles["nom"] = lambda cmd: cmd[cmd.index("--alias") + 1]  # un vrai moteur répond avec le nom qu'on lui a donné
        for avec_sens in (False, True):
            appels.clear()
            proc, url = demarrer(sens=avec_sens)
            assert "--api-key-file" in vus["cmd"] and not any(vus["cle"] in x for x in vus["cmd"]) and len(vus["cle"]) >= 32  # jamais sur la ligne de commande
            assert os.name == "nt" or vus["mode"] == 0o600
            assert not vus["fichier"].exists() and not list(Path(d).glob("*.cle"))  # effacé une fois le moteur prêt
            assert url == f"http://127.0.0.1:{PORT + avec_sens}" and vus["cmd"][vus["cmd"].index("--port") + 1] == str(PORT + avec_sens)  # ports fixes (SocketBindAllow)
            assert vus["cmd"][vus["cmd"].index("--alias") + 1] == (MODELE_SENS if avec_sens else MODELE).stem
            assert sens.CLES[url] == vus["cle"] and sens.requete(url, "/v1/chat/completions", {}).get_header("Authorization") == "Bearer " + vus["cle"]
            assert [r.get_header("Authorization") for r in appels] == ["Bearer " + vus["cle"]] * 3  # santé (2 essais) et identité portent la clé
        assert sens.CLES and len(set(sens.CLES.values())) == 2  # une clé par moteur
        # un faux service sur le port (autre nom de modèle) : refusé, le moteur lancé est arrêté, la clé effacée
        modeles["nom"] = lambda cmd: "autre-modele"
        tues = []
        Faux.kill = lambda self: tues.append(1)
        try:
            demarrer()
            raise AssertionError("faux moteur accepté")
        except RuntimeError as e:
            assert "pas le bon moteur" in str(e) and tues and not list(Path(d).glob("*.cle"))
        # port déjà occupé : rien n'est lancé, la clé n'est même pas créée
        libre.side_effect = lambda *a, **k: Pret()
        vus.clear()
        try:
            demarrer()
            raise AssertionError("port occupé accepté")
        except RuntimeError as e:
            assert "déjà pris" in str(e) and not vus and not list(Path(d).glob("*.cle"))
        libre.side_effect = ConnectionRefusedError
        # moteur qui s'arrête au chargement : le fichier de la clé est quand même effacé
        Faux.poll = lambda self: 1
        try:
            demarrer()
            raise AssertionError("moteur arrêté accepté")
        except RuntimeError:
            assert not list(Path(d).glob("*.cle"))
    # flux complet avec un vrai chef local : la clé « verifier » passe par /source_publique (empreinte) PUIS /reponse ; sans cette route, toutes les tâches seraient rendues
    import threading
    import chef as K
    phrase = "Le port par défaut est 25565 partout dans la documentation."
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c = K.Chef(d)
        c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre"}])
        srv = K.serveur(c, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        vrai_lire, vrai_verifier = K.lire_page_source_confiance, V.verifier
        K.lire_page_source_confiance = lambda u, apres, duree=None: apres(phrase)  # la page que le chef relit lui-même
        V.verifier = lambda serveur, fait: {"code": "confirme", "preuves": [{"url": "https://minecraft.wiki/w/Port", "citation": phrase}], "preuves_contre": [], "conflit": False}
        try:
            client = V.Client(f"http://127.0.0.1:{srv.server_address[1]}", c.inviter("vps", role="verifier"), profil="potato")
            assert travail_possible(client)  # une tâche à faire (le prêt est pris par /tache, le vérificateur la retrouve)
            assert V.faire_une(client, "") == "recu"  # source_publique puis reponse : la tâche n'est pas rendue
            assert c.db.execute("SELECT etat FROM taches").fetchone()[0] == "recu"
            assert not travail_possible(client)  # plus rien : ni « /etat » ni « /tache »
        finally:
            K.lire_page_source_confiance, V.verifier = vrai_lire, vrai_verifier
            srv.shutdown()
            srv.server_close()
            c.db.close()
    sens.CLES.clear()
    print("test ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else passage()
