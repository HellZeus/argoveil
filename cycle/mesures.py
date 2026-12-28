"""Temps passé et échecs par opération, un total par jour. Seulement avec la base commune et la case « mesures » : cochée au départ,
mais rien n'est compté ni envoyé avant que la page l'ait annoncé à la personne (les machines du propriétaire, « equipe », comptent sans annonce). Des noms d'une liste fermée et des nombres, jamais un fait, un sujet, une adresse ou un nom.
  python -X utf8 mesures.py DOSSIER_DES_DONNEES        (montre ce que ce PC a compté, donc tout ce qui part)
  python -X utf8 mesures.py test"""
import contextlib
import json
import re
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
# Ce qui a cassé, en une signature : jamais le texte de l'erreur, qui peut nommer un dossier ou un fait. Contrôlé aussi par le chef.
ALERTES_MAX = 100  # par envoi
NOTRES = ("AdressePrivee", "Arret", "BadZipFile", "Blocage", "ErreurTelechargement", "Illisible", "Invalide", "LectureImpossible", "LimiteWeb", "ModeleAbsent", "Occupe", "ProjetTropGros", "RedirectionRefusee")  # nos classes d'erreur dont le nom ne finit pas par Error… : par leur nom exact (test)
ALERTE = re.compile(r"(?:erreur (?:(?=[A-Z])[A-Za-z]{0,30}(?:Error|Exception|Erreur|Expired|Exit|Interrupt|Iteration)|" + "|".join(NOTRES) + r") (?:app|cycle|moteur)/[a-z0-9_]{1,40}\.py:[0-9]{1,6}|page [A-Z][A-Za-z]{2,30}Error [0-9]{1,6}|vidéo (?:moteur|chatgpt|site|inconnue)"  # vidéo privée, effacée… : ne regarde que la personne, jamais compté
                    r"|(?:arrêt -?[0-9]{1,10}|sans avancer) (?:" + "|".join(map(re.escape, TACHES)) + "))")
VERSION = re.compile(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}")
RACINE = Path(__file__).resolve().parents[1]


@contextlib.contextmanager
def _base():
    import connaissances as C
    db = sqlite3.connect(C.donnees() / "mesures.sqlite", timeout=2, isolation_level=None)
    try:
        db.execute("PRAGMA synchronous=OFF")  # une mesure perdue dans une coupure de courant ne coûte rien
        db.execute("CREATE TABLE IF NOT EXISTS mesures(jour TEXT, cle TEXT, n INTEGER NOT NULL, s REAL NOT NULL, echecs INTEGER NOT NULL, PRIMARY KEY(jour, cle))")
        db.execute("CREATE TABLE IF NOT EXISTS alertes(jour TEXT, version TEXT, cle TEXT, n INTEGER NOT NULL, PRIMARY KEY(jour, version, cle))")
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


def signature(texte):
    """« erreur KeyError cycle/commune.py:512 » : la dernière erreur d'un journal, et la dernière ligne d'Argoveil qui y mène. "" si rien de sûr."""
    lieu = trouve = ""
    fige = False  # « Timeout (0:40:00)! » de connaissances.guetter_blocage : l'endroit exact est la première ligne d'Argoveil, pas la dernière
    for l in texte.splitlines():
        if l.startswith("Timeout ("):
            fige, lieu = True, ""
        elif fige and (f := re.match(r'\s+File "[^"]*[\\/](app|cycle|moteur)[\\/](\w+\.py)", line (\d+) in ', l)) and (RACINE / f[1] / f[2]).is_file():
            fige, trouve = False, f"erreur Blocage {f[1]}/{f[2]}:{f[3]}"
            continue
        if l.startswith("Traceback "):
            lieu = ""
        elif f := re.match(r'\s+File "[^"]*[\\/](app|cycle|moteur)[\\/](\w+\.py)", line (\d+)', l):
            if (RACINE / f[1] / f[2]).is_file():
                lieu = f"{f[1]}/{f[2]}:{f[3]}"
        elif lieu and l[:1].strip():  # la première ligne sans retrait nomme l'erreur ; les suivantes sont son texte : jamais lues
            if (e := re.match(r"(?:\w+\.)*([A-Z]\w+)(?::|$)", l)) and ALERTE.fullmatch(cle := f"erreur {e[1]} {lieu}"):
                trouve = cle
            lieu = ""
    return trouve


def alerter(cle, reglages=None):
    """Compte une alerte (forme fixée par ALERTE, sinon rien), sous la même case que les durées."""
    try:
        if ALERTE.fullmatch(cle) and permis(reglages):
            version = json.loads((RACINE / "app" / "version.json").read_text(encoding="utf-8"))["version"]
            with _base() as db:
                db.execute("INSERT INTO alertes VALUES(?,?,?,1) ON CONFLICT DO UPDATE SET n=n+1", (time.strftime("%Y-%m-%d"), version, cle))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RuntimeError, sqlite3.Error):
        pass


def alertes():
    """[jour, version, alerte, nombre] des derniers jours, les plus fréquentes d'abord."""
    with _base() as db:
        jour = lambda n: time.strftime("%Y-%m-%d", time.localtime(time.time() - n * 86400))  # noqa: E731
        db.execute("DELETE FROM alertes WHERE jour<?", (jour(JOURS_GARDES),))
        return [list(x) for x in db.execute("SELECT * FROM alertes WHERE jour>=? ORDER BY n DESC, jour, cle", (jour(JOURS_ENVOYES),)) if ALERTE.fullmatch(x[2])][:ALERTES_MAX]  # une forme d'une autre version ferait refuser tout l'envoi


def noter_pc(mesure):
    """Le genre de PC, pour comprendre ses durées : écrit ici par la fenêtre, envoyé avec le reste. Ni nom ni numéro de série."""
    carte = max(mesure.get("gpu") or [], key=lambda g: g["vram_go"], default={})
    pc = {"carte": (carte.get("marque") or "nvidia") if carte else "aucune", "carte_go": round(carte.get("vram_go") or 0), "memoire_go": round(mesure.get("ram_go") or 0)}
    try:
        import connaissances as C
        (C.donnees() / "pc_mesure.json").write_text(json.dumps(pc), encoding="utf-8")
    except (OSError, KeyError, RuntimeError):
        pass


def pc():
    import connaissances as C
    try:
        lu = json.loads((C.donnees() / "pc_mesure.json").read_text(encoding="utf-8"))
        return {**{k: lu[k] for k in ("carte", "carte_go", "memoire_go")}, "ia": (r := C.reglages()).get("analyse_choisie") or r.get("analyse") or "qwen"}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def pc_valide(p):
    return p == {} or (isinstance(p, dict) and set(p) == {"carte", "carte_go", "memoire_go", "ia"} and p["carte"] in ("nvidia", "amd", "aucune") and p["ia"] in ("qwen", "astra", "astra_seul")
                       and all(type(p[k]) is int and 0 <= p[k] < 10_000 for k in ("carte_go", "memoire_go")))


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
        if permis() and any((l := lignes(), a := alertes())):
            client.envoyer("/mesures", lignes=l, alertes=a, pc=pc())  # un chef d'avant la 0.9.81 ignore les deux derniers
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
        assert partis == [("/mesures", {"lignes": l, "alertes": [], "pc": {}})]
        # alertes : une signature, jamais le texte de l'erreur ni un fichier de la personne
        trace = f'''Traceback (most recent call last):
  File "D:/Secret/x.py", line 3, in a
KeyError: 'autre'
Traceback (most recent call last):
  File "{RACINE / "cycle" / "commune.py"}", line 512, in passage
    secret()
  File "C:/Python/json/decoder.py", line 9, in f
json.decoder.JSONDecodeError: D:/Secret/fait.txt
'''
        assert signature(trace) == "erreur JSONDecodeError cycle/commune.py:512" and signature("") == signature("KeyError: x") == signature(trace.replace("commune.py", "mon_secret.py")) == ""
        ligne = f'Traceback (most recent call last):\n  File "{RACINE / "cycle" / "commune.py"}", line 5, in x\n    y()\n    ~^^\n'
        assert signature(ligne + "ValueError: ligne 1\nMartinDupont: secret\nMartinError: secret\nMarseille\n") == "erreur ValueError cycle/commune.py:5"
        fige_ = 'Timeout (0:40:00)!\nThread 0x1 (most recent call first):\n  File "C:/py/socket.py", line 9 in recv\n  File "D:/x/cycle/commune.py", line 12 in lire\n  File "D:/x/cycle/commune.py", line 99 in passage\n'
        assert signature(fige_) == "erreur Blocage cycle/commune.py:12" and ALERTE.fullmatch(signature(fige_))
        assert signature(ligne + "MartinDupont: secret\nKeyError: x\n") == "" and signature(ligne + "app.astra_texte.Erreur: secret") == "erreur Erreur cycle/commune.py:5"
        definies = {c for p in (*RACINE.glob("app/*.py"), *RACINE.glob("cycle/*.py"), *RACINE.glob("moteur/*.py")) for c in re.findall(r"^ *class ([A-Z]\w*)\((?:\w+\.)?(?:\w*Error|Exception)\)", p.read_text(encoding="utf-8"), re.M)}
        assert len(definies) > 9 and not (oubliees := [c for c in definies if not ALERTE.fullmatch(f"erreur {c} cycle/a.py:1")]), oubliees
        for a in ("vidéo privee", "vidéo age", "page Martin 3", signature(trace), signature(trace), "arrêt 3221225477 Base commune", "sans avancer Tri par Qwen", "page TypeError 2600", "vidéo moteur", "", "mon secret", "arrêt 1 Mon secret", "page <b> 3", "vidéo moteur\n"):
            alerter(a)
        assert [x[2:] for x in alertes()] == [["erreur JSONDecodeError cycle/commune.py:512", 2], *[[x, 1] for x in ("arrêt 3221225477 Base commune", "page TypeError 2600", "sans avancer Tri par Qwen", "vidéo moteur")]], alertes()
        noter_pc({"gpu": [{"vram_go": 7.98, "nom": "secret", "marque": "amd"}], "ram_go": 31.9})
        assert pc() == {"carte": "amd", "carte_go": 8, "memoire_go": 32, "ia": "qwen"} and pc_valide(pc()) and pc_valide({}) and not pc_valide({**pc(), "nom": "x"}) and not pc_valide({**pc(), "carte": "x"})
        noter_pc({})
        assert pc()["carte"] == "aucune" and pc_valide(pc())
        n = len(alertes())
        with _base() as db:
            db.execute("INSERT INTO alertes VALUES(?, '0.9.80', 'vidéo privee', 9)", (time.strftime("%Y-%m-%d"),))
        assert len(alertes()) == n  # forme d'une autre version : jamais envoyée
        alerter("vidéo moteur", {"commune_choix": "commune", "mesures": False})
        assert len(alertes()) == n  # case décochée : rien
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
    test() if sys.argv[1:] == ["test"] else print(__doc__) if len(sys.argv) != 2 else print("\n".join(f"{j}  {c} : {n} fois, {s} s, {e} échec(s)" for j, c, n, s, e in lignes()) or "rien de compté", *(f"{j}  {v}  {c} : {n} fois" for j, v, c, n in alertes()), pc(), sep="\n")
