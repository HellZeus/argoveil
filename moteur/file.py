"""Lance les liens ajoutés après le lot et sa reprise, puis vérifie leurs rapports."""
import json
import msvcrt
import os
from pathlib import Path
import re
import subprocess
import sys
from time import sleep
import traceback

LOT = Path(os.environ["CYCLE_TRAVAIL"])
SORTIES = Path(os.environ["CYCLE_ANALYSES"])
LISTE = LOT / "ids_actifs.txt"
ENTREES = LOT / "ajouts"
VERIFICATION = SORTIES / "verification_finale.json"
LOG = (LOT / "file.log").open("a", encoding="utf-8", buffering=1)


def actifs():
    return LISTE.read_text(encoding="utf-8-sig").split()


def ajouts():
    return [p for p in sorted(ENTREES.glob("*.txt"), key=lambda x: x.stat().st_mtime)
            if re.fullmatch(r"[-\w]{11}", p.stem)]


def attendre_verification(ids):
    while True:
        if VERIFICATION.is_file():
            try:
                preuve = json.loads(VERIFICATION.read_text(encoding="utf-8"))
                if preuve["total"] == len(ids):
                    return
            except (ValueError, KeyError, OSError):
                pass
        sleep(5)


def lot_occupe():
    with (LOT / "lot.lock").open("a+b") as verrou:
        verrou.seek(0)
        try:
            msvcrt.locking(verrou.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return True
        verrou.seek(0)
        msvcrt.locking(verrou.fileno(), msvcrt.LK_UNLCK, 1)
        return False


def lancer(script):
    retour = subprocess.run([sys.executable, str(LOT / script)], cwd=LOT,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if retour.returncode:
        raise RuntimeError(f"{script} a retourné {retour.returncode}")


def main():
    while True:
        demandes = ajouts()
        if not demandes or lot_occupe():
            return
        liste = actifs()
        attendre_verification(liste)
        # la garde dépose ses liens un par un ; attendre 5 s sans nouveau lien = un seul lot.
        compte = -1
        while compte != (compte := len(ajouts())):
            sleep(5)
        if lot_occupe():
            return  # flux continu : le lot qui tourne prend lui-même les liens de ajouts\
        liste = actifs()
        demandes = ajouts()
        nouveaux = list(dict.fromkeys(p.stem for p in demandes if p.stem not in liste))
        if nouveaux:
            temporaire = LOT / "ids_actifs.tmp"
            temporaire.write_text("\n".join(liste + nouveaux) + "\n", encoding="utf-8")
            temporaire.replace(LISTE)
            print(f"Ajout à la suite : {', '.join(nouveaux)}", file=LOG)
        for demande in demandes:
            demande.unlink(missing_ok=True)
        if nouveaux:
            lancer("lot.py")
            lancer("reprise.py")


if __name__ == "__main__":
    with (LOT / "file.lock").open("a+b") as verrou:
        verrou.seek(0)
        try:
            msvcrt.locking(verrou.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            sys.exit(0)
        try:
            main()
        except Exception:
            traceback.print_exc(file=LOG)
