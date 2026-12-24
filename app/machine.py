"""Mesure de la machine pour le banc d'essai. Lecture seule, sans droits admin, sans fenêtre.

Sert à : mesurer() la carte graphique, le processeur, la mémoire, les disques ;
vitesse_disque() ; candidats() = modèles du catalogue qui tiennent dans la carte graphique ; profil() = « potato » ou « complet ».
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
VRAM_MIN_AMD = 7.9  # essayé sur une RX 5700 XT de 8 Go ; plus petit : pas mesuré
VRAM_MIN_GO = 5.9  # le moteur vidéo refuse une carte plus petite (moteur_video.VRAM_MIN) ; un petit modèle qui y tient ne suffit pas
MARGE_GO = 1.0  # place gardée libre sur la carte graphique en plus du minimum du modèle
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _lancer(cmd, delai=8, absent=None):
    """Lance une commande sans fenêtre ; distingue un programme absent si demandé."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=delai,
                           creationflags=SANS_FENETRE, encoding="utf-8", errors="replace")
        return r.stdout if r.returncode == 0 or r.stdout.strip() == "No devices were found" else None
    except FileNotFoundError:
        return absent
    except (OSError, subprocess.SubprocessError):
        return None


def _cartes_amd():
    """Cartes AMD vues par Windows : (nom, mémoire en octets, pilote). Lu dans le registre, car Win32_VideoController s'arrête à 4 Go."""
    res = []
    if os.name != "nt":
        return res
    import winreg
    classe = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    for i in range(32):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, f"{classe}\\{i:04}") as k:
                lire = lambda n: winreg.QueryValueEx(k, n)[0]  # noqa: E731, B023
                if "ven_1002&" in str(lire("MatchingDeviceId")).lower():
                    res.append((str(lire("DriverDesc")), int(lire("HardwareInformation.qwMemorySize")), str(lire("DriverVersion"))))
        except (OSError, ValueError, TypeError):
            continue  # numéro absent ou carte sans mémoire annoncée
    return res


def _gpu(lancer=_lancer, amd=_cartes_amd):
    """Les cartes NVIDIA utilisables ; à défaut, la carte AMD qui a le plus de mémoire (« marque » : « amd »), si elle suffit :
    une petite puce AMD intégrée ne cache pas un pilote NVIDIA en panne."""
    cartes, etat = _nvidia(lancer)
    if etat in ("absente", "sans_pilote") and (vues := [c for c in amd() if c[1] / 2**30 >= VRAM_MIN_AMD]):
        nom, memoire, pilote = max(vues, key=lambda c: c[1])
        return [{"index": 0, "nom": nom, "vram_go": round(memoire / 2**30, 1), "vram_mio": memoire // 2**20, "pilote": pilote, "marque": "amd"}], ""
    return cartes, etat


def _nvidia(lancer):
    fmt = "--format=csv,noheader,nounits"
    txt = lancer(["nvidia-smi", "--query-gpu=index,name,memory.total,driver_version,uuid", fmt], absent=False)
    if txt is None:  # nvidia-smi là mais en échec (carte en erreur, droits) : un second essai écarte une lenteur passagère
        txt = lancer(["nvidia-smi", "--query-gpu=index,name,memory.total,driver_version,uuid", fmt], absent=False)
    if txt is None or txt is False or txt.strip() == "No devices were found":
        ids = lancer(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                      "$ErrorActionPreference = 'Stop'; "
                      "Get-CimInstance Win32_VideoController | ForEach-Object { $_.PNPDeviceID }"])
        if ids is None:
            return [], "inconnue"
        if "VEN_10DE&" in ids.upper():  # identifiant PCI NVIDIA, même sans pilote
            return [], "sans_pilote" if txt is False or txt is None else "inconnue"  # carte NVIDIA inutilisable (vu : code 43 à côté d'une AMD)
        return [], "absente"
    cartes = []
    for ligne in (txt or "").splitlines():
        p = [x.strip() for x in ligne.split(",")]
        try:
            index, vram = int(p[0]), int(p[2])
            if index < 0 or vram < 0 or not p[4].startswith("GPU-"):
                return [], "inconnue"
            cartes.append({"index": index, "nom": p[1], "vram_go": round(vram / 1024, 1),
                           "vram_mio": vram, "pilote": p[3], "uuid": p[4]})
        except (IndexError, ValueError):
            return [], "inconnue"
    if not cartes:
        return [], "inconnue"
    caps = {}
    for ligne in (lancer(["nvidia-smi", "--query-gpu=index,compute_cap", fmt]) or "").splitlines():
        p = [x.strip() for x in ligne.split(",")]
        if len(p) == 2:
            caps[p[0]] = p[1]
    for carte in cartes:
        cap = caps.get(str(carte["index"]))
        if cap:
            carte["calcul"] = cap
    return cartes, ""


def env_gpu(mesure):
    cartes = mesure.get("gpu", [])
    if len(cartes) < 2:
        return {}
    carte = max(cartes, key=lambda g: g.get("vram_mio", g["vram_go"] * 1024))
    # CUDA donne le numéro 0 à la carte visible. Son UUID évite de confondre les index CUDA et nvidia-smi.
    return {"CUDA_VISIBLE_DEVICES": carte["uuid"]}


def _ram_go(libre=False):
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
            return round((m.libre if libre else m.total) / 2**30, 1)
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


def ram_libre_go():
    """Mémoire vive libre maintenant, en Go (None si Windows ne répond pas)."""
    return _ram_go(libre=True)


def peut_verifier_cpu():
    """Version légère : assez de mémoire libre (4 Go) pour que Qwen3-4B vérifie des faits au processeur (mesuré : 2,92 Go)."""
    return (ram_libre_go() or 0) >= 4


def mesurer():
    gpu, etat_gpu = _gpu()
    notes = {"absente": "Je ne trouve aucune carte NVIDIA ou AMD utilisable.", "sans_pilote": "Le pilote de ta carte NVIDIA manque.",
             "inconnue": "Je n'ai pas pu vérifier ta carte."}
    return {"gpu": gpu, "cpu": _cpu(), "ram_go": _ram_go(), "disques": _disques(),
            "etat_gpu": etat_gpu, "note_gpu": notes.get(etat_gpu, "")}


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


def carte_suffit(mesure):
    """Vrai si une carte peut faire tourner le moteur vidéo (mémoire et génération), comme moteur_video.controle_gpu."""
    def assez(g):
        calcul = str(g.get("calcul") or "").split(".")
        ancienne = len(calcul) == 2 and all(x.isdigit() for x in calcul) and tuple(map(int, calcul)) < (6, 1)
        return g["vram_go"] >= (VRAM_MIN_AMD if g.get("marque") == "amd" else VRAM_MIN_GO) and not ancienne
    return any(map(assez, mesure.get("gpu", [])))


def profil(reglages, mesure=None, catalogue=None):
    """« potato » (aucun modèle du catalogue ne tient dans la carte graphique, ou pas de carte) ou « complet ».
    reglages["profil"] vaut si la personne l'a forcé ; sinon on mesure. Carte non vérifiable : « complet » (on ne baisse pas la machine sur un doute)."""
    if reglages.get("profil") in ("potato", "complet"):
        return reglages["profil"]
    mesure = mesure or mesurer()
    return "complet" if mesure.get("etat_gpu") == "inconnue" or carte_suffit(mesure) and candidats(mesure, catalogue) else "potato"


def _test():
    def gpu(info, calcul=None, windows=None, amd=()):
        def lancer(cmd, absent=None):
            if "Win32_VideoController" in cmd[-1]:
                return windows
            return calcul if cmd[1] == "--query-gpu=index,compute_cap" else info
        return _gpu(lancer, lambda: amd)

    assert gpu(False, windows=r"PCI\VEN_1002&DEV_1234") == ([], "absente")
    assert gpu(False, windows=r"PCI\VEN_10DE&DEV_1234") == ([], "sans_pilote")
    assert gpu(None, windows="PCI\\VEN_10DE&DEV_13F1\nPCI\\VEN_1002&DEV_731F") == ([], "sans_pilote")  # NVIDIA en panne + AMD : version légère
    assert gpu(False, windows="") == ([], "absente")
    rx = [("Radeon intégrée", 512 * 2**20, "31.0"), ("AMD Radeon RX 5700 XT", 8573157376, "32.0.21045.35002")]
    for ids in (r"PCI\VEN_1002&DEV_731F", "PCI\\VEN_10DE&DEV_13F1\nPCI\\VEN_1002&DEV_731F"):  # AMD seule, puis à côté d'une NVIDIA en panne
        cartes, etat = gpu(None if "10DE" in ids else False, windows=ids, amd=rx)
        assert etat == "" and cartes == [{"index": 0, "nom": "AMD Radeon RX 5700 XT", "vram_go": 8.0, "vram_mio": 8176, "pilote": "32.0.21045.35002", "marque": "amd"}]
        assert carte_suffit({"gpu": cartes}) and not carte_suffit({"gpu": [{**cartes[0], "vram_go": 6.0}]})
    assert gpu("7, NVIDIA GeForce, 6144, 570.12, GPU-a", amd=rx)[0][0]["nom"] == "NVIDIA GeForce"  # une NVIDIA qui marche passe d'abord
    puce = [("AMD Radeon(TM) Graphics", 512 * 2**20, "1")]  # petite puce intégrée : l'état de la carte NVIDIA reste dit
    assert gpu(False, windows="PCI\\VEN_10DE&DEV_13F1\nPCI\\VEN_1002&DEV_164E", amd=puce) == ([], "sans_pilote")
    assert gpu(False, windows="PCI\\VEN_1002&DEV_164E", amd=puce) == ([], "absente")
    assert gpu(False) == gpu(None) == gpu("sortie illisible") == ([], "inconnue")
    info = "7, NVIDIA GeForce, 6144, 570.12, GPU-a"
    assert gpu(info, "7, 6.1") == ([{"index": 7, "nom": "NVIDIA GeForce", "vram_go": 6.0, "vram_mio": 6144,
                                    "pilote": "570.12", "uuid": "GPU-a", "calcul": "6.1"}], "")
    assert "calcul" not in gpu(info)[0][0]
    cartes, _ = gpu(info + "\n3, NVIDIA GeForce, 6150, 570.12, GPU-b", "3, 7.5\n7, 6.1")
    assert cartes[1]["calcul"] == "7.5" and env_gpu({"gpu": cartes}) == {"CUDA_VISIBLE_DEVICES": "GPU-b"}
    m = mesurer()
    print(json.dumps(m, indent=1, ensure_ascii=False))
    assert m["cpu"]["coeurs"] > 0 and m["ram_go"] and m["disques"]
    assert 0 < ram_libre_go() <= m["ram_go"] and peut_verifier_cpu() == (ram_libre_go() >= 4)
    cat = [{"id": "g", "role": "texte_images", "vram_min_go": 8}, {"id": "p", "role": "texte_images", "vram_min_go": 3},
           {"id": "son", "role": "son_transcription", "vram_min_go": 1}]
    assert [c["id"] for c in candidats({"gpu": [{"vram_go": 11}]}, cat)] == ["g", "p"]
    assert [c["id"] for c in candidats({"gpu": [{"vram_go": 9}]}, cat)] == ["g", "p"]   # 8 + 1 = 9 : juste
    assert [c["id"] for c in candidats({"gpu": [{"vram_go": 8.5}]}, cat)] == ["p"]
    assert candidats({"gpu": []}, cat) == []
    assert profil({"profil": "potato"}, {"gpu": [{"vram_go": 24}]}, cat) == "potato" and profil({"profil": "complet"}, {"gpu": []}, cat) == "complet"  # forcé
    assert profil({}, {"gpu": [{"vram_go": 11}]}, cat) == "complet" and profil({}, {"gpu": [{"vram_go": 2}], "etat_gpu": ""}, cat) == "potato"
    assert profil({"profil": ""}, {"gpu": [], "etat_gpu": "absente"}, cat) == "potato" and profil({}, {"gpu": [], "etat_gpu": "inconnue"}, cat) == "complet"
    petit = [{"id": "mini", "role": "texte_images", "vram_min_go": 2.5}]
    assert profil({}, {"gpu": [{"vram_go": 4}]}, petit) == "potato" and profil({}, {"gpu": [{"vram_go": 6, "calcul": "8.6"}]}, petit) == "complet"  # 4 Go : le moteur refuse
    assert profil({}, {"gpu": [{"vram_go": 6, "calcul": "5.2"}]}, petit) == "potato"  # carte trop ancienne
    tous = candidats(m)
    assert all(c["role"] == "texte_images" for c in tous)
    print("candidats sur ce PC :", [c["id"] for c in candidats(m)])
    print("machine.py : tests OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        _test()
    else:
        print(json.dumps(mesurer(), indent=1, ensure_ascii=False))
