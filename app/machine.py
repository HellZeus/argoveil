"""Mesure de la machine pour le banc d'essai. Lecture seule, sans droits admin, sans fenêtre.

Sert à : mesurer() la carte graphique, le processeur, la mémoire, les disques ;
vitesse_disque() ; candidats() = modèles du catalogue qui tiennent dans la carte graphique.
Pour annuler : rien à faire, ce fichier ne modifie rien (sauf le fichier d'essai de vitesse, effacé ensuite).
"""
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
MARGE_GO = 1.0  # place gardée libre sur la carte graphique en plus du minimum du modèle
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _lancer(cmd, delai=8):
    """Lance une commande sans fenêtre ; renvoie le texte, ou None si absente ou en erreur."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=delai,
                           creationflags=SANS_FENETRE, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _gpu():
    # nvidia-smi absent = pas de carte NVIDIA (ou pilote non installé) : liste vide.
    txt = _lancer(["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
                   "--format=csv,noheader,nounits"])
    cartes = []
    for ligne in (txt or "").splitlines():
        p = [x.strip() for x in ligne.split(",")]
        if len(p) >= 3:
            try:
                cartes.append({"nom": p[0], "vram_go": round(float(p[1]) / 1024, 1), "pilote": p[2]})
            except ValueError:
                pass
    return cartes


def _ram_go():
    class MEM(ctypes.Structure):
        _fields_ = [("taille", ctypes.c_ulong), ("charge", ctypes.c_ulong),
                    ("total", ctypes.c_ulonglong), ("libre", ctypes.c_ulonglong),
                    ("pf_total", ctypes.c_ulonglong), ("pf_libre", ctypes.c_ulonglong),
                    ("v_total", ctypes.c_ulonglong), ("v_libre", ctypes.c_ulonglong),
                    ("v_ext", ctypes.c_ulonglong)]
    m = MEM()
    m.taille = ctypes.sizeof(MEM)
    try:
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return round(m.total / 2**30, 1)
    except (AttributeError, OSError):
        pass
    return None


def _cpu():
    nom = platform.processor() or "inconnu"
    if os.name == "nt":
        # la base de registre donne le vrai nom commercial, sans commande
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                nom = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return {"nom": nom, "coeurs": os.cpu_count() or 0}


def _systeme_fichiers(lettre):
    """« NTFS », « FAT32 »... FAT32 est écarté : fichiers de 4 Go au plus, et c'est ainsi que Google Drive se présente."""
    nom = ctypes.create_unicode_buffer(32)
    ctypes.windll.kernel32.GetVolumeInformationW(lettre + ":\\", None, 0, None, None, None, nom, 32)
    return nom.value


def _disques():
    res = []
    if os.name == "nt":
        masque = ctypes.windll.kernel32.GetLogicalDrives()
        lettres = [chr(65 + i) for i in range(26) if masque >> i & 1]
        # type 3 = disque fixe (ni clé USB, ni réseau, ni lecteur optique)
        lettres = [l for l in lettres if ctypes.windll.kernel32.GetDriveTypeW(l + ":\\") == 3 and _systeme_fichiers(l) != "FAT32"]
    else:
        lettres = ["/"]
    for l in lettres:
        try:
            u = shutil.disk_usage(l + ":\\" if os.name == "nt" else l)
            res.append({"lettre": l, "libre_go": round(u.free / 2**30, 1), "total_go": round(u.total / 2**30, 1)})
        except OSError:
            pass  # lecteur non prêt
    return res


def mesurer():
    gpu = _gpu()
    return {"gpu": gpu, "cpu": _cpu(), "ram_go": _ram_go(), "disques": _disques(),
            "note_gpu": "" if gpu else "Aucune carte NVIDIA détectée (nvidia-smi absent ou sans carte) : modèles sur le processeur seulement."}


def vitesse_disque(lettre, mo=256):
    """Écriture en Mo/s : fichier d'essai de 256 Mo, effacé ensuite."""
    dossier = lettre.rstrip(":\\/") + ":\\CycleConnaissances_essai"
    fichier = os.path.join(dossier, "essai.bin")
    bloc = os.urandom(1024 * 1024)
    os.makedirs(dossier, exist_ok=True)
    try:
        t = time.perf_counter()
        with open(fichier, "wb") as f:
            for _ in range(mo):
                f.write(bloc)
            f.flush()
            os.fsync(f.fileno())  # sans ça on mesurerait le cache, pas le disque
        return round(mo / (time.perf_counter() - t), 1)
    finally:
        try:
            os.remove(fichier)
            os.rmdir(dossier)
        except OSError:
            pass


def candidats(mesure, catalogue=None):
    """Modèles texte+images qui tiennent dans la carte graphique (marge comprise), du plus gros au plus léger. Les images sont toujours comptées (principe du logiciel)."""
    if catalogue is None:
        with open(os.path.join(ICI, "catalogue.json"), encoding="utf-8") as f:
            catalogue = json.load(f)
    vram = max([g["vram_go"] for g in mesure.get("gpu", [])] or [0])
    ok = [m for m in catalogue if m.get("role") == "texte_images" and m["vram_min_go"] + MARGE_GO <= vram]
    return sorted(ok, key=lambda m: -m["vram_min_go"])


def _test():
    m = mesurer()
    print(json.dumps(m, indent=1, ensure_ascii=False))
    assert m["cpu"]["coeurs"] > 0 and m["ram_go"] and m["disques"]
    cat = [{"id": "g", "role": "texte_images", "vram_min_go": 8}, {"id": "p", "role": "texte_images", "vram_min_go": 3},
           {"id": "son", "role": "son_transcription", "vram_min_go": 1}]
    assert [c["id"] for c in candidats({"gpu": [{"vram_go": 11}]}, cat)] == ["g", "p"]
    assert [c["id"] for c in candidats({"gpu": [{"vram_go": 9}]}, cat)] == ["g", "p"]   # 8 + 1 = 9 : juste
    assert [c["id"] for c in candidats({"gpu": [{"vram_go": 8.5}]}, cat)] == ["p"]
    assert candidats({"gpu": []}, cat) == []
    tous = candidats(m)
    assert all(c["role"] == "texte_images" for c in tous)
    print("candidats sur ce PC :", [c["id"] for c in candidats(m)])
    print("machine.py : tests OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        _test()
    else:
        print(json.dumps(mesurer(), indent=1, ensure_ascii=False))
