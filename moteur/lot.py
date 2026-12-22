from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from pathlib import Path
import json
import msvcrt
import shutil
import os
import sys
from time import perf_counter, sleep
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))  # lancé avec -I : le dossier du script n'est pas dans le chemin
import astra
import base_lot as base
import file
import runtime
import second_lecteur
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
REGLAGES = base._json(os.environ.get("CYCLE_REGLAGES", ""))
ATTENTE = {}  # réglage « astra_seul » : pourquoi les vidéos attendent ; le lot s'arrête là, Argoveil réessaie plus tard, jamais Qwen
ASTRA = []  # message d'échec d'Astra : une fois noté, le reste du lot passe par Qwen (pas de boucle d'essais)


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


def liberer(identifier):
    """Analyse rangée : la vidéo, son son et ses images ne servent plus. Sans ça, le disque se remplit vidéo après vidéo.
    Le titre, la description et la transcription restent (petits fichiers texte)."""
    (LOT / f"{identifier}.mp4").unlink(missing_ok=True)
    shutil.rmtree(LOT / identifier, ignore_errors=True)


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
            except (AttributeError, ValueError, KeyError):  # AttributeError : YT2MD d'origine, sans lecture groupée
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


TEXTES_PLEINS = {0: 120, 1: 12}  # limites de textes selon la tentative


def lire_tout():
    """120 textes au lieu de 20 et consigne de tout recopier, sans modifier runtime.py (il appartient à YT2MD). 2e tentative : limites d'origine, pour ne jamais perdre la vidéo."""
    origine = runtime.generation_schema

    def schema(attempt=0):
        s = origine(attempt)
        if not attempt:
            s["properties"]["screenText"]["maxItems"] = TEXTES_PLEINS[0]
        return s
    ancien = """Si les inscriptions dépassent les limites du schéma, retiens les principales et signale
explicitement cette sélection dans uncertainties. N'abrège pas une inscription en inventant sa suite."""
    if ancien not in runtime.SYSTEM_PROMPT:
        TEXTES_PLEINS[0] = origine(0)["properties"]["screenText"].get("maxItems", 20)
        return  # autre version de YT2MD : ses limites d'origine, jamais une panne
    runtime.SYSTEM_PROMPT = runtime.SYSTEM_PROMPT.replace(ancien, """Recopie TOUTES les inscriptions lisibles de TOUTES les captures, même petites, même affichées sur une seule capture,
en entier et dans l'ordre. Ne fais jamais de sélection. N'abrège pas une inscription en inventant sa suite.""")
    runtime.VISUAL_SCHEMA["properties"]["screenText"]["maxItems"] = TEXTES_PLEINS[0]
    runtime.generation_schema = schema


lire_tout()


def sans_demi_emoji(observation):
    """Un emoji coupé en deux par Qwen (\\ud83d seul) ne s'enregistre pas en UTF-8 : toute la vidéo était perdue."""
    return json.loads(json.dumps(observation, ensure_ascii=False).encode("utf-8", "replace").decode("utf-8"))


def decrire(workers, folder, group, transcript):
    """Décrit un groupe d'images. Liste de textes pleine = du texte a été laissé de côté : le groupe est relu en deux moitiés,
    jusqu'à une image seule."""
    paths = [folder / frame["fichier"] for frame in group]
    context = audio_context(transcript, group[0]["startMs"], group[-1]["endMs"])
    for tentative in range(2):
        try:
            observation = validate_visual(workers.observe(paths, group, context, attempt=tentative)["observation"])
            observation = sans_demi_emoji(observation)
            break
        except (ValueError, RuntimeError, TimeoutError):
            if tentative:
                raise
    if len(observation["screenText"]) >= TEXTES_PLEINS[tentative] and len(group) > 1:
        milieu = (len(group) + 1) // 2
        try:
            return (decrire(workers, folder, group[:milieu], transcript)
                    + decrire(workers, folder, group[milieu:], transcript))
        except (ValueError, RuntimeError, TimeoutError):
            traceback.print_exc(file=base.log)  # relecture ratée : la première lecture reste valable
    return [{"debut_ms": group[0]["startMs"], "fin_ms": group[-1]["endMs"], **observation}]


def rapport(identifier, audio, workers):
    folder = LOT / identifier
    transcript = audio["transcription"]
    frames = audio["images"]
    # Reprise : chaque groupe d'images décrit est gardé tout de suite ; après une pause (jeu), on repart du suivant.
    partiel = folder / f"images_partiel_{base.CLE_IMAGES}.json"
    try:
        faits, images = json.loads(partiel.read_text(encoding="utf-8")) if partiel.is_file() else (0, [])
    except ValueError:
        faits, images = 0, []
    debut = perf_counter()
    groupes = -(-len(frames) // base.TAILLE_GROUPE)
    base.ETAPES.setdefault(identifier, {}).update(nb_images=len(frames), taille_groupe=base.TAILLE_GROUPE,
                                                  nb_changements=sum(Path(f["fichier"]).name.startswith("c") for f in frames))
    fenetre(identifier, "Images", audio["duree_ms"], transcript, total=groupes, debut=debut)
    with ThreadPoolExecutor(max_workers=1) as pool:  # Windows lit sur le processeur pendant que Qwen lit sur la carte
        windows = pool.submit(second_lecteur.lire, base.get_short(identifier), frames, folder, 600 + audio["duree_ms"] / 500)
        for k in range(faits, groupes):  # un groupe plein peut donner plusieurs morceaux : on compte les groupes, pas les morceaux
            images.extend(decrire(workers, folder, frames[k*base.TAILLE_GROUPE:(k+1)*base.TAILLE_GROUPE], transcript))
            json_save(partiel, (k + 1, images))
            fenetre(identifier, "Images", audio["duree_ms"], transcript, images, fait=k + 1, total=groupes, debut=debut)
        try:
            base.ETAPES[identifier]["lignes_windows"] = second_lecteur.completer(images, windows.result())
        except Exception:  # complément seulement : la lecture de Qwen suffit pour rendre la vidéo
            print(f"{identifier} : second lecteur raté, lecture de Qwen seule", file=base.log)
            traceback.print_exc(file=base.log)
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
    fenetre(identifier, "Images", audio["duree_ms"], transcript, images, fait=groupes, total=groupes, debut=debut)


def buts_de(identifier):
    """Vidéo de la liste commune : son but à elle (voir connaissances.videos_communes) ; sinon ceux de la personne."""
    commune = base._json(Path(os.environ.get("CYCLE_DONNEES", "")) / "commune_videos.json").get(identifier)
    return {commune["theme"]: commune["but"]} if commune else REGLAGES.get("buts") or {}


def par_astra(identifier, audio):
    """Astra (Codex) regarde la vidéo et rend ses faits au format du tri : ils vont dans <id>.json, que le tri reprend sans Qwen.
    <id>.md garde seulement la transcription habituelle (et la description) : la vérification « dans la vidéo » s'appuie sur
    cette source indépendante d'Astra, jamais sur ses propres faits."""
    url = base.source_video(identifier)
    faits, notions = astra.analyser(base.get_short(identifier), LOT, buts_de(identifier))
    lines = [f"# Analyse vidéo {identifier}", "", f"[Vidéo]({url})", "", "## Transcription", ""]
    lines.extend(f"- {mmss(item['startMs'])} {item['text']}" for item in audio["transcription"])
    description = LOT / f"{identifier}.description"
    if description.is_file():
        lines.extend(lignes_description(description.read_text(encoding="utf-8", errors="replace")))
    json_save(SORTIES / f"{identifier}.json", {"id": identifier, "url": url, "moteur": "astra", "faits": faits, "notions": notions})
    (SORTIES / f"{identifier}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    base.supprimer_partage(identifier)
    with suppress(OSError):
        liberer(identifier)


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
    seul = REGLAGES.get("analyse") == "astra_seul"
    part = astra.part_gardee(REGLAGES, "quota_videos", astra.GARDE)  # choisi par la personne, pour « astra » et « astra_seul »

    def attendre(exc, identifier=""):
        ATTENTE.update(texte=str(exc), retour=exc.retour, video=identifier if exc.cause == "codex" else "")
        traceback.print_exc(file=base.log)
    if seul:  # quota regardé avant la transcription : une attente ne coûte rien
        try:
            astra.verifier_pret(part=part)
        except astra.Erreur as exc:
            attendre(exc)
            json_save(SORTIES / "bilan_lot.json", {"total": TOTAL, "analyses_completes": termines, "erreurs": erreurs, "astra_attente": ATTENTE})
            return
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
                        erreurs[identifier] = f"Transcription ou préparation : {base.cause(exc)}"
                        traceback.print_exc(file=base.log)
                    statut("Transcription", identifier)
            finally:
                asr.unload()
    photo_debut = perf_counter()
    a_decrire = [i for i in tour if (interm / f"{i}.json").is_file() and i not in erreurs]
    # Astra remplace la lecture des images (la transcription reste celle de ce PC) ; un échec : cette vidéo et la suite du lot par Qwen
    for identifier in a_decrire if seul else ():  # Astra seul : un échec fait attendre la suite, ou met cette vidéo de côté ; jamais Qwen
        statut("Astra", identifier)
        try:
            astra.verifier_pret(part=part)
            par_astra(identifier, json.loads((interm / f"{identifier}.json").read_text(encoding="utf-8")))
            termines += 1
        except Exception as exc:
            if isinstance(exc, astra.Erreur) and exc.cause != "video":
                attendre(exc, identifier)
                break
            erreurs[identifier] = f"Astra : {exc}"
            traceback.print_exc(file=base.log)
    if seul:
        a_decrire = []
    for identifier in list(a_decrire) if REGLAGES.get("analyse") == "astra" else ():
        if ASTRA:
            break
        statut("Astra", identifier)
        try:
            astra.verifier_pret(part=part)  # la même part du quota reste à la personne ; en dessous, Qwen prend la suite du lot
            par_astra(identifier, json.loads((interm / f"{identifier}.json").read_text(encoding="utf-8")))
            a_decrire.remove(identifier)
            termines += 1
        except Exception as exc:  # absent, pas connecté, sans quota, réponse illisible…
            ASTRA.append(f"Astra : {exc if isinstance(exc, astra.Erreur) else 'échec (détail dans calcul.log)'}. Les vidéos de ce lot sont analysées avec Qwen.")
            traceback.print_exc(file=base.log)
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
                    with suppress(OSError):
                        liberer(identifier)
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
    json_save(SORTIES / "bilan_lot.json", {"total": TOTAL, "analyses_completes": termines, "erreurs": erreurs, **({"astra": ASTRA[0]} if ASTRA else {}),
                                           **({"astra_attente": ATTENTE} if ATTENTE else {})})
    # « termine » seulement à la sortie du processus (voir finir) : sinon la fenêtre se fermerait entre deux tours.
    statut("Terminé" if termines == TOTAL else "Fini avec erreurs")


def absorber(attente=0):
    """Passe les liens déjà posés dans ajouts\\ dans la liste active, sans relancer le processus. False = rien de nouveau."""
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


def test_liberer():
    (LOT / "abcdefghijk" / "scene2").mkdir(parents=True, exist_ok=True)
    for f in ("abcdefghijk.mp4", "abcdefghijk.titre.txt", "abcdefghijk/audio.wav", "abcdefghijk/scene2/0001.jpg"):
        (LOT / f).write_bytes(b"x")
    liberer("abcdefghijk")
    assert not (LOT / "abcdefghijk.mp4").exists() and not (LOT / "abcdefghijk").exists() and (LOT / "abcdefghijk.titre.txt").exists()
    (LOT / "abcdefghijk.titre.txt").unlink()


def test_telecharger():
    """Refus 403 de YouTube : 3 nouveaux essais ; une vidéo supprimée échoue tout de suite."""
    vrais = base.run, base.sleep
    base.sleep = lambda s: None
    try:
        for erreurs, essais in ((["HTTP Error 403: Forbidden"] * 2, 3), (["HTTP Error 403: Forbidden"] * 9, 4), (["Video unavailable"], 1)):
            n = [0]

            def faux(args, timeout=90, capture=False):
                n[0] += 1
                if n[0] > len(erreurs):
                    return "titre"
                print(erreurs[n[0] - 1], file=base.log)
                raise base.subprocess.CalledProcessError(1, "x")
            base.run = faux
            try:
                assert base.telecharger(["x"]) == "titre" and essais == 3
            except base.subprocess.CalledProcessError:
                assert essais != 3
            assert n[0] == essais, (erreurs, n)
    finally:
        base.run, base.sleep = vrais


def test_image_fixe():
    """Publication TikTok en photos (son seul) : la couverture devient l'image ; une vraie vidéo n'est pas touchée."""
    vrai, video, appels = base.run, LOT / "_tiktok.mp4", []
    video.write_bytes(b"son")

    def faux(args, timeout=90, capture=False):
        appels.append(str(args[0]))
        if args[0] == "ffprobe":
            return pistes
        Path(args[-1] if args[0] == "ffmpeg" else LOT / "_tiktok_photos" / "couverture.jpeg").write_bytes(b"complet")
    base.run = faux
    try:
        pistes = "0\n"
        base.image_fixe("_tiktok", video)
        assert appels == ["ffprobe"] and video.read_bytes() == b"son"
        pistes = ""
        base.image_fixe("_tiktok", video)
        assert len(appels) == 4 and video.read_bytes() == b"complet"
    finally:
        base.run = vrai
        video.unlink()
        shutil.rmtree(LOT / "_tiktok_photos", ignore_errors=True)


def test_decrire():
    assert sans_demi_emoji({"t": ["a\ud83d", "é🚀"]}) == {"t": ["a?", "é🚀"]}
    TEXTES_PLEINS[0] = 20  # petite limite, pour essayer la relecture d'un groupe plein
    class Faux:
        """Qwen simulé : 8 textes par image, coupés à la limite du schéma ; panne possible sur un petit groupe."""
        def __init__(self, panne=0):
            self.panne, self.vus = panne, []

        def observe(self, paths, group, context, attempt=0):
            self.vus.append(len(group))
            if len(group) <= self.panne:
                raise RuntimeError("panne simulée")
            textes = [f"{g['startMs']}-{k}" for g in group for k in range(8)][:TEXTES_PLEINS[attempt]]
            return {"observation": {"title": "t", "visualDescription": "d", "screenText": textes, "uncertainties": []}}
    g = [{"startMs": i * 1000, "endMs": i * 1000 + 1000, "fichier": f"{i}.jpg"} for i in range(5)]
    r = decrire(Faux(), Path("."), g, [])
    assert {t for i in r for t in i["screenText"]} == {f"{i * 1000}-{k}" for i in range(5) for k in range(8)}  # rien de perdu
    assert [i["debut_ms"] for i in r] == sorted(i["debut_ms"] for i in r) and r[0]["debut_ms"] == 0 and r[-1]["fin_ms"] == 5000
    assert all(a["fin_ms"] == b["debut_ms"] for a, b in zip(r, r[1:]))
    f = Faux(panne=2)
    r = decrire(f, Path("."), g, [])
    assert r[0]["debut_ms"] == 0 and r[-1]["fin_ms"] == 5000 and sum(len(i["screenText"]) for i in r) >= 20  # panne : première lecture gardée
    f = Faux()
    assert len(decrire(f, Path("."), g[:2], [])) == 1 and f.vus == [2]  # liste pas pleine : une seule lecture, comme avant
    # arrêt au 3e groupe sur 4, puis reprise : les groupes déjà décrits ne sont pas refaits, rien ne manque
    import tempfile
    global LOT, SORTIES, fenetre
    with tempfile.TemporaryDirectory() as tmp:
        LOT = SORTIES = Path(tmp)
        (LOT / "v").mkdir()
        fenetre, base.source_video, base.get_short = lambda *a, **k: None, lambda i: "u", lambda i: "x.mp4"
        second_lecteur.lire = lambda *a: {0: ["une phrase entière lue seulement par Windows"], 250: ["une phrase entière lue seulement par Windows"]}
        images = [{"startMs": i * 1000, "endMs": i * 1000 + 1000, "fichier": f"{i}.jpg"} for i in range(4 * base.TAILLE_GROUPE)]
        audio = {"transcription": [], "images": images, "duree_ms": 8000, "mots": []}

        class Coupe(Faux):
            def observe(self, paths, group, context, attempt=0):
                if len(self.vus) >= 2:
                    raise KeyboardInterrupt
                return super().observe(paths, group, context, attempt)
        try:
            rapport("v", audio, Coupe())
            raise AssertionError("arrêt attendu")
        except KeyboardInterrupt:
            pass
        f = Faux()
        rapport("v", audio, f)
        md = (LOT / "v.md").read_text(encoding="utf-8")
        assert len(f.vus) == 2 and all(f"{i * 1000}-7" in md for i in range(len(images))), f.vus
        assert md.count("[lecteur 2] une phrase entière") == 1 and not list((LOT / "v").glob("images_partiel*"))
    TEXTES_PLEINS[0] = 120
    assert runtime.generation_schema(0)["properties"]["screenText"]["maxItems"] == 120
    assert runtime.generation_schema(1)["properties"]["screenText"]["maxItems"] == 12
    assert "Ne fais jamais de sélection" in runtime.SYSTEM_PROMPT
    print("test relecture des groupes pleins : ok")


def test_astra():
    """Réglage « astra » : transcription de ce PC, faits d'Astra dans <id>.json sans lecture des images par Qwen ; <id>.md = transcription
    seule (un fait inventé par Astra n'y est pas) ; échec = message clair, la vidéo passe par Qwen, Astra n'est plus essayé dans ce lot."""
    import tempfile
    global LOT, SORTIES, IDS, TOTAL, LocalRuntime, NativeVision, regrouper, retranscrire, rapport, model_locks
    garde = LOT, SORTIES, IDS, TOTAL, LocalRuntime, NativeVision, regrouper, retranscrire, rapport, model_locks, base.get_short, base.source_video, astra.analyser
    vrai_pret = astra.verifier_pret
    vus = []

    class FauxQwen:
        def __init__(self, *a):
            pass
        load = unload = start = close = lambda self, *a: None

    def faux_rapport(identifier, audio, worker):
        vus.append(identifier)
        json_save(SORTIES / f"{identifier}.json", {})
    try:
        with tempfile.TemporaryDirectory() as tmp:
            LOT = SORTIES = Path(tmp)
            REGLAGES.update(analyse="astra", buts={"srv": "serveur"})
            model_locks = lambda config: {"vision": {"native": None}}  # noqa: E731
            base.get_short, base.source_video = (lambda i: LOT / f"{i}.mp4"), (lambda i: f"https://x/{i}")
            LocalRuntime = NativeVision = FauxQwen
            regrouper = lambda i: (LOT / "a.wav", [], [], 9000)  # noqa: E731
            retranscrire = lambda engine, i, audio, end: ([{"startMs": 4000, "endMs": 6000, "text": "Installez Java 21."}], [])  # noqa: E731
            rapport = faux_rapport
            astra.verifier_pret = lambda part: None
            astra.analyser = lambda video, travail, buts: ([{"theme": "srv", "texte": "Inventé : Paper tourne sans Java.", "minutage": "01:04", "astra": "dit"}], [])
            IDS, TOTAL = ["v"], 1
            main()
            d, md = json.loads((LOT / "v.json").read_text(encoding="utf-8")), (LOT / "v.md").read_text(encoding="utf-8")
            assert d["moteur"] == "astra" and d["faits"][0]["astra"] == "dit" and "00:04 Installez Java 21." in md and "Inventé" not in md, md
            avant, os.environ["CYCLE_DONNEES"] = os.environ.get("CYCLE_DONNEES"), tmp
            (LOT / "commune_videos.json").write_text('{"v": {"theme": "java", "but": "régler Java"}}', encoding="utf-8")
            assert buts_de("v") == {"java": "régler Java"} and buts_de("w") == {"srv": "serveur"}  # liste commune : jamais les sujets de la personne
            os.environ.pop("CYCLE_DONNEES") if avant is None else os.environ.update(CYCLE_DONNEES=avant)
            assert not vus and "astra" not in json.loads((LOT / "bilan_lot.json").read_text(encoding="utf-8"))
            appels = []

            def absent(*a):
                appels.append(1)
                raise astra.Erreur("Codex introuvable sur ce PC")
            astra.analyser, IDS, TOTAL = absent, ["w", "x"], 2
            main()
            bilan = json.loads((LOT / "bilan_lot.json").read_text(encoding="utf-8"))
            assert appels == [1] and vus == ["w", "x"] and "Codex introuvable" in bilan["astra"] and not bilan["erreurs"], (appels, vus, bilan)
            # quota sous la part gardée : Astra n'est pas appelé, Qwen prend la vidéo
            def reserve(part):
                assert part == 35
                raise astra.Erreur("il reste 15 % de ton quota ChatGPT, gardés pour toi", "attendre", 99)
            ASTRA.clear()
            astra.verifier_pret, IDS, TOTAL, REGLAGES["quota_videos"] = reserve, ["y"], 1, 35
            main()
            REGLAGES.pop("quota_videos")
            bilan = json.loads((LOT / "bilan_lot.json").read_text(encoding="utf-8"))
            assert appels == [1] and vus == ["w", "x", "y"] and "reste 15 %" in bilan["astra"] and "astra_attente" not in bilan, (appels, vus, bilan)
            # « astra_seul » : jamais Qwen. Une vidéo illisible est mise de côté et la suite continue ; une panne ou le quota arrête le lot.
            ASTRA.clear()
            ERREURS.clear()
            vus.clear()
            REGLAGES["analyse"] = "astra_seul"
            bilan_ = lambda: json.loads((LOT / "bilan_lot.json").read_text(encoding="utf-8"))  # noqa: E731

            def selon(video, travail, buts):
                if video.stem != "k":
                    raise astra.Erreur(*{"i": ("Astra n'a pas pu lire la vidéo",), "p": ("erreur de Codex (panne)", "codex")}[video.stem])
                return [{"texte": "ok", "astra": "dit"}], []
            astra.analyser, astra.verifier_pret, IDS, TOTAL = selon, lambda part: parts.append(part), ["i", "k", "p"], 3
            REGLAGES["quota_videos"], parts = 35, []
            main()
            assert parts and set(parts) == {35}, parts  # la part choisie par la personne
            REGLAGES.pop("quota_videos")
            assert list(bilan_()["erreurs"]) == ["i"] and (LOT / "k.json").is_file() and not (LOT / "p.json").exists() and not vus, (bilan_(), vus)
            assert bilan_()["astra_attente"] == {"texte": "erreur de Codex (panne)", "retour": 0, "video": "p"}, bilan_()
            ATTENTE.clear()
            ERREURS.clear()

            def plus_de_quota(part):
                assert part == astra.GARDE
                raise astra.Erreur("il reste 12 % de ton quota ChatGPT, gardés pour toi", "attendre", 99)
            astra.verifier_pret, IDS, TOTAL = plus_de_quota, ["z"], 1
            main()
            assert bilan_()["astra_attente"] == {"texte": "il reste 12 % de ton quota ChatGPT, gardés pour toi", "retour": 99, "video": ""}
            assert not bilan_()["erreurs"] and not (LOT / "audio" / "z.json").exists() and not vus  # même pas transcrite
    finally:
        LOT, SORTIES, IDS, TOTAL, LocalRuntime, NativeVision, regrouper, retranscrire, rapport, model_locks, base.get_short, base.source_video, astra.analyser = garde
        REGLAGES.pop("analyse", None)
        ERREURS.clear()
        ASTRA.clear()
        ATTENTE.clear()
        astra.verifier_pret = vrai_pret
    print("test Astra : ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test_astra()
    test_liberer()
    test_telecharger()
    test_image_fixe()
    test_decrire()
    second_lecteur.test()
elif __name__ == "__main__":
    verrou = (LOT / "lot.lock").open("a+b")
    verrou.seek(0)
    msvcrt.locking(verrou.fileno(), msvcrt.LK_NBLCK, 1)
    try:
        main()
        # tours de 3 jusqu'au bout de la liste ; pas d'attente à la fin : Argoveil n'écrit jamais dans ajouts\
        # (une vidéo ajoutée pendant le lot va dans sa file et part au lot suivant), attendre 60 s ne servait à rien
        while not ATTENTE and ((LISTE_ACTIVE.is_file() and absorber(attente=0)) or reste()):
            main()
        finir()
    except Exception:
        traceback.print_exc(file=base.log)
        json_save(LOT / "progression.json", {"phase": "Arrêt sur erreur", "termine": True,
                  "total": TOTAL, "audio": 0, "finis": 0, "erreurs": 1, "reste_s": 0,
                  "temps_s": round(perf_counter()-START), "video": "Consulter calcul.log"})
        sys.exit(1)  # panne générale (chargement d'un modèle…) : le travailleur réessaie puis attend, sans boucler





