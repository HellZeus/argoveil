"""Étape « verif » : Qwen (local, gratuit) vérifie les faits candidats, puis les range dans la base.

Règles :
  - avis ou pub : jamais « Vérifié » ;
  - fait tiré d'une page (source.doc) : sa citation a déjà été retrouvée mot pour mot dans la page ;
  - fait tiré d'une vidéo : recherche web écrite, Qwen lit jusqu'à 3 pages et dit confirme / contredit / absent avec
    une citation ; le verdict n'est gardé que si la citation est vraiment dans la page ;
  - « Vérifié » = une source officielle, ou deux sources reconnues de sites différents ; une seule autre source = « Probable » ;
  - « Montré en vidéo » : étapes visibles à l'écran, à essayer, pas de preuve web ;
  - fait vide ou déjà dans la base mot pour mot : mis à part (lots\\ecartes_<lot>.jsonl) ;
  - fait hors des buts de l'utilisateur (sauf sujet sans but, avec la base commune : C.garde_au_travail) : pas vérifié, mis à part (lots\\hors_but_<lot>.jsonl).

Un lot = des fichiers candidats choisis (environ FAITS_PAR_LOT faits), figés dans lots\\lot_en_cours\\plan.json.
Chaque unité finie (un fait, la fin d'un fichier) est ajoutée tout de suite à unites.jsonl. Après un arrêt, le lot
reprend au premier fait pas encore dans ce journal. Le rangement final est rejouable sans doublon.
"""
import difflib
import functools
import itertools
import json
import math
import os
import re
import shutil
import sys
import threading
import time
import urllib.error
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesures  # noqa: E402
import connaissances as C  # noqa: E402
import depots  # noqa: E402
import prives  # noqa: E402
import qwen_doc  # noqa: E402
import qwen_tri  # noqa: E402
import relecteur  # noqa: E402
import sens  # noqa: E402

FAITS_PAR_LOT = 40
MORCEAU_VIDEO, GARDES_VIDEO, PROCHES_VIDEO, ECART_VIDEO = 300, 14, 7, 5  # extrait de l'analyse : 14 morceaux de 300 caractères, dont 7 à 5 s au plus du minutage du fait. Mesuré le 23/12/2026 sur 762 faits : bon passage donné 677 fois, contre 224 avant
RANG = {"officielle": 0, "reconnue": 1, "autre": 2}
FENETRE = 6000  # caractères de page donnés à Qwen (le passage qui parle le plus du fait)
CONSIGNE_PASSAGE = "Instruct: Trouve le passage de la page qui confirme ou contredit ce fait\nQuery: "
MORCEAU_SENS, PAS_SENS, GARDES_SENS, GARDES_CPU = 1200, 800, 8, 4  # 277 vraies pages le 20/12/2026, bonne phrase gardée : 242 avec 4 passages, 258 avec 8
MORCEAUX_CHATGPT = 12  # voir passages_mots
MORCEAUX_CPU = 24  # au processeur, le modèle de sens ne lit que ceux-là ; mesuré sur 141 vraies preuves : bon passage gardé 132 fois, contre 133 en lisant toute la page, environ 2,5 fois plus vite
CONSIGNE = """Tu vérifies UN fait pour une base de connaissances. On te donne le fait, puis un extrait d'une page web.
1. Découpe le fait en éléments : chaque nom (commande, plugin, réglage, outil, menu), chaque chiffre, version ou
   unité, chaque condition (plateforme, version, « seulement si »), et l'affirmation principale.
2. Pour chaque élément, dis s'il est écrit dans l'extrait avec la MÊME valeur et pour la MÊME chose
   (attention aux homonymes : un mot identique qui désigne autre chose ne compte pas).
3. Verdict :
   "confirme" seulement si TOUS les éléments sont dans l'extrait ;
   "partiel" si l'idée y est mais qu'au moins un élément manque, est plus vague ou est ajouté par le fait ;
   "contredit" si l'extrait donne CLAIREMENT une autre valeur pour la même chose ;
   "absent" si l'extrait n'en parle pas ou parle d'autre chose.
"citation" = UNE phrase de l'extrait recopiée MOT POUR MOT (au moins 20 caractères) ; "" si "absent". N'invente rien.
Réponds en JSON seulement :
{"elements": [{"element": "...", "present": true}], "verdict": "confirme|partiel|contredit|absent", "citation": "...", "raison": "courte, en français"}"""
# Qwen répétait parfois ses éléments sans fin : sur le processeur la réponse dépassait 10 minutes et tout s'arrêtait. La longueur est imposée par le moteur.
JUGEMENT = {"type": "json_object", "schema": {"type": "object", "required": ["elements", "verdict", "citation", "raison"], "properties": {
    "elements": {"type": "array", "maxItems": 15, "items": {"type": "object", "required": ["element", "present"], "properties": {
        "element": {"type": "string", "maxLength": 120}, "present": {"type": "boolean"}}}},
    "verdict": {"enum": ["confirme", "partiel", "contredit", "absent"]},
    "citation": {"type": "string", "maxLength": 400}, "raison": {"type": "string", "maxLength": 250}}}}
DANS_VIDEO_CONSIGNE = """On te donne un fait et un extrait de l'analyse de la vidéo d'où il vient (transcription, images, texte à l'écran, description écrite par l'auteur).
Dis si la vidéo DIT ou MONTRE bien ce fait : "dit" ; si le fait DÉFORME la vidéo (elle dit autre chose,
un autre chiffre, un autre nom) : "deforme" ; si l'extrait n'en parle pas du tout : "absent".
"citation" = UNE phrase de l'extrait recopiée MOT POUR MOT (au moins 20 caractères) ; "" si "absent". N'invente rien.
Réponds en JSON seulement : {"verdict": "dit|deforme|absent", "citation": "...", "raison": "courte, en français"}"""
BUT_CONSIGNE = """On te donne le but de l'utilisateur et une notion (ou un fait) relevé dans une vidéo.
Réponds en JSON {"utile": true|false}.
false seulement s'il est CLAIREMENT hors du but : autre jeu ou autre logiciel, chose que le but écarte,
publicité d'un hébergeur, simple description de ce qu'on voit à l'écran.
Tout ce qui peut aider (plugin, réglage, mécanique, astuce, outil, chiffre de performance) -> true.
En cas de doute -> true."""
# une notion gardée fait lire une page entière (jusqu'à 46 faits) : plus strict que pour un fait
NOTION_CONSIGNE = """On te donne le but d'une personne et une notion citée dans une vidéo sans être expliquée.
Si elle est gardée, une page entière sera lue sur cette notion et ses faits iront dans la base de la personne.
"sert" : en quelques mots, ce que cette page apporterait au but ; "rien" si elle n'apporte rien.
"utile" : true seulement si comprendre cette notion aide DIRECTEMENT à atteindre le but ;
false si elle est d'un autre domaine, si elle est seulement citée en passant, ou si tu dois chercher un lien lointain.
Réponds en JSON seulement : {"sert": "...", "utile": true|false}"""
NOTION_FORME = {"type": "json_object", "schema": {"type": "object", "required": ["sert", "utile"], "properties": {
    "sert": {"type": "string", "maxLength": 150}, "utile": {"type": "boolean"}}}}
A_VERIFIER_CONSIGNE = """On te donne un fait relevé dans une vidéo de tutoriel. Dis s'il faut le VÉRIFIER sur le web.
Réponds en JSON {"verifier": true|false}.
false (pas besoin : la vidéo le montre, on peut l'essayer en une minute) : étapes de construction (blocs,
formes, dimensions d'une construction), idées de décor, couleurs, ce qu'on voit à l'écran, gestes dans un logiciel.
true (une erreur casserait quelque chose ou coûterait) : commande, réglage ou fichier de configuration, nom d'un
plugin ou d'un outil (existe-t-il, gratuit ou payant), compatibilité (version, mods), chiffre de
performance, prix, abonnement, quota, fonction d'une IA.
En cas de doute -> true."""


# Qwen corrige de tête un mot qui renverse le sens (« empêche » lu « permet »). Mesuré sur 80 cas neufs, 40 vrais et 40 retournés :
# 17 faux acceptés sans ces deux contrôles, 11 avec mot_remplace, 6 avec les deux (38 vrais gardés sur 40, environ 23 % de temps en plus).
CONSIGNE_RELIRE = """On te donne un FAIT et le passage de la page qui doit le prouver. Un mot du fait a peut-être été remplacé par un autre qui change le sens.
Ne corrige rien de tête : lis le FAIT tel qu'il est écrit, même s'il paraît faux.
1. "fait_dit" : recopie MOT POUR MOT les mots du fait qui donnent le sens (verbe, négation, permis ou interdit, avant ou après, minimum ou maximum, activé ou désactivé, qui fait l'action, valeur).
2. "page_dit" : recopie MOT POUR MOT les mots de la page qui disent la même chose.
3. "oppose" : true si l'un dit le contraire de l'autre, une autre valeur ou un autre rôle ; false si c'est le même sens, même dans une autre langue.
Réponds en JSON seulement : {"fait_dit": "...", "page_dit": "...", "oppose": true|false}"""
CONTREDIRE = """Tu es le CONTRADICTEUR d'une base de connaissances. Un premier lecteur, trop indulgent, a accepté cette PAGE comme preuve de ce FAIT.
Cherche ce que le fait affirme et que la page ne dit PAS : une condition, une cause, un nombre, une limite, un « toujours » ou « seulement », ou l'affirmation principale elle-même.
Une traduction fidèle, une reformulation ou une conséquence évidente n'est pas un manque. Un détail sans importance non plus.
1. "fait_dit" : ce que le fait affirme. 2. "page_dit" : ce que la page dit vraiment là-dessus. 3. "raisonnement" : compare, en 1 à 3 phrases.
4. "verdict" : "tout" si la page dit tout le fait ; "partie" si l'idée y est mais qu'une affirmation qui compte manque ; "non" si l'affirmation principale n'y est pas.
Réponds en JSON, dans cet ordre."""
CONTREDIRE_FORME = {"type": "json_schema", "json_schema": {"name": "avis", "strict": True, "schema": {
    "type": "object", "additionalProperties": False, "required": ["fait_dit", "page_dit", "raisonnement", "verdict"], "properties": {
        "fait_dit": {"type": "string", "maxLength": 300}, "page_dit": {"type": "string", "maxLength": 400}, "raisonnement": {"type": "string", "maxLength": 500},
        "verdict": {"enum": ["tout", "partie", "non"]}}}}}
RELIRE_FORME = {"type": "json_object", "schema": {"type": "object", "required": ["fait_dit", "page_dit", "oppose"], "properties": {
    "fait_dit": {"type": "string", "maxLength": 300}, "page_dit": {"type": "string", "maxLength": 300}, "oppose": {"type": "boolean"}}}}

# « /help » de Claude Code prouvé par la page « /help » de Minecraft : le fait seul ne dit pas de quoi il parle. La vidéo d'où il vient est donnée ici, une fois la page acceptée.
# 206 vraies preuves de la base relues à la main le 22/12/2026 : 46 pages hors sujet écartées sur 47, 151 bonnes gardées sur 159, environ 1 s par page acceptée.
MEME_CONSIGNE = """Un FAIT a été relevé dans une vidéo (ORIGINE). Une PAGE web contient une phrase qui lui ressemble.
Dis si la page parle de la MÊME chose que l'origine, ou seulement d'un homonyme ou d'une chose qui y ressemble.
1. "origine" : de quel jeu, logiciel, plugin, site ou produit précis parle le fait, d'après l'ORIGINE ?
2. "page" : de quel jeu, logiciel, plugin, site ou produit précis parle la PAGE ?
3. "meme" :
   true si c'est le même, si l'un fait partie de l'autre (un plugin ou un guide du même jeu pour une règle de ce jeu),
   ou si le fait est une règle générale (langage, technique, matériel) que la page explique pour le même usage ;
   false si c'est un autre jeu, un autre logiciel, un produit concurrent, un autre plugin, un lieu, un magasin, un objet réel,
   ou si seul un mot, un nom ou un chiffre est commun.
Réponds en JSON seulement : {"origine": "...", "page": "...", "meme": true|false}"""
MEME_FORME = {"type": "json_object", "schema": {"type": "object", "required": ["origine", "page", "meme"], "properties": {
    "origine": {"type": "string", "maxLength": 120}, "page": {"type": "string", "maxLength": 120}, "meme": {"type": "boolean"}}}}


# fait vide (« Commande pour X » sans la commande) : écarté seulement si les deux consignes disent « vide »
_VIDE = """On te donne un fait (sujet + texte) pour une base de connaissances. Dis s'il est VIDE.
VIDE = il annonce une information sans la donner, ou décrit une scène sans rien apprendre :
- « Commande pour retirer les modificateurs » (quelle commande ?) ; « Valeur par défaut du contexte » (combien ?) ;
  « Qualité de A comparée à B » (quel résultat ?) ; « Le joueur frappe un monstre avec une épée ».
PAS VIDE = une personne peut s'en servir ou apprend quelque chose de précis :
- la commande, la valeur, le chemin ou la touche est écrit (même sans phrase : « Commande : rtk gain », « port = 25565 ») ;
- il dit à quoi sert un outil, un réglage ou une méthode NOMMÉ dans le sujet ou le texte ;
- %s
En cas de doute : pas vide.
Réponds en JSON seulement : {"vide": true|false}"""
CONSIGNES_VIDE = (_VIDE % """il affirme une règle, une condition, une limite, une cause ou une façon de faire, même très courte :
  « X est nécessaire pour Y », « X se produit quand Y », « X est dans le fichier Y », « vérifier X avant Y »,
  « les critères de X sont A, B et C ».""", _VIDE % "il donne une règle, une condition, une limite ou une façon de faire.")


def vide(serveur, f):
    try:
        return all(json.loads(qwen_tri.brut(serveur, f"Sujet : {f.get('sujet', '')}\nTexte : {f.get('texte', '')}", c)).get("vide") is True
                   for c in CONSIGNES_VIDE)
    except (OSError, ValueError, AttributeError):  # panne : on garde le fait
        return False


def mot_pour_mot(f):
    return qwen_doc.norm(str(f.get("sujet", ""))), qwen_doc.norm(str(f.get("texte", "")))


def phrases(f):
    """La phrase du fait, puis la même sans le produit écrit devant (« Claude Code : … ») ; rien si elle est trop courte ou trop vague pour se comprendre sans son sujet."""
    t = " ".join(str(f.get("texte", "")).split()).rstrip(".")
    nue = re.sub(r"^(?:(?!\. )[^:]){2,40} : ", "", t)  # « llama.cpp : … » aussi
    return [] if len(re.findall(r"[^\W\d_]{2,}", nue)) < 6 or qwen_doc.VAGUE.match(nue) else [t, nue]


class DejaDit:
    """Une page relue sous un autre sujet redonne la même phrase : mot_pour_mot, qui compare aussi le sujet, la laissait passer."""
    def __init__(self, faits):
        self.entieres, self.nues = {}, {}
        for f in faits:
            self.ajouter(f)

    @staticmethod
    def lieu(f):
        s = f.get("source") or {}
        return C.lieu(str(f.get("preuve") or s.get("url") or s.get("doc") or ""))

    def ajouter(self, f):
        if f.get("statut") == "verifie" and not f.get("remplace_par") and (p := phrases(f)):
            for d, t in ((self.entieres, p[0]), (self.nues, p[1])):
                d.setdefault(t, {}).setdefault(self.lieu(f), f.get("id", "même lot"))

    def chercher(self, f):
        """Deux produits différents devant la même phrase ne sont pas un doublon. Sans produit, « le port par défaut est 8000 » peut être vrai de deux logiciels :
        le site doit être le même, s'il est connu (un fait tiré d'une vidéo n'en a pas encore)."""
        if not (p := phrases(f)):
            return ""
        lieu = self.lieu(f)
        for d, t, partout in ((self.entieres, p[0], p[0] != p[1]), (self.nues, p[0], False), (self.entieres, p[1], False)):
            if vus := d.get(t):
                if i := vus.get(lieu) or (next(iter(vus.values())) if partout or not lieu else ""):
                    return i
        return ""


def theme_propre(t):
    t = str(t or "").split("|")[0].strip().lower()
    return t if re.fullmatch(r"[a-z0-9-]+", t) else "divers"


def passage(texte, fait, fenetre=FENETRE):
    """Le morceau de page où les mots du fait reviennent le plus."""
    mots = {m for m in re.findall(r"[a-z0-9/._-]{4,}", (fait.get("sujet", "") + " " + fait.get("texte", "")).lower())}
    if len(texte) <= fenetre:
        return texte
    morceaux = [texte[i:i + fenetre] for i in range(0, len(texte), fenetre // 2)]
    return max(morceaux, key=lambda m: sum(m.lower().count(x) for x in mots))


def mots_video(t):
    """Les mots d'un texte lu à l'écran, plus les réglages et les nombres entiers : « top_p », « 0,95 », « --no-enable-x »."""
    sortie = []
    for m in re.findall(r"\d+(?:[.,]\d+)+|[^\W_]+(?:[_-][^\W_]+)+|[^\W_]{3,}|\d+", t.lower()):
        sortie.append(m.replace(",", "."))
        if "_" in m or "-" in m:
            sortie += [x for x in re.split("[_-]", m) if len(x) > 2]
    return sortie


def secondes(minutage):
    m = re.match(r"(?:(\d+):)?(\d+):(\d\d)\b", str(minutage or "").strip())
    return int(m[1] or 0) * 3600 + int(m[2]) * 60 + int(m[3]) if m else None


def bouts_video(texte):
    """L'analyse en petits bouts qui se suivent : (minutage, marque, bout). Une ligne trop longue (écran chargé) est coupée aux « | », puis aux espaces ;
    la suite d'un texte du second lecteur porte sa marque, sinon elle passerait pour sûre."""
    for ligne in texte.splitlines(keepends=True):
        t = secondes(ligne[2:]) if ligne.startswith("- ") else None
        if len(ligne) <= MORCEAU_VIDEO:
            yield t, "", ligne
            continue
        for case in re.findall(r".+?(?: \| |\Z)", ligne, re.S):
            marque = "[lecteur 2] " if "[lecteur 2]" in case else ""
            for i, bout in enumerate(re.findall(rf".{{1,{MORCEAU_VIDEO - 1}}}(?:\s|\Z)|.{{1,{MORCEAU_VIDEO}}}", case, re.S)):
                yield t, marque if i else "", bout


@functools.lru_cache(maxsize=2)
def _morceaux_video(texte):
    """Les bouts, les morceaux (premier bout, dernier bout, première et dernière seconde) et leurs mots comptés : la même analyse sert à tous les faits de la vidéo."""
    bouts, morceaux, debut = list(bouts_video(texte)), [], 0
    while debut < len(bouts):
        fin, taille = debut + 1, len(bouts[debut][2])
        while fin < len(bouts) and taille + len(bouts[fin][2]) <= MORCEAU_VIDEO:
            taille += len(bouts[fin][2])
            fin += 1
        temps = [t for t, _, _ in bouts[debut:fin] if t is not None]
        morceaux.append((debut, fin, min(temps, default=None), max(temps, default=None)))
        if fin == len(bouts):
            break
        debut = max(debut + 1, fin - 1)  # le dernier bout est répété quand le morceau en a plusieurs
    comptes = [Counter(mots_video("".join(b[2] for b in bouts[d:f]))) for d, f, _, _ in morceaux]
    return bouts, morceaux, comptes, Counter(m for c in comptes for m in c), sum(c.total() for c in comptes) / max(1, len(comptes)) or 1


def passage_video(texte, fait):
    """Les morceaux de l'analyse les plus proches du fait par les mots (un mot rare compte plus, BM25), la moitié près de son minutage."""
    if len(texte) <= MORCEAU_VIDEO * GARDES_VIDEO:
        return texte
    bouts, morceaux, comptes, avec, moyenne = _morceaux_video(texte)
    poids = {m: math.log(1 + (len(comptes) - avec[m] + 0.5) / (avec[m] + 0.5))
             for m in sorted(set(mots_video(f"{fait.get('sujet', '')} {fait.get('texte', '')}"))) if m in avec}
    notes = [sum(p * c[m] * 2.2 / (c[m] + 1.2 * (0.25 + 0.75 * c.total() / moyenne)) for m, p in poids.items() if m in c) for c in comptes]
    ordre = sorted(range(len(notes)), key=lambda i: -notes[i])
    t = secondes(fait.get("minutage"))
    garde = [i for i in ordre if t is not None and morceaux[i][2] is not None
             and morceaux[i][2] - ECART_VIDEO <= t <= morceaux[i][3] + ECART_VIDEO][:PROCHES_VIDEO]
    garde += [i for i in ordre if i not in garde][:GARDES_VIDEO - len(garde)]
    sortie, dernier = "", None
    for b in sorted({b for i in garde for b in range(*morceaux[i][:2])}):  # deux morceaux voisins sont recollés : la phrase recopiée par l'IA doit s'y retrouver
        if b - 1 != dernier:
            sortie += "\n[…]\n" * bool(sortie) + bouts[b][1]
        sortie += bouts[b][2]
        dernier = b
    return sortie


_empreintes_page = functools.lru_cache(maxsize=64)(lambda url, morceaux: sens.empreintes_gardees(url, list(morceaux)))
_verrous_pages = defaultdict(threading.Lock)


def empreintes_page(url, morceaux):
    """La même page sert souvent à plusieurs faits : lue en entier, mais une seule fois, même si deux faits la demandent ensemble."""
    with _verrous_pages[hash(morceaux)]:
        return _empreintes_page(url, morceaux)


def tri_mots(morceaux, fait, n):
    """Rangs des n morceaux qui partagent le plus de mots avec le fait, dans l'ordre de la page ; un mot rare compte plus (BM25)."""
    def mots(t):
        return re.findall(r"[^\W_]{3,}|\d+", t.lower())
    comptes = [Counter(mots(m)) for m in morceaux]
    moyenne = sum(c.total() for c in comptes) / len(comptes) or 1
    notes = [0.0] * len(comptes)
    for mot in sorted(set(mots(fait.get("sujet", "") + " " + fait.get("texte", "")))):
        avec = sum(mot in c for c in comptes)
        poids = math.log(1 + (len(comptes) - avec + 0.5) / (avec + 0.5))
        for i, c in enumerate(comptes):
            notes[i] += poids * c[mot] * 2.2 / (c[mot] + 1.2 * (0.25 + 0.75 * c.total() / moyenne))
    return sorted(sorted(range(len(notes)), key=lambda i: -notes[i])[:n])


def recoller(texte, debuts):
    """Les morceaux dans l'ordre de la page, voisins recollés."""
    extrait, fin = "", None
    for d in sorted(debuts):
        extrait += texte[fin:d + MORCEAU_SENS] if fin and d <= fin else "\n[…]\n" * bool(extrait) + texte[d:d + MORCEAU_SENS]
        fin = d + MORCEAU_SENS
    return extrait


def passages_mots(texte, fait):
    """« ChatGPT seul » sans carte graphique : les morceaux triés par les mots. Le modèle de sens au processeur mettait 41 s par page (4 cœurs, 27/12/2026).
    Bonne phrase gardée sur 277 vraies pages : 242 avec 4 passages choisis par le sens ; par les mots, 248 avec 8, 256 avec 12, 267 avec 24, mais une fois et demie plus de texte, donc de quota."""
    debuts = range(0, max(1, len(texte) - (MORCEAU_SENS - PAS_SENS)), PAS_SENS)
    return recoller(texte, (debuts[i] for i in tri_mots([texte[d:d + MORCEAU_SENS] for d in debuts], fait, MORCEAUX_CHATGPT)))


@mesures.chrono("choix des passages")
def passage_sens(texte, fait):
    """Les 8 morceaux de 1200 caractères (4 au processeur) les plus proches du fait par le sens, dans l'ordre de la page, voisins recollés ; sans le modèle de sens, par les mots."""
    if len(texte) <= FENETRE:
        return texte
    url = sens.serveur()
    if not url:
        return passages_mots(texte, fait) if qwen_tri.astra_texte.choisi() else passage(texte, fait)
    try:
        debuts = range(0, max(1, len(texte) - (MORCEAU_SENS - PAS_SENS)), PAS_SENS)
        morceaux = [texte[i:i + MORCEAU_SENS] for i in debuts]
        if sens._etat["processeur"] and len(morceaux) > MORCEAUX_CPU:  # sur la carte graphique, toute la page est lue : trié par les mots, un fait français ratait sa phrase dans une page anglaise (20/12/2026)
            debuts = [debuts[i] for i in tri_mots(morceaux, fait, MORCEAUX_CPU)]
            morceaux = [texte[i:i + MORCEAU_SENS] for i in debuts]
        q, v = sens.empreintes(url, [CONSIGNE_PASSAGE + fait.get("sujet", "") + " : " + fait.get("texte", "")])[0], empreintes_page(url, tuple(morceaux))
        return recoller(texte, (debuts[i] for i in sorted(range(len(v)), key=lambda i: -sens.proche(q, v[i]))[:GARDES_CPU if sens._etat["processeur"] else GARDES_SENS]))
    except (OSError, ValueError, KeyError):
        return passage(texte, fait)


def nom_ia(serveur):
    return "ChatGPT" if serveur == qwen_tri.astra_texte.URL else "Qwen"


def mot_remplace(fait, extrait):
    """« mot de la page → mot du fait » si le fait recopie une phrase de la page à un ou deux mots près, sinon "". Sans IA."""
    a, b = (re.findall(r"[^\W_]+", t.lower()) for t in (fait, extrait))
    blocs = [x for x in difflib.SequenceMatcher(None, b, a, autojunk=False).get_matching_blocks() if x.size >= 3]
    for x, y in itertools.pairwise(blocs):
        page, dit = b[x.a + x.size:y.a], a[x.b + x.size:y.b]
        if 1 <= len(page) <= 2 and 1 <= len(dit) <= 2 and x.size + y.size >= 8:
            return f"{' '.join(page)} → {' '.join(dit)}"
    return ""


def contredire(serveur, texte, url, extrait, sujet=""):
    """Avis du contradicteur : « tout », « partie » ou « non » ; "" si sa réponse est illisible."""
    try:
        return json.loads(qwen_tri.brut(serveur, f"FAIT{f' ({sujet})' if sujet else ''} : {texte}\n\nPAGE {url} :\n{extrait}", CONTREDIRE, CONTREDIRE_FORME))["verdict"]
    except (ValueError, KeyError, TypeError):
        return ""


def tout_prouve(serveur, texte, url, extrait, sujet):
    """Le contradicteur trouve-t-il tout le fait dans l'extrait ? Réponse illisible : non."""
    return contredire(serveur, texte, url, extrait, sujet) == "tout"


def lire_fait(serveur, texte, url, extrait, sujet=""):
    """(statut, citation, raison) : le jugement, puis le relecteur s'il est installé, sinon une seconde lecture courte, si l'IA locale dit « confirme ».
    Relecteur contre : un contradicteur relit tout l'extrait et peut garder la preuve. Pas pour ChatGPT : aucune erreur de ce genre mesurée."""
    statut, citation, raison = juger(qwen_tri.brut(serveur, f"Fait : {texte}\n\nExtrait de {url} :\n{extrait}", CONSIGNE, JUGEMENT), extrait, texte)
    if statut != "verifie" or serveur == qwen_tri.astra_texte.URL:
        return statut, citation, raison
    if (n := relecteur.note(citation, texte)) is not None:
        # preuves relues à la main (24/12/2026) : le relecteur refusait à tort 50 bonnes preuves ; le contradicteur (Qwen3.5-9B) en garde 12, et 1 mauvaise sur 22 ; pas mesuré avec le petit modèle : pas utilisé
        return (statut, citation, raison) if n >= relecteur.SEUIL or serveur not in qwen_tri.LEGERS and tout_prouve(serveur, texte, url, extrait, sujet) else ("non_verifie", "", "Relecteur : la phrase de la page ne prouve pas tout le fait")
    i = extrait.find(citation)
    autour = extrait[max(0, i - 350):i + len(citation) + 350] if i >= 0 else citation
    try:
        d = json.loads(qwen_tri.brut(serveur, f"FAIT : {texte}\n\nPAGE :\n{autour}", CONSIGNE_RELIRE, RELIRE_FORME))
        if d["oppose"] is False:
            return statut, citation, raison
        return "non_verifie", "", f"Seconde lecture : le fait dit « {d['fait_dit']} », la page « {d['page_dit']} »"[:300]
    except (ValueError, KeyError, TypeError):
        return "non_verifie", "", "seconde lecture illisible"


def autre_chose(serveur, sortie, url, page, citation):
    """« ce dont parle la page, au lieu de ce dont parle le fait » si la page acceptée parle d'autre chose, sinon ""."""
    # shortcut: rien sans l'analyse de la vidéo (base commune, document) ni avec ChatGPT, pas mesurés ; à mesurer avant d'élargir
    video = (sortie.get("source") or {}).get("video")
    if not video or serveur == qwen_tri.astra_texte.URL:
        return ""
    try:
        p = C.analyses() / f"{video}.md"
        with _VERROU_ANALYSE:
            texte = _lire_analyse(p, p.stat().st_mtime_ns)
        if not texte.strip():
            return ""
        origine = f"{texte[max(0, texte.find('## ')):][:900]}\n[…]\n{passage(texte, sortie, 1500)}"
    except OSError:
        return ""
    i = max(0, page.find(citation[:60]))
    try:
        d = json.loads(qwen_tri.brut(serveur, f"FAIT ({sortie.get('theme', '')}) : {sortie['sujet']} : {sortie['texte']}\n\nORIGINE :\n{origine}\n\n"
                                     f"PAGE {url} :\n{page[:600]}\n[…]\n{page[max(0, i - 400):i + len(citation) + 300]}", MEME_CONSIGNE, MEME_FORME))
        noms = [re.sub(r"\(.*", "", d[k]).strip().lower() for k in ("origine", "page")]
        # la transcription écrit mal les noms : « Whisper Flow » pour « Wispr Flow » ; mais « Windows 10 » n'est pas « Windows 11 »
        if d["meme"] is True or re.findall(r"\d+", noms[0]) == re.findall(r"\d+", noms[1]) and difflib.SequenceMatcher(None, *noms).ratio() >= 0.85:
            return ""
        return f"{d['page']}, au lieu de {d['origine']}"
    except (ValueError, KeyError, TypeError, AttributeError):
        return "réponse illisible"


def autre_forme(element, extrait):
    """L'élément que l'IA dit absent est dans la page, à la majuscule ou à « slash » près. Pas au pluriel : HTTPS n'est pas HTTP. Écrit tel quel dans la page : non, l'IA l'a vu et parle peut-être d'un homonyme."""
    if len(re.findall(r"[^\W\d_]", element)) < 3 or " ".join(element.split()) in " ".join(extrait.split()):
        return False
    a, b = (re.sub(r"\bslash ", "/", qwen_doc.norm(t)) for t in (element, extrait))
    return re.search(rf"(?<!\w){re.escape(a)}(?!\w)", b) is not None


def juger(reponse, extrait, fait=""):
    """(statut, citation, raison) à partir de la réponse JSON de Qwen ; la citation doit être dans l'extrait.
    « confirme » refusé si Qwen marque un élément absent, ou si un chiffre du fait manque dans la page."""
    try:
        d = json.loads(reponse)
    except ValueError:
        return "non_verifie", "", "réponse de Qwen illisible"
    verdict, citation = str(d.get("verdict", "")), str(d.get("citation") or "")
    elements = d.get("elements")
    absents = [str(e.get("element") or "") for e in (elements if isinstance(elements, list) else []) if isinstance(e, dict) and e.get("present") is False]
    manquants = [e for e in absents if not autre_forme(e, extrait)]
    # « partiel » seulement parce qu'un nom est écrit autrement (« /COMPACT ») : les contrôles suivants décident
    if (verdict == "confirme" or verdict == "partiel" and absents and not manquants) and (exacte := qwen_doc.retrouver(citation, extrait, fait)):
        chiffres = sorted(qwen_tri.chiffres(fait) - qwen_tri.chiffres(extrait) | qwen_tri.pourcents(fait) - qwen_tri.pourcents(extrait))
        if manquants or chiffres:
            return "non_verifie", "", f"Partiel : élément absent de la page : {(manquants + chiffres)[:3]}"[:200]
        if mot := mot_remplace(fait, extrait):
            return "non_verifie", "", f"Un mot diffère de la page : {mot}"[:200]
        return "verifie", exacte, str(d.get("raison", ""))[:200]
    # Qwen dit parfois « contredit » à tort -> jamais « faux » d'office ;
    # une contradiction ne devient « conflit » que face à une source fiable (voir conclure)
    if verdict == "contredit" and qwen_doc.citation_ok(citation, extrait):
        return "contredit", qwen_doc.passage_exact(citation, extrait), str(d.get("raison", ""))[:180]
    return "non_verifie", "", str(d.get("raison", ""))[:200]


_VERROU_ANALYSE = threading.Lock()


@functools.lru_cache(maxsize=1)
def _lire_analyse(p, modification):
    return p.read_text(encoding="utf-8", errors="replace")


def dans_la_video(serveur, f, video):
    """La vidéo dit-elle vraiment ce fait ? Renvoie (statut, note) pour l'écarter sans recherche web, ("lecteur2", "") si la seule
    preuve est un texte « [lecteur 2] » ou si un chiffre d'un fait pas écarté manque dans l'extrait (recherche web obligatoire), ou None
    (présent, analyse introuvable, réponse illisible : on continue). « non_verifie » dans les deux cas : jamais « faux » d'office."""
    p = C.analyses() / f"{video}.md"
    try:
        with _VERROU_ANALYSE:
            texte = _lire_analyse(p, p.stat().st_mtime_ns)
    except OSError:
        return None
    extrait = passage_video(texte, f)
    try:
        d = json.loads(qwen_tri.brut(serveur, f"Fait : {f.get('texte', '')}\n\nExtrait de l'analyse de la vidéo :\n{extrait}",
                                     DANS_VIDEO_CONSIGNE))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    verdict, raison = str(d.get("verdict", "")), str(d.get("raison", ""))[:150]
    if verdict == "absent":
        return "non_verifie", f"Absent de la vidéo : écarté sans recherche web. {raison}"
    sur, citation = qwen_tri.sans_lecteur2(extrait), qwen_doc.norm(str(d.get("citation") or ""))
    if verdict == "dit" and citation and citation in qwen_doc.norm(extrait) and citation not in qwen_doc.norm(sur):
        return "lecteur2", ""
    if verdict == "deforme" and qwen_doc.citation_ok(d.get("citation"), sur):  # jamais écarté sur un mot mal lu
        return "non_verifie", f"Le fait déforme la vidéo : écarté sans recherche web. {raison} Vidéo : « {str(d['citation'])[:200]} »"
    vus = qwen_tri.chiffres(re.sub(r"(?m)^- (?:\d+:)?\d+:\d\d ", "- ", sur))  # sans les heures des lignes
    if qwen_tri.chiffres(f.get("texte", "")) - vus:  # l'IA laissait passer 77 chiffres changés sur 120 (23/12/2026) : jamais « montré » sans recherche web
        return "lecteur2", ""
    return None


def a_verifier(serveur, f):
    """Les tutos montrés en vidéo (construction, décor) ne se vérifient pas sur le web."""
    try:
        return json.loads(qwen_tri.brut(serveur, f"Fait : {f.get('texte', '')} (sujet : {f.get('sujet', '')})",
                                        A_VERIFIER_CONSIGNE)).get("verifier") is not False
    except (OSError, ValueError, AttributeError):
        return True  # dans le doute, on vérifie


def moteur_tombe(e):
    """Vrai si l'IA ne répond plus, ou répond « en panne » (5xx) : l'erreur doit remonter, le lot reprendra à ce fait. Une réponse trop lente ou refusée (4xx) ne concerne que ce fait."""
    if isinstance(e, urllib.error.HTTPError):
        return e.code >= 500
    return isinstance(e, OSError) and not isinstance(e, TimeoutError) and not isinstance(getattr(e, "reason", None), TimeoutError)


def utile(serveur, notion, pourquoi, but, consigne=BUT_CONSIGNE, forme=None):
    """Une notion ou un fait n'est gardé que si Qwen le juge utile au but."""
    try:
        return json.loads(qwen_tri.brut(serveur, f"But : {but}\nNotion : {notion} ({pourquoi})", consigne, forme)).get("utile") is True
    except (OSError, ValueError, AttributeError) as e:
        if moteur_tombe(e):  # sinon tous les faits suivants partaient « hors but »
            raise
        return False


def notion_utile(serveur, notion, pourquoi, but):
    return utile(serveur, notion, pourquoi, but, NOTION_CONSIGNE, NOTION_FORME)


def montre(sortie, url_video):
    sortie.update(statut="montre", preuve=url_video or "",
                  note="Montré en vidéo : à essayer, pas de preuve web nécessaire (tri par Qwen).")
    return sortie


def opposants(confs, contres):
    """(confirmation, contradiction) qui mettent un fait « En conflit », ou None."""
    pour = min((c for c in confs if c[1] in ("officielle", "reconnue")), key=lambda c: RANG[c[1]], default=None)
    contre = next((c for c in contres if RANG[c[1]] <= RANG[pour[1]]), None) if pour else None
    return (pour, contre) if contre else None


def conclure(sortie, confs, raisons=(), contres=()):
    """« Vérifié » = une source officielle, ou deux sources reconnues de sites différents ;
    une autre confirmation seule = « Probable » ; aucune = « Non vérifié ».
    Si une source officielle ou reconnue confirme et qu'une source de niveau égal ou supérieur contredit
    (contres : (url, niveau, note)) -> « En conflit », avec les deux liens."""
    off = [c for c in confs if c[1] == "officielle"]
    rec = {C.site(c[0]): c for c in confs if c[1] == "reconnue"}
    if duel := opposants(confs, contres):
        pour, contre = duel
        sortie.update(statut="conflit", preuve=pour[0], note=(f"En conflit. Confirme [{pour[1]}] {pour[0]} : {pour[2]} ; "
                                                              f"contredit [{contre[1]}] {contre[0]} : {contre[2]}")[:600])
        return sortie
    if off or len(rec) >= 2:
        garde = off[:1] or list(rec.values())[:2]
        sortie.update(statut="verifie", preuve=garde[0][0], note=" ; ".join(f"[{c[1]}] {c[0]} : {c[2]}" for c in garde)[:600])
    elif confs:
        sortie.update(statut="probable", preuve=confs[0][0],
                      note=("Une seule source, pas officielle : " + " ; ".join(f"[{c[1]}] {c[0]} : {c[2]}" for c in confs))[:600])
    else:
        sortie.update(statut="non_verifie", preuve="", note=("Aucune page ne le confirme. " + " ; ".join(raisons))[:400])
    return sortie


SECOND_AVIS = """Tu es le CONTRADICTEUR d'une base de connaissances. Un fait est « en conflit » : une page le confirme, une autre semble le contredire.
1. Cherche d'abord ce qui prouverait que le fait est FAUX dans l'extrait de la page qui contredit.
2. Contrôle ensuite que cet extrait parle EXACTEMENT de la même chose que le fait : même logiciel, même commande, même version,
   même réglage, même plateforme. Un autre sujet, un autre plugin ou une simple précision en plus N'EST PAS une contradiction.
3. Écris ton raisonnement AVANT de conclure, puis un verdict qui en découle. La question n'est pas « la contradiction est-elle
   gênante ? » mais « le fait, tel qu'il est écrit, est-il faux d'après cet extrait ? » :
   "fait_faux" si un mot, un chiffre, un nom, une touche ou une version du fait est faux ou dépassé d'après l'extrait ;
   "fait_tient" si l'extrait parle d'autre chose ou est compatible avec le fait ;
   "doute" si l'extrait ne permet pas de trancher.
Réponds en JSON, en français, dans cet ordre : fait_dit, page_dit, meme_sujet, raisonnement (2 à 4 phrases), verdict."""
_T = {"type": "string"}
# L'ordre est imposé par la grammaire : le verdict ne peut être écrit qu'après le raisonnement (essai : 5 vraies contradictions
# reconnues sur 6, contre 0 quand le verdict venait avant).
SECOND_FORME = {"type": "json_schema", "json_schema": {"name": "avis", "strict": True, "schema": {
    "type": "object", "additionalProperties": False, "required": ["fait_dit", "page_dit", "meme_sujet", "raisonnement", "verdict"],
    "properties": {"fait_dit": _T, "page_dit": _T, "meme_sujet": {"type": "boolean"}, "raisonnement": _T,
                   "verdict": {"enum": ["fait_faux", "fait_tient", "doute"]}}}}}


def fausse_alerte(serveur, sortie, pour, contre):
    """Second avis : vrai si QUATRE lectures sur quatre (à 2, 1 vraie contradiction sur 6 était effacée) disent que le fait tient malgré cette contradiction.
    Doute, désaccord, panne ou page vide : faux, le conflit reste. Ne déclare jamais un fait faux."""
    if not contre[3].strip():
        return False
    q = (f"FAIT : {sortie['sujet']} : {sortie['texte']}\n\nPAGE QUI CONFIRME : [{pour[1]}] {pour[0]} : {pour[2]}\n\n"
         f"PAGE QUI SEMBLE CONTREDIRE : [{contre[1]}] {contre[0]} : {contre[2]}\n\nEXTRAIT DE CETTE PAGE :\n{contre[3]}")
    try:
        return all(json.loads(qwen_tri.brut(serveur, q, SECOND_AVIS, SECOND_FORME)).get("verdict") == "fait_tient" for _ in range(4))
    except (OSError, ValueError, AttributeError):
        return False


def trancher(serveur, sortie, confs, raisons, contres, retenues=None):
    """conclure(), après un second avis sur chaque contradiction qui mettrait le fait « En conflit ».
    retenues (liste, facultatif) : reçoit la contradiction qui reste après les seconds avis, celle qui met vraiment le fait en conflit (url, niveau, note, extrait)."""
    levees = []
    while (duel := opposants(confs, contres)) and fausse_alerte(serveur, sortie, *duel):
        contres = [c for c in contres if c is not duel[1]]
        levees.append(duel[1][0])
    if retenues is not None and (duel := opposants(confs, contres)):
        retenues.append(duel[1])
    conclure(sortie, confs, raisons, contres)
    if levees:
        sortie["note"] = f"Second avis : fausse alerte de {', '.join(levees)} ; {sortie['note']}"[:600]
    return sortie


def chercher_preuves(serveur, sortie, f, confs, pages=None, maxi_pages=3, sauf=frozenset(), lectures=None, contre_out=None, garder=None, contres=None):
    """Recherche web écrite ; pages officielles lues d'abord, maxi_pages au plus ; arrêt dès que « Vérifié » est acquis.
    pages : liste d'URL déjà trouvées (recherche poussée) ; sinon une recherche simple.
    sauf : sites à ne pas lire.
    contre_out (liste, facultatif) : reçoit la page qui contredit vraiment le fait (voir trancher).
    contres (liste, facultatif) : contradictions déjà lues lors d'un passage précédent ; celles de ce passage y sont ajoutées, aucune n'est oubliée.
    garder (facultatif) : garder(url) dit si la page peut servir ; les autres sont écartées AVANT d'être lues, sur une recherche plus large."""
    if pages is None:
        requete = f"{sortie['sujet']} {sortie['texte'][:200]}"
        try:
            pages = [r["url"] for r in C.recherche_web(requete, maxi=20 if garder else 5, exclure=qwen_doc.VIDEO_SITES)
                     if r.get("url", "").startswith("http") and (not garder or garder(r["url"]))]
        except (OSError, ValueError, KeyError, IndexError) as e:
            sortie["note"] = f"{SANS_WEB} : {e}"
            return sortie
    contres = [] if contres is None else contres
    raisons, vus, lues = [], {C.source(c[0], f) for c in confs} | sauf, {c[0] for c in contres}
    pages = sorted((u for u in pages if C.source(u, f) not in vus and u not in lues), key=lambda u: RANG[C.niveau(u, f)])[:maxi_pages]  # tri stable
    for i, url in enumerate(pages):
        # déjà une confirmation : une page ni officielle ni reconnue ne change plus le statut, dans aucun sens (voir conclure) ; les suivantes non plus (triées).
        # 83 % des lectures de la recherche poussée le 20/12/2026. La base commune (contre_out) garde toutes ses preuves.
        if confs and contre_out is None and C.niveau(url, f) == "autre":
            break
        try:
            page, lue = qwen_doc.lire_page(url, lectures)
            extrait = passage_sens(page, f)
        except (OSError, ValueError) as e:
            raisons.append(f"{url} illisible ({type(e).__name__})")
            continue
        url = lue
        if url != pages[i] and C.source(url, f) in sauf | {C.source(c[0], f) for c in confs}:
            continue  # renvoie vers un site déjà compté ou écarté
        if garder and not garder(url):
            continue  # renvoie vers une page qui ne peut pas servir
        try:
            statut, citation, raison = lire_fait(serveur, sortie["texte"], url, extrait, sortie["sujet"])
            absents = statut == "verifie" and qwen_tri.noms_absents(sortie["texte"], page, url)
            autre = statut == "verifie" and not absents and contre_out is None and autre_chose(serveur, sortie, url, page, citation)
        except OSError as e:  # trop lent ou refusé sur cette page : la suivante ; un moteur arrêté remonte toujours
            if moteur_tombe(e):
                raise
            raisons.append(f"{url} : lecture trop longue ou refusée")
            continue
        if absents:
            raisons.append(f"{url} : Partiel : nom absent de la page : {absents[:3]}"[:300])
            continue
        if autre:
            raisons.append(f"{url} parle d'autre chose : {autre}"[:300])
            continue
        if statut == "verifie":
            confs.append((url, C.niveau(url, f), f"{nom_ia(serveur)} : {raison} Citation : « {citation[:300]} »"))
            # on s'arrête dès « Vérifié », sauf si la page suivante est de niveau égal ou supérieur (elle pourrait contredire)
            if conclure(dict(sortie), confs)["statut"] == "verifie" and (
                    i + 1 == len(pages) or RANG[C.niveau(pages[i + 1], f)] > min(RANG[c[1]] for c in confs)):
                break
            continue
        if statut == "contredit":  # « conflit » seulement si une source fiable confirme (voir conclure)
            contres.append((url, C.niveau(url, f), f"{raison} Citation : « {citation[:200]} »", extrait))
            raisons.append(f"{url} : {nom_ia(serveur)} pense que la page contredit : {raison} Citation : « {citation[:200]} »")
            continue
        raisons.append(f"{url} : {raison or 'rien sur ce fait'}")
    if not confs and not contres and serveur and ecran_decrit(serveur, f):  # après la recherche : 14 faits confirmés sur 110 auraient perdu leur preuve
        return montre(sortie, sortie["source"]["url"])
    return trancher(serveur, sortie, confs, raisons, contres, contre_out)


def verifier_fait(serveur, f, video, url_video):
    if C.prive(f):
        raise ValueError("Un document privé ne passe pas par la vérification web.")
    sortie = {"theme": theme_propre(f.get("theme")), "sujet": str(f.get("sujet", ""))[:120],
              "texte": str(f.get("texte", "")), "type": C.type_propre(f.get("type")),
              "source": {"video": video, "url": url_video, "minutage": str(f.get("minutage", ""))},
              "statut": "non_verifie", "preuve": "", "note": ""}
    if f.get("original"):
        sortie["original"] = str(f["original"])  # le texte anglais, gardé à côté de sa traduction
    if f.get("astra") in ("dit", "montre", "les_deux"):
        sortie["source"]["astra"] = f["astra"]  # comment Astra l'a eu ; « montre » : la transcription ne peut pas le confirmer
    if sortie["type"] in ("avis", "pub"):
        sortie["note"] = "Avis ou pub : jamais vérifié."
        return sortie
    # fait d'Astra (vidéo non fiable) : jamais la branche citation/document, seulement la transcription indépendante ou la recherche web
    doc = "" if "astra" in f else str((f.get("source") or {}).get("doc", ""))
    confs = []
    if doc.startswith("http"):
        sortie["source"]["url"] = doc
        if f.get("citation"):  # déjà retrouvée dans la page par qwen_doc ; retirée si un chiffre du fait n'y est pas
            confs.append((doc, C.niveau(doc, f), f"Citation de la page : « {f['citation'][:300]} »"))
            if confs[0][1] == "officielle":
                return conclure(sortie, confs)
    elif serveur and f.get("astra") != "montre":  # seulement montré à l'écran selon Astra : jamais « présent » d'office, toujours cherché sur le web
        ecart = dans_la_video(serveur, f, video)  # absent ou déformé : pas de recherche web
        # « les_deux » : une partie n'est qu'à l'écran, la transcription ne peut pas la démentir (38 refus sur 130 relevés le 20/12) : cherché sur le web
        if ecart and ecart[0] != "lecteur2" and f.get("astra") != "les_deux":
            sortie.update(statut=ecart[0], note=ecart[1])
            return sortie
        if not ecart and not f.get("lecteur2") and not a_verifier(serveur, f):  # texte mal lu possible : toujours cherché sur le web
            return montre(sortie, url_video)
    return chercher_preuves(serveur, sortie, f, confs)


# Écran décrit (« un panneau à gauche liste les fichiers ») : si aucune page web ne le confirme ni ne le contredit, la vidéo le montre.
# Une commande, une adresse, un nom de fichier, une version ou un prix se vérifie toujours : une erreur coûterait.
PRECIS = re.compile(r"https?://|(?<![\w/])/[a-z][\w:-]+|(?<![\w-])--?[a-z][\w-]+|[`$€%]|\b[\w-]+\.(?:json|ya?ml|md|py|js|toml|properties|com|fr|app|io|dev|jar|exe|env|gguf)\b|\bv?\d+\.\d+"
                    r"|\b(?:npm|npx|pip|git|docker|curl|brew|winget|ollama)\s+\w|\b(?:gratuit|payant|open source|github|compatible|version|licence|abonnement|prix|quota)", re.I)


def ecran_decrit(serveur, f):
    """Vrai si le fait décrit seulement ce qu'Astra a vu à l'écran : rien de précis à recopier, et l'IA juge qu'il ne se vérifie pas sur le web."""
    return f.get("astra") in ("montre", "les_deux") and not f.get("lecteur2") and not PRECIS.search(f"{f.get('sujet', '')} {f.get('texte', '')}") and not a_verifier(serveur, f)


# Doublons écartés AVANT la recherche web : le voisin le plus proche par le sens propose, Qwen tranche, et un fait dont les
# chiffres ou les commandes diffèrent n'est jamais un doublon (essai sur 60 paires réelles : 15 doublons annoncés, 15 vrais).
SEUIL_DOUBLON, SEUIL_VERSION = 0.85, 0.8
CONSIGNE_DOUBLON = """On te donne un fait NOUVEAU et un fait DÉJÀ dans la base de connaissances.
"doublon" : le nouveau dit exactement la même chose (même affirmation, mêmes noms, mêmes valeurs), même avec
d'autres mots ou dans une autre langue ;
"complement" : même sujet, mais le nouveau ajoute une précision utile (une valeur, une condition, une étape, un nom) ;
"different" : autre chose (autre commande, autre touche, autre valeur, autre outil, autre affirmation).
En cas de doute : "different".
Réponds en JSON seulement : {"verdict": "doublon|complement|different", "raison": "courte, en français"}"""


def marques(t):
    """Chiffres et commandes : s'ils diffèrent, ce n'est jamais un doublon."""
    t = str(t).lower()
    return (qwen_tri.chiffres(t)
            | set(re.findall(r"(?<![\w/])/[a-z][\w:-]*", t)) | set(re.findall(r"(?<!\w)--?[a-z][\w-]+", t)))


def est_doublon(serveur, nouveau, ancien):
    if marques(nouveau) != marques(ancien):
        return False
    try:
        return json.loads(qwen_tri.brut(serveur, f"NOUVEAU : {nouveau}\n\nDÉJÀ DANS LA BASE : {ancien}", CONSIGNE_DOUBLON)).get("verdict") == "doublon"
    except (OSError, ValueError, AttributeError):
        return False


def doublon_par_le_sens(serveur, f, index):
    """Identifiant du fait de la base qui dit déjà la même chose, ou "". Un fait « Vérifié » très proche, avec un autre chiffre ou une autre
    commande, est noté dans f["voisin"] : c'est peut-être l'ancienne version du nouveau."""
    if index is None:
        return ""
    score, voisin = index.voisin(f)
    if voisin and score >= SEUIL_DOUBLON and est_doublon(serveur, f.get("texte", ""), voisin.get("texte", "")):
        return voisin.get("id", "même lot")
    if voisin and score >= SEUIL_VERSION and voisin.get("statut") == "verifie" and voisin.get("id") != "même lot" \
            and str(voisin.get("date") or "") < date.today().isoformat() \
            and marques(f.get("texte", "")) and marques(voisin.get("texte", "")) and marques(f.get("texte", "")) != marques(voisin.get("texte", "")):
        f["voisin"] = voisin["id"]
    return ""


# ---------- recherche poussée des faits « Probable » ----------
SITES_POUSSES = {"minecraft-": ("docs.papermc.io", "minecraft.wiki", "spigotmc.org", "hangar.papermc.io", "modrinth.com", "github.com"),
                 "outils-ia": ("code.claude.com", "docs.claude.com", "docs.anthropic.com", "github.com")}
REQUETES_CONSIGNE = """On te donne un fait technique (en français) à prouver sur le web.
Écris 2 recherches web COURTES en anglais (3 à 8 mots), formulées autrement que le fait : noms exacts de commande,
de réglage, de plugin ou d'outil, comme dans une documentation officielle.
Réponds en JSON seulement : {"requetes": ["...", "..."]}"""


LONG = 160  # un « Non vérifié » long ou avec un nombre n'est pas repoussé : 4 rattrapés sur 374 (1 %), contre 37 sur 442 (8 %) pour les autres (17 au 19/12)
REPOUSSER_JOURS = 30  # un fait « En conflit » ou « Non vérifié » déjà poussé sans conclusion attend un mois avant un nouvel essai


JAMAIS_CHERCHE = "Jamais cherché : classé « avis » par erreur."


def reprendre_faux_avis():
    """Une seule fois : jusqu'à la 0.9.46, un fait dont l'IA avait inventé le type (« commande », « réglage ») était classé « avis », jamais vérifié.
    Le relevé d'origine, gardé dans candidats\\verifies, dit lesquels : ils repartent en recherche poussée. Rien n'est effacé. Rend leur nombre."""
    fait_deja = C.base() / "faux_avis_repris.txt"
    if fait_deja.is_file() or (dossier_lots() / "lot_en_cours").exists():  # un lot commencé avant la mise à jour finit d'abord : ses faits sont repris aussi
        return 0
    faits, touches = C.lire(C.base() / "faits.jsonl"), set()
    for p in (C.base() / "candidats" / "verifies").glob("*.json"):
        try:
            releve = json.loads(p.read_text(encoding="utf-8"))
            touches |= {(str(releve.get("video")), str(f.get("texte"))) for f in releve["faits"] if isinstance(f, dict) and C.type_propre(f.get("type")) == "outil"}
        except (ValueError, KeyError, TypeError, AttributeError):  # un relevé abîmé n'empêche pas les autres ; un fichier occupé (OSError) : tout sera refait au prochain passage
            continue
    repris = [f for f in faits if f.get("type") == "avis" and f.get("statut") == "non_verifie" and str(f.get("note")).startswith("Avis ou pub")
              and (str((f.get("source") or {}).get("video")), str(f.get("texte"))) in touches]
    for f in repris:
        f.update(type="outil", note=JAMAIS_CHERCHE)
    if repris:
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        C.generer()
    C.ecrire_atomique(fait_deja, f"{date.today().isoformat()} : {len(repris)} faits\n")
    return len(repris)


SANS_WEB = "Recherche web impossible"  # début de la note d'un fait dont la recherche n'a pas pu se faire : il repart en recherche poussée
A_RELIRE = "Absent de la vidéo : sera relu avec un meilleur passage."


def reprendre_absents():
    """Une seule fois : jusqu'à la 0.9.54, le passage relu était souvent le mauvais et le fait était écarté comme « absent de la vidéo » (221 retrouvés
    sur 240 le 23/12/2026). Ces faits repartent en recherche poussée, par paquets ; ceux jugés depuis ne reviennent pas. Rien n'est effacé. Rend leur nombre."""
    fait_deja = C.base() / "absents_repris.txt"
    if fait_deja.is_file() or (dossier_lots() / "lot_en_cours").exists():  # comme reprendre_faux_avis
        return 0
    faits, analyses = C.lire(C.base() / "faits.jsonl"), {p.stem for p in C.analyses().glob("*.md")}
    repris = [f for f in faits if f.get("statut") == "non_verifie" and str(f.get("note")).startswith("Absent de la vidéo : écarté")
              and (f.get("source") or {}).get("video") in analyses]
    for f in repris:
        f["note"] = A_RELIRE
    if repris:
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        C.generer()
    C.ecrire_atomique(fait_deja, f"{date.today().isoformat()} : {len(repris)} faits\n")
    return len(repris)


def relire_absent(serveur, f):
    """Vérifie de nouveau, comme un fait neuf. Rend les champs à changer ; « lecteur2 » : jamais « montré » d'office, sa marque d'origine n'est pas dans la base."""
    source = f["source"]
    neuf = verifier_fait(serveur, {**f, "minutage": source.get("minutage", ""), "lecteur2": True, **({"astra": source["astra"]} if "astra" in source else {})},
                         source["video"], source.get("url", ""))
    if neuf["note"].startswith(SANS_WEB):
        return {"approfondi_essai": date.today().isoformat()}
    jour = date.today().isoformat()
    return {**{k: neuf[k] for k in ("statut", "preuve", "note")}, "verifie_le": jour,
            **({"approfondi": f"{jour} : relu"} if neuf["statut"] == "non_verifie" else {}),  # déjà cherché aujourd'hui
            **({"reessayer": True} if neuf["statut"] == "probable" else {})}  # suit son chemin parmi les anciens : compté comme neuf, il redonnerait leur tour sans fin et les vidéos attendraient


def a_repousser(f):
    """« En conflit », ou « Non vérifié » faute de page (pas un avis, une pub ni une erreur de lecture de la vidéo).
    « reessayer » : la personne a demandé une nouvelle recherche, une fois."""
    note = f.get("note", "")
    if note in (JAMAIS_CHERCHE, A_RELIRE) or f.get("reessayer") and f["statut"] in ("probable", "non_verifie", "conflit"):
        return True
    repris = note.startswith(("N'est plus « Vérifié »", SANS_WEB))  # déjà prouvé une fois, ou jamais cherché : quel que soit le texte
    if not (f["statut"] == "conflit" or f["statut"] == "non_verifie" and ("Aucune page" in note or repris)):
        return False
    if f["statut"] == "non_verifie" and not repris and (len(f["texte"]) >= LONG or re.search(r"\d", f["texte"])):
        return False
    try:
        jours = date.today().toordinal() - date.fromisoformat(f.get("approfondi", "")[:10]).toordinal()
    except ValueError:  # jamais poussé, ou ancienne marque sans année (« 14/12 : … ») : assez vieux
        return True
    return jours >= REPOUSSER_JOURS


def apres(f):
    """Long travail de fond : une recherche poussée sur deux, et tout est fini avant la vidéo suivante de la file (travailleur.prochaine_etape)."""
    return f.get("note") == A_RELIRE or bool(f.get("reessayer")) or not C.but_du_theme(f.get("theme", ""))  # sujet que la personne ne suit pas, ou vidéo commune : après les faits de ses sujets


def a_pousser(f):
    if prives.ailleurs(f):  # une autre machine de la personne s'en occupe
        return False
    return f["statut"] == "probable" and not f.get("approfondi") or a_repousser(f)


def tour(f):
    return apres(f), not C.but_du_theme(f["theme"]), f["statut"] != "probable", C.rang(f["theme"])


def a_approfondir(faits=None):
    """Les « Probable » jamais poussés d'abord, puis les « En conflit » et « Non vérifié » à revoir, puis les anciens « absents » à relire."""
    faits = C.lire(C.base() / "faits.jsonl") if faits is None else faits
    return sorted((f for f in faits if a_pousser(f) and f.get("approfondi_essai") != date.today().isoformat() and C.a_prouver(f.get("theme", ""))),
                  key=tour)


def seconde_attend(f):
    return bool(f.get("seconde")) and f["statut"] in ("probable", "non_verifie", "conflit")


def a_seconder(faits):
    """Ceux dont la 2e recherche attend : seulement quand il n'y a plus rien d'autre à faire, même plus de vidéo (travailleur.prochaine_etape)."""
    return sorted((f for f in faits if seconde_attend(f) and not f.get("remplace_par") and not a_pousser(f)
            and not prives.ailleurs(f) and f.get("approfondi_essai") != date.today().isoformat() and C.a_prouver(f.get("theme", ""))), key=tour)


def arretes():
    """Faits qui attendraient pour toujours sans que la personne le sache : leur sujet n'a pas de but (et elle garde ses faits chez elle), ou elle l'a mis en pause."""
    par = Counter(f.get("theme", "") for f in C.lire(C.base() / "faits.jsonl") if not f.get("remplace_par") and (a_pousser(f) or seconde_attend(f) and not prives.ailleurs(f)))
    sans = Counter({t: n for t, n in par.items() if not C.garde_au_travail(t)})
    pause = Counter({t: n for t, n in par.items() if t not in sans and C.en_pause(t)})
    gardes = set(candidats_en_attente())  # faits neufs d'un sujet en pause : leur fichier attend dans candidats
    for p in (C.base() / "candidats").glob("*.json"):
        if p not in gardes:
            pause.update(t for f in json.loads(p.read_text(encoding="utf-8")).get("faits", []) if C.en_pause(t := theme_propre(f.get("theme"))))
    return {"sans_but": sans.total(), "en_pause": pause.total(), "sujets_sans_but": sans.most_common(6), "sujets_en_pause": pause.most_common(6)}


def requetes_poussees(serveur, f):
    """2 recherches reformulées par Qwen (ou le fait lui-même)."""
    try:
        requetes = [str(q)[:120] for q in json.loads(qwen_tri.brut(serveur, f"Fait : {f.get('sujet', '')} : {f['texte']}",
                                                                   REQUETES_CONSIGNE)).get("requetes", [])]
    except ValueError:
        requetes = []
    return list(dict.fromkeys(requetes))[:2] or [f"{f.get('sujet', '')} {f['texte'][:150]}"]


def pages_poussees(f, q, deja):
    """URL candidates d'une recherche : sites officiels/reconnus du thème puis tout le web écrit."""
    sites = next((v for k, v in SITES_POUSSES.items() if f.get("theme", "").startswith(k)), ())
    urls, reussies = [], 0
    # tous les sites du thème en UNE recherche (essai du 26/12/2026 sur 40 faits : 79 recherches au lieu de 196, bonne page 24 fois contre 25)
    for site, maxi in (*([(",".join(sites[:4]), 12)] if sites else []), (None, 3)):
        try:
            urls += [r["url"] for r in C.recherche_web(q, site=site, maxi=maxi, exclure=qwen_doc.VIDEO_SITES)
                     if str(r.get("url", "")).startswith("http")]
            reussies += 1
        except (OSError, ValueError, KeyError, IndexError):
            continue  # réseau : on essaie la recherche suivante
    if not reussies:  # toutes les recherches en échec -> rien n'est conclu, le fait sera repris
        raise OSError("recherche web indisponible")
    vus, propres = set(deja), []
    for u in urls:  # une page par site, sans les sites déjà comptés
        if C.source(u, f) not in vus:
            vus.add(C.source(u, f))
            propres.append(u)
    return propres


def pousser_un(serveur, f, suite=None, deux=False):
    """Recherche poussée d'un fait : une recherche reformulée, 3 pages. Rend les champs à changer ; sans « approfondi » = recherche web en panne.
    Rien de tranché : « seconde » garde la 2e recherche et ce qui est déjà lu, pour quand il n'y a plus rien d'autre à faire (a_seconder), et revient alors dans « suite ».
    Du 30/12/2026 au 02/01/2027, la 1re avait prouvé 57 faits, la 2e 33 sur 3 479 : utile, mais pas avant le reste. « deux » : les deux de suite (fait d'une autre machine, qui ne reviendra pas ici)."""
    # un fait sans preuve (« Non vérifié ») n'a pas de première source à compter
    confs = [(f["preuve"], C.niveau(f["preuve"], f), f.get("note", "")[:300])] if f.get("preuve") else []
    contres = []  # une contradiction lue compte jusqu'à la fin, quelle que soit la recherche qui l'a trouvée
    if suite:
        confs, contres = [[tuple(x) for x in suite[k]] for k in ("confs", "contres")]
    elif pages := [u for u in f.get("pages_chef") or [] if isinstance(u, str) and C.url_partageable(u)][:2]:  # préparées par le serveur : si elles tranchent, aucune recherche web
        nouveau = chercher_preuves(serveur, {**f}, f, confs, pages=pages, contres=contres)
        if nouveau["statut"] in ("verifie", "conflit"):
            return {"approfondi": f"{date.today().isoformat()} : pages du serveur", "verifie_le": date.today().isoformat(), **{k: nouveau[k] for k in ("statut", "preuve", "note")}}
    requetes, deja, nouveau, lues = [suite["requete"]] if suite else requetes_poussees(serveur, f), {C.source(f["preuve"], f)} if f.get("preuve") else set(), None, 0
    if suite:
        deja |= set(suite["sites"])
    for n, q in enumerate(requetes if deux else requetes[:1]):
        # 2e recherche seulement si la 1re n'a rien tranché : moitié moins d'appels au web pour un fait vite prouvé
        try:
            pages = pages_poussees(f, q, deja)
        except OSError:  # recherche web en panne : le fait est repris demain
            if nouveau is None:
                return {"approfondi_essai": date.today().isoformat()}
            break
        nouveau = chercher_preuves(serveur, {**f}, f, confs, pages=pages, maxi_pages=3, sauf=frozenset(deja), contres=contres)
        lues += len([u for u in pages if not confs or C.niveau(u, f) != "autre"][:3])
        deja |= {C.source(u, f) for u in sorted(pages, key=lambda u: RANG[C.niveau(u, f)])[:3]}
        if nouveau["statut"] in ("verifie", "conflit"):
            break
    marque = {"approfondi": f"{date.today().isoformat()} : {lues} pages, recherches {requetes[:n + 1]}"[:300]}
    if not deux and requetes[1:] and nouveau["statut"] not in ("verifie", "conflit"):
        marque["seconde"] = {"requete": requetes[1], "sites": sorted(deja), "confs": confs, "contres": contres}
    return {**marque, **({**{k: nouveau[k] for k in ("statut", "preuve", "note")}, "verifie_le": date.today().isoformat()}
                        if nouveau["statut"] in ("verifie", "conflit") or f["statut"] == "non_verifie" and nouveau["statut"] == "probable" or f.get("note") == JAMAIS_CHERCHE or str(f.get("note")).startswith(SANS_WEB)
                        else {})}  # sans conclusion, la date d'avant reste


WEB_RATES, WEB_REPOS_S = 3, 3600  # recherches web ratées de suite qui arrêtent le paquet ; repos avant d'en relancer un


def web_repos():
    """Heure du prochain essai quand la recherche web est saturée, sinon 0. Sans ce repos, les vidéos, qui attendent la fin des recherches, attendraient aussi longtemps que dure la panne."""
    try:
        depuis = float((C.donnees() / "web_panne.txt").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    return depuis + WEB_REPOS_S if 0 <= time.time() - depuis < WEB_REPOS_S else 0


def approfondir_paquet(serveur, maxi=20, anciens=False, secondes=False):
    """Relit au plus maxi faits « Probable » (une recherche reformulée, 3 pages ; « secondes » : la 2e, gardée pour la fin). La preuve actuelle compte comme 1re source.
    Le fait passe « Vérifié », « En conflit », ou reste « Probable ». faits.jsonl est remplacé d'un coup après chaque fait."""
    faits = C.lire(C.base() / "faits.jsonl")
    choix = a_seconder(faits) if secondes else a_approfondir(faits)
    choix = ([f for f in choix if secondes or apres(f) == anciens] or choix)[:maxi]  # jamais mélangés : une recherche sur deux est pour les anciens (travailleur.prochaine_etape)
    suivi = C.Suivi("approfondir", len(choix))
    suivi.etat.update(anciens=bool(choix) and apres(choix[0]) and not secondes, secondes=secondes)  # la page retire ce paquet du bon compteur
    suivi._ecrire()

    def un(f):
        return pousser_un(serveur, f, f["seconde"]) if secondes else relire_absent(serveur, f) if f.get("note") == A_RELIRE else pousser_un(serveur, f)

    rates = 0
    for f, change in qwen_tri.en_parallele(un, choix):
        rates = rates + 1 if set(change) == {"approfondi_essai"} else 0
        if "approfondi" in change or "approfondi_essai" not in change:
            f.pop("reessayer", None)
            f.pop("seconde", None)
        f.update(change)
        if f["statut"] == "verifie":
            f.pop("avant", None)  # un fait « plus confirmé » est retrouvé
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        suivi.fait(f"[{f['statut']}]  {f['texte']}")
        if rates == WEB_RATES:
            C.ecrire_atomique(C.donnees() / "web_panne.txt", str(time.time()))
            break  # les faits pas encore essayés gardent leur tour
    C.generer()
    suivi.fin()
    return len(choix)


# ---------- revérification des vieux faits « Vérifié » ----------
REVOIR_JOURS, REESSAI_JOURS, DATE_JOURS = 90, 7, 30
DATE = re.compile(r"\b(?:v?\d+\.\d+\.\d+|20[12]\d)\b|\bversions? \d", re.I)  # numéro de version ou année : périme plus vite


def compares(faits):
    """{ancien: nouveau fait « Vérifié » très proche, qui le remplace peut-être}."""
    return {n["compare"]: n for n in faits if n.get("compare") and n["statut"] == "verifie"}


def a_revoir(faits=None):
    """Faits « Vérifié » à revoir : ceux dont le projet GitHub a bougé, ceux qu'un nouveau fait remplace peut-être, puis ceux dont
    le dernier contrôle a plus de REVOIR_JOURS, les plus anciens d'abord."""
    faits = C.lire(C.base() / "faits.jsonl") if faits is None else faits
    vises, suivis = compares(faits), depots.connus()
    vieux, repos, vieux_date = ((date.today() - timedelta(days=n)).isoformat() for n in (REVOIR_JOURS, REESSAI_JOURS, DATE_JOURS))
    age = lambda f: str(f.get("verifie_le") or f.get("date") or "")  # noqa: E731
    return sorted((f for f in faits if f["statut"] == "verifie" and (f.get("id") in vises or ((age(f) <= (vieux_date if DATE.search(f["texte"]) else vieux) or depots.bouge(f, suivis)) and f.get("revoir_rate", "") <= repos))
                   and f.get("revoir_essai") != date.today().isoformat() and C.a_tenir_a_jour(f.get("theme", ""))), key=lambda f: (not depots.bouge(f, suivis), f.get("id") not in vises, age(f)))


def preuves_notees(f):
    """[(adresse, phrase citée ou "")] : la preuve du fait, puis l'autre source écrite dans sa note."""
    note, adresses = f.get("note") or "", [f["preuve"]]
    adresses += [u for u in re.findall(r"\[(?:officielle|reconnue)\] (https?://\S+)", note) if u not in adresses]
    res = []
    for u in adresses[:2]:
        m = re.search(r"Citation[^«]*« (.+?) »", note.partition(u + " : ")[2].split(" ; [")[0], re.S)
        res.append((u, m[1] if m else ""))
    return res


CONSIGNE_REECRIRE = """Un fait d'une base de connaissances est dépassé : la page officielle dit maintenant autre chose.
Réécris ce fait avec la valeur actuelle de la page : même sujet, même forme, en français, une ou deux phrases courtes.
Utilise seulement ce qui est écrit dans l'extrait. Si l'extrait ne donne pas la nouvelle valeur : "".
Réponds en JSON seulement : {"texte": "..."}"""
CONSIGNE_VERSION = """On te donne un fait ANCIEN et un fait NOUVEAU. Dis si le nouveau REMPLACE l'ancien.
"remplace" : ils parlent EXACTEMENT de la même chose (même outil, même réglage ou commande, même offre, même plateforme, mêmes
conditions, nommés dans les deux) et seule la valeur, la version, le prix, la limite, le nom ou l'état a changé : les deux ne peuvent pas être vrais en même temps ;
"autre" : tout le reste (un fait trop court pour savoir de quoi il parle, deux offres, deux options, deux cas différents, une simple précision, deux faits vrais en même temps).
En cas de doute : "autre".
Réponds en JSON seulement, dans cet ordre : {"ce_qui_change": "courte, en français", "verdict": "remplace|autre"}"""


CONSIGNE_ACTUEL = """Une page contient encore la phrase qui prouvait un fait. Dis si la page présente cette valeur comme ACTUELLE.
"ancien" : la page la donne comme passée (ancien prix, ancienne version, historique, « avant », « jusqu'au ») ou donne ailleurs une autre valeur actuelle pour EXACTEMENT la même chose ;
"actuel" : la page la présente comme valable aujourd'hui ;
"doute" : l'extrait ne permet pas de le savoir.
Réponds en JSON seulement, dans cet ordre : {"raison": "courte, en français", "verdict": "ancien|actuel|doute"}"""


def encore_actuel(serveur, f, url, citation, page):
    """La phrase est toujours là, mais un ancien prix peut rester dans un historique. Sans chiffre dans le fait : « actuel », sans IA."""
    if not qwen_tri.chiffres(f["texte"]):
        return "actuel"
    p, c = qwen_doc.norm(page), qwen_doc.norm(citation)
    i = p.find(c)
    autour = p[max(0, i - 1500):i + len(c) + 1500]
    try:
        d = json.loads(qwen_tri.brut(serveur, f"Fait : {f['sujet']} : {f['texte']}\n\nPhrase : {citation}\n\nAutour de la phrase, dans {url} :\n{autour}\n\n"
                                              f"Passages de la page les plus proches du fait :\n{passage_sens(page, f)}", CONSIGNE_ACTUEL))
        return d["verdict"] if d["verdict"] in ("ancien", "actuel") else "doute"
    except (ValueError, KeyError, TypeError):
        return "doute"


def version_actuelle(serveur, f, notees, nouveau=None, anciens=(), lectures=None):
    """Ce qui change dans f si une page OFFICIELLE donne clairement une autre valeur pour la même chose, sinon None.
    nouveau : fait « Vérifié » déjà dans la base ; sans lui, Qwen réécrit le fait d'après sa page, et la réécriture est vérifiée comme
    n'importe quel fait (rendue dans « nouveau », à ajouter à la base). Deux lectures sur deux doivent dire « remplace ».
    anciens : pages où l'ancienne valeur est encore écrite, mais comme passée ; la retrouver n'y prouve donc rien."""
    for url in [nouveau["preuve"]] if nouveau else [u for u, _ in notees]:
        if C.niveau(url, f) != "officielle":
            continue
        try:
            passe = url in anciens
            page, url = qwen_doc.lire_page(url, lectures)
            if C.niveau(url, f) != "officielle":
                continue
            extrait = passage_sens(page, f)
            lire = lambda texte: lire_fait(serveur, texte, url, extrait, f["sujet"])  # noqa: B023, E731
            avis = lire(f["texte"])[0]
            if not passe and (avis == "verifie" or (nouveau and avis != "contredit")):
                continue
            fait = nouveau
            if not fait:
                texte = str(json.loads(qwen_tri.brut(serveur, f"Fait dépassé : {f['sujet']} : {f['texte']}\n\nExtrait de {url} :\n{extrait}",
                                                     CONSIGNE_REECRIRE)).get("texte") or "").strip()
                statut, citation, raison = lire(texte) if texte else ("", "", "")
                # Qwen dit souvent « en partie » au lieu de « contredit » quand un chiffre a changé : le chiffre doit alors être différent
                if statut != "verifie" or qwen_tri.noms_absents(texte, page, url) or ((passe or avis != "contredit") and marques(texte) == marques(f["texte"])):
                    continue
                fait = {**{k: f[k] for k in ("theme", "sujet", "type")}, "texte": texte, "statut": "verifie", "preuve": url,
                        "source": {"video": f"doc_{qwen_doc.nom_fichier(f['sujet'])}", "url": url, "minutage": ""},
                        "note": f"[officielle] {url} : {nom_ia(serveur)} : {raison} Citation : « {citation[:300]} »"[:600]}
                C.valider(fait)
            q = f"ANCIEN : {f['sujet']} : {f['texte']}\n\nNOUVEAU : {fait['sujet']} : {fait['texte']}"
            if not all(json.loads(qwen_tri.brut(serveur, q, CONSIGNE_VERSION)).get("verdict") == "remplace" for _ in range(2)):
                continue
        except (OSError, ValueError, AttributeError):  # panne ou réponse illisible : rien n'est remplacé
            continue
        return {**perdu(f), "statut": "non_verifie", "preuve": "", "nouveau": fait}
    return None


def perdu(f):
    """L'ancien statut et sa preuve, gardés dans « avant » quand un fait n'est plus « Vérifié »."""
    return {"verifie_le": date.today().isoformat(), "revoir_rate": "", "approfondi": "",
            "avant": {"statut": f["statut"], "preuve": f["preuve"], "note": f.get("note", ""), "date": f.get("verifie_le") or f.get("date")}}


def revoir_fait(serveur, f, nouveau=None):
    """Ce qui change dans le fait. 1. La phrase citée est toujours dans la page : reconfirmé ; si le fait contient un chiffre, Qwen
    contrôle d'abord que la page le donne encore comme actuel. 2. Sinon Qwen relit ces pages,
    puis cherche sur le web. Si une page officielle donne maintenant une autre valeur, le fait est remplacé (version_actuelle). 3. Toujours rien : noté, réessayé REESSAI_JOURS plus tard (panne, page en travaux, erreur de Qwen) ;
    au deuxième échec le fait perd « Vérifié ». Rien n'est effacé : l'ancien statut et sa preuve restent dans « avant »."""
    jour, notees = date.today().isoformat(), preuves_notees(f)
    confs, anciens, lectures = [], [], {}
    for url, citation in notees:
        try:
            page, lue = qwen_doc.lire_page(url, lectures)
        except (OSError, ValueError):
            continue
        if citation and qwen_doc.citation_ok(citation, page) and not qwen_tri.noms_absents(f["texte"], page, lue):
            avis = encore_actuel(serveur, f, url, citation, page)
            if avis == "actuel":
                confs.append((lue, C.niveau(lue, f), f"Phrase toujours dans la page. Citation : « {citation} »"))
            elif avis == "ancien":
                anciens.append(url)
    sauf = frozenset(C.source(x, f) for u in anciens for x in (u, lectures[u][1]))  # ces sites ne peuvent plus confirmer l'ancienne valeur
    bon = {"verifie_le": jour, "revoir_rate": ""}
    if conclure(dict(f), confs)["statut"] == "verifie":
        return bon  # la note d'avant, avec sa citation, reste juste
    for pages in ([u for u, _ in notees], None):
        r = chercher_preuves(serveur, {**f, "statut": "", "note": ""}, f, [], pages=pages, sauf=sauf, lectures=lectures)
        if r["statut"] == "verifie":
            return {**bon, "preuve": r["preuve"], "note": r["note"]}
        if pages is not None and (change := version_actuelle(serveur, f, notees, nouveau, anciens, lectures=lectures)):
            return change
        if nouveau:  # simple comparaison, avant les REVOIR_JOURS : ne compte pas comme un échec
            return {}
    if not r["statut"]:  # recherche web en panne : rien n'est conclu
        return {"revoir_essai": jour}
    if not f.get("revoir_rate"):
        return {"revoir_rate": jour}
    return {**perdu(f), "statut": r["statut"], "preuve": r["preuve"],
            "note": f"N'est plus confirmé (contrôlé le {f['revoir_rate']} et le {jour}). Ancienne preuve : {f['preuve']} . {r['note']}"[:600]}


def revoir_paquet(serveur, maxi=10):
    """Revoit au plus maxi faits. faits.jsonl est remplacé d'un coup après chaque fait."""
    faits = C.lire(C.base() / "faits.jsonl")
    choix, vises, suivis = a_revoir(faits)[:maxi], compares(faits), depots.connus()
    suivi = C.Suivi("revoir", len(choix))
    for f, change in qwen_tri.en_parallele(lambda f: revoir_fait(serveur, f, vises.get(f.get("id"))), choix):
        nouveau, repere = change.pop("nouveau", None), (suivis.get(depots.depot(f)) or {}).get("repere")
        if repere and depots.bouge(f, suivis):
            if not change:  # comparé à un fait proche, sans suite : le vrai contrôle se fera demain, sans tourner en rond
                change = {"revoir_essai": date.today().isoformat()}
                vises.pop(f.get("id"), {}).pop("compare", None)
            elif "verifie_le" in change or nouveau:
                for x in (change, nouveau or {}):
                    x["version"] = repere  # contrôlé pour cette version du projet
        if nouveau:
            if "id" not in nouveau:  # réécrit d'après la page : il entre dans la base en même temps que l'ancien en sort
                nouveau.update(id=f"F{C.numero_suivant(faits):05}", lot="revoir", date=date.today().isoformat())
                faits.append(nouveau)
            change.update(remplace_par=nouveau["id"], note=f"Remplacé par {nouveau['id']} le {date.today():%d/%m/%Y} : {nouveau['texte']}"[:600])
        f.update(change)
        if f.get("id") in vises and "revoir_essai" not in change:  # comparaison faite
            vises[f["id"]].pop("compare", None)
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        suivi.fait(f"[{'à revoir dans 7 jours' if f.get('revoir_rate') else 'remplacé' if nouveau else f['statut']}]  {f['texte']}")
    C.generer()
    suivi.fin()
    return len(choix)


# ---------- le lot : choix, reprise, rangement ----------
def dossier_lots():
    return C.base() / "lots"


def candidats_en_attente():
    """Fichiers à vérifier, sujets en priorité d'abord. Un fichier dont tous les faits sont sur des sujets qui attendent reste où il est."""
    d, choix = C.base() / "candidats", []
    for p in d.glob("*.json") if d.exists() else ():
        themes = {theme_propre(f.get("theme")) for f in json.loads(p.read_text(encoding="utf-8")).get("faits", [])}
        if not themes or not all(C.garde_au_travail(t) and C.en_attente(t) for t in themes):
            choix.append((min(map(C.rang, themes), default=1), p.stat().st_mtime, p.name, p))
    return [c[-1] for c in sorted(choix)]


def nb_faits(p):
    return len(json.loads(Path(p).read_text(encoding="utf-8")).get("faits", []))


def choisir():
    choix, total = [], 0
    for p in candidats_en_attente():
        n = nb_faits(p)
        if choix and total + n > FAITS_PAR_LOT:
            break
        choix.append(p)
        total += n
    return choix, total


def fait_fini(u):
    return "fait" in u or "hors_but" in u or "ecarte" in u


def reste():
    """Faits encore à vérifier (candidats en attente, moins ceux déjà faits dans le lot en cours). Un lot commencé compte au moins 1 :
    arrêté après son dernier fait, il lui reste à entrer dans la base."""
    lot = dossier_lots() / "lot_en_cours"
    faits = sum(max(1, nb_faits(p)) for p in candidats_en_attente())  # un fichier sans fait (notions seules) compte 1
    return max(int((lot / "plan.json").exists()), faits - sum(fait_fini(u) for u in C.lire(lot / "unites.jsonl")))


def chemin_candidat(nom):
    """Le candidat est dans candidats\\ ; s'il a déjà été rangé avant un arrêt, il est dans candidats\\verifies\\."""
    p = C.base() / "candidats" / nom
    return p if p.exists() else C.base() / "candidats" / "verifies" / nom


def verifier_paquet(serveur):
    """Vérifie UN lot et le range dans la base. Renvoie le nombre de faits traités (0 = rien à faire)."""
    lot = dossier_lots() / "lot_en_cours"
    plan = lot / "plan.json"
    if not plan.exists():
        choix, total = choisir()
        if not total and not choix:
            C.Suivi("verif", 0).fin()
            return 0
        C.ecrire_atomique(plan, json.dumps({"nom": f"lot_{datetime.now():%Y%m%d_%H%M%S_%f}",
                                            "fichiers": [p.name for p in choix]}, ensure_ascii=False))
    noms = json.loads(plan.read_text(encoding="utf-8"))
    unites = C.lire(lot / "unites.jsonl")
    faits_lot = sum(nb_faits(chemin_candidat(n)) for n in noms["fichiers"])
    suivi = C.Suivi("verif", faits_lot, fait=sum(fait_fini(u) for u in unites))
    deja = {u["cle"] for u in unites}
    nb_manques = sum(len(u.get("manques", [])) for u in unites)

    base = C.lire(C.base() / "faits.jsonl")
    connus, dits = {mot_pour_mot(f): f.get("id", "?") for f in base}, DejaDit(base + [u["fait"] for u in unites if "fait" in u])
    connus.update({mot_pour_mot(u["fait"]): "même lot" for u in unites if "fait" in u})
    index = sens.Index.ouvrir([u["fait"] for u in unites if "fait" in u])  # None sans le modèle de sens

    def noter(u):
        C.ajouter_ligne(lot / "unites.jsonl", json.dumps(u, ensure_ascii=False))  # écrit tout de suite
        deja.add(u["cle"])
        dits.ajouter(u.get("fait") or {})

    for nom in noms["fichiers"]:
        stem = Path(nom).stem
        d = json.loads(chemin_candidat(nom).read_text(encoding="utf-8"))
        video, url, dispo = d.get("video", stem), d.get("url", ""), d.get("availability", "")

        def un(travail, video=video, url=url, stem=stem, dispo=dispo):
            i, f, pareil = travail
            suivi.en_cours(f"{stem} : {str(f.get('sujet', ''))[:80]}")
            theme = theme_propre(f.get("theme"))
            but_f = C.but_pour(theme, d.get("origine") or video)
            # sans but, rien à quoi le comparer : gardé pour la base commune ; « divers » reste hors but tant que la personne suit des sujets
            garde = C.garde_au_travail(theme) and (theme != "divers" or not C.buts())
            if not (utile(serveur, f.get("texte", ""), f.get("sujet", ""), but_f) if but_f else garde):
                return {"hors_but": {**f, "video": video}}
            pareil = pareil or dits.chercher(f) or doublon_par_le_sens(serveur, f, index)
            raison = f"doublon de {pareil}" if pareil else "vide" if C.type_propre(f.get("type")) not in ("avis", "pub") and vide(serveur, f) else ""
            if raison:  # gardé à part, rien n'est effacé
                return {"ecarte": {**f, "video": video, "raison": raison}}
            fait = verifier_fait(serveur, f, video, url)
            if dispo and not (f.get("source") or {}).get("doc") and isinstance(fait.get("source"), dict):
                fait["source"]["availability"] = dispo  # visibilité de la vidéo d'origine, relue avant tout partage
            if f.get("voisin") and fait["statut"] == "verifie":
                fait["compare"] = f["voisin"]  # l'ancien sera revu en premier : voir a_revoir
            return {"fait": fait}

        travaux = []
        for i, f in enumerate(d.get("faits", [])):
            if f"{stem}#{i}" not in deja:
                travaux.append((i, f, connus.get(mot_pour_mot(f))))
            connus.setdefault(mot_pour_mot(f), "même lot")
        for (i, f, _), u in qwen_tri.en_parallele(un, travaux):  # écritures ici, une à la fois et dans l'ordre
            noter({"cle": f"{stem}#{i}", **u})
            titre = u["fait"]["statut"] if "fait" in u else "hors_but" if "hors_but" in u else u["ecarte"]["raison"]
            suivi.fait(f"[{titre}]  {f.get('texte', '')}")
        cle = f"{stem}#fin"
        if cle in deja:
            continue
        themes = [theme_propre(f.get("theme")) for f in d.get("faits", [])]
        theme = (C.videos_communes().get(video) or {}).get("theme") or (max(set(themes), key=themes.count) if themes else "divers")
        but = C.but_pour(theme, video)
        manques = []
        for n in d.get("notions", []):
            if but and nb_manques + len(manques) < 5 and notion_utile(serveur, n["notion"], n.get("pourquoi", ""), but):
                manques.append(f"{theme} | {n['notion']} | {str(n.get('pourquoi', 'notion citée sans explication'))[:100]} | {video}")
        noter({"cle": cle, "manques": manques, "sans_fait": video if not d.get("faits") else ""})
        nb_manques += len(manques)
    total = importer(lot, noms)
    suivi.fin()
    return total


def importer(lot, noms):
    """Range le lot dans la base. Rejouable après un arrêt : chaque étape ne fait rien si elle est déjà faite."""
    unites = C.lire(lot / "unites.jsonl")
    faits, hors_but, ecartes, sans_fait, manques = [], [], [], [], []
    for u in unites:
        if "fait" in u:
            faits.append(u["fait"])
        elif "hors_but" in u:
            hors_but.append(u["hors_but"])
        elif "ecarte" in u:
            ecartes.append(u["ecarte"])
        else:
            manques += u.get("manques", [])
            if u.get("sans_fait"):
                sans_fait.append(u["sans_fait"])
    for f in faits:
        f["type"] = C.type_propre(f.get("type"))
        try:
            C.valider(f)
        except ValueError:  # preuve ou type refusés : le fait reste en base, mais non vérifié
            f.update(statut="non_verifie", preuve="", note=(f.get("note", "") + " (refusé par le contrôle)").strip())
    nom = noms["nom"]
    C.ecrire_jsonl(dossier_lots() / f"hors_but_{nom}.jsonl", hors_but)
    C.ecrire_jsonl(dossier_lots() / f"ecartes_{nom}.jsonl", ecartes)
    C.ajouter(faits, nom, sans_fait)
    for ligne in manques[:5]:
        morceaux = [m.strip() for m in ligne.split("|")]
        if len(morceaux) == 4 and all(morceaux[:3]):
            C.manque(*morceaux)
    C.generer()
    rangement = C.base() / "candidats" / "verifies"
    rangement.mkdir(exist_ok=True)
    for n in noms["fichiers"]:
        p = C.base() / "candidats" / n
        if p.is_file():
            os.replace(p, rangement / n)
    bilan = {s: sum(f["statut"] == s for f in faits) for s in ("verifie", "probable", "montre", "conflit", "faux", "non_verifie")}
    C.ecrire_atomique(lot / "bilan.md", f"Vérifié par Qwen le {datetime.now():%d/%m %H:%M} : {len(faits)} faits, {bilan}\n")
    cible = dossier_lots() / nom
    if cible.exists():
        shutil.rmtree(cible)
    os.replace(lot, cible)  # lot_en_cours disparaît : le prochain passage prépare un nouveau lot
    return len(faits) + len(hors_but) + len(ecartes)


# « Astra seul » : le modèle de ChatGPT de chaque tâche (voir astra_texte) ; les autres consignes restent à Astra
qwen_tri.astra_texte.petites(BUT_CONSIGNE, NOTION_CONSIGNE, A_VERIFIER_CONSIGNE, *CONSIGNES_VIDE, REQUETES_CONSIGNE)
qwen_tri.astra_texte.juges(CONSIGNE, DANS_VIDEO_CONSIGNE, CONSIGNE_DOUBLON)
qwen_tri.astra_texte.FILTREES.add(CONSIGNE)


def test():
    """Faits d'Astra : un fait inventé, absent de la transcription, n'est pas « présent » ; un fait seulement montré n'est jamais jugé
    sur la transcription et part toujours à la recherche web, avec sa marque et son minutage."""
    import tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(CYCLE_DONNEES=d, CYCLE_ANALYSES=d, CYCLE_REGLAGES=str(Path(d, "reglages.json")))
        Path(d, "reglages.json").write_text("{}", encoding="utf-8")
        Path(d, "v.md").write_text("# Analyse vidéo v\n\n[Vidéo](https://x/v)\n\n## Transcription\n\n- 00:04 Installez Java 21 pour la 1.21.\n", encoding="utf-8")
        # écran chargé : le bon passage est donné même si les mots du fait sont partout, et le texte du second lecteur garde sa marque
        bruit = "\n".join(f"- {i // 60:02}:{i % 60:02} " + " | ".join(f"vLLM paramètre serveur option {i}{j}" for j in range(40)) for i in range(0, 600, 5))
        ecran = f"## Texte lu à l'écran\n\n{bruit}\n- 10:05 " + "vLLM | " * 60 + "top_p 0.95 | [lecteur 2] " + "flou " * 90 + "cache_salt null\n"
        fait = {"sujet": "Paramètre vLLM", "texte": "Le paramètre top_p du serveur vLLM est réglé sur 0,95.", "minutage": "10:05"}
        for f_ in (fait, {**fait, "minutage": ""}, {**fait, "minutage": "illisible"}):
            assert "top_p 0.95" in passage_video(ecran, f_) and "top_p 0.95" not in passage(ecran, fait, 4000), f_
        lu = passage_video(ecran, {**fait, "texte": "cache_salt vaut null"})
        assert "cache_salt null" in lu and "cache_salt" not in qwen_tri.sans_lecteur2(lu) and len(lu) < 4400, lu
        # rien de perdu ni de changé en coupant ; morceaux voisins recollés ; heure du milieu d'un morceau reconnue ; marque gardée même sur la première case
        assert "".join(b for _, _, b in bouts_video(ecran)) == ecran
        lignes = [f"- {i // 60:02}:{i % 60:02} phrase banale numéro {i}" for i in range(0, 3000, 6)]
        lu = passage_video("## Transcription\n\n" + "\n".join(lignes), {"texte": "rien de commun", "minutage": "20:18"})
        assert "\n".join(lignes[202:205]) in lu, lu
        coupe = list(bouts_video("- 01:01 [lecteur 2] " + "flou " * 100 + "view-distance=3 | net\n"))
        assert coupe[1][1] == "[lecteur 2] " and coupe[-1][1:] == ("", "net\n"), coupe
        assert passage_video("court", fait) == "court" and secondes("1:02:03") == 3723 and secondes("02:37-02:50") == 157 and secondes("") is None
        # un chiffre du fait absent de l'extrait : recherche web obligatoire, même si l'IA dit « dit »
        for verdict in ("dit", "deforme"):  # « deforme » avec une citation introuvable ne suffit pas à écarter ; « 04 » n'est que l'heure de la ligne
            with patch.object(qwen_tri, "brut", lambda *a: json.dumps({"verdict": verdict, "citation": "phrase qui n'est pas dans la vidéo"})):  # noqa: B023
                assert dans_la_video("srv", {"texte": "Installez Java 21 pour la 1.21"}, "v") is None
                for faux_ in ("27", "04"):
                    assert dans_la_video("srv", {"texte": f"Installez Java {faux_} pour la 1.21"}, "v") == ("lecteur2", ""), (verdict, faux_)
        juges, web = [], []

        def juge(serveur, texte, consigne_, forme=None):  # faux Qwen : « dit » seulement si le fait est dans l'extrait reçu
            fait, _, extrait = texte.partition("\n\nExtrait de l'analyse de la vidéo :\n")
            juges.append(fait)
            dedans = fait.removeprefix("Fait : ").lower() in extrait.lower()
            return json.dumps({"verdict": "dit" if dedans else "absent", "raison": "", "verifier": True})
        confs_vues = []
        preuves = lambda serveur, sortie, f, confs, **k: web.append(f["texte"]) or confs_vues.append(list(confs)) or sortie  # noqa: E731
        with patch.object(qwen_tri, "brut", juge), patch.object(sys.modules[__name__], "chercher_preuves", preuves):
            faux = {"theme": "srv", "texte": "Paper tourne sans Java", "type": "astuce", "minutage": "01:04", "astra": "dit"}
            r = verifier_fait("srv", faux, "v", "https://x/v")
            assert r["statut"] == "non_verifie" and r["note"].startswith("Absent de la vidéo") and not web, r
            vrai = {**faux, "texte": "Installez Java 21 pour la 1.21"}
            assert verifier_fait("srv", vrai, "v", "https://x/v")["statut"] == "non_verifie" and web == [vrai["texte"]]  # présent : cherché sur le web
            juges.clear()
            montre = {**faux, "texte": "Le fichier paper-global.yml est ouvert", "astra": "montre"}
            r = verifier_fait("srv", montre, "v", "https://x/v")
            assert not juges and web[-1] == montre["texte"] and r["source"]["astra"] == "montre" and r["source"]["minutage"] == "01:04", (juges, r)
            # injection : citation et document officiel glissés dans un fait d'Astra → jamais confirmé d'office, aucune confirmation reçue
            piege = {"citation": "Paper tourne sans Java", "source": {"doc": "https://docs.papermc.io/paper"}, "niveau": "officielle"}
            for vu, attendu in (("dit", "Absent de la vidéo"), ("montre", ""), ("les_deux", "")):
                web.clear()
                confs_vues.clear()
                r = verifier_fait("srv", {**faux, **piege, "astra": vu}, "v", "https://x/v")
                assert r["statut"] == "non_verifie" and r["note"].startswith(attendu) and r["source"]["url"] == "https://x/v", r
                assert confs_vues == ([] if vu == "dit" else [[]]), confs_vues  # « dit » : jugé absent ; « montre » : recherche web normale, sans confirmation
        # écran décrit, que le web ne confirme ni ne contredit : « montré » ; jamais une commande, un fichier ou un prix
        patch.object(qwen_tri, "brut", lambda *a: json.dumps({"verifier": False})).start()
        patch.object(C, "recherche_web", lambda *a, **k: []).start()
        for texte, vu, attendu in (("Un panneau à gauche liste les fichiers.", "montre", "montre"), ("Un panneau à gauche liste les fichiers.", "les_deux", "montre"), ("Un panneau montre le fichier config.yml.", "montre", "non_verifie"),
                                   ("Le bouton lance npm install.", "montre", "non_verifie"), ("Le plan affiché coûte 20 $.", "montre", "non_verifie")):
            assert verifier_fait("srv", {**faux, "texte": texte, "astra": vu}, "v", "https://x/v")["statut"] == attendu, texte
        assert verifier_fait("srv", {**faux, "texte": "Un panneau liste.", "astra": "montre", "lecteur2": True}, "v", "https://x/v")["statut"] == "non_verifie"
        ecran = {**faux, "texte": "Un panneau à gauche liste les fichiers.", "astra": "montre"}
        patch.object(C, "recherche_web", lambda *a, **k: [{"url": "https://exemple.org/p"}]).start()
        patch.object(qwen_doc, "lire_page", lambda url, *a: ("page", url)).start()
        patch.object(sys.modules[__name__], "passage_sens", lambda *a: "page").start()
        for lu, attendu in (("verifie", "probable"), ("contredit", "non_verifie"), ("non_verifie", "montre")):
            with patch.object(sys.modules[__name__], "lire_fait", lambda *a: (lu, "page", "")), patch.object(sys.modules[__name__], "autre_chose", lambda *a: ""):
                assert verifier_fait("srv", ecran, "v", "https://x/v")["statut"] == attendu, lu
        (C.analyses() / "aide.md").write_text("# Analyse\n\n## Transcription\n\n- 00:01 Claude Code", encoding="utf-8")
        (C.analyses() / "vide.md").write_text("\n", encoding="utf-8")
        aide, lu = {**faux, "sujet": "/help", "texte": "Affiche l'aide."}, {"origine": "Claude Code", "page": "Minecraft", "meme": False}
        for rep, video, attendu in ((lu, "aide", "non_verifie"), ({**lu, "meme": True}, "aide", "probable"), (lu, "sans_analyse", "probable"), ({"meme": None}, "aide", "non_verifie"),
                                    ({**lu, "origine": "Whisper Flow", "page": "Wispr Flow (dictée)"}, "aide", "probable"),
                                    ({**lu, "origine": "Windows 10", "page": "Windows 11"}, "aide", "non_verifie"), (lu, "vide", "probable")):  # nom mal transcrit : la même chose
            vus = []
            with patch.object(sys.modules[__name__], "lire_fait", lambda *a: ("verifie" if a[4] == aide["sujet"] else "sujet oublié", "page", "")), patch.object(qwen_tri, "brut", lambda s, t, *a: vus.append(t) or json.dumps(rep)):
                sortie = chercher_preuves("srv", {**aide, "statut": "non_verifie", "preuve": "", "note": "", "source": {"video": video, "url": "u"}}, aide, [])
            assert sortie["statut"] == attendu and bool(vus) == (video == "aide") and all("Claude Code" in t for t in vus), (rep, video, sortie)
            assert attendu == "probable" or "autre chose" in sortie["note"], sortie
        with patch.object(sys.modules[__name__], "lire_fait", lambda *a: ("verifie", "page", "")), patch.object(qwen_tri, "brut", side_effect=AssertionError("base commune : contrôle pas mesuré")):
            chercher_preuves("srv", {**aide, "note": "", "source": {"video": "aide"}}, aide, [], contre_out=[])
        with patch.object(C, "recherche_web", side_effect=OSError("coupé")):  # recherche en panne : à refaire, pas « montré »
            assert verifier_fait("srv", ecran, "v", "https://x/v")["statut"] == "non_verifie"
    patch.stopall()
    assert [C.type_propre(t) for t in ("astuce", "commande", "Réglage", None, "opinion", "publicité", "Avis", "mon avis", "témoignage", "Sponsorisé", "annonce", "règle")] == ["astuce", "outil", "outil", "outil", "avis", "pub", "avis", "avis", "avis", "pub", "pub", "outil"]
    with tempfile.TemporaryDirectory() as d, patch.object(C, "generer", lambda: None):
        os.environ.update(CYCLE_DONNEES=d, CYCLE_ANALYSES=d, CYCLE_REGLAGES=str(Path(d, "reglages.json")))
        Path(d, "reglages.json").write_text('{"buts": {"srv": "x"}}', encoding="utf-8")
        (C.base() / "candidats" / "verifies").mkdir(parents=True)
        note = "Avis ou pub : jamais vérifié."
        f = lambda i, texte: {"id": i, "theme": "srv", "sujet": "s", "texte": texte, "type": "avis", "statut": "non_verifie", "preuve": "", "note": note, "date": "2026-12-01", "source": {"video": "v", "url": "u"}}  # noqa: E731
        long = "/clear [player: target] [data: int] 64 " * 6
        C.ecrire_jsonl(C.base() / "faits.jsonl", [f("F1", long), f("F2", "C'est le meilleur."), f("F3", "/time set day")])
        Path(C.base(), "candidats", "verifies", "v.json").write_text(json.dumps({"video": "v", "faits": ["abîmé", {"type": "commande"}, {"texte": long, "type": "commande"}, {"texte": "C'est le meilleur.", "type": "avis"}]}), encoding="utf-8")
        Path(C.base(), "candidats", "verifies", "x.json").write_text("[]", encoding="utf-8")  # relevé abîmé
        (dossier_lots() / "lot_en_cours").mkdir(parents=True)
        assert reprendre_faux_avis() == 0
        (dossier_lots() / "lot_en_cours").rmdir()
        assert reprendre_faux_avis() == 1 and reprendre_faux_avis() == 0 and [x["id"] for x in a_approfondir()] == ["F1"]
        rate = {"statut": "non_verifie", "preuve": "", "note": "Aucune page ne le confirme."}
        with patch.object(sys.modules[__name__], "requetes_poussees", lambda *a: ["q"]), patch.object(sys.modules[__name__], "pages_poussees", lambda *a: []), \
                patch.object(sys.modules[__name__], "chercher_preuves", lambda *a, **k: dict(rate)):
            assert approfondir_paquet("srv") == 1
        recherches, panne = [], []
        def web(q, site, maxi, exclure):
            recherches.append((site, maxi))
            if len(recherches) in panne:
                raise OSError("panne")
            return [{"url": "https://docs.papermc.io/a"}, {"url": "https://docs.papermc.io/b"}, {"url": f"https://s{maxi}.test/"}]
        with patch.object(C, "recherche_web", web):
            assert pages_poussees({"theme": "minecraft-x"}, "tps", set()) == ["https://docs.papermc.io/a", "https://s12.test/", "https://s3.test/"]
            assert recherches == [("docs.papermc.io,minecraft.wiki,spigotmc.org,hangar.papermc.io", 12), (None, 3)], recherches
            recherches.clear()
            panne[:] = [1]
            assert len(pages_poussees({"theme": "minecraft-x"}, "tps", set())) == 2 and len(recherches) == 2  # une seule en panne : l'autre suffit
            recherches.clear()
            panne.clear()
            assert pages_poussees({"theme": "srv"}, "tps", set())
            assert recherches == [(None, 3)]  # thème sans sites connus
            recherches.clear()
            panne[:] = [1, 2]
            try:
                pages_poussees({"theme": "minecraft-x"}, "tps", set())
                raise AssertionError("tout en panne : rien n'est conclu")
            except OSError:
                pass
        lues, prepare = [], {**f("F9", "Paper demande Java 21."), "pages_chef": ["https://docs.papermc.io/a", 3]}  # pages préparées par le serveur
        with patch.object(sys.modules[__name__], "requetes_poussees", lambda *a: lues.append("web") or ["q"]), patch.object(sys.modules[__name__], "pages_poussees", lambda *a: []):
            for statut, attendu in (("verifie", [["https://docs.papermc.io/a"]]), ("non_verifie", [["https://docs.papermc.io/a"], "web", []])):
                lues.clear()
                with patch.object(sys.modules[__name__], "chercher_preuves", lambda *a, pages, **k: lues.append(pages) or {**rate, "statut": statut}):
                    r = pousser_un("", prepare)
                assert lues == attendu and "approfondi" in r and (r.get("statut") == "verifie") == (statut == "verifie"), (lues, r)  # elles tranchent : aucune recherche web ; sinon, comme avant
            with patch.object(sys.modules[__name__], "chercher_preuves", lambda *a, **k: dict(rate)), patch.object(sys.modules[__name__], "requetes_poussees", lambda *a: ["q"]), patch.object(sys.modules[__name__], "pages_poussees", side_effect=OSError):
                assert "approfondi" not in pousser_un("", prepare)  # web en panne : les pages du serveur seules ne ferment jamais un fait
        repris = {x["id"]: x for x in C.lire(C.base() / "faits.jsonl")}
        assert (repris["F1"]["type"], repris["F1"]["note"]) == ("outil", rate["note"]) and repris["F2"]["type"] == repris["F3"]["type"] == "avis" and not a_approfondir(), repris
    with tempfile.TemporaryDirectory() as d, patch.object(C, "generer", lambda: None):
        os.environ.update(CYCLE_DONNEES=d, CYCLE_ANALYSES=d, CYCLE_REGLAGES=str(Path(d, "reglages.json")))
        Path(d, "reglages.json").write_text('{"buts": {"srv": "x"}}', encoding="utf-8")
        Path(d, "v.md").write_text("# Analyse\n\n## Transcription\n\n- 00:04 Paper demande Java 21.\n", encoding="utf-8")
        ancienne = "Absent de la vidéo : écarté sans recherche web. L'extrait n'en parle pas."
        f = lambda i, texte, note=ancienne, video="v": {"id": i, "theme": "srv", "sujet": "s", "texte": texte, "type": "outil", "statut": "non_verifie", "preuve": "", "note": note,  # noqa: E731
                                                        "date": "2026-12-01", "source": {"video": video, "url": "u", "minutage": "00:04"}}
        base = C.base() / "faits.jsonl"
        base.parent.mkdir(parents=True, exist_ok=True)
        C.ecrire_jsonl(base, [f("F1", "Paper demande Java 21."), f("F2", "Fabric demande Java 8."), f("F3", "x", video="sans_analyse"), f("F4", "y", "Avis ou pub : jamais vérifié."), f("F5", "Panne")])
        (dossier_lots() / "lot_en_cours").mkdir(parents=True)
        assert reprendre_absents() == 0
        (dossier_lots() / "lot_en_cours").rmdir()
        assert reprendre_absents() == 3 and reprendre_absents() == 0 and [x["id"] for x in a_approfondir()] == ["F1", "F2", "F5"]
        ia = lambda s, t, *a: json.dumps({"verdict": "absent" if "Fabric" in t else "dit", "citation": "", "raison": "r"})  # noqa: E731
        preuves = lambda s, sortie, f, confs, **k: {**sortie, "note": "Recherche web impossible : x"} if f["texte"] == "Panne" else {**sortie, "statut": "probable", "preuve": "https://p", "note": "vu"}  # noqa: E731
        with patch.object(qwen_tri, "brut", ia), patch.object(sys.modules[__name__], "chercher_preuves", preuves), patch.object(sys.modules[__name__], "pages_poussees", lambda *a: []):  # jamais une vraie recherche
            assert approfondir_paquet("srv") == 3
            assert [(x["id"], apres(x)) for x in a_approfondir()] == [("F1", True)]  # relu « Probable » : reste un ancien, sinon les vidéos attendraient tous les autres
            C.ecrire_jsonl(base, [*C.lire(base), {**f("F6", "z", A_RELIRE)}, {**f("F7", "z", "vu"), "statut": "probable"}])
            assert approfondir_paquet("srv") == 1 and [x["note"] for x in C.lire(base) if x["id"] == "F6"] == [A_RELIRE]  # le fait neuf seul d'abord
            assert approfondir_paquet("srv", anciens=True) == 2 and [x["id"] for x in C.lire(base) if x.get("reessayer")] == ["F6"]  # puis les anciens : F1 a fini, F6 relu attend sa recherche
            C.ecrire_jsonl(base, [{k: v for k, v in x.items() if x["id"] != "F1" or k not in ("approfondi", "approfondi_essai")} for x in C.lire(base) if x["id"] not in ("F6", "F7")])
        lus = {x["id"]: x for x in C.lire(base)}
        assert (lus["F1"]["statut"], lus["F1"]["preuve"], lus["F1"]["date"], lus["F1"]["source"]["minutage"]) == ("probable", "https://p", "2026-12-01", "00:04"), lus
        assert lus["F2"]["approfondi"] and "approfondi" not in lus["F1"], lus  # pas cherché deux fois le même jour
        assert lus["F2"]["statut"] == "non_verifie" and lus["F2"]["note"].startswith("Absent de la vidéo : écarté") and lus["F3"]["note"] == ancienne, lus
        assert lus["F5"]["note"] == A_RELIRE and reprendre_absents() == 0 and [x["id"] for x in a_approfondir()] == ["F1"], lus  # panne du web : F5 repris demain ; F1 « Probable » suit son chemin
    for fait, page, absents in (("Installer npx -y @auteur/serveur-code", "npx -y @auteur/serveur", ["@auteur/serveur-code"]), ("Installer @auteur/serveur.", "npm i `@Auteur/serveur`", []),
                                ("Dossier : /data/com.jeu.app.patch/files", "/data/com.jeu.app/files", ["com.jeu.app.patch"]), ('href="/icone-32.png", www.site.sh, /nom_du_skill', "rien", []), ("Identifiant com.jeu.app.patch", "com.jeu.app", ["com.jeu.app.patch"]), ("Identifiant com.jeu.app", "com.jeu.app.patch", ["com.jeu.app"]),
                                ("/say, /seed et /fly", "Commandes : say, /fly.", ["/seed"]), ("Une commande (ex : /seed)", "rien", []), ("Coût entrée/sortie, 24/7, et/ou", "rien", []), ("Voir https://a.b.fr/x", "rien", []), ("Le réglage server.max.players vaut 20", "server:\n  max:\n    players: 20", []), ("org.bukkit.Bukkit.getServer", "import org.bukkit.Bukkit; Bukkit.getServer()", []), ("5 € /trimestre, 2 $ /token, 3 /semaines, 4 /user", "rien", []),
                                ("20 $/mois, 100 €/an, 5 Go /min, 3 essais (/jour), a.k.a. X, (p. ex. /seed)", "rien", [])):
        assert qwen_tri.noms_absents(fait, page) == absents, (fait, qwen_tri.noms_absents(fait, page))
    assert qwen_tri.noms_absents("La doc est sur docs.site.io", "rien", "https://docs.site.io/x") == []
    test_panne()
    print("qwen_verif.py : test ok")


def test_panne():
    """Moteur tombé : l'erreur remonte et le lot reprendra au même fait ; réponse trop lente ou refusée : ce fait seulement."""
    import tempfile
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(CYCLE_DONNEES=d, CYCLE_ANALYSES=d, CYCLE_REGLAGES=str(Path(d, "reglages.json")))
        Path(d, "reglages.json").write_text("{}", encoding="utf-8")
        fait = {"theme": "srv", "sujet": "Mem0", "texte": "Mem0 garde la mémoire.", "type": "outil", "source": {"video": "v", "url": "u"}, "statut": "non_verifie", "preuve": "", "note": ""}
        for e, remonte in ((urllib.error.URLError(ConnectionRefusedError()), True), (ConnectionResetError(), True), (TimeoutError(), False), (urllib.error.URLError(TimeoutError()), False), (urllib.error.HTTPError("u", 503, "x", None, None), True), (urllib.error.HTTPError("u", 400, "x", None, None), False), (ValueError(), False)):
            with patch.object(qwen_tri, "brut", side_effect=e):
                try:
                    assert utile("srv", "a", "b", "c") is False and not remonte, e
                except OSError:
                    assert remonte, e
                with patch.object(qwen_doc, "lire_page", lambda url, *a: ("page", url)), patch.object(sys.modules[__name__], "passage_sens", lambda t, f: t):  # même règle pour la lecture d'une page
                    try:
                        r = chercher_preuves("srv", {**fait, "note": ""}, fait, [], pages=["https://docs.papermc.io/x"]) if isinstance(e, OSError) else None
                        assert not remonte and (r is None or r["statut"] == "non_verifie"), e
                    except OSError:
                        assert remonte, e


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
