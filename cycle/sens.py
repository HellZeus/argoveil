"""Recherche « par le sens » (Qwen3-Embedding 0.6B) : deux phrases de même sens sont proches même sans les mêmes mots.
Facultatif : sans le modèle (610 Mo, à télécharger dans Réglages) ou sur une petite carte graphique, serveur() renvoie None et
chaque appelant garde sa méthode par les mots. Pour une question de la personne, proches() le lance au processeur, sur toutes les machines,
même pendant un jeu, puis le ferme. classer() relit ensuite les premiers résultats avec un 2e petit modèle, facultatif aussi. Les empreintes des faits sont gardées dans base\\sens.sqlite (effaçable : refait tout seul)."""
import atexit
import ctypes
import functools
import getpass
import hashlib
import json
import math
import os
import secrets
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402

MODELE, DOSSIER = "Qwen3-Embedding-0.6B-Q8_0.gguf", "qwen3-embedding-0.6b"  # DOSSIER = identifiant du catalogue
CLASSEMENT, DOSSIER_CLASSEMENT = "bge-reranker-v2-m3-Q8_0.gguf", "bge-reranker-v2-m3"
CLASSES = 20  # mesuré sur 62 questions : bonne réponse en 1er 43 fois au lieu de 32 ; 30 faits n'apportent rien de plus
SEUIL_CLASSEMENT = -6  # mesuré sur 74 questions : en dessous, 3 bonnes réponses sur 132, et la moitié des faits montrés quand la base n'a pas la réponse
CONSIGNE = "Instruct: Trouve les passages de notre documentation qui répondent à la question\nQuery: "
PAQUET = 32
GARDES_PAGES = 50_000  # morceaux de pages gardés, 4 Ko chacun : environ 240 Mo au plus
SEUIL_QUESTION = 0.5  # mesuré sur 62 questions : en dessous, seulement des faits sans rapport
_etat = {"essai": False, "url": None, "proc": None, "processeur": False}
CLES = {}  # adresse d'un moteur lancé par nous -> sa clé API aléatoire : seuls nos appels la connaissent
_verrou = threading.Lock()
_notes, _verrou_notes, _demande = {}, threading.Lock(), [0]  # derniers classements : (question, faits) -> notes


def fichier_modele(nv=None, dossier=DOSSIER, nom=MODELE):
    try:
        modeles = (nv or C.nv()) / "models"
    except RuntimeError:  # moteur pas encore installé (« ChatGPT seul » vérifie déjà) : pas de modèle, donc les mots
        return None
    return next((p for p in (modeles / dossier / nom, modeles / nom) if p.is_file()), None)


class _Limites(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION en 64 bits (144 octets, taille et places vérifiées par test)."""
    _fields_ = [("temps_process", ctypes.c_int64), ("temps_job", ctypes.c_int64), ("drapeaux", ctypes.c_uint32), ("_a", ctypes.c_uint32),
                ("ws_min", ctypes.c_size_t), ("ws_max", ctypes.c_size_t), ("nb_process", ctypes.c_uint32), ("_b", ctypes.c_uint32),
                ("affinite", ctypes.c_size_t), ("priorite", ctypes.c_uint32), ("ordonnancement", ctypes.c_uint32), ("io", ctypes.c_uint64 * 6),
                ("memoire_process", ctypes.c_size_t), ("memoire_job", ctypes.c_size_t), ("pic_process", ctypes.c_size_t), ("pic_job", ctypes.c_size_t)]


def lier(proc, memoire_go=None, exigee=False):
    """Windows ferme le modèle si notre programme est coupé net : sans cela il resterait ouvert.
    memoire_go : plafond de mémoire du modèle (le modèle plante au lieu de prendre toute la mémoire du PC).
    exigee : si Windows refuse le plafond ou le groupe, le processus est arrêté et OSError est levée (jamais un moteur sans limite)."""
    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = ctypes.c_void_p
    job, regles = ctypes.c_void_p(k.CreateJobObjectW(None, None)), _Limites()
    regles.drapeaux = 0x2000  # KILL_ON_JOB_CLOSE ; la prise « job » reste ouverte tant que notre programme vit
    if memoire_go:
        regles.drapeaux |= 0x200  # JOB_MEMORY
        regles.memoire_job = int(memoire_go * 2**30)
    ok = bool(job.value) and bool(k.SetInformationJobObject(job, 9, ctypes.byref(regles), ctypes.sizeof(regles)))
    ok = ok and bool(k.AssignProcessToJobObject(job, ctypes.c_void_p(int(proc._handle))))
    if exigee and not ok:
        proc.kill()
        if job.value:
            k.CloseHandle(job)  # le groupe est fermé : rien ne reste ouvert
        raise OSError("Windows refuse de limiter le moteur d'IA (mémoire ou groupe de processus) : il est arrêté, rien ne tourne sans limite.")
    return job


def cle_fichier(nv=None):
    """Clé API aléatoire écrite dans un fichier du dossier de données d'Argoveil (pas dans TEMP), lisible seulement par le compte courant (icacls ; si cela échoue, OSError et rien n'est écrit) ;
    renvoie (clé, fichier) pour « llama-server --api-key-file » : la clé ne passe jamais par la ligne de commande. Les restes d'un arrêt brutal (plus d'une heure) sont effacés."""
    try:
        dossier = C.donnees() / "moteur_cles"
    except RuntimeError:  # pas de dossier de données connu : à côté du moteur
        dossier = (nv or C.nv()) / "cles"
    dossier.mkdir(parents=True, exist_ok=True)
    for vieux in dossier.glob("*.cle"):
        if time.time() - vieux.stat().st_mtime > 3600:
            vieux.unlink(missing_ok=True)
    cle, fichier = secrets.token_urlsafe(32), dossier / f"{secrets.token_hex(8)}.cle"
    fichier.touch()
    try:  # vide d'abord, droits ensuite : la clé n'est jamais écrite dans un fichier ouvert à d'autres comptes ; droits non posés = le moteur ne démarre pas
        if sys.platform == "win32":
            compte = os.environ.get("USERNAME") or getpass.getuser()
            r = subprocess.run(["icacls", str(fichier), "/inheritance:r", "/grant:r", f"{compte}:F"], capture_output=True, timeout=20,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if r.returncode != 0:
                raise OSError(f"icacls a répondu {r.returncode}")
        else:
            os.chmod(fichier, 0o600)
    except (OSError, subprocess.SubprocessError, KeyError, ImportError) as e:
        fichier.unlink(missing_ok=True)
        raise OSError("Impossible de réserver le fichier de la clé du moteur d'IA à ton compte : le moteur n'est pas lancé, rien n'est écrit. "
                      f"({type(e).__name__}) Vérifie les droits du dossier de données d'Argoveil.") from e
    fichier.write_text(cle + "\n", encoding="ascii")
    return cle, fichier


def requete(url, chemin, corps=None):
    """Appel au moteur local, avec la clé API de ce moteur."""
    entetes = {"Content-Type": "application/json"} if corps is not None else {}
    if cle := CLES.get(url):
        entetes["Authorization"] = "Bearer " + cle
    return urllib.request.Request(url + chemin, None if corps is None else json.dumps(corps).encode("utf-8"), entetes)


def demarrer(nv=None, processeur=False, classement=False):
    nv = nv or C.nv()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    options = ["-m", str(fichier_modele(nv, DOSSIER_CLASSEMENT, CLASSEMENT)), "--reranking", "-c", "4096", "-np", "1", "-t", str(max(2, min(6, (os.cpu_count() or 4) // 2)))] \
        if classement else ["-m", str(fichier_modele(nv)), "--embedding", "--pooling", "last", "-c", "2048", "-np", "2"]
    # petit contexte : il tourne à côté de Qwen sur la même carte
    url = f"http://127.0.0.1:{port}"
    cle, fichier_cle = cle_fichier(nv)
    try:  # le fichier de la clé est effacé dès que le moteur est prêt (il l'a lue au démarrage), ou s'il ne démarre pas
        proc = subprocess.Popen([str(nv / "bin" / "llama-server.exe"), *options, "--api-key-file", str(fichier_cle),
                                 "--host", "127.0.0.1", "--port", str(port), *(("-ngl", "0", "--device", "none") if processeur else ("-ngl", "99")), "-b", "1024", "-ub", "1024", "--cache-ram", "0", "-lv", "0"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
                                | (getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) if classement else 0))
        proc.job = lier(proc, exigee=True)
        CLES[url] = cle
        for _ in range(600):
            if proc.poll() is not None:
                raise RuntimeError("le modèle de sens s'est arrêté au chargement")
            try:
                with C.ouvrir_local(requete(url, "/health"), timeout=1):
                    return proc, url
            except OSError:
                time.sleep(0.1)
        proc.kill()
        raise TimeoutError("modèle de sens trop long à charger")
    finally:
        fichier_cle.unlink(missing_ok=True)


def serveur():
    """Adresse du modèle de sens, lancé une seule fois par étape ; None s'il manque, si la carte est petite ou s'il ne démarre pas."""
    with _verrou:
        if not _etat["essai"]:
            _etat["essai"] = True
            if fichier_modele() and (C.grande_carte() or C.carte_amd()):  # sans lui, 25 bonnes preuves gardées au lieu de 39 sur 75 (24/12/2026)
                try:
                    _etat["proc"], _etat["url"] = demarrer()
                except (OSError, RuntimeError):
                    _etat["url"] = None
        return _etat["url"]


def fermer():
    with _verrou:
        if _etat["proc"]:
            _etat["proc"].kill()
            _etat["proc"].wait(timeout=30)
        _etat.update(essai=False, url=None, proc=None, processeur=False)


atexit.register(fermer)


def empreintes(url, textes):
    """Une liste de nombres par texte, ramenée à la longueur 1."""
    return [v for i in range(0, len(textes), PAQUET) for v in _paquet(url, textes[i:i + PAQUET])]


def empreintes_gardees(url, textes):
    """Comme empreintes(), pour les morceaux de pages web : chacun n'est calculé qu'une fois, puis relu dans pages_sens.sqlite (8 preuves sur 10 viennent
    d'une page déjà lue). La clé est le texte lui-même : une page modifiée est recalculée là où elle a changé. Fichier effaçable, borné à GARDES_PAGES morceaux."""
    cles = [hashlib.sha256(f"{MODELE}\n{t}".encode("utf-8", "surrogatepass")).digest() for t in textes]
    jour, connus, abime = int(time.time() // 86400), {}, False
    try:
        db = sqlite3.connect(C.donnees() / "pages_sens.sqlite", timeout=5, isolation_level=None)
    except (sqlite3.Error, RuntimeError):
        return empreintes(url, textes)
    try:
        try:
            db.execute("PRAGMA synchronous=OFF")  # perdu dans une coupure : recalculé
            db.execute("CREATE TABLE IF NOT EXISTS v(cle BLOB PRIMARY KEY, v BLOB NOT NULL, jour INTEGER NOT NULL) WITHOUT ROWID")
            for c in dict.fromkeys(cles):
                if r := db.execute("SELECT v, jour FROM v WHERE cle=?", (c,)).fetchone():
                    connus[c] = array("f", r[0])
                    if r[1] != jour:
                        db.execute("UPDATE v SET jour=? WHERE cle=?", (jour, c))
        except (sqlite3.Error, ValueError) as e:
            abime = type(e) is sqlite3.DatabaseError  # occupé : OperationalError
            connus = {}  # fichier abîmé ou occupé : tout est calculé, comme avant
        neufs = {c: t for c, t in zip(cles, textes) if c not in connus}
        if neufs:
            calcules = dict(zip(neufs, empreintes(url, list(neufs.values()))))
            connus.update(calcules)
            try:
                db.execute("BEGIN IMMEDIATE")
                db.executemany("INSERT OR REPLACE INTO v VALUES (?, ?, ?)", [(c, v.tobytes(), jour) for c, v in calcules.items()])
                if (trop := db.execute("SELECT count(*) FROM v").fetchone()[0] - GARDES_PAGES) > 0:  # les moins relus partent, avec un peu de marge
                    db.execute("DELETE FROM v WHERE cle IN (SELECT cle FROM v ORDER BY jour LIMIT ?)", (trop + GARDES_PAGES // 10,))
                db.execute("COMMIT")
            except sqlite3.Error:
                pass
        return [connus[c] for c in cles]
    finally:
        db.close()
        if abime:
            try:
                (C.donnees() / "pages_sens.sqlite").unlink(missing_ok=True)  # refait au prochain passage
            except OSError:
                pass


def _unite(v):
    n = math.hypot(*v) or 1.0
    return array("f", (x / n for x in v))


def _paquet(url, textes):
    try:
        with C.ouvrir_local(requete(url, "/v1/embeddings", {"input": textes}), timeout=600) as r:
            return [_unite(d["embedding"]) for d in sorted(json.load(r)["data"], key=lambda d: d["index"])]
    except urllib.error.HTTPError as e:  # un texte trop dense (tableau de chiffres, chinois…) faisait refuser tout le paquet : il est lu en deux moitiés
        if e.code not in (400, 500) or len(textes) == 1 and len(textes[0]) < 100:
            raise
    if len(textes) > 1:
        return [v for t in textes for v in _paquet(url, [t])]
    m = len(textes[0]) // 2
    return [_unite([x + y for x, y in zip(*_paquet(url, [textes[0][:m], textes[0][m:]]))])]


def proche(a, b):
    """De 0 (rien à voir) à 1 (même sens)."""
    return math.sumprod(a, b)


def texte(f):
    return f"{f.get('sujet', '')} : {f.get('texte', '')}"


def _phrase(f):
    """Un fait commun traduit garde l'empreinte de sa phrase d'origine : le modèle lit les deux langues, et la traduction peut changer."""
    return texte({**f, "texte": f["original"]}) if f.get("commune") and f.get("original") else texte(f)


def _cle(f):
    return hashlib.sha1(_phrase(f).encode("utf-8")).hexdigest()


def manquants(faits):
    """Faits sans empreinte gardée ; vide sans le modèle (rien à calculer)."""
    if not fichier_modele():
        return []
    db = sqlite3.connect(C.base() / "sens.sqlite")
    try:
        db.execute("CREATE TABLE IF NOT EXISTS v (cle TEXT PRIMARY KEY, v BLOB)")
        connus = {c for c, in db.execute("SELECT cle FROM v")}
    finally:
        db.close()
    return list({c: f for f in faits if (c := _cle(f)) not in connus}.values())


def vecteurs_faits(url, faits):
    """Empreintes des faits, gardées dans base\\sens.sqlite : seuls les nouveaux faits sont calculés."""
    cles = [_cle(f) for f in faits]
    db = sqlite3.connect(C.base() / "sens.sqlite")
    try:
        db.execute("CREATE TABLE IF NOT EXISTS v (cle TEXT PRIMARY KEY, v BLOB)")
        connus = {c: array("f", v) for c, v in db.execute("SELECT cle, v FROM v")}
        manque = [i for i, c in enumerate(cles) if c not in connus]
        for k in range(0, len(manque), PAQUET):
            lot = manque[k:k + PAQUET]
            for i, v in zip(lot, empreintes(url, [_phrase(faits[i]) for i in lot])):
                connus[cles[i]] = v
                db.execute("INSERT OR REPLACE INTO v VALUES (?, ?)", (cles[i], v.tobytes()))
            db.commit()
    finally:
        db.close()
    return [connus[c] for c in cles]


@functools.lru_cache(maxsize=64)
def _empreintes_questions(nv, questions):
    proc, url = demarrer(nv, processeur=True)
    try:
        return empreintes(url, [CONSIGNE + q for q in questions])
    finally:
        proc.kill()
        proc.wait(timeout=30)
        ctypes.WinDLL("kernel32").CloseHandle(proc.job)


def empreintes_cpu(faits):
    """Version légère (sans carte graphique) : empreintes des faits au processeur, puis le modèle est fermé. Sans le modèle, ne fait rien."""
    if not fichier_modele():
        return
    proc, url = demarrer(processeur=True)
    try:
        vecteurs_faits(url, faits)
    finally:
        proc.kill()
        proc.wait(timeout=30)
        ctypes.WinDLL("kernel32").CloseHandle(proc.job)


def proches(donnees, yt2md, faits, questions):
    """Pour chaque question : {id du fait: ressemblance}, au-dessus de SEUIL_QUESTION. Vide sans le modèle ou sans empreintes gardées.
    Lecture seule : les empreintes des faits viennent du cycle ; un fait trop récent n'est trouvé que par les mots."""
    rien = [{} for _ in questions]
    nv, fichier = Path(yt2md or ".") / "models" / "native-vision", Path(donnees).resolve() / "base" / "sens.sqlite"
    if not yt2md or not fichier.is_file() or not fichier_modele(nv):
        return rien
    try:
        db = sqlite3.connect(fichier.as_uri() + "?mode=ro", uri=True)
        try:
            connus = dict(db.execute("SELECT cle, v FROM v"))
        finally:
            db.close()
        # shortcut: tout est relu et comparé à chaque question, à garder en mémoire au-delà de 50 000 faits
        v = {f["id"]: array("f", connus[c]) for f in faits if (c := _cle(f)) in connus}
        if not v:
            return rien
        with _verrou:
            vq = _empreintes_questions(nv, tuple(questions))
        return [{i: s for i, x in v.items() if (s := proche(q, x)) >= SEUIL_QUESTION} for q in vq]
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error, subprocess.SubprocessError):
        return rien


def classer(yt2md, question, faits, calculer=True):
    """{id: note} pour ces quelques faits, du plus utile à la question au moins utile ; None sans le modèle, {} si ce n'est pas (encore) calculé.
    Environ 6 s au processeur. Une demande plus récente annule celles qui attendent."""
    nv = Path(yt2md or ".") / "models" / "native-vision"
    if not yt2md or not question.strip() or not faits or not fichier_modele(nv, DOSSIER_CLASSEMENT, CLASSEMENT):
        return None
    cle = (question, tuple((f["id"], f["texte"]) for f in faits))
    if cle in _notes or not calculer:
        return _notes.get(cle, {})
    _demande[0] += 1
    moi = _demande[0]
    with _verrou_notes:
        if cle in _notes or moi != _demande[0]:
            return _notes.get(cle, {})
        try:
            proc, url = demarrer(nv, processeur=True, classement=True)
            try:
                req = requete(url, "/v1/rerank", {"query": question, "documents": [texte(f)[:1500] for f in faits]})
                with C.ouvrir_local(req, timeout=40) as r:  # PC trop lent : l'ordre d'avant reste
                    notes = {faits[d["index"]]["id"]: float(d["relevance_score"]) for d in json.load(r)["results"]}
            finally:
                proc.kill()
                proc.wait(timeout=30)
                ctypes.WinDLL("kernel32").CloseHandle(proc.job)
        except (OSError, RuntimeError, ValueError, KeyError, IndexError, TypeError, subprocess.SubprocessError):
            return {}
        if len(notes) != len(faits):
            return {}
        while len(_notes) >= 64:
            _notes.pop(next(iter(_notes)))
        _notes[cle] = notes
        return notes


class Index:
    """Faits de la base et du lot en cours, pour trouver le plus proche d'un nouveau fait."""

    @classmethod
    def ouvrir(cls, en_plus=()):
        url = serveur()
        if not url:
            return None
        ix = cls()
        ix.url, ix.verrou = url, threading.Lock()
        try:
            ix.faits = C.lire(C.base() / "faits.jsonl") + [{**f, "id": "même lot"} for f in en_plus]
            ix.v = vecteurs_faits(url, ix.faits)
        except (OSError, ValueError, KeyError, sqlite3.Error):
            return None  # modèle en panne : tout est vérifié, comme sans lui
        return ix

    def voisin(self, f):
        """(score, fait le plus proche) ; le fait demandé entre ensuite dans l'index, pour les suivants du même lot."""
        # shortcut: tout est comparé un par un, environ 0,1 s pour 5 000 faits ; un vrai index au-delà de 50 000
        try:
            v = empreintes(self.url, [texte(f)])[0]
        except (OSError, ValueError, KeyError):
            return 0.0, None
        with self.verrou:
            i = max(range(len(self.v)), key=lambda k: proche(v, self.v[k]), default=None)
            res = (proche(v, self.v[i]), self.faits[i]) if i is not None else (0.0, None)
            self.faits.append({**f, "id": "même lot"})
            self.v.append(v)
        return res


def test():
    from unittest.mock import patch as sans
    with sans.object(C, "nv", side_effect=RuntimeError("moteur absent")):
        assert fichier_modele() is None  # moteur pas encore installé : jamais une panne
    # même clé à l'écriture et à la lecture : un fait calculé n'est plus « manquant », et un fait commun traduit garde celle de l'original
    import tempfile
    un, commun = {"id": "F1", "sujet": "S", "texte": "a"}, {"id": "C1", "sujet": "S", "texte": "traduit", "original": "b", "commune": True}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d, sans.object(C, "base", lambda: Path(d)), \
            sans.dict(globals(), fichier_modele=lambda *a: "x", empreintes=lambda u, t: [array("f", [1.0]) for _ in t]):
        assert len(manquants([un, commun])) == 2
        vecteurs_faits("x", [un, commun])
        assert not manquants([un, {**commun, "texte": "autre traduction"}]) and len(manquants([{**un, "texte": "c"}])) == 1
    """Le plafond de mémoire du job Windows : places des champs, puis un vrai programme qui dépasse le plafond échoue, sans plafond il passe."""
    assert ctypes.sizeof(_Limites) == 144 and _Limites.drapeaux.offset == 16 and _Limites.memoire_job.offset == 120
    code = "x = bytearray(400 * 2**20); x[::4096] = b'1' * len(x[::4096]); print('ok')"

    def lancer(plafond):
        p = subprocess.Popen([sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        job = lier(p, plafond)
        sortie = p.communicate(timeout=60)[0]
        ctypes.WinDLL("kernel32").CloseHandle(job)
        return b"ok" in sortie
    assert lancer(None) and lancer(1.5) and not lancer(0.25)  # 400 Mo : passe sans plafond et sous 1,5 Go, échoue sous 0,25 Go

    class Faux:  # Windows refuse d'attacher ce processus (prise invalide) : exigée, le processus est arrêté et l'erreur est claire
        _handle, tue = 0, False

        def kill(self):
            self.tue = True
    faux = Faux()
    try:
        lier(faux, 1, exigee=True)
    except OSError as e:
        assert faux.tue and "arrêté" in str(e)
    else:
        raise AssertionError("moteur sans limite accepté")
    CLES["http://127.0.0.1:1"] = "cle"  # chaque appel au moteur porte sa clé, et seulement la sienne
    assert requete("http://127.0.0.1:1", "/x", {}).get_header("Authorization") == "Bearer cle" and requete("http://127.0.0.1:2", "/x").get_header("Authorization") is None
    CLES.clear()
    # clé dans un fichier du dossier de données (pas sur la ligne de commande), réservé au compte courant, effacé même si le moteur ne démarre pas
    import tempfile
    from types import SimpleNamespace
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as d:
        garde, os.environ["CYCLE_DONNEES"] = os.environ.get("CYCLE_DONNEES"), d
        try:
            demandes = []
            calcul = lambda url, textes: demandes.append(textes) or [_unite([len(t), 1, .1]) for t in textes]  # noqa: E731
            with patch.dict(globals(), empreintes=calcul, GARDES_PAGES=20):
                un = empreintes_gardees("u", ["a", "bb", "a"])
                assert un == calcul("u", ["a", "bb", "a"]) and demandes.pop(0) == ["a", "bb"], demandes
                demandes.clear()
                assert empreintes_gardees("u", ["bb", "ccc", "a"]) == [un[1], _unite([3, 1, .1]), un[0]] and demandes == [["ccc"]], "seul le morceau neuf est calculé"
                empreintes_gardees("u", [f"x{i}" for i in range(30)])
                db = sqlite3.connect(Path(d) / "pages_sens.sqlite")
                assert db.execute("SELECT count(*) FROM v").fetchone()[0] <= 20
                db.close()
                (Path(d) / "pages_sens.sqlite").write_bytes(b"abime" * 1000)
                assert empreintes_gardees("u", ["a"]) == [un[0]], "fichier abîmé : calculé"
                empreintes_gardees("u", ["a"])
                demandes.clear()
                assert empreintes_gardees("u", ["a"]) == [un[0]] and not demandes, "puis refait"
                (Path(d) / "pages_sens.sqlite").unlink()
            cle, f = cle_fichier()
            assert f.parent == Path(d) / "moteur_cles" and f.read_text(encoding="ascii").strip() == cle and len(cle) >= 32
            if sys.platform == "win32":
                droits = subprocess.run(["icacls", str(f)], capture_output=True, text=True, errors="replace").stdout
                assert not any(x in droits for x in ("Everyone", "BUILTIN\\Users", "Authenticated Users")), droits
            f.unlink()
            lances = []

            class FauxProc:
                _handle = 0

                def __init__(self, cmd, **k):
                    lances.append(cmd)

                def kill(self):
                    pass
            ok_icacls = SimpleNamespace(returncode=0, stdout="")
            with patch.object(subprocess, "Popen", FauxProc), patch.object(subprocess, "run", return_value=ok_icacls), patch.object(sys.modules[__name__], "fichier_modele", lambda *a, **k: Path("m.gguf")):
                try:
                    demarrer(Path(d) / "nv", processeur=True)
                except OSError:
                    pass
                else:
                    raise AssertionError("moteur sans limite accepté")
            assert "--api-key-file" in lances[0] and "--api-key" not in lances[0] and not list((Path(d) / "moteur_cles").glob("*.cle"))
            # droits refusés (icacls en échec, ou erreur de chmod) : aucune clé écrite, aucun moteur lancé, message clair
            for faux_run in (patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=5, stdout="")), patch.object(subprocess, "run", side_effect=OSError("introuvable")),
                             patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("icacls", 20)), patch.object(os, "chmod", side_effect=OSError("refusé"))):
                avant = len(lances)
                with faux_run, patch.object(subprocess, "Popen", FauxProc), patch.object(sys, "platform", "linux" if faux_run.attribute == "chmod" else "win32"):
                    try:
                        cle_fichier()
                    except OSError as e:
                        assert "réserver" in str(e) and "rien n'est écrit" in str(e), e
                    else:
                        raise AssertionError("fichier de clé laissé sans droits")
                assert len(lances) == avant and not list((Path(d) / "moteur_cles").glob("*.cle"))
            with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=5, stdout="")), patch.object(subprocess, "Popen", FauxProc):
                try:
                    demarrer(Path(d) / "nv", processeur=True)
                except OSError:
                    assert len(lances) == avant  # le moteur n'est pas lancé
                else:
                    raise AssertionError("moteur lancé avec une clé lisible par d'autres")
            if sys.platform != "win32":
                cle, f = cle_fichier()
                assert f.stat().st_mode & 0o777 == 0o600
        finally:
            os.environ.pop("CYCLE_DONNEES") if garde is None else os.environ.update(CYCLE_DONNEES=garde)
    print("sens.py : test ok")


if __name__ == "__main__":
    test()
