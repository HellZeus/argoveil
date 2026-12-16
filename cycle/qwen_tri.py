"""Étape « tri » : Qwen (local, gratuit) lit les analyses finies et relève les faits utiles aux buts de la personne
et les notions citées sans être expliquées. Rien n'est « vérifié » ici (étape « verif »).
Sortie : base\\candidats\\<id>.json ; ids déjà triés dans base\\qwen_fait.txt.
Arrêt à tout moment : chaque analyse finie est écrite tout de suite (candidat atomique, puis son id), et sautée ensuite.
"""
import json
import re
import socket
import subprocess
import sys
import time
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402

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
CONSIGNE += PAS_VIDE


# 2e lecture : le texte de l'écran seul, pour les commandes et valeurs exactes manquées à la première
TITRE_ECRAN = "## Texte lu à l'écran"
MORCEAU_ECRAN = 14000  # la liste des faits déjà connus doit tenir à côté
EN_PLUS = """
CETTE FOIS, tu reçois seulement le TEXTE LU À L'ÉCRAN d'une vidéo déjà triée, et la liste des faits déjà connus
de cette vidéo. Relève uniquement les faits NOUVEAUX que ce texte apporte (commande exacte, chemin, réglage, valeur)
ou qui corrigent un fait connu (dis-le dans le texte : « Corrige : ... »). Ne redonne jamais un fait déjà connu.
Le texte à l'écran seul peut être un menu ou une interface sans intérêt : dans ce cas, réponds {"faits": [], "notions": []}."""


def chiffres(t):
    """Nombres d'un texte. « 238 609 311 » = « 238,609,311 » ; « 0,05 » = « 0.05 »."""
    t = re.sub(r"(?<![\d.,])([1-9]\d{0,2})((?:[ \u00a0\u202f]\d{3})+|(?:,\d{3})+)(?!\d)",
               lambda m: m[1] + re.sub(r"\D", "", m[2]), str(t))
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)*", t)}


def pourcents(t):
    """« 179 % » n'est pas confirmé par « 179 $ »."""
    return {n.replace(",", ".") + " %" for n in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:%|pour ?cent|per ?cent)", str(t), re.I)}


def consigne():
    b = C.buts()
    liste = "\n".join(f"- {t} : {but}" for t, but in b.items()) or "- (aucun but précisé)"
    return CONSIGNE.replace("@BUTS@", liste).replace("@THEMES@", "|".join([*b, "divers"]))


def paralleles():
    """Demandes envoyées à la fois au même serveur : 2 si la carte est assez grande (tri environ 2 fois plus rapide), sinon 1."""
    return 2 if C.grande_carte() else 1


def en_parallele(fonction, choses):
    """Résultats dans l'ordre, au fur et à mesure. Après un arrêt ou une erreur, rien de nouveau n'est lancé."""
    with ThreadPoolExecutor(paralleles()) as ex:
        attente, suite = deque(), iter(choses)
        try:
            while True:
                while len(attente) < paralleles() and (c := next(suite, None)) is not None:
                    attente.append((c, ex.submit(fonction, c)))
                if not attente:
                    return
                c, f = attente.popleft()
                yield c, f.result()
        finally:
            ex.shutdown(wait=True, cancel_futures=True)


def demarrer():
    """Lance llama-server sur un port libre ; renvoie (processus, url). Arrêt : proc.kill()."""
    modele = C.reglages().get("modele_gguf") or MODELE_SECOURS
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cmd = [str(C.nv() / "bin" / "llama-server.exe"), "-m", str(C.nv() / "models" / modele),
           "--host", "127.0.0.1", "--port", str(port), "-ngl", "99", "-fa", "on", "-c", str(16384 * paralleles()), "-np", str(paralleles()),
           "--reasoning", "off", "--jinja", "-lv", "0"]
    if "-MTP-" in modele:  # modèle avec tête de prédiction : environ 20 % de temps en moins, mêmes réponses
        cmd += ["--spec-type", "draft-mtp", "--spec-draft-n-max", "6"]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    url = f"http://127.0.0.1:{port}"
    debut = time.time()
    while time.time() - debut < 180:
        if proc.poll() is not None:
            raise RuntimeError("Qwen s'est arrêté au chargement")
        try:
            urllib.request.urlopen(url + "/health", timeout=1)
            return proc, url
        except Exception:
            time.sleep(1)
    proc.kill()
    raise TimeoutError("Qwen trop long à charger")


# Qwen recopiait parfois un tableau sans fin : la limite est imposée par le serveur (écrite dans la consigne, elle était ignorée)
LIMITE = {"type": "json_object", "schema": {"type": "object", "required": ["faits", "notions"], "properties": {
    "faits": {"type": "array", "maxItems": 25, "items": {"type": "object"}},
    "notions": {"type": "array", "maxItems": 10, "items": {"type": "object"}}}}}


def brut(url, texte, consigne_, forme=None):
    """Réponse JSON brute de Qwen (texte) ; réutilisée par qwen_doc et qwen_verif."""
    corps = {"messages": [{"role": "system", "content": consigne_}, {"role": "user", "content": texte}],
             "temperature": 0.2, "response_format": forme or {"type": "json_object"}, "max_tokens": 3000}
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps(corps).encode("utf-8"),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def demander(url, texte, consigne_=None):
    faits, notions = lire_reponse(brut(url, texte, consigne_ or consigne(), LIMITE))
    marquer_lecteur2(faits, texte)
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
    return [f for f in d.get("faits", []) if isinstance(f, dict) and f.get("texte")], \
           [n for n in d.get("notions", []) if isinstance(n, dict) and n.get("notion")]


def fichier_fait():
    return C.base() / "qwen_fait.txt"


def a_trier():
    deja = C.mots(fichier_fait()) | C.mots(C.base() / "traites.txt")
    return sorted((md for md in C.analyses().glob("*.md") if md.stem not in deja), key=lambda p: (p.stat().st_mtime, p.name))


def trier_paquet(serveur, maxi=40):
    """Trie au plus maxi analyses. Renvoie le nombre trié."""
    fichiers = a_trier()[:maxi]
    suivi = C.Suivi("tri", len(fichiers))
    (C.base() / "candidats").mkdir(exist_ok=True)

    def trier(md):
        suivi.en_cours(md.stem)
        texte = md.read_text(encoding="utf-8", errors="replace")
        lien = next((l.split("](")[1].rstrip(")") for l in texte.splitlines()[:5] if "](" in l), "")
        faits, notions = [], []
        for i in range(0, len(texte), MORCEAU):
            f, no = demander(serveur, texte[i:i + MORCEAU])
            faits += f
            notions += no
        ecran = texte.partition(TITRE_ECRAN + "\n")[2].partition("\n## ")[0].strip()
        for i in range(0, len(ecran), MORCEAU_ECRAN):
            deja = "\n".join(f"- {str(f['texte'])[:300]}" for f in faits[:40])
            f, no = demander(serveur, f"# Analyse vidéo {md.stem}\n\nFaits déjà connus de cette vidéo :\n{deja}\n\n"
                                      f"{TITRE_ECRAN}\n{ecran[i:i + MORCEAU_ECRAN]}", consigne() + EN_PLUS)
            faits += f
            notions += no
        return lien, faits, notions

    for md, (lien, faits, notions) in en_parallele(trier, fichiers):  # écritures ici, une à la fois
        if faits or notions:
            C.ecrire_atomique(C.base() / "candidats" / f"{md.stem}.json", json.dumps(
                {"video": md.stem, "url": lien, "faits": faits, "notions": notions}, ensure_ascii=False, indent=1))
        C.ajouter_ligne(fichier_fait(), md.stem)  # en dernier : un arrêt avant refait seulement cette analyse
        suivi.fait(f"{md.stem}  {len(faits)} faits, {len(notions)} notions")
    suivi.fin()
    return len(fichiers)
