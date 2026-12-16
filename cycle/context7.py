"""Dernier recours de la vérification, seulement si la personne l'a permis dans ses réglages ("context7": true) :
Context7 indique les pages de documentation d'un logiciel quand la recherche web n'a rien confirmé. Il ne sert qu'à TROUVER la page : ses textes sont parfois des
résumés, c'est la vraie page qui est lue et jugée par qwen_verif. Sans compte ni clé : 200 questions par mois, comptées
par Context7 lui-même (en-tête Ratelimit-Remaining). Envoyé : le nom du logiciel et une courte question en anglais.
"""
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
import qwen_tri  # noqa: E402

# base\\context7.json : {"bloque_jusqu": heure, "reste": n, "biblio": {logiciel: identifiant ou ""}}
RESERVE = 5


def fichier_etat():
    return C.base() / "context7.json"


_verrou = threading.Lock()
CONSIGNE = """On te donne un fait technique à prouver. Dis dans la documentation de QUEL logiciel, plugin ou outil NOMMÉ on le trouverait.
"logiciel" : son nom exact et court (« Claude Code », « PaperMC », « MythicMobs ») ; "" si aucun logiciel précis n'est en cause,
ou si le fait est une étape de construction, un prix, une statistique, une opinion ou une annonce.
Pour une commande qui installe ou ajoute un outil, donne le nom de L'OUTIL INSTALLÉ, pas celui du programme qui l'installe.
Sers-toi du thème : dans « outils-ia », un mod ou un plugin est pour Claude Code ; dans « minecraft- », c'est pour le serveur PaperMC.
"question" : 3 à 10 mots EN ANGLAIS, avec les noms exacts de la commande, du réglage ou de la fonction.
Aucun nom de personne ni d'information privée.
Réponds en JSON seulement : {"logiciel": "...", "question": "..."}"""


def lire_etat():
    try:
        return {"bloque_jusqu": 0, "reste": None, "biblio": {}, **json.loads(fichier_etat().read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return {"bloque_jusqu": 0, "reste": None, "biblio": {}}


def appel(chemin, etat, **parametres):
    """Texte de la réponse, ou "" si la limite du mois est atteinte (plus aucun appel avant la remise à zéro)."""
    if time.time() < etat["bloque_jusqu"]:
        return ""
    req = urllib.request.Request(f"https://context7.com/api/v2/{chemin}?{urllib.parse.urlencode(parametres)}",
                                 headers={"User-Agent": "python-urllib"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            entetes, texte = r.headers, r.read(2_000_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code != 429:
            raise
        entetes, texte = e.headers, ""
        etat["bloque_jusqu"] = time.time() + 3600
    reste, fin = entetes.get("Ratelimit-Remaining"), entetes.get("Ratelimit-Reset")
    if reste is not None and reste.isdigit():
        etat["reste"] = int(reste)
        if int(reste) <= RESERVE:
            etat["bloque_jusqu"] = max(int(fin or 0), time.time() + 3600)
    return texte


def choisir(resultats, logiciel):
    """Identifiant de la meilleure documentation qui porte le nom du logiciel ; "" si aucune (DeepWiki écarté : écrit par une IA)."""
    net = lambda t: re.sub(r"[^a-z0-9]", "", str(t).lower())  # noqa: E731
    nom = net(logiciel)
    bons = [r for r in resultats if nom and nom in net(r.get("title")) + " " + net(r.get("id"))
            and "deepwiki" not in r.get("id", "") and (r.get("trustScore") or 0) >= 7]
    # nom dans le titre d'abord : « PaperMC » donnait /papermc/folia, un autre logiciel du même éditeur
    return max(bons, key=lambda r: (nom in net(r.get("title")), r.get("benchmarkScore") or 0))["id"] if bons else ""


def pages(serveur, f):
    """{adresse: texte donné par Context7} des pages de documentation qui parlent du fait, les plus officielles d'abord ; {} si rien.
    Ce texte sert seulement à retrouver le bon passage dans la vraie page."""
    if C.reglages().get("context7") is not True:
        return {}
    if f.get("type") not in ("outil", "astuce", "chiffre") or time.time() < lire_etat()["bloque_jusqu"]:
        return {}
    try:
        d = json.loads(qwen_tri.brut(serveur, f"Thème : {f.get('theme', '')}\nFait : {f.get('sujet', '')} : {f.get('texte', '')}", CONSIGNE))
        logiciel, question = str(d.get("logiciel") or "").strip()[:60], str(d.get("question") or "").strip()[:150]
        if not logiciel or not question:
            return {}
        with _verrou:  # 2 faits vérifiés à la fois : le compteur reste juste
            etat = lire_etat()
            try:
                cle = logiciel.lower()
                if cle not in etat["biblio"]:
                    rep = appel("libs/search", etat, libraryName=logiciel, query=question)
                    if not rep:
                        return {}
                    etat["biblio"][cle] = choisir(json.loads(rep).get("results", []), logiciel)
                texte = appel("context", etat, libraryId=etat["biblio"][cle], query=question) if etat["biblio"][cle] else ""
            finally:
                C.ecrire_atomique(fichier_etat(), json.dumps(etat, ensure_ascii=False, indent=1))
    except (OSError, ValueError, AttributeError):
        return {}
    blocs = {}
    for bloc in re.split(r"\n-{20,}\n", texte):
        if m := re.search(r"^Source: (https://\S+)", bloc, re.M):
            blocs.setdefault(m[1].split("#")[0], bloc.replace(m[0], "").strip())  # le 1er bloc d'une page est le plus proche de la question
    return dict(sorted(blocs.items(), key=lambda b: ("officielle", "reconnue", "autre").index(C.niveau(b[0], f))))
