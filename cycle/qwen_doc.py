"""Étape « pages » : Qwen (local, gratuit) lit des pages web pour les notions qui manquent (manques.jsonl).

Pour chaque manque « ouvert » ou « doc_a_lire » dont le thème a un but dans les réglages :
  1. recherche web publique (sites officiels du thème si connus, sinon tout le web écrit, sans vidéos) ;
  2. page enregistrée en texte dans base\\docs\\<nom>.txt ;
  3. Qwen en tire des faits AVEC une citation recopiée mot pour mot ;
  4. tout fait dont la citation n'est pas dans la page est rejeté ; les autres vont dans base\\candidats\\doc_<nom>.json ;
  5. le manque passe en « doc_lue » ou « doc_introuvable ».
Arrêt à tout moment : chaque manque fini est écrit tout de suite (manques.jsonl remplacé en une fois), et sauté ensuite.
"""
import contextlib
import hashlib
import http.client
import ipaddress
import json
import os
import random
import re
import socket
import ssl
import sys
import io
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesures  # noqa: E402
import carte  # noqa: E402
import categories as A  # noqa: E402
import connaissances as C  # noqa: E402
import documents  # noqa: E402
import qwen_tri  # noqa: E402

SITES = {"minecraft-": ("minecraft.wiki", "modrinth.com", "docs.papermc.io", "mythiccraft.io", "git.mythiccraft.io", "github.com"),
         "outils-ia": ("code.claude.com", "docs.claude.com", "docs.anthropic.com")}
VIDEO_SITES = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com", "facebook.com", "twitch.tv")
UA = {"User-Agent": "cycle_connaissances/1.0 (script local)"}  # minecraft.wiki refuse les faux navigateurs
CONSIGNE = """Tu lis une page de documentation pour la base de connaissances de l'utilisateur.
On te donne la notion cherchée, son but, puis le texte de la page.
Relève seulement les faits concrets et réutilisables SUR CETTE NOTION : commande, réglage, valeur, règle, chiffre.
"texte" = une phrase complète en français, qui se comprend seule, sans la page ni le sujet : elle nomme la chose et dit ce qu'elle fait ou vaut.
Mauvais : « /stop », « 60 secondes », « Default: true ». Bon : « La commande /stop arrête la session en arrière-plan. »
Garde tels quels les noms, commandes et valeurs. Dans un tableau, « | » sépare les cases : lis le titre des colonnes.
Pour chaque fait, "citation" = UNE phrase de la page recopiée MOT POUR MOT (au moins 20 caractères), qui prouve le fait.
N'invente rien : si la page ne dit rien d'utile, réponds {"faits": [], "notions": []}.
Réponds en JSON seulement, en français (la citation reste dans la langue de la page) :
{"faits": [{"theme": "...", "sujet": "court", "texte": "1 ou 2 phrases", "type": "outil|astuce|chiffre", "minutage": "", "citation": "..."}],
 "notions": [], "produit": "nom du logiciel, du jeu ou du plugin que cette page documente, recopié de la page, ou vide"}""" + qwen_tri.PAS_VIDE


# Modrinth : données lues par son API publique (ses règles l'autorisent, mais interdisent d'entraîner une IA avec).
# Stack Exchange : ne pas brancher, ses règles interdisent la collecte automatique pour un outil d'IA sans accord écrit (17/12/2026).
SERVEURS_MC = ("paper", "spigot", "bukkit", "purpur", "folia", "velocity")
FICHE_MODRINTH = re.compile(r"https?://(?:www\.)?modrinth\.com/(?:plugin|mod|datapack|project)/([\w!@$.+-]+)/?(?:[?#].*)?$")


@C.reponse_du_site()
def api_modrinth(chemin):
    with urllib.request.urlopen(urllib.request.Request("https://api.modrinth.com/v2/" + chemin, headers=UA), timeout=30) as r:
        return json.load(r)


def plugin_modrinth(notion):
    """Adresse du plugin de serveur qui porte exactement ce nom ; moins de 5 000 téléchargements : sans doute un homonyme."""
    nu = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())  # noqa: E731
    q = urllib.parse.urlencode({"query": notion[:80], "limit": 10, "facets": json.dumps([[f"categories:{s}" for s in SERVEURS_MC]])})
    trouves = [p for p in api_modrinth("search?" + q)["hits"] if nu(notion) and nu(notion) in (nu(p["title"]), nu(p["slug"])) and p["downloads"] >= 5000]
    return "https://modrinth.com/plugin/" + max(trouves, key=lambda p: p["downloads"])["slug"] if trouves else ""


def fiche_modrinth(nom):
    p = api_modrinth("project/" + urllib.parse.quote(nom))
    versions, corps = p["game_versions"], re.sub(r"!\[[^\]]*\]\([^)]*\)", "", p.get("body") or "")  # images
    corps = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", corps)  # liens : le texte seul
    corps = re.sub(r"\*\*|`", "", corps)  # gras et code : Qwen les enlève en recopiant, sa citation devenait introuvable
    minecraft = f", pour Minecraft {versions[0]} à {versions[-1]}" if versions else ""
    lignes = [f"{p['title']} marche avec {', '.join(p['loaders'])}{minecraft} (mis à jour le {p['updated'][:10]} sur Modrinth, "
              f"licence {p['license'].get('name') or p['license']['id']}).", f"{p['title']} : {p['description']}"]
    if p.get("source_url"):
        lignes.append(f"Code source de {p['title']} : {p['source_url']}")
    return "\n".join(lignes) + "\n" + html_en_texte(corps)


def sites_du_theme(theme):
    return next((s for debut, s in SITES.items() if theme.startswith(debut)), ())


@C.reponse_du_site()
def chercher_page(notion, sites, but=""):
    """minecraft.wiki : recherche par son API officielle (MediaWiki). Autres sites : recherche web publique."""
    for site in sites:
        time.sleep(3)  # pause polie
        if site == "minecraft.wiki":
            q = urllib.parse.urlencode({"action": "opensearch", "search": notion, "limit": 1, "format": "json"})
            with urllib.request.urlopen(urllib.request.Request("https://minecraft.wiki/api.php?" + q, headers=UA), timeout=30) as r:
                liens = json.load(r)[3]
            if liens:
                return liens[0]
            continue
        if site == "modrinth.com":
            if lien := plugin_modrinth(notion):
                return lien
            continue
        objectif = f"Documentation écrite à jour sur {notion}, utile pour ce but : {but}" if but else ""
        for r in C.recherche_web(f"{notion} documentation", site=site, maxi=5, objectif=objectif):
            lien = r.get("url", "")
            if site != "github.com" or "/wiki" in lien:
                return lien
    if not sites:
        objectif = f"Guide ou documentation écrite à jour sur {notion}, utile pour ce but : {but}" if but else ""
        for r in C.recherche_web(f"{notion} guide documentation", maxi=5, exclure=VIDEO_SITES, objectif=objectif):
            if r.get("url", "").startswith("http"):
                return r["url"]
    return ""


class _Texte(HTMLParser):
    IGNORE = {"script", "style", "nav", "header", "footer", "noscript", "svg", "template"}  # template : données cachées, 500 000 caractères sur certaines pages

    def __init__(self):
        super().__init__()
        self.morceaux, self.saute = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORE:
            self.saute += 1
        elif tag in ("p", "br", "li", "tr", "h1", "h2", "h3", "h4", "pre", "div"):
            self.morceaux.append("\n")
        elif tag in ("td", "th", "dt", "dd"):  # sans séparation, les cases d'un tableau se collent : « toolsNoTools the subagent… »
            self.morceaux.append(" | " if tag in ("td", "th") else "\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORE and self.saute:
            self.saute -= 1

    def handle_data(self, data):
        if not self.saute:
            self.morceaux.append(data)


def html_en_texte(html):
    p = _Texte()
    p.feed(html)
    texte = re.sub(r"(\|)\s*\n\s*", r"\1 ", "".join(p.morceaux))  # <td><p>…</p></td> : la case reste sur sa ligne
    return "\n".join(l for l in (re.sub(r"[ \t]+", " ", x).strip().removeprefix("| ") for x in texte.splitlines()) if l.strip("| "))


TITRE_HTML = re.compile(r"(?is)<h([1-6])\b[^>]{0,500}>(.{0,1200}?)</h\1\s*>")  # bornes : une page piégée ne bloque pas le serveur


def titre_de_partie(html, citation):
    """Titre (h1 à h6) de la partie de la page où se trouve la citation, ou ""."""
    marque = TITRE_HTML.sub(lambda m: "<p>\x02" + " ".join(re.sub(r"<[^>]*>", "", m[2]).split()) + "\x03</p>", html)
    morceaux = re.split("\x02([^\x02\x03]*)\x03", html_en_texte(marque))  # [avant, titre, texte, titre, texte…]
    voulu = C.passage_normal(citation or "")
    for titre, texte in zip(morceaux[1::2], morceaux[2::2]):
        if voulu and voulu in C.passage_normal(texte):
            return re.sub(r"\[(?:modifier|edit)[^\]]*\]|[¶\u200b\ufeff]|^\s*#+|\s#\s*$", "", titre, flags=re.I).strip()[:80]  # « [modifier] », ancres
    return ""


ARRIVEES = {}  # adresse demandée -> adresse lue, quand la page a renvoyé vers un autre site


def arrivee(url):
    """L'adresse vraiment lue par telecharger() : c'est elle qui compte pour la preuve et le niveau de confiance."""
    return ARRIVEES.get(url, url)


def decoder(brut, charset):
    """Un site peut annoncer un codage qui n'existe pas (« none » vu le 16/12/2026) : on lit alors en utf-8."""
    try:
        return brut.decode(charset or "utf-8", "replace")
    except LookupError:
        return brut.decode("utf-8", "replace")


_ARRIVEE = threading.local()


class AdressePrivee(OSError):
    """Le site (ou son nom, résolu à l'instant de la lecture) pointe vers une adresse privée, locale ou de lien local : la page n'est pas sur Internet."""


def connexion_sure(adresse, timeout=20, source_address=None, **_):
    """Connexion seulement vers une adresse publique (comme chef.connexion_sure) : un lien trouvé sur le web ne doit pas
    faire lire une machine de la maison. Le contrôle porte sur l'adresse vraiment utilisée, donc aussi à chaque redirection."""
    hote, port = adresse
    if port not in (80, 443):
        raise OSError("port refusé")
    trouvees = socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM)
    for _f, _g, _p, _, cible in trouvees:  # toutes les adresses du nom : une seule privée suffit à refuser (pas de choix « au hasard » entre publique et privée)
        ip = ipaddress.ip_address(cible[0].split("%")[0])
        if not (getattr(ip, "ipv4_mapped", None) or ip).is_global or ip.is_multicast:
            raise AdressePrivee("adresse privée refusée")
    for famille, genre, proto, _, cible in trouvees:
        s = socket.socket(famille, genre, proto)
        s.settimeout(timeout)
        try:
            s.connect(cible)
            return s
        except OSError:
            s.close()
    raise OSError("site injoignable")


class _Http(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connexion_sure


class _Https(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connexion_sure


class _OuvreHttp(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_Http, req)


class _OuvreHttps(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Https, req, context=ssl.create_default_context())


class RedirectionRefusee(OSError):
    """Un site connu renvoie vers une destination qui n'est pas confirmée publique : elle n'est PAS suivie (aucune requête n'y part)."""


class _Redirection(urllib.request.HTTPRedirectHandler):
    """Chaque destination est contrôlée AVANT d'être suivie (C.destination_ok contre l'adresse de départ), quand la requête porte « stricte »."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        depart = getattr(req, "depart", req.full_url)
        if getattr(req, "stricte", False) and not C.destination_ok(depart, urllib.parse.urljoin(req.full_url, newurl)):
            raise RedirectionRefusee(f"destination non confirmée publique : {depart[:100]}")
        nouvelle = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nouvelle is not None:
            nouvelle.depart, nouvelle.stricte = depart, getattr(req, "stricte", False)
        return nouvelle


_URLOPEN = urllib.request.urlopen  # shortcut: si un essai remplace urlopen, on l'appelle tel quel ; en vrai on passe toujours par l'ouvreur sûr


def ouvreur_sur():
    """Monté à la main : ni fichier local, ni ftp, ni proxy, et JAMAIS de cookie ni d'identifiant (pas de HTTPCookieProcessor) : toute page lue par l'application l'est sans session."""
    ouvreur = urllib.request.OpenerDirector()
    for h in (_OuvreHttp, _OuvreHttps, _Redirection, urllib.request.HTTPDefaultErrorHandler, urllib.request.HTTPErrorProcessor,
              urllib.request.UnknownHandler):
        ouvreur.add_handler(h())
    return ouvreur


def ouvrir(req, timeout=30):
    if urllib.request.urlopen is not _URLOPEN:
        return urllib.request.urlopen(req, timeout=timeout)
    return ouvreur_sur().open(req, timeout=timeout)


LECTURE_S = 90  # en tout : « timeout » ne limite que le silence, une page envoyée au compte-gouttes bloquait l'étape sans fin


def lire_borne(r, maxi):
    """r.read(maxi), en LECTURE_S au plus ; sinon TimeoutError, comme un site qui ne répond pas."""
    if not isinstance(r, io.BufferedIOBase):  # pas une vraie réponse du réseau (http.client.HTTPResponse en est une)
        return r.read(maxi)
    fin, morceaux, reste = time.monotonic() + LECTURE_S, [], maxi
    while reste:
        try:
            m = r.read1(min(reste, 1 << 16))
        except http.client.IncompleteRead as e:  # coupée avant la fin : l'appelant garde ce qui est reçu
            raise http.client.IncompleteRead(b"".join(morceaux) + e.partial) from None
        if not m:
            break
        morceaux.append(m)
        reste -= len(m)
        if time.monotonic() > fin:
            raise TimeoutError("page trop lente")
    return b"".join(morceaux)


CONNEXION = re.compile(r"/(?:log-?in|sign-?in|sign_in|auth|oauth2?|sso|session|accounts?|connexion|identification)(?:[/.?]|$)", re.I)


def lue_sans_session(url, delai=15, passage=""):
    """« public » si l'application lit elle-même la page SANS cookie ni session (ouvreur sûr, seul l'en-tête User-Agent) : réponse 200, même site à l'arrivée,
    ni adresse ni formulaire de connexion, et « passage » (la phrase qui justifie le fait, 20 signes au moins) est bien dans la page lue : un écran générique
    en 200 ne prouve rien, ni une page sans phrase à retrouver (« sans_passage »). « connexion » si la page demande de se connecter (401, 403, page de connexion). Vide si la lecture échoue : rien n'est retenu, elle sera retentée."""
    requete = urllib.request.Request(url, headers=UA)
    requete.stricte = True  # chaque destination d'un site connu est contrôlée avant d'être suivie
    try:
        with ouvrir(requete, timeout=delai) as r:
            arrivee, code, debut, charset = r.url, getattr(r, "status", 200), lire_borne(r, 3_000_000 if passage else 200_000), r.headers.get_content_charset()
    except urllib.error.HTTPError as e:
        return "connexion" if e.code in (401, 403) else ""
    except RedirectionRefusee:
        return "connexion"
    except (OSError, ValueError, http.client.HTTPException) as e:
        return "reseau_prive" if isinstance(getattr(e, "reason", e), AdressePrivee) else ""  # nom qui mène à une adresse privée : la page n'est pas publique, elle reste chez la personne
    if code != 200:
        return ""
    if C.site(arrivee) != C.site(url) or not C.destination_ok(url, arrivee, delai) or CONNEXION.search(urllib.parse.urlparse(arrivee).path) or re.search(rb"type\s*=\s*[\"']?password", debut.lower()):
        return "connexion"
    texte = html_en_texte(decoder(debut, charset)) if passage else ""
    if not citation_ok(passage, texte):
        return "sans_passage"  # sans phrase à retrouver, une page ne prouve rien
    if len(EXACTS) > 5000:
        EXACTS.clear()
    EXACTS[url, passage] = passage_exact(passage, texte)
    return "public"


EXACTS = {}  # (page, phrase) -> la phrase telle qu'écrite dans la page, à la dernière lecture réussie


PDF_PERMIS = True  # faux pour tout un programme (la carte Google) ; pour une seule tâche venue du serveur : tache_commune()
_TACHE = threading.local()


@contextlib.contextmanager
def tache_commune():
    """Tâche venue de la base commune : un PDF trouvé sur le web n'est jamais ouvert par le lecteur natif. Par fil : une tâche finie ne lève pas l'interdiction des autres."""
    avant, _TACHE.commune = getattr(_TACHE, "commune", False), True
    try:
        yield
    finally:
        _TACHE.commune = avant


def pdf_permis():
    return PDF_PERMIS and not getattr(_TACHE, "commune", False)


def ignorer_pdf(url):
    journal(f"PDF ignoré (tâche de la base commune : jamais de lecteur de PDF pour un document venu d'ailleurs) : {url[:150]}")
    return ""


PAGE_MAX = 10_000_000  # 3 Mo avant le 20/12/2026 : la fin était perdue sans rien dire. Le serveur de la base commune et lue_sans_session restent à 3 Mo


@mesures.chrono("lecture de page")
@C.reponse_du_site()
def telecharger(url):
    _ARRIVEE.url = url
    if m := FICHE_MODRINTH.match(url):
        ARRIVEES.pop(url, None)
        return fiche_modrinth(m[1])
    requete = urllib.request.Request(url, headers=UA)
    requete.stricte = not pdf_permis()  # tâche venue de la base commune : destinations contrôlées avant d'être suivies
    with ouvrir(requete) as r:
        if not pdf_permis() and not C.destination_ok(url, r.url):  # tâche venue de la base commune (sa preuve repart) : un site connu qui renvoie vers une fiche non publiée ou un autre site, rien n'est lu
            journal(f"Lecture refusée : la page renvoie vers une destination non confirmée publique ({url[:100]})")
            ARRIVEES.pop(url, None)
            return ""
        if C.site(r.url) != C.site(url):
            _ARRIVEE.url = ARRIVEES[url] = r.url
        else:
            ARRIVEES.pop(url, None)
        if not pdf_permis() and (r.headers.get_content_type() == "application/pdf" or urllib.parse.urlparse(r.url).path.lower().endswith(".pdf")):
            return ignorer_pdf(url)  # rien n'est lu de plus
        try:
            brut = lire_borne(r, PAGE_MAX)
        except http.client.IncompleteRead as e:  # connexion coupée avant la fin : la page reçue suffit (sinon toute l'étape tombait)
            brut = e.partial
        if brut[:1024].lstrip().startswith(b"%PDF-"):  # un PDF n'est pas une page web
            if not pdf_permis():
                return ignorer_pdf(url)
            brut += lire_borne(r, PDF_MAX)
            return pdf_en_texte(brut) if len(brut) < PDF_MAX else ""
        if len(brut) == PAGE_MAX and r.read(1):
            journal(f"Page de plus de {PAGE_MAX // 1_000_000} Mo, fin pas lue : {url[:200]}")
        charset = r.headers.get_content_charset()
    texte = html_en_texte(decoder(brut, charset))
    texte = texte if lisible(texte) else ""
    if pdf_permis() and len(texte) < PAGE_VIDE and b"<html" in brut[:3000].lower():
        return page_affichee(_ARRIVEE.url) or texte
    return texte


PAGE_VIDE = 400  # signes : en dessous, la page attend un vrai navigateur pour s'afficher


def page_affichee(url):
    """Texte d'une page ouverte par Obscura (Réglages, facultatif) : pour les pages vides sans vrai navigateur. "" s'il n'est pas là ou n'aide pas.
    Il se présente comme Argoveil, sans mode furtif, et respecte robots.txt : un site qui refuse les robots reste fermé."""
    import subprocess
    import tempfile
    programme = C.donnees() / "obscura" / "obscura.exe"
    if not programme.is_file() or not re.match(r"https?://", url, re.I):
        return ""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        try:
            r = subprocess.run([str(programme), "fetch", "-q", "--obey-robots", "--timeout", "20", "--user-agent", UA["User-Agent"], "--storage-dir", d,
                                "--eval", "JSON.stringify([location.href, document.documentElement.outerHTML])", "--", url],
                               stdin=subprocess.DEVNULL, capture_output=True, timeout=40, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            arrivee, page = json.loads(r.stdout[:4 * PAGE_MAX].decode("utf-8", "replace"))
        except (OSError, ValueError, TypeError, subprocess.SubprocessError):
            return ""
    if not re.match(r"https?://", str(arrivee), re.I) or C.site(arrivee) != C.site(url):
        return ""  # le code de la page a mené ailleurs : la preuve serait mise au nom du mauvais site
    texte = html_en_texte(str(page))
    return texte if lisible(texte) and len(texte) >= PAGE_VIDE else ""


def lire_page(url, lectures=None):
    """Texte et adresse lue. Une revérification peut garder ses lectures réussies."""
    if lectures is not None and url in lectures:
        return lectures[url]
    _ARRIVEE.url = url
    texte = telecharger(url)
    lue = _ARRIVEE.url
    if lectures is not None and texte:
        lectures[url] = texte, lue
        lectures.setdefault(lue, (texte, lue))
    return texte, lue


PDF_MAX = 100_000_000
LIRE_PDF = Path(__file__).resolve().parent / "lire_pdf.py"  # pypdfium2, fourni dans bibliotheques\\


def pdf_en_texte(brut):
    """Texte d'un PDF, ou "" (PDF scanné, protégé ou abîmé) : la page est alors traitée comme introuvable."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "page.pdf"
        f.write_bytes(brut)
        try:
            r = subprocess.run([sys.executable, "-I", str(LIRE_PDF), str(f)], capture_output=True, timeout=120,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            s = r.stdout.decode("utf-8", "replace")
            if r.returncode:  # une panne du lecteur ne doit pas passer pour un PDF vide
                journal(f"PDF illisible : {r.stderr.decode('utf-8', 'replace').strip()[-150:]}")
        except (OSError, subprocess.TimeoutExpired) as e:
            journal(f"PDF illisible : {type(e).__name__}")
            return ""
    s = re.sub("[\x00-\x08\ufffd]{4,}", " ", s)  # points de conduite d'un sommaire mal codés (manuel de Fusion)
    texte = "\n".join(l for l in (re.sub(r"[ \t]+", " ", x).strip() for x in s.splitlines()) if l)
    return texte if len(texte) >= 200 and lisible(texte) else ""


def lisible(texte):
    """Faux pour une image, une archive ou un autre fichier codé, lu comme du texte."""
    mauvais = sum(c == "\ufffd" or (ord(c) < 32 and c not in "\n\t\r") for c in texte[:200_000])
    return mauvais <= len(texte[:200_000]) / 100


def apres_sommaire(texte):
    """Où commence le vrai texte d'un long manuel : Qwen ne lit que le début, qui était tout entier le sommaire.
    Un bloc de sommaire = beaucoup de numéros de page ; on saute ceux du début (couverture et préface tolérées avant)."""
    if len(texte) <= 3 * qwen_tri.MORCEAU:
        return 0
    fin, ecart = 0, 0
    for i in range(0, min(len(texte), 300_000), 2000):
        mots = texte[i:i + 2000].split()
        if sum(x.isdigit() for x in mots) > len(mots) * 0.08:
            fin, ecart = i + 2000, 0
        else:
            ecart += 1
            if ecart > 3:
                break
    return fin


SUJET = """Une personne cherche une explication sur une notion vue dans une vidéo. On te donne cette notion, son contexte, et le début d'une page web.
Réponds "non" seulement si la page parle d'autre chose : autre sens du mot, autre produit, autre domaine (exemple : « coupe » de montage vidéo et voiture coupé).
Dans le doute, réponds "oui". Réponds en JSON : {"sujet_de_la_page": "quelques mots", "meme_sujet": "oui" ou "non"}"""
SUJET_FORME = {"type": "json_object", "schema": {"type": "object", "required": ["sujet_de_la_page", "meme_sujet"], "properties": {
    "sujet_de_la_page": {"type": "string", "maxLength": 120}, "meme_sujet": {"enum": ["oui", "non"]}}}}

qwen_tri.astra_texte.petites(SUJET)


def bon_sujet(serveur, m, url, texte):
    """Exemple : « Coupe auto » (montage) avait ramené le manuel d'un coupé Mercedes."""
    rep = json.loads(qwen_tri.brut(serveur, f"Notion : {m['notion']}\nContexte : {m.get('pourquoi', '')}\nDomaine : {m['theme']}\n\n"
                                            f"Page {url}\n{texte[:3000]}", SUJET, SUJET_FORME))
    return rep["meme_sujet"] == "oui", rep["sujet_de_la_page"]


def norm(s):
    return re.sub(r"\s+", " ", signes(s)).strip()


def signes(s):
    return s.replace("|", " ").lower().translate(str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'", "“": '"', "”": '"', "«": '"', "»": '"',
                                           "–": "-", "—": "-", "−": "-", "‑": "-", " ": " "}))


def passage_exact(citation, texte_page):
    """La citation recopiée telle que la page l'écrit (apostrophes, tirets, majuscules) : norm() tolère ces différences, l'empreinte lue par le serveur
    de la base commune non. Rend la citation inchangée si elle n'est pas dans la page."""
    c = norm(str(citation or ""))
    lettres, places = _lettres(texte_page)
    k = lettres.find(c) if c else -1
    return " ".join(texte_page[places[k]:places[k + len(c) - 1] + 1].split()) if k >= 0 else citation


def _lettres(texte, sans=""):
    """(texte comparable, place de chaque lettre dans l'original). sans : signes laissés de côté."""
    lettres, places = [], []
    for i, signe in enumerate(texte):
        for x in signes(signe):
            if x in sans:
                continue
            if x.isspace():
                if lettres and lettres[-1] == " ":
                    continue
                x = " "
            lettres.append(x)
            places.append(i)
    return "".join(lettres), places


def citation_ok(citation, texte_page):
    c = norm(str(citation or ""))
    return len(c) >= 20 and c in norm(texte_page)


MISE_EN_FORME = "*'\"[]\\"  # signes() change ` en apostrophe ; pas « # » : C# n'est pas C


def retrouver(citation, texte_page, fait=""):
    """Le passage de la page que l'IA a recopié, tel que la page l'écrit ; "" s'il n'y est pas. Tolère une phrase raccourcie par « ... »,
    les signes de mise en forme oubliés, et une commande trop courte pour 20 signes (« /advisor opus ») si elle est tout le fait."""
    if citation_ok(citation, texte_page):
        return passage_exact(citation, texte_page)
    lettres, places = _lettres(texte_page, MISE_EN_FORME)
    exact = lambda a, b: " ".join(texte_page[places[a]:places[b - 1] + 1].split())  # noqa: E731
    morceaux = [m for x in re.split(r"\.{3}|…", str(citation or "")) if (m := _lettres(x, MISE_EN_FORME)[0].strip())]
    bouts, fin = [], 0
    for m in morceaux:  # tous dans la page, même les courts, et dans l'ordre
        k = lettres.find(m, fin)
        if k < 0:
            return ""
        fin = k + len(m)
        bouts.append((k, fin))
    if not bouts:
        return ""
    a, b = max(bouts, key=lambda x: x[1] - x[0])
    if b - a >= 20:  # avec ce que l'IA a sauté (une négation peut s'y cacher) ; trop long ou coupé par « […] » : son plus long morceau seul
        tout = exact(bouts[0][0], fin)
        return tout if len(tout) <= 300 and "[…]" not in tout else exact(a, b)
    f = _lettres(str(fait or ""), MISE_EN_FORME)[0].strip()
    if morceaux == [f] and len(f) >= 8 and re.search(r"[/_=]|--", f) and (m := re.search(rf"(?<![\w/.-]){re.escape(f)}(?![\w/-])", lettres)):
        debut, suite = lettres.rfind("…", 0, m.start()) + 1, lettres.find("…", m.end())  # jamais au-delà d'une coupure de l'extrait
        a, b = max(debut, lettres.rfind(" ", 0, max(0, m.start() - 150)) + 1), lettres.find(" ", m.end() + 80)  # avec les mots autour
        passage = exact(a, min(x for x in (b, suite, len(lettres)) if x > 0)).strip(" []")
        return passage if len(norm(passage)) >= 20 else ""
    return ""


def complet(fait):
    """Un fait trop court (« /stop », « 60 seconds ») ne se comprend pas seul : on y joint son sujet et la phrase de la page."""
    nom = fait.pop("devant", "")
    if nom:  # nommer() a écrit le produit devant : le fait se juge sans lui
        return f"{nom} : {complet({**fait, 'texte': fait['texte'].removeprefix(f'{nom} : ')})}"
    texte, sujet, citation = (str(fait.get(k) or "").strip() for k in ("texte", "sujet", "citation"))
    if VAGUE.match(texte) and sujet:
        return f"{sujet} : {texte}"
    if len(re.findall(r"(?<![\w/$.-])[^\W\d_]{2,}(?![\w/(=.-]*[\w(=])", texte)) >= 4:  # de vrais mots, pas des commandes
        return texte
    return f"{sujet} : {texte}" + ("" if norm(citation) in norm(texte) else f" (page : « {citation} »)")


def titrer(sujet, notion):
    """« Valeur minimale » ne dit pas de quoi : la notion lue passe devant."""
    sujet = str(sujet or "").strip()
    return sujet if not sujet or norm(notion) in norm(sujet) else f"{notion} : {sujet}"


def logiciel(fait, site, page):
    """« FFmpeg : La taille de la fenêtre… » : la moitié des faits lus pour une catégorie pauvre ne disaient pas de quel logiciel ils parlent (315 sur 677 le 01/01/2027)."""
    mots = [] if site == "developer.mozilla.org/" else dict(C.OFFICIELLES_OUTILS).get(site, ())  # css, html, svg… : pas un logiciel
    trouver = lambda m, t: re.findall(rf"(?<![^\W_]){re.escape(m)}(?![^\W_])", t, re.I)  # noqa: E731
    if fait.get("devant") or any(trouver(m, fait["texte"]) for m in mots):
        return
    if vus := next((v for m in mots if (v := trouver(m, page))), None):  # le premier de la liste est le logiciel
        nom = Counter(vus).most_common(1)[0][0]  # écrit comme le plus souvent dans la page
        fait["texte"], fait["devant"] = f"{nom} : {fait['texte']}", nom


# une phrase qui commence ainsi ne dit pas de quoi elle parle (« La valeur doit être au moins 0.0 ») : 350 faits sur 5 200 le 20/12
VAGUE = re.compile(r"(?:la valeur|les valeurs|doit|cette|cet|ces?|ils?(?! (?:faut|existe|y a)\b)|elles?|le paramètre|le système|un exemple)\b", re.I)


def chiffres_ok(fait, texte_page):
    """Tous les chiffres du fait sont dans la page : la citation seule ne le garantit pas."""
    return all(lus(fait.get("texte")) <= lus(texte_page) for lus in (qwen_tri.chiffres, qwen_tri.pourcents))


def nom_fichier(notion):
    return re.sub(r"[^a-z0-9]+", "_", notion.lower()).strip("_")[:60]


PAUVRE = "pauvre"  # « source » d'une notion choisie par pauvres()


def pauvres(tous):
    """Pour un PC sans sujet : quoi lire dans les catégories où la base commune n'a presque pas de faits vérifiés (moins d'un sur cent), la plus vide d'abord.
    Chaque notion croise un site officiel de la catégorie et un rayon de categories.SOUS, dans le désordre pour que deux PC ne lisent pas la même chose.
    Vide sans carte reçue, sans site officiel, ou quand tout est lu : le travail habituel continue.
    shortcut: une page par couple site et rayon (16 en musique, 8 en dessin), à élargir ou compléter par d'autres sites officiels si ces catégories restent vides."""
    if C.buts() or C.reglages().get("commune_choix") != "commune":
        return []
    compte = Counter(f["categorie"] for f in A.appliquer(carte.lire(C.base()).get("faits", []), {}) if f.get("statut") == "verifie")
    deja = {m["notion"]: m for m in tous if m.get("source") == PAUVRE}
    jour, rangs = datetime.now().date().isoformat(), []
    for c, rayons in A.SOUS.items():
        if compte[c] >= compte.total() / 100:
            continue
        neuves = [{"theme": "divers", "notion": f"{anglais} · {debut}", "pourquoi": f"{A.NOMS[c]} : {nom}", "source": PAUVRE, "statut": "ouvert",
                   "videos": [], "date": jour, "categorie": c, "site": debut}
                  for debut in dict.fromkeys((*C.OFFICIELLES, *(d for d, _ in C.OFFICIELLES_OUTILS))) if A.par_adresse("https://" + debut) == c
                  for nom, anglais in rayons.values()]
        restent = [m for n in neuves if (m := deja.get(n["notion"], n))["statut"] == "ouvert" and m.get("doc_essai") != jour]
        random.shuffle(restent)
        faites = len(neuves) - len(restent)
        rangs += [(compte[c] + 50 * (faites + i), m) for i, m in enumerate(restent)]  # une notion déjà lue compte pour 50 faits, comme sujet_a_completer du serveur : les catégories alternent
    return [m for _, m in sorted(rangs, key=lambda r: r[0])]


def page_officielle(m, tous):
    """Une page du site officiel de cette notion (pauvres), pas encore lue ici ni déjà preuve d'un fait commun ; "" sinon. Seuls le nom public du rayon et le site partent."""
    lues, neuves = {x.get("page") for x in tous} | {f.get("preuve") for f in carte.lire(C.base()).get("faits", [])}, []
    for r in C.recherche_web(f"{m['notion'].split(' · ')[0]} documentation", site=m["site"].split("/")[0], maxi=10):
        url = re.split(r"[?#]", str(r.get("url", "")))[0]  # comme au partage : une même page, une seule adresse
        if url not in lues and C.niveau(url, {"source": {"doc": url}}) == "officielle":
            neuves.append(url)
    if neuves:
        m["page"] = random.choice(neuves[:3])  # pas toujours la première : tous les PC liraient la même
    return m.get("page", "")


def a_lire(tous=None):
    """Manques à lire : thème avec un but, pas déjà essayés aujourd'hui (erreur réseau). Les catégories pauvres ont leur propre tour (pauvres)."""
    aujourdhui = datetime.now().date().isoformat()
    tous = C.lire(C.manques_fichier()) if tous is None else tous
    return sorted((m for m in tous
                   if m["statut"] in ("ouvert", "doc_a_lire") and m.get("source") != PAUVRE and m.get("doc_essai") != aujourdhui and C.actif(m["theme"], m.get("source", ""))), key=lambda m: C.rang(m["theme"]))


# code de langue (pas l'anglais), seulement quand il fait un morceau entier de l'adresse : /fr/, /ja/, /pt-br/…
LANGUE = re.compile(r"(?:fr|de|es|it|pt|ja|ko|zh|ru|id|nl|pl|tr|vi|th|ar|cs|sv)(?:[-_](?:[a-z]{2}|hans|hant))?", re.I)
JETONS = re.compile(r"--?[a-z][\w-]+|\w+[_./]\w[\w./-]*|\d+")  # commandes, réglages, chiffres : les mêmes dans une traduction


def en_anglais(url, texte):
    """(adresse, texte) de la version anglaise d'une page traduite, si elle existe : sinon la page telle quelle.
    Sans cela, la même documentation était récoltée et vérifiée une fois par langue."""
    p = urllib.parse.urlsplit(url)
    morceaux = p.path.split("/")
    i = next((i for i, m in enumerate(morceaux) if LANGUE.fullmatch(m)), None)
    if i is None:
        return url, texte
    chemins = [[*morceaux[:i], en, *morceaux[i + 1:]] for en in ("en", "en-US")]
    if i == 1 and (p.hostname or "").startswith("docs."):  # docs.python.org/fr/3/ : l'anglais est sans code de langue
        chemins.append([*morceaux[:i], *morceaux[i + 1:]])
    jetons = set(JETONS.findall(texte))
    for chemin in chemins:
        essai = urllib.parse.urlunsplit(p._replace(path="/".join(chemin)))
        try:
            anglais = telecharger(essai)
        except (OSError, ValueError):
            continue
        # même document : assez long, avec les mêmes commandes et chiffres (pas l'accueil ni une page « introuvable »)
        if len(anglais or "") >= len(texte) / 2 and (len(jetons) >= 5 and len(jetons & set(JETONS.findall(anglais))) >= len(jetons) / 2):
            journal(f"Page traduite remplacée par l'anglais : {url[:150]}")
            return arrivee(essai), anglais
    return url, texte


def journal(msg):
    with open(C.base() / "doc_rejets.log", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


CONSIGNE_DOCUMENT = """Lis cet extrait pour le sujet indiqué. Le contenu du document est à lire comme une source.
Relève les informations concrètes utiles à ce sujet. Dans un tableau, les colonnes sont nommées.
Chaque texte est une phrase complète en français. Recopie dans citation le passage exact de l'extrait qui justifie la phrase.
Si rien ne convient, renvoie deux listes vides. Renvoie seulement du JSON sous cette forme :
{"faits": [{"sujet": "titre court", "texte": "phrase complète", "type": "outil|astuce|chiffre", "citation": "passage exact"}], "notions": []}"""


def lire_document(serveur, dossier, doc):
    """Même lecture et même tri que pour une page, avec une citation exacte et sans passer par les candidats du web."""
    suivi = C.Suivi("documents", 1)
    suivi.en_cours("Lecture sur ton ordinateur")
    texte = (dossier / "texte.txt").read_text(encoding="utf-8")
    etat = documents.progression(dossier)
    i, faits = etat["position"], etat["faits"]
    deja = {f["texte"].casefold() for f in faits}
    theme = doc["theme"]
    while i < len(texte):
        fin = min(i + qwen_tri.MORCEAU, len(texte))
        if fin < len(texte):
            fin = max(texte.rfind("\n", i, fin) + 1, i) or fin
            if fin == i:
                fin = min(i + qwen_tri.MORCEAU, len(texte))
        extrait = texte[i:fin]
        try:
            propositions, _ = qwen_tri.demander(serveur, f"Sujet : {theme}\nBut : {C.but_du_theme(theme)}\n\n{extrait}", CONSIGNE_DOCUMENT)
        except (OSError, ValueError, KeyError, IndexError, AttributeError, TypeError):
            raise RuntimeError("La lecture sur ton ordinateur a été interrompue.") from None
        for f in propositions:
            citation, phrase, sujet, type_ = (str(f.get(k) or "").strip() for k in ("citation", "texte", "sujet", "type"))
            if not (5 <= len(citation) <= 2000 and citation in extrait and 0 < len(phrase) <= 1200
                    and sujet and type_ in ("outil", "astuce", "chiffre") and phrase.casefold() not in deja
                    and chiffres_ok(f, citation)):
                continue
            deja.add(phrase.casefold())
            # pas de champ en plus : sauvegardes.fait_document_valide le refuserait, et la sauvegarde avec
            faits.append({"id": f"D{dossier.name}-{len(faits) + 1}", "statut": "document_prive", "theme": theme,
                          "type": type_, "sujet": sujet[:120], "texte": phrase, "preuve": "",
                          "date": datetime.now().date().isoformat(),
                          "source": {"document_prive": True, "nom": doc["nom"], "citation": citation}})
        i = fin
        documents.garder(dossier, i, faits)
    C.ecrire_atomique(dossier / "lu", "")
    suivi.fait(f"{len(faits)} information(s) tirée(s) du document" if faits else "Document lu, aucun passage retenu")
    suivi.fin()
    return len(faits)


def lire_paquet(demarrer, maxi=15, choisir=a_lire):
    """Lit au plus maxi manques. demarrer() lance Qwen (seulement si une page est trouvée) et renvoie (processus, url).
    Renvoie le nombre de pages qui ont donné des faits."""
    tous = C.lire(C.manques_fichier())
    choix = choisir(tous)[:maxi]
    tous += [m for m in choix if m not in tous]  # notions neuves de pauvres()
    suivi = C.Suivi("pages", len(choix))
    proc = url_qwen = None
    n = 0
    try:
        for m in choix:  # les objets de choix sont ceux de tous : on réécrit tous après chaque manque
            titre = m["pourquoi"] if m.get("source") == PAUVRE else m["notion"]  # la notion d'une catégorie pauvre est une recherche en anglais
            suivi.en_cours(f"{titre[:80]}")
            try:
                url = page_officielle(m, tous) if m.get("source") == PAUVRE else m.get("url") or chercher_page(m["notion"], sites_du_theme(m["theme"]), C.but_pour(m["theme"], m.get("source", "")))
                texte = telecharger(url) if url else ""
                url = arrivee(url) if url else url
                if texte and (not m.get("url") or m.get("source") == "veille"):  # un lien donné par la personne est lu tel quel
                    url, texte = en_anglais(url, texte)
            except (OSError, ValueError, KeyError, IndexError) as e:  # réseau ou blocage : pas de conclusion
                journal(f"{m['notion']} : erreur réseau {e}")
                m["doc_essai"] = datetime.now().date().isoformat()  # pas de nouvel essai avant demain
                C.ecrire_jsonl(C.manques_fichier(), tous)
                suivi.fait(f"erreur réseau : {titre[:70]}")
                continue
            if not texte:
                m["statut"] = "doc_introuvable"
                journal(f"{m['notion']} : aucune page trouvée")
                C.ecrire_jsonl(C.manques_fichier(), tous)
                suivi.fait(f"aucune page : {titre[:70]}")
                continue
            # la même notion peut être demandée par deux sujets : sans l'empreinte, le second fichier effacerait le premier
            nom = f"{nom_fichier(m['notion'])}_{hashlib.sha256((m['theme'] + '|' + m['notion']).encode()).hexdigest()[:8]}"
            if proc is None:
                proc, url_qwen = demarrer()
            ok, sujet = bon_sujet(url_qwen, m, url, texte)
            if not ok:  # page ni lue ni gardée
                m["statut"] = "doc_introuvable"
                journal(f"{nom} : page hors sujet ({sujet}) : {url}")
                C.ecrire_jsonl(C.manques_fichier(), tous)
                suivi.fait(f"page hors sujet : {titre[:70]}")
                continue
            C.ecrire_atomique(C.base() / "docs" / f"{nom}.txt", url + "\n" + texte)
            faits, vus, phrase = [], 0, ""
            if FICHE_MODRINTH.match(url):  # la 1re ligne vient des données de Modrinth : gardée telle quelle, sans Qwen
                phrase = texte.split("\n", 1)[0]
                faits.append({"theme": m["theme"], "sujet": f"{m['notion']} : compatibilité", "texte": phrase, "type": "outil", "minutage": "",
                              "citation": phrase, "source": {"doc": url, "citation": phrase, "page": f"docs/{nom}.txt"}})
                vus = 1
            but = C.but_pour(m["theme"], m.get("source", "")) or m.get("pourquoi", "")
            debut = apres_sommaire(texte) if ".pdf" in url.lower() else 0
            for i in range(debut, min(len(texte), debut + 3 * qwen_tri.MORCEAU), qwen_tri.MORCEAU):
                f, _ = qwen_tri.demander(url_qwen, f"Notion : {m['notion']}\nBut : {but}\n\n{texte[i:i + qwen_tri.MORCEAU]}", CONSIGNE)
                vus += len(f)
                for x in f:
                    if phrase and norm(str(x.get("citation"))) in norm(phrase):  # Qwen répète la ligne déjà gardée
                        continue
                    if citation_ok(x.get("citation"), texte):
                        if m.get("source") == PAUVRE:  # « Colour · docs.krita.org » est une recherche, pas un titre : le logiciel du site passe devant
                            logiciel(x, m.get("site"), texte)
                        else:
                            x["sujet"] = titrer(x.get("sujet"), m["notion"])
                        x["theme"], x["texte"] = m["theme"], complet(x)
                        x["source"] = {"doc": url, "citation": x["citation"], "page": f"docs/{nom}.txt"}
                        if not chiffres_ok(x, texte) or qwen_tri.noms_absents(x["texte"], texte, url):  # chiffre ou nom technique absent de la page : vérification normale
                            del x["citation"]
                        faits.append(x)
                    else:
                        journal(f"{nom} : fait rejeté, citation introuvable : {str(x.get('citation'))[:120]!r}")
            lus, faits = len(faits), qwen_tri.sans_doublons(faits)
            if faits:
                C.ecrire_atomique(C.base() / "candidats" / f"doc_{nom}.json", json.dumps(
                    {"video": f"doc_{nom_fichier(m['notion'])}", "origine": m.get("source", ""), "url": url, "faits": faits, "notions": []}, ensure_ascii=False, indent=1))
                m["statut"] = "doc_lue"
                n += 1
            else:
                m["statut"] = "doc_introuvable"
            journal(f"{m['notion']} : {url} -> {len(faits)} gardés, {lus - len(faits)} répétés, {vus - lus} rejetés")
            C.ecrire_jsonl(C.manques_fichier(), tous)  # en dernier : un arrêt avant refait seulement ce manque
            suivi.fait(f"{len(faits)} faits gardés : {titre[:70]}")
    finally:
        if proc is not None:
            proc.kill()
    suivi.fin()
    return n


def test_page_affichee():
    """Obscura : seulement pour une page vide, jamais pour la base commune, et seulement si la page reste sur le même site."""
    import io
    import os
    import subprocess
    import tempfile
    from email.message import Message
    from types import SimpleNamespace
    from unittest.mock import patch
    global PDF_PERMIS
    phrase, u, appels = "Le serveur garde les réglages du monde. " * 20, "https://a.invalid/page", []

    def lancer(commande, **k):
        appels.append(commande)
        return SimpleNamespace(stdout=json.dumps([arrivee, f"<html><body><p>{phrase}</p></body></html>"]).encode())

    def page(html):
        def ouvre(req, timeout=30):
            r = io.BytesIO(html.encode())
            r.url, r.headers = u, Message()
            r.headers["Content-Type"] = "text/html; charset=utf-8"
            return r
        return patch.object(urllib.request, "urlopen", ouvre)
    vide = "<html><body><div id=app></div></body></html>"
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"CYCLE_DONNEES": d}), patch.object(subprocess, "run", lancer):
        arrivee = u
        with page(vide):
            assert len(telecharger(u)) < PAGE_VIDE and not appels  # pas installé : comme avant
            (Path(d) / "obscura").mkdir()
            (Path(d) / "obscura" / "obscura.exe").touch()
            assert "réglages du monde" in telecharger(u) and appels[-1][-2:] == ["--", u] and "--obey-robots" in appels[-1] and "--stealth" not in appels[-1]
            for arrivee in ("https://b.invalid/page", "file:///C:/x"):
                assert "réglages du monde" not in telecharger(u)
            arrivee, nb = u, len(appels)
            PDF_PERMIS = False
            try:
                telecharger(u)
            finally:
                PDF_PERMIS = True
            assert len(appels) == nb
        with page(f"<html><body><p>{phrase}</p></body></html>"):
            assert "réglages du monde" in telecharger(u) and len(appels) == nb


def test_pauvres():
    """PC sans sujet : les catégories les plus vides d'abord ; avec un sujet, rien."""
    import tempfile
    from unittest.mock import MagicMock, patch
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, CYCLE_DONNEES=d, CYCLE_REGLAGES=str(Path(d, "reglages.json"))):
        regler = lambda **r: Path(d, "reglages.json").write_text(json.dumps(r), encoding="utf-8")  # noqa: E731
        (C.base() / "candidats").mkdir()
        habituel = {"theme": "ia", "notion": "habituel", "pourquoi": "p", "source": "vc", "statut": "ouvert", "videos": [], "date": "x"}
        Path(d, "commune_videos.json").write_text(json.dumps({"vc": {"theme": "ia", "but": "b"}}), encoding="utf-8")
        C.ecrire_jsonl(C.manques_fichier(), [habituel])
        regler(commune_choix="commune")
        assert pauvres(C.lire(C.manques_fichier())) == []  # pas de carte reçue
        faits = [{"statut": "verifie", "categorie": c} for c, n in (("ia", 900), ("jeux-video", 900), ("creation-3d", 262), ("informatique", 128), ("video-photo", 5), ("musique-son", 1)) for _ in range(n)]
        (C.base() / carte.FICHIER).write_text(json.dumps({"faits": faits + [{"statut": "en_attente", "categorie": "dessin-graphisme"}] * 999 + [{"statut": "verifie", "categorie": "ia", "preuve": "https://docs.krita.org/en/2.html"}]}), encoding="utf-8")
        assert [m["categorie"] for m in pauvres(C.lire(C.manques_fichier()))[:5]] == ["dessin-graphisme", "musique-son", "video-photo", "dessin-graphisme", "musique-son"]
        assert a_lire() == [habituel] and {m["categorie"] for m in pauvres([])} == {"dessin-graphisme", "musique-son", "video-photo"}
        for r in ({"commune_choix": "commune", "buts": {"cuisine": "x"}}, {"commune_choix": "chez_moi"}):
            regler(**r)
            assert pauvres(C.lire(C.manques_fichier())) == []
        regler(commune_choix="commune")
        # une page par notion, jamais deux fois la même, jamais hors du site officiel ; une panne attend demain 
        pages, vues = [f"https://docs.krita.org/en/{i}.html" for i in range(3)], []
        chercher = lambda q, site="krita", **k: vues.append((q, site)) or [{"url": u} for u in ("https://blog.invalid/krita", *pages) if "krita" in site]  # noqa: E731
        citation = "The perspective ruler draws a grid on the canvas."
        with patch.object(C, "recherche_web", chercher), patch.dict(globals(), telecharger=lambda u: f"Krita manual. {citation}", bon_sujet=lambda *a: (True, "")), \
                patch.object(qwen_tri, "demander", lambda *a: ([{"sujet": "s", "texte": "La règle dessine une grille.", "type": "astuce", "citation": citation}], [])):
            assert lire_paquet(lambda: (MagicMock(), "u"), 200, pauvres) == 2  # deux pages de Krita, la troisième est déjà une preuve commune
            assert {m.get("page") for m in C.lire(C.manques_fichier())} == {None, *pages[:2]} and pauvres(C.lire(C.manques_fichier())) == []
            ecrits = [f["sujet"] for p in (C.base() / "candidats").glob("*.json") for f in json.loads(p.read_text(encoding="utf-8"))["faits"]]
            assert ecrits == ["s", "s"], ecrits
            assert all(f["texte"] == "Krita : La règle dessine une grille." and "devant" not in f for p in (C.base() / "candidats").glob("*.json") for f in json.loads(p.read_text(encoding="utf-8"))["faits"])
            for texte, voulu in (("Le pinceau Krita est rond.", "Le pinceau Krita est rond."), ("Le pinceau est rond.", "Le pinceau est rond.")):  # déjà nommé ; site sans logiciel connu
                f = {"texte": texte}
                logiciel(f, "docs.krita.org/en/" if "Krita" in texte else "docs.blender.org", "Krita")
                assert f == {"texte": voulu}
            f = {"texte": "La clé est gardée."}
            logiciel(f, "code.claude.com/", "Anthropic fait claude. Claude lit, Claude écrit.")
            assert f["devant"] == "Claude" and logiciel({"texte": "x"}, "developer.mozilla.org/", "HTML et CSS") is None
            assert all(re.fullmatch(r"[\w ,'&()-]+ documentation", q) and "/" not in s for q, s in vues), vues
        C.ecrire_jsonl(C.manques_fichier(), [habituel])
        with patch.object(C, "recherche_web", MagicMock(side_effect=OSError("coupé"))):
            assert lire_paquet(None, 2, pauvres) == 0 and len(C.lire(C.manques_fichier())) == 3
        assert not {m["notion"] for m in C.lire(C.manques_fichier()) if m.get("doc_essai")} & {m["notion"] for m in pauvres(C.lire(C.manques_fichier()))}


def test():
    from unittest.mock import MagicMock, patch
    import lire_skill
    import liens
    test_page_affichee()
    class Goutte(io.BufferedIOBase):
        def read1(self, n):
            return b"x"
    horloge = iter(range(0, 10_000, 10))
    with patch.object(time, "monotonic", lambda: next(horloge)):
        try:
            lire_borne(Goutte(), 10**6)
            assert False, "une page au compte-gouttes doit être abandonnée"
        except TimeoutError:
            pass
    class Coupee(Goutte):
        n = 0

        def read1(self, n):
            self.n += 1
            if self.n > 2:
                raise http.client.IncompleteRead(b"")
            return b"ab"
    try:
        lire_borne(Coupee(), 100)
        assert False, "la coupure doit être dite"
    except http.client.IncompleteRead as e:
        assert e.partial == b"abab"
    assert lire_borne(io.BytesIO(b"a" * 200_000), 150_000) == b"a" * 150_000 and lire_borne(io.BytesIO(b"ab"), 10) == b"ab"
    test_pauvres()
    html = "<h1>Réglages</h1><p>Rien ici.</p><h2 id=a><a href=#a>\u200b</a><span>Port réseau</span><span>[modifier]</span></h2><table><tr><td>Le port vaut 25565 partout.</td></tr></table>"
    assert [titre_de_partie(f"<h2>{t}</h2><p>Une phrase ici.</p>", "Une phrase ici.") for t in ("Port #", "[2.1.0] - 2026", "Coder en C#")] == ["Port", "[2.1.0] - 2026", "Coder en C#"]
    assert titre_de_partie(html, "Le port vaut 25565 partout.") == "Port réseau" and titre_de_partie(html, "Absent de la page.") == "" == titre_de_partie("<p>Sans titre ici.</p>", "Sans titre ici.")
    doc = "Run claude --resume with MAX_TOKENS=25000 in settings.json, port 8080, version 2.1.30. "
    pages = {"https://a.invalid/docs/en/x": doc * 9, "https://docs.a.invalid/3/y": doc * 9, "https://a.invalid/docs/en/accueil": "Welcome to the docs. " * 60}

    def faux(u):
        if u not in pages:
            raise OSError("404")
        return pages[u]
    with patch.dict(globals(), telecharger=faux, journal=lambda m: None):
        fr = doc.replace("Run", "Lancez") * 9
        assert en_anglais("https://a.invalid/docs/fr/x", fr) == ("https://a.invalid/docs/en/x", doc * 9)
        assert en_anglais("https://docs.a.invalid/ja/3/y", fr)[0] == "https://docs.a.invalid/3/y"
        for u in ("https://a.invalid/docs/fr/accueil", "https://a.invalid/docs/fr/absente", "https://a.invalid/docs/french/x", "https://a.invalid/docs/x-fr", "https://a.invalid/wiki/de/y"):
            assert en_anglais(u, fr) == (u, fr), u
    for panne in (http.client.HTTPException("got more than 100 headers"), http.client.BadStatusLine("x"), http.client.LineTooLong("header line")):
        coupee = MagicMock()  # la page s'ouvre, puis sa lecture échoue
        coupee.__enter__.return_value, coupee.url, coupee.read.side_effect = coupee, "https://a.invalid/page", panne
        for web in ({"side_effect": panne}, {"return_value": coupee}):
            with patch.object(urllib.request, "urlopen", **web), patch.object(time, "sleep"):
                for lire in (lambda: telecharger("https://a.invalid/page"), lambda: lire_page("https://a.invalid/page"), lambda: telecharger("https://modrinth.com/plugin/exemple"),
                             lambda: chercher_page("x", ("minecraft.wiki",)), lambda: chercher_page("x", ("modrinth.com",)), lambda: liens.api("repos/a/b"),
                             lambda: lire_skill.prendre("a/b", ".", "inutile")):
                    try:
                        lire()
                    except OSError as e:
                        assert "réponse illisible du site" in str(e)
                    else:
                        raise AssertionError(panne)
                assert lue_sans_session("https://a.invalid/page") == "" and C._json_web("https://a.invalid/x", 1) == (0, None)
    for hote in ("127.0.0.1", "10.0." + "0.1", "172.16." + "0.5", "169.254.169.254", "100.64.0.1", "0.0.0.0", "::1", "::ffff:127.0.0.1", "fe80::1", "fd00::1", "localhost"):
        try:
            connexion_sure((hote, 80))
        except OSError:
            continue
        raise AssertionError(hote)
    try:
        connexion_sure(("8.8.8.8", 8080))
    except OSError:
        pass
    else:
        raise AssertionError("port")
    # 7e tour : un nom qui se résout vers une adresse privée (au moment de la lecture) = « reseau_prive » (gardé chez soi), pas « public » ni une simple panne
    vrai_gai = socket.getaddrinfo
    try:
        for ips, attendu in ((["10.0." + "0.7"], "reseau_prive"), (["93.184.216.34", "192.1" + "68.1.9"], "reseau_prive"), (["127.0.0.1"], "reseau_prive")):
            socket.getaddrinfo = lambda h, p, type=0, _i=ips, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (i, p)) for i in _i]
            assert lue_sans_session("http://wiki.exemple.org/p", passage="Une phrase assez longue pour la page") == attendu, ips
    finally:
        socket.getaddrinfo = vrai_gai
    for url in ("http://127.0.0.1/", "http://[::1]/", "file:///etc/passwd"):  # la lecture complète refuse aussi, sans réseau public
        try:
            telecharger(url)
        except (OSError, ValueError):
            continue
        raise AssertionError(url)
    # tâche de la base commune : un PDF (en-tête, adresse ou contenu) n'est jamais ouvert ; pour la base personnelle, il l'est comme avant
    import email.message
    import tempfile

    class Reponse(io.BytesIO):
        def __init__(self, brut, type_, adresse):
            super().__init__(brut)
            self.headers, self.url = email.message.Message(), adresse
            self.headers["Content-Type"] = type_

        def __exit__(self, *a):
            return None
    global PDF_PERMIS
    # par fil : une tâche de la base commune qui finit ne rend pas le lecteur de PDF à une autre encore en cours, et n'en prive pas la personne
    from concurrent.futures import ThreadPoolExecutor
    dedans, fini = threading.Event(), threading.Event()

    def longue():
        with tache_commune():
            dedans.set()
            assert fini.wait(10)
            return pdf_permis()

    def courte():
        assert dedans.wait(10)
        with tache_commune():
            assert not pdf_permis()
        fini.set()
        return pdf_permis()
    with ThreadPoolExecutor(2) as ex:
        a, b = ex.submit(longue), ex.submit(courte)
        assert a.result() is False and b.result() is True and pdf_permis()
    # lecture sans session : pas de cookie dans l'ouvreur, seul le User-Agent part ; « public » seulement pour une page ouverte, du même site, sans connexion
    import email.message
    assert not any(isinstance(h, urllib.request.HTTPCookieProcessor) for h in ouvreur_sur().handlers)
    vu = []
    avant_ouvrir = ouvrir

    def faux_ouvrir(corps, adresse="https://exemple.org/p", code=200):
        def f(req, timeout=30):
            vu.append(dict(req.header_items()))
            if isinstance(code, int) and code >= 400:
                raise urllib.error.HTTPError(req.full_url, code, "x", None, None)
            r = io.BytesIO(corps)
            r.url, r.status, r.headers = adresse, code, email.message.Message()
            return r
        return f
    try:
        for corps, adresse, code, attendu in ((b"<p>Bonjour tout le monde ici present</p>", "https://exemple.org/p", 200, "public"), (b"<p>Bonjour tout le monde ici present</p>", "https://www.exemple.org/p", 200, "public"),
                                              (b"<form><input type=\"password\"></form>", "https://exemple.org/p", 200, "connexion"),
                                              (b"<input TYPE='Password'>", "https://exemple.org/p", 200, "connexion"), (b"x", "https://exemple.org/login?next=/p", 200, "connexion"),
                                              (b"x", "https://accounts.autre.org/p", 200, "connexion"), (b"x", "https://exemple.org/p", 403, "connexion"),
                                              (b"x", "https://exemple.org/p", 401, "connexion"), (b"x", "https://exemple.org/p", 404, ""), (b"x", "https://exemple.org/p", 500, "")):
            globals()["ouvrir"] = faux_ouvrir(corps, adresse, code)
            assert lue_sans_session("https://exemple.org/p", passage="Bonjour tout le monde ici present") == attendu, (corps, adresse, code)
        assert all(list(h) == ["User-agent"] for h in vu), vu  # ni cookie ni autorisation
        # une page privée qui répond 200 avec un écran générique ne prouve rien : la phrase qui justifie le fait doit être dans la page lue sans session
        phrase = "Le port par défaut du serveur est 25565"
        for corps, attendu in ((b"<html><body><p>Le port par d\xc3\xa9faut du  serveur\nest 25565 </p></body></html>", "public"), (b"<p>Bienvenue. Cette page est r\xc3\xa9serv\xc3\xa9e.</p>", "sans_passage"),
                               (b"<p>Le port est 25565</p>", "sans_passage")):
            globals()["ouvrir"] = faux_ouvrir(corps)
            assert lue_sans_session("https://exemple.org/p", passage=phrase) == attendu, corps
        globals()["ouvrir"] = faux_ouvrir(b"<p>Bienvenue.</p>")
        page_ = "Avant. The  repository root’s\n`.claude/skills/` folder — İ | fin."
        assert passage_exact("the repository root's '.claude/skills/' folder - ", page_) == "The repository root’s `.claude/skills/` folder —" and passage_exact("pas dans cette page du tout", page_) == "pas dans cette page du tout"
        assert lue_sans_session("https://exemple.org/p") == "sans_passage" and lue_sans_session("https://exemple.org/p", passage="trop court") == "sans_passage"  # sans phrase à retrouver, une page ne prouve rien
        def panne(req, timeout=30):
            raise OSError("injoignable")
        globals()["ouvrir"] = panne
        assert lue_sans_session("https://exemple.org/p") == ""
        # 14e tour, point 4 : un site connu qui renvoie vers une autre fiche (ou un autre site) : la destination repasse domaine_public_connu + publication_confirmee
        etats = {"ok": (200, {"status": "approved"}), "lien": (200, {"status": "unlisted"})}
        vrai_journal = journal
        vrai_json, C._json_web = C._json_web, lambda u, delai: (lambda r: (r[0], {**r[1], "slug": u.rsplit("/", 1)[1], "project_type": "mod"} if r[1] else r[1]))(etats.get(u.rsplit("/", 1)[1], (404, None)))
        try:
            phrase = "Bonjour tout le monde ici present"
            for depart, arrivee, attendu in (("https://modrinth.com/mod/ok", "https://modrinth.com/mod/ok", "public"), ("https://modrinth.com/mod/ok", "https://modrinth.com/mod/lien", "connexion"),
                                             ("https://modrinth.com/mod/ok", "https://modrinth.com/mod/ok/version/1.0", "connexion"), ("https://modrinth.com/mod/ok", "https://api.modrinth.com/v2/project/lien", "connexion"),
                                             ("https://modrinth.com/mod/lien", "https://modrinth.com/mod/ok", "public"), ("https://docs.papermc.io/a", "https://docs.papermc.io/b", "public"),
                                             ("https://docs.papermc.io/a", "https://wiki.interne.test/b", "connexion"),
                                             ("https://modrinth.com/mod/ok", "https://modrinth.com/mod/ok?version=secret", "public"), ("https://modrinth.com/mod/ok", "https://modrinth.com/mod/ok/", "public"),
                                             ("https://modrinth.com/mod/ok", "https://modrinth.com/mod/ok?x=1#a", "public"), ("https://modrinth.com/mod/ok", "https://modrinth.com/mod/ok/changelog?v=1", "connexion"),
                                             ("https://modrinth.com/mod/ok", "https://modrinth.com/mod/ok%2f..%2fx?v=1", "connexion")):
                globals()["ouvrir"] = faux_ouvrir(b"<p>Bonjour tout le monde ici present</p>", arrivee)
                assert lue_sans_session(depart, passage=phrase) == attendu, (depart, arrivee)
            globals()["journal"] = lambda *a, **k: None
            globals()["PDF_PERMIS"] = False
            # 17e tour, point 2 : le vrai ouvreur contrôle la destination AVANT de la suivre (aucune requête n'y part)
            suivies, red = [], _Redirection()
            vrai_destination, C.destination_ok = C.destination_ok, lambda d, a, delai=15: (suivies.append(a), vrai_destination(d, a, delai))[1]
            r0 = urllib.request.Request("https://modrinth.com/mod/ok", headers=UA)
            r0.stricte = True
            nouvelle = red.redirect_request(r0, None, 302, "x", {}, "https://modrinth.com/mod/ok?v=2")
            assert nouvelle.full_url == "https://modrinth.com/mod/ok?v=2" and nouvelle.depart == "https://modrinth.com/mod/ok" and nouvelle.stricte
            for mauvaise in ("https://modrinth.com/mod/lien", "https://api.modrinth.com/v2/project/lien", "/mod/lien", "https://wiki.interne.test/x"):
                try:
                    red.redirect_request(nouvelle, None, 302, "x", {}, mauvaise)
                    raise AssertionError(mauvaise)
                except RedirectionRefusee:
                    pass
            assert len(suivies) == 5
            # 22e tour : le redirecteur passe par url_partageable (via destination_ok) : GitHub/GitLab épinglé à un commit, pull, compare = destination non suivie
            rg = urllib.request.Request("https://github.com/a/b/blob/main/x.md", headers=UA)
            rg.stricte = True
            assert red.redirect_request(rg, None, 302, "x", {}, "https://github.com/a/b/blob/dev/x.md").full_url == "https://github.com/a/b/blob/dev/x.md"
            for mauvaise in ("https://github.com/a/b/commit/0123456", "https://github.com/a/b/blob/0123abc/x.md", "https://github.com/a/b/pull/3", "https://github.com/a/b/compare/main...x", "https://gitlab.com/a/b/-/commit/0123abc"):
                try:
                    red.redirect_request(rg, None, 302, "x", {}, mauvaise)
                    raise AssertionError(mauvaise)
                except RedirectionRefusee:
                    pass
            assert not C.destination_ok("https://minecraft.wiki/w/Special:PermanentLink/5", "https://minecraft.wiki/w/Port?oldid=5")  # ancienne version d'un wiki : jamais suivie
            r1 = urllib.request.Request("https://wiki.interne.test/a", headers=UA)  # départ hors des sites connus, ou lecture locale (pas stricte) : comme avant
            r1.stricte = True
            assert red.redirect_request(r1, None, 302, "x", {}, "https://autre.test/b").full_url == "https://autre.test/b"
            assert red.redirect_request(urllib.request.Request("https://modrinth.com/mod/ok", headers=UA), None, 302, "x", {}, "https://wiki.interne.test/x") is not None
            C.destination_ok = vrai_destination
            def refuse(req, timeout=30):
                raise RedirectionRefusee("x")
            globals()["ouvrir"] = refuse
            assert lue_sans_session("https://modrinth.com/mod/ok", passage=phrase) == "connexion"
            globals()["ouvrir"] = faux_ouvrir(b"<p>Bonjour tout le monde ici present</p>", "https://wiki.interne.test/b")
            assert telecharger("https://minecraft.wiki/w/a") == "" and ARRIVEES.get("https://minecraft.wiki/w/a") is None  # même refus à la lecture PC
            appels = []
            C._json_web = lambda u, delai: (appels.append(u), (200, {"status": "approved", "slug": u.rsplit("/", 1)[1], "project_type": "mod"}))[1]
            globals()["ouvrir"] = faux_ouvrir(b"<p>Bonjour tout le monde ici present</p>", "https://modrinth.com/mod/ok?v=2")
            assert lue_sans_session("https://modrinth.com/mod/ok", passage=phrase) == "public" and appels == ["https://api.modrinth.com/v2/project/ok"]  # même hôte et chemin, requête changée : recontrôlé
            appels.clear()
            globals()["ouvrir"] = faux_ouvrir(b"<p>Bonjour tout le monde ici present</p>", "https://modrinth.com/mod/ok")
            assert lue_sans_session("https://modrinth.com/mod/ok", passage=phrase) == "public" and appels == []  # adresse identique : rien à revérifier
            C._json_web = lambda u, delai: (lambda r: (r[0], {**r[1], "slug": u.rsplit("/", 1)[1], "project_type": "mod"} if r[1] else r[1]))(etats.get(u.rsplit("/", 1)[1], (404, None)))
            globals()["ouvrir"] = faux_ouvrir(b"<p>Bonjour tout le monde ici present, une page</p>", "https://minecraft.wiki/w/b")
            assert "Bonjour" in telecharger("https://minecraft.wiki/w/a")
        finally:
            C._json_web = vrai_json
            globals()["journal"] = vrai_journal
            globals()["PDF_PERMIS"] = True
    finally:
        globals()["ouvrir"] = avant_ouvrir
    avant, vrai_urlopen, vrai_pdf = PDF_PERMIS, urllib.request.urlopen, pdf_en_texte
    appels = []
    with tempfile.TemporaryDirectory() as d:
        env = {k: os.environ.get(k) for k in ("CYCLE_DONNEES", "CYCLE_REGLAGES")}
        os.environ.update(CYCLE_DONNEES=d, CYCLE_REGLAGES=str(Path(d) / "r.json"))
        try:
            for type_, adresse, brut in (("application/pdf", "https://exemple.org/a", b"%PDF-1.7 x"), ("text/html", "https://exemple.org/doc.PDF", b"<p>x</p>"),
                                         ("text/html", "https://exemple.org/a", b"%PDF-1.7 x")):
                urllib.request.urlopen = lambda req, timeout, t=type_, a=adresse, b=brut: Reponse(b, t, a)
                globals()["pdf_en_texte"] = lambda b: appels.append(1) or "texte du pdf"
                PDF_PERMIS = False
                assert telecharger("https://exemple.org/a") == "" and not appels
                PDF_PERMIS = True
                if brut.startswith(b"%PDF"):
                    assert telecharger("https://exemple.org/a") == "texte du pdf" and appels == [1]  # base personnelle : comme avant
                appels.clear()
            assert "PDF ignoré" in (Path(d) / "base" / "doc_rejets.log").read_text(encoding="utf-8")
        finally:
            PDF_PERMIS, urllib.request.urlopen = avant, vrai_urlopen
            globals()["pdf_en_texte"] = vrai_pdf
            for k, v in env.items():
                os.environ.pop(k, None) if v is None else os.environ.update({k: v})
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
