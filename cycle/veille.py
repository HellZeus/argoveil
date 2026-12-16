"""Étape « veille » : une fois par jour, des pages récentes sur les mots que la personne suit (réglage « veille », {sujet: "mots, mots"}).
Chaque page devient une notion à lire (statut doc_a_lire avec son adresse) : l'étape « pages » la lit et la vérification suit, comme le reste.
Sans Qwen. La liste des pages est gardée dans base\\VEILLE.md. Panne d'internet : nouvel essai plus tard, le jour n'est pas noté."""
import json
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
from qwen_doc import VIDEO_SITES  # noqa: E402

PAR_JOUR, PAR_RECHERCHE, RECHERCHES = 6, 2, 6  # pages par sujet et par jour ; pages par recherche ; recherches par sujet
ATTENTE = 1800  # secondes avant un nouvel essai après une panne


def fichier():
    return C.base() / "veille.json"


def etat():
    try:
        return json.loads(fichier().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def mots_suivis(texte):
    return [m.strip()[:100] for m in str(texte).split(",") if m.strip()][:RECHERCHES]


def a_faire():
    """Sujets suivis, ni en pause ni déjà faits aujourd'hui."""
    faits, jour = etat(), date.today().isoformat()
    return [t for t, m in (C.reglages().get("veille") or {}).items() if mots_suivis(m) and C.actif(t)
            and faits.get(t, {}).get("jour") != jour and time.time() - faits.get(t, {}).get("essai", 0) > ATTENTE]


def passage():
    """Cherche pour chaque sujet suivi. Renvoie le nombre de pages ajoutées."""
    sujets, total = a_faire(), 0
    suivi = C.Suivi("veille", len(sujets))
    for theme in sujets:
        suivi.en_cours(theme)
        tous = C.lire(C.manques_fichier())
        deja, ajouts, pannes = {m.get("url") for m in tous}, [], 0
        for requete in mots_suivis(C.reglages()["veille"][theme]):
            try:
                res = C.recherche_web(requete, maxi=8, exclure=VIDEO_SITES, apres="7d", objectif=f"Pages écrites récentes sur : {requete}")
            except (OSError, ValueError, KeyError):
                pannes += 1
                continue
            neuves = []
            for r in res:
                url = str(r.get("url", ""))
                if url.startswith("http") and url not in deja and C.site(url) not in VIDEO_SITES and len(neuves) < PAR_RECHERCHE:
                    deja.add(url)
                    neuves.append({"titre": " ".join(str(r.get("title") or url).split())[:90], "url": url})
            ajouts += neuves
        ajouts, vu = ajouts[:PAR_JOUR], etat()
        if pannes and not ajouts:
            vu[theme] = {**vu.get(theme, {}), "essai": time.time()}
        else:
            jour = date.today().isoformat()
            C.ecrire_jsonl(C.manques_fichier(), tous + [
                {"theme": theme, "notion": a["titre"], "pourquoi": f"actualité du {jour}", "source": "veille",
                 "statut": "doc_a_lire", "videos": [], "date": jour, "url": a["url"]} for a in ajouts])
            if ajouts:
                C.ajouter_ligne(C.base() / "VEILLE.md", f"\n## {jour} : {theme}\n" + "\n".join(f"- {a['titre']} : {a['url']}" for a in ajouts))
            vu[theme] = {"jour": jour}
            total += len(ajouts)
        C.ecrire_atomique(fichier(), json.dumps(vu, ensure_ascii=False))  # en dernier : un arrêt avant refait ce sujet, sans page en double
        suivi.fait(f"{theme} : {len(ajouts)} page(s) à lire" + (f", {pannes} recherche(s) en panne" if pannes else ""))
    suivi.fin()
    return total
