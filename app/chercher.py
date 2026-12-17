"""Recherche dans la base de la personne (donnees\\base\\faits.jsonl), par les mots, et par le sens si l'appelant donne « proches »
(cycle\\sens.py, modèle facultatif). Marche même pendant une pause.
Test : python -I chercher.py test"""
import json
import math
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from pathlib import Path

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


def lire(fichier):
    """La base, avec l'état du projet GitHub de chaque preuve (depots.jsonl, voisin, écrit par cycle\\depots.py)."""
    faits, suivis = avec_anciennes([f for f in lignes_json(fichier) if f.get("texte")]), {d.get("depot"): d for d in lignes_json(Path(fichier).with_name("depots.jsonl"))}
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


def chercher(faits, question, statut="", theme="", maxi=30, proches=None, parmi=None):
    """Renvoie {"total", "faits", "themes"}. Sans question : les derniers faits.
    Un sujet seul : ses faits, les plus sûrs d'abord. parmi = identifiants permis.
    Chaque mot compte selon sa rareté dans la base ; un fait qui en a moins de la moitié est marqué « proche ».
    proches = {id: ressemblance} : les deux classements sont additionnés, un fait sans aucun des mots est marqué « par_sens »."""
    themes = sorted({f.get("theme", "divers") for f in faits})
    # une version remplacée ne sort que par le filtre « perdu » : sinon on ne montre que l'actuelle
    faits = [f for f in faits if (f.get("avant") if statut == "perdu" else not f.get("remplace_par") and (not statut or f.get("statut") == statut)) and (not theme or f.get("theme") == theme) and (parmi is None or f.get("id") in parmi)]
    m = mots(question)
    if not m:
        trouves = [] if question.strip() else sorted(faits[::-1], key=lambda f: ORDRE.get(f.get("statut"), 9)) if theme else faits[::-1]
    else:
        # shortcut: index refait à chaque question (environ 0,1 s pour 4 000 faits), à garder en mémoire au-delà de 50 000
        c = sqlite3.connect(":memory:")
        try:
            c.execute("CREATE VIRTUAL TABLE t USING fts5(sujet, texte, theme)")
            c.executemany("INSERT INTO t(rowid, sujet, texte, theme) VALUES (?,?,?,?)",
                          ((i, plat(f.get("sujet", "")), plat(f["texte"]), plat(f.get("theme", "")).replace("-", " ")) for i, f in enumerate(faits, 1)))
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
            par_sens = sorted((i for i, f in enumerate(faits, 1) if f.get("id") in proches), key=lambda i: -proches[faits[i - 1]["id"]])[:50]
            note = {}
            for liste in (gardes, par_sens):
                for rang, i in enumerate(liste, 1):
                    note[i] = note.get(i, 0) + 1 / (60 + rang)
            gardes = sorted(note, key=lambda i: (faits[i - 1].get("statut") == "faux", -note[i]))
        trouves = [{**faits[i - 1], "proche": i in part and part[i] < total / 2, "par_sens": i not in part} for i in gardes]
    cles = ("id", "theme", "sujet", "texte", "type", "statut", "preuve", "note", "source", "date", "proche", "par_sens", "anciennes", "remplace_par", "projet")
    # date = jour du dernier contrôle : l'entrée dans la base, ou « verifie_le » si la recherche poussée a conclu plus tard
    return {"total": len(trouves), "ids": [f.get("id") for f in trouves] if m else [], "partiels": [f.get("id") for f in trouves if f["proche"] or f["par_sens"]] if m else [], "faits": [{**{k: f.get(k) for k in cles}, "date": f.get("verifie_le") or f.get("date"), "perdu": bool(f.get("avant"))} for f in trouves[:maxi]], "themes": themes}


def places(base):
    """Le ciel calculé par cycle\\ciel_places.py ; vide s'il n'existe pas encore."""
    try:
        return json.loads((Path(base) / "ciel_places.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def ciel(faits, p=None):
    """Une étoile par fait actuel, sans son texte : [id, rang du sujet, statut, sujet, vidéo, date, x, y, sous-sujet ou -1], et les liens entre elles.
    Un fait ou un sujet que « places » ne connaît pas encore est posé simplement, en spirale."""
    p, faits = p or {}, [f for f in faits if not f.get("remplace_par")]
    themes = [{"nom": t["nom"], "x": t["x"], "y": t["y"], "r": t["r"], "c": t["c"], "sous": [s.get("nom") or s["mots"] for s in t["sous"]]} for t in p.get("themes", [])]
    rang = {t["nom"]: i for i, t in enumerate(themes)}
    for nom, n in Counter(f.get("theme", "divers") for f in faits).most_common():
        if nom in rang:
            continue
        a, d, r = 2.4 * len(themes), 0, 6.5 * math.sqrt(n) + 14
        while any(math.hypot(d * math.cos(a) - t["x"], d * math.sin(a) - t["y"]) < r + t["r"] for t in themes):
            d += 8
        rang[nom] = len(themes)
        themes.append({"nom": nom, "x": round(d * math.cos(a), 1), "y": round(d * math.sin(a), 1), "r": round(r, 1), "c": min(set(range(len(themes) + 1)) - {t["c"] for t in themes}), "sous": []})
    places_, etoiles = p.get("etoiles", {}), []
    poses = Counter(t for _, _, t, _ in places_.values())
    for f in faits:
        t = rang[f.get("theme", "divers")]
        x, y, ou, s = places_.get(f.get("id"), (0, 0, None, -1))
        if ou != t:
            a, d, s = 2.4 * poses[t], 6.5 * math.sqrt(poses[t] + .5), -1
            x, y = round(themes[t]["x"] + d * math.cos(a), 1), round(themes[t]["y"] + d * math.sin(a), 1)
            poses[t] += 1
        etoiles.append([f.get("id"), t, f.get("statut"), str(f.get("sujet", ""))[:80], (f.get("source") or {}).get("video", ""), f.get("date"), x, y, s])
    n = {e[0]: i for i, e in enumerate(etoiles)}
    return {"themes": themes, "videos": len({e[4] for e in etoiles if e[4]}), "etoiles": etoiles, "liens": [[n[a], n[b]] for a, b in p.get("liens", []) if a in n and b in n]}


def repondre(faits, q, p=None, proches=None):
    """Réponse à /chercher : mots, fiabilité, sujet, sous-sujet (son rang dans le ciel) et nombre de fiches voulues."""
    theme, sous, parmi, maxi = q.get("theme", ""), q.get("sous", ""), None, q.get("maxi", "")
    if theme and sous.isdecimal():
        noms = [t["nom"] for t in (p or {}).get("themes", [])]
        parmi = {i for i, (_, _, t, s) in (p or {}).get("etoiles", {}).items() if s == int(sous) and noms[t] == theme}
    return chercher(faits, q.get("q", ""), q.get("statut", ""), theme, min(int(maxi), 5000) if maxi.isdecimal() else 30, proches, parmi)


def test():
    import tempfile
    b = [{"id": "F1", "theme": "video-montage", "sujet": "Découpe des silences", "texte": "auto-editor enlève les blancs.", "statut": "probable"},
         {"id": "F2", "theme": "video-montage", "sujet": "Silence", "texte": "La commande coupe les silences d'une vidéo.", "statut": "faux"},
         {"id": "F3", "theme": "minecraft-serveur", "sujet": "Rechargement", "texte": "/mm reload recharge MythicMobs en 1.21.4", "statut": "verifie"}]
    ids = lambda *a, **k: [f["id"] for f in chercher(b, *a, **k)["faits"]]  # noqa: E731
    assert ids("Comment découper un silence ?") == ["F1", "F2"]  # accents, pluriel, « faux » en dernier
    assert ids("/mm reload") == ["F3"] and ids("MYTHICMOBS") == ["F3"]
    assert ids("") == ["F3", "F2", "F1"] and ids("???") == [] and ids("recette de gâteau") == []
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
    assert chercher(b, "", maxi=1)["total"] == 3 and chercher([], "x") == {"total": 0, "ids": [], "partiels": [], "faits": [], "themes": []}
    assert chercher(b, "silence", maxi=1)["ids"] == ["F1", "F2"] and chercher(b, "silence xylophone")["partiels"] and chercher(b, "")["ids"] == []  # tous les résultats, pour la constellation
    c = ciel([{**b[0], "source": {"video": "v1"}, "date": "2026-01-02"}, b[2], {**b[1], "remplace_par": "F1"}])
    assert {t["nom"] for t in c["themes"]} == {"minecraft-serveur", "video-montage"} and c["videos"] == 1 and [e[0] for e in c["etoiles"]] == ["F1", "F3"]
    assert c["etoiles"][0][2:6] == ["probable", "Découpe des silences", "v1", "2026-01-02"] and math.dist(*[(t["x"], t["y"]) for t in c["themes"]]) >= sum(t["r"] for t in c["themes"])
    p = {"themes": [{"nom": "video-montage", "x": 5, "y": 5, "r": 30, "c": 3, "sous": [{"mots": "Coupe", "nom": "Silences"}, {"mots": "Son"}]}], "etoiles": {"F1": [1, 2, 0, 1], "F3": [8, 8, 0, 0]}, "liens": [["F1", "F2"], ["F1", "parti"]]}
    c = ciel(b, p)  # F2 n'a pas encore de place, F3 a changé de sujet
    assert c["etoiles"][0][6:] == [1, 2, 1] and c["etoiles"][1][8] == c["etoiles"][2][8] == -1 and c["liens"] == [[0, 1]]
    assert c["themes"][0]["sous"] == ["Silences", "Son"] and [t["c"] for t in c["themes"]] == [3, 0] and ciel([]) == {"themes": [], "videos": 0, "etoiles": [], "liens": []}
    assert repondre(b, {"theme": "video-montage", "sous": "1"}, p)["total"] == 1 and repondre(b, {"maxi": "1"})["total"] == 3 and len(repondre(b, {"maxi": "1"})["faits"]) == 1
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
