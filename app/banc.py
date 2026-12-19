"""Banc d'essai : mesure chaque modèle candidat sur cette machine et choisit le meilleur compromis.

Contrat : BANC_FORMAT.md. Pour chaque modèle : llama-server démarré, 10 faits (vitesse + précision + citations
exactes), 10 images de la vidéo d'épreuve (vitesse + lecture du texte à l'écran, par groupes de 3, 5 et 8),
serveur arrêté. Avant : encodage de la vidéo par la carte graphique (h264_nvenc) contre le processeur (libx264).

Arrêt à tout moment (arbre tué) : resultats.json est écrit en une fois après chaque mesure, jamais à moitié.
Relancé, le banc garde ce qui est mesuré et ne refait que le manquant (un modèle en erreur est refait).
"""
import base64
import html.parser
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unicodedata
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
for _d in (ICI, ICI.parent / "cycle", ICI / "epreuve"):  # -I n'ajoute pas le dossier du script
    sys.path.insert(0, str(_d))
import connaissances as C  # noqa: E402  (ecrire_atomique)
import fabriquer_video  # noqa: E402
import qwen_doc  # noqa: E402  (citation_ok)
import qwen_tri  # noqa: E402  (brut : question texte à Qwen)
import qwen_verif  # noqa: E402  (CONSIGNE : la même consigne que la vraie vérification)

try:
    import machine
except ImportError:  # l'autre module n'est pas encore là : repli plus bas
    machine = None

SEUIL_PRECISION = 0.7   # en dessous, le modèle est refusé même s'il est rapide
ECART_EGAL = 0.05       # deux précisions à moins de 5 points sont jugées égales : on prend alors le plus léger, puis le plus rapide
REELLE = Path(__file__).resolve().parent / "epreuve" / "reelle.json"
NOMS_REEL = {"reel_images": "lecture des images réelles", "reel_verif": "accord de vérification réel", "reel_tri": "rappel du tri réel"}
# Seuils de l'épreuve réelle, calés sur les mesures du 14/12/2026 (RTX 2080 Ti 11 Go, 15 groupes d'images, 8 faits (6 depuis la 0.9.31 : deux pages avaient changé), 8 tris ; BANC_FORMAT.md) :
#   9B Q4 : moyenne 0,74 (images 0,73, vérification 1,00, tri 0,50) ; 9B Q3 0,67 ; 4B Q4 0,57 ; MiniCPM 0,50 ; Gemma 0,47 ; 4B IQ3 0,41.
# Moyenne : 0,65 = milieu entre le 9B Q4 (0,74) et le 4B Q4 (0,57), le meilleur des refusés. Le 9B Q3 (0,67) passe mais, à plus de 5 points du Q4, perd.
# Planchers par partie (la moyenne ne doit pas cacher une partie ratée) : entre le pire refusé et le pire accepté de chaque partie.
SEUIL_PRECISION_REEL = 0.65
SEUIL_REEL = {"reel_images": 0.5, "reel_verif": 0.6, "reel_tri": 0.25}  # 4B IQ3 : images 0,36 et vérification 0,38 ; MiniCPM : tri 0,12
SEUIL_SON = 0.5        # mots justes minimum (la voix de synthèse est plus dure à transcrire qu'une vraie voix)
GROUPES = (3, 5, 8)
GROUPE_DEFAUT = 5
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
EPREUVE = ICI / "epreuve"


# ---------- jeu d'épreuve ----------
class _Texte(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.morceaux = []

    def handle_data(self, d):
        if d.strip():
            self.morceaux.append(d.strip())


def charger_faits():
    """(faits, texte_de_la_page) : la page sans balises, une ligne par phrase de bloc."""
    d = json.loads((EPREUVE / "faits.json").read_text(encoding="utf-8"))
    p = _Texte()
    p.feed((EPREUVE / d["page"]).read_text(encoding="utf-8"))
    return d["faits"], "\n".join(p.morceaux)


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip().lower()


def citation_exacte(citation, attendue, page):
    """Mot pour mot dans la page ET sur la phrase attendue (l'une contient l'autre)."""
    c, a = _norm(citation), _norm(attendue)
    return qwen_doc.citation_ok(citation, page) and (c in a or a in c)


def lecture_ok(reponse, attendu):
    """Le texte attendu est lu à l'écran (espaces et casse ignorés)."""
    return re.sub(r"\s+", "", str(attendu)).lower() in re.sub(r"\s+", "", str(reponse)).lower()


# ---------- llama-server ----------
def trouver_serveur(dossier_modeles):
    """llama-server.exe : CYCLE_LLAMA, puis à côté des modèles, puis celui du lecteur de vidéos, puis le PATH."""
    dm = Path(dossier_modeles)
    yt = os.environ.get("CYCLE_YT2MD")
    cands = [os.environ.get("CYCLE_LLAMA"), dm / "bin" / "llama-server.exe", dm.parent / "bin" / "llama-server.exe",
             Path(yt) / "models" / "native-vision" / "bin" / "llama-server.exe" if yt else None, shutil.which("llama-server")]
    for c in cands:
        if c and Path(c).is_file():
            return str(c)
    raise FileNotFoundError("llama-server.exe introuvable")


def est_yeux(f):
    """Fichier « yeux » (projecteur d'images) : facultatif."""
    return f.get("role_fichier") == "images" or "mmproj" in f["nom"].lower()


def taille_go(entree):
    """Taille à télécharger en Go : somme des fichiers, « yeux » compris."""
    fs = entree.get("fichiers", [])
    if fs and all(f.get("taille") for f in fs):
        return round(sum(f["taille"] for f in fs) / 1e9, 2)
    return round(float(entree.get("taille_go", 0)), 2)  # shortcut: tailles des fichiers absentes, le total du catalogue sert


def trouver_fichiers(entree, dossier_modeles):
    """(modèle .gguf, projecteur d'images ou None) : <dossier>\\<id>\\<nom> d'abord, puis <dossier>\\<nom>."""
    modele = projecteur = None
    for f in entree.get("fichiers", []):
        p = next((q for q in (Path(dossier_modeles) / entree["id"] / f["nom"], Path(dossier_modeles) / f["nom"]) if q.is_file()), None)
        if p is None:
            raise FileNotFoundError(f"fichier du modèle absent : {f['nom']}")
        if est_yeux(f):
            projecteur = p
        elif f["nom"].lower().endswith(".gguf"):
            modele = p
    if modele is None:
        raise FileNotFoundError("aucun fichier .gguf dans le modèle")
    return modele, projecteur


def demarrer(binaire, modele, projecteur=None, env_gpu=None):
    """Même lancement que qwen_tri.demarrer, avec les fichiers donnés. Renvoie (processus, url)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cmd = [binaire, "-m", str(modele), "--host", "127.0.0.1", "--port", str(port), "-ngl", "99", "-fa", "on",
           "-c", "16384", "-np", "1", "--reasoning", "off", "--jinja", "-lv", "0"]
    if projecteur:
        cmd += ["--mmproj", str(projecteur)]
    if env_gpu:
        cmd += ["-dev", "CUDA0"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=SANS_FENETRE,
                            env={**os.environ, **env_gpu} if env_gpu else None)
    import moteur_video
    moteur_video.lier(proc)  # Argoveil fermé pendant l'essai : le modèle se ferme avec lui
    url = f"http://127.0.0.1:{port}"
    debut = time.time()
    try:
        while time.time() - debut < 300:
            if proc.poll() is not None:
                raise RuntimeError("le modèle s'est arrêté au chargement")
            try:
                urllib.request.urlopen(url + "/health", timeout=1)
                return proc, url
            except Exception:
                time.sleep(1)
        raise TimeoutError("modèle trop long à charger")
    except BaseException:
        proc.kill()
        raise


def decrire_images(url, images, taille):
    """Envoie les images par groupes de `taille`. Renvoie le nombre de textes bien lus."""
    bons = 0
    for i in range(0, len(images), taille):
        groupe = images[i:i + taille]
        contenu = [{"type": "text", "text": f"{len(groupe)} images, numérotées. Pour chacune, recopie mot pour mot le texte "
                    'affiché à l\'écran. Réponds en JSON seulement : {"textes": ["...", "..."]} (un texte par image, dans l\'ordre).'}]
        for n, (p, _) in enumerate(groupe, 1):
            contenu += [{"type": "text", "text": f"Image {n} :"},
                        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(Path(p).read_bytes()).decode()}}]
        corps = {"messages": [{"role": "user", "content": contenu}], "temperature": 0.2, "max_tokens": 600,
                 "response_format": {"type": "json_object"}}
        req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(corps).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=600) as r:
            rep = json.load(r)["choices"][0]["message"]["content"]
        try:
            textes = json.loads(rep).get("textes", [])
        except (ValueError, AttributeError):
            textes = []
        for n, (_, attendu) in enumerate(groupe):
            bons += n < len(textes) and lecture_ok(textes[n], attendu)
    return bons


# ---------- épreuve réelle (reelle.json) : vraies vidéos publiques, vraies pages web ----------
# Le corrigé ne contient que des identifiants, des instants, des adresses et des mots courts. Les vidéos et les pages sont
# téléchargées ici, chez l'utilisateur, puis effacées. Ce qui n'est plus disponible est sauté et noté.
def _ytdlp():
    try:
        p = C.ytdlp()
        if p.is_file():
            return [str(p)]
    except RuntimeError:
        pass
    if shutil.which("yt-dlp"):
        return [shutil.which("yt-dlp")]
    raise FileNotFoundError("yt-dlp introuvable")


def telecharger_video(identifiant, dossier):
    """Image seule (sans son), 720 lignes au plus : la vidéo sert à extraire des images, rien d'autre."""
    cmd = _ytdlp() + ["--no-playlist", "--no-warnings", "--retries", "2", "-f", "bv*[ext=mp4][height<=720]/b[ext=mp4][height<=720]/bv*[height<=720]/b",
                      "-o", str(Path(dossier) / f"{identifiant}.%(ext)s")]
    yt = os.environ.get("CYCLE_YT2MD")
    node = Path(yt).parent / "node" / "node.exe" if yt else None
    if node and node.is_file():  # moteur JavaScript de YouTube, s'il est installé à côté (comme le moteur d'analyse)
        cmd += ["--js-runtimes", f"node:{node}"]
    r = subprocess.run(cmd + ["https://www.youtube.com/watch?v=" + identifiant], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=900, creationflags=SANS_FENETRE)
    trouves = sorted(Path(dossier).glob(f"{identifiant}.*"))
    if r.returncode or not trouves:
        raise RuntimeError((r.stderr.strip().splitlines() or ["téléchargement impossible"])[-1][:150])
    return trouves[0]


def preparer_reelle(dossier, ffmpeg):
    """Contexte de l'épreuve réelle : images extraites des vidéos et pages lues. None si le corrigé est absent.
    ctx["notes"] : tout ce qui a été sauté. ctx["octets"] : place prise (vidéos et images) avant effacement."""
    if not REELLE.is_file():
        return None
    d = json.loads(REELLE.read_text(encoding="utf-8"))
    debut, notes, videos, groupes = time.perf_counter(), [], {}, []
    for v in dict.fromkeys(g["v"] for g in d["groupes"]):
        try:
            videos[v] = telecharger_video(v, dossier)
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            notes.append(f"vidéo {v} sautée : {e}"[:200])
    for n, g in enumerate(d["groupes"]):
        if g["v"] not in videos:
            continue
        try:
            chemins = []
            for ms in g["ms"]:
                p = Path(dossier) / f"{g['v']}_{ms}.jpg"
                if not p.is_file():
                    fabriquer_video._ffmpeg(ffmpeg, ["-ss", f"{ms / 1000:.3f}", "-i", str(videos[g["v"]]), "-frames:v", "1",
                                                     "-vf", "scale=640:-2", "-q:v", "3", str(p)])
                chemins.append(p)
            groupes.append({"v": g["v"], "ms": g["ms"], "images": chemins, "mots": g["mots"]})
        except (OSError, RuntimeError, subprocess.SubprocessError) as e:
            notes.append(f"groupe {n} sauté : {e}"[:200])
    octets = sum(p.stat().st_size for p in Path(dossier).iterdir() if p.is_file())
    web, faits = {}, []
    for f in d["faits"]:
        for u in f["pages"]:
            if u not in web:
                try:
                    web[u] = qwen_doc.telecharger(u)
                except (OSError, ValueError):
                    web[u] = None
        if all(web[u] is not None for u in f["pages"]):  # les pages illisibles à la mesure ne sont pas dans la liste
            faits.append(f)
        else:
            notes.append(f"fait « {f['sujet'][:40]} » sauté : une page n'est plus lisible")
    if not groupes:
        notes.append("aucun groupe d'images : lecture et tri réels sautés")
    tri = [a for a in d["tri"] if a["v"] in {g["v"] for g in groupes}]  # un tri dont la vidéo manque est sauté, pas raté
    return {"groupes": groupes, "faits": faits, "tri": tri, "web": web, "notes": notes,
            "octets": octets, "s_preparation": round(time.perf_counter() - debut, 1)}


def mots_ecran(obs):
    """Mots de 4 signes et plus du texte lu à l'écran (même découpe que le corrigé)."""
    t = (obs or {}).get("screenText") or []
    return {w for x in (t if isinstance(t, list) else [t]) for w in re.findall(r"[a-z0-9]{4,}", str(x).lower())}


CONSIGNE_IMAGES = ("Tu documentes uniquement ce qui est visible dans une courte séquence vidéo, donnée sous forme de captures successives. "
                   "Réponds par un seul objet JSON : {\"title\": \"titre court\", \"visualDescription\": \"ce qu'on voit, en 2 phrases\", "
                   "\"screenText\": [\"inscription 1\", \"inscription 2\"], \"uncertainties\": []}. Regroupe les mots d'une même inscription dans "
                   "screenText, une seule fois par inscription (20 au plus). Recopie dans screenText uniquement les mots réellement lisibles à "
                   "l'écran, sans les traduire et sans inventer leur suite.")


def lire_groupe(url, images, instants=()):
    """Lecture d'un groupe d'images, même forme d'appel que le moteur d'analyse (consigne système, instants, température 0).
    Essai du 14/12 : cette forme sépare mieux les modèles que « recopie tout le texte » (4B Q4 0,71 -> 0,46 ; 9B 0,66 -> 0,72)."""
    contenu = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(Path(p).read_bytes()).decode()}} for p in images]
    contenu.append({"type": "text", "text": json.dumps({"observedFrameTimesMs": list(instants)}, ensure_ascii=False)})
    corps = {"messages": [{"role": "system", "content": CONSIGNE_IMAGES}, {"role": "user", "content": contenu}], "max_tokens": 1024,
             "temperature": 0.0, "top_p": 0.8, "top_k": 20, "repeat_penalty": 1.1, "response_format": {"type": "json_object"}}
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(corps).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        rep = json.load(r)["choices"][0]["message"]["content"]
    try:
        d = json.loads(rep)
        return d if isinstance(d, dict) else {}
    except ValueError:
        return {}


def statut_fait(serveur, f, web):
    """Statut que le vrai code de vérification (qwen_verif.chercher_preuves) donne au fait, sur les pages de la liste."""
    def lire(u):
        if web.get(u) is None:
            raise OSError("page illisible")
        return web[u]
    vrai = C.recherche_web, qwen_doc.telecharger, qwen_verif.sens.serveur
    qwen_verif.sens.serveur = lambda: None  # mêmes conditions pour tous les modèles, sans réseau
    C.recherche_web, qwen_doc.telecharger = (lambda *a, **k: [{"url": u} for u in f["pages"]]), lire
    try:
        return qwen_verif.chercher_preuves(serveur, {"sujet": f["sujet"][:120], "texte": f["texte"]}, f, [])["statut"]
    finally:
        C.recherche_web, qwen_doc.telecharger, qwen_verif.sens.serveur = vrai


def md_tri(lectures):
    """Analyse minimale par vidéo (images et texte lu à l'écran, comme le vrai md) : {video: texte}."""
    mn = lambda ms: f"{ms // 1000 // 60:02}:{ms // 1000 % 60:02}"  # noqa: E731
    sortie = {}
    for v in dict.fromkeys(g["v"] for g, _ in lectures):
        gs = sorted((g["ms"][0], o) for g, o in lectures if g["v"] == v)
        ec = [f"- {mn(m)} " + " | ".join(str(x) for x in o["screenText"]) for m, o in gs if isinstance(o.get("screenText"), list) and o["screenText"]]
        sortie[v] = "\n".join([f"# Analyse vidéo {v}", "", "## Images", ""] + [f"- {mn(m)} {o.get('visualDescription') or o.get('title') or ''}" for m, o in gs]
                              + (["", "## Texte lu à l'écran", ""] + ec if ec else [])) + "\n"
    return sortie


def essai_reel(url, reel, note=lambda t: None):
    """Les trois parties de l'épreuve réelle pour un serveur démarré avec les yeux. Renvoie les parts (0 à 1) mesurées."""
    res = {}
    if reel["groupes"]:
        note("lecture des images réelles")
        lectures = [(g, lire_groupe(url, g["images"], g["ms"])) for g in reel["groupes"]]
        res["reel_images"] = sum(len(set(g["mots"]) & mots_ecran(o)) / len(g["mots"]) for g, o in lectures if g["mots"]) / len(lectures)
        if reel["tri"]:
            note("tri réel")
            consigne = qwen_tri.CONSIGNE.replace("@BUTS@", "- outils-ia : Bien utiliser les assistants d'IA locaux.").replace("@THEMES@", "outils-ia|divers")
            faits = {}
            for v, texte in md_tri(lectures).items():
                f, _ = qwen_tri.lire_reponse(qwen_tri.brut(url, texte[:qwen_tri.MORCEAU], consigne))
                faits[v] = _norm(" ".join(f"{x.get('sujet', '')} {x.get('texte', '')}" for x in f))
            res["reel_tri"] = sum(all(_norm(m) in faits.get(a["v"], "") for m in a["mots"]) for a in reel["tri"]) / len(reel["tri"])
    if reel["faits"]:
        note("vérification réelle")
        res["reel_verif"] = sum(statut_fait(url, f, reel["web"]) == f["statut"] for f in reel["faits"]) / len(reel["faits"])
    return res


def essayer_modele(entree, ctx):
    """Mesure UN modèle (le vrai serveur). ctx : dossier_modeles, faits, page, images (+ reel, note). Renvoie les chiffres du contrat."""
    modele, projecteur = trouver_fichiers(entree, ctx["dossier_modeles"])
    proc, url = demarrer(trouver_serveur(ctx["dossier_modeles"]), modele, projecteur, ctx.get("env_gpu"))
    try:
        faits, page = ctx["faits"], ctx["page"]
        debut, bons, cites = time.perf_counter(), 0, 0
        for f in faits:
            texte = f"Fait : {f['fait']}\n\nExtrait de la page :\n{page}"
            try:
                d = json.loads(qwen_tri.brut(url, texte, qwen_verif.CONSIGNE))
            except ValueError:
                d = {}
            verdict = str(d.get("verdict", ""))
            bons += verdict == ("confirme" if f["vrai"] else "contredit")
            cites += citation_exacte(d.get("citation"), f["citation_attendue"], page)
        s_faits = time.perf_counter() - debut
        res = {"vitesse_faits_min": len(faits) / s_faits * 60, "precision": bons / len(faits),
               "precision_faits": bons / len(faits), "citations_exactes": cites / len(faits)}
        if projecteur and ctx["images"]:
            groupes = {}
            for t in GROUPES:
                debut = time.perf_counter()
                ok = decrire_images(url, ctx["images"], t)
                groupes[str(t)] = {"s": time.perf_counter() - debut, "ok": ok / len(ctx["images"])}
            g = groupes[str(GROUPE_DEFAUT)]
            # le texte à l'écran retrouvé compte dans la précision : moyenne des faits justes et du texte lu
            res.update(vitesse_images_min=len(ctx["images"]) / g["s"] * 60, lecture_images=g["ok"], groupes=groupes,
                       precision=(res["precision_faits"] + g["ok"]) / 2)
        res["precision_synth"] = res["precision"]
        # épreuve réelle : seulement si l'épreuve synthétique (premier filtre, rapide) est passée
        if ctx.get("reel") and res["precision_synth"] >= SEUIL_PRECISION:
            debut = time.perf_counter()
            reel = essai_reel(url, ctx["reel"], ctx.get("note") or (lambda t: None))
            if reel:  # la précision devient la moyenne des parties réelles mesurées
                res.update(reel, precision=sum(reel.values()) / len(reel), s_reel=round(time.perf_counter() - debut, 1))
        return res
    finally:
        proc.kill()
        proc.wait()


# ---------- son ----------
def _mots(t):
    t = unicodedata.normalize("NFD", str(t).lower())
    return re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c)))


def mots_justes(hypothese, reference):
    """Part des mots de la phrase dite qui se retrouvent dans la transcription (ordre ignoré)."""
    ref, hyp = _mots(reference), _mots(hypothese)
    return sum(1 for m in ref if m in hyp) / len(ref) if ref else 0.0


# Transcription par le moteur de son du lecteur de vidéos (YT2MD : Qwen3-ASR + aligneur), comme pour une vraie vidéo.
# (14/12 : l'appel « pipeline » de transformers échouait sur Qwen3-ASR ; ce moteur est celui qui marche en vrai.)
SCRIPT_SON = """import json, os, sys, time
from pathlib import Path
yt, asr, aligneur, wav = sys.argv[1:5]
sys.path.insert(0, str(Path(yt) / "worker"))
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
from runtime import LocalRuntime
cfg = {"device": "cuda:0", "asrModel": "essai", "asrCompile": False, "asrLanguage": "auto", "asrAlignerModel": "essai",
       "visionBackend": "llama_cpp", "modelsDir": str(Path(yt) / "models"), "cacheDir": os.environ.get("TEMP", ".")}
verrou = {"asr": {"path": asr, "revision": "essai", "modelId": "essai"},
          "aligner": {"path": aligneur, "revision": "essai", "modelId": "essai"}, "vision": {}}
rt = LocalRuntime(cfg, verrou)
rt.load("asr")
t = time.perf_counter()
r = rt.transcribe_many([Path(wav)])
print(json.dumps({"texte": " ".join(x.get("text", "") for x in r), "s": time.perf_counter() - t}, ensure_ascii=False))
"""


def essayer_son(entree, ctx):
    """Transcrit la voix de la vidéo d'épreuve avec le moteur de son du lecteur de vidéos (YT2MD)."""
    yt = os.environ.get("CYCLE_YT2MD")
    py = Path(yt) / ".venv" / "Scripts" / "python.exe" if yt else None
    if not py or not py.is_file():
        raise FileNotFoundError("Python du lecteur de vidéos introuvable (CYCLE_YT2MD)")
    dossier = Path(ctx["dossier_modeles"]) / entree["id"]
    aligneur = next((Path(ctx["dossier_modeles"]) / e["id"] for e in _catalogue() if e.get("role") == "son_alignement"), None)
    if not aligneur or not aligneur.is_dir():
        raise FileNotFoundError("aligneur de son absent (rôle son_alignement du catalogue)")
    r = subprocess.run([str(py), "-I", "-c", SCRIPT_SON, yt, str(dossier), str(aligneur), ctx["wav"]], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=900, creationflags=SANS_FENETRE,
                       env={**os.environ, **ctx.get("env_gpu", {})})
    if r.returncode:
        raise RuntimeError("transcription impossible : " + r.stderr.strip()[-200:])
    d = json.loads(r.stdout.strip().splitlines()[-1])
    return {"mots_justes": mots_justes(d["texte"], ctx["texte_dit"]), "vitesse_x": ctx["duree_audio"] / max(d["s"], 0.01)}


def choisir_son(modeles):
    """Un seul modèle : celui-là. Plusieurs : refus sous SEUIL_SON, puis le plus juste (à 5 points) le plus léger, puis le plus rapide."""
    bons = [m for m in modeles if not m.get("erreur")]
    if len(bons) == 1:
        return bons[0]["id"]
    bons = [m for m in bons if m["mots_justes"] >= SEUIL_SON]
    if not bons:
        return None
    top = max(m["mots_justes"] for m in bons)
    return min((m for m in bons if m["mots_justes"] >= top - ECART_EGAL), key=lambda m: (m.get("taille_go", 0), -m.get("vitesse_x", 0)))["id"]


# ---------- encodage ----------
def mesurer_encodage(video, ffmpeg, env_gpu=None):
    """Temps pour ré-encoder la vidéo d'épreuve (1920x1080) par la carte graphique et par le processeur."""
    def temps(codec):
        cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", video, "-vf", "scale=1920:1080", "-an", "-c:v", codec]
        if env_gpu and codec == "h264_nvenc":
            cmd += ["-gpu", "0"]
        cmd += ["-f", "null", "-"]
        t = time.perf_counter()
        r = subprocess.run(cmd, capture_output=True, timeout=600, creationflags=SANS_FENETRE,
                           env={**os.environ, **env_gpu} if env_gpu else None)
        return round(time.perf_counter() - t, 2) if r.returncode == 0 else None
    nv, cpu = temps("h264_nvenc"), temps("libx264")
    choix = "h264_nvenc" if nv is not None and (cpu is None or nv < cpu) else "libx264"
    return {"nvenc_s": nv, "cpu_s": cpu, "choix": choix}


# ---------- choix ----------
def _refus(m):
    """Raison du refus d'après les règles, ou None."""
    if m.get("erreur"):
        return m.get("raison") or "essai impossible"
    seuil = SEUIL_PRECISION_REEL if any(k in m for k in NOMS_REEL) else SEUIL_PRECISION  # épreuve réelle : moyenne des 3 parties
    if m.get("precision", 0) < seuil:
        return f"précision {m.get('precision', 0):.2f} sous {seuil}"
    if "precision_faits" in m and m["precision_faits"] < SEUIL_PRECISION:  # la moyenne ne doit pas cacher une vérification faible
        return f"vérification des faits {m['precision_faits']:.2f} sous {SEUIL_PRECISION}"
    if "lecture_images" in m and m["lecture_images"] < SEUIL_PRECISION:
        return f"lecture des images {m['lecture_images']:.2f} sous {SEUIL_PRECISION}"
    for cle, nom in NOMS_REEL.items():  # épreuve réelle : chaque partie compte, la moyenne ne doit pas en cacher une mauvaise
        if cle in m and m[cle] < SEUIL_REEL[cle]:
            return f"{nom} {m[cle]:.2f} sous {SEUIL_REEL[cle]}"
    return None


def choisir_groupe(m):
    """Taille de groupe la plus rapide sans perte de précision (à 5 points près) ; 5 si pas mesuré."""
    g = (m or {}).get("groupes")
    if not g:
        return {"choix": GROUPE_DEFAUT}
    meilleur = max(v["ok"] for v in g.values())
    t = min((k for k, v in g.items() if v["ok"] >= meilleur - ECART_EGAL), key=lambda k: g[k]["s"])
    return {**{k: round(v["s"], 2) for k, v in g.items()}, "choix": int(t)}


def choisir(resultats):
    """Règles sans IA : précision d'abord (refus sous 0,7) ; parmi les modèles à 5 points du meilleur, le plus léger à
    télécharger, puis le plus rapide."""
    ok = [m for m in resultats.get("modeles", []) if not _refus(m)]
    enc = (resultats.get("methodes", {}).get("encodage") or {}).get("choix") or "libx264"
    if not ok:
        return {"modele": None, "encodage": enc, "taille_groupe": GROUPE_DEFAUT, "par": "regles",
                "pourquoi": "Aucun modèle n'est assez précis sur cette machine (seuil 0,7 ; 0,65 à l'épreuve réelle)."}
    top = max(m["precision"] for m in ok)
    m = min((m for m in ok if m["precision"] >= top - ECART_EGAL),
            key=lambda m: (m.get("taille_go", 0), -m.get("vitesse_faits_min", 0)))
    taille = choisir_groupe(m)["choix"]
    son = ((resultats.get("son") or {}).get("choix"))
    return {"modele": m["id"], "encodage": enc, "taille_groupe": taille, "son": son, "par": "regles",
            "pourquoi": f"{m['id']} ({m.get('compression') or 'compression ?'}, {m.get('taille_go', '?')} Go) : précision "
                        f"{m['precision']:.2f}, {m.get('vitesse_faits_min', 0):.1f} faits/min ; encodage {enc} ; "
                        f"groupes de {taille} images" + (f" ; son {son}." if son else ".")}


def pour_ia(resultats):
    """Résumé court des mesures pour l'IA reliée ; elle répond par un JSON."""
    l = [f"Banc d'essai du {resultats.get('date', '?')}. Règle : la précision passe d'abord ; refus sous {SEUIL_PRECISION} "
         "(faits ou lecture des images) ; ensuite le plus rapide."]
    g = (resultats.get("machine") or {}).get("gpu") or []
    l.append("Carte graphique : " + (", ".join(f"{x.get('nom')} {x.get('vram_go')} Go" for x in g) or "aucune mesurée"))
    for m in resultats.get("modeles", []):
        r = _refus(m)
        l.append(f"- {m['id']} [{m.get('compression') or '?'}, {m.get('taille_go', '?')} Go à télécharger] : précision {m.get('precision', 0):.2f}, citations exactes {m.get('citations_exactes', 0):.2f}, "
                 f"{m.get('vitesse_faits_min', 0):.1f} faits/min, " +
                 (f"{m['vitesse_images_min']:.1f} images/min, lecture des images {m.get('lecture_images', 0):.2f}"
                  if "vitesse_images_min" in m else "images non mesurées") +
                 ("" if not any(k in m for k in NOMS_REEL) else " ; épreuve réelle : " + ", ".join(
                     f"{n} {m[k]:.2f}" for k, n in NOMS_REEL.items() if k in m)) + (f" -> REFUSÉ ({r})" if r else ""))
        if m.get("groupes"):
            l.append("  groupes d'images : " + ", ".join(f"{k}={v['s']:.0f}s/{v['ok']:.2f}" for k, v in m["groupes"].items()))
    for m in (resultats.get("son") or {}).get("modeles", []):
        l.append(f"- son {m['id']} [{m.get('taille_go', '?')} Go] : " + (f"mots justes {m['mots_justes']:.2f}, "
                 f"{m['vitesse_x']:.1f}x le temps réel" if not m.get("erreur") else "essai impossible"))
    e = (resultats.get("methodes") or {}).get("encodage") or {}
    l.append(f"Encodage : carte graphique {e.get('nvenc_s')} s, processeur {e.get('cpu_s')} s.")
    l.append('Réponds par un JSON seulement : {"modele": "<id>", "encodage": "h264_nvenc|libx264", '
             '"taille_groupe": 3|5|8, "son": "<id ou null>", "pourquoi": "une phrase"}. '
             "À précision égale (moins de 0,05), préfère le plus léger à télécharger.")
    return "\n".join(l)


def lire_choix_ia(texte, resultats):
    """Valide la réponse de l'IA : modèle mesuré et non refusé, encodage et taille connus. Sinon : règles."""
    try:
        d = json.loads(re.search(r"\{.*\}", texte, re.S).group(0))
        m = next(x for x in resultats["modeles"] if x["id"] == d["modele"])
        assert not _refus(m) and d["encodage"] in ("h264_nvenc", "libx264") and int(d["taille_groupe"]) in GROUPES
        return {"modele": d["modele"], "encodage": d["encodage"], "taille_groupe": int(d["taille_groupe"]),
                "son": d.get("son") if d.get("son") in {m["id"] for m in (resultats.get("son") or {}).get("modeles", [])} else None,
                "par": "ia", "pourquoi": str(d.get("pourquoi", ""))[:300]}
    except (AttributeError, ValueError, KeyError, StopIteration, AssertionError, TypeError):
        r = choisir(resultats)
        r["pourquoi"] = "Réponse de l'IA inutilisable, règles appliquées. " + r["pourquoi"]
        return r


# ---------- le banc ----------
def _catalogue():
    cat = ICI / "catalogue.json"
    return json.loads(cat.read_text(encoding="utf-8")) if cat.is_file() else []


def _candidats(mesure):
    if machine is not None:
        try:
            return machine.candidats(mesure)
        except Exception:
            pass
    cat = ICI / "catalogue.json"  # repli : tout le catalogue
    return json.loads(cat.read_text(encoding="utf-8")) if cat.is_file() else []


def _candidats_son(mesure):
    """Modèles de transcription du catalogue qui tiennent dans la carte graphique (tous si elle est inconnue)."""
    cat = ICI / "catalogue.json"
    liste = json.loads(cat.read_text(encoding="utf-8")) if cat.is_file() else []
    vram = max([g.get("vram_go", 0) for g in mesure.get("gpu", [])] or [0])
    return [e for e in liste if e.get("role") == "son_transcription" and (not vram or e.get("vram_min_go", 0) <= vram)]


def _mesurer():
    try:
        return machine.mesurer() if machine is not None else {}
    except Exception as e:
        return {"erreur": str(e)}


def fichier_resultats(dossier_essai):
    donnees = os.environ.get("CYCLE_DONNEES")
    return (Path(donnees) / "banc" if donnees else Path(dossier_essai)) / "resultats.json"


def lancer(dossier_modeles, dossier_essai, avance=lambda texte, fait, total: None, essayer_modele=None,
           candidats=None, mesurer_enc=None, sortie=None, essayer_son=None, candidats_son=None, preparer_reel=preparer_reelle,
           recommencer=False, mesure=None):
    """Voir BANC_FORMAT.md. essayer_modele(entree, ctx), mesurer_enc(video, ffmpeg) et preparer_reel(dossier, ffmpeg)
    (None : pas d'épreuve réelle) peuvent être remplacés (tests).
    candidats : entrées du catalogue (par défaut machine.candidats). sortie : chemin de resultats.json.
    candidats_son : modèles de son (par défaut ceux du catalogue) ; essayer_son(entree, ctx) remplaçable."""
    essayer_modele = essayer_modele or globals()["essayer_modele"]
    essayer_son = essayer_son or globals()["essayer_son"]
    sortie = Path(sortie) if sortie else fichier_resultats(dossier_essai)
    dossier_essai = Path(dossier_essai)
    dossier_essai.mkdir(parents=True, exist_ok=True)
    res = {"date": "", "machine": {}, "modeles": [], "methodes": {}, "choix": {}}
    if not recommencer and sortie.is_file():
        try:
            res.update(json.loads(sortie.read_text(encoding="utf-8")))
        except ValueError:
            pass  # fichier illisible : on repart de zéro
    res["machine"] = _mesurer() if mesure is None else mesure
    env_gpu = machine.env_gpu(res["machine"]) if machine is not None else {}
    liste = candidats if candidats is not None else _candidats(res["machine"])
    faits_deja = {m["id"] for m in res["modeles"] if not m.get("erreur")}
    a_faire = [e for e in liste if e["id"] not in faits_deja]
    sons = candidats_son if candidats_son is not None else _candidats_son(res["machine"])
    res.setdefault("son", {"modeles": [], "choix": None})
    sons_faits = {m["id"] for m in res["son"]["modeles"] if not m.get("erreur")}
    sons_a_faire = [e for e in sons if e["id"] not in sons_faits]
    total = 3 + len(a_faire) + len(sons_a_faire)  # préparation, encodage, épreuve réelle, puis un pas par modèle

    def ecrire():
        res["date"] = datetime.now().isoformat(timespec="seconds")
        res["choix"] = choisir(res)
        C.ecrire_atomique(sortie, json.dumps(res, ensure_ascii=False, indent=1))

    avance("Préparation de la vidéo d'épreuve", 0, total)
    dossier_video = Path(tempfile.mkdtemp(prefix="banc_", dir=dossier_essai))
    try:
        ffmpeg = fabriquer_video.trouver_ffmpeg()
        v = fabriquer_video.fabriquer(dossier_video, ffmpeg)
        images = fabriquer_video.extraire_images(v["video"], dossier_video, ffmpeg, v["segments"])
        if "encodage" not in res["methodes"]:
            avance("Encodage : carte graphique contre processeur", 1, total)
            res["methodes"]["encodage"] = (mesurer_enc(v["video"], ffmpeg) if mesurer_enc
                                            else mesurer_encodage(v["video"], ffmpeg, env_gpu))
            ecrire()
        faits, page = charger_faits()
        ctx = {"dossier_modeles": str(dossier_modeles), "faits": faits, "page": page, "images": images, "env_gpu": env_gpu}
        if a_faire and preparer_reel:
            avance("Épreuve réelle : vidéos publiques et pages web", 2, total)
            try:
                ctx["reel"] = preparer_reel(dossier_video, ffmpeg)
            except (OSError, ValueError) as e:  # corrigé illisible : épreuve synthétique seule
                res["reelle"] = {"notes": [f"épreuve réelle sautée : {e}"[:200]]}
            if ctx.get("reel"):
                r = ctx["reel"]
                res["reelle"] = {"notes": r["notes"], "groupes": len(r["groupes"]), "faits": len(r["faits"]), "tri": len(r["tri"]),
                                 "disque_mo": round(r["octets"] / 1e6), "s_preparation": r["s_preparation"]}
                ecrire()
        for i, entree in enumerate(a_faire, 3):
            avance(f"Essai de {entree.get('nom', entree['id'])}", i, total)
            ctx["note"] = lambda t, i=i, e=entree: avance(f"{e.get('nom', e['id'])} : {t}", i, total)
            res["modeles"] = [m for m in res["modeles"] if m["id"] != entree["id"]]
            try:
                m = {"id": entree["id"], **essayer_modele(entree, ctx)}
                m["raison"] = _refus(m) or "ok"
            except (OSError, RuntimeError, ValueError, TimeoutError) as e:
                m = {"id": entree["id"], "erreur": True, "precision": 0.0, "citations_exactes": 0.0, "vitesse_faits_min": 0.0,
                     "vitesse_images_min": 0.0, "raison": f"essai impossible : {e}"[:200]}
            m.update(compression=entree.get("compression"), taille_go=taille_go(entree))
            m["refuse"] = _refus(m) is not None
            res["modeles"].append(m)
            ok = [x for x in res["modeles"] if not _refus(x)]
            if ok:  # la taille de groupe vient du modèle choisi
                res["methodes"]["taille_groupe"] = choisir_groupe(next((x for x in ok if x["id"] == choisir(res)["modele"]), ok[0]))
            ecrire()
        if sons_a_faire:
            wav = dossier_video / "voix16k.wav"
            fabriquer_video._ffmpeg(ffmpeg, ["-i", v["video"], "-vn", "-ar", "16000", "-ac", "1", str(wav)])
            sctx = {"dossier_modeles": str(dossier_modeles), "wav": str(wav), "texte_dit": fabriquer_video.VOIX,
                    "duree_audio": fabriquer_video.DUREE, "voix": v["voix"], "env_gpu": env_gpu}
        for i, entree in enumerate(sons_a_faire, 3 + len(a_faire)):
            avance(f"Essai du son : {entree.get('nom', entree['id'])}", i, total)
            res["son"]["modeles"] = [m for m in res["son"]["modeles"] if m["id"] != entree["id"]]
            try:
                if not v["voix"]:
                    raise RuntimeError("pas de voix de synthèse sur cette machine")
                m = {"id": entree["id"], **essayer_son(entree, sctx)}
            except (OSError, RuntimeError, ValueError, TimeoutError) as e:
                m = {"id": entree["id"], "erreur": True, "raison": f"essai impossible : {e}"[:200]}
            m["taille_go"] = taille_go(entree)
            res["son"]["modeles"].append(m)
            res["son"]["choix"] = choisir_son(res["son"]["modeles"])
            ecrire()
        ecrire()
        avance("Banc terminé", total, total)
        return res
    finally:
        shutil.rmtree(dossier_video, ignore_errors=True)


# ---------- tests sans Qwen ni carte graphique : python -I banc.py test ----------
def _m(id_, prec, vit, lec=0.9, groupes=None):
    return {"id": id_, "precision": prec, "citations_exactes": prec, "vitesse_faits_min": vit, "vitesse_images_min": vit,
            "lecture_images": lec, **({"groupes": groupes} if groupes else {})}


def _tests():
    # 1. choisir : règles
    r = {"modeles": [_m("lent_precis", 0.95, 10), _m("rapide_imprecis", 0.5, 90), _m("presque", 0.93, 30),
                     _m("moyen_vite", 0.85, 80), _m("images_nulles", 0.99, 99, lec=0.2)],
         "methodes": {"encodage": {"choix": "h264_nvenc"}}}
    c = choisir(r)
    assert c["modele"] == "presque", c  # 0,93 est à 5 points du meilleur (0,95 : 0,99 est refusé pour ses images) et plus rapide
    assert c["encodage"] == "h264_nvenc" and c["par"] == "regles"
    assert [m["id"] for m in r["modeles"] if _refus(m)] == ["rapide_imprecis", "images_nulles"]
    assert choisir({"modeles": [_m("a", 0.4, 50)]})["modele"] is None
    assert choisir({"modeles": []})["encodage"] == "libx264"
    # taille de groupe : la plus rapide sans perte
    g = choisir_groupe(_m("x", .9, 1, groupes={"3": {"s": 30, "ok": 1.0}, "5": {"s": 20, "ok": 1.0}, "8": {"s": 15, "ok": 0.7}}))
    assert g["choix"] == 5, g
    assert choisir_groupe({})["choix"] == 5
    # 2. pour_ia + réponse de l'IA
    t = pour_ia(r)
    assert "presque" in t and "REFUSÉ" in t and "JSON" in t
    ia = lire_choix_ia('Voici : {"modele": "lent_precis", "encodage": "libx264", "taille_groupe": 8, "pourquoi": "précis"}', r)
    assert ia["par"] == "ia" and ia["modele"] == "lent_precis" and ia["taille_groupe"] == 8
    assert lire_choix_ia('{"modele": "rapide_imprecis", "encodage": "libx264", "taille_groupe": 5}', r)["par"] == "regles"
    assert lire_choix_ia("n'importe quoi", r)["par"] == "regles"
    # compression : à précision égale le plus léger ; nettement moins précis : refusé au profit du plus lourd
    q4, q3 = {**_m("q4", 0.92, 30), "taille_go": 5.7, "compression": "Q4_K_M"}, {**_m("q3", 0.90, 25), "taille_go": 4.4, "compression": "Q3_K_M"}
    assert choisir({"modeles": [q4, q3]})["modele"] == "q3"
    assert choisir({"modeles": [q4, {**q3, "precision": 0.80}]})["modele"] == "q4"
    assert "Q3_K_M, 4.4 Go" in choisir({"modeles": [q4, q3]})["pourquoi"] and "4.4 Go" in pour_ia({"modeles": [q4, q3]})
    # taille : le fichier « yeux » compte
    e = {"id": "x", "fichiers": [{"nom": "a.gguf", "taille": 4_000_000_000}, {"nom": "y.gguf", "taille": 1_000_000_000, "role_fichier": "images"}]}
    assert taille_go(e) == 5.0
    # son : un seul modèle, ou plusieurs (juste d'abord, puis léger)
    assert choisir_son([{"id": "s", "mots_justes": 0.1, "taille_go": 4}]) == "s"
    assert choisir_son([{"id": "gros", "mots_justes": 0.9, "taille_go": 4}, {"id": "petit", "mots_justes": 0.88, "taille_go": 1}]) == "petit"
    assert choisir_son([{"id": "gros", "mots_justes": 0.9, "taille_go": 4}, {"id": "petit", "mots_justes": 0.6, "taille_go": 1}]) == "gros"
    assert choisir_son([{"id": "a", "mots_justes": 0.2, "taille_go": 4}, {"id": "b", "mots_justes": 0.3, "taille_go": 1}]) is None
    assert mots_justes("Voici cinq commandes, d'abord", "Voici cinq commandes. D'abord, gamerule") == 5 / 6
    # 3. citations et lecture
    faits, page = charger_faits()
    assert len(faits) == 10 and sum(f["vrai"] for f in faits) == 5
    assert all(citation_exacte(f["citation_attendue"], f["citation_attendue"], page) for f in faits)
    assert not citation_exacte("Le réglage max-players vaut 50 par défaut.", faits[7]["citation_attendue"], page)
    assert lecture_ok("Le texte : /Time  Set Day", "/time set day") and not lecture_ok("rien", "/time set day")
    # 3b. épreuve réelle : corrigé sans donnée personnelle ni copie, parties mesurées avec de faux serveurs
    brut_reelle = REELLE.read_text(encoding="utf-8")
    d = json.loads(brut_reelle)
    assert 12 <= len(d["groupes"]) <= 15 and 6 <= len(d["faits"]) <= 10 and d["tri"]
    assert all(len(g["ms"]) == 5 and g["mots"] and re.fullmatch(r"[\w-]{11}", g["v"]) for g in d["groupes"])
    assert all(f["statut"] in ("verifie", "probable", "non_verifie", "conflit") and f["pages"] for f in d["faits"])
    assert not re.search(r"[A-Za-z]:\\\\|" + "|".join(["ast" + "umee", "the" + "he", "dyl" + "an"]), brut_reelle, re.I), "donnée personnelle dans le corrigé"
    assert mots_ecran({"screenText": ["Hello Q3_K_M GB", "claim-lens"]}) == {"hello", "claim", "lens"} and mots_ecran(None) == set()
    g1 = ({"v": "v1", "ms": [5000, 6000]}, {"title": "t", "visualDescription": "page", "screenText": ["claimlens rag", "x"]})
    assert "## Texte lu à l'écran" in md_tri([g1])["v1"] and "00:05 claimlens rag | x" in md_tri([g1])["v1"]
    page = "Le fichier Q3_K_M fait 4.77 GB sur le dépôt officiel du projet."
    brut0, vrai_lire = qwen_tri.brut, globals()["lire_groupe"]
    qwen_tri.brut = lambda u, t, c, *_: json.dumps({"verdict": "confirme", "citation": "Le fichier Q3_K_M fait 4.77 GB sur le dépôt", "raison": "ok", "fait_dit": "", "page_dit": "", "oppose": False})
    try:
        assert statut_fait("x", {"sujet": "s", "texte": "Q3_K_M 4.77 GB", "pages": ["https://a.test/1"]}, {"https://a.test/1": page}) == "probable"
        assert statut_fait("x", {"sujet": "s", "texte": "Q3_K_M 4.77 GB", "pages": ["https://a.test/1"]}, {"https://a.test/1": None}) == "non_verifie"
        assert C.recherche_web.__name__ == "recherche_web"  # remis en place après l'essai
        # essai_reel : la lecture, le tri et la vérification donnent des parts entre 0 et 1
        globals()["lire_groupe"] = lambda url, imgs, ms=(): {"title": "t", "visualDescription": "d", "screenText": ["claimlens rag pipeline"]}
        reel = {"groupes": [{"v": "v1", "ms": [1000], "images": [], "mots": ["claimlens", "pipeline", "absent", "autre"]}], "tri": [{"v": "v1", "mots": ["claimlens"]},
                {"v": "v1", "mots": ["zzz"]}], "web": {"https://a.test/1": page},
                "faits": [{"sujet": "s", "texte": "Q3_K_M 4.77 GB", "statut": "probable", "pages": ["https://a.test/1"]}]}
        qwen_tri.brut = lambda u, t, c, *_: (json.dumps({"faits": [{"sujet": "ClaimLens", "texte": "un outil", "type": "outil"}], "notions": []})
                                         if "Analyse vidéo" in t else json.dumps({"verdict": "confirme", "citation": "Le fichier Q3_K_M fait 4.77 GB sur le dépôt", "raison": "", "fait_dit": "", "page_dit": "", "oppose": False}))
        r = essai_reel("x", reel)
        assert r == {"reel_images": 0.5, "reel_tri": 0.5, "reel_verif": 1.0}, r
    finally:
        qwen_tri.brut, globals()["lire_groupe"] = brut0, vrai_lire
    # précision réelle : le 9B garde, un 4B très compressé est refusé même si l'épreuve synthétique est parfaite
    bon = {**_m("neuf", 0.95, 20), "reel_images": 0.9, "reel_verif": 0.9, "reel_tri": 0.9}
    mauvais = {**_m("iq3", 0.4, 90), "reel_images": 0.5, "reel_verif": 0.5, "reel_tri": 0.1}
    assert _refus(bon) is None and "images réelles" in _refus({**bon, "reel_images": 0.1, "precision": 0.8})
    assert choisir({"modeles": [bon, mauvais]})["modele"] == "neuf" and "REFUSÉ" in pour_ia({"modeles": [bon, mauvais]}) and "épreuve réelle" in pour_ia({"modeles": [bon]})
    # calage : les mesures réelles du 14/12/2026 (RTX 2080 Ti) donnent le 9B Q4 et refusent tous les autres
    def mes(id_, taille, img, ver, tri, synth=1.0):
        return {"id": id_, "taille_go": taille, "precision": (img + ver + tri) / 3, "precision_synth": synth, "precision_faits": 1.0, "lecture_images": 1.0,
                "citations_exactes": 1.0, "vitesse_faits_min": 50, "reel_images": img, "reel_verif": ver, "reel_tri": tri}
    mesures = [mes("9b_q4", 6.6, .73, 1.0, .5), mes("9b_q3", 5.59, .62, .88, .5), mes("4b_q4", 3.41, .59, .75, .38), mes("4b_iq3", 2.62, .36, .38, .5),
               mes("minicpm", 5.9, .63, .75, .12, .95), mes("gemma", 5.69, .55, .62, .25, .95)]
    assert [m["id"] for m in mesures if not _refus(m)] == ["9b_q4", "9b_q3"], [(m["id"], _refus(m)) for m in mesures]  # le 9B Q3 passe mais est à plus de 5 points du Q4
    assert choisir({"modeles": mesures})["modele"] == "9b_q4"
    assert "images réelles" in _refus({**mesures[0], "reel_images": 0.4}) and "vérification réel" in _refus({**mesures[0], "reel_verif": 0.5})
    # 4. lancer avec faux essais : écriture atomique, reprise
    with tempfile.TemporaryDirectory() as tmp:
        sortie, essai, appels = Path(tmp) / "banc" / "resultats.json", Path(tmp) / "essai", []
        cat = [{"id": "a", "nom": "A"}, {"id": "b", "nom": "B"}, {"id": "c", "nom": "C"}]
        mesures = {"a": _m("a", 0.9, 20), "b": _m("b", 0.3, 99), "c": _m("c", 0.92, 40)}

        def faux(entree, ctx):
            appels.append(entree["id"])
            if entree["id"] == "b" and appels.count("b") == 1 and "coupe" in os.environ:
                raise KeyboardInterrupt  # arrêt brutal pendant le modèle b
            return {k: v for k, v in mesures[entree["id"]].items() if k != "id"}

        enc = lambda video, ffmpeg: {"nvenc_s": None, "cpu_s": 1.0, "choix": "libx264"}  # noqa: E731
        os.environ["coupe"] = "1"
        try:
            lancer(tmp, essai, essayer_modele=faux, candidats=cat, mesurer_enc=enc, sortie=sortie, candidats_son=[], preparer_reel=None)
            raise AssertionError("l'arrêt aurait dû passer")
        except KeyboardInterrupt:
            pass
        os.environ.pop("coupe")
        d = json.loads(sortie.read_text(encoding="utf-8"))  # fichier entier malgré l'arrêt
        assert [m["id"] for m in d["modeles"]] == ["a"] and "encodage" in d["methodes"]
        assert not list(sortie.parent.glob("*.tmp")) and not any(essai.glob("banc_*"))
        appels.clear()
        r2 = lancer(tmp, essai, essayer_modele=faux, candidats=cat, mesurer_enc=lambda *a: 1 / 0, sortie=sortie, candidats_son=[], preparer_reel=None)  # encodage non refait
        assert appels == ["b", "c"], appels  # a n'est pas refait
        assert [m["id"] for m in r2["modeles"]] == ["a", "b", "c"]
        assert r2["choix"]["modele"] == "c" and r2["modeles"][1]["refuse"] and not r2["modeles"][0]["refuse"]
        assert json.loads(sortie.read_text(encoding="utf-8"))["choix"] == r2["choix"]
        # un modèle en erreur est refait au prochain passage
        sortie2 = Path(tmp) / "r2.json"
        def absent(e, c):
            raise OSError("fichier absent")
        lancer(tmp, essai, essayer_modele=absent, candidats=cat[:1], mesurer_enc=enc, sortie=sortie2, candidats_son=[], preparer_reel=None)
        assert json.loads(sortie2.read_text(encoding="utf-8"))["modeles"][0]["erreur"]
        appels.clear()
        lancer(tmp, essai, essayer_modele=faux, candidats=cat[:1], mesurer_enc=enc, sortie=sortie2, candidats_son=[], preparer_reel=None)
        assert appels == ["a"]
        # son mesuré et choisi
        r3 = lancer(tmp, essai, essayer_modele=faux, candidats=cat[:1], mesurer_enc=enc, sortie=Path(tmp) / "r3.json",
                    candidats_son=[{"id": "s1"}, {"id": "s2"}], preparer_reel=None,
                    essayer_son=lambda e, c: {"mots_justes": 0.8, "vitesse_x": 5.0} if e["id"] == "s1" else {"mots_justes": 0.79, "vitesse_x": 9.0})
        assert r3["son"]["choix"] == "s2" and r3["choix"]["son"] == "s2"  # à égalité de précision et de taille : le plus rapide
        appels.clear()
        frais = lancer(tmp, essai, essayer_modele=faux, candidats=cat, mesurer_enc=lambda *a: {"choix": "libx264", "cpu_s": 2.0},
                       sortie=sortie, candidats_son=[], preparer_reel=None, recommencer=True)
        assert appels == ["a", "b", "c"] and frais["methodes"]["encodage"]["cpu_s"] == 2.0
    print("Tests du banc : tous passés.")


if __name__ == "__main__":
    if sys.argv[1:2] == ["test"]:
        _tests()
    else:
        print("Usage : python -I banc.py test")
