"""Base de connaissances du cycle (logiciel partagé). Tout se range dans CYCLE_DONNEES\\base\\ :
faits.jsonl (les faits), manques.jsonl (notions à chercher), candidats\\ (faits à vérifier), lots\\, themes\\, SOMMAIRE.md.

Les chemins viennent des variables d'environnement : CYCLE_DONNEES, CYCLE_REGLAGES, CYCLE_YT2MD, CYCLE_ANALYSES.
Les sujets suivis sont dans reglages.json, clé "buts" : {"nom-du-theme": "phrase du but"}. Un thème sans but est ignoré.
Annuler : supprimer le dossier base\\ (rien d'autre n'est touché).
"""
import contextlib
import http.client
import json
import os
import re
import subprocess
import sys
import faulthandler
import threading
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesures  # noqa: E402

TYPES = {"outil", "astuce", "chiffre", "avis", "pub"}
STATUTS = {"verifie": "Vérifié", "probable": "Probable (une seule source moyenne)",
           "montre": "Montré en vidéo (à essayer, pas de preuve web)", "non_verifie": "Non vérifié",
           "conflit": "En conflit", "faux": "Faux ou dépassé"}
# « Vérifié » = une source officielle, ou deux sources reconnues de sites différents ; sinon « Probable ».
# Comparaison sur la fin du nom de site (fr.minecraft.wiki -> minecraft.wiki). Ces listes sont publiques.
OFFICIELLES = ("docs.papermc.io", "papermc.io", "minecraft.wiki", "minecraft.net", "geysermc.org", "mythiccraft.io",
               "purpurmc.org", "luckperms.net", "essentialsx.net", "enginehub.org", "docs.blender.org", "create.roblox.com",
               "help.autodesk.com", "qwen.readthedocs.io", "developers.openai.com")
RECONNUES = ("github.com", "gitlab.com", "modrinth.com", "hangar.papermc.io", "spigotmc.org", "bukkit.org",
             "curseforge.com", "wikipedia.org")
ECARTES = ("stackoverflow.com", "stackexchange.com")  # leurs règles limitent la collecte automatique : jamais cherchés
# Docs officielles seulement pour leurs propres outils : une page d'un autre produit ne prouve rien.
# (début d'adresse sans www, mots : l'un doit être dans le fait ou dans sa page d'origine)
# shortcut: tout le thème outils-ia compte comme « parle de Claude », à resserrer si un fait sur un autre outil passe à tort
_LLAMA = ("llama.cpp", "llama-cpp", "llama_cpp", "llamacpp", "llama-server", "gguf", "ggml")
_CLAUDE = ("claude", "anthropic", "outils-ia")
_SITES_CLAUDE = ("claude.com", "code.claude.com", "docs.claude.com", "platform.claude.com", "support.claude.com",
                 "academy.claude.com", "anthropic.com", "docs.anthropic.com", "support.anthropic.com")
OFFICIELLES_OUTILS = (
    *((s + "/", _CLAUDE) for s in _SITES_CLAUDE),
    ("github.com/ggml-org/llama.cpp/blob/", _LLAMA), ("github.com/ggml-org/llama.cpp/tree/", _LLAMA),
    ("raw.githubusercontent.com/ggml-org/llama.cpp/", _LLAMA),
    ("github.com/papermc/docs/blob/", ("minecraft", "paper", "papermc", "velocity")),  # source du site docs.papermc.io
    ("docs.ollama.com/", ("ollama",)), ("github.com/ollama/ollama/blob/", ("ollama",)),
    ("docs.nvidia.com/", ("nvidia", "cuda", "nemo", "tensorrt", "nvenc")),
    ("huggingface.co/docs/", ("hugging face", "huggingface", "transformers", "sentence-transformers", "tokenizers", "peft", "trl")),
    ("learn.microsoft.com/minecraft/", ("minecraft",)),
    ("learn.microsoft.com/", ("microsoft", "windows", "azure", "powershell", "directx", "visual studio", "wsl")),
    ("docs.docker.com/", ("docker",)), ("git-scm.com/docs/", ("git",)), ("git-scm.com/book/", ("git",)),
    ("docs.gitlab.com/", ("gitlab",)), ("docs.github.com/", ("github", "copilot")), ("docs.python.org/", ("python",)),
    ("developer.mozilla.org/", ("css", "html", "http", "javascript", "svg", "web", "webgl", "webgpu")), ("docs.vulkan.org/", ("vulkan",)),
    ("ffmpeg.org/", ("ffmpeg",)), ("documents.blackmagicdesign.com/", ("davinci", "blackmagic", "blackmagicdesign")),
    ("auto-editor.com/docs/", ("auto-editor",)), ("docs.openclaw.ai/", ("openclaw",)),
    ("support.google.com/youtube/", ("youtube",)), ("docs.bentobox.world/", ("bentobox", "bskyblock")),
    # ajoutés le 20/12/2026 : l'éditeur renvoie lui-même vers ce site (heroicons.net et docs.qwencloud.com : non confirmés, refusés)
    ("docs.qgis.org/", ("qgis",)), ("support.dji.com/", ("dji", "osmo")), ("filmora.wondershare.com/guide/", ("filmora",)),
    ("docs.ltx.io/", ("ltx",)), ("docs.meshy.ai/", ("meshy",)), ("docs.poly.ai/", ("poly",)), ("heroicons.com/", ("heroicons",)),
    ("docs.swmansion.com/", ("typegpu", "swmansion")), ("phoenixplugins.com/docs/", ("phoenix", "phoenixplugins")),
    ("hermesagent.com/docs", ("hermes", "hermesagent")), ("redamon.org/docs", ("redamon",)), ("help.openai.com/", ("openai", "chatgpt")),
    ("developer.chrome.com/docs/", ("chrome", "chromium")), ("developers.google.com/edge/litert", ("litert",)), ("developer.blender.org/docs/", ("blender",)),
    # ajoutés le 22/12/2026 : le projet GitHub d'origine donne ce site comme le sien ; seulement ses pages de documentation
    ("remotion.dev/docs/", ("remotion",)), ("blockbench.net/wiki/", ("blockbench",)), ("plotly.com/python/", ("plotly",)), ("playwright.dev/docs/", ("playwright",)),
    ("supabase.com/docs/", ("supabase",)), ("docs.claude-mem.ai/", ("claude-mem", "claude mem")), ("storybook.js.org/docs/", ("storybook",)), ("gsap.com/docs/", ("gsap",)),
    ("animejs.com/documentation/", ("anime.js", "animejs")), ("ccusage.com/guide/", ("ccusage",)), ("animated-java.dev/docs/", ("animated java", "animated-java")),
    ("scenedetect.com/docs/", ("scenedetect", "pyscenedetect")), ("docs.fabricmc.net/", ("fabricmc", "fabric api", "fabric loader", "fabric mod")), ("docs.neoforged.net/", ("neoforge",)),
    ("airflow.apache.org/docs/", ("apache airflow",)), ("nextjs.org/docs/", ("next.js", "nextjs")), ("tailwindcss.com/docs/", ("tailwind", "tailwindcss")),
    # ajouté le 24/12/2026 : le projet GitHub d'origine y renvoie ; « latest » (en développement) et « stable » seulement, les pages d'anciennes versions (/en/v0.8.5/) peuvent être dépassées
    ("docs.vllm.ai/en/latest/", ("vllm",)), ("docs.vllm.ai/en/stable/", ("vllm",)),
    # ajoutés le 28/12/2026 : documentation officielle de logiciels libres, pour les catégories presque vides (vidéo, musique, dessin)
    ("docs.kdenlive.org/en/", ("kdenlive",)), ("manual.audacityteam.org/man/", ("audacity", "audacityteam")), ("manual.ardour.org/", ("ardour",)), ("docs.krita.org/en/", ("krita",)),
    ("docs.ray.io/en/latest/", ("ray :", "ray serve", "ray cluster")), ("inference.readthedocs.io/en/latest/", ("xinference",)))
CHAMPS = ("theme", "sujet", "texte", "type", "source", "statut", "preuve", "note")
KEENABLE = "https://api.keenable.ai/mcp"  # moteur de recherche web public, sans clé
MIN_EXPERT = 15  # faits vérifiés minimum avant de dire « à jour »


# ---------- chemins et réglages (tout vient de l'environnement) ----------
def _env(nom):
    v = os.environ.get(nom)
    if not v:
        raise RuntimeError(f"variable d'environnement {nom} absente")
    return Path(v)


def donnees():
    return _env("CYCLE_DONNEES")


def base():
    d = donnees() / "base"
    d.mkdir(parents=True, exist_ok=True)
    return d


def analyses():
    return Path(os.environ.get("CYCLE_ANALYSES") or donnees() / "analyses")


_REGLAGES = {}


def ia_du_moment(r, relais=False):
    """« ChatGPT et l'IA du PC » sans carte graphique : ChatGPT fait tout tant qu'il a du quota ; pendant le « relais », le petit Qwen vérifie des faits de la base commune.
    Une copie pour les calculs, jamais à enregistrer : le choix de la personne reste « astra » (gardé dans « analyse_choisie »)."""
    if r.get("profil") != "potato" or r.get("analyse") != "astra":
        return r
    return {**r, "analyse": "qwen" if relais else "astra_seul", "analyse_choisie": "astra"}


def reglages():
    """Relu seulement si le fichier a changé : le comptage du travail l'appelait 15 000 fois (3 s). Ne pas modifier le résultat."""
    p = _env("CYCLE_REGLAGES")
    s = p.stat()
    relais = os.environ.get("CYCLE_RELAIS") == "1"  # posé par travailleur.lancer pour une seule étape
    cle = (str(p), s.st_mtime_ns, s.st_size, relais)
    if _REGLAGES.get("cle") != cle:
        _REGLAGES.update(cle=cle, valeur=ia_du_moment(json.loads(p.read_text(encoding="utf-8")), relais))
    return _REGLAGES["valeur"]


def nv():
    return _env("CYCLE_YT2MD") / "models" / "native-vision"


def carte_amd(yt2md=None):
    """Moteur Vulkan installé et pas de carte NVIDIA : une AMD de 8 Go ou plus (app\\machine.py). Le moteur reste là après un passage à une NVIDIA."""
    return ((Path(yt2md) / "models" / "native-vision" if yt2md else nv()) / "bin" / "ggml-vulkan.dll").is_file() and not memoire_nvidia()


_carte = []


def memoire_nvidia():
    """Mémoire de la carte NVIDIA en Mo, 0 sans elle ; lue une seule fois."""
    if not _carte:
        try:
            s = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True,
                               text=True, errors="replace", timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _carte.append(int(s.stdout.split()[0]))
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            _carte.append(0)
    return _carte[0]


def grande_carte():
    """Vrai si la carte NVIDIA a au moins 10 Go : 2 demandes à la fois et le modèle de sens y tiennent à côté de Qwen."""
    return memoire_nvidia() >= 10000


def ytdlp():
    return _env("CYCLE_YT2MD") / ".venv" / "Scripts" / "yt-dlp.exe"


def commande_ytdlp():
    """Le yt-dlp du moteur vidéo ; à défaut celui de la version légère (moteur_video.installer_outils), lancé avec le Python d'Argoveil."""
    exe, lib = ytdlp(), Path(os.environ.get("CYCLE_YT2MD") or ".").parent / "ytdlp"
    if Path(exe).is_file() or not (lib / "yt_dlp").is_dir():
        return [str(exe)]
    return [sys.executable, "-I", "-X", "utf8", "-c", "import sys; sys.path.insert(0, sys.argv.pop(1)); import yt_dlp; yt_dlp.main()", str(lib)]


def passage_normal(texte):
    """Texte ramené à une forme commune au PC et au chef : NFKC, minuscules, espaces réunis (sert à l'empreinte d'un passage)."""
    import unicodedata
    return " ".join(unicodedata.normalize("NFKC", str(texte)).casefold().split())


def empreinte_passage(texte):
    """Empreinte (sha256 hexadécimal) d'un passage normalisé : le PC l'envoie AVANT le texte, le chef la cherche dans la page qu'il lit lui-même."""
    import hashlib
    return hashlib.sha256(passage_normal(texte).encode("utf-8")).hexdigest()


def contient_empreinte(page, empreinte, longueur, signes_max=300_000, fenetres_max=150_000):
    """Vrai si la page (texte) contient un passage normalisé de « longueur » caractères dont l'empreinte vaut « empreinte ». Coût borné : la page est coupée
    APRÈS normalisation (signes_max) et seules les fenêtres qui commencent au début d'un mot sont essayées (fenetres_max au plus : ~0,4 s au pire)."""
    import hashlib
    import unicodedata
    morceaux, total, brut = [], 0, str(page)
    for k in range(0, len(brut), 10_000):  # par morceaux, arrêt au plafond : une page piégée (un signe qui en donne 18 en NFKC) ne gonfle pas sans fin
        m = unicodedata.normalize("NFKC", brut[k:k + 10_000]).casefold()
        morceaux.append(m)
        if (total := total + len(m)) >= 2 * signes_max:
            break
    t = " ".join("".join(morceaux).split())[:signes_max]
    if not isinstance(longueur, int) or not 20 <= longueur <= 2000 or longueur > len(t) or not isinstance(empreinte, str):
        return False
    debuts = (i for i in range(len(t) - longueur + 1) if i == 0 or t[i - 1] == " ")
    for n, i in enumerate(debuts):
        if n >= fenetres_max:
            return False
        if hashlib.sha256(t[i:i + longueur].encode("utf-8")).hexdigest() == empreinte:
            return True
    return False


HOTES_YOUTUBE = ("youtube.com", "youtu.be", "youtube-nocookie.com")


_GITHUB_RESERVES = {"settings", "orgs", "users", "notifications", "login", "sponsors", "marketplace", "features", "pricing", "topics", "search", "enterprise", "about", "new",
                    "account", "organizations", "apps", "codespaces", "collections", "explore", "trending", "security", "team", "site", "readme", "customer-stories"}
_GITLAB_RESERVES = {"users", "snippets", "explore", "dashboard", "admin", "profile", "-", "help", "api", "oauth", "groups", "search"}


_MODRINTH_PROJETS = {"mod", "plugin", "datapack", "modpack", "resourcepack", "shader", "project"}
_HANGAR_RESERVES = {"api", "admin", "authors", "new", "pages", "organizations", "staff", "linked-accounts", "settings", "user", "users"}


_SHA = re.compile(r"[0-9a-fA-F]{7,64}")  # 64 : dépôts git en SHA-256
_INTERDITS_DEPOT = {"commit", "commits", "pull", "pulls", "merge_requests", "compare", "snippets"}


def _depot_public(hote, segments):
    """GitHub / GitLab : SEULEMENT /OWNER/REPO, et /OWNER/REPO/blob|tree/<branche ou étiquette>/… (GitLab : /GROUPE[/SOUS-GROUPE]/REPO[/-/blob|tree/<branche ou étiquette>/…]). Refusés : commit(s) n'importe où, pull,
    merge_requests, compare, extraits, tout segment qui est un SHA (7 à 40 signes hexadécimaux) après le dépôt, tout autre sous-chemin (issues, wiki, releases, actions…), profils et réglages."""
    reserves = _GITHUB_RESERVES if hote == "github.com" else _GITLAB_RESERVES
    if len(segments) < 2 or segments[0].lower() in reserves:
        return False
    if hote == "github.com":
        reste = segments[2:]
        if not reste:
            return True
    else:
        i = segments.index("-") if "-" in segments else len(segments)
        # GitLab : aucun SHA (7 à 40 hexadécimaux) n'importe où après le premier segment ; blob, tree, raw, blame, commit(s), merge_requests, compare seulement derrière « - » (forme /-/ seule acceptée)
        if i < 2 or any(_SHA.fullmatch(x) for x in segments[1:]) or (_INTERDITS_DEPOT | {"blob", "tree", "raw", "blame"}) & set(segments[1:i]):
            return False
        if i == len(segments):
            return True
        reste = segments[i + 1:]
    return len(reste) >= 2 and reste[0] in ("blob", "tree") and not (_INTERDITS_DEPOT & set(segments[2:])) and not any(_SHA.fullmatch(x) for x in reste[1:])


def normaliser_url(url):
    """(hôte, segments du chemin, chemin) normalisés UNE seule fois, ou None si l'adresse est douteuse : pas http(s), identifiant ou port étrange, caractère de contrôle, antislash, hôte en minuscules sans point final
    (ASCII seulement, étiquettes IDNA valides), chemin décodé une fois (%2e → « . »), refus des segments « . » et « .. », des « // », d'un « / » ou « \\ » codé et d'un double codage. Tout contrôle de domaine et de fiche part de là."""
    from urllib.parse import unquote
    s = str(url)
    if any(ord(c) < 33 or c == "\\" for c in s):
        return None
    try:
        p = urlparse(s)
        hote, port = (p.hostname or "").lower().rstrip("."), p.port
        if not hote.isascii():
            return None  # un nom en lettres non latines (ou pleine chasse) qui se ramènerait à un site connu : refusé, jamais deviné
        hote = hote.encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return None
    if p.scheme not in ("http", "https") or not hote or ".." in hote or p.username or p.password or port not in (None, 80, 443) or re.search(r"%(?:2f|5c)", p.path, re.I):
        return None
    chemin = unquote(p.path)
    if "%" in chemin or "\\" in chemin or "//" in chemin:
        return None
    segments = [x for x in chemin.split("/") if x]
    if any(x in (".", "..") for x in segments):
        return None
    return hote.removeprefix("www."), segments, "/" + "/".join(segments)


_ID_YOUTUBE = re.compile(r"[A-Za-z0-9_-]{11}")
_TITRE_WIKI = re.compile(r"[\w().,':/-]{1,100}")


def ancienne_version(url):
    """Vrai si l'adresse demande une ancienne version d'une page de wiki (oldid, diff) : jamais suivie par une redirection (« Special:PermanentLink/N » y mène)."""
    from urllib.parse import parse_qsl
    return any(k.lower() in ("oldid", "diff") for k, _ in parse_qsl(urlparse(str(url)).query, keep_blank_values=True))


def url_partageable(url):
    """L'adresse telle qu'elle peut partir (étape /source_publique, /proposer, /reponse), RECONSTRUITE depuis des identifiants publics au lieu de recopier les valeurs reçues : normalisée (voir normaliser_url),
    site connu (domaine_public_connu), sans fragment, sans requête. YouTube : toujours https://www.youtube.com/watch?v=ID (ID = exactement 11 signes [A-Za-z0-9_-], sinon None), jamais de « t » (le temps est retiré).
    wikipedia.org (une langue : fr.wikipedia.org) et minecraft.wiki : jamais « oldid » (une ancienne version peut garder une donnée personnelle retirée depuis : la citation doit être sur la page actuelle) ; le TITRE seul (chemin /wiki/TITRE ou /w/TITRE, ou index.php?title=TITRE ; lettres, chiffres, _ ( ) . , ' : - /,
    100 signes au plus, espaces → « _ ») → adresse reconstruite sur le chemin fixe du site (wikipedia /wiki/TITRE, minecraft.wiki /w/TITRE), jamais le chemin d'origine ; chemin hors forme connue ou titre invalide = None. Autres sites : aucune requête.
    None si l'adresse est douteuse, hors des sites connus, ou si l'identifiant lui-même est invalide."""
    from urllib.parse import parse_qsl, quote, urlencode
    if not domaine_public_connu(url) or not (n := normaliser_url(url)):
        return None
    p = urlparse(str(url))
    if p.port not in (None, {"http": 80, "https": 443}[p.scheme]):
        return None
    hote, segments, _ = n
    q = {}
    for k, v in parse_qsl(p.query):
        q.setdefault(k, v)
    if hote in HOTES_YOUTUBE or hote.endswith(".youtube.com") or hote.endswith(".youtube-nocookie.com"):
        if hote == "youtu.be":
            ident = segments[0] if len(segments) == 1 else ""
        elif segments == ["watch"]:
            ident = q.get("v", "")
        else:
            ident = segments[1] if len(segments) == 2 and segments[0] in ("shorts", "embed", "live", "v") else ""
        if not _ID_YOUTUBE.fullmatch(ident):
            return None
        return f"https://www.youtube.com/watch?v={ident}"
    base = f"{p.scheme}://{(p.hostname or '').rstrip('.')}"
    mc = hote == "minecraft.wiki" or hote.endswith(".minecraft.wiki")
    if mc or hote == "wikipedia.org" or hote.endswith(".wikipedia.org"):
        if not mc and not re.fullmatch(r"[a-z]{2,3}(-[a-z]{2,8})?\.wikipedia\.org", hote):
            return None  # wikipedia : une langue, sinon refus
        if not (len(segments) >= 2 and segments[0] in ("wiki", "w") or segments in (["w", "index.php"], ["index.php"], ["wiki", "index.php"])):
            return None
        # JAMAIS le chemin d'origine : l'adresse est reconstruite depuis le titre seul, sur un chemin fixe par site (wikipedia /wiki/TITRE, minecraft.wiki /w/TITRE) ; tout chemin hors forme connue = refus
        if len(segments) >= 2 and segments[0] in ("wiki", "w") or segments in (["w", "index.php"], ["index.php"], ["wiki", "index.php"]):
            titre = q.get("title", "") or "/".join(segments[1:])  # le paramètre title (s'il y est) prime sur le chemin, comme le chef ; sans lui, le titre du chemin
            if segments[-1] == "index.php" and not q.get("title"):
                return None
        else:
            return None
        titre = titre.strip().replace(" ", "_")
        if not _TITRE_WIKI.fullmatch(titre) or "__" in titre or titre.startswith("/") or "//" in titre:
            return None
        return f"{base}/{'w' if mc else 'wiki'}/{quote(titre, safe="()',:/")}"
    return base + p.path


def domaine_public_connu(url):
    """Vrai seulement si l'adresse est sur un site public CONNU : OFFICIELLES, RECONNUES (dont *.wikipedia.org), les docs d'OFFICIELLES_OUTILS ou YouTube. Sous-domaine exact ou suffixe « .domaine »,
    http(s) sans identifiant ni port étrange. Sur GitHub et GitLab seulement un dépôt ou sa documentation (jamais gist.github.com, *.githubusercontent.com ni un profil, des réglages, des extraits).
    Aucun appel réseau : c'est la porte d'entrée du partage automatique (un wiki d'entreprise ouvert sans connexion n'y figure pas). Les réglages restent côté PC et chef."""
    if not (n := normaliser_url(url)):
        return False
    hote, segments, chemin = n
    fin = lambda d: hote == d or hote.endswith("." + d)  # noqa: E731
    if fin("githubusercontent.com") or hote in ("gist.github.com", "gist.gitlab.com"):
        return False
    if hote in ("github.com", "gitlab.com"):
        return _depot_public(hote, segments)
    if fin("github.com") or fin("gitlab.com"):
        return False  # docs.github.com, pages… : pas dans la liste
    for d in ("modrinth.com", "hangar.papermc.io", "create.roblox.com", "papermc.io"):
        if fin(d) and hote != d and not (d == "papermc.io" and hote in ("docs.papermc.io", "hangar.papermc.io")):
            return False  # api., cdn., hangarcdn.… : jamais un sous-domaine imprévu de ces sites (contenus de membres, fiches par lien)
    if hote == "create.roblox.com":
        return segments[:1] == ["docs"]  # la documentation seulement : la boutique et les pages de créateurs peuvent ne se voir que par le lien
    if hote == "modrinth.com":
        return segments[:1] == ["news"] or len(segments) == 2 and segments[0] in _MODRINTH_PROJETS  # SEULE la fiche canonique /type/slug (ni /version, /changelog, /gallery…)
    if hote == "hangar.papermc.io":
        return len(segments) == 2 and segments[0].lower() not in _HANGAR_RESERVES  # SEULE la fiche /auteur/projet
    if any(fin(d) for d in (*OFFICIELLES, *RECONNUES, *HOTES_YOUTUBE)):
        return True
    for debut, _mots in OFFICIELLES_OUTILS:  # docs d'un outil : l'adresse commence par le chemin listé (sous-domaine accepté)
        h, _, chemin2 = debut.partition("/")
        if fin(h) and (not chemin2.strip("/") or chemin.startswith("/" + chemin2)):
            return True
    return False


def lien_youtube(u):
    """Vrai pour un lien http(s) vers YouTube (seuls ces liens sont passés à yt-dlp pour la visibilité)."""
    try:
        p = urlparse(u if isinstance(u, str) else "")
        hote = (p.hostname or "").lower()
    except ValueError:
        return False
    return p.scheme in ("http", "https") and any(hote == h or hote.endswith("." + h) for h in HOTES_YOUTUBE)


def visibilite_video(url, delai=25):
    """« availability » de yt-dlp pour une vidéo YouTube (public, unlisted, private, needs_auth…), en lecture seule (--skip-download), avec le yt-dlp livré.
    Vide si la vidéo est inconnue, si yt-dlp échoue ou dépasse le délai : jamais un « public » supposé."""
    if not lien_youtube(url):
        return ""
    try:
        s = subprocess.run([*commande_ytdlp(), "--ignore-config", "--no-warnings", "--no-playlist", "--skip-download", "--ignore-no-formats-error", "--print", "availability", "--", url],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=delai, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return ""
    lignes = (s.stdout or "").strip().splitlines()
    mot = lignes[0].strip().lower() if lignes else ""
    return mot if s.returncode == 0 and re.fullmatch(r"[a-z_]{2,20}", mot) else ""


def buts():
    return reglages().get("buts") or {}


def videos_communes(d=None):
    """Vidéos prises dans la liste commune : {id: {"theme", "but"}}. Elles sont triées avec leur but à elles, pas ceux de la personne."""
    try:
        d = json.loads((Path(d or donnees()) / "commune_videos.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def reprendre_video(video, dossier):
    """La personne ajoute elle-même une vidéo TikTok déjà passée par la liste commune : elle devient la sienne, triée avec ses buts."""
    d = videos_communes(dossier)
    if video.startswith("_") and d.pop(video, None):
        ecrire_atomique(Path(dossier) / "commune_videos.json", json.dumps(d, ensure_ascii=False))


def but_du_theme(theme):
    """Le but du thème (reglages.json) ; "" si le thème n'a pas de but : il est alors ignoré."""
    for nom, but in buts().items():
        if theme.startswith(nom.strip()):
            return str(but).strip()
    return ""


def but_pour(theme, video=""):
    """Le but de la vidéo d'origine si elle vient de la liste commune, sinon celui du thème chez la personne."""
    return (videos_communes().get(video) or {}).get("but") or but_du_theme(theme)


def rang(theme):
    """0 = sujet en priorité, 1 = les autres."""
    return 0 if str(theme).startswith(tuple(reglages().get("priorites") or ()) or "\0") else 1


def en_pause(theme):
    """Sujet que la personne a mis en pause elle-même."""
    return str(theme).startswith(tuple(reglages().get("pauses") or ()) or "\0")


def en_attente(theme):
    """Sujet en pause ; ou sujet ordinaire tant qu'un sujet en priorité existe et que des vidéos attendent. Rien n'est perdu : il reprend ensuite."""
    if en_pause(theme):
        return True
    return bool(reglages().get("priorites")) and rang(theme) == 1 and any((donnees() / "file" / "a_faire").glob("*.txt"))


def actif(theme, video=""):
    """Le sujet a un but (ou la vidéo d'origine, si elle est commune) et n'attend pas."""
    return bool(but_pour(theme, video)) and not en_attente(theme)


def garde_au_travail(theme):
    """Les faits déjà trouvés de ce sujet sont-ils encore cherchés, contrôlés et confiés ? Avec la base commune, oui même si la personne ne suit plus
    le sujet, ou ne l'a jamais suivi (vidéo commune) : une fois prouvés, ils la font grandir."""
    return bool(but_du_theme(theme)) or reglages().get("commune_choix") == "commune"


def a_prouver(theme):
    """Pareil, à cet instant : un sujet en pause attend toujours."""
    return garde_au_travail(theme) and not en_attente(theme)


def a_tenir_a_jour(theme):
    """Revoir ses faits prouvés, suivre ses projets : ses sujets seulement ; tout, si la personne n'en suit aucun et aide la base commune."""
    return actif(theme) if buts() else a_prouver(theme)


# ---------- écriture sûre : l'arrêt à tout moment ne doit rien casser ----------
def remplacer(tmp, chemin, essais=40):
    """Windows refuse de remplacer un fichier qu'un autre programme lit à cet instant (la fenêtre, toutes les 2 s) : on réessaie 2 s."""
    for n in range(essais):
        try:
            return os.replace(tmp, chemin)
        except PermissionError:
            if n == essais - 1:
                raise
            time.sleep(0.05)


def ecrire_atomique(chemin, texte):
    """Fichier temporaire puis remplacement : on voit l'ancien fichier ou le nouveau, jamais la moitié."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_name(chemin.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(texte)
        f.flush()
        os.fsync(f.fileno())
    remplacer(tmp, chemin)


def ajouter_ligne(fichier, ligne):
    """Ajoute une ligne en fin de fichier ; si une ligne était restée coupée, on la termine d'abord."""
    fichier = Path(fichier)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    with open(fichier, "a+b") as f:
        if f.seek(0, 2):
            f.seek(-1, 2)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write(ligne.encode("utf-8") + b"\n")
        f.flush()
        os.fsync(f.fileno())


def mots(fichier):
    fichier = Path(fichier)
    return set(fichier.read_text(encoding="utf-8").split()) if fichier.exists() else set()


def prive(f):
    source = f.get("source") if isinstance(f, dict) else None
    return isinstance(f, dict) and (f.get("statut") == "document_prive"
                                    or (isinstance(source, dict) and source.get("document_prive")))


# Faits qui ne veulent rien dire seuls : lignes de code seules et lignes de tableau sans phrase (règle simple, sans IA).
# Mesurée le 28/12/2026 sur la carte commune : elle écarte environ 1 fait sur 20.
MOT = re.compile(r"(?<![\w./$<=-])[^\W\d_]+(?:['’-][^\W\d_]+)*(?![\w/(=]|[.-]\w)")
LIAISON = frozenset(("the a an of to is are was be been for in on and or but with without when if that this these it its your you can will may must should not no as by from at into under over than before after during between "
                     "does has have per each all any only now more most use uses used their "
                     "le la les l un une des du de d à au aux est sont pour dans sur et ou mais avec sans qui que ne pas se ce cette ces son sa ses vos votre tes ton mes nos plus par en vous peut peuvent doit").split())
CODE = re.compile(r"[;{}\[\]=_]|\w\(|(?:^|\s)--?[A-Za-z]|^\s*(?:[$>/.#]|(?:claude|npm|npx|pnpm|pip|uv|docker|git|cmake|curl|sudo|export|kill|cd|blender|python)\s)")


COMMANDE = re.compile(r"^\s*(?:\([\w-]+\)\s*)?(?:[$>/.#{-]|(?:claude|npm|npx|pnpm|pip|python3?|uv|docker|git|cmake|curl|sudo|export|kill|cd|blender|auto-editor)\s)")


def _explique(morceau, court=False):
    """Une phrase : trois mots dont un mot de liaison, ou une phrase finie par un point. court (case d'un tableau) : trois mots ordinaires suffisent."""
    mots = MOT.findall(morceau)
    if len(mots) == 2 and mots[0].islower() and re.match(r"[ldLD]['’]", mots[1]):  # « keepInventory=true conserve l'inventaire »
        return True
    if len(mots) < 3:
        return False
    liaison = any(w.lower() in LIAISON or w[:2].lower() in ("l'", "l’", "d'", "d’") for w in mots)
    bas = sum(w.islower() for w in mots)
    return liaison or bas >= 2 and (court or morceau.rstrip().endswith("."))


def fragment_seul(texte):
    """Vrai pour du code seul ou des cases de tableau sans phrase. Dans le doute : faux, le fait est gardé."""
    t = str(texte).strip()
    if len(re.findall(r"[\u0400-\u04ff\u3040-\u30ff\u4e00-\u9fff]", t)) >= 6:  # langue que la règle ne sait pas juger
        return False
    if re.search(r"(?:#|//)\s+(?:[^\W\d_]+(?:\W+|$)){3,}", t):  # commande avec son explication en commentaire
        return False
    if re.search(r"\s\|(?:\s|$)|^\|", t):  # ligne de tableau : une case au moins doit dire quelque chose
        return not any(_explique(c, court=True) for c in re.split(r"(?:^|\s)\|(?=\s|$)", t))
    if _explique(t) or re.match(r"[A-ZÀ-Ý][^=(){};|]{4,60}?\s?:\s", t):  # « Lister les worktrees : git worktree list »
        return False
    if not COMMANDE.search(t) and re.search(r"(?<![\w./=-])(?:[a-zà-ÿ]{3,} ){2}[a-zà-ÿ]{3,}(?![\w/(=])", t):  # « nom_du_reglage Minimum page orientation confidence »
        return False
    if t[:1].isupper() and t.endswith(".") and len(t.split()) >= 3 and not COMMANDE.search(t):  # « Added random_sequence field. »
        return False
    if re.fullmatch(r"\d[\d.,]* [^\W\d_]+(?: [^\W\d_]+)? = \d[\d.,]* [^\W\d_]+(?: [^\W\d_]+)?\.?", t):  # « 1 ingot = 9 nuggets »
        return False
    if CODE.search(t):
        return True
    # suite de valeurs sorties d'un tableau : « 11.15 secondes (Java) / 1.15 secondes (Bedrock) », « §5 dark purple »
    return not t.endswith(".") and (t[:1] == "§" or t[:1].isdigit() or len(re.findall(r"\S*\d\S*", t)) >= 3)


def titre_page(url):
    """« Boss bar · minecraft.wiki », « Speculative · ggml-org/llama.cpp » : le titre d'un fait commun, qui arrive sans sujet, d'après l'adresse de sa preuve."""
    try:
        p = urlparse(str(url))
        site = re.sub(r"^www\.", "", p.hostname or "")
    except ValueError:
        return ""
    morceaux = [unquote(m) for m in p.path.split("/") if m]
    if site == "github.com" and len(morceaux) >= 2:
        site, morceaux = "/".join(morceaux[:2]), morceaux[2:]
    page = re.sub(r"\.(?:html?|mdx?|rst|txt|php|pdf)$", "", morceaux[-1], flags=re.I) if morceaux else ""
    if page.lower() in ("index", "readme"):
        page = morceaux[-2] if len(morceaux) > 1 and page.lower() == "index" else ""
    page = re.sub(r"[\W_]+", " ", page).strip()
    return f"{page[:1].upper()}{page[1:]} · {site}"[:120] if page else site


def textes_publics(base, faits):
    """{id: texte public} : pour chaque fait de « faits » déjà présent dans la base commune reçue (base\\commune.jsonl, celle que commune.telecharger rapatrie) et non privé, le texte TEL QU'IL Y FIGURE
    (jamais le sujet ni le texte écrits chez la personne). Son texte, ou une phrase de sa note (la citation partie), y figure à l'identique (casse et ponctuation mises de côté, 20 signes au moins)."""
    norme = lambda t: re.sub(r"\W+", " ", str(t).lower()).strip()  # noqa: E731 — même règle que commune.norme
    publics = {n: f["texte"] for f in lire(Path(base) / "commune.jsonl") if isinstance(f, dict) and isinstance(f.get("texte"), str) and len(n := norme(f["texte"])) >= 20}
    if not publics:
        return {}
    sortie = {}
    for f in faits:
        if f.get("id") and not prive(f):
            for t in [f.get("texte"), *re.findall(r"« (.*?) »", str(f.get("note") or ""), re.S)]:
                if (n := norme(t)) in publics and len(n) >= 20:
                    sortie[f["id"]] = publics[n]
                    break
    return sortie


def ids_publics(base, faits):
    """Ids des faits de « faits » déjà présents dans la base commune reçue (base\\commune.jsonl, celle que commune.telecharger rapatrie) et non privés : leur texte, ou une phrase de leur note
    (la citation qui est partie), y figure à l'identique (casse et ponctuation mises de côté, 20 signes au moins). Seuls ces faits peuvent nommer un sous-sujet du ciel : tout ce qui sert
    au nom doit déjà être public."""
    return set(textes_publics(base, faits))


@contextlib.contextmanager
def reponse_du_site():
    """Réponse mal formée d'un site (à l'ouverture ou pendant la lecture) : OSError, comme un site en panne. Sinon toute la tâche tombait."""
    try:
        yield
    except http.client.HTTPException as e:
        raise OSError(f"réponse illisible du site ({type(e).__name__})") from e


def _json_web(url, delai):
    """(code HTTP, JSON) d'une page de catalogue (adresse fixe https) ; (0, None) si le réseau ou la réponse échoue."""
    import urllib.error
    import urllib.request
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Argoveil (verification de publication)", "Accept": "application/json"}), timeout=delai) as r:
            return r.status, json.loads(r.read(1_000_000).decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, ValueError, http.client.HTTPException):
        return 0, None


def page_preuve_confirmee(url, delai=15):
    """« public » seulement si l'adresse peut servir de PREUVE de page : pas YouTube (une vidéo n'est jamais une preuve), site connu (domaine_public_connu), publication confirmée. « refus » ou vide sinon (voir publication_confirmee)."""
    return "refus" if lien_youtube(url) else publication_confirmee(url, delai)


def destination_ok(depart, arrivee, delai=15):
    """Une adresse d'un site connu qui renvoie ailleurs (autre fiche, autre chemin, autre site) n'est lue comme telle que si la DESTINATION repasse domaine_public_connu + publication_confirmee ;
    exactement la même adresse : rien à revérifier. Un départ hors des sites connus n'est pas concerné ici."""
    if not domaine_public_connu(depart) or str(arrivee).partition("#")[0] == str(depart).partition("#")[0]:
        return True
    return not ancienne_version(arrivee) and url_partageable(arrivee) is not None and page_preuve_confirmee(arrivee, delai) == "public"  # dès que l'adresse change (requête, http→https compris) : l'URL COMPLÈTE repasse les deux contrôles ; url_partageable écarte ce que le partage refuse


def _meme_fiche(hote, segments, data):
    """La fiche que le catalogue a rendue est bien celle de l'adresse : Modrinth = type de projet + identifiant ou slug ; Hangar = propriétaire + slug (casse mise de côté). Le slug seul ne suffit pas."""
    bas = lambda x: str(x or "").lower()  # noqa: E731
    if hote == "hangar.papermc.io":
        ns = data.get("namespace") if isinstance(data.get("namespace"), dict) else {}
        return bas(ns.get("owner")) == bas(segments[0]) and bas(ns.get("slug")) == bas(segments[1])
    types = {"mod": ("mod",), "plugin": ("mod",), "datapack": ("mod",), "modpack": ("modpack",), "resourcepack": ("resourcepack",), "shader": ("shader",), "project": None}
    attendu = types.get(segments[0])
    return (attendu is None or data.get("project_type") in attendu) and bas(segments[1]) in (bas(data.get("slug")), bas(data.get("id")))


def publication_confirmee(url, delai=15):
    """« public » si le site CONFIRME que la page est publiée pour tout le monde, « refus » s'il dit le contraire (fiche non répertoriée, privée, en attente, introuvable), vide si on ne peut pas savoir
    (réseau, réponse illisible : le fait attend). À appeler AVANT tout envoi, même d'une adresse. Modrinth : API des projets, état « approved » ; Hangar : API des projets, visibilité « public » ;
    YouTube : yt-dlp, disponibilité « public » (une vidéo non répertoriée n'est pas publique). Les autres sites de la liste n'ont pas de page « avec le lien seulement » (documentations, wikis, dépôts publics)."""
    from urllib.parse import quote
    if lien_youtube(url):
        v = visibilite_video(url, delai)
        return "public" if v == "public" else "refus" if v else ""
    if not domaine_public_connu(url):  # hôte et chemin normalisés une fois : tout ce qui n'est pas la fiche canonique d'un site connu est refusé
        return "refus"
    hote, segments, _ = normaliser_url(url)
    if hote == "modrinth.com" and segments[0] != "news":
        code, data = _json_web(f"https://api.modrinth.com/v2/project/{quote(segments[1], safe='')}", delai)
        champ, bon = "status", "approved"
    elif hote == "hangar.papermc.io":
        code, data = _json_web(f"https://hangar.papermc.io/api/v1/projects/{quote(segments[1], safe='')}", delai)
        champ, bon = "visibility", "public"
    else:
        return "public"
    if code == 404:
        return "refus"
    if code != 200 or not isinstance(data, dict):
        return ""
    return "public" if data.get(champ) == bon and _meme_fiche(hote, segments, data) else "refus"


MARQUE_NOMS = "publics-1"   # ciel_places.json dont les exemples, les mots et les noms des sous-sujets viennent seulement de faits publics
EXEMPLES_MIN = 3            # faits publics au moins pour qu'un sous-sujet reçoive un nom de l'IA (ou des mots)


def signature_publics(ids):
    """Empreinte courte d'un ensemble d'ids : le ciel sait si les faits publics ont changé depuis le dernier calcul des noms."""
    import hashlib
    return hashlib.sha1("\n".join(sorted(ids)).encode()).hexdigest()[:16]


def lire(fichier):
    """Lignes JSON du cycle public. Ignore les lignes coupées et les documents privés."""
    fichier = Path(fichier)
    if not fichier.exists():
        return []
    res = []
    for l in fichier.read_text(encoding="utf-8").splitlines():
        try:
            if l.strip():
                entree = json.loads(l)
                if not prive(entree):
                    res.append(entree)
        except ValueError:
            continue
    return res


def ecrire_jsonl(fichier, lignes):
    ecrire_atomique(fichier, "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lignes))


def avis_idees(dossier):
    """{fait d'où vient l'idée: 1 « Utile », -1 « Pas utile »}. Écrit par la fenêtre, lu par idees.py."""
    try:
        r = json.loads((Path(dossier) / "idees_avis.json").read_text(encoding="utf-8"))
        return r if isinstance(r, dict) else {}
    except (OSError, ValueError):
        return {}


def manques_fichier():
    return base() / "manques.jsonl"


BLOCAGE_S = 40 * 60  # avant MUETTE_S (app\\travailleur.py)


def guetter_blocage(actif=True):
    """Étape muette depuis BLOCAGE_S : la ligne où elle est arrêtée s'écrit dans erreurs.log. Rien n'est coupé."""
    try:
        faulthandler.dump_traceback_later(BLOCAGE_S, file=sys.stderr) if actif else faulthandler.cancel_dump_traceback_later()
    except (OSError, ValueError, RuntimeError, AttributeError):  # pas de sortie d'erreurs (fenêtre sans console)
        pass


class Suivi:
    """Avancement d'une étape, lu par la fenêtre : CYCLE_DONNEES\\avancement\\<etape>.json (écrit à chaque unité)."""

    def __init__(self, etape, total, fait=0):
        self.etat = {"etape": etape, "total": total, "fait": fait, "ecoule_s": 0, "en_cours": "", "derniers": [], "fini": False}
        self.debut = datetime.now().timestamp()
        self.chemin = donnees() / "avancement" / f"{etape}.json"
        self.verrou = threading.Lock()  # 2 demandes à la fois : une seule écrit
        self.trouves = {}
        self._ecrire()

    def _ecrire(self):
        with self.verrou:
            self.etat["ecoule_s"] = int(datetime.now().timestamp() - self.debut)
            ecrire_atomique(self.chemin, json.dumps(self.etat, ensure_ascii=False))
        guetter_blocage(not self.etat["fini"])

    def en_cours(self, texte):
        self.etat["en_cours"] = texte[:150]
        self._ecrire()

    def fait(self, ligne):
        self.etat["fait"] += 1
        self.ligne(ligne)

    def ligne(self, ligne):
        """Une ligne de plus à l'écran, sans avancer le compteur."""
        self.etat["derniers"] = (self.etat["derniers"] + [f"{datetime.now():%H:%M}  {ligne}"])[-15:]
        self._ecrire()

    def quoi(self, code):
        """Ce que fait l'étape en ce moment, un code que la page traduit (« co.… »)."""
        self.etat["quoi"] = code
        self._ecrire()

    def aide(self, etat):
        """Vérification pour la base commune, fait par fait (volontaire.Avance), ou None quand elle est finie."""
        self.etat["aide"] = etat
        self._ecrire()

    def partie(self, unite, trouves):
        """Une partie de plus est lue (etat["parties"] = {fait, total, trouves}) : une longue vidéo avance à vue d'œil. trouves = faits de cette unité."""
        with self.verrou:
            self.trouves[unite] = trouves
            p = self.etat["parties"]
            self.etat["parties"] = {**p, "fait": p["fait"] + 1, "trouves": sum(self.trouves.values())}
        self._ecrire()

    def fin(self):
        self.etat.update(fini=True, en_cours="", quoi="", aide=None)  # arrêt au milieu de l'aide : son compteur ne reste pas à l'écran
        self._ecrire()


# ---------- niveaux de source ----------


PUB = re.compile(r"\bpub|promo|sponsor|annonce|advert|partenariat|affili")
OPINION = re.compile(r"\bavis\b|opinion|ressenti|point de vue|t[ée]moignage|jugement|recomm[ae]nd|review|critique")


def type_propre(t):
    """Le type d'un fait. L'IA en invente (« commande », « réglage », « règle ») : c'est un fait à vérifier, pas un avis ; classé « avis », il n'était jamais vérifié."""
    t = str(t or "").strip().lower()
    return t if t in TYPES else "pub" if PUB.search(t) else "avis" if OPINION.search(t) else "outil"


def doc_outil(url, fait):
    """Vrai si l'adresse est la doc officielle d'un outil dont parle ce fait."""
    if re.search(r"\\|/(?:\.|%2e){2}(?:/|$)", url, re.I):  # « latest/../v0.8.5 » ou « mal.com\@docs… » : le navigateur ouvrirait une autre page
        return False
    adresse = site(url) + "/" + url.split("://", 1)[-1].partition("/")[2]
    adresse = re.sub(r"^(learn\.microsoft\.com)/[a-z]{2}-[a-z]{2}/", r"\1/", adresse)  # langue de la page
    src = fait.get("source") or {}
    texte = " ".join(str(x) for x in (fait.get("theme"), fait.get("sujet"), fait.get("texte"), src.get("url"), src.get("doc"), src.get("video"))).lower()
    return any((adresse + "/").startswith(debut) and any(re.search(rf"(?<![a-z0-9]){re.escape(m)}(?![a-z0-9])", texte) for m in mots)
               for debut, mots in OFFICIELLES_OUTILS)


def projet_de(url):
    """« auteur/projet » si l'adresse est l'accueil, un fichier ou une version d'un projet GitHub, sinon "". Pas les tickets, discussions et wikis
    (tout le monde y écrit), ni un commit précis : GitHub y montre aussi ceux des copies."""
    hote, _, reste = url.partition("://")[2].partition("/")
    m = [x for x in re.split(r"[?#]", reste)[0].split("/") if x]
    if not url.startswith("https://") or hote.lower() not in ("github.com", "www.github.com", "raw.githubusercontent.com") or len(m) < 2:
        return ""
    suite = ["blob", *m[2:]] if hote.lower().startswith("raw.") else m[2:]
    if suite and (suite[0] not in ("blob", "tree", "raw", "releases") or suite[0] != "releases" and re.fullmatch(r"[0-9a-f]{7,40}", (suite + [""])[1], re.I)):
        return ""
    return f"{m[0]}/{m[1].removesuffix('.git')}".lower()


NOMS_COMMUNS = {"skills", "docs", "app", "server", "plugin", "plugins", "agent", "agents", "tools", "core", "client", "desktop", "website", "templates", "examples", "claude", "minecraft"}
# un projet n'est pas juge de lui-même : gains, records et comparaisons restent à confirmer ailleurs
VANTE = re.compile(r"\d\s*%|\d\s*ms\b|\d\s*(?:x|×|fois)(?!\w)|\bmeilleure?s?\b|\bmieux que\b|\b(?:plus|moins) \w+ que\b|\bpremière?s?\b|\brecord|\bétoiles\b|\bstars\b|\b(?:réduit|divise|économise|accélère|garanti)\w*", re.I)
_PROJETS = {}


def projets_originaux():
    """Projets reconnus comme l'original et non une copie (cycle\\depots.py) ; relu seulement quand le fichier change."""
    try:
        f = base() / "depots.jsonl"
        cle = str(f), f.stat().st_mtime_ns
    except (OSError, RuntimeError):  # pas encore de liste, ou serveur commun (aucun dossier de données)
        return frozenset()
    if _PROJETS.get("cle") != cle:
        _PROJETS.update(cle=cle, noms=frozenset(d["depot"] for d in lire(f) if d.get("original") and d.get("etat") in ("suivi", "archive")))
    return _PROJETS["noms"]


def nomme(nom, fait):
    """Vrai si le fait nomme ce projet (« claude-mem » = « Claude Mem »), par un nom assez particulier."""
    plat = lambda t: re.sub(r"[\W_]+", " ", str(t).lower()).strip()  # noqa: E731
    n = plat(nom)
    return len(n) >= 3 and n not in NOMS_COMMUNS and f" {n} " in f" {plat(fait.get('sujet', ''))} {plat(fait.get('texte', ''))} "


def page_du_projet(url, fait):
    """Vrai si l'adresse est la page du projet GitHub dont parle ce fait, et que le fait dit comment il marche, pas combien il est bon."""
    p, texte = projet_de(url), str(fait.get("texte", ""))
    auteur, _, nom = p.partition("/")
    autres = {a.lower() for a, b in re.findall(r"([\w-]+)/([\w.-]+)", texte) if b.lower().rstrip(".").removesuffix(".git") == nom} - {auteur}  # auteur mal recopié : la commande installerait une copie
    return p in projets_originaux() and nomme(nom, fait) and not autres and not VANTE.search(texte)


def source(url, fait):
    """Comme site(), mais la doc officielle de l'outil compte à part : elle peut confirmer un fait venu d'un autre projet GitHub."""
    return "doc officielle " + site(url) if doc_outil(url, fait) else site(url)


def site(url):
    from urllib.parse import urlparse
    return (urlparse(url).hostname or "").removeprefix("www.")


PLUSIEURS_PROJETS = (*RECONNUES, "raw.githubusercontent.com", "huggingface.co", "learn.microsoft.com", "docs.nvidia.com", "developers.google.com", "docs.papermc.io")


def lieu(url):
    """Le site, avec le projet là où un site en sert plusieurs (github.com/auteur/projet) : la même phrase y parle du même logiciel."""
    s = site(url)
    if not any(s == h or s.endswith("." + h) for h in PLUSIEURS_PROJETS):
        return s
    return "/".join([s, *urlparse(url).path.lower().strip("/").split("/")[:3 if s.split(".")[-2:] == ["curseforge", "com"] else 2]])  # curseforge.com/minecraft/mc-mods/projet


def niveau(url, fait=None):
    if fait and (doc_outil(url, fait) or page_du_projet(url, fait)):
        return "officielle"
    s = site(url)
    fin = lambda d: s == d or s.endswith("." + d)  # noqa: E731
    if any(fin(d) for d in RECONNUES):  # testé d'abord : hangar.papermc.io est reconnu, pas officiel
        return "reconnue"
    return "officielle" if any(fin(d) for d in OFFICIELLES) else "autre"


def valider(f):
    if prive(f):
        raise ValueError("Un fait privé ne peut pas entrer dans la base du cycle public.")
    manque = [c for c in CHAMPS if c not in f]
    if manque:
        raise ValueError(f"champs manquants {manque} : {f}")
    if f["type"] not in TYPES or f["statut"] not in STATUTS:
        raise ValueError(f"type ou statut inconnu : {f}")
    if not re.fullmatch(r"[a-z0-9-]+", f["theme"]):
        raise ValueError(f"thème en minuscules-tirets attendu : {f['theme']}")
    if not isinstance(f["source"], dict) or not f["source"].get("video"):
        raise ValueError(f"source.video manquante : {f}")
    if f["statut"] == "verifie" and not f["preuve"].startswith("http"):
        raise ValueError(f"un fait vérifié doit avoir un lien de preuve : {f}")
    if f["type"] in ("avis", "pub") and f["statut"] == "verifie":
        raise ValueError(f"un avis ou une pub n'est jamais « vérifié » : {f}")


# ---------- la base ----------
def numero_suivant(faits):
    """Le plus grand numéro déjà donné, plus un. Compter les lignes redonnait des numéros pris quand des lignes avaient été retirées."""
    return max([len(faits), *(int(m[1]) for f in faits if (m := re.fullmatch(r"F(\d+)", str(f.get("id")))))]) + 1


def ajouter(nouveaux, lot, sans_fait=()):
    """Ajoute les faits d'un lot et marque les vidéos traitées. Sans danger si on le rejoue : un lot déjà ajouté
    (champ "lot" dans faits.jsonl) n'est jamais ajouté deux fois."""
    for f in nouveaux:
        valider(f)
    chemin = base() / "faits.jsonl"
    faits = lire(chemin)
    if nouveaux and not any(f.get("lot") == lot for f in faits):
        ajout = [{"id": f"F{i:05}", **f, "lot": lot, "date": f.get("date") or date.today().isoformat()}
                 for i, f in enumerate(nouveaux, numero_suivant(faits))]
        ecrire_jsonl(chemin, faits + ajout)
    videos = {f["source"]["video"] for f in nouveaux} | set(sans_fait)
    deja = mots(base() / "traites.txt")
    for v in sorted(videos - deja):
        ajouter_ligne(base() / "traites.txt", v)


def manque(theme, notion, pourquoi, source=""):
    """Note une notion citée sans être expliquée (sans doublon). Elle sera lue par l'étape « pages »."""
    if any(m["notion"].lower() == notion.lower() and m["theme"] == theme for m in lire(manques_fichier())):
        return False
    ajouter_ligne(manques_fichier(), json.dumps({
        "theme": theme, "notion": notion, "pourquoi": pourquoi, "source": source, "statut": "ouvert",
        "videos": [], "date": date.today().isoformat()}, ensure_ascii=False))
    return True


def bilan(theme, fs, compte, manques_ouverts):
    """« à creuser », « à jour » ou « hors projet », avec la raison. Hors projet = thème sans but dans les réglages."""
    if not but_du_theme(theme):
        return "hors projet", "aucun but n'est réglé pour ce thème"
    videos = list(dict.fromkeys(f["source"]["video"] for f in fs))
    recents = videos[-5:]
    apport = sum(1 for f in fs if f["source"]["video"] in recents and f["statut"] == "verifie")
    if compte["conflit"]:
        return "à creuser", f"{compte['conflit']} conflit(s) à trancher"
    if manques_ouverts:
        return "à creuser", f"{manques_ouverts} notion(s) qui manquent encore"
    if compte["verifie"] < MIN_EXPERT:
        return "à creuser", f"seulement {compte['verifie']} faits vérifiés (il en faut {MIN_EXPERT})"
    if len(videos) >= 5 and apport <= 2:
        return "à jour", f"les 5 dernières vidéos n'ont apporté que {apport} fait(s) vérifié(s)"
    return "à creuser", f"les dernières vidéos apportent encore {apport} faits vérifiés"


def generer():
    """Refait SOMMAIRE.md et un fichier .md par thème, depuis faits.jsonl."""
    faits = lire(base() / "faits.jsonl")
    par_theme = defaultdict(list)
    for f in faits:
        par_theme[f["theme"]].append(f)
    dossier = base() / "themes"
    dossier.mkdir(exist_ok=True)
    for vieux in dossier.glob("*.md"):
        if vieux.stem not in par_theme:
            vieux.unlink()  # fichier généré, refait à chaque fois
    ouverts = defaultdict(int)
    for m in lire(manques_fichier()):
        if m["statut"] in ("ouvert", "doc_a_lire", "doc_lue"):
            ouverts[m["theme"]] += 1
    sommaire = ["# Sommaire de la base de connaissances", "",
                "Fichier généré : ne pas modifier à la main. Seuls les faits « Vérifié » s'utilisent tels quels.", "",
                "| Thème | Bilan | Pourquoi | Vérifiés | Non vérifiés | En conflit | Faux |", "|---|---|---|---|---|---|---|"]
    for theme in sorted(par_theme):
        fs = par_theme[theme]
        compte = {s: sum(f["statut"] == s for f in fs) for s in STATUTS}
        etat, pourquoi = bilan(theme, fs, compte, ouverts[theme])
        sommaire.append(f"| [{theme}](themes/{theme}.md) | {etat} | {pourquoi} | {compte['verifie']} | "
                        f"{compte['non_verifie']} | {compte['conflit']} | {compte['faux']} |")
        page = [f"# {theme}", "", "Généré depuis `faits.jsonl` : ne pas modifier à la main.", ""]
        for statut, titre in STATUTS.items():
            groupe = [f for f in fs if f["statut"] == statut]
            if not groupe:
                continue
            page += [f"## {titre}", ""]
            for f in sorted(groupe, key=lambda f: f["sujet"]):
                s = f["source"]
                src = f"[{s['video']}{' ' + s['minutage'] if s.get('minutage') else ''}]({s.get('url', '')})"
                fin = f" Preuve : {f['preuve']}." if f["preuve"] else ""
                note = f" ({f['note']})" if f["note"] else ""
                page.append(f"- **{f['id']} · {f['sujet']}** ({f['type']}) : {f['texte']}{note} Source : {src}.{fin} "
                            f"Daté du {f['date']}.")
            page.append("")
        ecrire_atomique(dossier / f"{theme}.md", "\n".join(page))
    ecrire_atomique(base() / "SOMMAIRE.md", "\n".join(sommaire) + "\n")


def ouvrir_local(requete, timeout):
    """Parle au moteur du PC sans passer par un relais ni suivre une redirection."""
    import urllib.request

    url = requete if isinstance(requete, str) else requete.full_url
    if not re.fullmatch(r"http://127\.0\.0\.1:[0-9]{1,5}/(?:health|v1/chat/completions|v1/embeddings|v1/rerank)", url):
        raise ValueError("L'adresse du moteur doit être sur cet ordinateur.")

    class SansRedirection(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    ouvrir = urllib.request.build_opener(urllib.request.ProxyHandler({}), SansRedirection())
    return ouvrir.open(requete, timeout=timeout)


_CACHE_WEB = {}
_WEB_EN_COURS = set()
_CONDITION_WEB = threading.Condition()
_REPRISE_WEB = 0.0


def attente_web(essai, demande=None):
    """Secondes à attendre avant un nouvel essai : ce que le site demande (2 min au plus), sinon 10, 20, 40 s.
    Un peu de hasard en plus, pour que plusieurs PC saturés ne reviennent pas tous à la même seconde."""
    import random
    try:
        return min(120.0, max(0.0, float(demande)))
    except (TypeError, ValueError):
        return 10 * 2 ** essai + random.uniform(0, 5)


def recherche_web(requete, site=None, maxi=10, exclure=(), objectif="", apres=""):
    """Recherche web (Keenable sans clé, puis les moteurs dont la personne a collé une clé) : [{title, url, snippet, …}]. Lève OSError/ValueError si ça échoue.
    site : un seul, ou plusieurs séparés par des virgules (une seule recherche pour tous).
    objectif : le but de l'utilisateur, que le moteur utilise pour classer les pages. apres : « 7d » = pages des 7 derniers jours."""
    if apres:
        return _recherche_web(requete, site, maxi, exclure, objectif, apres)[1]
    exclure = tuple(exclure)
    cle = requete, site, maxi, exclure, objectif
    with _CONDITION_WEB:
        _CONDITION_WEB.wait_for(lambda: cle not in _WEB_EN_COURS)
        maintenant = time.monotonic()
        for k, (expiration, _) in list(_CACHE_WEB.items()):
            if expiration <= maintenant:
                del _CACHE_WEB[k]
        if cle in _CACHE_WEB:
            return json.loads(_CACHE_WEB[cle][1])["results"]
        _WEB_EN_COURS.add(cle)
    try:
        texte, resultats = _recherche_web(requete, site, maxi, exclure, objectif, apres)
        with _CONDITION_WEB:
            _CACHE_WEB[cle] = time.monotonic() + 600, texte
        return resultats
    finally:
        with _CONDITION_WEB:
            _WEB_EN_COURS.remove(cle)
            _CONDITION_WEB.notify_all()


TINYFISH = "https://api.search.tinyfish.ai"
_REPOS_WEB = {}  # (moteur, avec clé ou non) -> heure à laquelle il peut resservir


class LimiteWeb(OSError):
    """Ce moteur ne répond pas. « attente » : secondes avant d'y revenir s'il est à sa limite, 0 pour une panne."""
    def __init__(self, texte, attente=0):
        super().__init__(texte)
        self.attente = attente


@mesures.chrono("recherche web")
@reponse_du_site()
def _recherche_web(requete, site, maxi, exclure, objectif, apres):
    """(texte JSON, résultats). Sans clé dans les Réglages : Keenable seul. Avec : Keenable sans clé, puis TinyFish,
    puis Keenable avec la clé, dont les appels sont comptés par mois. Chaque moteur est essayé une fois ; si tous sont à leur limite, une courte attente."""
    import cles
    if not (cles.lire("keenable") or cles.lire("tinyfish")):
        return _keenable_seul(requete, site, maxi, exclure, objectif, apres)
    erreur = OSError("recherche web : tous les moteurs sont à leur limite")
    for tour in range(2):
        voies = [("keenable", "")] + [(n, c) for n in ("tinyfish", "keenable") if (c := cles.lire(n))]
        if site == "tiktok.com":  # la durée des vidéos est lue dans les extraits de Keenable (recherche.choisir_tiktok)
            voies = [v for v in voies if v[0] != "tinyfish"]
        for nom, cle in voies:
            if _REPOS_WEB.get((nom, bool(cle)), 0) > time.monotonic():
                continue
            try:
                resultats = (_tinyfish if nom == "tinyfish" else _keenable)(cle, requete, site, maxi, exclure, objectif, apres)
                return json.dumps({"results": resultats}, ensure_ascii=False), resultats
            except LimiteWeb as e:
                erreur = e
                _REPOS_WEB[nom, bool(cle)] = time.monotonic() + e.attente
        attente = min(_REPOS_WEB[n, bool(c)] for n, c in voies) - time.monotonic()
        if tour or not 0 < attente <= 120:  # une panne ne s'attend pas : le fait sera repris plus tard
            break
        time.sleep(attente)
    raise erreur


def _appel_moteur(nom, cle, req):
    """Réponse JSON d'un moteur de recherche. Tout refus devient LimiteWeb : le moteur suivant prend le relais. La clé n'est jamais citée."""
    import urllib.error
    import urllib.request
    import cles
    if cle:
        req.add_unredirected_header("X-API-Key", cle)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if cle and e.code == 401:
            cles.refusee(nom)
        corps = e.read(2000).decode("utf-8", "replace") if e.fp else ""
        demande = str((e.headers or {}).get("Retry-After") or "")
        epuise = e.code in (402, 403) or "exhausted" in corps  # quota du jour ou du mois fini : retour dans une heure
        attente = 3600 if epuise else 0 if e.code != 429 else min(3600, int(demande)) if demande.isdigit() else 60
        raise LimiteWeb(f"{nom} : refus {e.code}", attente) from None
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise LimiteWeb(f"{nom} : {type(e).__name__}") from None


def _arguments_keenable(requete, site, maxi, exclure, objectif, apres):
    if site and "," in site:  # plusieurs sites : opérateurs de Keenable (TinyFish prend la liste telle quelle)
        requete, site = f"{requete} {' OR '.join('site:' + s for s in site.split(','))}", None
    args = {"query": requete, "max_results": maxi, "output_format": "json", "exclude_domains": [*exclure, *ECARTES],
            **({"objective": objectif} if objectif else {}), **({"published_after": apres} if apres else {}), **({"site": site} if site else {})}
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search_web_pages", "arguments": args}}).encode()


def _keenable(cle, *demande):
    import urllib.request
    import cles
    rep = _appel_moteur("keenable", cle, urllib.request.Request(KEENABLE, _arguments_keenable(*demande), {
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}))
    texte = ""
    try:
        resultat = rep.get("result") or {}
        texte = str((resultat.get("content") or [{}])[0].get("text", ""))
        resultats = json.loads(texte).get("results")
        if not rep.get("error") and not resultat.get("isError") and isinstance(resultats, list):
            return resultats
    except (ValueError, AttributeError, TypeError, IndexError, KeyError):
        pass  # texte d'erreur (limite d'appels) au lieu des résultats
    if cle and "invalid_api_key" in texte + json.dumps(rep):
        cles.refusee("keenable")
    attente = re.search(r"Retry after: (\d+)s", texte)
    raise LimiteWeb(f"recherche web sans résultats : {texte[:150]!r}", min(3600, int(attente[1])) if attente else 0)


def _tinyfish(cle, requete, site, maxi, exclure, objectif, apres):
    import urllib.request
    from urllib.parse import urlencode
    ecartes = [*exclure, *ECARTES]
    q = {"query": requete[:2000], **({"purpose": objectif[:2000]} if objectif else {}), **({"include_domains": site} if site else {})}
    if re.search(r"[àâçéèêëîïôùûœ]|\b(?:le|la|les|des|du|une?|pour|avec|dans|sur)\b", requete, re.I):
        q |= {"language": "fr", "location": "FR"}  # sinon : anglais, États-Unis
    if apres:
        q["recency_minutes"] = int(apres.removesuffix("d")) * 1440
    if not site:
        while len(",".join(ecartes)) > 1000:  # limite de TinyFish ; le tri ci-dessous retire le reste
            ecartes.pop(0)
        q["exclude_domains"] = ",".join(ecartes)
    rep = _appel_moteur("tinyfish", cle, urllib.request.Request(f"{TINYFISH}?{urlencode(q)}", headers={"User-Agent": "argoveil", "Accept": "application/json"}))
    resultats = rep.get("results") if isinstance(rep, dict) else None
    if not isinstance(resultats, list):
        raise LimiteWeb("tinyfish : réponse illisible")
    refuses = {*exclure, *ECARTES}
    return [r for r in resultats if isinstance(r, dict) and str(r.get("url", "")).startswith("http")
            and not any(globals()["site"](r["url"]) == d or globals()["site"](r["url"]).endswith("." + d) for d in refuses)][:maxi]


def _keenable_seul(requete, site, maxi, exclure, objectif, apres):
    import urllib.error
    import urllib.request
    from datetime import timezone
    from email.utils import parsedate_to_datetime

    global _REPRISE_WEB
    req = urllib.request.Request(KEENABLE, _arguments_keenable(requete, site, maxi, exclure, objectif, apres), {
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    texte = ""
    for essai in range(4):  # saturé (trop d'appels, panne passagère) : on attend un peu plus à chaque fois
        while True:
            with _CONDITION_WEB:
                reste = _REPRISE_WEB - time.monotonic()
            if reste <= 0:
                break
            time.sleep(reste)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                rep = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            demande = e.headers.get("Retry-After") if e.headers is not None else None
            if e.code == 429:
                try:
                    date_reprise = parsedate_to_datetime(demande)
                    date_reprise = date_reprise.replace(tzinfo=date_reprise.tzinfo or timezone.utc)
                    demande = date_reprise.timestamp() - time.time()
                except (TypeError, ValueError, OverflowError, OSError):
                    pass
                with _CONDITION_WEB:
                    _REPRISE_WEB = max(_REPRISE_WEB, time.monotonic() + attente_web(essai, demande))
                if essai == 3:
                    raise
            elif e.code in (500, 502, 503, 504) and essai < 3:
                time.sleep(attente_web(essai, demande))
            else:
                raise
            continue
        except TimeoutError:
            if essai == 3:
                raise
            time.sleep(attente_web(essai))
            continue
        resultat = rep.get("result") or {}
        texte = (resultat.get("content") or [{}])[0].get("text", "")
        try:
            resultats = json.loads(texte).get("results")
            if not rep.get("error") and not resultat.get("isError") and isinstance(resultats, list):
                return texte, resultats
        except (ValueError, AttributeError):
            pass  # le moteur répond parfois un texte d'erreur (limite d'appels) au lieu des résultats
        if essai < 3:
            time.sleep(attente_web(essai))
    raise OSError(f"recherche web sans résultats : {texte[:150]!r}")  # OSError : chaque appelant le gère déjà
