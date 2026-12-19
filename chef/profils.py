"""Essai local des profils, dans profils.sqlite.

  python -I chef/profils.py DOSSIER inviter [NUMERO_DU_PARRAIN]
  python -I chef/profils.py DOSSIER verifier
  python -I chef/profils.py DOSSIER a_trancher
  python -I chef/profils.py DOSSIER trancher NUMERO valide|refuse
  python -I chef/profils.py DOSSIER gardien NUMERO
  python -I chef/profils.py test
"""
import json
import re
import secrets
import sys
import time
import unicodedata
from datetime import date
from getpass import getpass
from pathlib import Path
from urllib.parse import urlsplit

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE / "chef"), str(RACINE / "outils")]
from chef import Chef, PERMIS, SCHEMA, decider, empreinte, lire_reponse
from fouille import fouiller

JOUR = 86400
AGE_MIN = 2 * JOUR
ENVOIS_PAR_JOUR = 5
BUT_COMMUN = 100
CONFIRMATIONS = 2
ACCEPTES_CONTRIBUTEUR = 1
ACCEPTES_VERIFICATEUR = 3
BONS_AVIS_VERIFICATEUR = 5
ERREURS_PAR_RETRAIT = 2
DUREE_ERREURS = 30 * JOUR
STATUTS = ("Nouveau", "Contributeur", "Vérificateur", "Gardien")

SCHEMA_PROFILS = """
CREATE TABLE IF NOT EXISTS profils(
  numero TEXT PRIMARY KEY, pseudo TEXT, comparaison TEXT UNIQUE, inscrit REAL,
  groupe TEXT UNIQUE, parrain TEXT, gardien INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS envois(
  tache INTEGER PRIMARY KEY, auteur TEXT, jour TEXT);
CREATE INDEX IF NOT EXISTS envois_auteur_jour ON envois(auteur, jour);
CREATE TABLE IF NOT EXISTS journal(
  quand REAL NOT NULL, tache INTEGER, personne TEXT, decision TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS journal_avis AFTER INSERT ON avis BEGIN
  INSERT INTO journal VALUES(NEW.quand, NEW.tache, NEW.volontaire, NEW.sens);
END;
CREATE TRIGGER IF NOT EXISTS journal_refus AFTER INSERT ON refus BEGIN
  INSERT INTO journal VALUES(NEW.quand, NEW.tache, NEW.volontaire, 'preuve_refusee');
END;
CREATE TRIGGER IF NOT EXISTS journal_etat AFTER UPDATE OF etat ON taches
WHEN NEW.etat IN ('valide','sans_preuve','equipe','refuse','retire') AND OLD.etat<>NEW.etat BEGIN
  INSERT INTO journal VALUES(strftime('%s','now'), NEW.id, NULL, NEW.etat);
END;
"""

REFUS = {
    "sans_preuve": "Deux personnes n’ont trouvé aucune preuve.",
    "refuse": "L’équipe a jugé les preuves insuffisantes.",
}


def comparaison(pseudo):
    sans_accents = "".join(c for c in unicodedata.normalize("NFKD", pseudo.casefold())
                          if not unicodedata.combining(c))
    return (re.sub(r"[-_]", "", sans_accents)
            .translate(str.maketrans({"0": "o", "1": "l", "i": "l", "3": "e", "4": "a",
                                     "5": "s", "7": "t", "8": "b", "œ": "oe", "æ": "ae"})))


OFFICIELS = tuple(comparaison(mot) for mot in (
    "Argoveil", "admin", "équipe", "modérateur", "officiel", "propriétaire", "support", "système", *STATUTS))


def verifier_texte(texte):
    """Filtre les coordonnées, chemins et formats de clés reconnaissables."""
    if (fouiller(texte) or re.search(r"[@\\]|(?:\b[A-Za-z]:|(?<!\w)~?)/|"
                                     r"\b(?:mot de passe|password|token|secret|bearer)\s*[:=]\s*\S|"
                                     r"[A-Za-z0-9_-]{32,}", texte, re.I)):
        raise ValueError("Retire les adresses, les chemins ou les codes privés.")


class Profils(Chef):
    fichier_db = "profils.sqlite"
    schema = SCHEMA + SCHEMA_PROFILS
    minimum_equipe = CONFIRMATIONS
    profil_inconnu = "complet"  # des personnes, pas un petit modèle
    permis = (PERMIS + " AND NOT EXISTS (SELECT 1 FROM envois e WHERE e.tache=taches.id AND e.auteur=:nom)"
              " AND NOT EXISTS (SELECT 1 FROM avis a JOIN profils ancien ON ancien.numero=a.volontaire"
              " JOIN profils moi ON moi.numero=:nom AND (moi.parrain IN (ancien.parrain, ancien.groupe)"
              " OR moi.groupe=ancien.parrain) WHERE a.tache=taches.id)"
              " AND NOT EXISTS (SELECT 1 FROM envois e JOIN profils lui ON lui.numero=e.auteur"
              " JOIN profils moi ON moi.numero=:nom AND (moi.parrain IN (lui.parrain, lui.groupe)"
              " OR moi.groupe=lui.parrain) WHERE e.tache=taches.id)")

    def __init__(self, dossier):
        super().__init__(dossier)
        self.db.execute("PRAGMA secure_delete=ON")

    @staticmethod
    def decision(avis):
        return decider(avis, autres=CONFIRMATIONS)

    def peut_verifier(self, db, nom, maintenant):
        return db.execute(
            "SELECT 1 FROM profils JOIN volontaires ON nom=numero "
            "WHERE numero=? AND actif=1 AND inscrit<=?", (nom, maintenant - AGE_MIN)).fetchone() is not None

    def inviter(self, parrain=None):
        cle = secrets.token_urlsafe(32)
        with self.ecrire() as db:
            groupe = None
            if parrain is not None:
                ligne = db.execute("SELECT groupe FROM profils WHERE numero=? AND inscrit IS NOT NULL", (parrain,)).fetchone()
                if ligne is None:
                    raise ValueError("Ce numéro de parrain est inconnu.")
                groupe = ligne["groupe"]
            while True:
                numero = str(100_000_000 + secrets.randbelow(900_000_000))
                if not db.execute("SELECT 1 FROM profils WHERE numero=?", (numero,)).fetchone():
                    break
            db.execute("INSERT INTO profils(numero, groupe, parrain) VALUES(?,?,?)",
                       (numero, secrets.token_hex(16), groupe))
            db.execute("INSERT INTO volontaires(nom, empreinte) VALUES(?,?)", (numero, empreinte(cle)))
        return cle

    def empreinte_active(self, numero):
        with self.verrou:
            ligne = self.db.execute("SELECT empreinte FROM volontaires WHERE nom=? AND actif=1", (numero,)).fetchone()
        return ligne["empreinte"] if ligne else None

    def renommer(self, numero, pseudo):
        pseudo = unicodedata.normalize("NFC", pseudo.strip())
        if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿŒœŸ0-9][A-Za-zÀ-ÖØ-öø-ÿŒœŸ0-9_-]{2,23}", pseudo):
            raise ValueError("Choisis un pseudo de 3 à 24 caractères, avec des lettres, chiffres, tirets ou tirets bas.")
        cle = comparaison(pseudo)
        if len(cle) < 3 or not any(c.isalpha() for c in pseudo) or any(m in cle for m in OFFICIELS):
            raise ValueError("Choisis un autre pseudo. Les mots officiels sont réservés.")
        with self.ecrire() as db:
            if not self.empreinte_active(numero):
                raise ValueError("Cette invitation a été fermée.")
            if db.execute("SELECT 1 FROM profils WHERE comparaison=? AND numero<>?", (cle, numero)).fetchone():
                raise ValueError("Ce pseudo ressemble trop à un pseudo déjà utilisé.")
            db.execute("UPDATE profils SET pseudo=?, comparaison=?, inscrit=coalesce(inscrit,?) WHERE numero=?",
                       (pseudo, cle, time.time(), numero))

    def envoyer(self, numero, texte):
        texte = texte.strip()
        if not 10 <= len(texte) <= 2000 or any(not c.isprintable() and c not in "\r\n\t" for c in texte):
            raise ValueError("Écris une information de 10 à 2 000 caractères.")
        verifier_texte(texte)
        with self.ecrire() as db:
            if not db.execute("SELECT 1 FROM profils WHERE numero=? AND inscrit IS NOT NULL", (numero,)).fetchone():
                raise ValueError("Choisis d’abord un pseudo.")
            jour = date.today().isoformat()
            if db.execute("SELECT count(*) FROM envois WHERE auteur=? AND jour=?", (numero, jour)).fetchone()[0] >= ENVOIS_PAR_JOUR:
                raise ValueError("Tu as atteint la limite d’envois pour aujourd’hui.")
            ajout = self.ajouter_fait(db, {"texte": texte, "type": "astuce"})
            if not ajout or not ajout.rowcount:
                raise ValueError("Cette information a déjà été envoyée.")
            db.execute("INSERT INTO envois VALUES(?,?,?)", (ajout.lastrowid, numero, jour))
            db.execute("INSERT INTO journal VALUES(?,?,?,'envoi')", (time.time(), ajout.lastrowid, numero))
            return ajout.lastrowid

    def niveau(self, db, numero):
        acceptes = db.execute("SELECT count(*) FROM envois e JOIN taches t ON t.id=e.tache "
                              "WHERE e.auteur=? AND t.etat='valide'", (numero,)).fetchone()[0]
        bons = db.execute("SELECT count(*) FROM avis a JOIN taches t ON t.id=a.tache "
                          "WHERE a.volontaire=? AND a.sens='pour' AND t.etat='valide'", (numero,)).fetchone()[0]
        erreurs = db.execute("SELECT count(*) FROM journal WHERE personne=? AND quand>=? AND "
                             "(decision='preuve_refusee' OR decision='pour' AND tache IN (SELECT tache FROM pieges))",
                             (numero, time.time() - DUREE_ERREURS)).fetchone()[0]
        niveau = 0
        if acceptes >= ACCEPTES_CONTRIBUTEUR:
            niveau = 1
        if acceptes >= ACCEPTES_VERIFICATEUR and bons >= BONS_AVIS_VERIFICATEUR:
            niveau = 2
        return niveau, erreurs // ERREURS_PAR_RETRAIT

    def donner_gardien(self, numero):
        with self.ecrire() as db:
            if self.niveau(db, numero) != (2, 0):
                raise ValueError("Ce profil doit d’abord avoir le statut Vérificateur.")
            if db.execute("UPDATE profils SET gardien=1 WHERE numero=? AND gardien=0", (numero,)).rowcount:
                db.execute("INSERT INTO journal VALUES(?,NULL,?,'gardien')", (time.time(), numero))

    def lire_profil(self, numero):
        with self.ecrire() as db:
            profil = db.execute("SELECT pseudo, gardien FROM profils JOIN volontaires ON nom=numero "
                                "WHERE numero=? AND actif=1", (numero,)).fetchone()
            if not profil:
                return None
            niveau, retrait = self.niveau(db, numero)
            if niveau == 2 and profil["gardien"]:
                niveau = 3
            envois = [{"texte": json.loads(t["fait"])["texte"], "etat": t["etat"], "confirmations": t["confirmations"]}
                      for t in db.execute(
                          "SELECT t.fait, t.etat, (SELECT count(*) FROM avis a JOIN volontaires v ON v.nom=a.volontaire "
                          "WHERE a.tache=t.id AND a.sens='pour' AND v.actif=1) confirmations "
                          "FROM envois e JOIN taches t ON t.id=e.tache WHERE e.auteur=? ORDER BY t.id DESC", (numero,))]
            total = db.execute("SELECT count(*) FROM envois e JOIN taches t ON t.id=e.tache "
                               "WHERE t.etat='valide'").fetchone()[0]
            return {"pseudo": profil["pseudo"], "numero": numero, "statut": STATUTS[max(0, niveau - retrait)],
                    "envois": envois, "total": total}

    def supprimer(self, numero):
        with self.ecrire() as db:
            if not db.execute("DELETE FROM volontaires WHERE nom=?", (numero,)).rowcount:
                return
            db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL, reponse=NULL "
                       "WHERE volontaire=? AND etat IN ('en_cours','recu')", (numero,))
            db.execute("UPDATE taches SET etat='a_faire' WHERE etat='equipe' "
                       "AND id IN (SELECT tache FROM avis WHERE volontaire=?)", (numero,))
            db.execute("UPDATE taches SET etat='retire', fait='{}', source='{}', cle='retire-'||id, "
                       "resultat=NULL, volontaire=NULL, jeton=NULL, reponse=NULL "
                       "WHERE etat<>'valide' AND id IN (SELECT tache FROM envois WHERE auteur=?)", (numero,))
            for table in ("avis", "refus"):
                db.execute(f"DELETE FROM {table} WHERE volontaire=? OR tache IN (SELECT id FROM taches WHERE etat='retire')", (numero,))
            db.execute("UPDATE journal SET personne=NULL WHERE personne=?", (numero,))
            db.execute("UPDATE envois SET auteur=NULL, jour=NULL WHERE auteur=?", (numero,))
            db.execute("UPDATE profils SET pseudo=NULL, comparaison=NULL, inscrit=NULL, groupe=NULL, parrain=NULL, gardien=0 "
                       "WHERE numero=?", (numero,))
            db.execute("INSERT INTO journal VALUES(?,NULL,NULL,'profil_supprime')", (time.time(),))


def preuve(url, citation):
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or u.username is not None or u.query or u.fragment:
        raise ValueError("Indique l’adresse publique de la page, sans code ni paramètres.")
    verifier_texte(u.netloc + " " + u.path.lstrip("/"))
    verifier_texte(citation)
    return {"url": url, "citation": citation}


def verifier(c):
    numero = c.qui(getpass("Ton code : ").strip())
    if not numero:
        raise ValueError("Ce code ne marche pas.")
    while c.controler_une():
        pass
    t = c.donner(numero)
    if not t:
        print("Aucune information à vérifier pour toi pour le moment.")
        return
    print(t["fait"]["texte"])
    avis = input("Ton avis : confirme, contredit, sans preuve ou retour ? ").strip().lower()
    if avis == "retour":
        c.rendre(numero, t["id"], t["jeton"])
        return
    if avis not in ("confirme", "contredit", "sans preuve"):
        raise ValueError("Choisis confirme, contredit, sans preuve ou retour.")
    preuves = []
    if avis != "sans preuve":
        url = input("Adresse de la page de preuve : ").strip()
        citation = input("Phrase qui sert de preuve : ").strip()
        preuves.append(preuve(url, citation))
    reponse = lire_reponse({"preuves": preuves, "conflit": avis == "contredit"})
    if c.recevoir(numero, t["id"], t["jeton"], reponse) == "trop_tard":
        raise ValueError("Cette information a été reprise. Demande une nouvelle vérification.")
    while c.controler_une():
        pass
    print("Ton avis a été envoyé.")


def test():
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    def refuse(action, mot):
        try:
            action()
        except ValueError as e:
            assert mot in str(e), str(e)
        else:
            raise AssertionError(mot)

    with tempfile.TemporaryDirectory() as dossier:
        c = Profils(dossier)
        autre = Profils(dossier)
        phrase = "Le port par défaut est 25565 partout."
        codes = [c.inviter() for _ in range(3)]
        auteur, parrain, indep = [c.qui(code) for code in codes]
        try:
            for n, pseudo in zip((auteur, parrain, indep), ("Éclat", "Nuage", "Plume")):
                c.renommer(n, pseudo)
            x, y = [c.qui(c.inviter(parrain)) for _ in range(2)]
            seul = c.qui(c.inviter())
            c.renommer(seul, "Caillou")
            assert len({auteur, parrain, indep, x, y}) == 5
            assert all(code not in c.db.execute("SELECT empreinte FROM volontaires WHERE nom=?", (auteur,)).fetchone()[0]
                       for code in codes)
            refuse(lambda: c.renommer(x, "E-c_l4t"), "ressemble")
            refuse(lambda: c.renommer(x, "Equ1pe"), "officiels")
            refuse(lambda: c.renommer(x, "A♥B"), "caractères")
            refuse(lambda: c.renommer(x, "777"), "autre pseudo")
            refuse(lambda: c.inviter("absent"), "inconnu")
            refuse(lambda: c.envoyer(auteur, r"Regarde C:\demo\preuve"), "privés")
            refuse(lambda: preuve("https://example.org/a?code=x", "preuve"), "paramètres")
            c.renommer(x, "Tulipe")
            c.renommer(y, "Rivière")
            id_ = c.envoyer(auteur, phrase)
            refuse(lambda: autre.envoyer(auteur, phrase.upper()), "déjà")
            assert c.donner(x) is None and c.pour(x) == 0
            c.db.execute("UPDATE profils SET inscrit=inscrit-?", (AGE_MIN + 1,))
            assert c.donner(auteur) is None and c.pour(auteur) == 0
            assert c.donner(x)["id"] == id_
            t = c.donner(x)
            bonne = lire_reponse({"preuves": [preuve("https://minecraft.wiki/a", phrase)]})
            assert c.recevoir(x, t["id"], t["jeton"], bonne) == "recu"
            assert c.recevoir(x, t["id"], t["jeton"], bonne) == "deja_recu"
            rendez_vous = Barrier(2)

            def page(_):
                rendez_vous.wait(5)
                return phrase

            with ThreadPoolExecutor(max_workers=2) as pool:
                controles = [pool.submit(chef.controler_une, page) for chef in (c, autre)]
                assert all(f.result(10) for f in controles)
            assert c.db.execute("SELECT count(*) FROM journal WHERE decision='pour' AND tache=?", (id_,)).fetchone()[0] == 1
            assert c.lire_profil(auteur)["envois"][0]["confirmations"] == 1
            assert c.donner(x) is None and c.donner(y) is None and not c.validee()
            assert c.lire_profil(x)["envois"] == []

            def avis(n, r=bonne):
                t = c.donner(n)
                assert t and c.recevoir(n, t["id"], t["jeton"], r) == "recu"
                assert c.controler_une(lambda _: phrase)

            avis(indep)
            assert c.lire_profil(auteur)["statut"] == "Contributeur" and c.lire_profil(auteur)["total"] == 1
            c.renommer(auteur, "Étoile")
            assert c.lire_profil(auteur)["envois"][0]["etat"] == "valide"
            refuse(lambda: c.donner_gardien(auteur), "Vérificateur")
            conflit = {**bonne, "conflit": True}
            doute = c.envoyer(auteur, "Un autre réglage utilise aussi le port 25565.")
            avis(x, conflit)
            avis(indep)
            refuse(lambda: c.trancher(doute, "valide"), "preuves")
            c.trancher(doute, "refuse")
            assert c.lire_profil(auteur)["envois"][0]["etat"] in REFUS
            assert decider([{"sens": "pour", "confs": [("https://a.example", "reconnue", "")]},
                            {"sens": "pour", "confs": [("https://b.example", "reconnue", "")]}], autres=2) == "valide"

            def tenter(i):
                try:
                    return (c if i % 2 else autre).envoyer(auteur, f"Voici une autre information numéro {i}.")
                except ValueError as e:
                    assert "limite" in str(e)
                    return None

            with ThreadPoolExecutor(max_workers=8) as pool:
                ids = list(pool.map(tenter, range(8)))
            assert len([n for n in ids if n]) == ENVOIS_PAR_JOUR - 2
            c.supprimer(auteur)
            assert autre.qui(codes[0]) is None and autre.lire_profil(auteur) is None
            assert c.validee()[0]["texte"] == phrase and c.lire_profil(x)["total"] == 1
            assert c.db.execute("SELECT count(*) FROM envois WHERE auteur=?", (auteur,)).fetchone()[0] == 0
            assert c.db.execute("SELECT count(*) FROM journal WHERE personne=?", (auteur,)).fetchone()[0] == 0
            assert c.db.execute("SELECT count(*) FROM journal WHERE decision='valide'").fetchone()[0] == 1

            for i in range(BONS_AVIS_VERIFICATEUR - 1):
                c.envoyer(x, f"On annonce le port 25565 dans la version {chr(65 + i)}.")
                assert c.donner(parrain) is None and c.donner(y) is None  # parrain et filleuls de l'auteur
                avis(seul)
                avis(indep)
            for i in range(ACCEPTES_VERIFICATEUR):
                c.envoyer(indep, f"Le réglage {chr(65 + i)} correspond au port 25565.")
                avis(x)
                assert c.donner(parrain) is None  # parrain de celui qui vient de confirmer
                avis(seul)
            assert c.lire_profil(indep)["statut"] == "Vérificateur"
            c.donner_gardien(indep)
            assert c.lire_profil(indep)["statut"] == "Gardien"
            mauvaise = lire_reponse({"preuves": [{"url": "https://minecraft.wiki/a", "citation": "Une phrase inventée."}]})
            for i in range(ERREURS_PAR_RETRAIT):
                c.envoyer(parrain, f"Le réglage douteux {chr(65 + i)} concerne le port 25565.")
                avis(indep, mauvaise)
            assert c.lire_profil(indep)["statut"] == "Vérificateur"
        finally:
            autre.db.close()
            c.db.close()
    print("test ok")


def main(args):
    if args == ["test"]:
        return test()
    if len(args) < 2:
        raise SystemExit(__doc__)
    dossier, ordre, *reste = args
    c = Profils(dossier)
    try:
        if ordre == "inviter" and len(reste) <= 1:
            print("Code à donner à la personne, affiché une seule fois :", c.inviter(*reste))
        elif ordre == "gardien" and len(reste) == 1:
            c.donner_gardien(reste[0])
            print("Le statut Gardien a été donné.")
        elif ordre == "verifier" and not reste:
            verifier(c)
        elif ordre == "a_trancher" and not reste:
            print(json.dumps(c.a_trancher(), ensure_ascii=False, indent=2))
        elif ordre == "trancher" and len(reste) == 2 and re.fullmatch(r"[0-9]{1,18}", reste[0]):
            c.trancher(int(reste[0]), reste[1])
            print("La décision a été enregistrée.")
        else:
            raise SystemExit(__doc__)
    except ValueError as e:
        raise SystemExit(str(e)) from None
    finally:
        c.db.close()


if __name__ == "__main__":
    main(sys.argv[1:])
