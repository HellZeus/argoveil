"""Recherche « par le sens » (Qwen3-Embedding 0.6B) : deux phrases de même sens sont proches même sans les mêmes mots.
Facultatif : sans le modèle (610 Mo, à télécharger dans Réglages) ou sur une petite carte graphique, serveur() renvoie None et
chaque appelant garde sa méthode par les mots. Pour une question de la personne, proches() le lance au processeur, sur toutes les machines,
même pendant un jeu, puis le ferme. Les empreintes des faits sont gardées dans base\\sens.sqlite (effaçable : refait tout seul)."""
import atexit
import ctypes
import functools
import hashlib
import json
import math
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.request
from array import array
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402

MODELE, DOSSIER = "Qwen3-Embedding-0.6B-Q8_0.gguf", "qwen3-embedding-0.6b"  # DOSSIER = identifiant du catalogue
CONSIGNE = "Instruct: Trouve les passages de notre documentation qui répondent à la question\nQuery: "
PAQUET = 32
SEUIL_QUESTION = 0.5  # mesuré sur 62 questions : en dessous, seulement des faits sans rapport
_etat = {"essai": False, "url": None, "proc": None}
_verrou = threading.Lock()


def fichier_modele(nv=None):
    modeles = (nv or C.nv()) / "models"
    return next((p for p in (modeles / DOSSIER / MODELE, modeles / MODELE) if p.is_file()), None)


def lier(proc):
    """Windows ferme le modèle si notre programme est coupé net : sans cela il resterait ouvert."""
    k = ctypes.WinDLL("kernel32")
    k.CreateJobObjectW.restype = ctypes.c_void_p
    job, regles = ctypes.c_void_p(k.CreateJobObjectW(None, None)), (ctypes.c_uint32 * 36)()  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, 144 octets
    regles[4] = 0x2000  # KILL_ON_JOB_CLOSE ; la prise « job » reste ouverte tant que notre programme vit
    k.SetInformationJobObject(job, 9, regles, ctypes.sizeof(regles))
    k.AssignProcessToJobObject(job, ctypes.c_void_p(int(proc._handle)))
    return job


def demarrer(nv=None, processeur=False):
    nv = nv or C.nv()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    # petit contexte : il tourne à côté de Qwen sur la même carte
    proc = subprocess.Popen([str(nv / "bin" / "llama-server.exe"), "-m", str(fichier_modele(nv)), "--embedding", "--pooling", "last",
                             "--host", "127.0.0.1", "--port", str(port), *(("-ngl", "0", "--device", "none") if processeur else ("-ngl", "99")), "-c", "2048", "-np", "2", "-b", "1024", "-ub", "1024", "-lv", "0"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    proc.job = lier(proc)
    url = f"http://127.0.0.1:{port}"
    for _ in range(600):
        if proc.poll() is not None:
            raise RuntimeError("le modèle de sens s'est arrêté au chargement")
        try:
            urllib.request.urlopen(url + "/health", timeout=1)
            return proc, url
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise TimeoutError("modèle de sens trop long à charger")


def serveur():
    """Adresse du modèle de sens, lancé une seule fois par étape ; None s'il manque, si la carte est petite ou s'il ne démarre pas."""
    with _verrou:
        if not _etat["essai"]:
            _etat["essai"] = True
            if fichier_modele() and C.grande_carte():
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
        _etat.update(essai=False, url=None, proc=None)


atexit.register(fermer)


def empreintes(url, textes):
    """Une liste de nombres par texte, ramenée à la longueur 1."""
    res = []
    for i in range(0, len(textes), PAQUET):
        req = urllib.request.Request(url + "/v1/embeddings", json.dumps({"input": textes[i:i + PAQUET]}).encode("utf-8"),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            for d in sorted(json.load(r)["data"], key=lambda d: d["index"]):
                n = math.hypot(*d["embedding"]) or 1.0
                res.append(array("f", (x / n for x in d["embedding"])))
    return res


def proche(a, b):
    """De 0 (rien à voir) à 1 (même sens)."""
    return math.sumprod(a, b)


def texte(f):
    return f"{f.get('sujet', '')} : {f.get('texte', '')}"


def vecteurs_faits(url, faits):
    """Empreintes des faits, gardées dans base\\sens.sqlite : seuls les nouveaux faits sont calculés."""
    cles = [hashlib.sha1(texte(f).encode("utf-8")).hexdigest() for f in faits]
    db = sqlite3.connect(C.base() / "sens.sqlite")
    try:
        db.execute("CREATE TABLE IF NOT EXISTS v (cle TEXT PRIMARY KEY, v BLOB)")
        connus = {c: array("f", v) for c, v in db.execute("SELECT cle, v FROM v")}
        manque = [i for i, c in enumerate(cles) if c not in connus]
        for k in range(0, len(manque), PAQUET):
            lot = manque[k:k + PAQUET]
            for i, v in zip(lot, empreintes(url, [texte(faits[i]) for i in lot])):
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
        v = {f["id"]: array("f", connus[c]) for f in faits if (c := hashlib.sha1(texte(f).encode("utf-8")).hexdigest()) in connus}
        if not v:
            return rien
        with _verrou:
            vq = _empreintes_questions(nv, tuple(questions))
        return [{i: s for i, x in v.items() if (s := proche(q, x)) >= SEUIL_QUESTION} for q in vq]
    except (OSError, RuntimeError, ValueError, KeyError, sqlite3.Error, subprocess.SubprocessError):
        return rien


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
