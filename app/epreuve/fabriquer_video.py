"""Fabrique la vidéo d'épreuve du banc d'essai : 20 s, fond uni, 5 textes à l'écran connus (4 s chacun)
et une voix de synthèse Windows. Rien n'est stocké : la vidéo est refaite à chaque premier banc.

  fabriquer(dossier)            -> {"video", "segments", "voix", "ffmpeg"}
  extraire_images(video, dossier) -> [(chemin_jpg, texte_attendu), ...]  (10 images, une toutes les 2 s)
Utilise seulement le processeur (libx264) : la carte graphique reste libre.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

DUREE = 20
TEXTES = ["/gamerule keepInventory true", "/time set day", "/difficulty peaceful",
          "/give @s diamond 64", "max-players=20"]
VOIX = ("Voici cinq commandes. D'abord, gamerule keepInventory true. Ensuite, time set day. "
        "Puis difficulty peaceful. Puis give diamond. Enfin, le réglage max-players égale vingt.")
POLICE = "C\\:/Windows/Fonts/arial.ttf"
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def trouver_ffmpeg():
    """CYCLE_FFMPEG, puis le PATH, puis un ffmpeg.exe sous le dossier du lecteur de vidéos (CYCLE_YT2MD)."""
    for c in (os.environ.get("CYCLE_FFMPEG"), shutil.which("ffmpeg")):
        if c and Path(c).is_file():
            return str(c)
    racine = os.environ.get("CYCLE_YT2MD")
    if racine:
        for p in Path(racine).rglob("ffmpeg.exe"):
            return str(p)
    raise FileNotFoundError("ffmpeg introuvable (ni CYCLE_FFMPEG, ni PATH, ni dans le lecteur de vidéos)")


def _ffmpeg(ffmpeg, args, cwd=None, delai=300):
    r = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-y", *args], cwd=cwd, capture_output=True,
                       text=True, timeout=delai, creationflags=SANS_FENETRE)
    if r.returncode:
        raise RuntimeError("ffmpeg a échoué : " + r.stderr.strip()[-400:])


def fabriquer_voix(dossier):
    """Voix par System.Speech (PowerShell). Renvoie le .wav, ou None si la synthèse n'est pas disponible."""
    txt, wav = Path(dossier) / "voix.txt", Path(dossier) / "voix.wav"
    txt.write_text(VOIX, encoding="utf-8")
    script = ("$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; "
              "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.SetOutputToWaveFile($env:VOIX_WAV); "
              "$s.Speak([IO.File]::ReadAllText($env:VOIX_TXT,[Text.Encoding]::UTF8)); $s.Dispose()")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
                           env={**os.environ, "VOIX_TXT": str(txt), "VOIX_WAV": str(wav)}, capture_output=True, timeout=120,
                           creationflags=SANS_FENETRE)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return wav if r.returncode == 0 and wav.is_file() and wav.stat().st_size > 1000 else None


def fabriquer(dossier, ffmpeg=None):
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg or trouver_ffmpeg()
    pas = DUREE // len(TEXTES)
    segments, filtres = [], []
    for i, t in enumerate(TEXTES):
        (dossier / f"t{i}.txt").write_text(t, encoding="utf-8")  # fichier texte : pas d'échappement à faire
        segments.append({"debut": i * pas, "fin": (i + 1) * pas, "texte": t})
        filtres.append(f"drawtext=fontfile='{POLICE}':textfile=t{i}.txt:fontsize=64:fontcolor=white:"
                       f"x=(w-text_w)/2:y=(h-text_h)/2:enable='between(t,{i * pas},{(i + 1) * pas})'")
    wav = fabriquer_voix(dossier)
    audio = ["-i", str(wav)] if wav else ["-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono"]
    video = dossier / "video_epreuve.mp4"
    _ffmpeg(ffmpeg, ["-f", "lavfi", "-i", f"color=c=0x1b3a5c:s=1280x720:r=25:d={DUREE}", *audio,
                     "-vf", ",".join(filtres), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-af", "apad", "-t", str(DUREE), str(video)], cwd=dossier)
    return {"video": str(video), "segments": segments, "voix": bool(wav), "ffmpeg": ffmpeg}


def extraire_images(video, dossier, ffmpeg=None, segments=None):
    """10 images (t = 1, 3, 5 ... 19 s) en 960 px de large, avec le texte attendu pour chacune."""
    ffmpeg = ffmpeg or trouver_ffmpeg()
    segments = segments or [{"debut": i * DUREE // len(TEXTES), "fin": (i + 1) * DUREE // len(TEXTES), "texte": t}
                            for i, t in enumerate(TEXTES)]
    res = []
    for k in range(DUREE // 2):
        t = 2 * k + 1
        p = Path(dossier) / f"image_{k:02d}.jpg"
        _ffmpeg(ffmpeg, ["-ss", str(t), "-i", str(video), "-frames:v", "1", "-vf", "scale=960:-2", "-q:v", "3", str(p)])
        res.append((str(p), next(s["texte"] for s in segments if s["debut"] <= t < s["fin"])))
    return res


if __name__ == "__main__":
    d = Path(sys.argv[1] if len(sys.argv) > 1 else "essai_video")
    r = fabriquer(d)
    print(r["video"], "voix :", r["voix"])
