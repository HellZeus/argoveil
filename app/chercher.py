"""Recherche par les mots dans la base de la personne (donnees\\base\\faits.jsonl). Sans IA : marche même pendant une pause.
Test : python -I chercher.py test"""
import json
import math
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

VIDES = set("""a ai au aux avec ce ces cet cette comment combien dans de des du elle en es est et eu fait faire faut il ils je la le les leur lui
ma mais mes moi mon ne nos notre nous on ou par pas peut peux plus pour pourquoi quand que quel quelle quelles quels qui quoi sa sans se ses si
son sont sur ta te tes toi ton tu un une vos votre vous the of to is in and for how what""".split())
ORDRE = {"verifie": 0, "probable": 1, "montre": 2, "conflit": 3, "non_verifie": 4, "faux": 5}


def plat(t):
    """Minuscules, sans accents."""
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if not unicodedata.combining(c))


def mots(question):
    tous = list(dict.fromkeys(re.findall(r"[a-z0-9]+", plat(question))))
    utiles = [m for m in tous if m not in VIDES and (len(m) > 1 or m.isdigit())] or tous
    return [m[:-1] if len(m) > 4 and m[-1] in "sx" else m for m in utiles][:12]  # pluriel simple ; le reste par début de mot


def lire(fichier):
    """Lignes JSON de la base ; une ligne coupée par un arrêt est sautée."""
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
        if isinstance(f, dict) and f.get("texte"):
            faits.append(f)
    return faits


def chercher(faits, question, statut="", theme="", maxi=30):
    """Renvoie {"total", "faits", "themes"}. Sans question : les derniers faits.
    Chaque mot compte selon sa rareté dans la base ; un fait qui en a moins de la moitié est marqué « proche »."""
    themes = sorted({f.get("theme", "divers") for f in faits})
    faits = [f for f in faits if (not statut or f.get("statut") == statut) and (not theme or f.get("theme") == theme)]
    m = mots(question)
    if not m:
        trouves = [] if question.strip() else faits[::-1]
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
        trouves = [{**faits[i - 1], "proche": part[i] < total / 2} for i in gardes]
    cles = ("id", "theme", "sujet", "texte", "type", "statut", "preuve", "note", "source", "date", "proche")
    return {"total": len(trouves), "faits": [{k: f.get(k) for k in cles} for f in trouves[:maxi]], "themes": themes}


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
    assert chercher(b, "", maxi=1)["total"] == 3 and chercher([], "x") == {"total": 0, "faits": [], "themes": []}
    with tempfile.TemporaryDirectory() as d:
        p = Path(d, "faits.jsonl")
        assert lire(p) == []
        p.write_text(json.dumps(b[0], ensure_ascii=False) + '\n{"id": "coup', encoding="utf-8")
        assert [f["id"] for f in lire(p)] == ["F1"]
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
