"""Temps passé et échecs par opération, un total par jour. Seulement avec la base commune et la case « mesures » : cochée au départ,
mais rien n'est compté ni envoyé avant que la page l'ait annoncé à la personne (les machines du propriétaire, « equipe », comptent sans annonce). Des noms d'une liste fermée et des nombres, jamais un fait, un sujet, une adresse ou un nom.
  python -X utf8 mesures.py DOSSIER_DES_DONNEES        (montre ce que ce PC a compté, donc tout ce qui part)
  python -X utf8 mesures.py test"""
import contextlib
import json
import sqlite3
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

# mesuré dans le travail lui-même (les temps des faits traités ensemble s'ajoutent), puis les tâches d'Argoveil, l'une après l'autre
OPERATIONS = ("recherche web", "lecture de page", "choix des passages", "réponse de l'IA", "contrôle par le serveur", "fait vérifié", "fait rendu")  # rendu = pas pu être vérifié ici
TACHES = ("Base commune", "Tes autres machines", "Analyse des vidéos", "Tri par Qwen", "Vérification par Qwen", "Recherche poussée", "Revérification des vieux faits",
          "Suivi des projets GitHub", "Traduction des faits communs", "Je cherche ta réponse", "Explication d'un skill", "Comptes suivis", "Ciel du savoir", "Actualité du jour",
          "Lecture des documents", "Pages web", "Demandes de ton IA", "Idées à essayer", "Recherche de vidéos", "Autre tâche")
CLES = OPERATIONS + TACHES  # contrôlées aussi par le chef
JOURS_GARDES, JOURS_ENVOYES = 30, 3


@contextlib.contextmanager
def _base():
    import connaissances as C
    db = sqlite3.connect(C.donnees() / "mesures.sqlite", timeout=2, isolation_level=None)
    try:
        db.execute("PRAGMA synchronous=OFF")  # une mesure perdue dans une coupure de courant ne coûte rien
        db.execute("CREATE TABLE IF NOT EXISTS mesures(jour TEXT, cle TEXT, n INTEGER NOT NULL, s REAL NOT NULL, echecs INTEGER NOT NULL, PRIMARY KEY(jour, cle))")
        yield db
    finally:
        db.close()


def permis(reglages=None):
    import connaissances as C
    r = C.reglages() if reglages is None else reglages
    if r.get("commune_choix") != "commune" or r.get("mesures") is not None:  # None = pas encore annoncé
        return r.get("commune_choix") == "commune" and r["mesures"] is True
    return json.loads((C.donnees() / "commune_etat.json").read_text(encoding="utf-8")).get("equipe") is True


def ajouter(cle, secondes, echec=False, reglages=None):
    """Une mesure ratée ne gêne jamais le travail. reglages : donnés par la fenêtre, qui n'a pas CYCLE_REGLAGES."""
    try:
        if permis(reglages):
            with _base() as db:
                db.execute("INSERT INTO mesures VALUES(?,?,1,?,?) ON CONFLICT(jour, cle) DO UPDATE SET n=n+1, s=s+excluded.s, echecs=echecs+excluded.echecs",
                           (time.strftime("%Y-%m-%d"), cle if cle in CLES else "Autre tâche", max(0.0, secondes), int(echec)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, sqlite3.Error):
        pass


_regard = threading.local()  # .dire(opération) : ce fil montre à l'écran ce qu'il fait


@contextlib.contextmanager
def regarder(dire):
    """Pendant ce bloc, dans ce fil, chaque opération chronométrée est d'abord annoncée : « dire("recherche web") »."""
    avant, _regard.dire = getattr(_regard, "dire", None), dire
    try:
        yield
    finally:
        _regard.dire = avant


@contextlib.contextmanager
def chrono(cle):
    """« with chrono(…) as m » ou « @chrono(…) » ; une erreur compte comme un échec et continue son chemin. m["cle"] : l'opération, si elle dépend de la fin."""
    if dire := getattr(_regard, "dire", None):
        dire(cle)
    debut, echec, m = time.monotonic(), True, {"cle": cle}
    try:
        yield m
        echec = False
    finally:
        ajouter(m["cle"], time.monotonic() - debut, echec)


def lignes():
    """[jour, opération, nombre, secondes, échecs] des derniers jours : les totaux, pour qu'un envoi refait ne compte jamais double."""
    with _base() as db:
        jour = lambda n: time.strftime("%Y-%m-%d", time.localtime(time.time() - n * 86400))  # noqa: E731
        db.execute("DELETE FROM mesures WHERE jour<?", (jour(JOURS_GARDES),))
        return [[j, c, n, round(s, 1), e] for j, c, n, s, e in db.execute("SELECT * FROM mesures WHERE jour>=? ORDER BY jour, cle", (jour(JOURS_ENVOYES),))]


def envoyer(client):
    """Un ancien chef, ou une panne : tant pis, les totaux repartiront au passage suivant."""
    try:
        if permis() and (l := lignes()):
            client.envoyer("/mesures", lignes=l)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, sqlite3.Error):
        pass


def test():
    import os
    import tempfile
    from concurrent.futures import ThreadPoolExecutor
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        os.environ.update(CYCLE_DONNEES=d, CYCLE_REGLAGES=str(Path(d) / "reglages.json"))
        regler = lambda choix, equipe: ((Path(d) / "reglages.json").write_text(json.dumps({"commune_choix": choix}), encoding="utf-8"),  # noqa: E731
                                        (Path(d) / "commune_etat.json").write_text(json.dumps({"equipe": equipe}), encoding="utf-8"))
        partis = []

        class Faux:
            def envoyer(self, chemin, **k):
                partis.append((chemin, k))
        for choix, equipe in (("commune", False), ("commune", None), ("chez_moi", True)):  # pas une machine du propriétaire, ou rien ne doit sortir : ni compté ni envoyé
            regler(choix, equipe)
            ajouter("recherche web", 1)
            envoyer(Faux())
            assert not (Path(d) / "mesures.sqlite").exists() and not partis, (choix, equipe)
        for choix, case, attendu in (("commune", True, True), ("commune", False, False), ("commune", "oui", False), ("chez_moi", True, False)):  # la case décide, même pour l'équipe
            for equipe in (True, False):
                regler(choix, equipe)
                assert permis({"commune_choix": choix, "mesures": case}) is attendu, (choix, case, equipe)
        (Path(d) / "commune_etat.json").unlink()
        assert permis({"commune_choix": "commune", "mesures": True})  # pas encore de réponse du serveur
        regler("commune", True)

        @chrono("lecture de page")
        def lire(x):
            if x == 3:
                raise OSError("illisible")
            return x
        with ThreadPoolExecutor(8) as ex:
            f = [ex.submit(lire, i % 4) for i in range(40)]
            assert [x.result() for x in f if not x.exception()] == [0, 1, 2] * 10 and sum(isinstance(x.exception(), OSError) for x in f) == 10
        ajouter("Mon sujet secret", 5)  # nom hors de la liste : jamais écrit tel quel
        env = os.environ.pop("CYCLE_REGLAGES")  # la fenêtre ne l'a pas : elle donne ses réglages
        for choix in ("commune", "chez_moi"):
            ajouter("Base commune", 100, reglages={"commune_choix": choix})
        os.environ["CYCLE_REGLAGES"] = env
        with chrono("fait rendu") as m:
            m["cle"] = "fait vérifié"
        l = lignes()
        assert {x[1]: (x[2], x[4]) for x in l} == {"lecture de page": (40, 10), "Autre tâche": (1, 0), "Base commune": (1, 0), "fait vérifié": (1, 0)} and "secret" not in str(l), l
        envoyer(Faux())
        assert partis == [("/mesures", {"lignes": l})]
        with _base() as db:
            db.execute("INSERT INTO mesures VALUES('2020-01-01', 'fait vérifié', 1, 1, 0)")
        assert lignes() == l and _nombre() == 4
        (Path(d) / "mesures.sqlite").write_bytes(b"abime" * 500)  # base abîmée : le travail continue
        assert lire(1) == 1 and envoyer(Faux()) is None
    print("test ok")


def _nombre():
    with _base() as db:
        return db.execute("SELECT COUNT(*) FROM mesures").fetchone()[0]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) == 2 and sys.argv[1] != "test":
        import os
        os.environ["CYCLE_DONNEES"] = sys.argv[1]
        if not (Path(sys.argv[1]) / "mesures.sqlite").is_file():
            sys.exit("Aucune mesure dans ce dossier.")
    test() if sys.argv[1:] == ["test"] else print(__doc__) if len(sys.argv) != 2 else print("\n".join(f"{j}  {c} : {n} fois, {s} s, {e} échec(s)" for j, c, n, s, e in lignes()) or "rien de compté")
