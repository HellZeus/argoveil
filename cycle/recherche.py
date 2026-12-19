"""Étape « recherche » : trouver de nouvelles vidéos courtes et les mettre dans la file d'analyse (CYCLE_DONNEES\\file\\a_faire\\<id>.txt,
une ligne : le lien). Deux sources, dans cet ordre :
  (a) chaînes entières : un créateur avec au moins 10 faits « Vérifié » et au moins 40 % de vérifiés est « fiable » ;
      on met en file ses autres vidéos courtes dont le titre colle aux buts de reglages.json ;
  (b) pour chaque manque resté « doc_introuvable » : une vidéo courte (yt-dlp, sinon TikTok par la recherche web publique).
Sans doublon avec la file (a_faire, fini, erreurs), les analyses et les faits. Limite par jour : reglages.json "videos_par_jour" (200).
Arrêt à tout moment : chaque vidéo est notée dans base\\recherche_ajoutees.jsonl AVANT son fichier de file ; au passage suivant,
les fichiers de file manquants sont refaits (reparer). Un manque déjà servi n'est pas servi deux fois.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402

MIN_VERIFIES, MIN_TAUX = 10, 0.40
DUREE_MAX = 90  # secondes : shorts seulement
PAR_CREATEUR = 10
RESOLUS_PAR_PASSE = 30  # chaînes YouTube retrouvées au plus par passage
MANQUES_PAR_PASSE = 15
REVOIR_JOURS = 7  # un créateur parcouru n'est reparcouru qu'après ce délai
MOTS_BANALS = {"video", "videos", "outils", "tutoriel", "comment", "dans", "pour", "avec", "plus", "this", "that", "with",
               "your", "from", "what", "have", "make", "how", "the", "and"}
_NO_WIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def ident(url):
    """Nom court d'une vidéo : l'identifiant YouTube (11 signes), sinon '_' + 10 signes tirés du lien."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([-\w]{11})", url)
    return m[1] if m else "_" + hashlib.sha1(url.encode()).hexdigest()[:10]


def _yt(args, timeout=180):
    """Lignes de sortie de yt-dlp. Lève une erreur si la commande échoue."""
    commande = [*C.commande_ytdlp(), "--no-warnings"]
    racine = os.environ.get("CYCLE_YT2MD")
    if racine:
        node = Path(racine).parent / "node" / "node.exe"
        if node.is_file():
            commande += ["--js-runtimes", f"node:{node}"]
    s = subprocess.run([*commande, *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=_NO_WIN,
                       env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"})
    s.check_returncode()
    return (s.stdout or "").splitlines()


# ---------- la file et les doublons ----------
def dossier_file(nom):
    return C.donnees() / "file" / nom


def ajoutees_fichier():
    return C.base() / "recherche_ajoutees.jsonl"


def dans_la_file():
    return {p.stem for d in ("a_faire", "fini", "erreurs") if dossier_file(d).exists() for p in dossier_file(d).glob("*.txt")}


def pris(faits=None):
    """Identifiants déjà connus : file, analyses faites, vidéos des faits."""
    ids = dans_la_file() | {p.stem for p in C.analyses().glob("*.md")}
    return ids | {f["source"]["video"] for f in (C.lire(C.base() / "faits.jsonl") if faits is None else faits)}


def restant_jour():
    limite = int(C.reglages().get("videos_par_jour") or 200)
    return max(0, limite - sum(a.get("date") == date.today().isoformat() for a in C.lire(ajoutees_fichier())))


def mettre_en_file(id_, url, **info):
    C.ajouter_ligne(ajoutees_fichier(), json.dumps({"id": id_, "url": url, "date": date.today().isoformat(), **info}, ensure_ascii=False))
    C.ecrire_atomique(dossier_file("a_faire") / f"{id_}.txt", url + "\n")


def reparer():
    """Fichiers de file notés mais jamais écrits (arrêt entre les deux) : on les refait."""
    connus = dans_la_file() | {p.stem for p in C.analyses().glob("*.md")}
    for a in C.lire(ajoutees_fichier()):
        if a["id"] not in connus:
            C.ecrire_atomique(dossier_file("a_faire") / f"{a['id']}.txt", a["url"] + "\n")
            connus.add(a["id"])


# ---------- (a) chaînes entières ----------
def cache_fichier():
    return C.base() / "chaines_cache.json"


def lire_cache():
    try:
        return json.loads(cache_fichier().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


PANNE_S = 3600  # YouTube ou yt-dlp en panne : nouvel essai une heure plus tard, pas en boucle


def noter_panne():
    C.ecrire_atomique(C.base() / "recherche_panne.txt", str(time.time()))


def en_panne():
    try:
        return time.time() - float((C.base() / "recherche_panne.txt").read_text()) < PANNE_S
    except (OSError, ValueError):
        return False


def chaine_a_resoudre(entree):
    if entree is None:
        return True
    if entree[0] != "?":
        return False
    if len(entree) < 3:  # ancienne entrée sans date
        return True
    return date.today().toordinal() - date.fromisoformat(entree[2]).toordinal() >= 30


def resoudre(ids, maxi):
    """Retrouve la chaîne des vidéos YouTube pas encore connues (maxi par passage). Renvoie le cache."""
    cache = lire_cache()
    manquants = [i for i in ids if chaine_a_resoudre(cache.get(i))][:maxi]
    for k in range(0, len(manquants), 20):
        lot = manquants[k:k + 20]
        try:
            lignes = _yt(["--skip-download", "--print", "%(id)s|%(channel_id)s|%(channel)s",
                          *[f"https://www.youtube.com/watch?v={i}" for i in lot]])
        except (OSError, subprocess.SubprocessError):
            noter_panne()
            continue
        for l in lignes:
            i, _, reste = l.partition("|")
            cid, _, nom = reste.partition("|")
            if i in lot and cid not in ("", "NA"):
                cache[i] = [cid, nom]
        for i in lot:
            if i not in cache or cache[i][0] == "?":
                cache[i] = ["?", "", date.today().isoformat()]
        C.ecrire_atomique(cache_fichier(), json.dumps(cache, ensure_ascii=False))
    return cache


def createur_de(fait, cache):
    """(clé, nom) du créateur d'un fait, ou None (autre site, page de doc, chaîne inconnue)."""
    s = fait["source"]
    url = s.get("url", "")
    m = re.match(r"https://www\.tiktok\.com/(@[\w.]+)/video/", url)
    if m:
        return "tt:" + m[1], m[1]
    v = s["video"]
    if C.lien_youtube(url) and v in cache and cache[v][0] != "?":
        return "yt:" + cache[v][0], cache[v][1]
    return None


def calculer(faits, cache):
    """{clé: {nom, verifies, total, taux, themes{thème: nb vérifiés}, sujets[…]}} par créateur. Thèmes sans but : ignorés."""
    cr = {}
    for f in faits:
        c = createur_de(f, cache)
        if not c:
            continue
        d = cr.setdefault(c[0], {"nom": c[1], "verifies": 0, "total": 0, "themes": defaultdict(int), "sujets": []})
        d["total"] += 1
        if f["statut"] == "verifie":
            d["verifies"] += 1
            if C.actif(f["theme"]):
                d["themes"][f["theme"]] += 1
                d["sujets"].append(f.get("sujet", ""))
    for d in cr.values():
        d["taux"] = d["verifies"] / d["total"]
    return cr


def fiables(cr):
    bons = [(k, d) for k, d in cr.items() if d["verifies"] >= MIN_VERIFIES and d["taux"] >= MIN_TAUX]
    return sorted(bons, key=lambda x: -x[1]["verifies"])


def mots(texte):
    return {m for m in re.findall(r"[a-zà-ÿ0-9]{4,}", texte.lower()) if m not in MOTS_BANALS}


def score(titre, d):
    """Mots du titre qui collent aux thèmes, aux buts et aux sujets vérifiés du créateur."""
    voulus = mots(" ".join(d["sujets"]))
    for t in d["themes"]:
        voulus |= mots(t.replace("-", " ")) | mots(C.but_du_theme(t))
    return len(mots(titre) & voulus)


def lister(cle):
    """[{id, url, title, duration}] des vidéos courtes d'un créateur (yt-dlp, page publique)."""
    if cle.startswith("tt:"):
        pages = [f"https://www.tiktok.com/{cle[3:]}"]
    else:
        pages = [f"https://www.youtube.com/channel/{cle[3:]}/shorts", f"https://www.youtube.com/channel/{cle[3:]}/videos"]
    res = []
    pannes = 0
    for p in pages:
        try:
            lignes = _yt(["--flat-playlist", "--playlist-end", "80", "--print", "%(id)s|%(duration)s|%(webpage_url)s|%(title)s", p], 120)
        except (OSError, subprocess.SubprocessError):
            pannes += 1  # une chaîne sans onglet « Shorts » fait aussi échouer yt-dlp : on essaie l'autre page
            if pannes == len(pages):
                raise
            continue
        for l in lignes:
            i, dur, _, titre = (l.split("|", 3) + ["", "", ""])[:4]
            try:
                dur = float(dur)
            except ValueError:
                continue
            if i and 0 < dur <= DUREE_MAX:
                url = f"https://www.youtube.com/watch?v={i}" if cle.startswith("yt:") else f"https://www.tiktok.com/{cle[3:]}/video/{i}"
                res.append({"id": ident(url), "url": url, "title": titre, "duration": dur})
    return res


def choisir_chaine(cle, d, vus, maxi=PAR_CREATEUR, lister_fn=None):
    """Vidéos courtes du créateur, pas vues, dont le titre colle aux buts ; les mieux collées d'abord."""
    if not d["themes"]:
        return []
    sortie = []
    for v in (lister_fn or lister)(cle):
        if v["id"] in vus or score(v["title"], d) < 1:
            continue
        vus.add(v["id"])
        sortie.append((score(v["title"], d), v))
    sortie.sort(key=lambda x: -x[0])
    return [v for _, v in sortie[:maxi]]


def deja_parcourus():
    limite = date.today().toordinal() - REVOIR_JOURS
    return {x["cle"] for x in C.lire(C.base() / "chaines_faites.jsonl") if date.fromisoformat(x["date"]).toordinal() > limite}


def a_parcourir(faits=None, cache=None):
    faits = C.lire(C.base() / "faits.jsonl") if faits is None else faits
    cr = calculer(faits, lire_cache() if cache is None else cache)
    vus = deja_parcourus()
    return [(k, d) for k, d in fiables(cr) if k not in vus]


def ids_youtube_inconnus():
    cache = lire_cache()
    return [f["source"]["video"] for f in C.lire(C.base() / "faits.jsonl")
            if C.lien_youtube(f["source"].get("url", "")) and chaine_a_resoudre(cache.get(f["source"]["video"]))]


# ---------- (b) manques sans page ----------
def choisir_video(resultats, vus):
    """Premier short (DUREE_MAX au plus) pas encore vu."""
    for r in resultats:
        if r.get("id") and r["id"] not in vus and 0 < (r.get("duration") or 0) <= DUREE_MAX:
            return r
    return None


def choisir_tiktok(resultats, vus):
    """TikTok quand YouTube n'a pas de short. Durée lue dans l'extrait (« · 0:57 »), DUREE_MAX au plus."""
    for r in resultats:
        d = re.search(r"· (\d+):(\d\d)\b", r.get("snippet", ""))
        if not d or not 0 < int(d[1]) * 60 + int(d[2]) <= DUREE_MAX:
            continue
        m = re.match(r"https?://(?:www\.)?tiktok\.com/(@[\w.]+)/video/(\d+)", r.get("url", ""))
        if not m:
            continue  # profil, tag ou autre page que la vidéo
        url = f"https://www.tiktok.com/{m[1]}/video/{m[2]}"
        if ident(url) not in vus:
            return {"id": ident(url), "url": url, "title": r.get("title", "")}
    return None


def a_chercher(tous=None):
    """Manques restés « doc_introuvable », sans vidéo, avec un but, pas déjà essayés aujourd'hui."""
    aujourdhui = date.today().isoformat()
    return [m for m in (C.lire(C.manques_fichier()) if tous is None else tous)
            if m["statut"] == "doc_introuvable" and not m["videos"] and C.actif(m["theme"])
            and m.get("video_essai") != aujourdhui]


def chercher_pour(m, vus):
    """Une vidéo pour un manque. Si la recherche échoue, elle sera reprise au prochain passage."""
    lignes = _yt(["--flat-playlist", "-J", f"ytsearch20:{m['notion']} {m['theme'].replace('-', ' ')} #shorts"], 120)
    r = choisir_video(json.loads("\n".join(lignes)).get("entries", []), vus)
    if r:
        return {"id": ident(f"https://www.youtube.com/watch?v={r['id']}"), "url": f"https://www.youtube.com/watch?v={r['id']}",
                "title": r.get("title", "")}
    objectif = f"Courte vidéo récente qui explique {m['notion']}, utile pour ce but : {C.but_du_theme(m['theme'])}"
    res = C.recherche_web(f"TikTok short tutorial {m['notion']} {m['theme'].replace('-', ' ')}", site="tiktok.com", maxi=20, objectif=objectif)
    return choisir_tiktok(res, vus)


# ---------- (c) les sujets eux-mêmes (version complète, ou case « Chercher aussi des vidéos sur mes sujets ») ----------
def sujets_fichier():
    return C.base() / "sujets_cherches.json"


def sujets_cherches():
    try:
        d = json.loads(sujets_fichier().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def sujets_du_jour():
    """Une vidéo par sujet et par jour : sur une base neuve, les manques et les créateurs fiables n'existent pas encore, rien ne démarrerait."""
    r = C.reglages()
    if r.get("profil") == "potato" and r.get("chercher_videos") is not True:
        return []
    faits, aujourdhui = sujets_cherches(), date.today().isoformat()
    return [t for t in C.buts() if C.actif(t) and faits.get(t) != aujourdhui]


# ---------- le passage ----------
def reste():
    """Travail de recherche à faire (0 s'il y a déjà des vidéos à analyser ou si la limite du jour est atteinte)."""
    if any(dossier_file("a_faire").glob("*.txt")) or restant_jour() == 0 or en_panne():
        return 0
    return len(a_chercher()) + len(a_parcourir()) + len(sujets_du_jour()) + (1 if ids_youtube_inconnus() else 0)


def passage_recherche():
    """Un passage de recherche. Renvoie le nombre de vidéos mises en file."""
    reparer()
    faits = C.lire(C.base() / "faits.jsonl")
    cache = resoudre(sorted({f["source"]["video"] for f in faits if C.lien_youtube(f["source"].get("url", ""))}), RESOLUS_PAR_PASSE)
    chaines = a_parcourir(faits, cache)
    tous = C.lire(C.manques_fichier())
    manques, sujets = a_chercher(tous)[:MANQUES_PAR_PASSE], sujets_du_jour()
    suivi = C.Suivi("recherche", len(chaines) + len(manques) + len(sujets))
    vus = pris(faits)
    n = 0
    for cle, d in chaines:
        if restant_jour() == 0:
            break
        suivi.en_cours(f"chaîne {d['nom']}")
        try:
            videos = choisir_chaine(cle, d, vus, min(PAR_CREATEUR, restant_jour()))
        except (OSError, subprocess.SubprocessError):
            noter_panne()
            suivi.fait(f"Argoveil réessaiera la chaîne « {d['nom']} » au prochain tour.")
            continue
        for v in videos:
            mettre_en_file(v["id"], v["url"], createur=d["nom"], titre=v["title"])
        C.ajouter_ligne(C.base() / "chaines_faites.jsonl", json.dumps({"cle": cle, "date": date.today().isoformat()}))
        n += len(videos)
        suivi.fait(f"chaîne {d['nom']} : {len(videos)} vidéos")
    for theme in sujets:
        if restant_jour() == 0:
            break
        suivi.en_cours(f"sujet {theme}")
        try:
            v = chercher_pour({"notion": C.but_du_theme(theme)[:80], "theme": theme}, vus)
        except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
            noter_panne()
            suivi.fait(f"Argoveil réessaiera le sujet « {theme} » au prochain tour.")
            continue
        if v:
            vus.add(v["id"])
            mettre_en_file(v["id"], v["url"], sujet=theme, titre=v.get("title", ""))
            n += 1
        C.ecrire_atomique(sujets_fichier(), json.dumps({**sujets_cherches(), theme: date.today().isoformat()}, ensure_ascii=False))
        suivi.fait(f"sujet {theme} : {'1 vidéo' if v else 'rien de neuf'}")
    servis = {a.get("manque"): a for a in C.lire(ajoutees_fichier()) if a.get("manque")}
    for m in manques:
        if restant_jour() == 0:
            break
        cle = f"{m['theme']}|{m['notion']}"
        suivi.en_cours(f"manque {m['notion']}")
        if cle in servis:  # servi avant un arrêt : on note seulement le résultat
            v = servis[cle]
        else:
            try:
                v = chercher_pour(m, vus)
            except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError):
                noter_panne()
                suivi.fait(f"Argoveil réessaiera « {m['notion'][:60]} » au prochain tour.")
                continue
            if v:
                vus.add(v["id"])
                mettre_en_file(v["id"], v["url"], manque=cle, titre=v.get("title", ""))
                n += 1
        if v:
            m["videos"].append({"id": v["id"], "titre": v.get("title", v.get("titre", "")), "date": date.today().isoformat()})
            m["statut"] = "video_en_file"
        else:
            m["statut"] = "rien_trouve"  # ni page, ni short, ni TikTok
        C.ecrire_jsonl(C.manques_fichier(), tous)
        suivi.fait(f"{m['statut']} : {m['notion'][:60]}")
    suivi.fin()
    return n


def test():
    import tempfile
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as tmp:  # sujets de la personne : version complète, ou case cochée ; une vidéo par sujet et par jour, jamais deux fois la même
        r = Path(tmp) / "r.json"
        regle = lambda oui: r.write_text(json.dumps({"buts": {"pain": "faire du pain", "velo": "réparer un vélo"}, "pauses": ["velo"], "profil": "complet" if oui is None else "potato", "chercher_videos": bool(oui), "x": "y" * (2 if oui is None else oui)}), encoding="utf-8")  # noqa: E731
        with patch.dict(os.environ, {"CYCLE_DONNEES": tmp, "CYCLE_REGLAGES": str(r), "CYCLE_ANALYSES": str(Path(tmp) / "a"), "CYCLE_YT2MD": str(Path(tmp) / "o" / "code")}), \
                patch(f"{__name__}._yt", return_value=[json.dumps({"entries": [{"id": f"aaaaaaaaaa{k}", "title": "Pain", "duration": 50} for k in range(3)]})]) as yt:
            regle(False)
            assert reste() == 0
            regle(None)
            assert sujets_du_jour() == ["pain"]  # version complète : sans case
            regle(True)
            assert sujets_du_jour() == ["pain"] and reste() == 1 and passage_recherche() == 1 and "faire du pain" in yt.call_args[0][0][-1]
            assert [p.stem for p in dossier_file("a_faire").glob("*.txt")] == ["aaaaaaaaaa0"] and sujets_du_jour() == []
            sujets_fichier().write_text('{"pain": "2020-01-01"}', encoding="utf-8")
            os.replace(dossier_file("a_faire") / "aaaaaaaaaa0.txt", Path(tmp) / "a0")
            Path(tmp, "a").mkdir()
            (Path(tmp) / "a" / "aaaaaaaaaa0.md").write_text("x", encoding="utf-8")
            assert passage_recherche() == 1 and [p.stem for p in dossier_file("a_faire").glob("*.txt")] == ["aaaaaaaaaa1"]

    with patch.object(C, "ytdlp", return_value="yt-dlp"), patch.object(subprocess, "run") as lancer:
        lancer.return_value = subprocess.CompletedProcess([], 0, stdout="")
        assert _yt([]) == []
        lancer.return_value = subprocess.CompletedProcess([], 1, stdout="")
        try:
            _yt([])
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("Une panne de yt-dlp doit déclencher un nouvel essai.")
    with patch.object(C, "base", return_value=Path(os.environ.get("TEMP", "."))):
        noter_panne()
        assert en_panne()
        (C.base() / "recherche_panne.txt").unlink()
        assert not en_panne()
    print("test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
