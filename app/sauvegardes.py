"""Sauvegardes locales et retour arrière d'une restauration interrompue."""
import ctypes
import errno
import hashlib
import json
import math
import msvcrt
import os
import re
import shutil
import sqlite3
import stat
import struct
import sys
import tempfile
import time
import unicodedata
import zipfile
import zlib
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

sys.path.append(str(Path(__file__).resolve().parent.parent / "cycle"))
import categories as A  # noqa: E402
import comptes  # noqa: E402
import documents as D  # noqa: E402


DOSSIER = "Sauvegardes"
ACTIF = ".restauration-en-cours"
MARQUE = "Argoveil-sauvegarde.txt"
FORMAT = b"Argoveil sauvegarde 1\n"
REGLAGES = "reglages.json"
DOCUMENTS = "documents_prives"
DOSSIERS = ("base", "analyses", "file", "questions_a_ajouter", "conseils_a_ajouter", DOCUMENTS)
RACINES = (*DOSSIERS, "avancement", REGLAGES)
FILE = ("a_faire", "fini", "erreurs")
SQLITE = {  # fichier : (table, colonnes)
    "base/sens.sqlite": ("v", ["cle", "v"]),
    "base/skills/fiches.sqlite": ("fiches", ["id", "revision", "adresse", "cible", "fiche", "source"]),
}
MIO = 2**20
MAX_SQLITE = 64 * MIO
MAX_TOTAL = 2**31
MAX_FICHIERS = 20_000
MAX_NOM = 500
PORTABLES = {
    "premier_lancement_fait": bool, "base": str, "commune_lire": bool, "commune_demandee": str, "commune_choix": str, "commune_videos": bool, "mesures": bool, "prives_partir": bool, "commune_d_abord": bool, "chercher_videos": bool,
    "buts": dict, "pauses": list, "priorites": list, "veille": dict, "comptes": list,
    "reprise": str, "delai_reprise_min": (int, float), "pause_programmes": list,
    "heures": dict, "maj": bool, "maj_auto": bool, "notifications": bool, "videos_par_jour": int,
}


class Invalide(ValueError):
    pass


class Occupe(OSError):
    pass


def mode(p):
    """Type d'un fichier du logiciel. Refuse les liens, y compris les jonctions Windows."""
    try:
        s = p.lstat()
    except FileNotFoundError:
        return 0
    if s.st_file_attributes & 0x400:
        raise Invalide("Un dossier ou un fichier pointe ailleurs.")
    genre = stat.S_IFMT(s.st_mode)
    if genre not in (stat.S_IFDIR, stat.S_IFREG) or (genre == stat.S_IFREG and s.st_nlink != 1):
        raise Invalide("Un dossier ou un fichier pointe ailleurs.")
    return genre


def en_cours(d):
    return bool(mode(d / ACTIF))


@contextmanager
def verrou(d):
    """Le connecteur de l’IA et la fenêtre se partagent ce verrou Windows."""
    d.mkdir(parents=True, exist_ok=True)
    p = d / ".argoveil-donnees.lock"
    if mode(p) not in (0, stat.S_IFREG):
        raise Invalide("Le verrou des données est inaccessible.")
    with p.open("a+b") as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as e:
            if e.errno != errno.EACCES:
                raise
            raise Occupe("Les données sont déjà utilisées. Réessaie dans un instant.") from None
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def dossier(d):
    p = d / DOSSIER
    if mode(p) not in (0, stat.S_IFDIR):
        raise Invalide("Le dossier Sauvegardes est inaccessible.")
    p.mkdir(exist_ok=True)
    return p


def disponibles(d):
    """Le jeton sert à retrouver un fichier déjà listé, sans recevoir de chemin."""
    liste = {}
    for p in dossier(d).iterdir():
        if p.suffix.lower() != ".zip":
            continue
        try:
            if mode(p) != stat.S_IFREG:
                continue
            s = p.stat()
        except (Invalide, FileNotFoundError):
            continue
        identite = (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns)
        jeton = hashlib.sha256(repr((p.name, identite)).encode("utf-8", "surrogatepass")).hexdigest()
        liste[jeton] = (p, identite)
    return dict(sorted(liste.items(), key=lambda e: (e[1][1][3], e[1][0].name), reverse=True))


def composant(nom):
    if not isinstance(nom, str) or not re.fullmatch(r"[\w .()'-]{1,180}", nom) or nom != nom.strip(" ."):
        return False
    if unicodedata.normalize("NFC", nom) != nom:
        return False
    return not re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[0-9¹²³]", nom.split(".")[0].rstrip().upper())


def admis(relatif):
    morceaux = relatif.split("/")
    if len(relatif) > MAX_NOM or not all(map(composant, morceaux)):
        return False
    if relatif in (MARQUE, REGLAGES, *SQLITE):
        return True
    if len(morceaux) < 2 or morceaux[0] not in DOSSIERS:
        return False
    if morceaux[0] == DOCUMENTS:
        return (len(morceaux) == 3 and bool(D.IDENTIFIANT.fullmatch(morceaux[1]))
                and (morceaux[2] in ("texte.txt", "entree.json", "lecture.json", "lu")
                     or morceaux[2] in {"original" + ext for ext in D.EXTENSIONS}))
    if morceaux[0] == "file":
        if relatif == "file/en_premier.txt":
            return True
        return len(morceaux) == 3 and morceaux[1] in FILE and morceaux[2].endswith(".txt") and video(morceaux[2][:-4])
    if morceaux[0] in ("questions_a_ajouter", "conseils_a_ajouter"):
        return len(morceaux) == 2 and bool(re.fullmatch(r"[0-9]+\.json", morceaux[1]))
    if morceaux[:2] == ["base", A.FICHIER]:
        return len(morceaux) == 2
    if morceaux[0] == "base" and morceaux[1] in ("projets_lus", "ciel_places.json", "ciel_panne.txt", "doc_rejets.log"):
        return False
    return Path(morceaux[-1]).suffix in (".json", ".jsonl", ".md", ".txt")


def video(ident):
    return isinstance(ident, str) and bool(re.fullmatch(r"[-\w]{11}", ident)) and composant(ident)


def lien_video(url):
    if not isinstance(url, str) or not re.fullmatch(r"https?://[^\s\\]+", url):
        return False
    return bool(urlsplit(url).hostname)


def deplacer(source, cible, essais=100):
    """Renommage sur le même disque. Windows attend la fin de l'écriture. Il refuse tant qu'un autre programme (antivirus…) lit un fichier
    du dossier, souvent juste après son écriture : on réessaie, 5 s au plus."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.MoveFileExW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    for n in range(essais):
        if k.MoveFileExW(str(source), str(cible), 0x8):  # MOVEFILE_WRITE_THROUGH
            return
        erreur = ctypes.get_last_error()
        if erreur not in (5, 32) or n == essais - 1:  # accès refusé, fichier utilisé
            raise ctypes.WinError(erreur)
        time.sleep(0.05)


def ecrire(p, donnees):
    with p.open("wb") as f:
        f.write(donnees)
        f.flush()
        os.fsync(f.fileno())


def objet(p):
    if p.stat().st_size > 64 * MIO:
        raise Invalide("Un fichier de données est trop gros.")
    d = json.loads(p.read_text(encoding="utf-8-sig"))
    if not isinstance(d, dict):
        raise Invalide("Un fichier de données est illisible.")
    return d


def portables(r):
    if set(r) - PORTABLES.keys() or any(
        type(v) not in (PORTABLES[k] if isinstance(PORTABLES[k], tuple) else (PORTABLES[k],))
        for k, v in r.items()
    ):
        raise Invalide("Les réglages dans le ZIP sont illisibles.")
    for cle in ("buts", "veille"):
        if any(not isinstance(v, str) for v in r.get(cle, {}).values()):
            raise Invalide("Les réglages dans le ZIP sont illisibles.")
    for cle in ("pauses", "priorites", "pause_programmes"):
        if any(not isinstance(v, str) for v in r.get(cle, [])):
            raise Invalide("Les réglages dans le ZIP sont illisibles.")
    for c in r.get("comptes", []):
        try:
            if type(c) is not dict or set(c) != {"cle", "url", "anciennes"} or type(c["anciennes"]) is not bool or comptes.lire_lien(c["url"]) != (c["cle"], c["url"]):
                raise ValueError
        except ValueError:
            raise Invalide("Un compte suivi dans le ZIP est illisible.") from None
    heures = r.get("heures", {})
    if any(not isinstance(v, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", v) for v in heures.values()):
        raise Invalide("Les heures dans le ZIP sont illisibles.")
    delai = r.get("delai_reprise_min", 0)
    if not 0 <= delai <= 2**31 or not math.isfinite(delai):
        raise Invalide("Le délai dans le ZIP est illisible.")
    if r.get("reprise", "auto") not in ("auto", "demander") or r.get("base", "les_deux") not in ("les_deux", "ma_base"):
        raise Invalide("Les réglages dans le ZIP sont illisibles.")
    return r


def nom_document_valide(nom):
    return isinstance(nom, str) and D.NOM_DOCUMENT.fullmatch(nom) and Path(nom).suffix.lower() in D.EXTENSIONS


def fait_document_valide(f, identifiant):
    if not isinstance(f, dict) or set(f) - {"id", "statut", "theme", "type", "sujet", "texte", "preuve", "date", "source"}:
        return False
    source = f.get("source")
    return (all(isinstance(f.get(k), str) for k in ("id", "theme", "sujet", "texte"))
            and re.fullmatch(rf"D{identifiant}-[1-9][0-9]*", f["id"])
            and D.SUJET.fullmatch(f["theme"]) and f.get("statut") == "document_prive"
            and f.get("type", "outil") in ("outil", "astuce", "chiffre")
            and f.get("preuve", "") == ""
            and ("date" not in f or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", str(f["date"])))
            and isinstance(source, dict) and set(source) == {"document_prive", "nom", "citation"}
            and source["document_prive"] is True and nom_document_valide(source["nom"])
            and isinstance(source["citation"], str))


def verifier_document(p):
    taille = p.stat().st_size
    if p.name == "lu":
        valide = taille == 0
    elif p.name.startswith("original."):
        valide = 0 < taille <= D.LIMITE_FICHIER
    elif p.name == "texte.txt":
        valide = False
        if 0 < taille <= 4 * D.LIMITE_TEXTE:
            texte = p.read_text(encoding="utf-8")
            valide = 0 < len(texte) <= D.LIMITE_TEXTE and not D.CONTROLE.search(texte)
    else:
        doc = objet(p)
        if p.name == "entree.json":
            theme = doc.get("theme")
            valide = (nom_document_valide(doc.get("nom")) and isinstance(theme, str)
                      and D.SUJET.fullmatch(theme))
        else:
            position, faits = doc.get("position"), doc.get("faits")
            valide = (type(position) is int and 0 <= position <= D.LIMITE_TEXTE
                      and isinstance(faits, list) and all(fait_document_valide(f, p.parent.name) for f in faits))
    if not valide:
        raise Invalide("Un document dans la sauvegarde est illisible.")


def verifier_contenu(p, nom):
    """Contrôle aussi les noms que le cycle transforme ensuite en chemins."""
    if nom.startswith(DOCUMENTS + "/"):
        verifier_document(p)
    elif nom in SQLITE:
        table, colonnes = SQLITE[nom]
        if p.stat().st_size > MAX_SQLITE:
            raise Invalide("Un fichier de données est trop gros.")
        with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise Invalide("Le fichier de recherche est abîmé.")
            if db.execute("SELECT type, name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").fetchall() != [("table", table)]:
                raise Invalide("Le fichier de recherche est illisible.")
            if [x[1] for x in db.execute(f"PRAGMA table_info({table})")] != colonnes:
                raise Invalide("Le fichier de recherche est illisible.")
    elif nom == REGLAGES:
        portables(objet(p))
    elif nom == f"base/{A.FICHIER}":
        if not all(A.valide(i, c) for i, c in objet(p).items()):
            raise Invalide("Le classement par catégorie est illisible.")
    elif nom == "file/en_premier.txt":
        if p.stat().st_size > MIO or not all(map(video, p.read_text(encoding="utf-8-sig").split())):
            raise Invalide("La liste des vidéos prioritaires est illisible.")
    elif nom.startswith("file/"):
        if p.stat().st_size > MIO or not lien_video(p.read_text(encoding="utf-8-sig").strip()):
            raise Invalide("Une adresse de la file des vidéos est illisible.")
    elif nom == "base/lots/lot_en_cours/plan.json":
        plan = objet(p)
        if not re.fullmatch(r"lot_[A-Za-z0-9_]+", str(plan.get("nom", ""))) or not isinstance(plan.get("fichiers"), list):
            raise Invalide("Le lot en cours est illisible.")
        if not all(composant(n) and n.endswith(".json") for n in plan["fichiers"]):
            raise Invalide("Le lot en cours contient un nom de fichier interdit.")
    elif nom.startswith("base/candidats/") and nom.endswith(".json"):
        d = objet(p)
        if not composant(d.get("video", p.stem)):
            raise Invalide("Un nom d’analyse est interdit.")
    elif nom in ("base/faits.jsonl", "base/questions.jsonl", "base/conseils.jsonl", "base/recherche_ajoutees.jsonl"):
        with p.open(encoding="utf-8-sig") as f:
            while ligne := f.readline(2 * MIO + 1):
                if len(ligne) > 2 * MIO:
                    raise Invalide("Une ligne de la base est trop longue.")
                if not ligne.strip():
                    continue
                try:
                    d = json.loads(ligne)
                except ValueError:
                    continue  # Le cycle ignore déjà une ligne coupée par un arrêt.
                if not isinstance(d, dict):
                    raise Invalide("Une ligne de la base est illisible.")
                if nom == "base/faits.jsonl":
                    source = d.get("source") or {}
                    valide = (isinstance(d.get("statut"), str) and isinstance(d.get("theme"), str)
                              and re.fullmatch(r"[a-z0-9-]+", d["theme"]) and isinstance(source, dict)
                              and ("video" not in source or composant(source["video"])))
                elif nom == "base/questions.jsonl":
                    suite = d.get("prochaine")
                    valide = bool(re.fullmatch(r"Q[0-9]+", str(d.get("id", "")))) and (
                        suite is None or isinstance(suite, dict) and video(suite.get("id")) and lien_video(suite.get("url")))
                elif nom == "base/conseils.jsonl":
                    valide = (bool(re.fullmatch(r"D[0-9]+", str(d.get("id", ""))))
                              and isinstance(d.get("demande"), str) and 0 < len(d["demande"]) <= 300
                              and d.get("etat") in ("recue", "cherche", "attente", "choisit", "finie", "pas_trouve", "arretee")
                              and all(isinstance(d.get(cle), list) for cle in ("questions", "reponses", "sources", "preuves"))
                              and isinstance(d.get("avancement"), dict) and isinstance(d.get("travail", {}), dict))
                else:
                    valide = video(d.get("id")) and lien_video(d.get("url"))
                if not valide:
                    raise Invalide("Un nom ou une adresse dans la base est illisible.")


def fichiers(d, p):
    genre = mode(p)
    if not genre:
        return
    nom = p.relative_to(d).as_posix()
    if genre == stat.S_IFDIR:
        if nom == "base/projets_lus":
            return  # Copies de projets, refaisables et parfois volumineuses.
        for enfant in p.iterdir():
            yield from fichiers(d, enfant)
    elif admis(nom):
        yield p.stat().st_mtime_ns, nom, p


def copier_sqlite(p, copie):
    with closing(sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as source:
        pages = source.execute("PRAGMA page_count").fetchone()[0]
        taille = source.execute("PRAGMA page_size").fetchone()[0]
        if pages * taille > MAX_SQLITE:
            return False
        limite = time.monotonic() + 30

        def delai(*_):
            if time.monotonic() > limite:
                raise Occupe("La copie du fichier de recherche prend trop de temps.")

        with closing(sqlite3.connect(copie)) as cible:
            source.backup(cible, pages=128, progress=delai, sleep=0.05)
            cible.execute("PRAGMA journal_mode = DELETE")
    return True


def sauver(d, automatique=False):
    cible = dossier(d)
    prefixe = "Avant restauration" if automatique else "Argoveil"
    nom_zip = f"{prefixe} {datetime.now():%Y-%m-%d_%H-%M-%S_%f}.zip"
    with tempfile.TemporaryDirectory(prefix=".copie-", dir=cible) as nom:
        provisoire = Path(nom)
        zip_temp = provisoire / "copie.zip"
        p_reglages = d / REGLAGES
        genre = mode(p_reglages)
        if genre not in (0, stat.S_IFREG):
            raise Invalide("Les réglages d’Argoveil sont illisibles.")
        try:
            r = objet(p_reglages) if genre else {}
            r = portables({k: r[k] for k in PORTABLES.keys() & r.keys() if r[k] is not None})
        except (ValueError, TypeError):
            if not automatique:
                raise
            r = {}
        texte = json.dumps(r, ensure_ascii=False).encode("utf-8")
        total = len(texte) + len(FORMAT)
        compte = 2
        with zipfile.ZipFile(zip_temp, "w", zipfile.ZIP_DEFLATED, allowZip64=False) as z:
            z.writestr(MARQUE, FORMAT)
            z.writestr(REGLAGES, texte)
            inventaire = sorted(entree for racine in DOSSIERS for entree in fichiers(d, d / racine))
            for _, relatif, p in inventaire:
                if relatif in SQLITE:
                    copie = provisoire / p.name
                    try:
                        if copier_sqlite(p, copie):
                            p = copie
                        elif relatif == "base/sens.sqlite":
                            continue  # refaisable par le cycle
                        else:
                            raise Invalide("La liste des skills est trop grosse pour une sauvegarde.")
                    except sqlite3.DatabaseError:
                        if not automatique:
                            raise
                total += p.stat().st_size
                compte += 1
                if total > MAX_TOTAL or compte > MAX_FICHIERS:
                    raise Invalide("Les données sont trop volumineuses pour une seule sauvegarde.")
                if not automatique:  # une base abîmée doit pouvoir être remplacée : sa copie est gardée telle quelle
                    verifier_contenu(p, relatif)
                z.write(p, relatif)
        with zip_temp.open("r+b") as f:
            os.fsync(f.fileno())
        deplacer(zip_temp, cible / nom_zip)
    return nom_zip


def controle_zip(f):
    """Borne le répertoire du ZIP avant que zipfile ne le lise en mémoire."""
    taille = f.seek(0, os.SEEK_END)
    if not 22 <= taille <= MAX_TOTAL + 16 * MIO:
        raise Invalide("Ce ZIP est vide ou trop gros.")
    f.seek(-22, os.SEEK_END)
    marque, disque, depart, nb_disque, nb, longueur, position, commentaire = struct.unpack("<4s4H2IH", f.read(22))
    if (marque != b"PK\x05\x06" or disque or depart or commentaire or nb != nb_disque
            or not 2 <= nb <= MAX_FICHIERS or longueur > 16 * MIO or position + longueur != taille - 22):
        raise Invalide("Ce ZIP n’a pas le format d’une sauvegarde Argoveil.")
    return nb, position


def membres(z, compte, limite):
    vus, dossiers, total = set(), {}, 0
    entrees = z.infolist()
    if len(entrees) != compte:
        raise Invalide("Le sommaire du ZIP est abîmé.")
    for i in entrees:
        nom = i.orig_filename
        genre = stat.S_IFMT(i.external_attr >> 16)
        if (nom != i.filename or not admis(nom) or genre not in (0, stat.S_IFREG)
                or i.external_attr & 0x410 or i.flag_bits & ~0x800 or i.is_dir()
                or i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
                or not 0 <= i.header_offset < limite):
            raise Invalide("Le ZIP contient un nom, un lien ou un type de fichier interdit.")
        cle = nom.casefold()
        if cle in vus or cle in dossiers:
            raise Invalide("Le ZIP contient deux fois le même nom.")
        vus.add(cle)
        p = Path(nom)
        for parent in p.parents:
            if parent == Path("."):
                break
            exact = parent.as_posix()
            c = exact.casefold()
            if c in vus or dossiers.setdefault(c, exact) != exact:
                raise Invalide("Le ZIP contient deux fois le même nom.")
        total += i.file_size
        if total > MAX_TOTAL or (nom in SQLITE and i.file_size > MAX_SQLITE):
            raise Invalide("Le ZIP contient trop de données.")
    if not {MARQUE.casefold(), REGLAGES.casefold()} <= vus:
        raise Invalide("Ce ZIP ne contient pas une sauvegarde Argoveil.")
    return entrees


def extraire(f, neuf):
    try:
        compte, limite = controle_zip(f)
        with zipfile.ZipFile(f) as z:
            entrees = membres(z, compte, limite)
            with z.open(MARQUE) as marque:
                if marque.read(len(FORMAT) + 1) != FORMAT:
                    raise Invalide("Cette version de sauvegarde Argoveil n’est pas reconnue.")
            # L'ordre des entrées conserve l'ordre de la file et des lots à vérifier.
            origine = time.time_ns() - len(entrees) * 1_000_000
            for index, info in enumerate(entrees):
                if info.filename == MARQUE:
                    continue
                p = neuf / info.filename
                p.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as source, p.open("xb") as cible:
                    shutil.copyfileobj(source, cible, MIO)
                    if cible.tell() != info.file_size:
                        raise Invalide("Le ZIP contient un fichier incomplet.")
                    # Pas de fsync par fichier (3 min pour 4 000) : les deux ZIP, eux, sont bien sur le disque.
                date = origine + index * 1_000_000
                os.utime(p, ns=(date, date))
                verifier_contenu(p, info.filename)
    except Invalide:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, EOFError, zlib.error, zipfile.BadZipFile, sqlite3.Error):
        raise Invalide("Ce ZIP est abîmé ou ne contient pas une sauvegarde Argoveil.") from None


def racines_restaurees(preparation):
    """Le dossier témoin indique que le ZIP contenait des documents privés."""
    if mode(preparation / DOCUMENTS) == stat.S_IFDIR:
        return RACINES
    return tuple(nom for nom in RACINES if nom != DOCUMENTS)


def retablir(d, fin=None):
    """Interruption possible entre deux renommages, y compris pendant le retour arrière."""
    actif = d / ACTIF
    if not en_cours(d):
        return
    if mode(actif) != stat.S_IFDIR or any(mode(actif / n) != stat.S_IFDIR for n in ("neuf", "ancien")):
        raise Invalide("Les fichiers de reprise sont illisibles.")
    for nom in reversed(racines_restaurees(actif)):
        courant, neuf, ancien = d / nom, actif / "neuf" / nom, actif / "ancien" / nom
        if not mode(neuf):
            deplacer(courant, neuf)
        if mode(ancien):
            deplacer(ancien, courant)
    if fin is None:
        fin = Path(tempfile.mkdtemp(prefix=".copie-", dir=d)) / "terminee"
        deplacer(actif, fin)
        shutil.rmtree(fin.parent, ignore_errors=True)
    else:
        deplacer(actif, fin)


def restaurer(d, choix):
    selection = disponibles(d).get(choix) if isinstance(choix, str) else None
    if not selection:
        raise Invalide("Cette sauvegarde a changé ou n’est plus dans le dossier. Recharge la liste.")
    chemin, identite = selection
    with chemin.open("rb") as f:
        s = os.fstat(f.fileno())
        if identite != (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) or mode(chemin) != stat.S_IFREG:
            raise Invalide("Cette sauvegarde a changé. Recharge la liste.")
        avant = sauver(d, automatique=True)
        with tempfile.TemporaryDirectory(prefix=".restauration-", dir=d) as nom:
            provisoire, actif = Path(nom), d / ACTIF
            preparation, fin = provisoire / "preparation", provisoire / "terminee"
            neuf, ancien = preparation / "neuf", preparation / "ancien"
            ancien.mkdir(parents=True)
            for racine in RACINES[:-1]:
                if racine != DOCUMENTS:
                    (neuf / racine).mkdir(parents=True)
                genre = mode(d / racine)
                if genre not in (0, stat.S_IFDIR):
                    raise Invalide("Un dossier de données est inaccessible.")
            for sous in FILE:
                (neuf / "file" / sous).mkdir()
            extraire(f, neuf)
            if (neuf / DOCUMENTS).is_dir():
                (preparation / DOCUMENTS).mkdir()
            racines = racines_restaurees(preparation)
            try:
                r = objet(d / REGLAGES) if mode(d / REGLAGES) else {}
            except ValueError:  # réglages abîmés : ceux du ZIP suffisent
                r = {}
            refus = r.get("mesures") is False
            r.update(objet(neuf / REGLAGES))
            if refus:  # durées et erreurs : un refus d'aujourd'hui gagne sur l'accord d'une vieille sauvegarde
                r["mesures"] = False
            ecrire(neuf / REGLAGES, json.dumps(r, ensure_ascii=False, indent=1).encode("utf-8"))
            deplacer(preparation, actif)
            try:
                for racine in racines:
                    if mode(d / racine):
                        deplacer(d / racine, actif / "ancien" / racine)
                for racine in racines:
                    deplacer(actif / "neuf" / racine, d / racine)
                deplacer(actif, fin)
            except Exception:
                retablir(d, fin)
                raise
    return avant


def test():
    from io import BytesIO
    from unittest.mock import patch

    def refuse(testeur):
        try:
            testeur()
        except Invalide:
            return
        assert False, "Un fichier incorrect a été accepté"

    def zip_essai(nom=None, contenu=b"abc", attribut=0, format_=FORMAT):
        f = BytesIO()
        with zipfile.ZipFile(f, "w") as z:
            z.writestr(MARQUE, format_)
            z.writestr(REGLAGES, "{}")
            if nom:
                i = zipfile.ZipInfo(nom)
                i.external_attr = attribut
                z.writestr(i, contenu)
        f.seek(0)
        return f

    with tempfile.TemporaryDirectory() as t:  # un autre programme lit un fichier du dossier : le déplacement attend qu'il ait fini
        a, b = Path(t) / "a", Path(t) / "b"
        a.mkdir()
        (a / "x").write_bytes(b"x")
        lecteur = (a / "x").open("rb")
        try:
            deplacer(a, b, essais=2)
            raise AssertionError("dossier occupé déplacé")
        except PermissionError:
            assert a.is_dir() and not b.exists()
        with patch.object(time, "sleep", lambda s: lecteur.close()):
            deplacer(a, b)
        assert (b / "x").is_file() and not a.exists()

    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        for nom in ("../x.txt", "/base/x.txt", "C:/base/x.txt", "base/../x.txt",
                    "base/COM1.txt", "base/x.txt:flux", "base/x.txt ", "models/m.gguf", "base/cle.bin"):
            refuse(lambda: extraire(zip_essai(nom), d))
        # zipfile remplace « \\ » par « / » à l'écriture : le nom piégé est donc posé dans les octets.
        refuse(lambda: extraire(BytesIO(zip_essai("base/x.txt").getvalue().replace(b"base/x.txt", b"base\\x.txt")), d))
        refuse(lambda: extraire(zip_essai("base/lien.txt", attribut=stat.S_IFLNK << 16), d))
        refuse(lambda: extraire(zip_essai("base/lien.txt", attribut=0x400), d))
        refuse(lambda: extraire(zip_essai(format_=b"autre\n"), d))
        refuse(lambda: extraire(BytesIO(b"pas un zip"), d))
        for n, contenu in enumerate((b'{"F1":"autre"}', b'{"F1":[]}', b'{"../note.txt":"divers"}', b'[]')):
            refuse(lambda: extraire(zip_essai("base/categories.json", contenu), d / f"categorie-{n}"))
        assert not admis("base/categories.json/sous.txt")
        refuse(lambda: extraire(zip_essai("base/lots/lot_en_cours/plan.json", b'{"nom":"lot_1","fichiers":["../x.json"]}'), d))
        corrompu = zip_essai("base/essai.txt", b"octets a changer")
        data = corrompu.getvalue().replace(b"octets a changer", b"octets modifies!", 1)
        assert len(data) == len(corrompu.getvalue())
        refuse(lambda: extraire(BytesIO(data), d / "corrompu"))
        refuse(lambda: portables({"yt2md": "autre dossier"}))
        refuse(lambda: portables({"heures": {"debut": "<texte>"}}))
        with patch(__name__ + ".MAX_TOTAL", 20):
            refuse(lambda: extraire(zip_essai(), d / "gros"))
        f = zip_essai("base/a.txt")
        with zipfile.ZipFile(f, "a") as z:
            z.writestr("base/A.txt", "même nom")
        refuse(lambda: extraire(f, d / "double"))

        prefixe = f"{DOCUMENTS}/{'a' * 32}/"
        for nom in ("secret.txt", "original.exe", "lu.txt", "sous/texte.txt"):
            assert not admis(prefixe + nom)
        assert not admis(f"{DOCUMENTS}/trop-court/texte.txt")
        for ext in D.EXTENSIONS:
            assert admis(prefixe + "original" + ext)
        for i, (nom, contenu) in enumerate((
            ("original.txt", b""),
            ("texte.txt", b"\xff"),
            ("entree.json", b'{"nom":"../note.txt","theme":"x"}'),
            ("lecture.json", b'{"position":-1,"faits":[]}'),
            ("lecture.json", b'{"position":0,"faits":[null]}'),
            ("lu", b"1"),
        )):
            refuse(lambda: extraire(zip_essai(prefixe + nom, contenu), d / f"document-{i}"))

    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        sens, skills = SQLITE
        (d / "base" / "skills").mkdir(parents=True)
        (d / "analyses").mkdir()
        (d / "file" / "a_faire").mkdir(parents=True)
        (d / "questions_a_ajouter").mkdir()
        (d / "questions_a_ajouter" / "1.json").write_text('{"question":"exemple"}', encoding="utf-8")
        (d / "analyses" / "abcdefghijk.md").write_text("ancienne analyse", encoding="utf-8")
        (d / "file" / "a_faire" / "abcdefghijk.txt").write_text("https://youtu.be/abcdefghijk", encoding="utf-8")
        (d / REGLAGES).write_text('{"yt2md":"ancien moteur","disque":"D","mesures":true,"buts":{"a":"ancien but"}}', encoding="utf-8")
        (d / "cle.bin").write_bytes(b"cle-test")
        (d / "base" / "ciel_places.json").write_text("{}", encoding="utf-8")
        doc = D.ajouter(d, "note.txt", "a", {"a": "ancien but"}, b"Une note privee.")
        fait = {"id": f"D{doc.name}-1", "theme": "a", "sujet": "Note", "texte": "Une note privee.",
                "statut": "document_prive", "type": "astuce", "preuve": "", "date": "2026-12-17",
                "source": {"document_prive": True, "nom": "note.txt", "citation": "Une note privee."}}
        D.garder(doc, len(fait["texte"]), [fait])
        (doc / "lu").touch()
        classement = {fait["id"]: "cuisine"}
        (d / "base" / A.FICHIER).write_text(json.dumps(classement), encoding="utf-8")
        contenu_document = {p.name: p.read_bytes() for p in doc.iterdir()}
        with verrou(d):
            try:
                with verrou(d):
                    assert False, "Deux copies écrivent en même temps"
            except Occupe:
                pass
            with closing(sqlite3.connect(d / skills)) as db:
                db.execute(f"CREATE TABLE fiches ({', '.join(SQLITE[skills][1])})")
                db.execute("INSERT INTO fiches (id) VALUES ('une')")
                db.commit()
            with closing(sqlite3.connect(d / sens)) as db:
                db.execute("PRAGMA journal_mode = WAL")
                db.execute("CREATE TABLE v (cle TEXT PRIMARY KEY, v BLOB)")
                db.execute("INSERT INTO v VALUES ('x', x'01020304')")
                db.commit()
                nom = sauver(d)
            choix = next(iter(disponibles(d)))
            with zipfile.ZipFile(d / DOSSIER / nom) as z:
                assert {sens, skills} <= set(z.namelist()) and "cle.bin" not in z.namelist()
                assert "base/ciel_places.json" not in z.namelist() and sens + "-wal" not in z.namelist()
                assert json.loads(z.read("base/categories.json")) == classement
                assert z.testzip() is None and b"ancien moteur" not in z.read(REGLAGES)
                assert {n: z.read(f"{DOCUMENTS}/{doc.name}/{n}") for n in contenu_document} == contenu_document
            (d / REGLAGES).write_text('{"yt2md":"moteur actuel","disque":"E","mesures":false,"banc":{"fait":true},"buts":{"b":"but actuel"}}', encoding="utf-8")
            analyse = d / "analyses" / "abcdefghijk.md"
            analyse.write_text("analyse actuelle", encoding="utf-8")
            shutil.rmtree(doc)
            actuel = D.ajouter(d, "autre.txt", "b", {"b": "but actuel"}, b"Autre note.")
            deplacer_reel = deplacer

            def panne(source, cible):
                if source == d / ACTIF / "neuf" / "file":
                    raise PermissionError("essai")
                deplacer_reel(source, cible)

            with patch(__name__ + ".deplacer", side_effect=panne):
                try:
                    restaurer(d, choix)
                    assert False, "Le remplacement aurait dû échouer"
                except PermissionError:
                    pass
            assert not en_cours(d) and analyse.read_text(encoding="utf-8") == "analyse actuelle"

            def coupure(source, cible):
                if source == d / ACTIF:
                    raise KeyboardInterrupt
                deplacer_reel(source, cible)

            with patch(__name__ + ".deplacer", side_effect=coupure):
                try:
                    restaurer(d, choix)
                    assert False, "La coupure aurait dû interrompre la restauration"
                except KeyboardInterrupt:
                    pass
            assert en_cours(d)
            retablir(d)
            retablir(d)
            assert not en_cours(d) and analyse.read_text(encoding="utf-8") == "analyse actuelle"
            assert actuel.is_dir() and not doc.exists()
            assert restaurer(d, choix).startswith("Avant restauration ")
            assert analyse.read_text(encoding="utf-8") == "ancienne analyse"
            assert not actuel.exists() and D.faits(d) == [fait]
            assert {p.name: p.read_bytes() for p in doc.iterdir()} == contenu_document
            r = objet(d / REGLAGES)
            assert r["mesures"] is False
            assert r["yt2md"] == "moteur actuel" and r["disque"] == "E" and r["banc"]["fait"]
            assert r["buts"] == {"a": "ancien but"} and (d / "cle.bin").read_bytes() == b"cle-test"
            assert (d / "questions_a_ajouter" / "1.json").exists()
            with closing(sqlite3.connect(d / skills)) as db:
                assert db.execute("SELECT id FROM fiches").fetchall() == [("une",)]
            with closing(sqlite3.connect(d / sens)) as db:
                assert db.execute("SELECT v FROM v WHERE cle = 'x'").fetchone() == (b"\x01\x02\x03\x04",)
            refuse(lambda: restaurer(d, "../ailleurs.zip"))
            # Base abîmée : la sauvegarde simple refuse, la restauration d'un ZIP sain marche et garde l'état abîmé.
            (d / "analyses" / "abcdefghijk.md").write_text("abîmée", encoding="utf-8")
            (d / "base" / "faits.jsonl").write_text('{"statut": 3}\n{"coup', encoding="utf-8")
            (d / REGLAGES).write_text('{"buts":', encoding="utf-8")
            (d / sens).write_bytes(b"pas une base")
            refuse_tout = False
            try:
                sauver(d)
            except (ValueError, sqlite3.Error):
                refuse_tout = True
            assert refuse_tout
            avant = restaurer(d, choix)
            with zipfile.ZipFile(d / DOSSIER / avant) as z:
                assert z.read("base/faits.jsonl") == (b'{"statut": 3}\r\n{"coup' if os.linesep == "\r\n" else b'{"statut": 3}\n{"coup')
            assert analyse.read_text(encoding="utf-8") == "ancienne analyse" and objet(d / REGLAGES)["buts"] == {"a": "ancien but"}
            ancien_zip = dossier(d) / "Ancienne sauvegarde.zip"
            ancien_zip.write_bytes(zip_essai().getvalue())
            ancien_choix = next(k for k, (p, _) in disponibles(d).items() if p == ancien_zip)
            with patch(__name__ + ".deplacer", side_effect=coupure):
                try:
                    restaurer(d, ancien_choix)
                    assert False, "La coupure aurait dû interrompre la restauration"
                except KeyboardInterrupt:
                    pass
            retablir(d)
            assert D.faits(d) == [fait]
            assert restaurer(d, ancien_choix).startswith("Avant restauration ")
            assert {p.name: p.read_bytes() for p in doc.iterdir()} == contenu_document
    print("test sauvegardes ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
