"""Détection de ce qui doit mettre le logiciel en pause : un jeu, un programme choisi par la personne,
une fenêtre en plein écran, la carte graphique prise par un autre programme, ou les heures réglées.
Lit seulement : ne ferme et ne touche à rien.  Test : python -I garde.py test"""
import ctypes
import json
import re
import subprocess
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
JEUX = re.compile(r"steamapps\\common|\\Epic Games\\|RobloxPlayerBeta|\\XboxGames\\|Riot Games|GOG Galaxy\\Games|"
                  r"Ubisoft Game Launcher\\games|\\EA Games\\|\\\.minecraft\\|Minecraft\.Windows|javaw\.exe$|"
                  r"\\Overwatch\\|\\Diablo|\\World of Warcraft|\\Hearthstone|\\StarCraft|\\Call of Duty|yuzu|ryujinx|cemu|dolphin|pcsx2|rpcs3", re.I)
# Boutiques et lanceurs qui restent ouverts en arrière-plan : ce ne sont pas des jeux
LANCEURS = re.compile(r"\\Epic Games\\(Launcher|Epic Online Services)\\|\\Riot Games\\Riot Client\\|\\Battle\.net\\", re.I)
# Fenêtres en plein écran qui ne sont pas des jeux
PAS_JEU = {"explorer", "shellexperiencehost", "lockapp", "brave", "chrome", "msedge", "firefox", "opera", "vlc",
           "mpv", "claude", "mstsc", "applicationframehost", "searchhost", "startmenuexperiencehost", "textinputhost"}
# Programmes qui utilisent la carte graphique sans être un jeu
GPU_NORMAL = PAS_JEU | {"dwm", "csrss", "nvcontainer", "nvidia app", "nvidia overlay", "discord", "steamwebhelper",
                        "llama-server", "python", "pythonw", "ffmpeg", "msedgewebview2", "system"}

k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32


def processus():
    """[(pid, chemin complet)] de tous les processus lisibles (rapide : pas de PowerShell)."""
    tableau = (wintypes.DWORD * 4096)()
    taille = wintypes.DWORD()
    k32.K32EnumProcesses(tableau, ctypes.sizeof(tableau), ctypes.byref(taille))
    res = []
    for pid in tableau[: taille.value // 4]:
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            continue
        tampon, n = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        if k32.QueryFullProcessImageNameW(h, 0, tampon, ctypes.byref(n)):
            res.append((pid, tampon.value))
        k32.CloseHandle(h)
    return res


def plein_ecran():
    """Nom du programme au premier plan s'il couvre tout l'écran sans barre de titre, sinon ''."""
    h = u32.GetForegroundWindow()
    if not h or (u32.GetWindowLongW(h, -16) & 0x00C00000) == 0x00C00000:
        return ""
    r = wintypes.RECT()
    if not u32.GetWindowRect(h, ctypes.byref(r)):
        return ""
    ecran = u32.MonitorFromWindow(h, 2)

    class INFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]
    info = INFO()
    info.cbSize = ctypes.sizeof(INFO)
    u32.GetMonitorInfoW(ecran, ctypes.byref(info))
    m = info.rcMonitor
    if r.left > m.left or r.top > m.top or r.right < m.right or r.bottom < m.bottom:
        return ""
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    nom = next((Path(c).stem for p, c in processus() if p == pid.value), "")
    return "" if nom.lower() in PAS_JEU else nom


_gpu = [0.0, []]


def gpu_autres(seuil=40):
    """Programmes (hors liste normale) qui utilisent plus de `seuil` % de la carte graphique. Relu toutes les 15 s."""
    if time.time() - _gpu[0] < 15:
        return _gpu[1]
    _gpu[0] = time.time()
    try:
        sortie = subprocess.run(["powershell", "-NoProfile", "-Command",
                                 # classe WMI : même nom dans toutes les langues de Windows, contrairement aux compteurs
                                 "Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine | "
                                 "Where-Object { $_.Name -like '*engtype_3D' -and $_.UtilizationPercentage -gt 1 } | "
                                 "ForEach-Object { \"$($_.Name)|$($_.UtilizationPercentage)\" }"],
                                capture_output=True, text=True, errors="replace", timeout=20, creationflags=SANS_FENETRE).stdout
    except (OSError, subprocess.TimeoutExpired):
        return _gpu[1]
    par_pid = {}
    for ligne in sortie.splitlines():
        m = re.search(r"pid_(\d+)_.*\|([\d.,]+)", ligne)
        if m:
            par_pid[int(m[1])] = par_pid.get(int(m[1]), 0) + float(m[2].replace(",", "."))
    noms = dict(processus())
    _gpu[1] = [Path(noms.get(p, "?")).stem for p, u in par_pid.items()
               if u >= seuil and Path(noms.get(p, "?")).stem.lower() not in GPU_NORMAL]
    return _gpu[1]


# Logiciels de 3D, de montage et de dessin : pas des jeux, un petit échange avec le serveur ne les gêne pas
CREATION = {"blender", "resolve", "adobe premiere pro", "afterfx", "photoshop", "maya", "3dsmax", "cinema 4d", "houdini", "houdinifx", "krita", "kdenlive"}


def creation(raison):
    """Vrai si la seule raison de la pause est un logiciel de création qui prend la carte graphique."""
    debut, _, noms = raison.partition(" : ")
    return debut == "carte graphique prise par" and all(n.lower() in CREATION for n in noms.split(", "))


def dans_les_heures(heures, maintenant=None):
    maintenant = (maintenant or datetime.now()).strftime("%H:%M")
    debut, fin = heures.get("debut", "00:00"), heures.get("fin", "23:59")
    return debut <= maintenant <= fin if debut <= fin else (maintenant >= debut or maintenant <= fin)


def raison_pause(reglages, pause_main=False):
    """Pourquoi il faut être en pause, ou '' si on peut travailler."""
    if pause_main:
        return "pause demandée"
    if not dans_les_heures(reglages.get("heures", {})):
        return "en dehors des heures choisies"
    choisis = {p.lower().removesuffix(".exe") for p in reglages.get("pause_programmes", [])}
    for _, chemin in processus():
        if JEUX.search(chemin) and not LANCEURS.search(chemin):
            return f"jeu lancé : {Path(chemin).stem}"
        if Path(chemin).stem.lower() in choisis:
            return f"programme choisi : {Path(chemin).stem}"
    if (n := plein_ecran()):
        return f"plein écran : {n}"
    if (autres := gpu_autres()):
        return f"carte graphique prise par : {', '.join(autres)}"
    return ""


def test():
    assert dans_les_heures({"debut": "22:00", "fin": "06:00"}, datetime(2026, 1, 1, 23, 0))
    assert not dans_les_heures({"debut": "22:00", "fin": "06:00"}, datetime(2026, 1, 1, 12, 0))
    assert dans_les_heures({}, datetime(2026, 1, 1, 12, 0))
    assert JEUX.search(r"C:\Program Files (x86)\Steam\steamapps\common\Game\game.exe")
    assert not JEUX.search(r"C:\Windows\explorer.exe")
    jeu = lambda c: bool(JEUX.search(c) and not LANCEURS.search(c))  # noqa: E731
    assert not jeu(r"C:\Program Files (x86)\Battle.net\Battle.net.exe") and not jeu(r"C:\ProgramData\Battle.net\Agent\Agent.9922\Agent.exe")
    assert not jeu(r"C:\Program Files (x86)\Epic Games\Launcher\Portal\Binaries\Win64\EpicGamesLauncher.exe") and not jeu(r"C:\Riot Games\Riot Client\RiotClientServices.exe")
    assert jeu(r"C:\Program Files (x86)\World of Warcraft\_retail_\Wow.exe") and jeu(r"D:\Epic Games\Fortnite\Fortnite.exe") and jeu(r"C:\Riot Games\VALORANT\live\VALORANT.exe")
    assert raison_pause({}, pause_main=True) == "pause demandée"
    assert creation("carte graphique prise par : blender") and not any(map(creation, (
        "", "carte graphique prise par : blender, AION2", "carte graphique prise par : ?", "jeu lancé : blender", "programme choisi : blender", "plein écran : blender", "pause demandée")))
    debut = time.time()
    r = raison_pause({})
    print(f"test ok : raison actuelle = {r!r}, en {time.time() - debut:.1f} s, {len(processus())} processus lus")


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["test"]:
        test()
    else:
        print(json.dumps(raison_pause({}), ensure_ascii=False))
