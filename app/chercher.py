"""Recherche dans la base de la personne (donnees\\base\\faits.jsonl), par les mots, et par le sens si l'appelant donne « proches »
(cycle\\sens.py, modèle facultatif). Marche même pendant une pause.
Test : python -I chercher.py test"""
import hashlib
import json
import math
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "cycle"))
import categories as A  # noqa: E402

VIDES = set("""a ai au aux avec ce ces cet cette comment combien dans de des du elle en es est et eu fait faire faut il ils je la le les leur lui
ma mais mes moi mon ne nos notre nous on ou par pas peut peux plus pour pourquoi quand que quel quelle quelles quels qui quoi sa sans se ses si
son sont sur ta te tes toi ton tu un une vos votre vous the of to is in and for how what""".split())
DEPOT = re.compile(r"https?://(?:www\.)?(?:github\.com|raw\.githubusercontent\.com)/([\w-]+)/([\w.-]+)", re.I)
ORDRE = {"verifie": 0, "probable": 1, "montre": 2, "conflit": 3, "non_verifie": 4, "faux": 5}


def plat(t):
    """Minuscules, sans accents."""
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if not unicodedata.combining(c))


def mots(question):
    tous = list(dict.fromkeys(re.findall(r"[a-z0-9]+", plat(question))))
    utiles = [m for m in tous if m not in VIDES and (len(m) > 1 or m.isdigit())] or tous
    return [m[:-1] if len(m) > 4 and m[-1] in "sx" else m for m in utiles][:12]  # pluriel simple ; le reste par début de mot


def prive(f):
    source = f.get("source")
    return f.get("statut") == "document_prive" or (isinstance(source, dict) and source.get("document_prive"))


def lire(fichier):
    """La base publique, avec l'état du projet GitHub de chaque preuve."""
    faits = avec_anciennes([f for f in lignes_json(fichier) if f.get("texte") and not prive(f)])
    suivis = {d.get("depot"): d for d in lignes_json(Path(fichier).with_name("depots.jsonl"))}
    for f in faits if suivis else ():
        m = DEPOT.match(f.get("preuve") or "")
        d = suivis.get(f"{m[1]}/{re.sub(r'[.]git$', '', m[2])}".lower()) if m else None
        if d:
            depuis = bool(d.get("repere")) and f.get("version") != d["repere"] and d["repere_le"] >= str(f.get("verifie_le") or f.get("date") or "")
            f["projet"] = {"nom": d.get("nom") or d["depot"], "version": d.get("version", ""), "version_le": d.get("version_le", ""), "etat": d.get("etat", ""), "depuis": depuis}
    return faits


def lignes_json(fichier):
    """Lignes JSON d'un fichier ; une ligne coupée par un arrêt est sautée."""
    faits = []
    try:
        lignes = Path(fichier).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    for l in lignes:
        try:
            f = json.loads(l)
        except ValueError:
            continue
        if isinstance(f, dict):
            faits.append(f)
    return faits


def avec_anciennes(faits):
    """Donne à chaque fait actuel ses anciennes versions, de la plus récente à la plus vieille (chaîne remplace_par)."""
    suite = {}
    for f in faits:
        if f.get("remplace_par"):
            suite.setdefault(f["remplace_par"], []).append(f)
    for f in faits:
        if f.get("remplace_par") or f.get("id") not in suite:
            continue
        anciennes, reste, vus = [], [*suite[f["id"]]], {f["id"]}
        while reste:
            a = reste.pop(0)
            if a.get("id") in vus:
                continue
            vus.add(a.get("id"))
            avant = a.get("avant") or {}
            anciennes.append({"id": a.get("id"), "texte": a["texte"], "preuve": avant.get("preuve", ""), "du": avant.get("date"), "au": a.get("verifie_le")})
            reste += suite.get(a.get("id"), [])
        f["anciennes"] = sorted(anciennes, key=lambda a: a["au"] or "", reverse=True)
    return faits


def chercher(faits, question, statut="", theme="", maxi=30, proches=None, parmi=None, categorie="", classer=None, seuil=None):
    """Renvoie {"total", "faits", "themes"}. Sans question : les derniers faits.
    Un but ou une catégorie seule : les faits les plus sûrs d'abord. parmi = identifiants permis.
    Chaque mot compte selon sa rareté dans la base ; un fait qui en a moins de la moitié est marqué « proche ».
    proches = {id: ressemblance} : les deux classements sont additionnés, un fait sans aucun des mots est marqué « par_sens ».
    classer(faits) -> {id: note} remet en ordre les 20 premiers ; avec un seuil, seuls ceux qui l'atteignent restent. « a_classer » : le calcul est possible mais pas encore fait."""
    themes = sorted({f.get("theme", "divers") for f in faits})
    if statut == "neuf":  # entré dans la base depuis moins de 7 jours
        semaine, statut = (date.today() - timedelta(7)).isoformat(), ""
        faits = [f for f in faits if str(f.get("date") or "") > semaine]
    if categorie:
        faits = [f for f in faits if f.get("categorie", "divers") == categorie]
    # une version remplacée ne sort que par le filtre « perdu » : sinon on ne montre que l'actuelle
    faits = [f for f in faits if (f.get("avant") if statut == "perdu" else not f.get("remplace_par") and (not statut or f.get("statut") == statut)) and (not theme or f.get("theme") == theme) and (parmi is None or f.get("id") in parmi)]
    m, notes = mots(question), None
    if not m:
        trouves = [] if question.strip() else sorted(faits[::-1], key=lambda f: ORDRE.get(f.get("statut"), 9)) if theme or categorie else faits[::-1]
    else:
        # shortcut: index refait à chaque question (environ 0,1 s pour 4 000 faits), à garder en mémoire au-delà de 50 000
        c = sqlite3.connect(":memory:")
        try:
            c.execute("CREATE VIRTUAL TABLE t USING fts5(sujet, texte, theme)")
            c.executemany("INSERT INTO t(rowid, sujet, texte, theme) VALUES (?,?,?,?)",
                          ((i, plat(f.get("sujet", "")), plat(f"{f['texte']} {f.get('original') or ''}"), plat(f.get("theme", "")).replace("-", " ")) for i, f in enumerate(faits, 1)))
            part, points, total = {}, {}, 0
            for x in m:
                lignes = c.execute("SELECT rowid, bm25(t, 3.0, 1.0, 0.5) FROM t WHERE t MATCH ?", (f'"{x}"*',)).fetchall()
                rare = math.log(1 + len(faits) / (1 + len(lignes)))
                total += rare
                for i, s in lignes:
                    part[i] = part.get(i, 0) + rare
                    points[i] = points.get(i, 0) - s
        finally:
            c.close()
        # réglage mesuré sur 29 questions réelles : bonne réponse en 1er 16 fois, dans les 5 premières 22 fois
        gardes = [i for i in part if part[i] >= total / 4]
        gardes.sort(key=lambda i: (faits[i - 1].get("statut") == "faux", -round(part[i] ** 2 * (1 + points[i]), 1), ORDRE.get(faits[i - 1].get("statut"), 9)))
        if proches:  # 1 / (60 + rang) dans chaque classement ; mesuré sur 62 questions : bonne réponse dans les 5 premières 49 fois au lieu de 45
            par_sens = sorted((i for i, f in enumerate(faits, 1) if f.get("id") in proches), key=lambda i: -proches[faits[i - 1]["id"]])
            note = {}
            for liste in (gardes, par_sens[:50]):
                for rang, i in enumerate(liste, 1):
                    note[i] = note.get(i, 0) + 1 / (60 + rang)
            for i in par_sens[50:]:  # le reste du sujet suit, sans déranger les premiers
                note.setdefault(i, proches[faits[i - 1]["id"]] / 1000)
            gardes = sorted(note, key=lambda i: (faits[i - 1].get("statut") == "faux", -note[i]))
        trouves = [{**faits[i - 1], "proche": i in part and part[i] < total / 2, "par_sens": i not in part} for i in gardes]
        notes = classer(trouves[:20]) if classer and len(trouves) > (seuil is None) else None  # un seul fait : rien à ranger, mais il peut être hors sujet
        if notes and seuil is not None:  # l'accueil répond à une question : mieux vaut trois faits utiles que huit dont cinq hors sujet
            trouves = [f for f in trouves[:20] if notes[f["id"]] >= seuil]
        if notes:
            trouves[:20] = sorted(trouves[:20], key=lambda f: (f.get("statut") == "faux", -notes[f["id"]]))
    cles = ("id", "theme", "sujet", "texte", "original", "type", "statut", "preuve", "note", "source", "date", "proche", "par_sens", "anciennes", "remplace_par", "projet", "partage")
    fiches = [{**{k: f.get(k) for k in cles}, "date": f.get("verifie_le") or f.get("date"),
               "perdu": bool(f.get("avant"))} for f in trouves[:maxi]]
    for fiche, f in zip(fiches, trouves):
        if "categorie" in f:
            fiche.update(categorie=f["categorie"], categorie_nom=A.NOMS[f["categorie"]])
    return {"total": len(trouves), "ids": [f.get("id") for f in trouves] if m or theme else [],
            "partiels": [f.get("id") for f in trouves if f["proche"] or f["par_sens"]] if m else [],
            "faits": fiches, "themes": themes, "a_classer": notes == {}}


def places(base):
    """Le placement par catégories, vide avant le premier calcul."""
    return A.lire_places(Path(base))


def avec_categories(faits, base):
    return A.appliquer(faits, A.lire(base))


SURS = ("verifie", "document_prive")


def partie(faits, base=""):
    """« Ma base » ne montre que ce qui est sûr ; « averifier » : tout le reste, rien n'est effacé ; « reponse » (accueil) : le sûr et ce qui contredit."""
    if base == "averifier":
        return [f for f in faits if f.get("statut") not in SURS and not f.get("commune")]
    return [f for f in faits if f.get("statut") in (SURS + ("faux", "conflit") if base == "reponse" else SURS)]


def ciel(faits, p=None):
    """Une étoile par fait actuel, avec le rang de sa catégorie et celui de son sous-sujet."""
    p = p if A.places_valides(p) else {}
    faits = [f for f in faits if not f.get("remplace_par")]
    noms = Counter(f.get("categorie", "divers") for f in faits)
    couleurs = {nom: i for i, nom in enumerate(A.NOMS)}
    themes = [{**{k: t[k] for k in ("nom", "x", "y", "r")}, "c": couleurs[t["nom"]],
               "libelle": A.NOMS[t["nom"]], "sous": [s.get("nom") or s["mots"] for s in t["sous"]]}
              for t in p.get("themes", []) if t["nom"] in noms]
    presents = {t["nom"] for t in themes}
    for nom in A.NOMS:
        if nom not in noms or nom in presents:
            continue
        a, d, r = 2.4 * len(themes), 0, 6.5 * math.sqrt(noms[nom]) + 14
        while any(math.hypot(d * math.cos(a) - t["x"], d * math.sin(a) - t["y"]) < r + t["r"] for t in themes):
            d += 8
        themes.append({"nom": nom, "libelle": A.NOMS[nom], "x": round(d * math.cos(a), 1),
                       "y": round(d * math.sin(a), 1), "r": round(r, 1), "c": couleurs[nom], "sous": []})
    themes.sort(key=lambda t: t["c"])
    rang = {t["nom"]: i for i, t in enumerate(themes)}
    positions = [A.position(p, f.get("id"), f.get("categorie", "divers")) for f in faits]
    poses = Counter(f.get("categorie", "divers") for f, pos in zip(faits, positions) if pos is not None)
    etoiles = []
    for f, pos in zip(faits, positions):
        nom = f.get("categorie", "divers")
        t = rang[nom]
        if pos is not None:
            x, y, _, s = pos
        else:
            # spirale à trois bras, un peu irrégulière (toujours la même pour un fait) : pas de disque parfait
            k, h = poses[nom], hashlib.md5(str(f.get("id")).encode()).digest()
            d = 6.5 * math.sqrt(k + .5) * (.8 + h[0] / 640)
            a, s = d / 18 + k % 3 * 2.094 + (h[1] / 255 - .5) * .9, -1
            x, y = round(themes[t]["x"] + d * math.cos(a), 1), round(themes[t]["y"] + d * math.sin(a), 1)
            poses[nom] += 1
        etoiles.append([f.get("id"), t, f.get("statut"), str(f.get("sujet") or f.get("texte") or "")[:80], (f.get("source") or {}).get("video", ""), f.get("date"), x, y, s])
    n = {e[0]: i for i, e in enumerate(etoiles)}
    return {"themes": themes, "videos": len({e[4] for e in etoiles if e[4]}), "etoiles": etoiles, "liens": [[n[a], n[b]] for a, b in p.get("liens", []) if a in n and b in n]}


def repondre(faits, q, p=None, proches=None, classer=None, seuil=None):
    """Réponse à /chercher : mots, fiabilité, catégorie, sous-sujet et but."""
    theme, categorie, sous, maxi = (q.get(k, "") for k in ("theme", "categorie", "sous", "maxi"))
    parmi = None
    if categorie and sous.isdecimal():
        p = p if A.places_valides(p) else {}
        indice = int(sous)
        parmi = {f.get("id") for f in faits
                 if (pos := A.position(p, f.get("id"), categorie)) is not None and pos[3] == indice}
    r = chercher(faits, q.get("q", ""), q.get("statut", ""), theme,
                 min(int(maxi), 5000) if maxi.isdecimal() else 30, proches, parmi, categorie, classer, seuil if q.get("base") == "reponse" else None)
    presents = {f.get("categorie", "divers") for f in faits}
    r["categories"] = {k: v for k, v in A.NOMS.items() if k in presents}
    return r


def test():
    import tempfile
    # le sens : tout le sujet sort, même au-delà de 50, les plus proches d'abord
    nb = [{"id": f"C{i}", "sujet": "", "texte": f"Phrase {i}", "statut": "verifie"} for i in range(80)]
    r = chercher(nb, "montage", proches={f"C{i}": .5 + i / 1000 for i in range(70)})
    assert r["total"] == 70 and r["ids"] == [f"C{i}" for i in range(69, -1, -1)]
    b = [{"id": "F1", "theme": "video-montage", "sujet": "Découpe des silences", "texte": "auto-editor enlève les blancs.", "statut": "probable"},
         {"id": "F2", "theme": "video-montage", "sujet": "Silence", "texte": "La commande coupe les silences d'une vidéo.", "statut": "faux"},
         {"id": "F3", "theme": "minecraft-serveur", "sujet": "Rechargement", "texte": "/mm reload recharge MythicMobs en 1.21.4", "statut": "verifie"}]
    ids = lambda *a, **k: [f["id"] for f in chercher(b, *a, **k)["faits"]]  # noqa: E731
    assert ids("Comment découper un silence ?") == ["F1", "F2"]  # accents, pluriel, « faux » en dernier
    assert ids("/mm reload") == ["F3"] and ids("MYTHICMOBS") == ["F3"]
    assert ids("") == ["F3", "F2", "F1"] and ids("???") == [] and ids("recette de gâteau") == []
    assert [[f["id"] for f in partie([*b, {"id": "C1", "statut": "en_attente", "commune": True}, {"id": "D1", "statut": "document_prive"}], x)] for x in ("", "averifier", "reponse")] == [["F3", "D1"], ["F1", "F2"], ["F2", "F3", "D1"]]
    assert ids("silence", statut="probable") == ["F1"] and ids("", theme="minecraft-serveur") == ["F3"]
    assert ids('" OR * NEAR( -') == [] and ids("l'été \"silence\"") == ["F1", "F2"]  # signes du moteur sans effet
    assert ids("enlever les pauses", proches={"F1": 0.7, "F2": 0.9}) == ["F1", "F2"]  # aucun mot commun : le sens ; « faux » reste dernier
    assert ids("silence", proches={"F3": 0.6}) == ["F1", "F3", "F2"] and ids("silence", statut="probable", proches={"F3": 0.6}) == ["F1"]
    assert chercher(b, "enlever les pauses", proches={"F1": 0.7})["faits"][0]["par_sens"] and ids("silence", proches={}) == ["F1", "F2"]
    assert [(f["id"], f["perdu"]) for f in chercher([b[0], {**b[2], "avant": {"statut": "verifie"}}], "", statut="perdu")["faits"]] == [("F3", True)]
    v = avec_anciennes([{"id": "A", "texte": "prix 10", "statut": "non_verifie", "remplace_par": "B", "verifie_le": "2027-01-01", "avant": {"date": "2026-12-14", "preuve": "p"}},
                        {"id": "B", "texte": "prix 15", "statut": "non_verifie", "remplace_par": "C", "verifie_le": "2027-04-01", "avant": {"date": "2027-01-01"}},
                        {"id": "C", "texte": "prix 20", "statut": "verifie"}])
    r = chercher(v, "prix")["faits"]
    assert [f["id"] for f in r] == ["C"] and [(a["texte"], a["du"], a["au"]) for a in r[0]["anciennes"]] == [("prix 15", "2027-01-01", "2027-04-01"), ("prix 10", "2026-12-14", "2027-01-01")]
    assert {f["id"] for f in chercher(v, "prix", statut="perdu")["faits"]} == {"A", "B"} and not chercher(v, "", statut="non_verifie")["faits"]
    dates = [f["date"] for f in chercher([{**b[0], "date": "2026-01-02"}, {**b[1], "date": "2026-01-02", "verifie_le": "2026-03-04"}, b[2]], "")["faits"]]
    assert dates == [None, "2026-03-04", "2026-01-02"]
    jour = lambda n: (date.today() - timedelta(n)).isoformat()  # noqa: E731
    assert [f["id"] for f in chercher([{**b[0], "date": jour(7)}, {**b[1], "date": jour(6), "verifie_le": jour(0)}, b[2]], "", statut="neuf")["faits"]] == ["F2"]
    assert chercher(b, "", maxi=1)["total"] == 3 and chercher([], "x") == {"total": 0, "ids": [], "partiels": [], "faits": [], "themes": [], "a_classer": False}
    # remis en ordre par le 2e modèle : « faux » reste dernier ; pas encore calculé : l'ordre d'avant, et on le dit
    r = chercher(b, "silence reload", classer=lambda f: {x["id"]: {"F1": 1, "F2": 9, "F3": 5}[x["id"]] for x in f})
    assert r["ids"] == ["F3", "F1", "F2"] and not r["a_classer"]
    note = lambda f: {x["id"]: {"F1": -3, "F2": -9, "F3": -7}[x["id"]] for x in f}  # noqa: E731
    assert [repondre(b, {"q": "silence reload", "base": x}, classer=note, seuil=-6)["ids"] for x in ("reponse", "averifier")] == [["F1"], ["F1", "F3", "F2"]]
    assert repondre(b, {"q": "silence reload", "base": "reponse"}, classer=lambda f: {}, seuil=-6)["total"] == 3  # pas encore classé : tout reste
    assert chercher(b, "silence", classer=lambda f: {})["a_classer"] and chercher(b, "silence", classer=lambda f: {})["ids"] == ["F1", "F2"]
    assert not chercher(b, "silence", classer=lambda f: None)["a_classer"] and not chercher(b, "", classer=lambda f: {})["a_classer"]
    assert chercher(b, "silence", maxi=1)["ids"] == ["F1", "F2"] and chercher(b, "silence xylophone")["partiels"] and chercher(b, "")["ids"] == []  # tous les résultats, pour la constellation
    classes = A.appliquer(b, {"F1": "video-photo", "F2": "video-photo", "F3": "jeux-video"})
    c = ciel([{**classes[0], "source": {"video": "v1"}, "date": "2026-01-02"}, classes[2], {**classes[1], "remplace_par": "F1"}])
    assert [t["nom"] for t in c["themes"]] == ["jeux-video", "video-photo"] and c["videos"] == 1 and [e[0] for e in c["etoiles"]] == ["F1", "F3"]
    assert c["etoiles"][0][2:6] == ["probable", "Découpe des silences", "v1", "2026-01-02"] and math.dist(*[(t["x"], t["y"]) for t in c["themes"]]) >= sum(t["r"] for t in c["themes"])
    p = {"themes": [{"nom": "video-photo", "x": 5, "y": 5, "r": 30, "c": 3, "sous": [{"mots": "Coupe", "nom": "Silences"}, {"mots": "Son"}]}], "etoiles": {"F1": [1, 2, 0, 1], "F3": [8, 8, 0, 0]}, "liens": [["F1", "F2"], ["F1", "parti"]]}
    assert all(e[8] == -1 for e in ciel(classes, p)["etoiles"])
    assert repondre(classes, {"categorie": "video-photo", "sous": "1"}, p)["total"] == 0
    p["par_categories"] = True
    c = ciel(classes, p)
    assert c["etoiles"][0][6:] == [1, 2, 1] and c["etoiles"][1][8] == c["etoiles"][2][8] == -1 and c["liens"] == [[0, 1]]
    assert c["themes"][1]["sous"] == ["Silences", "Son"] and c["themes"][1]["libelle"] == "Vidéo et photo"
    assert ciel(b)["themes"][0]["nom"] == "divers" and ciel([]) == {"themes": [], "videos": 0, "etoiles": [], "liens": []}
    assert [f["id"] for f in repondre(classes, {"categorie": "video-photo"}, p)["faits"]] == ["F1", "F2"]
    assert repondre(classes, {"categorie": "video-photo", "sous": "1"}, p)["faits"][0]["theme"] == "video-montage"
    assert repondre(classes, {"categorie": "video-photo", "sous": "0"}, p)["total"] == 0
    assert repondre(classes, {"categorie": "video-photo", "theme": "minecraft-serveur"}, p)["total"] == 0
    assert repondre(classes, {"theme": "minecraft-serveur"})["ids"] == ["F3"]
    assert repondre(b, {"maxi": "1"})["total"] == 3 and len(repondre(b, {"maxi": "1"})["faits"]) == 1
    assert ids("", theme="video-montage") == ["F1", "F2"]  # les plus sûrs d'abord
    with tempfile.TemporaryDirectory() as d:
        p = Path(d, "faits.jsonl")
        assert lire(p) == []
        p.write_text(json.dumps(b[0], ensure_ascii=False) + '\n{"id": "coup', encoding="utf-8")
        assert [f["id"] for f in lire(p)] == ["F1"]
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        ligne = lambda nom, *x: Path(d, nom).write_text("".join(json.dumps(y) + "\n" for y in x), encoding="utf-8")  # noqa: E731
        ligne("faits.jsonl", {"id": "F1", "texte": "x", "statut": "verifie", "preuve": "https://github.com/A/B/blob/main/x.md", "date": "2026-01-01"}, {"id": "F2", "texte": "y", "preuve": "https://exemple.com"})
        assert "projet" not in lire(Path(d, "faits.jsonl"))[0]
        ligne("depots.jsonl", {"depot": "a/b", "etat": "suivi", "version": "v2", "version_le": "2026-02-01", "repere": "v2", "repere_le": "2026-02-01"})
        un, deux = lire(Path(d, "faits.jsonl"))
        assert un["projet"]["depuis"] and "projet" not in deux
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
