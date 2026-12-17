"""Lecture et fiches Skills. Test : python -I app/skills.py test."""
import json
import re
import sqlite3
import sys
import threading
import urllib.error
from collections import Counter
from contextlib import closing, contextmanager
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urlsplit
from uuid import uuid4

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI.parent / "cycle"))
import liens  # noqa: E402
import lire_skill as L  # noqa: E402

SHA = re.compile(r"[a-f0-9]{40}")
IDENT = re.compile(r"[a-f0-9]{32}")
README = re.compile(r"readme(?:\.(?:md|markdown|rst|txt))?", re.I)
CHAMPS = ("en_une_phrase", "pour_qui", "faisabilite", "ce_que_ca_ajoute",
          "donnees_qui_peuvent_sortir", "licence_lue", "reste_apres", "retrait", "risques")
PRIVE = re.compile(
    r"https?://|www\.|[\w.+-]+@[\w.-]+|[a-z]:[\\/]|\\\\|(?:^|[\s('\"`])(?:~?[\\/])"
    r"|-----BEGIN |(?:api[ _-]?key|token|secret|password|mot de passe|clé)\s*[:=]"
    r"|(?:gh[pousr]_|github_pat_|sk-|AKIA|AIza)[a-z0-9_-]{8,}|[a-z0-9+/=_-]{32,}",
    re.I,
)
ASSURANCE = re.compile(r"\bs[ûu]r(?:e|s|es)?\b", re.I)


class LectureImpossible(Exception):
    """Le message affiché est choisi dans la page à partir du code."""


def partie_valide(texte):
    return bool(texte and texte not in (".", "..") and
                not re.search(r'[\\/:?#|<>"*\x00-\x1f\x7f]', texte))


def adresse_github(texte):
    if not isinstance(texte, str) or len(texte) > 1600:
        raise LectureImpossible("adresse")
    texte = texte.strip()
    if texte.lower().startswith("github.com/"):
        texte = "https://" + texte
    if re.search(r"\s|[\x00-\x1f\x7f\\]", texte):
        raise LectureImpossible("adresse")
    try:
        u = urlsplit(texte)
        morceaux = [unquote(x, errors="strict") for x in u.path.removeprefix("/").removesuffix("/").split("/")]
    except ValueError:
        raise LectureImpossible("adresse") from None
    depot = "/".join(morceaux[:2])
    if (u.scheme != "https" or u.netloc.lower() != "github.com" or u.query or u.fragment
            or not re.fullmatch(liens.NOM, depot, re.ASCII) or morceaux[0].lower() in liens.PAS_DEPOT
            or not all(map(partie_valide, morceaux)) or len(morceaux) > 40):
        raise LectureImpossible("adresse")
    reste = morceaux[2:]
    if not reste:
        return depot, "", []
    if len(reste) >= 2 and reste[0] == "tree":
        return depot, "tree", reste[1:]
    if len(reste) >= 3 and reste[0] == "blob" and reste[-1].lower() == "skill.md":
        return depot, "blob", reste[1:]
    raise LectureImpossible("adresse")


def texte_cite(valeur, limite=600):
    if not isinstance(valeur, str):
        return ""
    propre = L.nettoyer(valeur)
    lignes = [ligne.strip() for ligne in propre.splitlines()
              if not (PRIVE.search(ligne) or L.INTERDITS.search(ligne) or ASSURANCE.search(ligne))]
    return " ".join(ligne for ligne in lignes if ligne)[:limite].strip()


def trouver_version(depot, mode, morceaux, api):
    racine = f"repos/{depot}"
    projet = api(racine)
    if not projet or projet.get("private"):
        raise LectureImpossible("introuvable")
    branche = projet["default_branch"]
    if not mode:
        references = [(branche, [])]
    else:
        dernier = len(morceaux) - (mode == "blob")
        references = [("/".join(morceaux[:i]), morceaux[i:]) for i in range(dernier, 0, -1)]
    for ref, reste in references:
        try:
            commit = api(f"{racine}/commits/{quote(ref, safe='')}")
        except urllib.error.HTTPError as e:
            if e.code != 422:
                raise
            continue
        if commit:
            sha = commit["sha"]
            arbre = commit["commit"]["tree"]["sha"]
            if not SHA.fullmatch(sha) or not SHA.fullmatch(arbre):
                raise ValueError("version invalide")
            jour = date.fromisoformat(commit["commit"]["committer"]["date"][:10]).isoformat()
            return sha, arbre, jour, reste, str((projet.get("license") or {}).get("spdx_id") or "").replace("NOASSERTION", "")
    raise LectureImpossible("introuvable")


def lire_arbre(depot, racine, dossier, api):
    """Descend dans un dossier avant d'en demander la liste complète."""
    route = f"repos/{depot}/git/trees/"
    arbre = racine
    for nom in dossier:
        niveau = api(route + arbre)
        if niveau.get("truncated"):
            raise LectureImpossible("trop_gros")
        arbre = next((x["sha"] for x in niveau.get("tree", [])
                      if x["type"] == "tree" and x["path"] == nom), "")
        if not arbre or not SHA.fullmatch(arbre):
            raise LectureImpossible("introuvable")
    resultat = api(route + arbre + "?recursive=1")
    if not resultat:
        raise LectureImpossible("introuvable")
    if resultat.get("truncated") or len(resultat["tree"]) > 20_000:
        raise LectureImpossible("trop_gros")
    prefixe = "/".join(dossier) + "/" if dossier else ""
    return [{**x, "path": prefixe + x["path"]} for x in resultat["tree"]
            if x["type"] in ("blob", "commit") and all(map(partie_valide, x["path"].split("/")))]


def reperer(adresse, api=liens.api_stricte, cible=""):
    depot, mode, morceaux = adresse_github(adresse)
    sha, arbre, jour, reste, licence = trouver_version(depot, mode, morceaux, api)
    if cible:  # le skill choisi peut être hors du sous-dossier collé
        reste, mode = cible.split("/"), "blob"
    dossier = reste[:-1] if mode == "blob" else reste
    fichiers = lire_arbre(depot, arbre, dossier, api)
    candidats = sorted(x["path"] for x in fichiers if PurePosixPath(x["path"]).name.lower() == "skill.md"
                       and x["type"] == "blob" and x["mode"] in ("100644", "100755"))
    projet = False
    if mode == "blob" or cible:
        voulu = cible or "/".join(reste)
        if voulu not in candidats:
            raise LectureImpossible("introuvable")
        candidats = [voulu]
    elif not candidats:
        if dossier:
            fichiers = lire_arbre(depot, arbre, [], api)
            candidats = sorted(x["path"] for x in fichiers if PurePosixPath(x["path"]).name.lower() == "skill.md"
                               and x["type"] == "blob" and x["mode"] in ("100644", "100755"))
        if not candidats:
            projet = True
            candidats = sorted(x["path"] for x in fichiers if README.fullmatch(x["path"])
                               and x["type"] == "blob" and x["mode"] in ("100644", "100755"))[:1]
            if not candidats:
                raise LectureImpossible("sans_readme")
    if len(candidats) > L.MAXI_FICHIERS:
        raise LectureImpossible("trop_gros")
    return depot, sha, jour, projet, candidats, fichiers, licence


def preparer(repere, choix, prendre=L.prendre):
    depot, sha, jour, projet, candidats, fichiers, licence = repere
    document = candidats[choix]
    dossier = document.rpartition("/")[0]
    selection = [x for x in fichiers if (x["path"] == document if projet
                                         else not dossier or x["path"].startswith(dossier + "/"))]
    sources = prendre(depot, "", None, version=sha, fichiers=selection)
    lecture = L.lire(depot.split("/")[1], sources=sources, document=document, projet=projet)
    if document not in lecture["textes"]:
        raise LectureImpossible("illisible")
    if projet:
        lecture["description"] = next((ligne for ligne in lecture["textes"][document].splitlines()
                                       if ligne.strip() and not ligne.lstrip().startswith(("#", "!", "[", "<"))), "")[:600]
    groupes = L.groupes(lecture["alertes"] + lecture["infos"])
    fiche = {
        "nom": texte_cite(lecture["nom"], 120) or ("Projet GitHub" if projet else "Skill GitHub"),
        "projet": projet,
        "version": sha,
        "modifie_le": jour,
        "lu_le": date.today().isoformat(),
        "description": texte_cite(lecture["description"]),
        "licence": texte_cite(lecture["licence"] or licence, 120),  # à défaut, celle que GitHub reconnaît
        "grave": bool(lecture["alertes"]),
        "alertes": [{"constat": g[0]["constat"], "precaution": g[0]["precaution"], "nombre": len(g)}
                    for g in groupes.values()],
        "ignores": len(lecture["pas_lu"]),
        "etat": "attente",
    }
    source = {"description": lecture["description"], "textes": lecture["textes"]}
    return fiche, source, "" if projet else document


class TravailSkills:
    def __init__(self, base):
        self.fichier = Path(base) / "skills" / "fiches.sqlite"
        self.verrou = threading.Lock()
        self.choix = {}

    @contextmanager
    def ouvrir(self):
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.fichier)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS fiches (
                id TEXT PRIMARY KEY, revision TEXT, adresse TEXT, cible TEXT,
                fiche TEXT, source TEXT)""")
            yield db

    def en_attente(self):
        if not self.fichier.exists():
            return False
        with self.ouvrir() as db:
            return db.execute("SELECT 1 FROM fiches WHERE source IS NOT NULL LIMIT 1").fetchone() is not None

    def public(self, identifiant):
        essayes = json.loads((ICI / "skills_essayes.json").read_text(encoding="utf-8"))
        resultat = {"essayes": essayes, "fiches": [], "fiche": None}
        if not self.fichier.exists():
            return resultat
        with self.ouvrir() as db:
            for i, texte in db.execute("SELECT id, fiche FROM fiches ORDER BY rowid DESC"):
                fiche = {"id": i, **json.loads(texte)}
                resultat["fiches"].append({k: fiche[k] for k in ("id", "nom", "lu_le")})
                if i == identifiant:
                    resultat["fiche"] = fiche
        return resultat

    def agir(self, corps, reperer_lien=reperer, lire=preparer):
        if not isinstance(corps, dict):
            return {"erreur": "adresse"}
        if not self.verrou.acquire(blocking=False):
            return {"erreur": "occupe"}
        try:
            action, i = corps.get("action"), corps.get("id")
            if action == "lire":
                adresse = corps.get("adresse")
                repere = reperer_lien(adresse)
                if len(repere[4]) > 1:
                    if len(self.choix) >= 8:
                        del self.choix[next(iter(self.choix))]
                    jeton = uuid4().hex
                    self.choix[jeton] = (adresse, repere)
                    return {"jeton": jeton, "choix": [L.nettoyer(c)[:240] for c in repere[4]]}
                i, choix = uuid4().hex, 0
            elif action == "choisir":
                choix = corps.get("choix")
                if not isinstance(i, str) or i not in self.choix or type(choix) is not int:
                    raise LectureImpossible("choix")
                adresse, repere = self.choix[i]
                if not 0 <= choix < len(repere[4]):
                    raise LectureImpossible("choix")
                i = uuid4().hex
            elif action in ("relire", "supprimer"):
                if not isinstance(i, str) or not IDENT.fullmatch(i):
                    raise LectureImpossible("fiche")
                with self.ouvrir() as db:
                    if action == "supprimer":
                        db.execute("DELETE FROM fiches WHERE id = ?", (i,))
                        return {"supprime": True}
                    ancienne = db.execute("SELECT adresse, cible FROM fiches WHERE id = ?", (i,)).fetchone()
                if ancienne is None:
                    raise LectureImpossible("fiche")
                adresse, cible = ancienne
                repere = reperer_lien(adresse, cible=cible)
                choix = 0
            else:
                raise LectureImpossible("adresse")
            if action == "relire" and len(repere[4]) > 1:
                return {"erreur": "choix"}
            fiche, source, cible = lire(repere, choix)
            with self.ouvrir() as db:
                db.execute("INSERT OR REPLACE INTO fiches VALUES (?, ?, ?, ?, ?, ?)",
                           (i, uuid4().hex, adresse, cible, json.dumps(fiche), json.dumps(source)))
            if action == "choisir":
                self.choix.pop(corps["id"], None)
            return {"id": i}
        except LectureImpossible as e:
            return {"erreur": str(e)}
        except liens.ProjetTropGros:
            return {"erreur": "trop_gros"}
        except (OSError, ValueError, KeyError, TypeError, RecursionError, sqlite3.Error):
            return {"erreur": "lecture"}
        finally:
            self.verrou.release()

    def expliquer(self, avec_qwen, demander):
        with self.ouvrir() as db:
            ligne = db.execute("SELECT id, revision, fiche, source FROM fiches WHERE source IS NOT NULL ORDER BY rowid LIMIT 1").fetchone()
        if ligne is None:
            return
        i, revision, fiche, source = ligne
        fiche, source = json.loads(fiche), json.loads(source)

        def demander_fiche(url, texte, consigne):
            sujet = ("Le texte est le fichier de présentation d'un projet. Explique son utilité, "
                     "ce qu'un débutant peut faire et les risques décrits." if fiche["projet"] else
                     "Pour ce skill, dis aussi ce qui peut rester après son retrait et comment le retirer.")
            suite = (f"\n{sujet} Ajoute les clés faisabilite, risques, licence_lue, reste_apres et retrait. "
                     "Décris seulement ce qu'indique le texte. Laisse vide ce qui manque. "
                     "Ne recopie ni commande, ni adresse, ni valeur de clé ou de mot de passe. "
                     "Constats : 6 au plus, seulement ce qui agit sur l'ordinateur, sur internet ou sur les données. "
                     "N'écris rien sur une ligne sans effet, comme un import ou un lien de don.")
            return demander(url, texte, consigne + suite)

        try:
            q = avec_qwen(lambda url: L.expliquer(url, source, demander_fiche))
            fiche["explication"] = {k: texte_cite(q.get(k)) for k in CHAMPS}
            fiche["constats"] = [texte_cite(c["explication"]) for c in q["constats"]]
            fiche["partielle"] = q["lus"] < q["morceaux"]
            fiche["etat"] = "prete" if any(fiche["explication"].values()) or any(fiche["constats"]) else "echec"
        except (OSError, RuntimeError, ValueError, KeyError, TypeError):
            fiche["etat"] = "echec"
        with self.ouvrir() as db:
            # Une suppression ou une nouvelle lecture peut avoir eu lieu pendant l'explication.
            db.execute("UPDATE fiches SET fiche = ?, source = NULL WHERE id = ? AND revision = ?",
                       (json.dumps(fiche), i, revision))


def test():
    from tempfile import TemporaryDirectory

    assert adresse_github("github.com/bon/projet/") == ("bon/projet", "", [])
    assert adresse_github("https://github.com/bon/projet/blob/main/mon%20skill/SKILL.md")[2][-2:] == ["mon skill", "SKILL.md"]
    for mauvais in ("http://github.com/a/b", "https://github.com.evil/a/b", "https://github.com@evil/a/b",
                    "https://github.com:443/a/b", "https://github.com/a/b/tree/main/%2e%2e",
                    "https://github.com/a/b/tree/main/%2f", "https://github.com/a/b?secret=x"):
        try:
            adresse_github(mauvais)
            assert False, mauvais
        except LectureImpossible as e:
            assert str(e) == "adresse"

    arbre = "a" * 40
    sous_arbre = "b" * 40
    commit = "c" * 40

    def blob(nom):
        return {"path": nom, "type": "blob", "mode": "100644", "size": 20}

    def api(route):
        if route == "repos/bon/projet":
            return {"default_branch": "main", "private": False, "license": {"spdx_id": "MIT"}}
        if route.endswith("/commits/main") or route.endswith("/commits/branche%2Fune"):
            return {"sha": commit, "commit": {"tree": {"sha": arbre}, "committer": {"date": "2026-11-04T12:00:00Z"}}}
        if route.endswith(arbre):
            return {"tree": [{"path": "un", "type": "tree", "sha": sous_arbre}]}
        if route.endswith(sous_arbre + "?recursive=1"):
            return {"tree": [blob("SKILL.md")]}
        if route.endswith(arbre + "?recursive=1"):
            return {"tree": [blob("un/SKILL.md"), blob("deux/SKILL.md"), blob("README.md")]}
        return {}

    lien = "github.com/bon/projet"
    repere = reperer(lien, api)
    assert repere[1] == commit and repere[4] == ["deux/SKILL.md", "un/SKILL.md"]
    assert reperer(lien + "/tree/branche/une/un", api)[4] == ["un/SKILL.md"]
    assert reperer(lien + "/blob/main/un/SKILL.md", api)[4] == ["un/SKILL.md"]
    assert reperer(lien, api, cible="un/SKILL.md")[4] == ["un/SKILL.md"]
    assert reperer(lien + "/tree/main/vide", api, cible="un/SKILL.md")[4] == ["un/SKILL.md"]

    def api_readme(route):
        return {"tree": [blob("README.md")]} if route.endswith("?recursive=1") else api(route)

    def trop_gros(route):
        return {"tree": [], "truncated": True} if route.endswith("?recursive=1") else api(route)

    try:
        reperer(lien, trop_gros)
        assert False
    except LectureImpossible as e:
        assert str(e) == "trop_gros"

    def prendre(depot, chemin, dossier, *, version, fichiers):
        assert depot == "bon/projet" and version == commit
        return {x["path"]: (b"# Projet\nAide a trier.\n" if x["path"] == "README.md"
                            else b"---\nname: Exemple\ndescription: Range des fiches.\n---\nRun npx exemple --yes.\n")
                for x in fichiers}

    projet, source, cible = preparer(reperer(lien, api_readme), 0, prendre)
    assert projet["licence"] == "MIT" and projet["projet"] and projet["description"] == "Aide a trier." and not projet["grave"] and not cible
    assert list(source["textes"]) == ["README.md"]
    assert texte_cite("Dossier C:\\exemple") == ""
    assert texte_cite("token: exemple") == ""
    assert texte_cite("Voir https://exemple.invalid") == ""
    assert texte_cite("Ce texte est sûr") == ""
    assert texte_cite("<b>Bonjour</b>") == "<b>Bonjour</b>"

    with TemporaryDirectory() as d:
        travail = TravailSkills(d)
        assert travail.public("") == {"essayes": [], "fiches": [], "fiche": None}
        assert not travail.en_attente() and not travail.fichier.exists()

        def agir(**corps):
            return travail.agir(corps, lambda a, cible="": reperer(a, api, cible),
                                lambda r, c: preparer(r, c, prendre))

        choix = agir(action="lire", adresse=lien)
        assert choix["choix"] == ["deux/SKILL.md", "un/SKILL.md"]
        long = "skills/un-nom-vraiment-tres-long-de-skill/SKILL.md"  # un nom long n'est pas un secret : il s'affiche
        assert travail.agir({"action": "lire", "adresse": lien}, lambda a: (*repere[:4], [long, "x"], []))["choix"][0] == long
        assert agir(action="choisir", id=choix["jeton"], choix=-1)["erreur"] == "choix"
        i = agir(action="choisir", id=choix["jeton"], choix=1)["id"]
        avant = travail.public(i)["fiche"]
        assert avant["etat"] == "attente" and avant["grave"] and avant["version"] == commit
        assert travail.en_attente() and "textes" not in avant and "adresse" not in avant
        assert agir(action="supprimer", id="../fiches")["erreur"] == "fiche"

        def demander(url, texte, consigne):
            assert url == "locale" and "Run npx" in texte and "reste_apres" in consigne
            return json.dumps({"en_une_phrase": "Range des fiches.", "retrait": "Modifie les réglages.",
                               "constats": [{"ligne": 5, "citation": "Run npx exemple", "explication": "Lance un autre programme."}]})

        travail.expliquer(lambda f: f("locale"), demander)
        apres = travail.public(i)["fiche"]
        assert apres["etat"] == "prete" and apres["explication"]["retrait"] == "Modifie les réglages."
        assert apres["constats"] == ["Lance un autre programme."] and apres["alertes"] == avant["alertes"]
        assert not travail.en_attente()
        assert agir(action="relire", id=i)["id"] == i and travail.en_attente()

        def supprimer_pendant(url, texte, consigne):
            assert agir(action="supprimer", id=i)["supprime"]
            return "{}"

        travail.expliquer(lambda f: f("locale"), supprimer_pendant)
        assert not travail.public(i)["fiches"] and not travail.en_attente()
    print("Skills : ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
