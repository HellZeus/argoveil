"""Carte de la base commune : les faits validés et ceux qui attendent une vérification, avec leur place dans le ciel.
Fabriquée chaque heure par le serveur (site/web.py preparer), donnée par le chef (/carte), affichée dans Argoveil (« Savoir », bouton « Base commune »).
Un fait en attente part sans sa preuve : la personne qui vérifie cherche par elle-même. Aucun nom de participant.
Test : python -I carte.py test"""
import base64
import hashlib
import json
import math
import re
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import categories as A  # noqa: E402

FICHIER = "carte_commune.json"
MORCEAU = 600_000        # signes par réponse : un PC lit au plus 1 000 000 d'octets par réponse
MORCEAUX_MAX = 40
OCTETS_MAX = 60_000_000  # une fois décompressée
ETOILES_MAX = 100_000


def fabriquer(faits, places, classement):
    """Le fichier que le chef donne : {version, morceaux}."""
    faits = [{**{k: v for k, v in f.items() if f.get("statut") != "en_attente" or k != "preuve"}, "categorie": classement.get(f["id"], "divers")} for f in faits]
    brut = json.dumps({"faits": faits, "places": places}, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    texte = base64.b64encode(zlib.compress(brut, 9)).decode()
    return {"version": hashlib.sha256(brut).hexdigest()[:32], "morceaux": [texte[i:i + MORCEAU] for i in range(0, len(texte), MORCEAU)]}


def places_sures(p, ids):
    """Le serveur est une source non fiable : seules des places bien formées entrent, sinon la carte se range toute seule."""
    nombre = lambda x: type(x) in (int, float) and math.isfinite(x) and abs(x) < 1e6  # noqa: E731
    try:
        themes = [{"nom": t["nom"], **{k: t[k] for k in "xyr"}, "sous": [{"nom": str(s["nom"])[:80]} for s in t["sous"][:500]]} for t in p["themes"]]
        assert A.places_valides(p) and all(t["nom"] in A.NOMS and all(nombre(t[k]) for k in "xyr") for t in themes) and len({t["nom"] for t in themes}) == len(themes)
        etoiles = {i: e for i, e in p["etoiles"].items() if i in ids}
        assert all(len(e) == 4 and nombre(e[0]) and nombre(e[1]) and type(e[2]) is int and type(e[3]) is int for e in etoiles.values())
        return {"par_categories": True, "themes": themes, "etoiles": etoiles, "liens": [[a, b] for a, b in p["liens"][:10 * ETOILES_MAX] if a in ids and b in ids]}
    except (AssertionError, AttributeError, KeyError, TypeError, ValueError):
        return {}


def ouvrir(texte, propre):
    """(faits, places) d'une carte reçue. « propre » réduit un fait à ses champs permis."""
    d = zlib.decompressobj()
    brut = d.decompress(base64.b64decode(texte, validate=True), OCTETS_MAX)
    if not d.eof:
        raise ValueError("carte trop grosse ou coupée")
    recu = json.loads(brut)
    if not isinstance(recu, dict) or not isinstance(recu.get("faits"), list) or len(recu["faits"]) > ETOILES_MAX:
        raise ValueError("carte illisible")
    faits = {}
    for f in recu["faits"]:
        if isinstance(f, dict) and (m := re.fullmatch(r"C([1-9]\d{0,17})", str(f.get("id")))) and (p := propre({**f, "n": int(m[1])})):
            if attente := f.get("statut") == "en_attente":
                p["preuve"] = ""
            if not A.rayon_valide(p.get("categorie"), p.get("rayon")):
                p.pop("rayon", None)
            faits[f["id"]] = {**p, "id": f["id"], "commune": True, **({"statut": "en_attente"} if attente else {})}
    return list(faits.values()), places_sures(recu.get("places"), faits.keys())


def telecharger(client, base, propre):
    """Remplace la carte du PC si le serveur en a une plus récente. Vrai si elle a changé."""
    import connaissances as C
    cible = Path(base) / FICHIER
    avant = lire(base).get("version", "")
    r = client.envoyer("/carte", version=avant, morceau=0)
    version, nombre = r.get("version"), r.get("nombre")
    if not version or version == avant:
        return False
    if not isinstance(version, str) or type(nombre) is not int or not 0 < nombre <= MORCEAUX_MAX:
        raise ValueError("carte illisible")
    morceaux = [r["texte"]]
    for i in range(1, nombre):
        r = client.envoyer("/carte", version="", morceau=i)
        if r.get("version") != version:
            return False  # la carte vient de changer : la suite au passage suivant
        morceaux.append(r["texte"])
    faits, places = ouvrir("".join(morceaux), propre)
    C.ecrire_atomique(cible, json.dumps({"version": version[:64], "faits": faits, "places": places}, ensure_ascii=False))
    return True


def lire(base):
    try:
        d = json.loads((Path(base) / FICHIER).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("faits"), list) else {}
    except (OSError, ValueError):
        return {}


def test():
    import tempfile
    import commune
    s = {"video": "v", "url": "https://minecraft.wiki/w/essai"}
    faits = [{"id": "C1", "texte": "Validé.", "sujet": "a", "theme": "minecraft", "statut": "verifie", "preuve": "https://minecraft.wiki/w/a", "source": s},
             {"id": "C2", "texte": "En attente.", "sujet": "b", "theme": "minecraft", "statut": "en_attente", "preuve": "https://minecraft.wiki/w/secret", "source": s}]
    places = {"par_categories": True, "themes": [{"nom": "jeux-video", "x": 0, "y": 1.5, "r": 20, "c": 0, "sous": [{"nom": "Serveur"}]}],
              "etoiles": {"C1": [1, 2, 0, 0], "C2": [3, 4, 0, 0]}, "liens": [["C1", "C2"], ["C1", "C9"]]}
    f = fabriquer(faits, places, {"C1": "jeux-video", "C2": "jeux-video"})
    recus, p = ouvrir("".join(f["morceaux"]), commune.propre)
    assert [(x["id"], x["statut"], x["preuve"], x["categorie"]) for x in recus] == [("C1", "verifie", "https://minecraft.wiki/w/a", "jeux-video"), ("C2", "en_attente", "", "jeux-video")]
    assert p["etoiles"] == places["etoiles"] and p["liens"] == [["C1", "C2"]] and fabriquer(faits, places, {}) ["version"] != f["version"]
    g = fabriquer([{**faits[0], "rayon": "jv-redstone"}, {**faits[1], "rayon": "cu-pain"}], places, {"C1": "jeux-video", "C2": "jeux-video"})
    assert [x.get("rayon") for x in ouvrir("".join(g["morceaux"]), commune.propre)[0]] == ["jv-redstone", None]  # un rayon d'une autre catégorie est écarté
    assert not any("rayon" in x for x in recus)  # ancienne carte, sans rayon
    assert "secret" not in zlib.decompress(base64.b64decode("".join(f["morceaux"]))).decode()
    # serveur malhonnête : champs en trop, faux numéros, places folles, archive trop grosse
    emballer = lambda d: base64.b64encode(zlib.compress(json.dumps(d).encode())).decode()  # noqa: E731
    recus, p = ouvrir(emballer({"faits": [{**faits[0], "evil": 1, "preuve": "javascript:x"}, {**faits[0], "id": "F1"}, {**faits[0], "id": "C1<b>"}, 3],
                                "places": {**places, "etoiles": {"C1": [1e99, 2, 0, 0]}}}), commune.propre)
    assert [x["id"] for x in recus] == ["C1"] and "evil" not in recus[0] and recus[0]["preuve"] == "" and p == {}
    for mauvais in ("%%%", emballer([]), emballer({"faits": 3}), base64.b64encode(zlib.compress(b" " * (OCTETS_MAX + 10))).decode(), base64.b64encode(zlib.compress(b"{}" * 99)[:-6]).decode()):
        try:
            ouvrir(mauvais, commune.propre)
        except ValueError:
            continue
        raise AssertionError(mauvais[:40])

    class Client:
        appels = []

        def envoyer(self, chemin, version, morceau):
            self.appels.append(morceau)
            if version == self.f["version"]:
                return {"version": version}
            return {"version": self.f["version"], "nombre": len(self.f["morceaux"]), "texte": self.f["morceaux"][morceau]}
    with tempfile.TemporaryDirectory() as d:
        texte = "".join(f["morceaux"])
        c = Client()
        c.f = {**f, "morceaux": [texte[:50], texte[50:100], texte[100:]]}
        assert telecharger(c, d, commune.propre) and c.appels == [0, 1, 2] and len(lire(d)["faits"]) == 2
        assert not telecharger(c, d, commune.propre) and c.appels[3:] == [0]  # rien de neuf : une seule petite demande
        c.f = fabriquer(faits[:1], places, {})
        assert telecharger(c, d, commune.propre) and [x["id"] for x in lire(d)["faits"]] == ["C1"]  # un fait retiré du serveur disparaît aussi ici
    print("carte : test ok")


if __name__ == "__main__":
    test()
