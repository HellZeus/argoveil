"""Étape « idees » : pour chaque sujet suivi, l'IA choisit dans les faits tirés des vidéos quelques idées à essayer, et dit ce que ça apporterait.
Une idée n'est pas un fait vérifié : elle renvoie toujours au fait (et à sa vidéo) dont elle vient.
Fichiers : base\\idees.jsonl (les idées) et base\\idees_etat.json (faits déjà lus). Test : python -I idees.py"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
import qwen_tri  # noqa: E402

PAR_PASSAGE, NEUFS, LUS = 3, 12, 40  # idées par sujet et par jour ; faits nouveaux qu'il faut ; faits lus au plus
FIABLES = ("verifie", "probable", "montre")
CONSIGNE = """On te donne le but d'une personne, les idées déjà proposées, puis des informations numérotées tirées de vidéos.
Choisis les 3 informations, au plus, qui donnent les meilleures idées À ESSAYER pour atteindre ce but.
Une bonne idée est concrète, faisable par une personne seule, et change vraiment quelque chose pour ce but.
Écarte ce qui n'a pas de lien direct avec le but, la publicité, et ce qui ressemble à une idée déjà proposée. Aucune bonne idée : liste vide.
"numero" : le numéro de l'information. "idee" : une phrase courte qui commence par un verbe et dit quoi faire.
"apport" : une phrase courte, ce que ça apporterait pour ce but. N'ajoute aucun chiffre, nom ou résultat absent de l'information.
Réponds en français, en JSON seulement : {"idees": [{"numero": 1, "idee": "...", "apport": "..."}]}"""
FORME = {"type": "json_object", "schema": {"type": "object", "required": ["idees"], "properties": {"idees": {
    "type": "array", "maxItems": PAR_PASSAGE, "items": {"type": "object", "required": ["numero", "idee", "apport"], "properties": {
        "numero": {"type": "integer"}, "idee": {"type": "string", "maxLength": 220}, "apport": {"type": "string", "maxLength": 220}}}}}}}
qwen_tri.astra_texte.petites(CONSIGNE)


def fichier():
    return C.base() / "idees.jsonl"


def etat():
    try:
        return json.loads((C.base() / "idees_etat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def faits_neufs(faits=None):
    """{sujet: ses faits utilisables pas encore lus ici, les plus sûrs et les plus récents d'abord}, s'il y en a assez et pas déjà fait aujourd'hui."""
    faits, vu, par = C.lire(C.base() / "faits.jsonl") if faits is None else faits, etat(), {}
    for f in faits:
        if f["statut"] in FIABLES and f.get("type") in ("outil", "astuce") and not f.get("remplace_par") and not str(f["source"].get("video", "")).startswith("doc_"):
            nom = next((n for n in C.buts() if f["theme"].startswith(n.strip())), "")
            if nom and C.actif(nom) and f["id"] not in set(vu.get(nom, {}).get("lus", ())):
                par.setdefault(nom, []).append(f)
    return {n: sorted(sorted(l, key=lambda f: f.get("date", ""), reverse=True), key=lambda f: FIABLES.index(f["statut"]))[:LUS]
            for n, l in par.items() if len(l) >= NEUFS and vu.get(n, {}).get("jour") != date.today().isoformat()}


def choisir(serveur, but, faits, deja):
    texte = (f"BUT : {but}\n\nIDÉES DÉJÀ PROPOSÉES :\n" + ("\n".join(f"- {i['idee']}" for i in deja[-20:]) or "(aucune)")
             + "\n\nINFORMATIONS :\n" + "\n".join(f"{n}. {f['sujet']} : {f['texte'][:300]}" for n, f in enumerate(faits, 1)))
    bonnes, pris = [], set()
    for x in json.loads(qwen_tri.brut(serveur, texte, CONSIGNE, FORME)).get("idees", []):
        n = x.get("numero")
        idee, apport = (" ".join(str(x.get(k) or "").split())[:220] for k in ("idee", "apport"))
        if type(n) is not int or not 1 <= n <= len(faits) or n in pris or not idee or not apport:
            continue
        f = faits[n - 1]
        if qwen_tri.chiffres(f"{idee} {apport}") - qwen_tri.chiffres(f"{f['sujet']} {f['texte']} {but}"):  # chiffre inventé
            continue
        pris.add(n)
        bonnes.append({"fait": f["id"], "idee": idee, "apport": apport})
    return bonnes[:PAR_PASSAGE]


def passage(serveur):
    travail, total = faits_neufs(), 0
    suivi = C.Suivi("idees", len(travail))
    for nom, faits in travail.items():
        suivi.en_cours(nom)
        tout, jour = C.lire(fichier()), date.today().isoformat()
        try:
            neuves = choisir(serveur, C.but_du_theme(nom), faits, [i for i in tout if i["theme"] == nom])
        except (ValueError, AttributeError, TypeError):  # réponse illisible : nouvel essai demain, les faits ne sont pas notés comme lus
            C.ecrire_atomique(C.base() / "idees_etat.json", json.dumps({**etat(), nom: {**etat().get(nom, {}), "jour": jour}}, ensure_ascii=False))
            suivi.fait(f"{nom} : réponse illisible")
            continue
        C.ecrire_jsonl(fichier(), tout + [{"theme": nom, "date": jour, **i} for i in neuves])
        lus = [*etat().get(nom, {}).get("lus", ()), *(f["id"] for f in faits)]
        C.ecrire_atomique(C.base() / "idees_etat.json", json.dumps({**etat(), nom: {"jour": jour, "lus": lus}}, ensure_ascii=False))
        total += len(neuves)
        suivi.fait(f"{nom} : {len(neuves)} idée(s)")
    suivi.fin()
    return total


def test():
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CYCLE_DONNEES"], os.environ["CYCLE_REGLAGES"] = tmp, str(Path(tmp) / "reglages.json")
        Path(tmp, "reglages.json").write_text('{"buts": {"a": "mieux jardiner", "b": "cuisiner"}, "pauses": ["b"]}', encoding="utf-8")
        C.base().mkdir(parents=True, exist_ok=True)
        f = lambda i, **x: {"id": f"F{i}", "theme": "a", "sujet": "s", "texte": f"Arroser {i} fois.", "type": "astuce", "statut": "verifie", "date": "2026-01-01", "source": {"video": "v"}, **x}  # noqa: E731
        bons = [f(i) for i in range(NEUFS)]
        assert not faits_neufs(bons[1:]) and not faits_neufs([{**x, "theme": "b"} for x in bons]) and len(faits_neufs(bons)["a"]) == NEUFS
        for refus in ({"statut": "faux"}, {"type": "pub"}, {"remplace_par": "F9"}, {"source": {"video": "doc_x"}}):
            assert not faits_neufs(bons[1:] + [f(99, **refus)]), refus
        C.ecrire_jsonl(C.base() / "faits.jsonl", bons)
        avant, rep = qwen_tri.brut, [{"numero": 2, "idee": "Arrose 1 fois", "apport": "Moins d'eau"}, {"numero": 2, "idee": "Encore", "apport": "x"}, {"numero": 99, "idee": "x", "apport": "x"},
                                     {"numero": 3, "idee": "Gagne 500 euros", "apport": "x"}, {"numero": 4, "idee": "", "apport": "x"}]
        try:
            qwen_tri.brut = lambda *a: "pas du JSON"
            assert passage("srv") == 0 and not faits_neufs() and "lus" not in etat()["a"]
            (C.base() / "idees_etat.json").unlink()
            qwen_tri.brut = lambda *a: json.dumps({"idees": rep})
            assert passage("srv") == 1 and not faits_neufs()
        finally:
            qwen_tri.brut = avant
        assert [(i["theme"], i["fait"], i["idee"]) for i in C.lire(fichier())] == [("a", "F1", "Arrose 1 fois")] and len(etat()["a"]["lus"]) == NEUFS
    print("idees : ok")


if __name__ == "__main__":
    test()
