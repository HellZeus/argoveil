from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from pathlib import Path
import http.client
import json
import math
import msvcrt
import shutil
import os
import subprocess
import sys
import threading
from time import perf_counter, sleep
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parent))  # lancé avec -I : le dossier du script n'est pas dans le chemin
import astra
import base_lot as base
import file
import native_vision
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


def fenetre(identifier, phase, duree_ms, transcript=(), images=(), fait=0, total=0, debut=None, passe=0):
    """Écrit fenetre.json, lu par analyse_continue\\fenetre_analyse.ps1 (même format sur le portable)."""
    calcul, video = VITESSE[phase]
    ratio = calcul / video if video else (0.25 if phase == "Transcription" else 1.0)
    titre = LOT / f"{identifier}.titre.txt"
    with suppress(Exception):
        lot = json.loads((LOT / "progression.json").read_text(encoding="utf-8"))
        donnees = {
            "machine": "PC", "id": identifier, "url": base.source_video(identifier),
            "titre": titre.read_text(encoding="utf-8").strip() if titre.is_file() else identifier,
            "duree_s": round(duree_ms / 1000), "phase": phase, "fait": fait, "total": total, "passe": passe,  # passe : 1, 2 ou 3 pendant la relecture des écrans difficiles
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


def budget_voix(secondes, essai=0):
    """Signes que l'IA peut écrire. Le hindi en demande 16 à 20 par seconde de parole, le français moins de 12."""
    return runtime.ASR_MIN_NEW_TOKENS * (essai + 1) + math.ceil(secondes * 24)


runtime.asr_token_budget = budget_voix


class Voix(LocalRuntime):
    """Transcription qui ne recommence pas pour rien : 10 minutes en hindi prenaient 40 minutes."""

    def _recognize(self, clips, context, batch_size, attempt):
        if len(clips) > 1 and not attempt:
            try:
                return super()._recognize(clips, context, batch_size, 0)
            except (ValueError, RuntimeError):  # un morceau tourne en boucle, ou la mémoire manque : un par un
                traceback.print_exc(file=base.log)
            lus, entree, sortie = [], 0, 0
            for clip in clips:
                r, e, s = super()._recognize([clip], context, 1, 1)
                lus, entree, sortie = lus + r, entree + e, sortie + s
            return lus, entree, sortie
        return super()._recognize(clips, context, batch_size, 1)  # 1 : une boucle est retirée et le texte gardé

    def _restore_punctuation(self, samples, spans, recognized, aligned, context, attempt):
        """Pas de second décodage pour le hindi : 10 échecs sur 10 mesurés, une minute à chaque fois."""
        morceaux, lus, mots, jetons = [], [], [], 0
        for span, item, words in zip(spans, recognized, aligned):
            r = [span], [item], [words], 0
            if item["language"] not in ("Hindi", "hi"):
                r = super()._restore_punctuation(samples, *r[:3], context, attempt)
            morceaux, lus, mots, jetons = morceaux + r[0], lus + r[1], mots + r[2], jetons + r[3]
        return morceaux, lus, mots, jetons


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
            s["properties"]["screenText"]["items"]["maxLength"] = 480  # à 160, une longue phrase était coupée net (500 au plus, validate_visual)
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


def lectures(libre=None):
    """(groupes lus en même temps par la carte, jetons au plus par image). Trois vont 1,4 fois plus vite qu'un seul (RTX 2080 Ti).
    Il faut 300 Mo de plus par lecture, et 190 Mo pour relire une image en grand. Mémoire inconnue (carte AMD) : une seule. Deux à la fois sur une RX 5700 XT inventent le texte d'une image sur 24 (essai du 26/12/2026)."""
    if libre is None:
        try:
            libre = int(subprocess.run(["nvidia-smi", "-i", os.environ.get("CUDA_VISIBLE_DEVICES", "0"), "--query-gpu=memory.free",
                                        "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20,
                                       creationflags=subprocess.CREATE_NO_WINDOW).stdout)
        except (OSError, ValueError, subprocess.SubprocessError):
            return 1, 384
    return (3, 1600) if libre >= 7800 else (2, 1600) if libre >= 7400 else (1, 1600) if libre >= 7000 else (1, 384)


class Vision(NativeVision):
    """Moteur d'images d'origine, avec « lectures » demandes à la fois."""
    def __init__(self, config, lock):
        super().__init__(config, lock)
        self.verrou, self.local, self.lectures = threading.RLock(), threading.local(), 0
        self.jetons = 384

    def start(self):
        if not self.lectures:  # mesuré une fois : juste après un arrêt, la mémoire n'est pas encore rendue
            self.lectures, self.jetons = lectures()
        args = native_vision.SERVER_ARGS
        while True:
            args[args.index("-np") + 1], args[args.index("-c") + 1] = str(self.lectures), str(8192 * self.lectures)
            self.config = {**self.config, "visionMaxPixels": self.jetons * 1024}
            try:
                return super().start()
            except (RuntimeError, OSError):
                if (self.lectures, self.jetons) == (1, 384):
                    raise
                self.lectures, self.jetons = 1, 384  # plus assez de mémoire (un autre programme en a pris) : comme avant
                traceback.print_exc(file=base.log)

    def encode(self, paths, frames):
        with self.verrou:  # un seul fichier clip.mp4
            return super().encode(paths, frames)

    def observe(self, *args, **options):
        for dernier in (False, True):
            with self.verrou:
                avant = self.local.moteur = self.child
                self.local.relance = False
            try:
                return super().observe(*args, **options)
            except (OSError, AttributeError, http.client.HTTPException, native_vision.TransientVisionError) as error:  # AttributeError : child vide un instant
                connexion = not isinstance(error, native_vision.TransientVisionError)
                if connexion:  # coupée net : le moteur est tombé, ou une autre lecture bloquée l'a redémarré
                    self.restart()
                with self.verrou:
                    innocente = connexion or not self.local.relance and self.child is not avant
                if dernier or not innocente:
                    if connexion:
                        raise native_vision.TransientVisionError(f"Moteur vidéo natif coupé : {error}") from error
                    raise

    def restart(self):
        with self.verrou:
            if self.child is self.local.moteur:  # sinon une autre lecture l'a déjà redémarré
                super().restart()
                self.local.relance = True
            self.local.moteur = self.child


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


MANQUE = 8  # mots vus par Windows et jamais par Qwen qui font relire une image
CHARGE = 60  # mots différents vus par Windows : au-delà, l'écran est plein de petit texte (aucune image sur la plupart des 35 vidéos mesurées)


def agrandir(source, folder, frame, prefixe):
    grande = folder / f"{prefixe}_{frame['startMs']}.png"
    base.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{frame['startMs'] / 1000:.3f}", "-i", source, "-an", "-frames:v", 1,
              "-vf", "scale='trunc(iw*min(1,sqrt(1440000/(iw*ih)))/2)*2':-2", grande])
    return grande


def decrire_groupe(workers, identifier, folder, group, transcript, vus, fini):
    """Écran plein de petit texte : lu en grand dès le départ. À la taille ordinaire, Qwen devine : 73 % de mots justes au lieu de 92 %.
    « vus » : texte de Windows, rempli pendant la lecture ; « fini » : Windows a terminé ou échoué."""
    if workers.jetons >= 1600:
        instants = [second_lecteur.cle(f["startMs"]) for f in group]
        while not fini() and not all(ms in vus for ms in instants):
            sleep(0.1)
        if any(len(set(second_lecteur.mots(" ".join(vus.get(ms, ()))))) > CHARGE for ms in instants):
            grandes = []
            try:
                source = base.get_short(identifier)
                for frame in group:
                    grandes.append(agrandir(source, folder, frame, "grande"))
                return [{**i, "grande": True} for i in
                        decrire(workers, folder, [dict(f, fichier=g.name) for f, g in zip(group, grandes)], transcript)]
            except Exception:  # lecture ordinaire à la place
                traceback.print_exc(file=base.log)
            finally:
                for grande in grandes:
                    grande.unlink(missing_ok=True)
    return decrire(workers, folder, group, transcript)


def a_relire(frames, images, lus, essayes):
    """Images où Windows voit un texte que Qwen n'a lu nulle part dans la vidéo. Chaque mot ne fait relire qu'une image par passage."""
    vues, connus = second_lecteur.frequences(lus), set(second_lecteur.mots(" ".join(t for i in images for t in i["screenText"])))
    vus, choix = {}, []
    for frame in frames:
        manquants = {m for ligne in lus.get(second_lecteur.cle(frame["startMs"]), ()) if not second_lecteur.RATE.search(ligne)
                     for m in second_lecteur.mots(ligne) if vues[m] > 1 and m not in connus and m not in essayes}
        for m in manquants - vus.keys():
            vus[m] = bool(second_lecteur.get_close_matches(m, connus, 1, 0.75))  # même mot mal lu
        manquants = {m for m in manquants if not vus[m]}
        if len(manquants) >= MANQUE:
            choix.append(frame)
            essayes |= manquants
    return choix


def relire(workers, identifier, folder, frames, images, transcript, lus, avance=lambda fait, total, passe: None):
    """Qwen s'arrête parfois au milieu d'un écran plein, et un petit texte lui échappe : l'image est relue seule et plus grande.
    Deux passages : au second, seulement les mots encore absents. Puis les nombres et adresses que Windows ne voit pas à l'écran sont
    relus de la même façon ; ce que rien ne confirme est marqué « [lecteur 2] » (vérifié sur le web avec prudence).
    Rend le nombre d'images relues. Chaque relecture est gardée dans relu.json : après une pause (jeu), elle n'est pas refaite."""
    source, relues, garde, verrou = base.get_short(identifier), 0, folder / "relu.json", threading.Lock()
    try:
        faites = json.loads(garde.read_text(encoding="utf-8")) if garde.is_file() else {}
    except ValueError:
        faites = {}

    def toutes(passage, choix):
        """Les images choisies, relues en parallèle et rendues dans l'ordre."""
        with ThreadPoolExecutor(max_workers=workers.lectures) as pool:
            for k, lu in enumerate(pool.map(lambda f: une(passage, f), choix), 1):
                avance(k, len(choix), 3 if passage == "nombres" else passage + 1)
                yield lu

    def une(passage, frame):
        numero = f"{passage}-{frame['startMs']}"
        if numero in faites:
            return faites[numero]
        lu = lire_grande(frame)
        if lu:
            with verrou:
                faites[numero] = lu
                json_save(garde, faites)
        return lu

    def lire_grande(frame):
        grande = folder / f"relire_{frame['startMs']}.png"
        try:
            agrandir(source, folder, frame, "relire")
            return decrire(workers, folder, [dict(frame, fichier=grande.name)], transcript)
        except Exception:  # complément seulement : la première lecture reste valable
            traceback.print_exc(file=base.log)
            return []
        finally:
            grande.unlink(missing_ok=True)
    for passage in range(2):
        choix = a_relire(frames, images, lus, set())
        for frame, lu in zip(choix, toutes(passage, choix)):
            groupe = next(i for i in images if i["debut_ms"] <= frame["startMs"] < i["fin_ms"])
            deja = {second_lecteur.colle(t) for t in groupe["screenText"]}
            groupe["screenText"] = groupe["screenText"] + [t for i in lu for t in i["screenText"] if second_lecteur.colle(t) not in deja]
        relues += len(choix)
    if workers.jetons < 1600:  # relue à la même taille, l'image n'apprendrait rien sur un nombre trop petit
        return relues
    # nombres et adresses : seulement là où Windows lit bien l'écran (au moins MANQUE mots communs avec Qwen)
    entiers, doutes, choix, demandes = second_lecteur.precis(l for v in lus.values() for l in v), [], [], set()
    for groupe in images:
        lignes = [l for ms, v in lus.items() if groupe["debut_ms"] <= ms < groupe["fin_ms"] for l in v]
        if len(set(second_lecteur.mots(" ".join(lignes))) & set(second_lecteur.mots(" ".join(groupe["screenText"])))) < MANQUE:
            continue
        if not (d := second_lecteur.non_confirmes(groupe["screenText"], vu := second_lecteur.colle(" ".join(lignes)), entiers)):
            continue
        frame, precis = None, {p for ps in d.values() for p in ps}
        if precis - demandes:  # un nombre déjà relu dans un autre groupe ne l'est pas une seconde fois
            demandes |= precis
            douteux = set(second_lecteur.mots(" ".join(d)))  # une seule image : celle où Windows voit le plus de mots des lignes douteuses
            frame = max((f for f in frames if "fixe" not in f and groupe["debut_ms"] <= f["startMs"] < groupe["fin_ms"]),
                        key=lambda f: len(douteux & set(second_lecteur.mots(" ".join(lus.get(second_lecteur.cle(f["startMs"]), ()))))))
            choix.append(frame)
        doutes.append((groupe, d, precis, frame, vu))
    lectures_ = {f["startMs"]: [t for i in lu for t in i["screenText"]] for f, lu in zip(choix, toutes("nombres", choix))}
    relu = second_lecteur.precis(t for v in lectures_.values() for t in v)
    juges = {p for _, _, precis, f, _ in doutes if f and lectures_[f["startMs"]] for p in precis}  # relecture ratée : rien n'est jugé
    for groupe, d, _, frame, vu in doutes:
        neuves = lectures_[frame["startMs"]] if frame else []
        proche = second_lecteur.colle(" ".join(neuves))
        # une ligne n'est jamais effacée : non confirmée, elle est marquée, et la version relue s'ajoute
        sortie = [t if all(p in relu or p in proche or p not in juges for p in d.get(t, ())) else second_lecteur.marquer(t) for t in groupe["screenText"]]
        encore = second_lecteur.non_confirmes(neuves, vu + second_lecteur.colle(" ".join(groupe["screenText"])), entiers)  # vu une seule fois : douteux
        deja = {second_lecteur.colle(t.replace(second_lecteur.MARQUE, "")) for t in sortie}
        groupe["screenText"] = sortie + [second_lecteur.marquer(t) if t in encore else t for t in dict.fromkeys(neuves) if second_lecteur.colle(t) not in deja]
    return relues + len(choix)


def lire_windows(identifier, frames, folder, duree_ms, vus=None):
    """Texte lu par Windows, gardé pour ne pas le relire après une pause."""
    garde = folder / f"windows_{base.CLE_IMAGES}.json"
    vus = {} if vus is None else vus
    with suppress(OSError, ValueError):
        vus.update({int(ms): lignes for ms, lignes in json.loads(garde.read_text(encoding="utf-8")).items()})
        return vus
    with suppress(OSError, ValueError):  # lecture arrêtée en route par une pause
        partiel = folder / f"windows_partiel_{base.CLE_IMAGES}.json"
        vus.update({int(ms): lignes for ms, lignes in json.loads(partiel.read_text(encoding="utf-8")).items()})
    lus = second_lecteur.lire(base.get_short(identifier), frames, folder, 600 + duree_ms / 500, vus)
    if lus:
        json_save(garde, lus)
    return lus


def rapport(identifier, audio, workers):
    folder = LOT / identifier
    transcript = audio["transcription"]
    toutes = audio["images"]
    # Images qui répètent la précédente : pas lues, et la durée de l'image lue s'étend jusqu'à la suivante.
    frames = [dict(f) for f in toutes if "fixe" not in f]
    for frame, suivante in zip(frames, [*frames[1:], None]):
        frame["endMs"] = suivante["startMs"] if suivante else toutes[-1]["endMs"]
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
        vus, garde_vus = {}, debut
        windows = pool.submit(lire_windows, identifier, toutes, folder, audio["duree_ms"], vus)
        with ThreadPoolExecutor(max_workers=workers.lectures) as lecteurs:
            restants, en_cours = iter(range(faits, groupes)), deque()
            try:
                for k in range(faits, groupes):  # un groupe plein peut donner plusieurs morceaux : on compte les groupes, pas les morceaux
                    while len(en_cours) < workers.lectures and (n := next(restants, None)) is not None:
                        en_cours.append(lecteurs.submit(decrire_groupe, workers, identifier, folder,
                                                        frames[n*base.TAILLE_GROUPE:(n+1)*base.TAILLE_GROUPE], transcript, vus, windows.done))
                    images.extend(en_cours.popleft().result())
                    json_save(partiel, (k + 1, images))
                    if not windows.done() and perf_counter() - garde_vus > 60:  # une fois par minute : plus de 100 Mo sur une longue vidéo
                        json_save(folder / f"windows_partiel_{base.CLE_IMAGES}.json", dict(vus))
                        garde_vus = perf_counter()
                    fenetre(identifier, "Images", audio["duree_ms"], transcript, images, fait=k + 1, total=groupes, debut=debut)
            finally:
                for tache in en_cours:
                    tache.cancel()
        try:
            lus, debut_relire = windows.result(), perf_counter()
            try:
                base.ETAPES[identifier]["relues"] = relire(workers, identifier, folder, toutes, images, transcript, lus, lambda fait, total, passe: fenetre(
                    identifier, "Images", audio["duree_ms"], transcript, images, fait=fait, total=total, debut=debut, passe=passe))
            except Exception:  # les lignes de Windows sont ajoutées quand même
                traceback.print_exc(file=base.log)
            base.ETAPES[identifier]["relire_s"] = round(perf_counter() - debut_relire)
            base.ETAPES[identifier]["lignes_windows"] = second_lecteur.completer(images, lus)
        except Exception:  # complément seulement : la lecture de Qwen suffit pour rendre la vidéo
            print(f"{identifier} : second lecteur raté, lecture de Qwen seule", file=base.log)
            traceback.print_exc(file=base.log)
    base.ETAPES[identifier]["nb_grandes"] = sum(i.pop("grande", False) for i in images)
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
    for garde in (partiel, folder / "relu.json", folder / f"windows_{base.CLE_IMAGES}.json",
                  folder / f"windows_partiel_{base.CLE_IMAGES}.json"):
        garde.unlink(missing_ok=True)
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
            asr = Voix(base.CONFIG, locks)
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
        worker = Vision(base.CONFIG, locks["vision"]["native"])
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


def test_voix():
    """Hindi : une seule lecture ; une boucle ou un manque de mémoire : chaque morceau seul, une fois ; ponctuation : sauf en hindi."""
    appels, panne = [], [None]

    def reconnait(self, clips, context, batch_size, attempt):
        appels.append((len(clips), attempt))
        if panne[0] and len(clips) > 1:
            raise panne[0]
        return [{"text": c, "language": "Hindi"} for c in clips], 1, 2

    def ponctue(self, samples, spans, recognized, aligned, context, attempt):
        appels.append(recognized[0]["language"])
        return spans * 2, recognized * 2, aligned * 2, 5
    garde = LocalRuntime._recognize, LocalRuntime._restore_punctuation
    LocalRuntime._recognize, LocalRuntime._restore_punctuation = reconnait, ponctue
    try:
        v = Voix.__new__(Voix)
        assert (runtime.asr_token_budget(62), runtime.asr_token_budget(62, 1)) == (1552, 1616)
        assert [r["text"] for r in v._recognize(["a", "b"], "", 8, 0)[0]] == ["a", "b"] and appels == [(2, 0)]
        for panne[0] in (ValueError("boucle"), RuntimeError("mémoire")):
            appels.clear()
            lus, entree, sortie = v._recognize(["a", "b"], "", 8, 0)
            assert ([r["text"] for r in lus], entree, sortie) == (["a", "b"], 2, 4) and appels == [(2, 0), (1, 1), (1, 1)]
        appels.clear()
        v._recognize(["a"], "", 8, 0)
        assert appels == [(1, 1)]
        appels.clear()
        r = v._restore_punctuation(None, [1, 2, 3], [{"text": "", "language": x} for x in ("Hindi", "Dutch", None)], [[1], [2], [3]], "", 0)
        assert appels == ["Dutch", None] and r[0] == [1, 2, 2, 3, 3] and r[2] == [[1], [2], [2], [3], [3]] and r[3] == 10
    finally:
        LocalRuntime._recognize, LocalRuntime._restore_punctuation = garde


def test_decrire():
    assert sans_demi_emoji({"t": ["a\ud83d", "é🚀"]}) == {"t": ["a?", "é🚀"]}
    TEXTES_PLEINS[0] = 20  # petite limite, pour essayer la relecture d'un groupe plein
    class Faux:
        """Qwen simulé : 8 textes par image, coupés à la limite du schéma ; panne possible sur un petit groupe."""
        lectures, jetons = 1, 384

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
        # trois lectures à la fois : même ordre, rien de perdu ; une image fixe n'est pas lue ; relue pour ses mots, puis pour ses nombres
        phrase = "motneuf autreneuf encoreneuf quatreneuf cinqneuf sixneuf septneuf huitneuf"
        second_lecteur.lire = lambda *a: {3000: [phrase], 3250: [phrase]}

        class Trois(Faux):
            lectures = 3
            jetons = 1600

            def observe(self, paths, group, context, attempt=0):
                sleep(0.02 if group[0]["startMs"] else 0.1)  # le premier groupe finit après les autres
                r = super().observe(paths, group, context, attempt)
                if paths[0].name.startswith("relire_"):
                    r["observation"]["screenText"] = [phrase]
                return r
        for i in (3, 5):
            images[i]["fixe"] = True
        f, vrai_run = Trois(), base.run
        base.run = lambda args, **k: Path(args[-1]).write_bytes(b"png")
        try:
            rapport("v", audio, f)
        finally:
            base.run = vrai_run
        lu = json.loads((LOT / "v.json").read_text(encoding="utf-8"))["images"]
        assert sorted(f.vus) == [1, 1, 2, 2, 2] and [i["debut_ms"] for i in lu] == [0, 2000, 6000], (f.vus, lu)
        assert all(a["fin_ms"] == b["debut_ms"] for a, b in zip(lu, lu[1:])) and lu[-1]["fin_ms"] == 8000
        assert lu[1]["screenText"].count(phrase) == 1 and "relire_" not in str(list((LOT / "v").iterdir()))
    un = [{"startMs": 0}, {"startMs": 1000}, {"startMs": 2000, "fixe": True}]
    texte = " ".join("alpha bravo charlie delta foxtrot golfeur hotel india".split())
    lus = {0: [texte], 1000: [texte], 2000: [texte]}
    assert a_relire(un, [{"screenText": []}], lus, set()) == un[:1] and a_relire(un, [{"screenText": [texte]}], lus, set()) == []
    assert a_relire(un, [{"screenText": ["alpha bravo charlie"]}], lus, set()) == []  # 5 mots : pas assez
    # un nombre inventé est remplacé par la relecture ; un nombre que rien ne confirme est marqué ; un nombre confirmé reste
    ecran = "Perfect the original image is {} pixels and crop from center rotate"
    lus = {0: [ecran.format("1334x2000")], 250: [ecran.format("1334x2000")]}
    vrais_ = base.run, base.get_short
    base.run, base.get_short = lambda args, **k: Path(args[-1]).write_bytes(b"png"), lambda i: "x.mp4"

    class Relit:
        lectures = 2
        jetons = 1600

        def observe(self, paths, group, context, attempt=0):
            return {"observation": {"title": "t", "visualDescription": "d", "screenText": [ecran.format("1334x2000"), "code 98765"], "uncertainties": []}}
    try:
        with tempfile.TemporaryDirectory() as tmp:
            i = [{"debut_ms": 0, "fin_ms": 1000, "screenText": [ecran.format("2564x1908"), "voir https://faux.example/page", "menu 12"]}]
            assert relire(Relit(), "v", Path(tmp), [{"startMs": 0, "endMs": 1000}], i, [], lus) == 1
            assert i[0]["screenText"] == ["[lecteur 2] " + ecran.format("2564x1908"), "[lecteur 2] voir https://faux.example/page", "menu 12", ecran.format("1334x2000"), "[lecteur 2] code 98765"], i
            juste = [{"debut_ms": 0, "fin_ms": 1000, "screenText": [ecran.format("1334x2000")]}]
            assert relire(Relit(), "v", Path(tmp), [{"startMs": 0, "endMs": 1000}], juste, [], lus) == 0 and juste[0]["screenText"] == [ecran.format("1334x2000")]
        # lue en grand seulement si Windows voit un écran plein, même s'il n'a pas fini ; sinon, ou si l'agrandissement rate : lecture ordinaire
        plein, noms = " ".join(f"mot{chr(97 + k // 26)}{chr(97 + k % 26)}" for k in range(61)), []

        class Note(Relit):
            def observe(self, paths, group, context, attempt=0):
                noms.append(paths[0].name)
                return super().observe(paths, group, context, attempt)
        with tempfile.TemporaryDirectory() as tmp:
            un = [{"startMs": 0, "endMs": 1000, "fichier": "0.jpg"}]

            def lit(vus, fini=True, jetons=1600):
                q = Note()
                q.jetons = jetons
                return decrire_groupe(q, "v", Path(tmp), un, [], vus, lambda: fini)[0].get("grande")
            assert lit({0: [plein]}, False) and not lit({0: [plein[:-7]]}, False) and not lit({}) and not lit({0: [plein]}, jetons=384)
            vus = {}
            threading.Timer(0.3, vus.update, [{0: [plein]}]).start()
            assert lit(vus, False)  # attend Windows
            base.run = lambda args, **k: 1 / 0
            assert not lit({0: [plein]}) and noms == ["grande_0.png", "0.jpg", "0.jpg", "0.jpg", "grande_0.png", "0.jpg"], noms
            assert not list(Path(tmp).iterdir())
    finally:
        base.run, base.get_short = vrais_
    # une autre ligne ressemblante ne fait pas disparaître une ligne que rien ne confirme ; une relecture ratée ne touche à rien
    steve, alex = "/give Steve diamond_sword 100 pour le test", "/give Alex diamond_pickaxe 640 pour le test"
    lus = {0: [steve, "alpha bravo charlie delta foxtrot"], 250: [steve, "alpha bravo charlie delta foxtrot"]}
    base.run, base.get_short = lambda args, **k: Path(args[-1]).write_bytes(b"png"), lambda i: "x.mp4"

    class Rend:
        lectures, textes, n = 1, [steve], 0
        jetons = 1600

        def observe(self, paths, group, context, attempt=0):
            self.n += 1
            if self.textes is None:
                raise RuntimeError("panne simulée")
            return {"observation": {"title": "t", "visualDescription": "d", "screenText": self.textes, "uncertainties": []}}
    try:
        for textes, attendu in (([steve], "[lecteur 2] " + alex), (None, alex)):
            with tempfile.TemporaryDirectory() as tmp:
                i, r = [{"debut_ms": 0, "fin_ms": 1000, "screenText": [steve, alex, "alpha bravo charlie delta foxtrot"]}], Rend()
                r.textes = textes
                relire(r, "v", Path(tmp), [{"startMs": 0, "endMs": 1000}], i, [], lus)
                assert i[0]["screenText"][:2] == [steve, attendu], i
                n, i = r.n, [{"debut_ms": 0, "fin_ms": 1000, "screenText": [steve, alex, "alpha bravo charlie delta foxtrot"]}]
                relire(r, "v", Path(tmp), [{"startMs": 0, "endMs": 1000}], i, [], lus)  # reprise après une pause : relecture gardée
                assert (r.n == n) == (textes is not None)
    finally:
        base.run, base.get_short = vrais_
    # même image sautée ; un chiffre, un point ou une lettre qui change la fait lire, et au plus tard 5 s après
    from PIL import Image, ImageDraw
    with tempfile.TemporaryDirectory() as tmp:
        chemins = []
        for k, ligne in enumerate(["port 25565", "port 25565", "port 25566", "$ git add", "$ git add .", "rm -r", "rm -R", *["value = 10"] * 7]):
            image = Image.new("RGB", (836, 470), "black")
            ImageDraw.Draw(image).text((40, 200), ligne, fill="white", font_size=16)
            image.save(Path(tmp) / f"{k}.jpg", quality=85)
            chemins.append(Path(tmp) / f"{k}.jpg")
        vues = [{"startMs": k * 1000} for k in range(len(chemins))]
        base.marquer_fixes(chemins, vues)
        assert [k for k, f_ in enumerate(vues) if "fixe" not in f_] == [0, 2, 3, 4, 5, 6, 7, 12], vues
    assert [lectures(m) for m in (11000, 7500, 7100, 6000)] == [(3, 1600), (2, 1600), (1, 1600), (1, 384)]
    v = object.__new__(Vision)
    v.verrou, v.local, v.child, relances = threading.RLock(), threading.local(), "neuf", []
    vrai_restart, NativeVision.restart = NativeVision.restart, lambda self: relances.append(1)
    try:
        v.local.moteur = "ancien"
        v.restart()  # déjà redémarré par une autre lecture
        v.restart()
        assert relances == [1], relances
    finally:
        NativeVision.restart = vrai_restart
    # une lecture coupée par le redémarrage d'une autre est refaite telle quelle ; bloquée elle-même, elle rend l'erreur (relue en plus court)
    vrais_natif = NativeVision.observe, NativeVision.restart, NativeVision.start
    essais = []

    def coupee(self, *a, **k):
        essais.append(k.get("attempt", 0))
        if len(essais) == 1:
            self.child = "relancé par une autre"
            raise http.client.RemoteDisconnected("coupée")
        return "lu"

    def bloquee(self, *a, **k):
        essais.append(1)
        self.restart()
        raise native_vision.TransientVisionError("sans réponse")
    NativeVision.restart = lambda self: setattr(self, "child", object())
    try:
        NativeVision.observe = coupee
        assert v.observe() == "lu" and essais == [0, 0] and v.child == "relancé par une autre"
        essais.clear()
        NativeVision.observe = bloquee
        try:
            v.observe()
            raise AssertionError("erreur attendue")
        except native_vision.TransientVisionError:
            assert essais == [1]
        # pas assez de mémoire pour trois lectures : une seule, au lieu d'arrêter le lot
        demarrages = []

        def charge(self):
            demarrages.append(native_vision.SERVER_ARGS[native_vision.SERVER_ARGS.index("-np") + 1] + "/" + native_vision.SERVER_ARGS[native_vision.SERVER_ARGS.index("-c") + 1])
            if len(demarrages) == 1:
                raise RuntimeError("mémoire")
        NativeVision.start, v.lectures, v.jetons, v.config = charge, 3, 1600, {}
        v.start()
        assert demarrages == ["3/24576", "1/8192"] and v.lectures == 1 and v.config["visionMaxPixels"] == 384 * 1024, demarrages
    finally:
        NativeVision.observe, NativeVision.restart, NativeVision.start = vrais_natif
    TEXTES_PLEINS[0] = 120
    assert runtime.generation_schema(0)["properties"]["screenText"]["items"]["maxLength"] == 480
    assert runtime.generation_schema(0)["properties"]["screenText"]["maxItems"] == 120
    assert runtime.generation_schema(1)["properties"]["screenText"]["maxItems"] == 12
    assert "Ne fais jamais de sélection" in runtime.SYSTEM_PROMPT
    print("test relecture des groupes pleins : ok")


def test_astra():
    """Réglage « astra » : transcription de ce PC, faits d'Astra dans <id>.json sans lecture des images par Qwen ; <id>.md = transcription
    seule (un fait inventé par Astra n'y est pas) ; échec = message clair, la vidéo passe par Qwen, Astra n'est plus essayé dans ce lot."""
    import tempfile
    global LOT, SORTIES, IDS, TOTAL, Voix, Vision, regrouper, retranscrire, rapport, model_locks
    garde = LOT, SORTIES, IDS, TOTAL, Voix, Vision, regrouper, retranscrire, rapport, model_locks, base.get_short, base.source_video, astra.analyser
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
            Voix = Vision = FauxQwen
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
        LOT, SORTIES, IDS, TOTAL, Voix, Vision, regrouper, retranscrire, rapport, model_locks, base.get_short, base.source_video, astra.analyser = garde
        REGLAGES.pop("analyse", None)
        ERREURS.clear()
        ASTRA.clear()
        ATTENTE.clear()
        astra.verifier_pret = vrai_pret
    print("test Astra : ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    second_lecteur.test()  # en premier : test_decrire remplace second_lecteur.lire
    test_astra()
    test_liberer()
    test_telecharger()
    test_image_fixe()
    test_voix()
    test_decrire()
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





