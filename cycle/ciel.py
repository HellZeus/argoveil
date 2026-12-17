"""Étape « Ciel du savoir » : place les nouveaux faits (ciel_places.py, avec le Python du moteur qui a numpy), puis Qwen nomme les sous-sujets.
Sans cette étape, la page marche quand même : les étoiles sont posées simplement, sujet par sujet (chercher.ciel)."""
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
import qwen_tri  # noqa: E402
import sens  # noqa: E402

CONSIGNE = """Tu donnes un nom court, en français, à un groupe d'informations qui parlent de choses proches.
Le nom sert de titre dans une liste : 1 à 4 mots, précis, compris par un débutant, sans phrase ni point.
Choisis ce que la plupart des informations ont en commun, pas le détail d'une seule. Garde tel quel le nom d'un logiciel s'il revient partout.
N'utilise pas un nom déjà pris, ni le nom du sujet général seul.
Réponds en JSON : {"nom": "..."}"""
FORME = {"type": "json_object", "schema": {"type": "object", "required": ["nom"], "properties": {"nom": {"type": "string", "minLength": 2, "maxLength": 34}}}}


def fichier():
    return C.base() / "ciel_places.json"


def panne():
    return C.base() / "ciel_panne.txt"


def lire():
    try:
        return json.loads(fichier().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def actuels():
    return [f for f in C.lire(C.base() / "faits.jsonl") if f.get("id") and f.get("texte") and not f.get("remplace_par")]


def sans_nom(p):
    return [(t, s) for t in p.get("themes", []) if len(t["sous"]) > 1 for s in t["sous"] if not s.get("nom")]


def reste():
    """Faits sans place et sous-sujets sans nom. Zéro si le calcul a échoué aujourd'hui : nouvel essai demain."""
    if panne().exists() and panne().read_text(encoding="utf-8") == str(date.today()):
        return 0
    p = lire()
    sujets, etoiles = [t["nom"] for t in p.get("themes", [])], p.get("etoiles", {})
    return sum(f["id"] not in etoiles or sujets[etoiles[f["id"]][2]] != f.get("theme", "divers") for f in actuels()) + len(sans_nom(p))


def placer():
    """Vrai si le calcul a marché."""
    python = C.nv().parent.parent / ".venv" / "Scripts" / "python.exe"
    r = subprocess.run([str(python), "-I", str(Path(__file__).with_name("ciel_places.py")), str(C.base())], stderr=subprocess.PIPE,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) if python.is_file() else None
    if r and r.returncode == 0:
        return True
    print(r.stderr.decode("utf-8", "replace")[-2000:] if r else f"Python du moteur introuvable : {python}", file=sys.stderr)
    C.ecrire_atomique(panne(), str(date.today()))
    return False


def nommer(url, suivi):
    p, faits = lire(), {f["id"]: f for f in actuels()}

    def un(ts):
        t, s = ts
        pris = [x["nom"] for x in t["sous"] if x.get("nom")]
        lignes = "\n".join(f"- {faits[i].get('sujet', '')} : {faits[i]['texte'][:160]}" for i in s["exemples"] if i in faits)
        rep = qwen_tri.brut(url, f"Sujet général : {t['nom'].replace('-', ' ')}\nMots fréquents : {s['mots']}\nNoms déjà pris : {', '.join(pris) or 'aucun'}\n\n{lignes}", CONSIGNE, FORME)
        try:
            return " ".join(str(json.loads(rep)["nom"]).split()).strip(" .\"«»")
        except (ValueError, KeyError, TypeError):
            return ""

    for (t, s), nom in qwen_tri.en_parallele(un, sans_nom(p)):
        deja = {x["nom"].lower() for x in t["sous"] if x.get("nom")}
        s["nom"] = s["mots"] if not nom or nom.lower() in deja else nom[0].upper() + nom[1:]
        C.ecrire_atomique(fichier(), json.dumps(p, ensure_ascii=False, separators=(",", ":")))  # arrêt au milieu : les noms déjà donnés restent
        suivi.fait(f"{t['nom'].replace('-', ' ')} : {s['nom']}")


def passage():
    suivi = C.Suivi("ciel", 1)
    if reste():
        suivi.en_cours("Place les étoiles")
        if url := sens.serveur():  # les derniers faits n'ont pas encore d'empreinte de sens
            try:
                sens.vecteurs_faits(url, actuels())
            except (OSError, ValueError, KeyError):
                pass  # modèle en panne : le calcul se sert de ce qui existe
            sens.fermer()
        if placer():
            panne().unlink(missing_ok=True)
            suivi.etat["total"] += len(a := sans_nom(lire()))
            suivi.fait("Étoiles placées")
            if a:
                proc, url = qwen_tri.demarrer()
                try:
                    nommer(url, suivi)
                finally:
                    proc.kill()
                    proc.wait(timeout=30)
    suivi.fin()
