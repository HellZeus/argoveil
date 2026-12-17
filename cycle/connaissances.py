"""Base de connaissances du cycle (logiciel partagé). Tout se range dans CYCLE_DONNEES\\base\\ :
faits.jsonl (les faits), manques.jsonl (notions à chercher), candidats\\ (faits à vérifier), lots\\, themes\\, SOMMAIRE.md.

Les chemins viennent des variables d'environnement : CYCLE_DONNEES, CYCLE_REGLAGES, CYCLE_YT2MD, CYCLE_ANALYSES.
Les sujets suivis sont dans reglages.json, clé "buts" : {"nom-du-theme": "phrase du but"}. Un thème sans but est ignoré.
Annuler : supprimer le dossier base\\ (rien d'autre n'est touché).
"""
import json
import os
import re
import subprocess
import threading
import time
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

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
    ("learn.microsoft.com/", ("microsoft", "windows", "azure", "powershell", "directx", "visual studio", "wsl")))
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


def reglages():
    """Relu seulement si le fichier a changé : le comptage du travail l'appelait 15 000 fois (3 s). Ne pas modifier le résultat."""
    p = _env("CYCLE_REGLAGES")
    s = p.stat()
    cle = (str(p), s.st_mtime_ns, s.st_size)
    if _REGLAGES.get("cle") != cle:
        _REGLAGES.update(cle=cle, valeur=json.loads(p.read_text(encoding="utf-8")))
    return _REGLAGES["valeur"]


def nv():
    return _env("CYCLE_YT2MD") / "models" / "native-vision"


_carte = []


def grande_carte():
    """Vrai si la carte graphique a au moins 10 Go : 2 demandes à la fois et le modèle de sens y tiennent à côté de Qwen."""
    if not _carte:
        try:
            s = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True,
                               text=True, errors="replace", timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            _carte.append(int(s.stdout.split()[0]) >= 10000)
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            _carte.append(False)
    return _carte[0]


def ytdlp():
    return _env("CYCLE_YT2MD") / ".venv" / "Scripts" / "yt-dlp.exe"


def buts():
    return reglages().get("buts") or {}


def but_du_theme(theme):
    """Le but du thème (reglages.json) ; "" si le thème n'a pas de but : il est alors ignoré."""
    for nom, but in buts().items():
        if theme.startswith(nom.strip()):
            return str(but).strip()
    return ""


def rang(theme):
    """0 = sujet en priorité, 1 = les autres."""
    return 0 if str(theme).startswith(tuple(reglages().get("priorites") or ()) or "\0") else 1


def en_attente(theme):
    """Sujet en pause ; ou sujet ordinaire tant qu'un sujet en priorité existe et que des vidéos attendent. Rien n'est perdu : il reprend ensuite."""
    r = reglages()
    if str(theme).startswith(tuple(r.get("pauses") or ()) or "\0"):
        return True
    return bool(r.get("priorites")) and rang(theme) == 1 and any((donnees() / "file" / "a_faire").glob("*.txt"))


def actif(theme):
    """Le sujet a un but et n'attend pas."""
    return bool(but_du_theme(theme)) and not en_attente(theme)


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


def manques_fichier():
    return base() / "manques.jsonl"


class Suivi:
    """Avancement d'une étape, lu par la fenêtre : CYCLE_DONNEES\\avancement\\<etape>.json (écrit à chaque unité)."""

    def __init__(self, etape, total, fait=0):
        self.etat = {"etape": etape, "total": total, "fait": fait, "ecoule_s": 0, "en_cours": "", "derniers": [], "fini": False}
        self.debut = datetime.now().timestamp()
        self.chemin = donnees() / "avancement" / f"{etape}.json"
        self.verrou = threading.Lock()  # 2 demandes à la fois : une seule écrit
        self._ecrire()

    def _ecrire(self):
        with self.verrou:
            self.etat["ecoule_s"] = int(datetime.now().timestamp() - self.debut)
            ecrire_atomique(self.chemin, json.dumps(self.etat, ensure_ascii=False))

    def en_cours(self, texte):
        self.etat["en_cours"] = texte[:150]
        self._ecrire()

    def fait(self, ligne):
        self.etat["fait"] += 1
        self.etat["derniers"] = (self.etat["derniers"] + [f"{datetime.now():%H:%M}  {ligne}"])[-15:]
        self._ecrire()

    def fin(self):
        self.etat.update(fini=True, en_cours="")
        self._ecrire()


# ---------- niveaux de source ----------


def doc_outil(url, fait):
    """Vrai si l'adresse est la doc officielle d'un outil dont parle ce fait."""
    adresse = site(url) + "/" + url.split("://", 1)[-1].partition("/")[2]
    adresse = re.sub(r"^(learn\.microsoft\.com)/[a-z]{2}-[a-z]{2}/", r"\1/", adresse)  # langue de la page
    src = fait.get("source") or {}
    texte = " ".join(str(x) for x in (fait.get("theme"), fait.get("sujet"), fait.get("texte"), src.get("url"), src.get("doc"), src.get("video"))).lower()
    return any((adresse + "/").startswith(debut) and any(re.search(rf"(?<![a-z0-9]){re.escape(m)}(?![a-z0-9])", texte) for m in mots)
               for debut, mots in OFFICIELLES_OUTILS)


def source(url, fait):
    """Comme site(), mais la doc officielle de l'outil compte à part : elle peut confirmer un fait venu d'un autre projet GitHub."""
    return "doc officielle " + site(url) if doc_outil(url, fait) else site(url)


def site(url):
    from urllib.parse import urlparse
    return (urlparse(url).hostname or "").removeprefix("www.")


def niveau(url, fait=None):
    if fait and doc_outil(url, fait):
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
def ajouter(nouveaux, lot, sans_fait=()):
    """Ajoute les faits d'un lot et marque les vidéos traitées. Sans danger si on le rejoue : un lot déjà ajouté
    (champ "lot" dans faits.jsonl) n'est jamais ajouté deux fois."""
    for f in nouveaux:
        valider(f)
    chemin = base() / "faits.jsonl"
    faits = lire(chemin)
    if nouveaux and not any(f.get("lot") == lot for f in faits):
        ajout = [{"id": f"F{i:05}", **f, "lot": lot, "date": f.get("date") or date.today().isoformat()}
                 for i, f in enumerate(nouveaux, len(faits) + 1)]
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
    """Recherche web Keenable (gratuite, sans clé) : [{title, url, snippet, …}]. Lève OSError/ValueError si ça échoue.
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


def _recherche_web(requete, site, maxi, exclure, objectif, apres):
    import urllib.error
    import urllib.request
    from datetime import timezone
    from email.utils import parsedate_to_datetime

    global _REPRISE_WEB
    args = {"query": requete, "max_results": maxi, "output_format": "json"}
    if objectif:
        args["objective"] = objectif
    if apres:
        args["published_after"] = apres
    if site:
        args["site"] = site
    args["exclude_domains"] = [*exclure, *ECARTES]
    appel = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search_web_pages", "arguments": args}}
    req = urllib.request.Request(KEENABLE, json.dumps(appel).encode(), {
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
