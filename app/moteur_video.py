"""Installe le moteur vidéo depuis Argoveil : programmes, bibliothèques, modèles, puis un contrôle. Sans droits d'administrateur.

Tout va dans UN dossier (par défaut <disque>:\\Argoveil_moteur) ; rien n'est ajouté à Windows. Adresses, tailles et empreintes :
moteur_liste.json et catalogue.json. Une coupure ne fait rien perdre : chaque fichier complet est gardé, le reste reprend.
Annuler : effacer ce dossier.   Test (sans Internet) : python -I moteur_video.py test"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from string import ascii_letters

ICI = Path(__file__).resolve().parent
SOURCE = ICI.parent / "moteur" / "yt2md"
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
VRAM_MIN = 5.9     # une carte de 6 Go est annoncée entre 5,9 et 6,0
PILOTE_MIN = (528, 33)  # pilote NVIDIA minimal sous Windows pour une application CUDA 12 (documentation de NVIDIA, « minor version compatibility »)
PROVISOIRE_GO = 11  # bibliothèques installées (6), archives et vidéos en cours (5)
MARQUE = "argoveil_moteur.json"
ETAPES = "etapes.json"  # posé dès le début : ce dossier est à nous
REFUS = "Windows refuse de créer le dossier"
RACINES_LOCALES = tuple(lettre + ":\\" for lettre in ascii_letters)
RESERVE = getattr(os.path, "isreserved", None) or (lambda n: Path(n).is_reserved())  # Python 3.13+ : os.path.isreserved ; Path.is_reserved retiré en 3.15


class Arret(Exception):
    """La personne a cliqué « Arrêter »."""


def lire(chemin, defaut=None):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def liste(amd=False):
    """Programmes et bibliothèques. amd : deux moteurs Vulkan à la place de CUDA (l'ancien lit mieux les images, le neuf vérifie 3 fois plus vite et transcrit la voix).
    Fichier à part : y toucher ne fait rien retélécharger aux cartes NVIDIA."""
    li = lire(ICI / "moteur_liste.json")
    if amd:  # torch sert seulement au calage, au processeur : version « cpu », 114 Mo au lieu de 2,7 Go
        autre = lire(ICI / "moteur_liste_amd.json")
        li["programmes"] = [f for f in li["programmes"] if f["nom"] not in ("llama.zip", "cudart.zip")] + autre["programmes"]
        li["bibliotheques"] = [f for f in li["bibliotheques"] if "+cu" not in f["nom"]] + autre["bibliotheques"]
    return li


def voix_amd():
    return lire(ICI / "moteur_liste_amd.json")["voix"]


def pour_amd(modeles):
    return modeles.get("son", {}).get("role") == "son_transcription_gguf"


def signature(profil=""):
    """Change quand Argoveil apporte d'autres programmes ou bibliothèques : le moteur est alors à mettre à jour.
    La version légère ne regarde que sa propre partie : un changement pour les cartes NVIDIA ne lui fait plus tout retélécharger."""
    if profil == "potato":
        return hashlib.sha256(json.dumps(liste()["potato"]).encode()).hexdigest()[:16]
    if profil == "amd":
        return hashlib.sha256(json.dumps({k: v for k, v in liste(True).items() if k != "potato"}).encode()).hexdigest()[:16]
    return hashlib.sha256((ICI / "moteur_liste.json").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]


POTATO_AVANT_0941 = "84103f955d57fa28"  # signature de tout moteur_liste.json en 0.9.40 ; sa partie légère n'a pas changé en 0.9.41


def controle_gpu(mesure):
    """Renvoie la carte choisie, le message et le blocage éventuel."""
    cartes = mesure.get("gpu", [])
    carte = max(cartes, key=lambda g: g.get("vram_mio", g["vram_go"] * 1024), default=None)
    if carte is None:
        if mesure.get("etat_gpu") == "absente":
            return None, ("Ta carte graphique ne convient pas : il faut une carte NVIDIA de 6 Go au moins, ou AMD de 8 Go au moins. "
                          "Tu peux quand même lire et chercher dans une base."), True
        if mesure.get("etat_gpu") == "sans_pilote":
            return None, ("Ta carte NVIDIA ne répond pas : son pilote manque ou la carte est en erreur. "
                          "Installe le pilote depuis le site de NVIDIA, puis rouvre Argoveil."), True
    elif carte.get("marque") == "amd":
        return carte, "", False  # mémoire déjà contrôlée par machine._gpu ; Vulkan est contrôlé à la fin de l'installation
    else:
        pilote = re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", carte.get("pilote", ""))
        calcul = re.fullmatch(r"([0-9]+)\.([0-9]+)", carte.get("calcul", ""))
        if pilote and tuple(map(int, pilote[0].split(".")[:2])) < PILOTE_MIN:
            return carte, "Ton pilote NVIDIA est trop ancien. Mets-le à jour, puis rouvre Argoveil.", True
        if carte["vram_go"] < VRAM_MIN:
            return carte, f"Ta carte {carte['nom']} a {carte['vram_go']:g} Go de mémoire : il en faut au moins 6.", True
        if calcul and tuple(map(int, calcul.groups())) < (6, 1):
            return carte, "Ta carte NVIDIA est trop ancienne pour le moteur.", True
        if pilote and calcul:
            return carte, "", False
    return carte, "Je n'ai pas pu vérifier ta carte.", False


def choisir(vram, catalogue, amd=False):
    """Modèles pour cette carte : {"vue", "son", "calage", "sens", "classement"}. None si la carte est trop petite."""
    if vram < VRAM_MIN:
        return None
    vues = sorted((m for m in catalogue if m["role"] == "texte_images" and m.get("famille") == "qwen" and m["vram_min_go"] + 1 <= vram + 0.1),
                  key=lambda m: -m["vram_min_go"])
    sons = sorted((m for m in catalogue if m["role"] == "son_transcription"), key=lambda m: m["vram_min_go"])
    res = {"vue": vues[0], "son": voix_amd() if amd else sons[-1] if vram >= 7.9 else sons[0], "calage": next(m for m in catalogue if m["role"] == "son_alignement")}
    if vram >= 9.9 and not amd:  # la recherche par le sens tourne à côté de Qwen : il lui faut une grande carte (NVIDIA : connaissances.grande_carte)
        res.update({role: next(m for m in catalogue if m["role"] == role) for role in ("sens", "classement")})
    return res


def octets(entree):
    return sum(f["taille"] for f in entree["fichiers"])


def place_go(modeles):
    return round(sum(octets(m) for m in modeles.values()) / 2**30 + PROVISOIRE_GO)


def telechargement_go(modeles):
    li = liste(pour_amd(modeles))
    return round((sum(octets(m) for m in modeles.values()) + sum(f["taille"] for f in li["programmes"] + li["bibliotheques"])) / 1e9, 1)


def _code_gere(code):
    dossier, _ = lire_dossier(code)
    if dossier is not None:
        marque = dossier / MARQUE
        if not marque.is_symlink() and marque.is_file():
            return dossier
    return None


def gere(code):
    """Vrai si ce moteur a été installé par Argoveil (et pas par la personne)."""
    return _code_gere(code) is not None


def a_mettre_a_jour(code):
    code = _code_gere(code)
    marque = (lire(code / MARQUE, {}) or {}) if code is not None else {}
    profil = marque.get("profil", "")
    return code is not None and marque.get("signature") not in (signature(profil), *([POTATO_AVANT_0941] if profil == "potato" else []))


def lier(proc):
    """Si Argoveil est fermé de force, Windows ferme aussi ce sous-programme (même procédé que cycle/sens.py)."""
    sys.path.insert(0, str(ICI.parent / "cycle"))
    import sens
    sys.path.pop(0)
    proc.travail = sens.lier(proc)
    return proc


def taille_go(dossier):
    """Place déjà prise par une installation commencée."""
    dossier, _ = lire_dossier(dossier)
    return _taille_go(dossier) if dossier is not None and _dossier_moteur(dossier) else 0


def _taille_go(dossier):
    total = 0
    for racine, sous_dossiers, fichiers in os.walk(dossier):
        sous_dossiers[:] = [n for n in sous_dossiers if os.path.realpath(os.path.join(racine, n)) == os.path.join(racine, n)]
        for nom in fichiers:
            p = Path(racine) / nom
            if not p.is_symlink() and p.is_file():
                total += p.stat().st_size
    return total / 2**30


def copier_code(code):
    """Les fichiers du moteur suivent la version d'Argoveil : appelé à l'installation et à chaque démarrage."""
    (Path(code) / "worker").mkdir(parents=True, exist_ok=True)
    for p in SOURCE.iterdir():
        d = Path(code) / ("worker" if p.suffix == ".py" else ".") / p.name
        for n in range(20):
            try:
                if p.is_file() and (not d.is_file() or d.read_bytes() != p.read_bytes()):
                    shutil.copyfile(p, d)
                break
            except PermissionError:  # un antivirus lit parfois le fichier à cet instant
                if n == 19:
                    raise
                time.sleep(0.1)


def _ecrire(chemin, donnees):
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_name(chemin.name + ".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, chemin)


def _extraire(archive, cible, garder=lambda nom: nom):
    """Décompresse dans <cible>.tmp puis renomme : un dossier présent est toujours complet. garder(nom) -> nom voulu, ou None."""
    cible = Path(cible)
    tmp = cible.with_name(cible.name + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for a in archive if isinstance(archive, list) else [archive]:
        with zipfile.ZipFile(a) as z:
            for m in z.infolist():
                nom = garder(m.filename)
                if m.is_dir() or not nom:
                    continue
                d = (tmp / nom).resolve()
                if not d.is_relative_to(tmp.resolve()):
                    raise RuntimeError("chemin refusé dans une archive")
                d.parent.mkdir(parents=True, exist_ok=True)
                with z.open(m) as s, open(d, "wb") as f:
                    shutil.copyfileobj(s, f, 1 << 20)
    shutil.rmtree(cible, ignore_errors=True)
    for reste in reversed(range(50)):  # l'antivirus lit encore les fichiers neufs : Windows refuse le renommage un instant (10 s au plus)
        try:
            return os.replace(tmp, cible)
        except PermissionError:
            if not reste:
                raise
            time.sleep(0.2)


def _lancer(cmd, arret, env=None, delai=3600):
    """Programme sans fenêtre, arrêtable. Renvoie sa sortie ; erreur claire s'il échoue."""
    p = lier(subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, creationflags=SANS_FENETRE,
                              text=True, encoding="utf-8", errors="replace"))
    attendu = 0
    while True:
        try:
            sortie, _ = p.communicate(timeout=1)
            break
        except subprocess.TimeoutExpired:
            attendu += 1
            if arret() or attendu > delai:
                subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=SANS_FENETRE)
                p.communicate()
                if arret():
                    raise Arret from None
                raise RuntimeError(f"{Path(cmd[0]).name} ne répond plus") from None
    if p.returncode:
        raise RuntimeError(f"{Path(cmd[0]).name} a échoué : " + " ".join(sortie.strip().splitlines()[-3:])[-400:])
    return sortie


CONTROLE = """import json, sys
sys.path.insert(0, sys.argv[1])
import torch, torchaudio, torchvision, accelerate, librosa, onnxruntime, soundfile, silero_vad, yt_dlp
from transformers import AutoProcessor, AutoModelForMultimodalLM, AutoModelForTokenClassification, BitsAndBytesConfig
import runtime, native_vision, media
import yt_dlp_ejs
from yt_dlp.extractor.youtube.jsc._builtin.vendor._info import VERSION as EJS
# solveur trop vieux pour yt-dlp = vidéos YouTube en échec au téléchargement (vu le 17/12 : 0.8.0 au lieu de 0.9.0)
assert yt_dlp_ejs.version == EJS, f"yt-dlp-ejs {yt_dlp_ejs.version} au lieu de {EJS}"
print(json.dumps({"carte": torch.cuda.is_available() and torch.cuda.get_device_name(0)}))
"""


def lire_dossier(texte, proteges=()):
    """Dossier écrit par la personne : (chemin, None) ou (None, raison en clair)."""
    texte = str(texte).strip().strip('"').replace("/", "\\").rstrip("\\")
    if not re.fullmatch(r"[A-Za-z]:(\\[^\\:*?\"<>|\x00-\x1f]+)+", texte) or any(
        n != n.strip(" ") or n.endswith(".") or RESERVE(n) for n in texte[3:].split("\\")
    ):
        return None, "Écris un chemin complet, par exemple D:\\Outils\\Argoveil_moteur."
    chemin = os.path.realpath(texte)  # un lien ne doit pas cacher le vrai dossier
    if not chemin.startswith(RACINES_LOCALES) or chemin in RACINES_LOCALES:
        return None, "Choisis un dossier sur un disque de cet ordinateur, pas sur le réseau."
    d = Path(chemin)
    for p in map(lambda p: Path(os.path.realpath(p)), (ICI.parent, *proteges)):
        if d.is_relative_to(p) or p.is_relative_to(d):
            return None, "Choisis un dossier séparé d'Argoveil et de ta base."
    return d, None


def dossier_repli():
    return Path(os.environ.get("LOCALAPPDATA", "C:\\")) / "Argoveil_moteur"


def _dossier_moteur(dossier):
    etapes = dossier / ETAPES
    return not etapes.is_symlink() and (lire(etapes, {}) or {}).get("dossier") == "moteur Argoveil"


def verifier_avant(dossier, modeles, systeme=None):
    """Raison en clair pour laquelle on ne peut pas installer ici, ou None."""
    dossier, raison = lire_dossier(dossier)
    return raison if raison else _verifier_avant(dossier, modeles, systeme)


def _verifier_avant(dossier, modeles, systeme=None):
    try:
        if dossier.exists() and any(dossier.iterdir()) and not _dossier_moteur(dossier):
            return f"Le dossier {dossier} existe déjà et contient autre chose. Renomme-le, ou choisis un autre disque."
        if len(str(dossier)) > 60:
            return "Choisis un dossier au nom plus court : Windows limite la longueur des chemins."
        if not str(dossier).isascii():
            return "Choisis un dossier sans accent : un des programmes ne les accepte pas."
        systeme = Path(systeme or os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        if not all((systeme / n).is_file() for n in ("msvcp140.dll", "vcruntime140_1.dll")):
            return ("Il manque un composant de Microsoft (Visual C++). Installe-le depuis https://aka.ms/vs/17/release/vc_redist.x64.exe "
                    "(Windows peut demander le mot de passe d'un administrateur du PC), puis reviens ici.")
        dossier.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=dossier) as essai:
            essai.write(b"1")
            essai.flush()
    except OSError:
        return f"{REFUS} {dossier}. Choisis un autre dossier ci-dessous."
    deja, libre, voulu = _taille_go(dossier), shutil.disk_usage(dossier).free / 2**30, place_go(modeles)
    if libre + deja < voulu:
        return f"Pas assez de place : il faut {voulu} Go, il reste {libre:.0f} Go sur ce disque."
    return None


def _programmes(code, amd=False):
    dossier = code.parent
    return (dossier / "python312" / "python.exe", dossier / "ffmpeg" / "bin" / "ffmpeg.exe",
            dossier / "ffmpeg" / "bin" / "ffprobe.exe", dossier / "node" / "node.exe",
            *(code / "models" / "native-vision" / b / "llama-server.exe" for b in (("bin", "bin_images") if amd else ("bin",))))


def fichiers_manquants(code, modele_gguf=""):
    """Vérifie la présence des fichiers du moteur installé par Argoveil."""
    code = _code_gere(code)
    if code is None:
        return []
    modeles = code / "models" / "native-vision" / "models"
    catalogue = [*(lire(ICI / "catalogue.json", []) or []), voix_amd()]
    marque = lire(code / MARQUE, {}) or {}
    ids = marque.get("modeles", {}).copy()
    if marque.get("profil") == "potato":  # version légère : ni python, ni vidéo, ni modèle vision
        return [p for p in (code / "models" / "native-vision" / "bin" / "llama-server.exe", *(modeles / m["id"] / f["nom"] for m in catalogue
                if m["id"] in ids.values() for f in m["fichiers"])) if not p.is_file()]
    fichiers = [*_programmes(code, marque.get("profil") == "amd"), code / ".venv" / "Scripts" / "python.exe", code / "worker" / "runtime.py"]
    if modele_gguf:
        modele = modeles / modele_gguf
        fichiers.append(modele)
        if any(m["id"] == modele.parent.name for m in catalogue):
            ids["vue"] = modele.parent.name
    for m in catalogue:
        if m["id"] in ids.values():
            fichiers.extend(modeles / m["id"] / f["nom"] for f in m["fichiers"])
    return [p for p in dict.fromkeys(fichiers) if not p.is_file()]


def installer(dossier, modeles, telecharger, dire=lambda texte, fait, total: None, arret=lambda: False, controle=True,
              verifier_adresses=None):
    """Installe ou répare. dire(texte, octets_faits, octets_en_tout). Renvoie les réglages à enregistrer."""
    dossier, raison = lire_dossier(dossier)
    if raison:
        raise RuntimeError(raison)
    code, tel = dossier / "code", dossier / "telechargements"
    nv = code / "models" / "native-vision"
    amd = pour_amd(modeles)
    li, tmp = liste(amd), tel / "tmp"
    raison = _verifier_avant(dossier, modeles)
    if raison:
        raise RuntimeError(raison)
    if not (dossier / ETAPES).is_file():
        _ecrire(dossier / ETAPES, {"dossier": "moteur Argoveil"})
    tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "TEMP": str(tmp), "TMP": str(tmp), "PYTHONUTF8": "1", "PIP_NO_INPUT": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PIP_CONFIG_FILE": os.devnull}
    env.pop("PYTHONPATH", None), env.pop("PYTHONHOME", None)
    etat = lire(dossier / ETAPES, {}) or {}
    version = {n: hashlib.sha256(json.dumps(li[n]).encode()).hexdigest()[:16] for n in li}
    py = code / ".venv" / "Scripts" / "python.exe"
    programmes_changes = etat.get("programmes") != version["programmes"]
    faire_prog = programmes_changes or not all(p.is_file() for p in _programmes(code, amd))
    faire_bib = programmes_changes or etat.get("bibliotheques") != version["bibliotheques"] or not py.is_file()
    if faire_prog and etat.pop("programmes", None):
        _ecrire(dossier / ETAPES, etat)
    if faire_bib and etat.pop("bibliotheques", None):  # noté tout de suite : une coupure ne doit pas faire croire qu'elles sont bonnes
        _ecrire(dossier / ETAPES, etat)
    lots = []
    if faire_prog:
        lots.append(("Programmes", {"id": "programmes", "fichiers": li["programmes"]}, tel))
    if faire_bib:
        lots.append(("Bibliothèques", {"id": "bibliotheques", "fichiers": li["bibliotheques"]}, tel))
    lots += [(f"IA : {m['nom']}", m, nv / "models") for m in modeles.values()]
    if verifier_adresses:
        if arret():
            raise Arret
        dire("Vérification des adresses de téléchargement…", 0, 0)
        verifier_adresses((entree, ou) for _, entree, ou in lots)
    total, avant = sum(octets(e) for _, e, _ in lots), 0

    def suivre(texte, base):
        def avance(fait, _total):
            if arret():
                raise Arret
            dire(texte, base + fait, total)
        return avance
    for nom, entree, ou in lots:
        telecharger(entree, str(ou), avance=suivre(f"Téléchargement — {nom}", avant))
        avant += octets(entree)
    if faire_prog:
        a = tel / "programmes"
        dire("Mise en place des programmes", total, total)
        _extraire(a / "python.zip", dossier / "python312", lambda n: n[6:] if n.startswith("tools/") else None)
        _extraire(a / "ffmpeg.zip", dossier / "ffmpeg", lambda n: n.split("/", 1)[1] if n.endswith(("/ffmpeg.exe", "/ffprobe.exe", "/LICENSE")) else None)
        _extraire([a / "llama.zip"] if amd else [a / "llama.zip", a / "cudart.zip"], nv / "bin")
        if amd:
            _extraire(a / "llama_images.zip", nv / "bin_images")
        (dossier / "node").mkdir(exist_ok=True)
        shutil.copyfile(a / "node.exe", dossier / "node" / "node.exe")
        etat["programmes"] = version["programmes"]
        _ecrire(dossier / ETAPES, etat)
        shutil.rmtree(a, ignore_errors=True)
    if arret():
        raise Arret
    copier_code(code)
    if faire_bib:
        dire("Mise en place des bibliothèques (quelques minutes)", total, total)
        shutil.rmtree(code / ".venv", ignore_errors=True)  # toujours refait en entier : jamais un mélange de deux versions
        _lancer([dossier / "python312" / "python.exe", "-I", "-m", "venv", code / ".venv"], arret, env)
        voulus = tel / "voulus.txt"
        voulus.write_text("".join(f"{(tel / 'bibliotheques' / f['nom']).as_posix()} --hash=sha256:{f['sha256']}\n" for f in li["bibliotheques"]), encoding="utf-8")
        _lancer([py, "-I", "-m", "pip", "install", "--no-index", "--no-deps", "--no-cache-dir", "--require-hashes", "-q", "-r", voulus], arret, env)
        etat["bibliotheques"] = version["bibliotheques"]
        _ecrire(dossier / ETAPES, etat)
    asr, cal = modeles["son"], modeles["calage"]
    fiche = lambda m: {"modelId": m["source"].split("huggingface.co/")[1], "revision": m["fichiers"][0]["url"].split("/resolve/")[1].split("/")[0],  # noqa: E731
                       "path": f"models/native-vision/models/{m['id']}"}
    _ecrire(code / "models" / "models.lock.json", {"models": {"asr": fiche(asr), "aligner": fiche(cal)}})
    if controle:
        dire("Contrôle du moteur", total, total)
        for p in (dossier / "ffmpeg" / "bin" / "ffmpeg.exe", dossier / "ffmpeg" / "bin" / "ffprobe.exe"):
            _lancer([p, "-version"], arret, env, 60)
        _lancer([dossier / "node" / "node.exe", "--version"], arret, env, 60)
        _lancer([nv / "bin" / "llama-server.exe", "--version"], arret, env, 120)
        vu = json.loads(_lancer([py, "-I", "-c", CONTROLE, code / "worker"], arret, env, 600).strip().splitlines()[-1])
        if amd:
            for b in ("bin", "bin_images"):
                if not re.search(r"Vulkan\d+:.*(?:Radeon|AMD)", _lancer([nv / b / "llama-server.exe", "--list-devices"], arret, env, 120)):
                    raise RuntimeError("La carte AMD n'est pas utilisable : mets à jour son pilote (application AMD ou amd.com), puis relance.")
        elif not vu["carte"]:
            raise RuntimeError("La carte graphique n'est pas utilisable : mets à jour le pilote NVIDIA (application NVIDIA ou nvidia.com), puis relance.")
    _ecrire(code / MARQUE, {"signature": signature("amd" if amd else ""), **({"profil": "amd"} if amd else {}), "modeles": {k: m["id"] for k, m in modeles.items()}})
    shutil.rmtree(tel, ignore_errors=True)
    vue = modeles["vue"]
    gguf = next(f["nom"] for f in vue["fichiers"] if f.get("role_fichier") != "images")
    return {"yt2md": str(code), "dossier_modeles": str(nv / "models"), "disque": dossier.drive[:1], "modele_gguf": f"{vue['id']}/{gguf}", "modele": vue["id"]}


def installer_potato(dossier, telecharger, dire=lambda texte, fait, total: None, arret=lambda: False, verifier=False):
    """Version légère (sans carte graphique) : llama.cpp pour le processeur et le petit modèle de sens, rien d'autre ;
    avec verifier=True (assez de mémoire) aussi Qwen3-4B, pour vérifier des faits au processeur. Renvoie les réglages à enregistrer."""
    dossier, raison = lire_dossier(dossier)
    if raison:
        raise RuntimeError(raison)
    code, tel = dossier / "code", dossier / "telechargements"
    nv = code / "models" / "native-vision"
    sens = next(m for m in lire(ICI / "catalogue.json") if m["role"] == "sens")
    modeles = {"sens": sens, "classement": next(m for m in lire(ICI / "catalogue.json") if m["role"] == "classement"), **({"verif": next(m for m in lire(ICI / "catalogue.json") if m["role"] == "verif_cpu")} if verifier else {})}
    raison = _verifier_avant(dossier, modeles)
    if raison:
        raise RuntimeError(raison)
    if not (dossier / ETAPES).is_file():
        _ecrire(dossier / ETAPES, {"dossier": "moteur Argoveil"})
    lots = [("Programme", {"id": "programmes", "fichiers": liste()["potato"]}, tel), *((f"IA : {m['nom']}", m, nv / "models") for m in modeles.values())]
    total, avant = sum(octets(e) for _, e, _ in lots), 0
    for nom, entree, ou in lots:
        def avance(fait, _total, nom=nom, avant=avant):
            if arret():
                raise Arret
            dire(f"Téléchargement — {nom}", avant + fait, total)
        telecharger(entree, str(ou), avance=avance)
        avant += octets(entree)
    _extraire(tel / "programmes" / "llama.zip", nv / "bin")
    _ecrire(code / MARQUE, {"signature": signature("potato"), "profil": "potato", "modeles": {k: m["id"] for k, m in modeles.items()}})
    shutil.rmtree(tel, ignore_errors=True)
    return {"yt2md": str(code), "dossier_modeles": str(nv / "models"), "disque": dossier.drive[:1], "profil": "potato"}


def installer_outils(dossier, telecharger):
    """yt-dlp, node et ffmpeg seuls (environ 210 Mo), pour la version légère en « ChatGPT seul » (moteur\\leger.py). Refait si une version change."""
    li, dossier = liste(), Path(dossier)
    fichiers = [f for f in (*li["programmes"], *li["bibliotheques"]) if f["nom"].startswith(("node.exe", "ffmpeg.zip", "yt_dlp"))]
    marque, sig = dossier / "outils_video.json", hashlib.sha256(json.dumps(fichiers).encode()).hexdigest()[:16]
    voulus = (dossier / "ffmpeg" / "bin" / "ffmpeg.exe", dossier / "node" / "node.exe", dossier / "ytdlp" / "yt_dlp" / "__init__.py")
    if (lire(marque, {}) or {}).get("signature") == sig and all(p.is_file() for p in voulus):
        return
    tel = dossier / "telechargements_outils"
    a = Path(telecharger({"id": "outils", "fichiers": fichiers}, str(tel)))
    _extraire(a / "ffmpeg.zip", dossier / "ffmpeg", lambda n: n.split("/", 1)[1] if n.endswith(("/ffmpeg.exe", "/ffprobe.exe", "/LICENSE")) else None)
    _extraire(sorted(a.glob("yt_dlp*.whl")), dossier / "ytdlp")
    (dossier / "node").mkdir(exist_ok=True)
    shutil.copyfile(a / "node.exe", dossier / "node" / "node.exe")
    _ecrire(marque, {"signature": sig})
    shutil.rmtree(tel, ignore_errors=True)


def test():
    from unittest.mock import patch
    cat = lire(ICI / "catalogue.json")
    ch = lambda v: {k: m["id"] for k, m in (choisir(v, cat) or {}).items()}  # noqa: E731
    assert ch(4) == {} and ch(11)["vue"] == "qwen3.5-9b-q4km" and "sens" in ch(11)
    assert ch(8)["vue"] == "qwen3.5-9b-q3km" and ch(8)["son"] == "qwen3-asr-1.7b" and "sens" not in ch(8)
    assert ch(6)["vue"] == "qwen3.5-4b-q4km" and ch(6)["son"] == "qwen3-asr-0.6b" and ch(5.9) == ch(6)
    assert [f["nom"] for f in liste()["potato"]] == ["llama.zip"] and "cuda" not in liste()["potato"][0]["url"]  # version légère : llama.cpp processeur
    with tempfile.TemporaryDirectory() as d:  # petits outils de la version légère : une seule fois, refaits s'il en manque un
        appels = []

        def faux_tel(entree, ou):
            appels.append([f["nom"].split("-")[0] for f in entree["fichiers"]])
            a = Path(ou) / entree["id"]
            a.mkdir(parents=True)
            (a / "node.exe").write_bytes(b"n")
            for nom, dedans in (("ffmpeg.zip", "v/bin/ffmpeg.exe"), ("yt_dlp-1.whl", "yt_dlp/__init__.py"), ("yt_dlp_ejs-1.whl", "yt_dlp_ejs/__init__.py")):
                with zipfile.ZipFile(a / nom, "w") as z:
                    z.writestr(dedans, "x")
            return str(a)
        for _ in range(2):
            installer_outils(Path(d) / "o", faux_tel)
        assert len(appels) == 1 and sorted(appels[0]) == ["ffmpeg.zip", "node.exe", "yt_dlp", "yt_dlp_ejs"], appels
        (Path(d) / "o" / "node" / "node.exe").unlink()
        installer_outils(Path(d) / "o", faux_tel)
        assert len(appels) == 2 and (Path(d) / "o" / "ytdlp" / "yt_dlp_ejs" / "__init__.py").is_file() and not (Path(d) / "o" / "telechargements_outils").exists()
    amd = choisir(8.0, cat, amd=True)  # RX 5700 XT : le grand modèle essayé, la voix par llama.cpp, deux moteurs Vulkan et rien de CUDA
    assert amd["vue"]["id"] == "qwen3.5-9b-q3km" and pour_amd(amd) and not pour_amd(choisir(8.0, cat)) and "sens" not in amd
    noms = [f["nom"] for f in liste(True)["programmes"]]
    assert noms.count("llama.zip") == noms.count("llama_images.zip") == 1 and "cudart.zip" not in noms and not any("cuda" in f["url"] for f in liste(True)["programmes"])
    bibs = lambda x: sorted(re.sub(r"\+cpu|\+cu\d+", "", f["nom"]) for f in liste(x)["bibliotheques"])  # noqa: E731
    assert bibs(True) == bibs(False) and not any("/cu" in f["url"] for f in liste(True)["bibliotheques"])  # mêmes versions, sans CUDA
    assert signature("amd") not in (signature(), signature("potato")) and "llama_images.zip" not in [f["nom"] for f in liste()["programmes"]]
    rx = {"nom": "AMD Radeon RX 5700 XT", "vram_go": 8.0, "pilote": "32.0.21045.35002", "marque": "amd"}
    assert controle_gpu({"gpu": [rx]}) == (rx, "", False) and "sens" not in choisir(16.0, cat, amd=True)
    for lot in (*liste().values(), liste(True)["programmes"], voix_amd()["fichiers"]):
        assert all(f["url"].startswith("https://") and len(f["sha256"]) == 64 and f["taille"] > 0 for f in lot)
    for m in choisir(24, cat).values():  # les gros fichiers des modèles ont une empreinte
        assert all(f.get("sha256") for f in m["fichiers"] if f["taille"] > 10**6), m["id"]
    with tempfile.TemporaryDirectory() as d:
        d = Path(d).resolve()
        assert "accent" in verifier_avant(Path("D:/vidéo"), choisir(6, cat)) and "court" in verifier_avant("D:/" + "a" * 80, choisir(6, cat))
        systeme = d / "System32"
        systeme.mkdir()
        for nom in ("msvcp140.dll", "vcruntime140_1.dll"):
            (systeme / nom).touch()
        # chemin court inventé (rien n'est créé : mkdir est remplacé) pour ne pas buter sur la limite de longueur
        with patch("tempfile.TemporaryFile", side_effect=PermissionError), patch.object(Path, "mkdir"):
            assert verifier_avant(Path("D:/essai_refus"), choisir(6, cat), systeme=d).startswith(REFUS)
        assert "Visual C++" in verifier_avant("C:/x", choisir(6, cat), systeme=d / "absent")
        assert lire_dossier("d:/Outils/Moteur/")[0] == Path("D:/Outils/Moteur") and lire_dossier(str(d / "x" / "y"), [d / "x"])[0] is None
        for mauvais in ("", "D:", "D:\\", "Moteur", "\\\\serveur\\x", "D:\\a\\..\\b", "D:\\a:b", str(d)):
            assert lire_dossier(mauvais, [d / "donnees"])[0] is None, mauvais
        assert lire_dossier(str(ICI.parent / "moteur"))[0] is None
        assert lire_dossier(r"D:\Outils\NUL.txt")[0] is None
        (d / "perso").mkdir(), (d / "perso" / "photo.jpg").write_text("x"), (d / "perso" / ETAPES).write_text('{"autre": 1}')
        assert "autre chose" in verifier_avant(d / "perso", choisir(6, cat))
        z = d / "a.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("tools/python.exe", "x"), f.writestr("autre/b", "y")
        _extraire(z, d / "s", lambda n: n[6:] if n.startswith("tools/") else None)
        assert [p.name for p in (d / "s").iterdir()] == ["python.exe"]
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("../dehors.txt", "x")
        try:
            _extraire(z, d / "t")
            raise AssertionError("une archive a pu écrire ailleurs")
        except RuntimeError:
            assert not (d / "dehors.txt").exists()
        copier_code(d / "code")
        assert (d / "code" / "worker" / "runtime.py").is_file() and not gere(d / "code") and not a_mettre_a_jour(d / "code")
        vue = choisir(6, cat)["vue"]
        _ecrire(d / "code" / MARQUE, {"signature": "ancienne", "modeles": {"vue": vue["id"]}})
        assert a_mettre_a_jour(d / "code")
        modele = d / "code" / "models" / "native-vision" / "models" / vue["id"] / vue["fichiers"][0]["nom"]
        manque = fichiers_manquants(d / "code")
        assert modele in manque and d / "python312" / "python.exe" in manque
        modele.parent.mkdir(parents=True)
        modele.touch()
        assert modele not in fichiers_manquants(d / "code")
        _ecrire(d / "amd" / "code" / MARQUE, {"signature": signature("amd"), "profil": "amd", "modeles": {k: m["id"] for k, m in amd.items()}})
        manque = {p.parent.name + "/" + p.name for p in fichiers_manquants(d / "amd" / "code")}
        assert {"bin/llama-server.exe", "bin_images/llama-server.exe", "qwen3-asr-1.7b-gguf/Qwen3-ASR-1.7B-Q8_0.gguf"} <= manque and not a_mettre_a_jour(d / "amd" / "code")
        sens = next(m for m in cat if m["role"] == "sens")  # version légère : une archive de llama.cpp + le modèle de sens, rien d'autre
        _ecrire(d / "pc" / "code" / MARQUE, {"signature": signature("potato"), "profil": "potato", "modeles": {"sens": sens["id"]}})
        assert len(fichiers_manquants(d / "pc" / "code")) == 2 and not a_mettre_a_jour(d / "pc" / "code")
        for sig, vieux in ((POTATO_AVANT_0941, False), ("autre", True)):  # une version légère de la 0.9.40 n'a rien à retélécharger
            _ecrire(d / "pc" / "code" / MARQUE, {"signature": sig, "profil": "potato", "modeles": {"sens": sens["id"]}})
            assert a_mettre_a_jour(d / "pc" / "code") == vieux
        _ecrire(d / "pc" / "code" / MARQUE, {"signature": POTATO_AVANT_0941, "modeles": {"vue": vue["id"]}})
        assert a_mettre_a_jour(d / "pc" / "code")  # carte NVIDIA : le moteur corrigé est à prendre
        def faux(entree, ou, avance):  # « télécharge » sans Internet : une archive avec llama-server.exe, un fichier de modèle
            for f in entree["fichiers"]:
                cible = Path(ou) / ("" if entree["id"] == "programmes" else entree["id"]) / ("programmes" if entree["id"] == "programmes" else "") / f["nom"]
                cible.parent.mkdir(parents=True, exist_ok=True)
                if f["nom"].endswith(".zip"):
                    with zipfile.ZipFile(cible, "w") as z:
                        z.writestr("llama-server.exe", "x")
                else:
                    cible.touch()
        essai = d.drive + "/argoveil_essai_potato"
        try:
            r = installer_potato(essai, faux)
            assert r["profil"] == "potato" and not fichiers_manquants(Path(essai) / "code") and not (Path(essai) / "telechargements").exists()
        finally:
            shutil.rmtree(essai, ignore_errors=True)
        def coupe(entree, ou, avance):
            avance(1, 2)
        try:
            installer(d.drive + "/argoveil_essai_arret", choisir(6, cat), coupe, arret=lambda: True)
            raise AssertionError("l'arrêt n'a pas été vu")
        except Arret:
            shutil.rmtree(d.drive + "/argoveil_essai_arret", ignore_errors=True)
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    else:
        print(__doc__)
