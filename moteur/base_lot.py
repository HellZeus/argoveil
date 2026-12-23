from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter, sleep
import traceback
from urllib.parse import urlparse

import numpy as np

# Logiciel du cycle : dossiers donnés par app/travailleur.py (aucun chemin écrit en dur).
lot = Path(os.environ["CYCLE_TRAVAIL"])
lot.mkdir(parents=True, exist_ok=True)
root = Path(os.environ["CYCLE_YT2MD"])
sys.path.insert(0, str(root / "worker"))
os.environ["HF_HOME"] = str(root / "models" / ".hub")
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["TOKENIZERS_PARALLELISM"] = "false"
os.environ["PYTHONUTF8"] = "1"
log = (lot / "calcul.log").open("w", encoding="utf-8", buffering=1)
sys.stdout = sys.stderr = log

from native_vision import NativeVision
from runtime import LocalRuntime, model_locks, validate_visual
from timestamps import audio_context, utterances


def _json(chemin):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


_son = _json(root / "models" / "models.lock.json").get("models", {}).get("asr", {})  # une petite carte a un modèle de son plus léger
CONFIG = {
    "visionGguf": _json(os.environ.get("CYCLE_REGLAGES", "")).get("modele_gguf") or "Qwen3.5-9B-Q4_K_M.gguf",
    "device": "cuda:0", "visionBackend": "llama_cpp", "ffmpegBinary": "ffmpeg",
    "visionQuantization": "nf4", "visionMaxPixels": 1600 * 1024,  # les images ordinaires restent à 393 216 points (TAILLE) ; une relecture en a besoin de plus
    "visionMaxNewTokens": 4096,
    "modelsDir": str(root / "models"), "nativeVisionDir": str(root / "models/native-vision"),
    "cacheDir": str(lot), "asrModel": _son.get("modelId") or "Qwen/Qwen3-ASR-1.7B-hf", "asrCompile": False,
    "asrLanguage": "auto", "asrAlignerModel": "Qwen/Qwen3-ForcedAligner-0.6B-hf",
    "visionModel": "Qwen/Qwen3.5-9B",
}


def status(step, detail):
    temp = lot / "progression.tmp"
    temp.write_text(f"{step}|{detail}", encoding="utf-8")
    for attempt in range(40):
        try:
            os.replace(temp, lot / "progression.txt")
            return
        except PermissionError:
            if attempt == 39:
                print(f"Progression indisponible : {detail}", file=log)
            else:
                sleep(0.025)


def run(args, timeout=90, capture=False):
    try:
        r = subprocess.run(list(map(str, args)), timeout=timeout, encoding="utf-8", errors="replace",
                           stdout=subprocess.PIPE if capture else log, stderr=subprocess.PIPE,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        log.write(e.stderr.decode("utf-8", "replace") if isinstance(e.stderr, bytes) else e.stderr or "")
        raise
    log.write(r.stderr or "")
    r.check_returncode()  # l'erreur garde le message de l'outil : cause() le met dans le bilan
    return r.stdout


def cause(exc):
    """Ce que dit l'outil qui a échoué (yt-dlp, ffmpeg), avant le nom de la commande : la fenêtre en tire une phrase claire."""
    lignes = [l.strip() for l in str(getattr(exc, "stderr", None) or "").splitlines() if l.strip()]
    dite = next((l for l in reversed(lignes) if "ERROR" in l), lignes[-1] if lignes else "")
    return f"{dite[:300]} | {exc}" if dite else str(exc)


def source_video(identifier):
    lien = lot / "liens" / f"{identifier}.txt"
    if lien.is_file():
        return lien.read_text(encoding="utf-8").strip()
    return f"https://www.youtube.com/watch?v={identifier}"


TAILLE_GROUPE = 2  # images par groupe pour l'analyse (2 : tout le texte de l'écran est lu ; à 5, il en manquait) ; la fenêtre la lit dans fenetre.json
PARTAGE_VIDEOS = None  # pas de partage réseau dans le logiciel


def video_partage(identifier):
    """Vidéo téléchargée d'avance par un partage ; elle porte son nom final seulement une fois complète."""
    if PARTAGE_VIDEOS is None:
        return None
    try:
        for source in PARTAGE_VIDEOS.glob(f"{identifier}.*"):
            if source.stem == identifier and source.suffix.lower() in {".mp4", ".webm", ".mkv", ".mov"}:
                return source
    except OSError:
        pass  # partage injoignable : on télécharge comme avant
    return None


def copier_partage(identifier, path):
    source = video_partage(identifier)
    if source is None:
        return False
    temporaire = path.with_name(f"{identifier}.copie.tmp")
    try:
        shutil.copyfile(source, temporaire)
        if temporaire.stat().st_size != source.stat().st_size:
            raise OSError(f"copie incomplète de {source}")
        temporaire.replace(path)
        print(f"{identifier} : vidéo copiée depuis le partage ({source.name})", file=log)
        return True
    except OSError:
        traceback.print_exc(file=log)
        temporaire.unlink(missing_ok=True)
        return False  # téléchargement normal


def supprimer_partage(identifier):
    """Rendu fini : le PC efface la copie du partage de cette vidéo, et seulement elle."""
    source = video_partage(identifier)
    if source is not None:
        try:
            source.unlink()
            print(f"{identifier} : copie du partage supprimée ({source.name})", file=log)
        except OSError:
            traceback.print_exc(file=log)


def garder_description(identifier):
    """Description écrite par l'auteur (souvent les commandes exactes) -> <id>.description. Jamais bloquant : sans elle, l'analyse continue."""
    fichier = lot / f"{identifier}.description"
    if fichier.exists():
        return
    try:
        texte = run([Path(sys.executable).with_name("python.exe"), "-X", "utf8", "-m", "yt_dlp", "--no-playlist", "--skip-download",
                     "--ignore-no-formats-error", "--retries", "1", "--print", "%(description|)s", source_video(identifier)],
                    timeout=60, capture=True)
        fichier.write_text(texte or "", encoding="utf-8")  # vide aussi : pas redemandée
    except (OSError, subprocess.SubprocessError):
        traceback.print_exc(file=log)


def telecharger(args, essais=4):
    """YouTube refuse parfois un téléchargement au hasard (403), puis l'accepte : 3 nouveaux essais. Toute autre erreur remonte tout de suite."""
    for reste in reversed(range(essais)):
        debut = Path(log.name).stat().st_size
        try:
            return run(args, timeout=300, capture=True)
        except subprocess.CalledProcessError:
            with open(log.name, "rb") as f:
                f.seek(debut)
                if not reste or b"HTTP Error 403" not in f.read():
                    raise
            sleep(2)


def get_short(identifier):
    path = lot / f"{identifier}.mp4"
    if not path.exists() and not copier_partage(identifier, path):
        node = root.parent / "node" / "node.exe"  # moteur JavaScript de YouTube, s'il est installé à côté
        url = source_video(identifier)
        format_video = "bv*[ext=mp4][height<=1280]+ba[ext=m4a]/b[ext=mp4]/b"
        try:
            titre = telecharger([Path(sys.executable).with_name("python.exe"), "-m", "yt_dlp", "--no-playlist",
                                 "--print", "after_move:%(title)s", "--js-runtimes", f"node:{node}",
                                 "--retries", "2", "--fragment-retries", "2", "-f", format_video,
                                 "--merge-output-format", "mp4", "--remux-video", "mp4", "-o",
                                 lot / f"{identifier}.%(ext)s", url])
        except subprocess.CalledProcessError:
            if "instagram.com" not in url:
                raise
            titre = carrousel(identifier, url, path)
        if titre and titre.strip():
            (lot / f"{identifier}.titre.txt").write_text(titre.strip(), encoding="utf-8")
    if (urlparse(source_video(identifier)).hostname or "") in ("tiktok.com", "www.tiktok.com", "vm.tiktok.com", "m.tiktok.com"):
        image_fixe(identifier, path)
    garder_description(identifier)
    return path


def image_fixe(identifier, path):
    """Publication TikTok en photos : seul le son est donné. On y ajoute l'image de couverture, la seule que TikTok fournit."""
    if run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=index",
            "-of", "csv=p=0", path], capture=True).strip():
        return
    dossier = lot / f"{identifier}_photos"
    dossier.mkdir(exist_ok=True)
    run([Path(sys.executable).with_name("python.exe"), "-m", "yt_dlp", "--no-playlist", "--ignore-no-formats-error",
         "--write-thumbnail", "--skip-download", "--convert-thumbnails", "jpg",
         "-o", dossier / "couverture.%(ext)s", source_video(identifier)], timeout=300)
    couverture = next(iter(sorted(dossier.glob("couverture.jp*g"))), None)  # « .jpeg » quand TikTok donne déjà ce format
    if not couverture:
        raise ValueError("Publication TikTok en photos sans image téléchargeable")
    complet = dossier / "complet.mp4"
    run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-loop", 1, "-framerate", 1, "-i", couverture, "-i", path,
         "-map", "0:v", "-map", "1:a", "-vf",
         "scale=1080:1350:force_original_aspect_ratio=decrease,pad=1080:1350:(ow-iw)/2:(oh-ih)/2",
         "-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", "-c:a", "copy", "-shortest", complet], timeout=300)
    complet.replace(path)


def carrousel(identifier, url, path):
    """Publication Instagram en photos (pas de vidéo) : diaporama muet de 3 s par image."""
    dossier = lot / f"{identifier}_photos"
    dossier.mkdir(exist_ok=True)
    titre = run([Path(sys.executable).with_name("python.exe"), "-m", "yt_dlp", "--no-playlist",
                 "--ignore-no-formats-error", "--write-thumbnail", "--skip-download", "--no-simulate", "--convert-thumbnails", "jpg",
                 "--print", "%(title)s", "-o", dossier / "%(playlist_index)02d.%(ext)s", url],
                timeout=300, capture=True)
    if not list(dossier.glob("*.jpg")):
        raise ValueError("Publication Instagram sans vidéo ni image téléchargeable")
    run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-framerate", "1/3", "-i", dossier / "%02d.jpg",
         "-vf", "scale=1080:1350:force_original_aspect_ratio=decrease,pad=1080:1350:(ow-iw)/2:(oh-ih)/2,fps=1",
         "-c:v", "h264_nvenc", "-pix_fmt", "yuv420p", path], timeout=300)
    return "Carrousel de photos : " + (titre.strip().splitlines() or [""])[0]


def prepare(source, name):
    began = perf_counter()
    folder = lot / name
    folder.mkdir(exist_ok=True)
    audio = folder / "audio.wav"
    duration = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=noprint_wrappers=1:nokey=1", source], capture=True))
    end = round(duration * 1000)
    # 90 s ne suffisait pas pour une vidéo de 33 min (AV1) ; le délai suit la durée.
    delai = 90 + duration
    sans_son = folder / "sans_son"
    if run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
            "-of", "csv=p=0", source], capture=True).strip():
        sans_son.unlink(missing_ok=True)
        run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", source,
             "-map", "0:a:0", "-vn", "-af", "aresample=16000:async=1:first_pts=0", "-ac", 1,
             "-c:a", "pcm_s16le", audio], timeout=delai)
    else:
        # Vidéo sans piste son : silence de même durée, la transcription est sautée (voir lot.retranscrire).
        sans_son.touch()
        run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono",
             "-t", duration, "-c:a", "pcm_s16le", audio], timeout=delai)
    paths, frames = images(source, folder, end)
    signature = hashlib.sha256(audio.read_bytes() + b"".join(p.read_bytes() for p in paths)).hexdigest()
    return (audio, paths, frames, end, signature, perf_counter()-began)


# Durées et compteurs par vidéo, lus par lot.fenetre (n'entrent pas dans les rendus).
ETAPES = {}

# Clé du cache des images (sous-dossier de la vidéo) : la changer refait les images, jamais le son.
CLE_IMAGES = "scene3"
GRILLE = 30           # images par seconde parcourues pour chercher les changements
TAILLE = "scale='trunc(iw*min(1,sqrt(393216/(iw*ih)))/2)*2':-2"  # 836x470 en largeur, 470x836 en hauteur : la taille que Qwen recevait déjà
ECART = 6             # 0,2 s sur la grille : plus près d'une image gardée, on n'ajoute rien
SEUIL = 0.02          # part de l'écran qui change (cases de 32 px) ; à 4 %, 2 écrans stables manquaient sur 8 vidéos, à 2 % aucun
COUPE = 0.30          # au-delà : changement de plan ou nouvelle capture, gardé même s'il bouge encore
FIXE = 4              # écart moyen d'une case de 8 px au-delà duquel l'image n'est plus la même (un point ajouté à une commande compte)
FIXE_MS = 5000        # une image est quand même lue toutes les 5 s
STABLE = 0.005        # 0,2 s plus tard l'écran ne bouge plus : nouveau texte ou objet, pas un geste


def ecart_ecran(image, ref, marge=2):
    """Part des cases 8x8 (32 px en 640) qui changent, en tolérant un déplacement de 2 px (tête, bouche)."""
    hauteur, largeur = image.shape
    centre = image[marge:-marge, marge:-marge]
    diff = np.min([np.abs(centre - ref[marge+dy:hauteur-marge+dy, marge+dx:largeur-marge+dx])
                   for dy in range(-marge, marge+1) for dx in range(-marge, marge+1)], axis=0)
    h, w = diff.shape[0] // 8 * 8, diff.shape[1] // 8 * 8
    return (diff[:h, :w].reshape(h // 8, 8, w // 8, 8).mean(axis=(1, 3)) > 20).mean()


def changements(source, delai):
    """Numéros d'image (grille de 30/s) où l'écran change vraiment, en plus de l'image de chaque seconde."""
    largeur, hauteur = 160, 284
    lecteur = subprocess.Popen(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(source), "-an", "-vf",
                                f"fps={GRILLE},scale={largeur}:{hauteur}:flags=area,format=gray", "-f", "rawvideo", "-"],
                               stdout=subprocess.PIPE, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
    gardes, attente, ref, dernier, n = [], deque(), None, 0, 0

    def examiner():
        # attente[0] = image n ; attente[k] = image n+k (jusqu'à la seconde suivante comprise)
        nonlocal ref, dernier, n
        image, prochaine = attente.popleft(), (n // GRILLE + 1) * GRILLE
        apres = attente[prochaine - n - 1] if prochaine - n - 1 < len(attente) else None
        suite = attente[5] if len(attente) > 5 else None
        if n % GRILLE == 0:  # image de la seconde, toujours gardée (comme avant)
            ref, dernier = image, n
        elif n - dernier >= ECART and prochaine - n >= ECART:
            score = ecart_ecran(image, ref)
            # Utile seulement si l'image de la seconde suivante ne montre pas déjà la même chose.
            if score > SEUIL and (apres is None or ecart_ecran(image, apres) > SEUIL) and (
                    score > COUPE or (suite is not None and ecart_ecran(suite, image) < STABLE)):
                gardes.append(n)
                ref, dernier = image, n
        n += 1

    while len(brut := lecteur.stdout.read(largeur * hauteur)) == largeur * hauteur:
        attente.append(np.frombuffer(brut, np.uint8).reshape(hauteur, largeur).astype(np.int16))
        if len(attente) > GRILLE:  # assez d'avance pour voir la seconde suivante
            examiner()
    while attente:
        examiner()
    if lecteur.wait(timeout=delai):
        raise RuntimeError("ffmpeg : lecture des changements d'écran impossible")
    return gardes


def marquer_fixes(chemins, frames):
    """« fixe » : même image que la dernière à lire, au bruit de la compression près : Qwen ne la relit pas."""
    from PIL import Image  # livré avec le moteur
    ref = garde = None
    for chemin, frame in zip(chemins, frames):
        with Image.open(chemin) as image:
            gris = np.asarray(image.convert("L"), dtype=np.int16)
        gris = gris[:gris.shape[0] // 8 * 8, :gris.shape[1] // 8 * 8]
        if ref is not None and frame["startMs"] - garde < FIXE_MS and gris.shape == ref.shape and (
                np.abs(gris - ref).reshape(gris.shape[0] // 8, 8, -1, 8).mean(axis=(1, 3)).max() <= FIXE):
            frame["fixe"] = True
        else:
            ref, garde = gris, frame["startMs"]


def images(source, folder, end):
    """1 image par seconde (comme avant) + chaque vrai changement d'écran, chacune à son instant réel."""
    dossier = folder / CLE_IMAGES
    dossier.mkdir(parents=True, exist_ok=True)
    delai = 90 + end / 1000
    t0 = perf_counter()
    run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", source, "-an", "-vf",
         f"fps={GRILLE},select='not(mod(n,{GRILLE}))',{TAILLE}", "-fps_mode", "vfr",  # même grille que changements()
         "-frames:v", math.ceil(end / 1000), dossier / "s%05d.jpg"], timeout=delai)
    liste = [(i * 1000, p) for i, p in enumerate(sorted(dossier.glob("s*.jpg"))) if i * 1000 < end]
    if not liste:
        raise ValueError("Aucune image extraite")
    t1 = perf_counter()
    ajouts = [n for n in changements(source, delai) if n * 1000 // GRILLE < end]
    t2 = perf_counter()
    for ancien in dossier.glob("c*.jpg"):
        ancien.unlink()  # un essai précédent ne doit pas se mêler au compte
    if ajouts:
        filtre = dossier / "ajouts.txt"
        termes = [f"eq(n,{n})" for n in ajouts]
        # ffmpeg refuse une somme de plus de 100 termes (« Cannot allocate memory », 17jI955bGDw le 10/12) :
        # mêmes images, regroupées par 10 entre parenthèses (essayé jusqu'à 20 000 termes).
        while len(termes) > 10:
            termes = ["(" + "+".join(termes[k:k+10]) + ")" for k in range(0, len(termes), 10)]
        filtre.write_text(f"fps={GRILLE},select='" + "+".join(termes) + f"',{TAILLE}", encoding="utf-8")
        run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", source, "-an", "-/vf", filtre,
             "-fps_mode", "vfr", dossier / "c%05d.jpg"], timeout=delai)
        extraits = sorted(dossier.glob("c*.jpg"))[:len(ajouts)]
        if len(extraits) != len(ajouts):
            raise ValueError(f"Changements d'écran : {len(extraits)} images extraites pour {len(ajouts)}")
        liste += [(round(n * 1000 / GRILLE), p) for n, p in zip(ajouts, extraits)]
    liste.sort(key=lambda x: x[0])
    # État pour la fenêtre seulement : durées des étapes, nombre d'images et de changements.
    ETAPES.setdefault(folder.name, {}).update(changements_s=round(t2 - t1), extraction_s=round(t1 - t0 + perf_counter() - t2),
                                              nb_images=len(liste), nb_changements=len(ajouts))
    frames =[{"index": i, "startMs": ms, "endMs": liste[i+1][0] if i + 1 < len(liste) else min(ms + 1000, end),
               "ptsMs": ms} for i, (ms, _) in enumerate(liste)]
    marquer_fixes([p for _, p in liste], frames)
    ETAPES[folder.name]["nb_fixes"] = sum("fixe" in f for f in frames)
    return [p for _, p in liste], frames


def analyse(prepared, locks, step, title, key):
    audio, paths, frames, end, _, _ = prepared
    began = perf_counter()
    status(step, f"{title} · transcription RTX")
    transcriber = LocalRuntime(CONFIG, locks)
    try:
        result = transcriber.transcribe(audio)
    finally:
        transcriber.unload()
    window = {"startMs": 0, "endMs": end, "coreStartMs": 0, "coreEndMs": end, "index": 0}
    transcript, words = utterances(result, window)
    status(step, f"{title} · images RTX")
    vision = NativeVision(CONFIG, locks["vision"]["native"])
    observations = []
    try:
        vision.start()
        for start in range(0, len(frames), TAILLE_GROUPE):
            group = frames[start:start+TAILLE_GROUPE]
            observation = vision.observe(paths[start:start+TAILLE_GROUPE], group,
                                         audio_context(transcript, group[0]["startMs"], group[-1]["endMs"]))
            observations.append(validate_visual(observation["observation"]))
    finally:
        vision.close()
    (lot / f"analyse_{key}.json").write_text(
        json.dumps({"transcript": transcript, "words": words, "images": observations}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    return perf_counter()-began






