"""Rapport lisible avant partage. Seuls des messages et des champs connus en sortent."""
import os
import re
import stat
import sys
from pathlib import Path


ETAPES = {
    "Analyse des vidéos": "Analyse des vidéos",
    "Tri par Qwen": "Tri des informations",
    "Vérification par Qwen": "Vérification des informations",
    "Ciel du savoir": "Ciel du savoir",
    "Actualité du jour": "Actualité du jour",
    "Pages web": "Lecture des pages web",
    "Demandes de ton IA": "Demandes de ton IA",
    "Recherche poussée": "Recherche poussée",
    "Recherche de vidéos": "Recherche de vidéos",
    "Suivi des projets GitHub": "Suivi des projets GitHub",
    "Revérification des vieux faits": "Nouvelle vérification des informations",
}
RESTES = {
    "tri": "Informations à trier", "verif": "Informations à vérifier",
    "ciel": "Ciel du savoir", "veille": "Actualité du jour", "pages": "Pages à lire",
    "questions": "Demandes à traiter", "approfondir": "Recherches poussées",
    "recherche": "Recherches de vidéos", "depots": "Projets à suivre",
    "bouge": "Vérifications prioritaires", "revoir": "Informations à vérifier de nouveau",
}
ERREURS = {
    "PermissionError": "Accès refusé",
    "FileNotFoundError": "Fichier introuvable",
    "OSError": "Erreur de lecture ou d’écriture",
    "TimeoutError": "Délai dépassé",
    "TimeoutExpired": "Délai dépassé",
    "JSONDecodeError": "Fichier de données illisible",
    "OperationalError": "Erreur de la base de données",
    "MemoryError": "Mémoire insuffisante",
    "RuntimeError": "Une opération s’est arrêtée",
}
DATE = r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}"
CARTE = re.compile(
    r"(?:NVIDIA )?(?:GeForce )?((?:RTX|GTX|GT) [0-9]{3,4}(?: Ti)?(?: SUPER)?"
    r"(?: Laptop GPU)?|RTX A[0-9]{4}|Quadro (?:RTX |[PKMT])?[0-9]{3,4})"
)


def description(phrase):
    """La phrase de la personne, sans ce qui ressemble à un chemin, une adresse ou une clé. Elle relit avant de partager."""
    texte = re.sub(r"(?:\b[a-z]:[\\/]|\\\\|(?<!\S)~?/\w).*", "…", " ".join(phrase[:300].split()), flags=re.I)  # un chemin peut avoir des espaces
    return re.sub(r"\S*(?:://|www\.|@)\S*|\S+\.\w{2,}/\S*|(?:[0-9]{1,3}\.){3}[0-9]{1,3}|\S*::\S*|\S*_\S*|\b[\w-]{25,}\b", "…", re.sub(r"\+?\d(?:[ ./()-]{0,2}\d){7,}", "…", texte))  # numéros de téléphone


def journal_net(ligne):
    m = re.fullmatch(rf"({DATE}) (.+)", ligne)
    if not m:
        return None
    date, texte = m.groups()
    if texte in ("reprise", "réglages enregistrés", "banc d'essai terminé", "moteur vidéo installé et contrôlé"):
        return f"{date}  {texte.capitalize()}"
    if m := re.fullmatch(r"début : (.+)", texte):
        etape = ETAPES.get(m[1])
        return f"{date}  Début de l’étape « {etape} »" if etape else None
    if m := re.fullmatch(r"fin : (.+) \(code (-?[0-9]{1,10})\)", texte):
        etape = ETAPES.get(m[1])
        return f"{date}  Fin de l’étape « {etape} », code {m[2]}" if etape else None
    if m := re.fullmatch(r"panne : (.+) s'est arrêtée ([0-9]{1,5}) fois de suite \(détail dans erreurs\.log\)", texte):
        etape = ETAPES.get(m[1])
        return f"{date}  Arrêts de l’étape « {etape} » : {m[2]}" if etape else None
    if m := re.fullmatch(r"([0-9]{1,8}) vidéo\(s\) ajoutée\(s\) à la file", texte):
        return f"{date}  Vidéos ajoutées à la file : {m[1]}"
    if m := re.fullmatch(r"erreur du travailleur : ([A-Za-z]+)(?: .*)?", texte):
        if m[1] in ERREURS:
            return f"{date}  {ERREURS[m[1]]}"
    return None


def erreur_nette(ligne):
    if m := re.fullmatch(r'  File "[^"\r\n]+", line ([0-9]{1,7})(?:, in [^\r\n]+)?', ligne):
        return f"Fichier …, ligne {m[1]}"
    if m := re.fullmatch(r"(?:(?:sqlite3|json\.decoder|subprocess)\.)?([A-Za-z]+)(?::.*)?", ligne):
        return ERREURS.get(m[1])
    return None


def dernieres(chemin, nettoyer):
    """Lit les dernières lignes du journal sans suivre de lien et sans renvoyer le texte brut."""
    try:
        info = chemin.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or getattr(info, "st_file_attributes", 0) & 0x400:
            return []
        with chemin.open("rb") as f:
            debut = max(0, f.seek(0, os.SEEK_END) - 65536)
            f.seek(debut)
            lignes = f.read(65536).decode("utf-8", errors="replace").split("\n")
        return [s for l in lignes[bool(debut):] if (s := nettoyer(l.rstrip("\r")))][-8:]
    except OSError:
        return []


def nombre(x):
    return str(x) if type(x) is int and 0 <= x <= 10**9 else "inconnu"


def memoire(x):
    if type(x) in (int, float) and 0 < x <= 65536:
        return f"{x:g}".replace(".", ",") + " Go"
    return "inconnue"


def produire(donnees, phrase, version, machine, etape, restes, file):
    d = Path(donnees)
    version = version if isinstance(version, str) and re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4}){2}", version) else "inconnue"
    win = sys.getwindowsversion() if sys.platform == "win32" else None
    systeme = f"{win.major}.{win.minor}.{win.build}" if win else "inconnue"
    texte = [f"Argoveil {version}", f"Version de Windows : {systeme}", "", f"Problème : {description(phrase)}", ""]
    cartes = machine.get("gpu") or []
    for carte in cartes[:8]:
        modele = CARTE.fullmatch(str(carte.get("nom", "")))
        nom = f"NVIDIA {modele[1]}" if modele else "NVIDIA, modèle inconnu"
        texte.append(f"Carte graphique : {nom}, mémoire : {memoire(carte.get('vram_go'))}")
    if not cartes:
        texte.append("Carte graphique et mémoire de la carte : inconnues")
    texte.append(f"Mémoire de l’ordinateur : {memoire(machine.get('ram_go'))}")
    texte.extend(("", f"Étape en cours : {ETAPES.get(etape, 'aucune étape active')}",
                  f"Vidéos à analyser : {nombre(file.get('a_faire'))}",
                  f"Vidéos terminées : {nombre(file.get('fini'))}",
                  f"Vidéos en échec : {nombre(file.get('erreurs'))}"))
    texte.extend(f"{titre} : {nombre(restes[cle])}" for cle, titre in RESTES.items() if cle in restes)
    texte.extend(("", "Derniers messages utiles",
                  *(dernieres(d / "journal.log", journal_net) or ["Aucun message utilisable."]),
                  "", "Dernières erreurs utiles",
                  *(dernieres(d / "erreurs.log", erreur_nette) or ["Aucune erreur utilisable."])))
    return "\n".join(texte) + "\n"


def test():
    from tempfile import TemporaryDirectory
    pieges = (
        "nom d’utilisateur à masquer", "nom du PC à masquer", r"C:\exemple\privé.txt",
        r"\\poste\partage\dossier", "/home/exemple/privé.txt", "https://youtu.be/abcd1234xyz",
        "exemple.invalid/page", "sujet confidentiel", "but confidentiel", "question confidentielle ?",
        "texte confidentiel d’un fait", "clé secrète sk_exemple", "192.0.2.77", "2001:db8::77",
        "personne@exemple.invalid",
    )
    date = "2026-12-17 01:02:03"
    for secret in pieges:
        assert journal_net(f"{date} vidéo finie : {secret}") is None
        assert journal_net(f"{date} début : Tri par Qwen {secret}") is None
        assert journal_net(f"{date} erreur du travailleur : OSError {secret}") == f"{date}  Erreur de lecture ou d’écriture"
        assert erreur_nette(f"OSError: {secret}") == "Erreur de lecture ou d’écriture"
        assert erreur_nette(secret) is None
    assert description("Appelle 0499 12 34 56 ou +32 (0)2/123.45.67 : RTX 2080, code 12") == "Appelle … ou … : RTX 2080, code 12"
    assert description("Argoveil se bloque / plante à l'ouverture.") == "Argoveil se bloque / plante à l'ouverture."
    for secret in pieges[2:7] + pieges[11:]:
        net = description(f"Argoveil se bloque avec {secret}")
        assert net.startswith("Argoveil se bloque avec ") and secret not in net and "…" in net, net
    assert erreur_nette(r'  File "C:\exemple\privé.txt", line 14, in exemple') == "Fichier …, ligne 14"
    assert erreur_nette("PermissionError") == "Accès refusé"
    with TemporaryDirectory() as dossier:
        d = Path(dossier)
        (d / "journal.log").write_text(f"{date} début : Tri par Qwen\n{date} vidéo finie : {pieges[0]}", encoding="utf-8")
        (d / "erreurs.log").write_text(f"OSError: {pieges[2]}", encoding="utf-8")
        machine = {"gpu": [{"nom": "NVIDIA GeForce RTX 2080 Ti", "vram_go": 11},
                           {"nom": f"NVIDIA RTX 9000 {pieges[1]}", "vram_go": 8}], "ram_go": 32}
        rapport = produire(d, "Argoveil se bloque", "0.5.0", machine, "Tri par Qwen",
                          {"tri": 3, "video_question": pieges[5]}, {"a_faire": 2})
        assert "RTX 2080 Ti, mémoire : 11 Go" in rapport and "Mémoire de l’ordinateur : 32 Go" in rapport
        assert "Informations à trier : 3" in rapport and "Vidéos à analyser : 2" in rapport
        assert "Début de l’étape" in rapport and "Erreur de lecture ou d’écriture" in rapport
        assert all(secret not in rapport for secret in pieges)
    print("test rapport ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
