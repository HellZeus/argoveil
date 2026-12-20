"""Étape « idees » : pour chaque sujet suivi, l'IA choisit dans les faits tirés des vidéos quelques idées à essayer, et dit ce que ça apporterait.
Une idée n'est pas un fait vérifié : elle renvoie toujours au fait (et à sa vidéo) dont elle vient.
Fichiers : base\\idees.jsonl (les idées), base\\idees_etat.json (faits déjà lus), base\\idees_avis.json ({fait: 1 utile, -1 pas utile}, écrit par la fenêtre seule). Test : python -I idees.py"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
import qwen_tri  # noqa: E402

PAR_PASSAGE, CANDIDATES, NEUFS, LUS = 3, 6, 12, 40  # idées par sujet et par jour ; proposées au tri ; faits nouveaux qu'il faut ; faits lus au plus
FIABLES = ("verifie", "probable", "montre")
CONSIGNE = """On te donne le but d'une personne, ses avis sur les idées passées, les idées déjà proposées, puis des informations numérotées tirées de vidéos.
Choisis les 6 informations, au plus, qui donnent les meilleures idées À ESSAYER pour atteindre ce but.
Une bonne idée est concrète, faisable par une personne seule, et change vraiment quelque chose pour ce but.
Propose ce qui ressemble aux idées jugées utiles ; évite le genre de celles jugées pas utiles.
Écarte ce qui n'a pas de lien direct avec le but, la publicité, et ce qui ressemble à une idée déjà proposée. Aucune bonne idée : liste vide.
"numero" : le numéro de l'information. "idee" : une phrase courte qui commence par un verbe à l'infinitif et dit quoi faire.
"apport" : une phrase courte, ce que ça apporterait pour ce but. N'ajoute aucun chiffre, nom ou résultat absent de l'information.
Réponds en français, en JSON seulement : {"idees": [{"numero": 1, "idee": "...", "apport": "..."}]}"""
FORME = {"type": "json_object", "schema": {"type": "object", "required": ["idees"], "properties": {"idees": {
    "type": "array", "maxItems": CANDIDATES, "items": {"type": "object", "required": ["numero", "idee", "apport"], "properties": {
        "numero": {"type": "integer"}, "idee": {"type": "string", "maxLength": 220}, "apport": {"type": "string", "maxLength": 220}}}}}}}
# Celui qui propose trouve toujours quelque chose : un second regard, une idée à la fois, sans voir les autres (20/12/2026 : 3 idées utiles sur 6 sans lui)
JUGE = """On te donne le but d'une personne, une idée à essayer pour ce but, et l'information d'où elle vient. Juge l'idée sévèrement.
"geste" : ce que la personne ferait concrètement, en quelques mots ; "rien de précis" si l'idée reste vague.
"domaine" : true si l'information parle du même genre de travail que le but ; false si elle vient d'un autre domaine et qu'il faut la transposer.
"banal" : true si toute personne qui a ce but le fait ou le sait déjà, ou si l'idée ne fait que redire le but avec d'autres mots.
"effet" : true seulement si on verrait une vraie différence pour ce but après l'avoir fait ; false si c'est décoratif ou anecdotique.
Réponds en français, en JSON seulement : {"geste": "...", "domaine": true, "banal": false, "effet": true}"""
FORME_JUGE = {"type": "json_object", "schema": {"type": "object", "required": ["geste", "domaine", "banal", "effet"], "properties": {
    "geste": {"type": "string", "maxLength": 160}, "domaine": {"type": "boolean"}, "banal": {"type": "boolean"}, "effet": {"type": "boolean"}}}}
qwen_tri.astra_texte.juges(CONSIGNE, JUGE)  # mesuré le 20/12/2026 sur 7 listes de faits : Sol garde 25 idées sur 37, Qwen 13 sur 39 et plus faibles


def fichier():
    return C.base() / "idees.jsonl"


def etat():
    try:
        return json.loads((C.base() / "idees_etat.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def bonne(serveur, but, fait, idee):
    """Second regard : concrète, du même domaine, pas banale, avec un effet. Réponse illisible : non (mieux vaut aucune idée)."""
    try:
        r = json.loads(qwen_tri.brut(serveur, f"BUT : {but}\n\nIDÉE : {idee['idee']}\nCE QU'ELLE APPORTERAIT : {idee['apport']}\n\nINFORMATION : {fait['sujet']} : {fait['texte'][:300]}", JUGE, FORME_JUGE))
    except ValueError:
        return False
    return isinstance(r, dict) and r.get("domaine") is True and r.get("banal") is False and r.get("effet") is True and "rien de pr" not in str(r.get("geste", "")).lower()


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
    notes = C.avis_idees(C.base())
    liste = lambda v: "\n".join(f"- {i['idee']}" for i in deja if notes.get(i["fait"]) == v)[-1500:] or "(aucune)"  # noqa: E731
    texte = (f"BUT : {but}\n\nJUGÉES UTILES PAR LA PERSONNE :\n{liste(1)}\n\nJUGÉES PAS UTILES :\n{liste(-1)}\n\nIDÉES DÉJÀ PROPOSÉES :\n" + ("\n".join(f"- {i['idee']}" for i in deja[-20:]) or "(aucune)")
             + "\n\nINFORMATIONS :\n" + "\n".join(f"{n}. {f['sujet']} : {f['texte'][:300]}" for n, f in enumerate(faits, 1)))
    proposees, pris = [], set()
    for x in json.loads(qwen_tri.brut(serveur, texte, CONSIGNE, FORME)).get("idees", []):
        n = x.get("numero")
        idee, apport = (" ".join(str(x.get(k) or "").split())[:220] for k in ("idee", "apport"))
        if type(n) is not int or not 1 <= n <= len(faits) or n in pris or not idee or not apport:
            continue
        f = faits[n - 1]
        if qwen_tri.chiffres(f"{idee} {apport}") - qwen_tri.chiffres(f"{f['sujet']} {f['texte']} {but}"):  # chiffre inventé
            continue
        pris.add(n)
        proposees.append((f, {"fait": f["id"], "idee": idee, "apport": apport}))
    with ThreadPoolExecutor(CANDIDATES) as ex:  # ensemble : un seul appel avec ChatGPT
        garde = list(ex.map(qwen_tri.astra_texte.actif(lambda x: bonne(serveur, but, *x)), proposees))
    return [i for (_, i), oui in zip(proposees, garde) if oui][:PAR_PASSAGE]


def lancer(avec_qwen):
    """Si ChatGPT regarde déjà les vidéos (« astra »), il choisit aussi les idées ; sans quota ou sans Codex, l'IA du PC prend les sujets qui restent."""
    if C.reglages().get("analyse") == "astra":
        try:
            return passage(qwen_tri.astra_texte.demarrer()[1])
        except qwen_tri.astra_texte.Erreur:
            if not faits_neufs():
                return 0
    return avec_qwen(passage)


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
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CYCLE_DONNEES"], os.environ["CYCLE_REGLAGES"] = tmp, str(Path(tmp) / "reglages.json")
        Path(tmp, "reglages.json").write_text('{"buts": {"a": "mieux jardiner", "b": "cuisiner"}, "pauses": ["b"]}', encoding="utf-8")
        C.base().mkdir(parents=True, exist_ok=True)
        R = C.reglages()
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
            vus, oui = [], {"geste": "arroser", "domaine": True, "banal": False, "effet": True}

            def faux(srv, texte, consigne, forme):
                vus.append(texte)
                return json.dumps({"idees": rep} if consigne == CONSIGNE else oui)
            qwen_tri.brut = faux
            for defaut in ({"domaine": False}, {"banal": True}, {"effet": False}, {"geste": "Rien de précis"}):  # second regard : une seule faiblesse suffit
                juste, oui = oui, {**oui, **defaut}
                assert choisir("srv", "but", bons, []) == [], defaut
                oui = juste
            C.ecrire_atomique(C.base() / "idees_avis.json", '{"F7": 1, "F8": -1}')
            vus.clear()
            choisir("srv", "but", bons, [{"fait": "F7", "idee": "Bêche"}, {"fait": "F8", "idee": "Chante"}])
            assert "PERSONNE :\n- Bêche\n" in vus[0] and "PAS UTILES :\n- Chante\n" in vus[0], vus[0]
            A = qwen_tri.astra_texte
            for analyse, quota, attendu in (("qwen", True, "srv"), ("astra", True, A.URL), ("astra", False, "srv")):  # qui choisit, et le repli
                def demarrer(quota=quota):
                    if not quota:
                        raise A.Erreur("plus de quota", "attendre")
                    return None, A.URL
                with patch.object(A, "demarrer", demarrer), patch.dict(globals(), passage=lambda s: s), patch.object(C, "reglages", lambda a=analyse: {**R, "analyse": a}):
                    assert lancer(lambda f: f("srv")) == attendu, (analyse, quota)
            assert passage("srv") == 1 and not faits_neufs()
        finally:
            qwen_tri.brut = avant
        assert [(i["theme"], i["fait"], i["idee"]) for i in C.lire(fichier())] == [("a", "F1", "Arrose 1 fois")] and len(etat()["a"]["lus"]) == NEUFS
    print("idees : ok")


if __name__ == "__main__":
    test()
