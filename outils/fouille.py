"""Fouille avant chaque envoi : aucune donnée personnelle, clé ou adresse privée dans les fichiers publiés.

  python -I outils/fouille.py            fouille les fichiers que git publierait ; code 1 si quelque chose est trouvé
  python -I outils/fouille.py test       contrôle rapide

Les mots propres à l'auteur (nom, pseudo, dossiers) ne sont pas écrits ici : ils se mettent dans un fichier hors du
dépôt, un par ligne, donné par la variable FOUILLE_MOTS. Sans ce fichier, la fouille refuse de conclure.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
MOTIFS = {
    "adresse privée": r"\b(?:192\.168|10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b|\b192\.168\.\d{1,3}\b",
    "adresse e-mail": r"\b[\w.+-]+@[\w-]+\.(?:com|fr|net|org|io)\b",
    "webhook": r"discord(?:app)?\.com/api/webhooks/\d",
    "clé": r"\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,})",
    "dossier personnel": r"[A-Za-z]:[\\/]+Users[\\/]+(?!Public\b)\w+",
}

# Bibliothèques d'autres auteurs : leur adresse fait partie de la mention de droits, à garder. Le reste y est fouillé aussi.
TIERS = "cycle/bibliotheques/"


def fouiller(texte, mots=()):
    trouves = [(n, m.start()) for n, motif in MOTIFS.items() for m in re.finditer(motif, texte)]
    bas = texte.lower()
    return trouves + [("mot de l'auteur", bas.index(m.lower())) for m in mots if m.lower() in bas]


def fichiers():
    r = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=RACINE, capture_output=True, check=True)
    return [RACINE / n for n in r.stdout.decode("utf-8").split("\0") if n and (RACINE / n).is_file()]


def main():
    liste = os.environ.get("FOUILLE_MOTS", "")
    if not liste or not Path(liste).is_file():
        print("FOUILLE_MOTS doit donner le fichier des mots de l'auteur (hors du dépôt).")
        return 1
    mots = [m.strip() for m in Path(liste).read_text(encoding="utf-8").splitlines() if m.strip()]
    tous, mauvais = fichiers(), 0
    for p in tous:
        texte = str(p.relative_to(RACINE)) + "\n" + p.read_bytes().decode("utf-8", "replace")
        if p.relative_to(RACINE).as_posix() == "app/version.json":  # l'adresse du dépôt public est permise ici, et seulement ici (choix du 17/12/2026)
            texte = re.sub(r'"depot": "[\w.-]+/[\w.-]+"', '"depot": ""', texte)
        tiers = p.relative_to(RACINE).as_posix().startswith(TIERS)
        for quoi, ou in fouiller(texte, mots):
            if tiers and quoi == "adresse e-mail":
                continue
            mauvais += 1
            print(f"{p.relative_to(RACINE)}, ligne {texte.count(chr(10), 0, ou)} : {quoi}")  # la valeur n'est pas affichée
    print(f"{len(tous)} fichiers fouillés, {mauvais} problème(s)")
    return 1 if mauvais or not tous else 0


def test():
    assert [n for n, _ in fouiller("hôte 192." + "168.1.20")] == ["adresse privée"] * 1
    assert fouiller("moi" + "@exemple.fr") and fouiller("C:" + "\\Users\\jean\\x") and fouiller("ghp_" + "a" * 30)
    assert fouiller("Bonjour Zoé", ["zoé"]) and not fouiller("version 1.21.4 sur 127.0.0.1:8771, voir github.com/a/b")
    print("test ok")


if __name__ == "__main__":
    sys.exit(test() if sys.argv[1:] == ["test"] else main())
