"""Étape « Ciel du savoir » : classe les faits, place les étoiles, puis nomme les sous-sujets."""
import json
import re
import subprocess
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import categories as A  # noqa: E402
import connaissances as C  # noqa: E402
import documents  # noqa: E402
import qwen_tri  # noqa: E402
import sens  # noqa: E402

CONSIGNE = """Donne un nom court et précis, en français simple, à ce groupe d'informations.
Choisis le point commun à la plupart des informations.
Dans « jeu », écris le jeu vidéo dont parle le groupe (Minecraft, Roblox…), ou rien s'il y en a plusieurs ou aucun. Ne répète pas le jeu dans « nom ».
Choisis un sujet différent de tous les titres déjà pris. Un synonyme, un pluriel ou des mots dans un autre ordre comptent comme le même titre.
Évite le nom de la catégorie seule. Si tu ne trouves pas de nom différent, rends un nom vide.
Réponds avec un objet JSON qui contient les clés « jeu » et « nom »."""
FORME = {"type": "json_object", "schema": {"type": "object", "required": ["jeu", "nom"], "properties": {"jeu": {"type": "string", "maxLength": 20}, "nom": {"type": "string", "maxLength": 34}}}}


def fichier():
    return C.base() / "ciel_places.json"


def panne():
    return C.base() / "ciel_panne.txt"


def panne_du_jour():
    return panne().exists() and panne().read_text(encoding="utf-8") == str(date.today())


def lire():
    return A.lire_places(C.base())


def faits_publics():
    return [f for f in C.lire(C.base() / "faits.jsonl") if isinstance(f, dict) and f.get("id") and f.get("texte")]


def sans_nom(p):
    return [(t, n, s) for t in p.get("themes", []) if len(t["sous"]) > 1
            for n, s in enumerate(t["sous"], 1) if not s.get("nom")]


def sans_place(faits, classement, p):
    return sum(A.position(p, f["id"], classement.get(f["id"], "divers")) is None for f in faits)


def reste():
    """Compte le classement même si le calcul des places doit attendre demain."""
    publics, classement = faits_publics(), A.lire(C.base())
    a_ranger = A.sans_categorie(publics + documents.faits(C.donnees()), classement)
    if panne_du_jour():
        return len(a_ranger)
    p = lire()
    ids = {f["id"] for f in a_ranger}
    actifs = [f for f in publics if not f.get("remplace_par") and f["id"] not in ids]
    return len(a_ranger) + sans_place(actifs, classement, p) + len(sans_nom(p))


def placer():
    """Vrai si le calcul a marché."""
    python = C.nv().parent.parent / ".venv" / "Scripts" / "python.exe"
    r = subprocess.run([str(python), "-I", str(Path(__file__).with_name("ciel_places.py")), str(C.base())], stderr=subprocess.PIPE,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) if python.is_file() else None
    if r and r.returncode == 0:
        return True
    print("Le calcul du ciel a échoué." if r else "Le Python du moteur vidéo est introuvable.", file=sys.stderr)
    C.ecrire_atomique(panne(), str(date.today()))
    return False


def cle_nom(nom):
    texte = "".join(c for c in unicodedata.normalize("NFD", nom.casefold()) if not unicodedata.combining(c))
    return sorted(m.rstrip("sx") or m for m in re.findall(r"[a-z0-9]+", texte))


def nommer(url, suivi, p, faits):
    faits = {f["id"]: f for f in faits}
    for t, n, s in sans_nom(p):
        categorie = A.NOMS[t["nom"]]
        pris = [x["nom"] for x in t["sous"] if x.get("nom")]
        lignes = "\n".join(f"- {faits[i].get('sujet', '')} : {faits[i]['texte'][:160]}" for i in s["exemples"] if i in faits)
        texte = f"Catégorie : {categorie}\nMots fréquents : {s['mots']}\nTitres déjà pris : {', '.join(pris) or 'aucun'}\n\n{lignes}"
        try:
            rep = json.loads(qwen_tri.brut(url, texte, CONSIGNE, FORME))
            jeu, nom = (" ".join(str(rep.get(k) or "").split()).strip(" .:\"«»") for k in ("jeu", "nom"))
            if t["nom"] == "jeux-video" and nom and jeu and jeu.casefold() not in nom.casefold():
                nom = f"{jeu} : {nom[0].lower() if nom[1:2].islower() else nom[0]}{nom[1:]}"
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            nom = ""
        cle = cle_nom(nom)
        if (2 <= len(nom) <= 56 and cle and not re.fullmatch(r"groupe \d+", nom.casefold())
                and cle not in [cle_nom(x) for x in [categorie, *pris]]):
            s["nom"] = nom[0].upper() + nom[1:]
        else:
            s["nom"] = s["mots"] if cle_nom(s["mots"]) not in [cle_nom(x) for x in pris] else f"Groupe {n}"
        C.ecrire_atomique(fichier(), json.dumps(p, ensure_ascii=False, separators=(",", ":")))
        suivi.fait(f"{categorie} : {s['nom']}")


def passage():
    publics, classement = faits_publics(), A.lire(C.base())
    actifs = [f for f in publics if not f.get("remplace_par")]
    a_ranger = A.sans_categorie(publics + documents.faits(C.donnees()), classement)
    suivi = C.Suivi("ciel", (len(a_ranger) + A.TAILLE - 1) // A.TAILLE)
    if a_ranger:
        suivi.en_cours("Range les faits par catégorie")
        proc, url = qwen_tri.demarrer()
        try:
            for n in A.ranger(C.base(), url, a_ranger, classement):
                suivi.fait(f"{n} faits rangés")
        finally:
            proc.kill()
            proc.wait(timeout=30)

    p = lire()
    if not panne_du_jour() and sans_place(actifs, classement, p):
        suivi.etat["total"] += 1
        suivi.en_cours("Place les étoiles")
        if url := sens.serveur():
            try:
                sens.vecteurs_faits(url, actifs)
            except (OSError, ValueError, KeyError):
                pass
            finally:
                sens.fermer()
        if not placer():
            suivi.fin()
            return
        panne().unlink(missing_ok=True)
        p = lire()
        suivi.fait("Étoiles placées")
    a_nommer = sans_nom(p)
    if a_nommer and not panne_du_jour():
        suivi.etat["total"] += len(a_nommer)
        suivi.en_cours("Nomme les sous-sujets")
        proc, url = qwen_tri.demarrer()
        try:
            nommer(url, suivi, p, actifs)
        finally:
            proc.kill()
            proc.wait(timeout=30)
    suivi.fin()
