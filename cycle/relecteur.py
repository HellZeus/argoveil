"""Relecteur : un petit modèle (335 Mo, au processeur) dit si la phrase de preuve prouve vraiment le fait, à la place de la seconde lecture par l'IA locale.
Facultatif : sans lui, ou s'il tombe en panne, note() renvoie None et l'appelant garde la seconde lecture."""
import atexit
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402

DOSSIER = "argoveil-relecteur"
SEUIL = 0.00890140887349844  # fixé sur les cas de réglage ; examen neuf de 1 200 cas, pièges durs : 95 % des vrais gardés, 18 % des faux acceptés
ATTENTE_S = 60
_etat = {"proc": None, "panne": False}
_verrou = threading.Lock()


def dossier():
    try:
        d = C.nv() / "models" / DOSSIER
    except (OSError, RuntimeError, ValueError, SystemExit):
        return None
    return d if all((d / n).is_file() for n in ("modele.onnx", "tokenizer.json", "programme.zip")) else None


def programme(d):
    """Le petit Python et ses bibliothèques, sortis du fichier téléchargé (empreinte déjà vérifiée) au premier usage."""
    fini = d / "programme"
    if not fini.is_dir():
        essai = Path(tempfile.mkdtemp(prefix="programme-", dir=d))
        try:
            with zipfile.ZipFile(d / "programme.zip") as z:
                z.extractall(essai)
            for reste in range(40, -1, -1):  # d'un coup : jamais de programme à moitié sorti
                try:
                    os.replace(essai, fini)
                    break
                except PermissionError:  # l'antivirus lit encore les fichiers neufs (3 fois sur 12 le 20/12) : réessai, 10 s au plus
                    if not reste:
                        raise
                    time.sleep(0.25)
        except BaseException:
            shutil.rmtree(essai, ignore_errors=True)
            raise
    return fini


def fermer():
    p, _etat["proc"] = _etat["proc"], None
    if p:
        p.kill()
        p.wait(10)
        p.stdin.close()
        p.stdout.close()


atexit.register(fermer)


def note(preuve, fait):
    """Probabilité (0 à 1) que la phrase prouve le fait ; None si le relecteur est absent ou en panne (pas de nouvel essai avant la prochaine étape)."""
    with _verrou:
        if _etat["panne"] or not (_etat["proc"] or dossier()):
            return None
        garde = None
        try:
            if not _etat["proc"]:
                d = dossier()
                p = programme(d)
                _etat["proc"] = subprocess.Popen(
                    [str(p / "python" / "python.exe"), "-I", "-X", "utf8", str(Path(__file__).with_name("relecteur_service.py")), str(d), str(p / "outils"), str(max(1, min(4, (os.cpu_count() or 2) // 2)))],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
            p = _etat["proc"]
            garde = threading.Timer(ATTENTE_S, p.kill)  # programme figé : il est arrêté, et la lecture ci-dessous rend une ligne vide
            garde.start()
            p.stdin.write(json.dumps([preuve, fait]) + "\n")
            p.stdin.flush()
            n = float(json.loads(p.stdout.readline()))
            if not math.isfinite(n):
                raise ValueError("note illisible")
            return n
        except (OSError, ValueError, TypeError, zipfile.BadZipFile):
            _etat["panne"] = True
            fermer()
            return None
        finally:
            if garde:
                garde.cancel()
