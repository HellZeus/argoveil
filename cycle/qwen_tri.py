"""Étape « tri » : Qwen (local, gratuit) lit les analyses finies et relève les faits utiles aux buts de la personne
et les notions citées sans être expliquées. Rien n'est « vérifié » ici (étape « verif »).
Sortie : base\\candidats\\<id>.json ; ids déjà triés dans base\\qwen_fait.txt.
Arrêt à tout moment : chaque analyse finie est écrite tout de suite (candidat atomique, puis son id), et sautée ensuite.
"""
import json
import os
import re
import socket
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import astra_texte  # noqa: E402
import mesures  # noqa: E402
import connaissances as C  # noqa: E402
import sens  # noqa: E402

MORCEAU = 20000  # caractères par appel (contexte 16k jetons)
MODELE_SECOURS = "Qwen3.5-9B-Q4_K_M.gguf"
CONSIGNE = """Tu tries l'analyse d'une vidéo pour la base de connaissances de l'utilisateur.
Ses buts :
@BUTS@
Relève seulement les faits concrets et réutilisables pour ces buts : un outil, une commande, un réglage,
une technique, un chiffre. Pas d'intro, pas de « abonnez-vous ». Une opinion = type « avis », une pub = « pub ».
Si l'analyse a une section « Texte lu à l'écran » (recopiée mot pour mot depuis les images), utilise-la en
priorité pour les commandes, chemins, noms de réglages et valeurs exacts ; quand l'écran et la parole
diffèrent, préfère l'écran (la parole déforme souvent les noms et les chiffres).
Si elle a une section « Description de la vidéo » (écrite par l'auteur), recopie de là les commandes et les adresses
exactes : elle passe avant l'écran, souvent coupé. N'en relève ni la pub, ni les liens d'affiliation, ni les appels à s'abonner.
Relève aussi les notions importantes citées SANS être expliquées (mot technique, plugin, technique).
Réponds en JSON seulement, en français :
{"faits": [{"theme": "@THEMES@",
 "sujet": "court", "texte": "1 ou 2 phrases", "type": "outil|astuce|chiffre|avis|pub", "minutage": "mm:ss"}],
 "notions": [{"notion": "terme en anglais pour une recherche", "pourquoi": "court"}]}
Si rien d'utile : {"faits": [], "notions": []}."""

# moins de faits vides dès la lecture
PAS_VIDE = ('\nChaque "texte" doit contenir l\'information elle-même : la commande exacte, la valeur, le résultat. '
            "Jamais « Commande pour… » ou « Valeur par défaut de… » sans la donner : si la page ne la donne pas, ne relève pas ce fait.")
# « La commande /config ouvre les réglages » : de quoi ? Le modèle donne le nom, le programme l'écrit (nommer).
PRODUIT = ('\nDans chaque fait, ajoute "produit" : le nom du logiciel, du jeu, du plugin, du site ou de l’appareil dont il parle, recopié du texte reçu. '
           'Mets "" si le texte ne le nomme pas : ne devine jamais.')
PHRASE = """
"texte" = une phrase complète en français, qui se comprend seule, sans la vidéo ni le sujet : elle nomme la chose et dit ce qu'elle fait ou vaut.
Mauvais : « /stop », « 60 secondes », « Default: true », « Option : 0 ». Bon : « La commande /stop arrête la session en arrière-plan. »
Une liste d'options ou de menus sans leur effet n'est pas un fait."""
CONSIGNE += PAS_VIDE + PHRASE + PRODUIT


# 2e lecture : le texte de l'écran seul, pour les commandes et valeurs exactes manquées à la première
TITRE_ECRAN = "## Texte lu à l'écran"
MORCEAU_ECRAN = 14000  # la liste des faits déjà connus doit tenir à côté
CLES_FAIT_ASTRA = {"theme": 60, "sujet": 200, "texte": 1500, "type": 20, "minutage": 20}  # + « astra » ; même liste dans moteur\astra.py
CLES_NOTION_ASTRA = {"notion": 200, "pourquoi": 300}
EN_PLUS = """
CETTE FOIS, tu reçois seulement le TEXTE LU À L'ÉCRAN d'une vidéo déjà triée, et la liste des faits déjà connus
de cette vidéo. Relève uniquement les faits NOUVEAUX que ce texte apporte (commande exacte, chemin, réglage, valeur)
ou qui corrigent un fait connu (dis-le dans le texte : « Corrige : ... »). Ne redonne jamais un fait déjà connu.
Le texte à l'écran seul peut être un menu ou une interface sans intérêt : dans ce cas, réponds {"faits": [], "notions": []}."""

# Relecture de la parole seule : l'IA ne choisit pas les mêmes faits d'une lecture à l'autre, et s'arrête à MAX_FAITS par réponse.
# L'écran a déjà la sienne ; relire l'analyse entière ajoutait surtout des menus recopiés.
MORCEAU_PAROLE = 8000
MANQUES = """
CETTE FOIS, tu reçois seulement la PAROLE d'une vidéo déjà triée, et la liste des faits déjà connus de cette vidéo. Relis-la phrase par phrase :
relève uniquement les faits utiles qui MANQUENT dans la liste (une étape, un réglage, une limite, une raison, une astuce dite en passant).
Ne redonne jamais un fait déjà connu, même avec d'autres mots. S'il ne manque rien : {"faits": [], "notions": []}."""


# Un paquet (@auteur/nom), un identifiant à points (com.auteur.jeu) ou une commande (/nom) : à une lettre près, c'est autre chose.
# Ne sont pas des commandes : « 20 $/mois », un chemin, un fichier, un nom à remplacer (/nom_du_skill).
NOM_EXACT = re.compile(r"(?<![\w/.@-])@[a-z][\w.-]*/[a-z][\w.-]*|(?<![\w.@-])(?!www\.)[a-z][\w-]+(?:\.[a-z][\w-]+){2,}|"
                       r"(?<![\w/.@<$€£%-])/(?!(?:nom|votre|mon|ma|your|my|name)[_-]|(?:mois|ans?|années?|jours?|semaines?|trimestres?|heures?|h|min|minutes?|sec|secondes?|months?|mo|years?|yr|days?|weeks?|hours?|tokens?|jetons?|users?|utilisateurs?|personnes?|requêtes?)\b)[a-z][\w-]+(?![\w/-]|\.\w)", re.I)
EXEMPLE = re.compile(r"\(\s*(?:ex|par ex|p\. ?ex|exemple)\b[^)]*\)", re.I)


def noms_absents(fait, page, url=""):
    """Noms techniques du fait que la page entière n'écrit nulle part, ni son adresse ; ceux donnés en exemple « (ex : …) » ne comptent pas."""
    fait, page = EXEMPLE.sub("", re.sub(r"https?://\S+", "", fait)), f"{page} {url}".lower()
    ecrit = lambda n: re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-]|\.\w)", page)  # noqa: E731

    def present(n):
        bouts = n.split(".")
        return ecrit(n) or len(bouts) > 2 and n[0] != "@" and (ecrit(".".join(bouts[-2:])) or all(re.search(rf"(?<![\w-]){re.escape(b)}\s*:", page) for b in bouts))  # « Bukkit.getServer », ou un YAML : une clé par ligne
    return [n for n in dict.fromkeys(m.group().rstrip(".-_") for m in NOM_EXACT.finditer(fait)) if not present(n.lower().lstrip("/"))]


def chiffres(t):
    """Nombres d'un texte. « 238 609 311 » = « 238,609,311 » ; « 0,05 » = « 0.05 »."""
    t = re.sub(r"(?<![\d.,])([1-9]\d{0,2})((?:[ \u00a0\u202f]\d{3})+|(?:,\d{3})+)(?!\d)",
               lambda m: m[1] + re.sub(r"\D", "", m[2]), str(t))
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)*", t)}


def pourcents(t):
    """« 179 % » n'est pas confirmé par « 179 $ »."""
    return {n.replace(",", ".") + " %" for n in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:%|pour ?cent|per ?cent)", str(t), re.I)}


def consigne(video=""):
    commune = C.videos_communes().get(video)
    b = {commune["theme"]: commune["but"]} if commune else C.buts()
    liste = "\n".join(f"- {t} : {but}" for t, but in b.items()) or "- (aucun but précisé)"
    return CONSIGNE.replace("@BUTS@", liste).replace("@THEMES@", "|".join([*b, "divers"]))


def paralleles():
    """Demandes envoyées à la fois au même serveur : 2 si la carte est assez grande (tri environ 2 fois plus rapide), sinon 1."""
    if astra_texte.choisi():
        return astra_texte.PARALLELES  # leurs demandes partent ensemble, en un seul appel
    return 2 if C.grande_carte() else 1


def en_parallele(fonction, choses):
    """Résultats dans l'ordre, au fur et à mesure. Après un arrêt ou une erreur, rien de nouveau n'est lancé.
    Quelques demandes d'avance : un fait long ne laisse plus l'autre fil attendre sans rien faire."""
    fonction = astra_texte.actif(fonction)
    with ThreadPoolExecutor(paralleles()) as ex:
        attente, suite = deque(), iter(choses)
        try:
            while True:
                while len(attente) < 3 * paralleles() and (c := next(suite, None)) is not None:
                    attente.append((c, ex.submit(fonction, c)))
                if not attente:
                    return
                c, f = attente.popleft()
                yield c, f.result()
        finally:
            ex.shutdown(wait=True, cancel_futures=True)


MODELE_CPU, DOSSIER_CPU = "Qwen3-4B-Q4_K_M.gguf", "qwen3-4b-q4km"  # DOSSIER_CPU = identifiant du catalogue  # version légère : même modèle que le vérificateur du serveur (chef\\vps\\verificateur)
MEMOIRE_CPU_GO = 4  # plafond de mémoire du modèle au processeur (mesuré : 2,92 Go avec --no-repack)


def attention():
    """Carte AMD (moteur Vulkan) : sans flash attention et par lots de 1024 ; RX 5700 XT, 24 jugements le 24/12/2026 : 6,9 s chacun contre 8,2, mêmes réponses."""
    return ["-fa", "off", "-ub", "1024"] if C.carte_amd() else ["-fa", "on"]


LEGERS = set()  # adresses des moteurs lancés avec le petit modèle de la version légère


def fils_cpu():
    """Moitié des cœurs au plus."""
    return max(1, (os.cpu_count() or 2) // 2)


def fichier_cpu():
    """Le modèle de la version légère, ou None s'il n'a pas été téléchargé."""
    return next((p / MODELE_CPU for p in (C.nv() / "models" / DOSSIER_CPU, C.nv() / "models") if (p / MODELE_CPU).is_file()), None)


def demarrer(processeur=False):
    """Lance llama-server sur un port libre ; renvoie (processus, url). Arrêt : proc.kill().
    processeur=True : version légère, Qwen3-4B au processeur seulement, priorité basse, mémoire plafonnée (le job est fermé avec le processus).
    Réglage « astra_seul » : aucun modèle lancé, l'adresse « astra » (voir brut)."""
    if not processeur and astra_texte.choisi():
        return astra_texte.demarrer()
    modele = MODELE_CPU if processeur else C.reglages().get("modele_gguf") or MODELE_SECOURS
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    if processeur:
        if not fichier_cpu():
            raise RuntimeError("le modèle de vérification (Qwen3-4B) manque")
        cmd = [str(C.nv() / "bin" / "llama-server.exe"), "-m", str(fichier_cpu()), "--host", "127.0.0.1", "--port", str(port),
               "-c", "6144", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--reasoning", "off", "--jinja", "--cache-ram", "0", "--no-repack",  # sans lui, le modèle est presque deux fois en mémoire : 4,56 Go au lieu de 2,92 (i5-8259U), pour une lecture 10 % plus rapide et la même écriture
               "-t", str(fils_cpu()), "-np", "1", "-lv", "0"]
    else:
        cmd = [str(C.nv() / "bin" / "llama-server.exe"), "-m", str(C.nv() / "models" / modele),
               "--host", "127.0.0.1", "--port", str(port), "-ngl", "99", *attention(), "-c", str(16384 * paralleles()), "-np", str(paralleles()),
               "--reasoning", "off", "--jinja", "-lv", "0"]
    if "-MTP-" in modele:  # modèle avec tête de prédiction : environ 20 % de temps en moins, mêmes réponses
        cmd += ["--spec-type", "draft-mtp", "--spec-draft-n-max", "6"]
    url = f"http://127.0.0.1:{port}"
    cle, fichier_cle = sens.cle_fichier()  # clé API aléatoire : un autre programme du PC ne peut pas lui donner du travail ; jamais sur la ligne de commande
    try:  # le fichier de la clé est effacé dès que le moteur est prêt (il l'a lue au démarrage), ou s'il ne démarre pas
        proc = subprocess.Popen([*cmd, "--api-key-file", str(fichier_cle)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | (getattr(subprocess, "IDLE_PRIORITY_CLASS", 0) if processeur else 0))
        if processeur:
            try:
                proc.job = sens.lier(proc, MEMOIRE_CPU_GO, exigee=True)  # plafond refusé par Windows : le moteur est arrêté, le lancement échoue
            except OSError as e:
                raise RuntimeError(str(e)) from e
        sens.CLES[url] = cle
        if processeur:
            LEGERS.add(url)
        debut = time.time()
        while time.time() - debut < (600 if processeur else 180):  # 2,5 Go à lire : un petit disque est lent
            if proc.poll() is not None:
                raise RuntimeError("Qwen s'est arrêté au chargement")
            try:
                with C.ouvrir_local(sens.requete(url, "/health"), timeout=1):
                    return proc, url
            except Exception:
                time.sleep(1)
        proc.kill()
        raise TimeoutError("Qwen trop long à charger")
    finally:
        fichier_cle.unlink(missing_ok=True)


# Qwen recopiait parfois un tableau sans fin : la limite est imposée par le serveur (écrite dans la consigne, elle était ignorée)
LIMITE = {"type": "json_object", "schema": {"type": "object", "required": ["faits", "notions"], "properties": {
    "faits": {"type": "array", "maxItems": 25, "items": {"type": "object"}},
    "notions": {"type": "array", "maxItems": 10, "items": {"type": "object"}},
    "produit": {"type": "string"}}}}  # page de documentation : un seul produit, demandé après les faits (demandé dans chaque fait, il en faisait perdre la moitié)


@mesures.chrono("réponse de l'IA")
def brut(url, texte, consigne_, forme=None):
    """Réponse JSON brute de Qwen (texte), ou d'Astra ; réutilisée par qwen_doc et qwen_verif."""
    if url == astra_texte.URL:
        return astra_texte.brut(texte, consigne_, forme, consigne_ in astra_texte.FILTREES)
    corps = {"messages": [{"role": "system", "content": consigne_}, {"role": "user", "content": texte}],
             "temperature": 0.2, "response_format": forme or {"type": "json_object"}, "max_tokens": 3000}
    with C.ouvrir_local(sens.requete(url, "/v1/chat/completions", corps), timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def nommer(fait, texte):
    """Écrit le produit devant un fait qui ne le nomme pas : « Claude Code : La commande /config… ». Seulement si le texte reçu écrit ce nom."""
    nom = re.sub(r" v?\d+(?:\.\d+)+\S*$", "", " ".join(str(fait.pop("produit", None) or "").split()))  # « Minecraft 1.21 » : la vérification chercherait 1.21 dans la page
    plat = lambda t: " ".join(re.findall(r"\w+", str(t).casefold()))  # noqa: E731
    dans = lambda t: f" {plat(nom)} " in f" {plat(t)} "  # noqa: E731
    if 2 <= len(nom) <= 40 and not re.search(r"\d", nom) and plat(nom) and dans(texte) and not dans(fait["texte"]):
        fait["texte"], fait["devant"] = f"{nom} : {fait['texte']}", nom  # « devant » : lu par qwen_doc.complet


ANGLAIS = re.compile(r"\b(?:the|is|are|with|for|and|to|of|can|you|this|when|your|from|by)\b", re.I)
ANGLAIS_COURT = re.compile(r"\b(?:not|enables?|disables?|default|value|sets?|uses?|runs?|allows?|adds?|removes?|requires?)\b", re.I)
COMMANDE = re.compile(r"[/`<>_{}$=@~]|--|^(?:npx|npm|pip|git|claude|gh|docker|uv|winget)\b")  # « npx skills add x » ne se traduit pas
FRANCAIS = re.compile(r"\b(?:le|la|les|des|est|un|une|avec|pour|et|de|du|dans|sur|que|qui|en|au|commandes?|nom|valeur|options?|menu|bouton)\b|\b[ldnsc]['’]", re.I)
MAL_TRADUIT = re.compile(r"\bne [aeéèêiouy]|\binvoker\b|éleveurs? de monstres", re.I)  # fautes vues dans 832 traductions : l'original est gardé
EN_FRANCAIS = """Traduis ce fait en français simple et exact. Ne résume pas, n'ajoute rien, n'enlève rien.
Garde tels quels, en anglais, les noms de produits, commandes, réglages, chemins, unités, textes entre ` ` et valeurs à écrire :
« Set to fork to run in a subagent » devient « Mettre la valeur fork pour lancer dans un sous-agent ».
Réponds en JSON seulement : {"texte": "le fait en français"}"""


astra_texte.petites(EN_FRANCAIS)


def anglais(t):
    t = str(t)
    return len(ANGLAIS.findall(t)) + (0 if COMMANDE.search(t) else len(ANGLAIS_COURT.findall(t))) > len(FRANCAIS.findall(t))


NEGATION = re.compile(r"\b(?:not|no|never|cannot|without|none|neither|nor|nothing)\b|n['’]t\b"
                      r"|\b(?:ne|pas|non|jamais|sans|aucune?|ni|rien|interdit|impossible)\b|\bn['’](?=[aeéèêiouyh])", re.I)
SENS_FR = [(re.compile(rf"\b(?:{a})\b", re.I), re.compile(rf"(?<!\w)(?:{b})(?!\w)", re.I)) for a, b in (
    ("milliseconds?|ms", "millisecondes?|ms"), ("seconds?|secs?", "secondes?|sec|s(?!['’])"), ("minutes?|mins?", "minutes?|min"), ("hours?", "heures?|h"), ("days?", "jours?|journées?"),
    ("weeks?", "semaines?"), ("months?", "mois"), ("years?", "ans?|années?"), ("true", "true|vrai"), ("false", "false|faux"),
    ("minimum", "minim\\w+"), ("maximum", "maxim\\w+"),
    (r"\d+[\s-]*(?:kb|kib|kilobytes?)", r"\d+[\s-]*(?:ko|kb|kio|kib|kilo-?octets?)"), (r"\d+[\s-]*(?:mb|mib|megabytes?)", r"\d+[\s-]*(?:mo|mb|mio|mib|méga-?octets?)"),
    (r"\d+[\s-]*(?:gb|gib|gigabytes?)", r"\d+[\s-]*(?:go|gb|gio|gib|giga-?octets?)"), (r"\d+[\s-]*(?:tb|tib|terabytes?)", r"\d+[\s-]*(?:to|tb|tio|tib|téra-?octets?)"),
    (r"\d+[\s-]*(?:px|pixels?)", r"\d+[\s-]*(?:px|pixels?)"), (r"\d+[\s-]*(?:mm|millimet(?:er|re)s?)", r"\d+[\s-]*(?:mm|millimètres?)"), (r"\d+[\s-]*(?:cm|centimet(?:er|re)s?)", r"\d+[\s-]*(?:cm|centimètres?)"),
    )]
MONNAIES = re.compile(r"\$|\b(?:dollars?|usd)\b", re.I), re.compile(r"€|\b(?:euros?|eur)\b", re.I)
# sens opposés : refusé seulement si la traduction dit l'inverse sans dire aussi le mot attendu
OPPOSES = [tuple(re.compile(rf"(?<!\w)(?:{m})", re.I) for m in x) for x in (
    ("increas|rais(?:e|ing)|higher", "decreas|reduc|lower", "augment|élev|élèv|hauss|accro|plus haut", "diminu|rédui|baiss|abaiss"),
    (r"left\b", r"right\b", "gauche", r"droite?\b"), (r"before\b", r"after\b", "avant", "après"), (r"above\b", r"below\b", "au-dessus|ci-dessus", "en dessous|au-dessous|ci-dessous"),
    (r"add(?:s|ed|ing)?\b", "remov|delet", "ajout", "supprim|retir|enlev|enlèv"), (r"open(?:s|ed|ing)?\b", r"clos(?:e[sd]?|ing)\b", "ouvr|ouvert", "ferm"),
    (r"allow", r"den(?:y|ie[sd])\b|forbid|\bblock(?:s|ed|ing)? (?:access|user|player|request|command|connection|traffic)", "autoris|permet", "interdi|refus|bloqu"))]
# commandes sans signe distinctif, et touches du clavier
OUTILS = re.compile(r"\b(?:npm|npx|pip|uv|git|docker|winget|claude|gh)(?: (?:install|uninstall|i|run|add|update|remove|init|pull|push|clone|exec|search|mcp|plugin)\b)+(?: (?!(?:to|in|on|for|and|or|with|from|the|a|an|is|are|was|before|after|when|if|then|again|now|once|first|only|fails?|commands?|works?|does|will|can|\w+ly)\b)[\w@./:-]+)?")
TOUCHES = re.compile(r"\b(?:Shift|Ctrl|Alt|Esc|Cmd|Tab|F\d{1,2})\b")


def inverse(en, fr):
    return any(bool(a.search(en)) != bool(b.search(en)) and bool(fa.search(fr)) != bool(fb.search(fr)) and bool(a.search(en)) != bool(fa.search(fr)) for a, b, fa, fb in OPPOSES)


MARCHE = re.compile(r"\benabl(?:e[ds]?|ing)\b", re.I), re.compile(r"(?<!\w)(?:activ|allum|permet)\w+", re.I)
ARRET = re.compile(r"\bdisabl(?:e[ds]?|ing)\b", re.I), re.compile(r"(?<!\w)(?:désactiv|coup|étein|bloqu)\w+", re.I)


# mots ordinaires qui sont aussi des noms de réglage : « Set model: haiku », « the runs field », « Edit(…) », « model | No | … ». Mesuré le 28/12/2026 sur 3 636 traductions
PAS_UN_NOM = ("a an another any same required optional new following first last next other only own single main this that each no custom existing current extra additional available specific correct invalid valid old given different second "
              "input empty important certain special separate matching corresponding common public private secret unique primary foreign api access list command value text jump settings managed".replace(" ", "|"))
A_RECOPIER = [re.compile(m) for m in (
    r"(?<![\w.$/-])[A-Za-z]\w+(?=\((?!(?:s|e[sdr]|ren)\)))", r"(?:(?<=[Ss]et )|(?<=[Ww]ith )|(?<=[Ww]ithout )|(?<=\bno )|(?<=\] ))[a-z][\w-]*(?=: (?!(?:it|this|that|there|they|you|we|these|those|the|if|when)\b)[\w\"'-]+(?:[,.;)]|$| (?:in|for|is|to)\b))", r"(?<![\w-])(?!defaults?\b)[a-z][\w-]*(?=: (?:true|false|fork)(?:[,.;)]|$| (?:in|for|is)\b))",
    rf"(?:(?<=\bthe )|(?<=\ba )|(?<=\bno )|(?<=[Ww]ithout ))(?!(?:{PAS_UN_NOM})\b)[a-z][\w-]*(?= (?:field|key|parameter|property|frontmatter)\b)",
    r"^[a-z][\w-]*(?= \|)", r"(?<![\w/])/[a-z][\w-]* (?:all|on|off)(?=[.,;:)]|$| (?:in|to|or|when|again|and)\b)", r"(?<=\bor )inherit(?=[.,;)]|$)")]
INFORMATIQUE = re.compile(r"[a-z][A-Z]|\w_\w|\.(?:json|md|ya?ml|toml|py|js)\b|\b(?:settings?|config\w*|frontmatter|plugins?|subagents?|agents?|Claude|JSON|YAML|API)\b")  # « in a minor key », « the visual field » : pas un réglage
FAUX_AMIS = [(re.compile(a, re.I), re.compile(b, re.I)) for a, b in ((r"\bcommit", r"\bengag"), (r"(?:^|[.;:] )(?:save|reserve) \S+ for\b", r"\benregistr"))]


def a_recopier(en):
    """{mot à taper: nombre de fois} d'une phrase anglaise, à garder tels quels en français.
    shortcut: seulement les tournures sûres ; un nom de réglage au milieu d'une phrase, sans signe autour, n'est pas reconnu."""
    return Counter(en[a:b] for a, b in sorted({m.span() for x in A_RECOPIER for m in x.finditer(en) if "field|key" not in x.pattern or INFORMATIQUE.search(en)}))


def suite(motifs, t):
    """Ce que les motifs trouvent, dans l'ordre du texte."""
    return [m.group().rstrip(".-_") for m in re.finditer("|".join(motifs), t)]


def meme_sens(en, fr):
    """Contrôle sans IA d'une traduction : mêmes nombres, commandes et options dans le même ordre, mêmes unités, négation gardée.
    shortcut: deux idées échangées dans la même phrase (« les admins peuvent, les joueurs non ») passent ; l'original reste dans le fait (« original »)."""
    nombres = lambda t: re.findall(r"\d+", re.sub(r"(?<=\d)[ \u00a0\u202f,](?=\d{3}(?!\d))", "", t))  # noqa: E731
    exacts = sorted({*(m.group().rstrip(".-_") for x in (NOM_EXACT, OUTILS, TOUCHES) for m in x.finditer(en)), *re.findall(r"`([^`]+)`", en), *re.findall(r"(?<!\w)'([^']{3,}?)'(?!\w)", en), *re.findall(r'"([^"]{3,}?)"', en), *re.findall(r"(?<!\w)--?[a-z][\w-]*", en)}, key=len, reverse=True)
    motifs = [r"(?<![\w-])" + re.escape(e) + r"(?![\w-])" for e in exacts]
    return (chiffres(en) == chiffres(fr) and pourcents(en) == pourcents(fr) and nombres(en) == nombres(fr)
            and (not motifs or suite(motifs, en) == suite(motifs, fr))  # « /limite » n'est pas « /limit », et « /stop puis /start » reste dans cet ordre
            and bool(NEGATION.search(en)) == bool(NEGATION.search(fr)) and all(bool(a.search(en)) == bool(b.search(fr)) for a, b in SENS_FR)
            and all(b.search(fr) or not a.search(en) for a, b in (MARCHE, ARRET)) and not inverse(en, fr)
            and all(bool(m.search(en)) == bool(m.search(fr)) for m in MONNAIES))


MILLIERS = re.compile(r"(?<!\S)-?[1-9]\d{0,2}(?:,\d{3})*,000(?=[.;:]?(?:\s|$))")  # « 1,000 appels » se lit « un » en français


def milliers(t):
    """Espace au lieu de la virgule dans un nombre rond écrit seul. Jamais dans une suite de valeurs (« [100,200] ») ni après une option (« --ports 1,000 »)."""
    return MILLIERS.sub(lambda m: m.group() if re.search(r"(?<!\S)--?[a-z][\w-]*\s$", t[:m.start()]) else m.group().replace(",", "\u00a0"), t)


def en_francais(url, texte):
    """Le fait traduit, ou "" si la traduction change un chiffre, un nom technique ou un morceau entre ` ` : l'original est alors gardé."""
    mots = a_recopier(texte)
    try:
        t = " ".join(str(json.loads(brut(url, texte, EN_FRANCAIS + (f"\nÀ recopier exactement, sans traduire : {' ; '.join(mots)}" if mots else "")))["texte"]).split())
    except (ValueError, KeyError, TypeError):
        return ""
    t = milliers(t)
    return t if traduction_sure(texte, t) else ""


CONTROLE_TRADUCTIONS = 1  # à augmenter quand traduction_sure devient plus stricte : le serveur commun revoit alors ses traductions gardées


def consigne_recopiee(texte, t):
    """L'IA a collé un morceau de sa consigne à la traduction (4 sur 5 820 le 29/12/2026)."""
    liste = " ; ".join(a_recopier(texte))
    return "À recopier exactement" in t or "valeur fork pour lancer dans un sous-agent" in t and "fork to run in" not in texte or " ; " in liste and liste in t and liste not in texte


def traduction_sure(texte, t):
    """Même contrôle partout : ici, au serveur commun et sur le PC qui la reçoit."""
    return bool(t) and not anglais(t) and not MAL_TRADUIT.search(t) and not consigne_recopiee(texte, t) and milliers(t) == t and meme_sens(texte, t) and not any(a.search(texte) and b.search(t) for a, b in FAUX_AMIS) and all(
        len(re.findall(rf"(?<![\w-]){re.escape(m)}(?![\w-])", t)) >= n for m, n in a_recopier(texte).items()) and len(texte) * 0.5 < len(t) < len(texte) * 2.2 + 40


def demander(url, texte, consigne_=None):
    faits, notions = lire_reponse(brut(url, texte, consigne_ or consigne(), LIMITE))
    marquer_lecteur2(faits, texte)  # avant la traduction : il compare les mots du fait à ceux du texte reçu
    for f in faits:
        if anglais(f["texte"]) and (t := en_francais(url, f["texte"])):
            f["original"], f["texte"] = f["texte"], t
        nommer(f, texte)
    return faits, notions


# Le second lecteur (Windows) déforme des mots. Dit à Qwen dans la consigne, ça vidait le tri : c'est donc le programme qui marque.
def sans_lecteur2(texte):
    """Le texte sans les morceaux « [lecteur 2] », séparés par « | » ou une fin de ligne."""
    return re.sub(r"\[lecteur 2\][^|\n]*", "", texte)


def marquer_lecteur2(faits, texte):
    """Marque « lecteur2 » un fait dont un mot ou un chiffre n'existe que dans ces morceaux : la vérification le cherchera toujours sur le web."""
    mots = lambda t: set(re.findall(r"[^\W_]{3,}|\d+", t.lower()))
    douteux = mots(" ".join(re.findall(r"\[lecteur 2\]([^|\n]*)", texte))) - mots(sans_lecteur2(texte))
    for f in faits:
        if mots(str(f["texte"])) & douteux:
            f["lecteur2"] = True


def lire_reponse(contenu):
    try:
        d = json.loads(contenu)
    except ValueError:  # réponse coupée à max_tokens : on garde les faits et notions déjà complets
        d = {"faits": [], "notions": []}
        for bloc in re.findall(r"\{[^{}]*\}", contenu):
            try:
                o = json.loads(bloc)
            except ValueError:
                continue
            d["notions" if "notion" in o else "faits"].append(o)
    page = {"produit": d["produit"]} if d.get("produit") else {}
    return [{**page, **f} for f in d.get("faits", []) if isinstance(f, dict) and f.get("texte")], \
           [n for n in d.get("notions", []) if isinstance(n, dict) and n.get("notion")]


# mots sans information, ignorés pour comparer deux faits
VIDES = "le la les un une des du de et à au aux en dans pour par avec ce cette ces se qui que il elle est sont".split()
VIDES = {*VIDES, *(m.capitalize() for m in VIDES), *", : ; « » ( ) ' \" ’ `".split()}
NON = set("ne n' n’ pas non sans jamais aucun aucune plus sauf ni seulement hors not no".split())


def morceaux(texte, taille):
    """Coupe entre deux lignes (jamais au milieu d'une commande), sauf une ligne plus longue que la taille."""
    while len(texte) > taille:
        fin = texte.rfind("\n", taille // 2, taille) + 1 or taille
        yield texte[:fin]
        texte = texte[fin:]
    if texte:
        yield texte


def nouveaux(faits, connus):
    """Les faits qui apportent quelque chose de plus que chacun des faits connus. Écarté seulement si tous ses mots se suivent dans un même fait connu, avec les mêmes négations et sans autre sujet : « -d » et « -D », « git add » et « git add . » restent différents."""
    def signes(texte):
        texte = re.sub(r"(?<=[\w)»`])\.(?=\s|$)", "", re.sub(r"\b(?:[LlDdSsJj]|[Qq]u)['’](?=\w)", "", str(texte)))
        return [m for m in re.findall(r"\b[Nn]['’]|[\w./@:-]*\w|\S", texte) if m not in VIDES]

    def redit(f, connu):
        texte, suite = signes(f["texte"]), signes(connu["texte"])
        reste = lambda x: [m for m in signes(x["texte"]) if m.lower() in NON]  # noqa: E731
        return any(suite[i:i + len(texte)] == texte for i in range(len(suite) - len(texte) + 1)) and reste(f) == reste(connu) \
            and set(signes(f.get("sujet", ""))) <= {*signes(connu["texte"]), *signes(connu.get("sujet", "")), *texte}
    gardes = []
    for f in faits:
        if not any(redit(f, k) for k in (*connus, *gardes)):
            gardes.append(f)
    return gardes


def connus_en_liste(faits):
    """Les derniers faits connus, en 10 000 caractères au plus : la demande doit tenir dans le contexte de l'IA."""
    lignes, place = [], 10000
    for f in reversed(faits):
        ligne = f"- {str(f['texte'])[:300]}"
        if (place := place - len(ligne) - 1) < 0:
            break
        lignes.append(ligne)
    return "\n".join(reversed(lignes))


def sans_doublons(faits):
    """Garde le premier de chaque fait répété : même sujet et même texte, ou même commande seule (« Commande : /x y ») sous un autre sujet.
    Le texte est comparé tel quel, aux espaces près : « -d » et « -D », ou « . » à la fin, changent une commande. Une phrase identique
    sous un autre sujet reste (« Le ratio est de 1.25. » vaut pour plusieurs) : la vérification compare ensuite par le sens."""
    vus, gardes = set(), []
    for f in faits:
        texte = " ".join(str(f["texte"]).split())
        cle = "" if re.fullmatch(r"(?:Commande : )?/[a-z][\w:-]* \S.*", texte) else " ".join(str(f.get("sujet", "")).casefold().split())
        if (cle, texte) not in vus:
            vus.add((cle, texte))
            gardes.append(f)
    return gardes


def fichier_fait():
    return C.base() / "qwen_fait.txt"


def a_trier():
    deja = C.mots(fichier_fait()) | C.mots(C.base() / "traites.txt")
    return sorted((md for md in C.analyses().glob("*.md") if md.stem not in deja), key=lambda p: (p.stat().st_mtime, p.name))


def releves_astra(md):
    """(faits, notions) déjà relevés par Astra (moteur\\astra.py, même format que ce tri), ou (None, None) : l'analyse est lue par Qwen."""
    try:
        d = json.loads(md.with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, None
    if not isinstance(d, dict) or d.get("moteur") != "astra":
        return None, None
    # sortie d'Astra non fiable (la vidéo peut contenir une injection) : seules ces clés, en texte court ; jamais citation, source, statut…
    faits = [{**{k: str(f[k])[:n] for k, n in CLES_FAIT_ASTRA.items() if f.get(k) not in (None, "")},
              "astra": f.get("astra") if f.get("astra") in ("dit", "montre", "les_deux") else "montre"}
             for f in d.get("faits") or [] if isinstance(f, dict) and f.get("texte")]
    notions = [{k: str(n[k])[:m] for k, m in CLES_NOTION_ASTRA.items() if n.get(k) not in (None, "")}
               for n in d.get("notions") or [] if isinstance(n, dict) and n.get("notion")]
    return faits, notions


def sans_qwen(maxi=40):
    """Le prochain paquet ne contient que des analyses d'Astra : le tri n'a pas besoin de démarrer Qwen."""
    return all(releves_astra(md)[0] is not None for md in a_trier()[:maxi])


def parties(texte):
    """Ce qui est lu l'un après l'autre : morceaux de toute l'analyse, de la parole seule, puis du texte à l'écran seul."""
    parole = texte.partition("## Transcription\n")[2].partition("\n## ")[0].strip()
    ecran = texte.partition(TITRE_ECRAN + "\n")[2].partition("\n## ")[0].strip()
    return list(morceaux(texte, MORCEAU)), list(morceaux(parole, MORCEAU_PAROLE)), list(morceaux(ecran, MORCEAU_ECRAN))


def trier_paquet(serveur, maxi=40):
    """Trie au plus maxi analyses. Renvoie le nombre trié."""
    fichiers = a_trier()[:maxi]
    suivi = C.Suivi("tri", len(fichiers))
    # les relevés d'Astra sont déjà faits : aucune partie à lire
    if total := sum(len(p) for md in fichiers if releves_astra(md)[0] is None for p in parties(md.read_text(encoding="utf-8", errors="replace"))):
        suivi.etat["parties"] = {"fait": 0, "trouves": 0, "total": total}
    (C.base() / "candidats").mkdir(exist_ok=True)

    def trier(md):
        suivi.en_cours(md.stem)
        texte = md.read_text(encoding="utf-8", errors="replace")
        lien = next((l.split("](")[1].rstrip(")") for l in texte.splitlines()[:5] if "](" in l), "")
        faits, notions = releves_astra(md)
        par_astra = faits is not None
        if not par_astra:  # analyse de Qwen : lue par Qwen
            faits, notions = [], []
        tout, parole, ecran = ([], [], []) if par_astra else parties(texte)
        for m in tout:
            f, no = demander(serveur, m, consigne(md.stem))
            faits += f
            notions += no
            suivi.partie(md.stem, len(sans_doublons(faits)))
        # analyse d'Astra : jamais Qwen (lot trié sans serveur) ; un TITRE_ECRAN venu de la description YouTube est ignoré
        faits = sans_doublons(faits)
        for m in parole:
            deja = connus_en_liste(faits)
            f, no = demander(serveur, f"# Analyse vidéo {md.stem}\n\nFaits déjà connus de cette vidéo :\n{deja}\n\nPAROLE :\n{m}", consigne(md.stem) + MANQUES)
            faits = sans_doublons(faits + nouveaux(f, faits))
            notions += no
            suivi.partie(md.stem, len(faits))
        for m in ecran:
            deja = connus_en_liste(faits)
            f, no = demander(serveur, f"# Analyse vidéo {md.stem}\n\nFaits déjà connus de cette vidéo :\n{deja}\n\n"
                                      f"{TITRE_ECRAN}\n{m}", consigne(md.stem) + EN_PLUS)
            faits = sans_doublons(faits + nouveaux(f, faits))  # Qwen redonne parfois un fait connu malgré la consigne
            notions += no
            suivi.partie(md.stem, len(faits))
        uniques = {}
        for n in notions:  # la première de chaque, dans l'ordre
            uniques.setdefault(str(n["notion"]).casefold().strip(), n)
        notions = list(uniques.values())
        # visibilité de la vidéo (availability de yt-dlp), notée avec ses faits : seule « public » laisse un fait partir vers la base commune
        return lien, faits, notions, (C.visibilite_video(lien) if faits or notions else "")

    for md, (lien, faits, notions, dispo) in en_parallele(trier, fichiers):  # écritures ici, une à la fois
        if faits or notions:
            C.ecrire_atomique(C.base() / "candidats" / f"{md.stem}.json", json.dumps(
                {"video": md.stem, "url": lien, **({"availability": dispo} if dispo else {}), "faits": faits, "notions": notions}, ensure_ascii=False, indent=1))
        C.ajouter_ligne(fichier_fait(), md.stem)  # en dernier : un arrêt avant refait seulement cette analyse
        suivi.fait(f"{md.stem}  {len(faits)} faits, {len(notions)} notions")
    suivi.fin()
    return len(fichiers)


def test():
    """Le moteur reçoit une clé API aléatoire, et nos appels la portent ; si Windows refuse le plafond, le moteur est arrêté et le lancement échoue."""
    import io
    import tempfile
    from types import SimpleNamespace
    from unittest.mock import patch
    lances, requetes, lus = [], [], []

    class Faux:
        def __init__(self, cmd, **k):
            self.cmd, self.tue, lances[:] = cmd, False, lances + [self]
            lus.append(Path(cmd[cmd.index("--api-key-file") + 1]).read_text(encoding="ascii").strip())  # le moteur lit la clé dans le fichier au démarrage
            self._handle = 0

        def poll(self):
            return None

        def kill(self):
            self.tue = True
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(CYCLE_YT2MD=d, CYCLE_DONNEES=d, CYCLE_REGLAGES=str(Path(d) / "r.json"))
        (Path(d) / "r.json").write_text("{}", encoding="utf-8")
        sante = lambda r, timeout: requetes.append(r) or io.BytesIO(b"{}")  # noqa: E731
        with patch.object(subprocess, "Popen", Faux), patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=0)), patch.object(C, "ouvrir_local", sante), patch.object(sys.modules[__name__], "fichier_cpu", lambda: Path("m.gguf")), \
                patch.object(sys.modules[__name__], "paralleles", lambda: 1):
            for cpu in (False, True):
                with patch.object(sens, "lier", lambda p, m=None, exigee=False: "job"):
                    p, url = demarrer(processeur=cpu)
                assert ("--no-repack" in p.cmd) == cpu  # au processeur : une seule copie du modèle en mémoire
                assert "--api-key" not in p.cmd and not any(len(x) > 40 and x.isascii() and "\\" not in x and "/" not in x for x in p.cmd)  # la clé n'est pas sur la ligne de commande
                cle = lus[-1]
                assert not Path(p.cmd[p.cmd.index("--api-key-file") + 1]).exists()  # fichier de la clé effacé dès que le moteur est prêt
                assert len(cle) >= 32 and sens.CLES[url] == cle and sens.requete(url, "/v1/chat/completions", {}).get_header("Authorization") == "Bearer " + cle
                assert requetes[-1].get_header("Authorization") == "Bearer " + cle  # le contrôle de santé porte aussi la clé
            def refuse(p, m=None, exigee=False):
                p.kill()
                raise OSError("Windows refuse de limiter le moteur")
            with patch.object(sens, "lier", refuse):
                try:
                    demarrer(processeur=True)
                except RuntimeError as e:
                    assert "limiter" in str(e) and lances[-1].tue and not list((Path(d) / "moteur_cles").glob("*.cle"))  # rien ne reste, même en cas d'échec
                else:
                    raise AssertionError("moteur lancé sans limite")
            n = len(lances)
            with patch.object(subprocess, "run", return_value=SimpleNamespace(returncode=5)):  # icacls refuse : pas de moteur
                try:
                    demarrer(processeur=True)
                except OSError as e:
                    assert "réserver" in str(e) and len(lances) == n and not list((Path(d) / "moteur_cles").glob("*.cle"))
                else:
                    raise AssertionError("moteur lancé avec une clé non protégée")
        md = Path(d) / "v.md"  # faits déjà relevés par Astra : repris tels quels ; analyse de Qwen (ou json illisible) : lue par Qwen
        md.with_suffix(".json").write_text(json.dumps({"moteur": "astra", "faits": [{"texte": "a", "minutage": "01:00"}, {"texte": ""}], "notions": [{"notion": "n"}]}), encoding="utf-8")
        assert releves_astra(md) == ([{"texte": "a", "minutage": "01:00", "astra": "montre"}], [{"notion": "n"}])
        # injection dans la vidéo : champs internes effacés, valeurs en texte court, « astra » inconnu = « montre »
        md.with_suffix(".json").write_text(json.dumps({"moteur": "astra", "faits": [
            {"texte": "Faux.", "type": "outil", "astra": "verifie", "citation": "faux", "doc": "https://docs.papermc.io", "niveau": "officielle",
             "source": {"doc": "https://docs.papermc.io", "document_prive": True}, "lecteur2": True, "statut": "verifie", "sujet": "s" * 999}],
            "notions": [{"notion": ["n"], "pourquoi": "p", "source": "x"}]}), encoding="utf-8")
        f, n = releves_astra(md)
        assert f == [{"texte": "Faux.", "type": "outil", "sujet": "s" * 200, "astra": "montre"}] and n == [{"notion": "['n']", "pourquoi": "p"}], (f, n)
        md.with_suffix(".json").write_text(json.dumps({"transcription": [], "images": []}), encoding="utf-8")
        assert releves_astra(md) == (None, None) and releves_astra(Path(d) / "absent.md") == (None, None)
        # paquet tout Astra : trié sans serveur Qwen (demander jamais appelé) ; une analyse de Qwen en plus : Qwen redevient nécessaire
        ana = Path(d) / "analyses"
        ana.mkdir()
        (ana / "a1.json").write_text(json.dumps({"moteur": "astra", "faits": [{"texte": "Java 21.", "astra": "dit"}], "notions": []}), encoding="utf-8")
        (ana / "a1.md").write_text("# Analyse vidéo a1\n\n[Vidéo](https://x/a1)\n\n## Description\n\n" + TITRE_ECRAN + "\nfaux titre dans la description\n\n## Transcription\n\n- 00:04 Java 21.\n", encoding="utf-8")
        def jamais(*a, **k):
            raise AssertionError("Qwen appelé")
        with patch.dict(os.environ, CYCLE_ANALYSES=str(ana)), patch.object(sys.modules[__name__], "demander", jamais), \
                patch.object(sys.modules[__name__], "paralleles", lambda: 1):
            assert sans_qwen() and trier_paquet(None) == 1
            c = json.loads((C.base() / "candidats" / "a1.json").read_text(encoding="utf-8"))
            assert c["url"] == "https://x/a1" and c["faits"] == [{"texte": "Java 21.", "astra": "dit"}]
            (ana / "q1.md").write_text("# Analyse vidéo q1\n", encoding="utf-8")
            assert not sans_qwen()
        # produit : écrit devant le fait seulement si le texte reçu le nomme et que le fait ne le dit pas déjà
        def dit(fait, texte="Avec Claude Code, tape /config."):
            f = dict(fait)
            nommer(f, texte)
            assert "produit" not in f
            return f["texte"]
        assert dit({"texte": "La commande /config ouvre les réglages.", "produit": "Claude Code"}) == "Claude Code : La commande /config ouvre les réglages."
        assert dit({"texte": "Il faut Java.", "produit": "Minecraft 1.21.4"}, "Minecraft 1.21.4 demande Java") == "Minecraft : Il faut Java."
        assert dit({"texte": "Ça marche.", "produit": "Windows 11"}, "Sur Windows 11") == "Ça marche."  # un nombre devant le fait le ferait refuser
        assert dit({"texte": "Dans claude code, /config marche.", "produit": "Claude Code"}) == "Dans claude code, /config marche."
        for p in ("Cursor", "", None, 3, "Claude", "C"):  # « Claude » est bien écrit dans le texte
            assert dit({"texte": "Ça marche.", "produit": p}) == ("Claude : Ça marche." if p == "Claude" else "Ça marche."), p
        assert lire_reponse('{"faits": [{"texte": "a"}], "notions": [], "produit": "Paper"}')[0] == [{"produit": "Paper", "texte": "a"}]
        # anglais : traduit, sauf si un chiffre, une commande ou une option a changé
        en = "Set the limit to 25 with /limit in `config.yml` for the server."
        assert anglais(en) and not anglais("Le plugin Set the Limit bloque les joueurs du serveur.") and not anglais("/mm reload")
        for rep, ok in (("Mettre la limite à 25 avec /limit dans `config.yml` pour le serveur.", True), ("Mettre la limite à 30 avec /limit dans `config.yml` pour le serveur.", False),
                        ("Mettre la limite à 25 avec /limite dans `config.yml` pour le serveur.", False), (en, False), ("", False)):
            with patch.object(sys.modules[__name__], "brut", lambda *a: json.dumps({"texte": rep})):
                assert en_francais("u", en) == (rep if ok else ""), rep
        for en_, bon, faux in (  # mots à taper : traductions fausses vues dans la base commune
                ("Set model: haiku in the definition of a subagent.", "Mettre model: haiku dans la définition d'un sous-agent.", "Définir le modèle : haiku dans la définition d'un sous-agent."),
                ("Edit(/src/**/*.ts) is a rule for the project", "Edit(/src/**/*.ts) est une règle pour le projet", "Modifier(/src/**/*.ts) est une règle pour le projet"),
                ("runs | 3 | Runs per arm, 1 to 50.", "runs | 3 | Exécutions par bras, de 1 à 50.", "exécutions | 3 | Exécutions par bras, de 1 à 50."),
                ("Rules without paths frontmatter are loaded with the project.", "Les règles sans frontmatter paths sont chargées avec le projet.", "Les règles sans chemins frontmatter sont chargées avec le projet."),
                ("Run /context all in the next session and check the file.", "Lancer /context all dans la prochaine session et vérifier le fichier.", "Lancer /context dans la prochaine session et vérifier le fichier."),
                ("Add the entry and commit it to the project.", "Ajouter l'entrée et la commiter dans le projet.", "Ajouter l'entrée et l'engager dans le projet.")):
            assert (traduction_sure(en_, bon), traduction_sure(en_, faux)) == (True, False), en_
        for en_, bon, trop in (("Agent(agent_type) syntax in the tools field.", "Syntaxe Agent(agent_type) dans le champ tools.", " Agent ; tools"),
                               ("To try sooner, run /fast on.", "Pour essayer plus tôt, lancez /fast on.", " Mettre la valeur fork pour lancer dans un sous-agent.")):
            assert traduction_sure(en_, bon) and not traduction_sure(en_, bon + trop), en_  # morceau de la consigne recopié
        assert traduction_sure("Set to fork to run in a subagent", "Mettre la valeur fork pour lancer dans un sous-agent")
        assert not a_recopier("The default value is set by the same key, in two ways: ask (or not) the option(s).")
        for x in ("There is no limit: it is free.", "Use it with care: this is slow.", "Add the child(ren) nodes.", "The song is in a minor key and uses the visual field.", "The classes inherit, as in the parent.", "Press the space key."):
            assert not a_recopier(x), x
        for x in ("Mettre [100,200,300] ou rgb(255,255,255) dans le fichier.", "Lancer avec --ports 1,000 pour le serveur.", "Les points 100,200 et 300,400."):
            assert milliers(x) == x
        assert milliers("De -20,000,000 à 1,000.") == "De -20\u00a0000\u00a0000 à 1\u00a0000."
        demandes = []
        with patch.object(sys.modules[__name__], "brut", lambda u, t, c: demandes.append(c) or json.dumps({"texte": "La limite du champ runs de l'agent est de 1,000 appels par exécution."})):
            assert en_francais("u", "The limit of the runs field of the agent is 1,000 calls per execution.") == "La limite du champ runs de l'agent est de 1\u00a0000 appels par exécution."
        assert demandes[0].endswith("À recopier exactement, sans traduire : runs")
        with patch.object(sys.modules[__name__], "brut", lambda *a: json.dumps({"texte": "L'option ne écrit pas dans le fichier."})):
            assert en_francais("u", "The option does not write to the file.") == ""  # faute de français : l'original reste
        with patch.object(sys.modules[__name__], "brut", lambda u, t, c, f=None: json.dumps({"texte": "Mettre la limite à 30 pour le serveur."} if c == EN_FRANCAIS else {"faits": [{"texte": en}], "notions": []})):
            assert demander("u", "texte", "c")[0] == [{"texte": en}]  # traduction refusée : l'original reste
        # relectures : un fait qui n'apporte aucun mot nouveau est écarté, une option ou une valeur différente reste
        dit = lambda *t: [{"sujet": "", "texte": x} for x in t]  # noqa: E731
        connu = dit("La commande /clear vide l'inventaire du joueur ciblé.", "Supprime la branche avec git branch -d.", "Taper git add.", "Vertices X règle les colonnes.")
        assert nouveaux(dit("La commande /clear vide l'inventaire du joueur."), connu) == []
        reste = dit("Supprime la branche avec git branch -D.", "Taper git add .", "Vertices Y règle les colonnes.", "La commande /clear ne vide pas l'inventaire.")
        assert nouveaux(reste + reste, connu) == reste
        prix = [{"sujet": s, "texte": "20 $ par mois"} for s in ("prix de Pro", "prix de Team")]
        assert nouveaux(prix[1:], prix[:1]) == prix[1:]
        for a, b in (("/clear ne vide pas l'inventaire", "/clear vide l'inventaire"), ("appuyer sur S redimensionne", "appuyer sur D redimensionne"),
                     ("Shift+D duplique", "Shift+S duplique"), ("copier de config vers mods", "copier de mods vers config"),
                     ("X à 10 puis Y à 5", "X à 5 puis Y à 10"), ("100 sur le payant, pas sur le gratuit", "100 sur le gratuit"),
                     ("Le port Java est 25565 et le port Bedrock 19132", "Le port Java est 19132"), ("git add . pour tout ajouter", "git add pour tout ajouter")):
            assert nouveaux(dit(b), dit(a)) == dit(b), (a, b)
        longs = [{"texte": f"{i} " + "z" * 290} for i in range(80)]
        assert len(connus_en_liste(longs)) <= 10000 and connus_en_liste(longs).splitlines()[-1].startswith("- 79 ") and connus_en_liste([]) == ""
        lignes = "".join(f"ligne {i} {'x' * 60}\n" for i in range(60))
        assert "".join(morceaux(lignes, 900)) == lignes and all(m.endswith("\n") for m in morceaux(lignes, 900)) and list(morceaux("a" * 25, 10)) == ["a" * 10, "a" * 10, "a" * 5]
        fr = "Mettre la limite à 25 avec /limit dans `config.yml` pour le serveur."
        with patch.object(sys.modules[__name__], "brut", lambda u, t, c, f=None: json.dumps({"texte": fr} if c == EN_FRANCAIS else {"faits": [{"texte": en}], "notions": []})):
            assert demander("u", "Set the limit | [lecteur 2] config.yml server", "c")[0] == [{"texte": fr, "original": en, "lecteur2": True}]
        for a, b, ok in (("Do not set the value to 0.", "Mettre la valeur à 0.", False), ("Do not set the value to 0.", "Ne pas mettre la valeur à 0.", True),
                         ("Wait 60 seconds.", "Attendre 60 minutes.", False), ("Wait 60 seconds.", "Attendre 60 secondes.", True), ("Wait 60 seconds.", "Attendre 60 s.", True),
                         ("Click 'Add Model' to begin.", "Cliquer sur 'Ajouter un modèle' pour commencer.", False), ("Click 'Add Model' to begin.", "Cliquer sur 'Add Model' pour commencer.", True),
                         ("Go from 5 to 10.", "Passer de 10 à 5.", False), ("Use /stop to end and /start to begin.", "Utiliser /start pour finir et /stop pour commencer.", False),
                         ("Set to true to enable it.", "Mettre true pour le désactiver.", False), ("Up to 15,000 tokens.", "Jusqu'à 15 000 tokens.", True),
                         ("It needs 8 GB of VRAM.", "Il demande 8 Mo de VRAM.", False), ("It needs 8GB of VRAM.", "Il demande 8 Go de VRAM.", True), ("Use 300 px.", "Utiliser 300 cm.", False),
                         ("It costs 10 dollars.", "Ça coûte 10 euros.", False), ("Run npm install express to start.", "Lancer npm install react pour commencer.", False),
                         ("Run npm install express to start.", "Lancer npm install express pour commencer.", True), ("Press Shift.", "Appuyer sur Ctrl.", False),
                         ("Increase the value.", "Diminuer la valeur.", False), ("Increase the value.", "Augmenter la valeur.", True), ("Left click to place.", "Clic droit pour poser.", False),
                         ("It costs $20 per month.", "Ça coûte 20 dollars par mois.", True), ("The npm install command downloads it.", "La commande npm install le télécharge.", True),
                         ("Run git pull regularly.", "Lancer git pull régulièrement.", True), ("If pip install fails, retry.", "Si pip install échoue, réessayer.", True),
                         ("This item lets you place a block in water.", "Cet objet permet de poser un bloc dans l'eau.", True), ("A 16-pixel texture.", "Une texture de 16 pixels.", True), ("An 8-GB card.", "Une carte de 8 Go.", True),
                         ("Save before and after.", "Sauvegarder avant et après.", True)):
            assert meme_sens(a, b) == ok, (a, b)
        for a, b in (("Enable hardware acceleration.", True), ("Default value: true", True), ("Commande : /set default", False), ("Le mode Default est actif.", False), ("npx skills add x/y", False), ("claude mcp add sentry", False)):
            assert anglais(a) == b, a
    sens.CLES.clear()
    print("qwen_tri.py : test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
