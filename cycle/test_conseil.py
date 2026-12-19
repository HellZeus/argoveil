"""Test du cycle de conseil avec des pages et un moteur factices."""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conseil as A

PAPIER = "Le papier absorbe les éclaboussures pendant la peinture et se retire facilement."
BACHE = "La bâche protège un sol lisse des gouttes de peinture. Prévois 2 mètres de bâche."
LONG = "\n" + " ".join("mot" + a + b for a in "abcdefghijkl" for b in "abcdefghijkl")  # une vraie page est plus longue qu'une phrase
SITES = {"papier.exemple": PAPIER + LONG, "copie.exemple": PAPIER + LONG, "guide.wallonie.be": BACHE + LONG.replace("mot", "ligne")}


class Faux:
    appels = 0
    relit = 0

    def __enter__(self): return self
    def __exit__(self, *_): pass
    def trouver(self, demandes): return [[] for _ in demandes]

    def demander_json(self, texte, consigne, schema):
        self.__class__.appels += 1
        x = json.loads(texte)
        assert schema["type"] == "object" and schema["required"]
        if schema == A.PROFIL:
            return dict(sujet="protection sol peinture", deja=["sol", "élément inventé"], risque="aucun", genre="faire",
                        recherches=["protection sol peinture", "papier bâche comparatif", "peinture éviter éclaboussures"])
        if schema == A.EXTRACTION:
            page = x["page"].split("\n")[0]
            return dict(utile=True, methode_complete=True, faits=[dict(option="Bâche" if page == BACHE else "Papier", genre="avantage",
                                    texte=page, citation=page),
                               dict(option="Option inventée", genre="avantage", texte="Prévois 99 mètres.", citation=page),
                               dict(option="Citation inventée", genre="avantage", texte="Facile à laver.",
                                    citation="Citation assez longue mais absente de la page.")])
        if "questions" in schema["properties"]:
            return dict(options=[dict(nom=nom, preuves=[p["id"] for p in x["preuves"] if p["option"] == nom])
                                 for nom in ("Bâche", "Papier")],
                        questions=[dict(texte="Quel est le revêtement ?", cle="revetement", choix=[
                            dict(texte="Carrelage", option="Bâche"), dict(texte="Moquette", option="Papier")]),
                            dict(texte="Tu préfères quelle couleur ?", cle="couleur", choix=[
                                dict(texte="Bleu", option="Papier"), dict(texte="Vert", option="Papier")])])
        if "choix" in schema["properties"]:
            assert schema["properties"]["choix"]["properties"]["preuves"]["items"]["enum"] == [p["id"] for p in x["preuves"]]
            assert x["reponses"][0]["reponse"] == "inconnu"
            return dict(choix=dict(nom="Bâche", pourquoi="Elle protège un sol lisse. Elle est bleue. Tu peins.",
                                   preuves=["P999", *[p["id"] for p in x["preuves"] if p["option"] == "Bâche"]]))
        if "phrases" in schema["properties"]:
            self.__class__.relit += 1
            assert schema["properties"]["phrases"]["minItems"] == len(x["phrases"]) == 4
            return dict(choix_respecte_la_personne=self.relit > 1, probleme="Précise le type de sol.", phrases=["prouve", "pas_prouve", "dit_par_la_personne", "conseil_de_bon_sens"])
        if schema == A.FICHE:
            assert x["page"].startswith(BACHE)
            return dict(materiel=["2 mètres de bâche", "99 pinces"], etapes=["Étale la bâche.", "Couvre le sol."])
        return dict(recherches=["bâche papier peinture sol facile nettoyer"])


def test():
    panne = [False]
    recherches = []
    pages = []

    def chercher(texte, maxi, site=None):
        assert maxi == (4 if site else 8)
        recherches.append(texte)
        if panne[0]:
            raise OSError("panne simulée")
        return [dict(url=f"https://{site}/guide", title=site) for site in SITES]

    def lire(url):
        pages.append(url)
        return SITES[A.C.site(url)]

    def envoyer(n, **message):
        (A.boite() / f"{n}.json").write_text(json.dumps(message), encoding="utf-8")

    def demandes():
        return {d["id"]: d for d in A.C.lire(A.fichier())}

    def passer():
        return A.passage(Faux, chercher, lire, lambda url: url)

    Faux.appels = Faux.relit = 0
    with TemporaryDirectory() as dossier, patch.dict(os.environ, {"CYCLE_DONNEES": dossier, "CYCLE_REGLAGES": str(Path(dossier) / "reglages.json")}):
        A.boite().mkdir()
        assert A.reste() == 0
        envoyer(1, demande="Comment protéger le sol pendant la peinture ?")
        assert A.reste() == 1 and passer() == "D001"
        d = demandes()["D001"]
        assert d["etat"] == "attente" and len(d["questions"]) == 1 and A.reste() == 0
        assert d["travail"]["profil"]["deja"] == ["sol"]
        assert len(d["preuves"]) == len(pages) == 3
        assert d["sources"][0]["origine"] == d["sources"][1]["origine"]
        assert d["sources"][2]["officielle"] and not A.domaine("quechoisir.org", A.OFFICIELS)
        envoyer(2, id="D001", reponses=[])
        assert passer() == "" and demandes()["D001"]["etat"] == "attente"
        envoyer(3, id="D001", reponses=[""])
        panne[0] = True
        assert passer() == "D001" and A.reste() == 0
        d = demandes()["D001"]
        assert d["etat"] == "choisit" and d["essai"] > A.time.time()
        panne[0] = False
        with patch.object(A.time, "time", return_value=d["essai"] + 1):
            assert A.reste() == 1 and passer() == "D001"
        d = demandes()["D001"]
        r = d["resultat"]
        assert d["etat"] == "finie" and len(pages) == 3 and Faux.appels <= 14 and Faux.relit == 2
        assert r["confiance"] == "faible" and r["choix"]["preuves"] == ["P3"]
        assert r["choix"]["pourquoi"] == "Elle protège un sol lisse. Tu peins."
        assert r["a_suivre"] == dict(source="S3", materiel=["2 mètres de bâche"],
                                   etapes=["Étale la bâche.", "Couvre le sol."])
        assert r["changerait"] == "Si ta réponse était « Moquette », je regarderais plutôt : Papier."
        envoyer(30, demande="Mon loyer peut-il augmenter ?")
        assert passer() == "D002" and demandes()["D002"]["questions"] == [A.QUESTION_PAYS] and len(pages) == 3  # demandé avant de chercher
        envoyer(31, effacer="D002")
        for n in (4, 5, 6, 7):
            envoyer(n, demande="Comment protéger le sol pendant la peinture ?")
        assert passer() == "D002" and demandes()["D002"]["etat"] == "attente"
        assert (A.boite() / "7.json").exists() and len(demandes()) == 4
        assert passer() == "D003" and demandes()["D003"]["etat"] == "attente"
        envoyer(8, arreter="D002")
        envoyer(9, effacer="D001")
        assert passer() == "D004"
        assert demandes()["D002"]["etat"] == "arretee" and "D001" not in demandes()
        assert passer() == "D005"
    assert A.filtrer(dict(preuves=["P1 : 'C", "P1", "P1"]), A.objet(preuves=A.liste(A.choix("P1", "P2"), 3))) == dict(preuves=["P1"])
    assert not A.questions_utiles([dict(texte="Préfères-tu une crème ?", cle="creme", choix=[dict(texte="Oui", option="a"), dict(texte="Non", option="b")])], ("a", "b"), "brulure", [], "sante")
    assert set(A.SITES_RISQUE) == set(A.RISQUES)
    assert A.recherche_permise("peinture bois", "peinture bois", [])
    assert not A.recherche_permise("contacter a@b.be", "contacter a@b.be", [])
    assert not A.recherche_permise("comment peindre ce bois sans abîmer la table",
                                   "comment peindre ce bois sans abîmer la table", [])
    print("test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
