"""Analyse des vidéos sans carte graphique : version légère + « ChatGPT seul » (reglages.json : profil « potato », analyse « astra_seul »).
yt-dlp prend la vidéo et ses sous-titres, Astra (Codex de la personne) la regarde. Ni Qwen, ni torch, ni transcription locale.
Les petits outils (yt-dlp, node, ffmpeg : environ 210 Mo) se téléchargent tout seuls, une fois, empreintes contrôlées.
Mêmes fichiers rendus que lot.py. Réglé par CYCLE_TRAVAIL, CYCLE_ANALYSES, CYCLE_DONNEES, CYCLE_REGLAGES, CYCLE_YT2MD.
  python -X utf8 leger.py test   (ni Internet ni Codex)"""
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path[:0] = [str(ICI), str(ICI.parent / "cycle")]
sys.path.append(str(ICI.parent / "app"))
import astra  # noqa: E402

SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FORMAT = "bv*[ext=mp4][height<=1280]+ba[ext=m4a]/b[ext=mp4]/b"  # le même que base_lot.get_short


def _json(chemin):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def _ecrire(chemin, donnees):
    tmp = Path(chemin).with_suffix(".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, chemin)


def preparer():
    """Télécharge les petits outils s'ils manquent. Lève une erreur si c'est impossible : rien n'est alors demandé ni perdu."""
    import moteur_video
    import telechargement
    moteur_video.installer_outils(Path(os.environ["CYCLE_YT2MD"]).parent, telechargement.telecharger)


def ytdlp(args, delai):
    import connaissances as C
    outils = Path(os.environ["CYCLE_YT2MD"]).parent
    for reste in (3, 2, 1, 0):  # YouTube refuse parfois au hasard (403), puis accepte (comme base_lot.telecharger)
        try:
            return subprocess.run([*C.commande_ytdlp(), "--ignore-config", "--no-playlist", "--retries", "2", "--fragment-retries", "2",
                                   "--js-runtimes", f"node:{outils / 'node' / 'node.exe'}", "--ffmpeg-location", str(outils / "ffmpeg" / "bin"), *args],
                                  check=True, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=delai, creationflags=SANS_FENETRE)
        except subprocess.CalledProcessError as e:
            if not reste or "HTTP Error 403" not in (e.stderr or ""):
                raise
            time.sleep(2)


def lire_sous_titres(texte):
    """[(ms, phrase)] des sous-titres « json3 » de YouTube."""
    phrases = []
    for e in json.loads(texte).get("events") or []:
        phrase = " ".join("".join(s.get("utf8", "") for s in e.get("segs") or []).split())
        if phrase:
            phrases.append((int(e.get("tStartMs") or 0), phrase))
    return phrases


def telecharger(id_, url, lot):
    """(mp4, sous-titres, description). Les sous-titres servent de preuve indépendante d'Astra ; sans eux, l'analyse continue."""
    ytdlp(["-f", FORMAT, "--merge-output-format", "mp4", "--remux-video", "mp4", "--write-info-json", "-o", str(lot / f"{id_}.%(ext)s"), "--", url], 900)
    fiche, sous_titres = lot / f"{id_}.info.json", []
    info = _json(fiche)
    langue = str(info.get("language") or "").split("-")[0]
    try:
        ytdlp(["--skip-download", "--write-subs", "--write-auto-subs", "--sub-format", "json3", "--sub-langs", f"{langue},{langue}-orig" if langue else "fr-orig,en-orig",
               "-o", str(lot / f"{id_}.%(ext)s"), "--", url], 90)
        sous_titres = next((s for p in sorted(lot.glob(f"{id_}.*.json3")) if (s := lire_sous_titres(p.read_text(encoding="utf-8")))), [])
    except (OSError, ValueError, subprocess.SubprocessError):
        traceback.print_exc()
    return lot / f"{id_}.mp4", sous_titres, str(info.get("description") or "")


def rapport(id_, url, sous_titres, description):
    """Le .md : seulement ce qui ne vient pas d'Astra (sous-titres, description), comme lot.par_astra."""
    lignes = [f"# Analyse vidéo {id_}", "", f"[Vidéo]({url})", "", "## Transcription", ""]
    lignes += [f"- {ms // 60000:02}:{ms // 1000 % 60:02} {t}" for ms, t in sous_titres]
    texte = [" ".join(l.split()) for l in description.splitlines()]
    texte = [f"- {l}" for l in texte if l and not all(m.startswith("#") for m in l.split())]
    if texte:
        lignes += ["", "## Description de la vidéo", "", *"\n".join(texte)[:4000].split("\n")]
    return "\n".join(lignes) + "\n"


def main():
    lot, sorties = Path(os.environ["CYCLE_TRAVAIL"]), Path(os.environ["CYCLE_ANALYSES"])
    sorties.mkdir(parents=True, exist_ok=True)
    reglages = _json(os.environ["CYCLE_REGLAGES"])
    communes = _json(Path(os.environ["CYCLE_DONNEES"]) / "commune_videos.json")
    ids = (lot / "ids_actifs.txt").read_text(encoding="utf-8").split()
    part = astra.part_gardee(reglages, "quota_videos", astra.GARDE)
    erreurs, attente, video = {}, {}, ""
    try:
        astra.verifier_pret(part=part)  # quota regardé avant tout téléchargement
        try:
            preparer()
        except Exception as e:  # noqa: BLE001 — réseau coupé, disque plein… : les vidéos restent en file
            traceback.print_exc()
            raise astra.Erreur(f"les outils vidéo ne sont pas encore téléchargés ({e})", "attendre") from None
        for id_ in ids:
            if (sorties / f"{id_}.json").is_file() and (sorties / f"{id_}.md").is_file():
                continue
            video = ""
            _ecrire(lot / "progression.json", {"phase": "Astra", "video": id_, "total": len(ids), "termine": False})
            astra.verifier_pret(part=part)
            try:
                url = (lot / "liens" / f"{id_}.txt").read_text(encoding="utf-8").strip()
                mp4, sous_titres, description = telecharger(id_, url, lot)
                video, c = id_, communes.get(id_)
                faits, notions = astra.analyser(mp4, lot, {c["theme"]: c["but"]} if c else reglages.get("buts") or {})
                (sorties / f"{id_}.md").write_text(rapport(id_, url, sous_titres, description), encoding="utf-8")
                _ecrire(sorties / f"{id_}.json", {"id": id_, "url": url, "moteur": "astra", "faits": faits, "notions": notions})
            except Exception as e:  # noqa: BLE001 — cette vidéo seulement ; une panne de Codex arrête le lot
                if isinstance(e, astra.Erreur) and e.cause != "video":
                    raise
                dite = next((l.strip() for l in reversed(str(getattr(e, "stderr", None) or "").splitlines()) if "ERROR" in l), "")
                erreurs[id_] = f"Astra : {dite[:300]} | {e}" if dite else f"Astra : {e}"
                print(getattr(e, "stderr", "") or "", file=sys.stderr)
                traceback.print_exc()
            finally:
                for p in lot.glob(f"{id_}.*"):  # la vidéo et ses fichiers provisoires ne servent plus
                    p.unlink(missing_ok=True)
    except astra.Erreur as e:
        attente = {"texte": str(e), "retour": e.retour, "video": video if e.cause == "codex" else ""}
    _ecrire(sorties / "bilan_lot.json", {"total": len(ids), "analyses_completes": sum((sorties / f"{i}.json").is_file() for i in ids),
                                         "erreurs": erreurs, **({"astra_attente": attente} if attente else {})})
    _ecrire(lot / "progression.json", {"phase": "Terminé", "video": "", "total": len(ids), "termine": True})


def test():
    import tempfile
    from unittest.mock import patch
    assert lire_sous_titres('{"events": [{"tStartMs": 61000, "segs": [{"utf8": "Installez"}, {"utf8": " Java 21."}]}, {"segs": [{"utf8": "\\n"}]}]}') == [(61000, "Installez Java 21.")]
    import connaissances as C
    for erreurs, essais in ((["HTTP Error 403: Forbidden"] * 2, 3), (["HTTP Error 403: Forbidden"] * 9, 4), (["Video unavailable"], 1)):
        suite = [subprocess.CalledProcessError(1, "x", stderr=e) for e in erreurs] + ["fini"]
        with (patch.dict(os.environ, {"CYCLE_YT2MD": "x"}), patch.object(C, "commande_ytdlp", lambda: ["x"]), patch.object(time, "sleep"),
              patch.object(subprocess, "run", side_effect=suite) as appel):
            try:
                assert ytdlp([], 1) == "fini" and essais == 3
            except subprocess.CalledProcessError:
                assert essais != 3
            assert appel.call_count == essais, (erreurs, appel.call_count)
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d / "liens").mkdir()
        for i in "abc":
            (d / "liens" / f"{i}.txt").write_text(f"https://x/{i}\n", encoding="utf-8")
        (d / "ids_actifs.txt").write_text("a\nb\nc\n", encoding="utf-8")
        (d / "r.json").write_text('{"analyse": "astra_seul", "buts": {"srv": "serveur"}, "quota_videos": 35}', encoding="utf-8")
        (d / "commune_videos.json").write_text('{"b": {"theme": "java", "but": "régler Java"}}', encoding="utf-8")
        buts, parts = [], []

        def faux(id_, url, lot):
            (lot / f"{id_}.mp4").write_bytes(b"x")
            return lot / f"{id_}.mp4", [(4000, "Installez Java 21.")], "Lien\n#mot"

        def analyser(mp4, lot, b):
            buts.append(b)
            if mp4.stem == "a":
                raise astra.Erreur("Astra n'a pas pu lire la vidéo")
            if mp4.stem == "c":
                raise astra.Erreur("panne", "codex")
            return [{"texte": "Inventé.", "astra": "montre"}], []
        bilan = lambda: _json(d / "s" / "bilan_lot.json")  # noqa: E731
        with (patch.dict(os.environ, {"CYCLE_TRAVAIL": tmp, "CYCLE_ANALYSES": str(d / "s"), "CYCLE_DONNEES": tmp, "CYCLE_REGLAGES": str(d / "r.json")}),
              patch.object(astra, "verifier_pret", lambda part: parts.append(part)), patch.object(astra, "analyser", analyser),
              patch.object(sys.modules[__name__], "telecharger", faux), patch.object(sys.modules[__name__], "preparer") as outils, patch.object(traceback, "print_exc")):
            main()
            md = (d / "s" / "b.md").read_text(encoding="utf-8")
            assert "- 00:04 Installez Java 21." in md and "- Lien" in md and "Inventé" not in md and "#mot" not in md, md
            assert list(bilan()["erreurs"]) == ["a"] and bilan()["astra_attente"] == {"texte": "panne", "retour": 0, "video": "c"}, bilan()
            assert buts == [{"srv": "serveur"}, {"java": "régler Java"}, {"srv": "serveur"}] and set(parts) == {35} and not list(d.glob("*.mp4"))
            outils.side_effect = OSError("réseau")
            main()
            assert "pas encore téléchargés" in bilan()["astra_attente"]["texte"] and not bilan()["erreurs"] and len(buts) == 3
    print("test léger : ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else main()
