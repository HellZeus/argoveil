"""Étape « pages » : Qwen (local, gratuit) lit des pages web pour les notions qui manquent (manques.jsonl).

Pour chaque manque « ouvert » ou « doc_a_lire » dont le thème a un but dans les réglages :
  1. recherche web publique (sites officiels du thème si connus, sinon tout le web écrit, sans vidéos) ;
  2. page enregistrée en texte dans base\\docs\\<nom>.txt ;
  3. Qwen en tire des faits AVEC une citation recopiée mot pour mot ;
  4. tout fait dont la citation n'est pas dans la page est rejeté ; les autres vont dans base\\candidats\\doc_<nom>.json ;
  5. le manque passe en « doc_lue » ou « doc_introuvable ».
Arrêt à tout moment : chaque manque fini est écrit tout de suite (manques.jsonl remplacé en une fois), et sauté ensuite.
"""
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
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
 "notions": []}""" + qwen_tri.PAS_VIDE


# Modrinth : données lues par son API publique (ses règles l'autorisent, mais interdisent d'entraîner une IA avec).
# Stack Exchange : ne pas brancher, ses règles interdisent la collecte automatique pour un outil d'IA sans accord écrit (17/12/2026).
SERVEURS_MC = ("paper", "spigot", "bukkit", "purpur", "folia", "velocity")
FICHE_MODRINTH = re.compile(r"https?://(?:www\.)?modrinth\.com/(?:plugin|mod|datapack|project)/([\w!@$.+-]+)/?(?:[?#].*)?$")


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


def connexion_sure(adresse, timeout=20, source_address=None, **_):
    """Connexion seulement vers une adresse publique (comme chef.connexion_sure) : un lien trouvé sur le web ne doit pas
    faire lire une machine de la maison. Le contrôle porte sur l'adresse vraiment utilisée, donc aussi à chaque redirection."""
    hote, port = adresse
    if port not in (80, 443):
        raise OSError("port refusé")
    for famille, genre, proto, _, cible in socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(cible[0].split("%")[0])
        if not (getattr(ip, "ipv4_mapped", None) or ip).is_global or ip.is_multicast:
            raise OSError("adresse privée refusée")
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


_URLOPEN = urllib.request.urlopen  # shortcut: si un essai remplace urlopen, on l'appelle tel quel ; en vrai on passe toujours par l'ouvreur sûr


def ouvrir(req, timeout=30):
    if urllib.request.urlopen is not _URLOPEN:
        return urllib.request.urlopen(req, timeout=timeout)
    ouvreur = urllib.request.OpenerDirector()  # monté à la main : ni fichier local, ni ftp, ni proxy
    for h in (_OuvreHttp, _OuvreHttps, urllib.request.HTTPRedirectHandler, urllib.request.HTTPDefaultErrorHandler, urllib.request.HTTPErrorProcessor,
              urllib.request.UnknownHandler):
        ouvreur.add_handler(h())
    return ouvreur.open(req, timeout=timeout)


def telecharger(url):
    _ARRIVEE.url = url
    if m := FICHE_MODRINTH.match(url):
        ARRIVEES.pop(url, None)
        return fiche_modrinth(m[1])
    with ouvrir(urllib.request.Request(url, headers=UA)) as r:
        if C.site(r.url) != C.site(url):
            _ARRIVEE.url = ARRIVEES[url] = r.url
        else:
            ARRIVEES.pop(url, None)
        brut = r.read(3_000_000)
        if brut[:1024].lstrip().startswith(b"%PDF-"):  # un PDF n'est pas une page web
            brut += r.read(PDF_MAX)
            return pdf_en_texte(brut) if len(brut) < PDF_MAX else ""
        charset = r.headers.get_content_charset()
    texte = html_en_texte(decoder(brut, charset))
    return texte if lisible(texte) else ""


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


def bon_sujet(serveur, m, url, texte):
    """Exemple : « Coupe auto » (montage) avait ramené le manuel d'un coupé Mercedes."""
    rep = json.loads(qwen_tri.brut(serveur, f"Notion : {m['notion']}\nContexte : {m.get('pourquoi', '')}\nDomaine : {m['theme']}\n\n"
                                            f"Page {url}\n{texte[:3000]}", SUJET, SUJET_FORME))
    return rep["meme_sujet"] == "oui", rep["sujet_de_la_page"]


def norm(s):
    s = s.replace("|", " ").lower().translate(str.maketrans({"’": "'", "‘": "'", "ʼ": "'", "`": "'", "“": '"', "”": '"', "«": '"', "»": '"',
                                           "–": "-", "—": "-", "−": "-", "‑": "-", " ": " "}))
    return re.sub(r"\s+", " ", s).strip()


def citation_ok(citation, texte_page):
    c = norm(str(citation or ""))
    return len(c) >= 20 and c in norm(texte_page)


def complet(fait):
    """Un fait trop court (« /stop », « 60 seconds ») ne se comprend pas seul : on y joint son sujet et la phrase de la page."""
    texte, sujet, citation = (str(fait.get(k) or "").strip() for k in ("texte", "sujet", "citation"))
    if len(re.findall(r"(?<![\w/$.-])[^\W\d_]{2,}(?![\w/(=.-]*[\w(=])", texte)) >= 4:  # de vrais mots, pas des commandes
        return texte
    return f"{sujet} : {texte}" + ("" if norm(citation) in norm(texte) else f" (page : « {citation} »)")


def chiffres_ok(fait, texte_page):
    """Tous les chiffres du fait sont dans la page : la citation seule ne le garantit pas."""
    return all(lus(fait.get("texte")) <= lus(texte_page) for lus in (qwen_tri.chiffres, qwen_tri.pourcents))


def nom_fichier(notion):
    return re.sub(r"[^a-z0-9]+", "_", notion.lower()).strip("_")[:60]


def a_lire(tous=None):
    """Manques à lire : thème avec un but, pas déjà essayés aujourd'hui (erreur réseau)."""
    aujourdhui = datetime.now().date().isoformat()
    return sorted((m for m in (C.lire(C.manques_fichier()) if tous is None else tous)
                   if m["statut"] in ("ouvert", "doc_a_lire") and m.get("doc_essai") != aujourdhui and C.actif(m["theme"])), key=lambda m: C.rang(m["theme"]))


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


def lire_paquet(demarrer, maxi=15):
    """Lit au plus maxi manques. demarrer() lance Qwen (seulement si une page est trouvée) et renvoie (processus, url).
    Renvoie le nombre de pages qui ont donné des faits."""
    tous = C.lire(C.manques_fichier())
    choix = a_lire(tous)[:maxi]
    suivi = C.Suivi("pages", len(choix))
    proc = url_qwen = None
    n = 0
    try:
        for m in choix:  # les objets de choix sont ceux de tous : on réécrit tous après chaque manque
            suivi.en_cours(f"{m['notion'][:80]}")
            try:
                url = m.get("url") or chercher_page(m["notion"], sites_du_theme(m["theme"]), C.but_du_theme(m["theme"]))
                texte = telecharger(url) if url else ""
                url = arrivee(url) if url else url
            except (OSError, ValueError, KeyError, IndexError) as e:  # réseau ou blocage : pas de conclusion
                journal(f"{m['notion']} : erreur réseau {e}")
                m["doc_essai"] = datetime.now().date().isoformat()  # pas de nouvel essai avant demain
                C.ecrire_jsonl(C.manques_fichier(), tous)
                suivi.fait(f"erreur réseau : {m['notion'][:70]}")
                continue
            if not texte:
                m["statut"] = "doc_introuvable"
                journal(f"{m['notion']} : aucune page trouvée")
                C.ecrire_jsonl(C.manques_fichier(), tous)
                suivi.fait(f"aucune page : {m['notion'][:70]}")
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
                suivi.fait(f"page hors sujet : {m['notion'][:70]}")
                continue
            C.ecrire_atomique(C.base() / "docs" / f"{nom}.txt", url + "\n" + texte)
            faits, vus, phrase = [], 0, ""
            if FICHE_MODRINTH.match(url):  # la 1re ligne vient des données de Modrinth : gardée telle quelle, sans Qwen
                phrase = texte.split("\n", 1)[0]
                faits.append({"theme": m["theme"], "sujet": f"{m['notion']} : compatibilité", "texte": phrase, "type": "outil", "minutage": "",
                              "citation": phrase, "source": {"doc": url, "citation": phrase, "page": f"docs/{nom}.txt"}})
                vus = 1
            but = C.but_du_theme(m["theme"])
            debut = apres_sommaire(texte) if ".pdf" in url.lower() else 0
            for i in range(debut, min(len(texte), debut + 3 * qwen_tri.MORCEAU), qwen_tri.MORCEAU):
                f, _ = qwen_tri.demander(url_qwen, f"Notion : {m['notion']}\nBut : {but}\n\n{texte[i:i + qwen_tri.MORCEAU]}", CONSIGNE)
                vus += len(f)
                for x in f:
                    if phrase and norm(str(x.get("citation"))) in norm(phrase):  # Qwen répète la ligne déjà gardée
                        continue
                    if citation_ok(x.get("citation"), texte):
                        x["theme"], x["texte"] = m["theme"], complet(x)
                        x["source"] = {"doc": url, "citation": x["citation"], "page": f"docs/{nom}.txt"}
                        if not chiffres_ok(x, texte):  # chiffre absent de la page : vérification normale
                            del x["citation"]
                        faits.append(x)
                    else:
                        journal(f"{nom} : fait rejeté, citation introuvable : {str(x.get('citation'))[:120]!r}")
            if faits:
                C.ecrire_atomique(C.base() / "candidats" / f"doc_{nom}.json", json.dumps(
                    {"video": f"doc_{nom_fichier(m['notion'])}", "url": url, "faits": faits, "notions": []}, ensure_ascii=False, indent=1))
                m["statut"] = "doc_lue"
                n += 1
            else:
                m["statut"] = "doc_introuvable"
            journal(f"{m['notion']} : {url} -> {len(faits)} gardés, {vus - len(faits)} rejetés")
            C.ecrire_jsonl(C.manques_fichier(), tous)  # en dernier : un arrêt avant refait seulement ce manque
            suivi.fait(f"{len(faits)} faits gardés : {m['notion'][:70]}")
    finally:
        if proc is not None:
            proc.kill()
    suivi.fin()
    return n


def test():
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
    for url in ("http://127.0.0.1/", "http://[::1]/", "file:///etc/passwd"):  # la lecture complète refuse aussi, sans réseau public
        try:
            telecharger(url)
        except (OSError, ValueError):
            continue
        raise AssertionError(url)
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
