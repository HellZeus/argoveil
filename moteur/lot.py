from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from pathlib import Path
import json
import msvcrt
import os
import sys
from time import perf_counter, sleep
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))  # lancé avec -I : le dossier du script n'est pas dans le chemin
import base_lot as base
import file
from media import audio_windows, slice_wave
from native_vision import NativeVision
from runtime import LocalRuntime, model_locks, validate_visual
from timestamps import audio_context, utterances

LOT = Path(os.environ["CYCLE_TRAVAIL"])
SORTIES = Path(os.environ["CYCLE_ANALYSES"])
LISTE_ACTIVE = LOT / "ids_actifs.txt"
IDS = (LISTE_ACTIVE if LISTE_ACTIVE.is_file() else LOT / "ids.txt").read_text(encoding="utf-8-sig").split()
TOTAL = len(IDS)
START = perf_counter()
FENETRE = LOT / "fenetre.json"
# Secondes de calcul et secondes de vidéo mesurées, pour estimer la durée de chaque étape.
VITESSE = {"Transcription": [0.0, 0.0], "Images": [0.0, 0.0], "Découpage des images": [0.0, 0.0],
           "Changements d'écran": [0.0, 0.0]}
ERREURS = {}
PAR_TOUR = 3


def mmss(ms):
    sec = int(ms) // 1000
    return f"{sec//60:02}:{sec%60:02}"


def resume_image(item):
    summary = item.get("summary") or item.get("description") or item.get("visualDescription")
    return summary or json.dumps({k: v for k, v in item.items() if k not in {"debut_ms", "fin_ms"}}, ensure_ascii=False)


def lignes_texte_ecran(images, minute):
    """Section .md « Texte lu à l'écran » : le texte recopié de l'écran pour chaque groupe d'images, mot pour mot."""
    lignes = [f"- {minute(i['debut_ms'] // 1000 * 1000)} " + " | ".join(i["screenText"])
              for i in images if isinstance(i.get("screenText"), list) and any(i["screenText"])]
    return ["", "## Texte lu à l'écran", "", *lignes] if lignes else []


def lignes_description(texte):
    """Section .md « Description de la vidéo » : le texte de l'auteur, sans les lignes de mots-dièse, 4000 caractères au plus."""
    lignes = [" ".join(l.split()) for l in texte.splitlines()]
    lignes = [l for l in lignes if l and not all(m.startswith("#") for m in l.split())]
    texte = "\n".join(f"- {l}" for l in lignes)
    if len(texte) > 4000:
        texte = texte[:4000].rsplit("\n", 1)[0][:4000]
    return ["", "## Description de la vidéo", "", *texte.split("\n")] if texte else []


def fenetre(identifier, phase, duree_ms, transcript=(), images=(), fait=0, total=0, debut=None):
    """Écrit fenetre.json, lu par analyse_continue\\fenetre_analyse.ps1 (même format sur le portable)."""
    calcul, video = VITESSE[phase]
    ratio = calcul / video if video else (0.25 if phase == "Transcription" else 1.0)
    titre = LOT / f"{identifier}.titre.txt"
    with suppress(Exception):
        lot = json.loads((LOT / "progression.json").read_text(encoding="utf-8"))
        donnees = {
            "machine": "PC", "id": identifier, "url": base.source_video(identifier),
            "titre": titre.read_text(encoding="utf-8").strip() if titre.is_file() else identifier,
            "duree_s": round(duree_ms / 1000), "phase": phase, "fait": fait, "total": total,
            "estime_s": round(duree_ms / 1000 * ratio), "ecoule_s": round(perf_counter() - debut) if debut else 0,
            "transcription": [f"{mmss(e['startMs'])}  {e['text']}" for e in transcript],
            "images": [f"{mmss(i['debut_ms'])}  {resume_image(i)}" for i in images], "etapes": base.ETAPES.get(identifier, {}),
            "lot": {"finis": lot.get("finis", 0), "total": lot.get("total", 0), "reste_s": lot.get("reste_s", 0)}}
        json_save(FENETRE, donnees)
        direct(donnees)


DIRECT = None  # pas de page réseau dans le logiciel
_dernier_direct = [0.0]


def direct(donnees):
    """une page réseau montre le détail en direct, comme la fenêtre du PC (toutes les 5 s au plus)."""
    if perf_counter() - _dernier_direct[0] < 5 and donnees["fait"] != donnees["total"]:
        return
    _dernier_direct[0] = perf_counter()
    leger = {**donnees, "transcription": donnees["transcription"][-15:], "images": donnees["images"][-6:],
             "maj": datetime.now().isoformat(timespec="seconds")}
    if DIRECT is None:
        return
    with suppress(Exception):  # partage absent : l'analyse continue quand même
        tmp = DIRECT.with_suffix(".tmp")
        tmp.write_text(json.dumps(leger, ensure_ascii=False), encoding="utf-8")
        tmp.replace(DIRECT)


def json_save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    for _ in range(35):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            sleep(0.02)
    raise PermissionError(f"Ecriture indisponible : {path}")


def regrouper(identifier):
    # Fenêtre seulement : d'où vient la vidéo et en combien de temps (si la copie du partage rate, elle est téléchargée).
    debut, deja = perf_counter(), (LOT / f"{identifier}.mp4").exists()
    origine = "déjà là" if deja else "partage réseau" if base.video_partage(identifier) else "téléchargée"
    source = base.get_short(identifier)
    base.ETAPES.setdefault(identifier, {}).update(video_s=round(perf_counter() - debut), video_origine=origine)
    audio, paths, frames, end, _, _ = base.prepare(source, identifier)
    return audio, paths, frames, end


def decoupage(identifier, debut):
    """la fenêtre suit le découpage en images (sur une longue vidéo, rien ne bougeait pendant 20 min)."""
    dossier = LOT / identifier
    with suppress(Exception):
        total = max(1, round(((dossier / "audio.wav").stat().st_size - 44) / 32000))  # wav 16 kHz mono 16 bits
        fait = min(total, sum(1 for _ in (dossier / base.CLE_IMAGES).glob("s*.jpg")))
        phase = "Découpage des images" if fait < total else "Changements d'écran"
        fenetre(identifier, phase, total * 1000, fait=fait, total=total, debut=debut)


def attendre_preparation(identifier, job):
    debut = perf_counter()
    while True:
        try:
            return job.result(timeout=3)
        except TimeoutError:
            decoupage(identifier, debut)


def entrees(identifier, paths, frames):
    dossier = LOT / identifier
    return {"cle_images": base.CLE_IMAGES,
            "images": [dict(f, fichier=p.relative_to(dossier).as_posix()) for f, p in zip(frames, paths)]}


def images_a_jour(identifier):
    """Son transcrit de la vidéo, avec ses images refaites si elles viennent d'une ancienne extraction."""
    fichier = LOT / "audio" / f"{identifier}.json"
    audio = json.loads(fichier.read_text(encoding="utf-8"))
    if audio.get("cle_images") != base.CLE_IMAGES:
        # Son déjà transcrit avec l'ancienne extraction : on garde le son, on refait les images.
        paths, frames = base.images(base.get_short(identifier), LOT / identifier, audio["duree_ms"])
        audio.update(entrees(identifier, paths, frames))
        json_save(fichier, audio)
    return audio


def retranscrire(engine, identifier, audio, end):
    transcript, words = [], []
    debut = perf_counter()
    fenetres = list(audio_windows(end, 60, 1))
    fenetre(identifier, "Transcription", end, total=len(fenetres), debut=debut)
    if (audio.parent / "sans_son").exists():
        return transcript, words  # vidéo sans son : rien à transcrire, on passe aux images
    ENSEMBLE = 6  # fenêtres transcrites ensemble (essai du 12/12 : 2,3 fois plus rapide, mêmes mots)
    for g in range(0, len(fenetres), ENSEMBLE):
        groupe = fenetres[g:g + ENSEMBLE]
        parts = [audio.with_name(f"audio_{g + j:03}.wav") for j in range(len(groupe))]
        try:
            for part, window in zip(parts, groupe):
                slice_wave(audio, part, window["startMs"], window["endMs"])
            try:
                sorties = [utterances(r, w) for r, w in
                           zip(engine.transcribe_many(parts, context=""), groupe)]
            except (ValueError, KeyError):
                sorties = []  # en cas d'échec du lot groupé : l'ancienne méthode, fenêtre par fenêtre
                for part, window in zip(parts, groupe):
                    for tentative in range(2):
                        try:
                            sorties.append(utterances(engine.transcribe(part, attempt=tentative,
                                                                        context=""), window))
                            break
                        except (ValueError, KeyError):
                            if tentative:
                                raise
            for entries, selected in sorties:
                transcript.extend(entries)
                words.extend(selected)
        finally:
            for part in parts:
                with suppress(OSError):
                    part.unlink()
        fenetre(identifier, "Transcription", end, transcript, fait=g + len(groupe), total=len(fenetres), debut=debut)
    VITESSE["Transcription"][0] += perf_counter() - debut
    base.ETAPES.setdefault(identifier, {})["transcription_s"] = round(perf_counter() - debut)
    VITESSE["Transcription"][1] += end / 1000
    return transcript, words


def rapport(identifier, audio, workers):
    folder = LOT / identifier
    transcript = audio["transcription"]
    frames = audio["images"]
    # Reprise : chaque groupe d'images décrit est gardé tout de suite ; après une pause (jeu), on repart du suivant.
    partiel = folder / f"images_partiel_{base.CLE_IMAGES}.json"
    try:
        images = json.loads(partiel.read_text(encoding="utf-8")) if partiel.is_file() else []
    except ValueError:
        images = []
    debut = perf_counter()
    groupes = -(-len(frames) // base.TAILLE_GROUPE)
    base.ETAPES.setdefault(identifier, {}).update(nb_images=len(frames), taille_groupe=base.TAILLE_GROUPE,
                                                  nb_changements=sum(Path(f["fichier"]).name.startswith("c") for f in frames))
    fenetre(identifier, "Images", audio["duree_ms"], transcript, total=groupes, debut=debut)
    for start in range(len(images) * base.TAILLE_GROUPE, len(frames), base.TAILLE_GROUPE):
        group = frames[start:start+base.TAILLE_GROUPE]
        paths = [folder / frame["fichier"] for frame in group]
        context = audio_context(transcript, group[0]["startMs"], group[-1]["endMs"])
        for tentative in range(2):
            try:
                result = workers.observe(paths, group, context, attempt=tentative)
                observation = validate_visual(result["observation"])
                break
            except (ValueError, RuntimeError, TimeoutError):
                if tentative:
                    raise
        images.append({"debut_ms": group[0]["startMs"], "fin_ms": group[-1]["endMs"], **observation})
        json_save(partiel, images)
        fenetre(identifier, "Images", audio["duree_ms"], transcript, images, fait=len(images), total=groupes, debut=debut)
    VITESSE["Images"][0] += perf_counter() - debut
    base.ETAPES[identifier]["images_s"] = round(perf_counter() - debut)
    fin_images = perf_counter()
    VITESSE["Images"][1] += audio["duree_ms"] / 1000
    url = base.source_video(identifier)
    def minute(ms):
        sec = ms // 1000
        return f"{sec//60:02}:{sec%60:02}"
    data = {"id": identifier, "url": url, "duree_ms": audio["duree_ms"],
            "transcription": transcript, "mots": audio["mots"], "images": images}
    lines = [f"# Analyse vidéo {identifier}", "", f"[Vidéo]({url})", "", "## Transcription", ""]
    lines.extend(f"- {minute(item['startMs'])} {item['text']}" for item in transcript)
    lines.extend(("", "## Images", ""))
    for item in images:
        lines.append(f"- {minute(item['debut_ms'])} {resume_image(item)}")
    lines.extend(lignes_texte_ecran(images, minute))  # commandes et valeurs lues à l'écran
    description = LOT / f"{identifier}.description"
    if description.is_file():
        lines.extend(lignes_description(description.read_text(encoding="utf-8", errors="replace")))
    (SORTIES / f"{identifier}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    json_save(SORTIES / f"{identifier}.json", data)
    partiel.unlink(missing_ok=True)
    base.ETAPES[identifier]["rapport_s"] = round(perf_counter() - fin_images)
    fenetre(identifier, "Images", audio["duree_ms"], transcript, images, fait=len(images), total=groupes, debut=debut)


def main():
    if not TOTAL or len(set(IDS)) != TOTAL:
        raise ValueError("Liste vide ou avec doublons")
    SORTIES.mkdir(parents=True, exist_ok=True)
    interm = LOT / "audio"
    interm.mkdir(exist_ok=True)
    preexistants = {i for i in IDS if (interm / f"{i}.json").is_file()}
    transcrits = len(preexistants)
    termines = sum((SORTIES / f"{i}.json").is_file() for i in IDS)
    erreurs = ERREURS  # gardées d'un tour à l'autre : une vidéo en échec n'est pas retentée dans le même lot (reprise.py s'en charge)
    locks = model_locks(base.CONFIG)
    audio_debut = perf_counter()
    photo_debut = audio_debut
    audio_nouveau = 0
    photo_nouveau = 0

    def statut(phase, video="", fin=False):
        maintenant = perf_counter()
        audio_s = (maintenant-audio_debut)/audio_nouveau if audio_nouveau else 13
        image_s = (maintenant-photo_debut)/photo_nouveau if photo_nouveau else 22
        if fin:
            reste = 0
        elif phase == "Images":
            reste = max(0, transcrits-termines)*image_s
        else:
            reste = max(0, TOTAL-transcrits)*audio_s + max(0, TOTAL-termines)*22
        donnees = {"phase": phase, "video": video, "audio": transcrits, "finis": termines,
                   "total": TOTAL, "erreurs": len(erreurs), "reste_s": round(reste),
                   "temps_s": round(maintenant-START), "termine": fin, "tour": tour}
        json_save(LOT / "progression.json", donnees)

    # 3 vidéos au plus par tour (son des 3, puis images des 3), même avec une longue liste.
    tour = [i for i in IDS if not (SORTIES / f"{i}.json").is_file() and i not in erreurs][:PAR_TOUR]
    a_transcrire = [i for i in tour if i not in preexistants]
    pending_ids = iter(a_transcrire)
    queue = deque()
    def avancer(pool):
        item = next(pending_ids, None)
        if item is not None:
            queue.append((item, pool.submit(regrouper, item)))

    statut("Préparation")
    if a_transcrire:
        # Deux tâches CPU maximum. Le premier fichier arrive pendant le chargement GPU.
        with ThreadPoolExecutor(max_workers=2) as pool:
            for _ in range(4):
                avancer(pool)
            asr = LocalRuntime(base.CONFIG, locks)
            try:
                statut("Chargement transcription", queue[0][0] if queue else "")
                asr.load("asr")
                while queue:
                    identifier, job = queue.popleft()
                    avancer(pool)
                    statut("Transcription", identifier)
                    try:
                        audio, paths, frames, end = attendre_preparation(identifier, job)
                        transcript, words = retranscrire(asr, identifier, audio, end)
                        json_save(interm / f"{identifier}.json", {"duree_ms": end, "transcription": transcript,
                                                                 "mots": words, **entrees(identifier, paths, frames)})
                        transcrits += 1
                        audio_nouveau += 1
                    except Exception as exc:
                        erreurs[identifier] = f"Transcription ou préparation : {exc}"
                        traceback.print_exc(file=base.log)
                    statut("Transcription", identifier)
            finally:
                asr.unload()
    photo_debut = perf_counter()
    a_decrire = [i for i in tour if (interm / f"{i}.json").is_file() and i not in erreurs]
    if a_decrire:
        statut("Chargement images", a_decrire[0])
        worker = NativeVision(base.CONFIG, locks["vision"]["native"])
        # images de la vidéo suivante préparées sur le processeur pendant que la carte graphique
        # décrit la vidéo en cours ; une seule d'avance, et refaite normalement si la préparation a échoué.
        pool = ThreadPoolExecutor(max_workers=1)
        suivant = pool.submit(images_a_jour, a_decrire[0])
        try:
            worker.start()
            for k, identifier in enumerate(a_decrire):
                statut("Images", identifier)
                try:
                    try:
                        audio = suivant.result()
                    except Exception:
                        print(f"{identifier} : préparation d'avance ratée, refaite normalement", file=base.log)
                        traceback.print_exc(file=base.log)
                        audio = None
                    if k + 1 < len(a_decrire):
                        suivant = pool.submit(images_a_jour, a_decrire[k+1])
                    audio = audio or images_a_jour(identifier)
                    rapport(identifier, audio, worker)
                    base.supprimer_partage(identifier)
                    termines += 1
                    photo_nouveau += 1
                    erreurs.pop(identifier, None)
                except Exception as exc:
                    erreurs[identifier] = f"Analyse des images : {exc}"
                    traceback.print_exc(file=base.log)
                statut("Images", identifier)
        finally:
            worker.close()
            pool.shutdown()
    json_save(SORTIES / "bilan_lot.json", {"total": TOTAL, "analyses_completes": termines, "erreurs": erreurs})
    # « termine » seulement à la sortie du processus (voir finir) : sinon la fenêtre se fermerait entre deux tours.
    statut("Terminé" if termines == TOTAL else "Fini avec erreurs")


def absorber(attente=60):
    """Flux continu : passe les liens de ajouts\\ dans la liste active, sans relancer le processus.
    Attend jusqu'à 60 s (deux tours de la garde) qu'un lien arrive ; False = rien de nouveau, le lot s'arrête."""
    global IDS, TOTAL
    limite = perf_counter() + attente
    while not (demandes := file.ajouts()) and len(file.actifs()) == TOTAL:
        if perf_counter() > limite:
            return False
        sleep(5)
    liste = file.actifs()
    nouveaux = list(dict.fromkeys(p.stem for p in demandes if p.stem not in liste))
    if nouveaux:
        temporaire = LOT / "ids_actifs.tmp"
        temporaire.write_text("\n".join(liste + nouveaux) + "\n", encoding="utf-8")
        temporaire.replace(LISTE_ACTIVE)
        print(f"Ajout à la suite (même lot) : {', '.join(nouveaux)}", file=file.LOG)
    for demande in demandes:
        demande.unlink(missing_ok=True)
    IDS = liste + nouveaux
    TOTAL = len(IDS)
    return True


def reste():
    return any(not (SORTIES / f"{i}.json").is_file() and i not in ERREURS for i in IDS)


def finir():
    etat = json.loads((LOT / "progression.json").read_text(encoding="utf-8"))
    json_save(LOT / "progression.json", {**etat, "termine": True})


if __name__ == "__main__":
    verrou = (LOT / "lot.lock").open("a+b")
    verrou.seek(0)
    msvcrt.locking(verrou.fileno(), msvcrt.LK_NBLCK, 1)
    try:
        main()
        # tours de 3 jusqu'au bout de la liste, puis attente des liens de la garde
        while (LISTE_ACTIVE.is_file() and absorber(attente=0)) or reste() or (LISTE_ACTIVE.is_file() and absorber()):
            main()
        finir()
    except Exception:
        traceback.print_exc(file=base.log)
        json_save(LOT / "progression.json", {"phase": "Arrêt sur erreur", "termine": True,
                  "total": TOTAL, "audio": 0, "finis": 0, "erreurs": 1, "reste_s": 0,
                  "temps_s": round(perf_counter()-START), "video": "Consulter calcul.log"})





