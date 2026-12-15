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


def chiffres(t):
    """Nombres d'un texte. « 238 609 311 » = « 238,609,311 » ; « 0,05 » = « 0.05 »."""
    t = re.sub(r"(?<![\d.,])([1-9]\d{0,2})((?:[ \u00a0\u202f]\d{3})+|(?:,\d{3})+)(?!\d)",
               lambda m: m[1] + re.sub(r"\D", "", m[2]), str(t))
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)*", t)}


def consigne():
    b = C.buts()
    liste = "\n".join(f"- {t} : {but}" for t, but in b.items()) or "- (aucun but précisé)"
    return CONSIGNE.replace("@BUTS@", liste).replace("@THEMES@", "|".join([*b, "divers"]))


def demarrer():
    """Lance llama-server sur un port libre ; renvoie (processus, url). Arrêt : proc.kill()."""
    modele = C.reglages().get("modele_gguf") or MODELE_SECOURS
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    cmd = [str(C.nv() / "bin" / "llama-server.exe"), "-m", str(C.nv() / "models" / modele),
           "--host", "127.0.0.1", "--port", str(port), "-ngl", "99", "-fa", "on", "-c", "16384", "-np", "1",
           "--reasoning", "off", "--jinja", "-lv", "0"]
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
    return lire_reponse(brut(url, texte, consigne_ or consigne(), LIMITE))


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
    for md in fichiers:
        suivi.en_cours(md.stem)
        texte = md.read_text(encoding="utf-8", errors="replace")
        lien = next((l.split("](")[1].rstrip(")") for l in texte.splitlines()[:5] if "](" in l), "")
        faits, notions = [], []
        for i in range(0, len(texte), MORCEAU):
            f, no = demander(serveur, texte[i:i + MORCEAU])
            faits += f
            notions += no
        if faits or notions:
            C.ecrire_atomique(C.base() / "candidats" / f"{md.stem}.json", json.dumps(
                {"video": md.stem, "url": lien, "faits": faits, "notions": notions}, ensure_ascii=False, indent=1))
        C.ajouter_ligne(fichier_fait(), md.stem)  # en dernier : un arrêt avant refait seulement cette analyse
        suivi.fait(f"{md.stem}  {len(faits)} faits, {len(notions)} notions")
    suivi.fin()
    return len(fichiers)
