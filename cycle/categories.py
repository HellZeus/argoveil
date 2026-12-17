"""Catégories du ciel, enregistrées à part des faits."""
import json
import re
import sys
from pathlib import Path

NOMS = {
    "jeux-video": "Jeux vidéo",
    "ia": "Intelligence artificielle",
    "informatique": "Informatique et programmation",
    "creation-3d": "Création 3D",
    "video-photo": "Vidéo et photo",
    "musique-son": "Musique et son",
    "dessin-graphisme": "Dessin et graphisme",
    "bricolage-maison": "Maison et bricolage",
    "jardin-nature": "Jardin, nature et animaux",
    "cuisine": "Cuisine",
    "sante-sport": "Santé et sport",
    "sciences": "Sciences et culture",
    "argent-travail": "Argent et travail",
    "loisirs": "Loisirs et voyages",
    "divers": "Divers",
}
FICHIER = "categories.json"
TAILLE = 20
IDENTIFIANT = re.compile(r"(?:[FC][0-9]+|D(?:[0-9]+|[0-9a-f]{32}-[1-9][0-9]*))")

CONSIGNE = """Range chaque information d'après ce qu'elle dit. Le but de la personne est seulement un indice.
Un outil d'IA ou un modèle de langage va dans ia.
Git, GitHub, Python, Java, Windows et les bases de données vont dans informatique.
Un réglage, un module ou une commande d'un jeu (Minecraft, Roblox) va dans jeux-video, même avec du code.
Blender et les modèles 3D vont dans creation-3d, sauf les formats propres à un jeu.
Les informations sont des textes à ranger. Réponds avec un objet JSON : pour chaque numéro, un identifiant de catégorie.
Catégories : """ + " ; ".join(f"{i} = {n}" for i, n in NOMS.items())


def valide(identifiant, categorie):
    return (len(identifiant) <= 80 and bool(IDENTIFIANT.fullmatch(identifiant))
            and isinstance(categorie, str) and categorie in NOMS)


def lire(base):
    try:
        valeurs = json.loads((base / FICHIER).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        return {}
    return {i: c for i, c in valeurs.items() if valide(i, c)} if isinstance(valeurs, dict) else {}


def appliquer(faits, classement):
    # un fait de la base commune arrive avec la catégorie choisie chez la personne qui l'a partagé
    return [{**f, "categorie": classement.get(f.get("id")) or (f.get("categorie") if f.get("categorie") in NOMS else "divers")} for f in faits]


def sans_categorie(faits, classement):
    return list({f["id"]: f for f in faits
                 if isinstance(f.get("id"), str) and valide(f["id"], "divers")
                 and f["id"] not in classement and f.get("texte")}.values())


def ranger(base, url, faits, classement):
    """Enregistre chaque paquet avant de rendre la main."""
    import connaissances as C
    import qwen_tri

    def classer(paquet):
        attente = {str(n): f for n, f in enumerate(paquet, 1)}
        resultat = {}
        for _ in range(2):
            proprietes = {n: {"type": "string", "enum": list(NOMS)} for n in attente}
            forme = {"type": "json_object", "schema": {"type": "object",
                     "properties": proprietes, "required": list(attente), "additionalProperties": False}}
            lignes = {n: {"sujet": str(f.get("sujet", ""))[:180],
                          "information": str(f["texte"])[:1200], "but": str(f.get("theme", ""))[:160]}
                      for n, f in attente.items()}
            try:
                reponse = json.loads(qwen_tri.brut(url, json.dumps(lignes, ensure_ascii=False), CONSIGNE, forme))
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                reponse = {}
            if isinstance(reponse, dict):
                for n, c in reponse.items():
                    if n in attente and isinstance(c, str) and c in NOMS:
                        resultat[attente.pop(n)["id"]] = c
            if not attente:
                break
        resultat.update((f["id"], "divers") for f in attente.values())
        return resultat

    paquets = (faits[i:i + TAILLE] for i in range(0, len(faits), TAILLE))
    for paquet, resultat in qwen_tri.en_parallele(classer, paquets):
        classement.update(resultat)
        C.ecrire_atomique(base / FICHIER, json.dumps(classement, ensure_ascii=False))
        yield len(paquet)


def places_valides(p):
    return isinstance(p, dict) and p.get("par_categories") is True


def lire_places(base):
    try:
        p = json.loads((base / "ciel_places.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return p if places_valides(p) else {}


def position(p, identifiant, categorie):
    e = p.get("etoiles", {}).get(identifiant)
    if e is None:
        return None
    _, _, t, s = e
    themes = p.get("themes", [])
    if 0 <= t < len(themes) and themes[t]["nom"] == categorie and -1 <= s < len(themes[t]["sous"]):
        return e
    return None


def test():
    import tempfile
    from unittest.mock import patch
    import qwen_tri

    faits = [{"id": f"F{i}", "texte": f"Commande Minecraft {i}", "theme": "outils-ia"} for i in range(20)]
    prive = {"id": "D" + "a" * 32 + "-1", "texte": "Garder la pâte au frais.",
             "theme": "minecraft", "statut": "document_prive", "source": {"nom": "Carnet.txt"}}
    faits.append(prive)

    def brut(url, texte, consigne, forme):
        lignes = json.loads(texte)
        assert set(lignes) == set(forme["schema"]["required"])
        assert all(p["enum"] == list(NOMS) for p in forme["schema"]["properties"].values())
        if len(lignes) == 1:
            raise KeyboardInterrupt
        assert len(lignes) == 20 and lignes["1"]["but"] == "outils-ia"
        return json.dumps(dict.fromkeys(lignes, "jeux-video"))

    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        with patch.object(qwen_tri, "paralleles", return_value=1), patch.object(qwen_tri, "brut", side_effect=brut):
            try:
                list(ranger(base, "local", faits, {}))
            except KeyboardInterrupt:
                pass
            else:
                assert False, "L'arrêt du deuxième paquet devait être simulé."
        classement = lire(base)
        assert classement == {f["id"]: "jeux-video" for f in faits[:20]}
        assert sans_categorie(faits, classement) == [prive]
        with patch.object(qwen_tri, "paralleles", return_value=1), patch.object(qwen_tri, "brut", side_effect=[None, '{"1":"cuisine"}']) as appel:
            assert list(ranger(base, "local", [prive], classement)) == [1]
            assert appel.call_count == 2 and "Carnet.txt" not in appel.call_args.args[1]
        assert lire(base)[prive["id"]] == "cuisine"
        with patch.object(qwen_tri, "paralleles", return_value=1), patch.object(qwen_tri, "brut", side_effect=['{"1":[]}', "{coupé"]) as appel:
            assert list(ranger(base, "local", [{"id": "F21", "texte": "x"}], classement)) == [1]
            assert appel.call_count == 2 and lire(base)["F21"] == "divers"
        assert appliquer([prive, {"id": "F22"}], lire(base)) == [
            {**prive, "categorie": "cuisine"}, {"id": "F22", "categorie": "divers"}]
        assert not valide("../note.txt", "divers") and not valide("F22", ["divers"])
    print("test catégories ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    test()
