"""Vérificateur automatique du serveur : un volontaire Argoveil sans carte graphique ni écran.
Lancé par argoveil-verif.timer : demande des tâches au chef local, charge le petit modèle seulement s'il y a du travail,
enchaîne les tâches (VERIF_TACHES ou VERIF_MINUTES au plus, puis rechargement aussitôt) et libère la mémoire quand il n'y a plus rien à faire.

  python3 -I verif_vps.py              un passage
  python3 -I verif_vps.py test         contrôle sans modèle ni réseau"""
import json
import os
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


def demarrer(sens=False):
    """llama-server sur le processeur, port libre de cette machine ; (processus, url)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    options = (["-m", str(MODELE_SENS), "--embedding", "--pooling", "last", "-c", "2048", "-b", "1024", "-ub", "1024"] if sens
               else ["-m", str(MODELE), "-c", "6144", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--reasoning", "off", "--jinja"])
    # --cache-ram 0 : sinon llama.cpp garde jusqu'à 8 Go d'anciennes demandes en mémoire (mesuré : 4 Go pris au 1er essai)
    proc = subprocess.Popen([str(LLAMA), *options, "--cache-ram", "0", "--host", "127.0.0.1", "--port", str(port), "-t", str(FILS), "-np", "1", "-lv", "0"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    debut = time.time()
    while time.time() - debut < 600:
        if proc.poll() is not None:
            raise RuntimeError("le modèle s'est arrêté au chargement")
        try:
            with urllib.request.urlopen(url + "/health", timeout=2):
                return proc, url
        except OSError:
            time.sleep(2)
    proc.kill()
    raise TimeoutError("modèle trop long à charger")


def passage():
    import volontaire as V
    invitation = json.loads((Path(os.environ["CYCLE_DONNEES"]) / "chef.json").read_text(encoding="utf-8"))
    client = V.Client(invitation["adresse"], invitation["cle"])
    if not client.envoyer("/etat")["pour_toi"]:
        print("rien à faire")  # le modèle n'est pas chargé pour rien
        return "rien"
    import sens
    debut = time.time()
    proc, url = demarrer()
    proc_sens = None
    if MODELE_SENS.is_file():
        proc_sens, url_sens = demarrer(sens=True)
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
    print("test ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else passage()
