"""Lecture et rangement des documents privés. Les fichiers d'origine restent dans donnees/documents_prives."""
import json
import math
import posixpath
import re
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4
from xml.etree import ElementTree as ET

import connaissances as C

LIMITE_FICHIER = 10_000_000
LIMITE_ARCHIVE = 64_000_000
LIMITE_MEMBRE = 12_000_000
LIMITE_TEXTE = 1_000_000
EXTENSIONS = {".docx", ".xlsx", ".pptx", ".pdf", ".txt", ".md"}
IDENTIFIANT = re.compile(r"[0-9a-f]{32}")
NOM_DOCUMENT = re.compile(r"[^\\/:<>\"|?*\x00-\x1f\x7f]{1,255}")
SUJET = re.compile(r"[a-z0-9-]{1,40}")
DECLARATION = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)
CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class Illisible(ValueError):
    """Le message peut être montré dans la fenêtre."""


def assembler(lignes, separateur="\n"):
    """Borne aussi le texte produit quand un tableau répète plusieurs fois la même longue cellule."""
    morceaux, taille = [], 0
    for ligne in lignes:
        if ligne:
            taille += len(ligne) + (len(separateur) if morceaux else 0)
            if taille > LIMITE_TEXTE:
                raise Illisible("Ce document contient trop de texte.")
            morceaux.append(ligne)
    return separateur.join(morceaux)


def propre(texte):
    return " ".join(texte.split())


def decoder_xml(brut):
    if brut.startswith((b"\xff\xfe", b"\xfe\xff")):
        texte = brut.decode("utf-16")
    elif brut.startswith(b"<\0"):
        texte = brut.decode("utf-16-le")
    elif brut.startswith(b"\0<"):
        texte = brut.decode("utf-16-be")
    else:
        texte = brut.decode("utf-8-sig")
    if "\0" in texte or DECLARATION.search(texte):
        raise Illisible("Ce document contient une déclaration XML interdite.")
    return texte


def archive(chemin):
    """Vérifie les tailles avant de lire, puis le contrôle d'intégrité de chaque membre."""
    parties = {}
    with zipfile.ZipFile(chemin) as z:
        infos = z.infolist()
        if (len(infos) > 2048 or sum(i.file_size for i in infos) > LIMITE_ARCHIVE
                or any(i.file_size > LIMITE_MEMBRE for i in infos)):
            raise Illisible("Ce document prend trop de place une fois ouvert.")
        if len({i.filename for i in infos}) != len(infos):
            raise Illisible("Ce document est abîmé.")
        for i in infos:
            if i.flag_bits & 1 or i.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                raise Illisible("Ce document est protégé ou son format est inhabituel.")
            with z.open(i) as entree:
                brut = entree.read(i.file_size + 1)
            if len(brut) != i.file_size:
                raise Illisible("Ce document est abîmé.")
            if i.filename.lower().endswith((".xml", ".rels")):
                parties[i.filename] = decoder_xml(brut)
    return parties


def xml(parties, nom):
    racine = ET.fromstring(parties[nom])
    # Les noms utiles sont communs aux deux versions d'Office Open XML.
    # Les attributs restent qualifiés, car une diapo a deux attributs « id ».
    for e in racine.iter():
        e.tag = e.tag.rsplit("}", 1)[-1]
    return racine


def attribut(e, nom, defaut=""):
    return next((v for k, v in e.attrib.items() if k.rsplit("}", 1)[-1] == nom), defaut)


def relations(parties, partie):
    dossier, nom = posixpath.split(partie)
    fichier = posixpath.join(dossier, "_rels", nom + ".rels")
    liens = {}
    for e in xml(parties, fichier).findall("Relationship"):
        if e.get("TargetMode", "").lower() == "external":
            continue
        cible = unquote(e.attrib["Target"], errors="strict")
        if ":" in cible or "\\" in cible or cible.startswith("//"):
            continue
        cible = posixpath.normpath(cible[1:] if cible.startswith("/") else posixpath.join(dossier, cible))
        if not cible.startswith("../") and cible in parties:
            liens[e.attrib["Id"]] = (cible, e.get("Type", "").rsplit("/", 1)[-1])
    return liens


def cible(element, liens, genre):
    ident = next((v for k, v in element.attrib.items() if k.endswith("/relationships}id")), "")
    nom, type_lien = liens[ident]
    if type_lien != genre:
        raise Illisible("Une partie de ce document est illisible.")
    return nom


def texte_noeuds(e):
    return propre("".join(n.text or "" for n in e.iter("t")))


def paragraphe(e):
    texte = []
    for n in e.iter():
        if n.tag == "t":
            texte.append(n.text or "")
        elif n.tag in ("tab", "br", "cr"):
            texte.append(" ")
    return propre("".join(texte))


def tableau(lignes):
    noms = None
    for ligne in lignes:
        if not any(ligne.values()):
            continue
        if noms is None:
            noms = ligne
            yield assembler(ligne.values(), " | ")
        else:
            yield assembler((f"{noms.get(col) or f'Colonne {col}'} : {valeur}"
                             for col, valeur in ligne.items() if valeur), " | ")


def ligne_word(ligne):
    valeurs, colonne = {}, 1
    for cellule in ligne.findall("tc"):
        valeurs[colonne] = assembler((paragraphe(p) for p in cellule.iter("p")), " ")
        largeur = cellule.find("./tcPr/gridSpan")
        colonne += max(1, int(attribut(largeur, "val", "1"))) if largeur is not None else 1
    return valeurs


def blocs_word(conteneur):
    for e in conteneur:
        if e.tag == "p":
            texte = paragraphe(e)
            style = e.find("./pPr/pStyle")
            niveau = e.find("./pPr/outlineLvl")
            titre = style is not None and re.fullmatch(r"(?:heading|titre)\s*[1-9]|title|titre|subtitle|sous-titre",
                                                       attribut(style, "val"), re.I)
            if texte:
                yield "# " + texte if titre or niveau is not None else texte
        elif e.tag == "tbl":
            yield from tableau(ligne_word(r) for r in e.findall("tr"))
        elif e.tag in ("sdt", "sdtContent"):
            yield from blocs_word(e)


def blocs_powerpoint(parties):
    nom = "ppt/presentation.xml"
    liens = relations(parties, nom)
    for i, element in enumerate(xml(parties, nom).findall("./sldIdLst/sldId"), 1):
        yield f"# Diapo {i}"
        diapo = xml(parties, cible(element, liens, "slide"))
        for e in diapo.iter():
            if e.tag == "sp":
                place = e.find("./nvSpPr/nvPr/ph")
                titre = place is not None and place.get("type") in ("title", "ctrTitle")
                for p in e.findall("./txBody/p"):
                    texte = paragraphe(p)
                    if texte:
                        yield "## " + texte if titre else texte
            elif e.tag == "tbl":
                yield from tableau({j: assembler((paragraphe(p) for p in c.findall("./txBody/p")), " ")
                                    for j, c in enumerate(r.findall("tc"), 1) if c.get("hMerge") != "1"}
                                   for r in e.findall("tr"))


def genre_date(numero, format_):
    if numero == 46:
        return "duree"
    if numero == 22:
        return "dateheure"
    if numero in (18, 19, 20, 21, 45, 47):
        return "heure"
    if 14 <= numero <= 17 or 27 <= numero <= 36 or 50 <= numero <= 58:
        return "date"
    if re.search(r"\[[hms]+\]", format_, re.I):
        return "duree"
    code = re.sub(r'"[^"]*"|\\.|_.|\*.|\[[^]]*\]', "", format_.lower())
    heure = bool(re.search(r"[hs]|am/pm", code))
    date_ = bool(re.search(r"[yd]", code)) or ("m" in code and not heure)
    return "dateheure" if date_ and heure else "date" if date_ else "heure" if heure else ""


def date_excel(valeur, genre, depuis_1904):
    nombre = float(valeur)
    if not math.isfinite(nombre):
        return valeur
    jours = math.floor(nombre)
    secondes = round((nombre - jours) * 86400)
    if genre == "duree":
        heures, reste = divmod(round(abs(nombre) * 86400), 3600)
        minutes, secondes = divmod(reste, 60)
        return f"{'-' if nombre < 0 else ''}{heures:02}:{minutes:02}:{secondes:02}"
    heures, reste = divmod(secondes % 86400, 3600)
    minutes, s = divmod(reste, 60)
    heure = f"{heures:02}:{minutes:02}:{s:02}"
    if genre == "heure":
        return heure
    if not depuis_1904 and jours == 60 and secondes < 86400:
        date_ = "29/02/1900"  # jour fictif conservé par Excel
    else:
        origine = datetime(1904, 1, 1) if depuis_1904 else datetime(1899, 12, 31)
        date_ = (origine + timedelta(days=jours - int(not depuis_1904 and jours >= 60),
                                    seconds=secondes)).strftime("%d/%m/%Y")
    return f"{date_} {heure}" if genre == "dateheure" else date_


def valeur_excel(c, chaines, formats, depuis_1904):
    type_ = c.get("t", "n")
    v = c.findtext("v") or ""
    if type_ == "inlineStr":
        return texte_noeuds(c)
    if not v:
        return ""
    if type_ == "s":
        i = int(v)
        if not 0 <= i < len(chaines):
            raise Illisible("Une cellule de ce fichier Excel est illisible.")
        return chaines[i]
    if type_ == "b":
        return "Vrai" if v == "1" else "Faux"
    if type_ == "d":
        d = datetime.fromisoformat(v)
        return d.strftime("%d/%m/%Y %H:%M:%S" if "T" in v or " " in v else "%d/%m/%Y")
    i = int(c.get("s", "0"))
    if type_ == "n" and 0 <= i < len(formats) and formats[i]:
        return date_excel(v, formats[i], depuis_1904)
    return propre(v)


def lignes_excel(feuille, chaines, formats, depuis_1904):
    for ligne in feuille.findall("./sheetData/row"):
        valeurs = {}
        for j, c in enumerate(ligne.findall("c"), 1):
            ref = re.fullmatch(r"([A-Z]{1,3})[0-9]+", c.get("r", ""))
            valeurs[ref[1] if ref else str(j)] = valeur_excel(c, chaines, formats, depuis_1904)
        yield valeurs


def blocs_excel(parties):
    nom = "xl/workbook.xml"
    classeur = xml(parties, nom)
    propriete = classeur.find("workbookPr")
    depuis_1904 = propriete is not None and propriete.get("date1904") in ("1", "true")
    liens = relations(parties, nom)
    annexes = {type_lien: p for p, type_lien in liens.values()}
    chaines, formats = [], []
    if "sharedStrings" in annexes:
        chaines = [texte_noeuds(si) for si in xml(parties, annexes["sharedStrings"]).findall("si")]
    if "styles" in annexes:
        styles = xml(parties, annexes["styles"])
        codes = {int(f.attrib["numFmtId"]): f.attrib["formatCode"] for f in styles.findall("./numFmts/numFmt")}
        for f in styles.findall("./cellXfs/xf"):
            numero = int(f.get("numFmtId", "0"))
            formats.append(genre_date(numero, codes.get(numero, "")))
    for s in classeur.findall("./sheets/sheet"):
        yield "# Feuille " + propre(s.attrib["name"])
        yield from tableau(lignes_excel(xml(parties, cible(s, liens, "worksheet")), chaines, formats, depuis_1904))


def lire_pdf(chemin):
    with chemin.open("rb") as f:
        if not f.read(1024).lstrip().startswith(b"%PDF-"):
            raise Illisible("Ce fichier PDF est illisible.")
    lecteur = Path(__file__).with_name("lire_pdf.py")
    r = subprocess.run([sys.executable, "-I", str(lecteur), str(chemin), str(LIMITE_TEXTE)],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=120,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode == 2:
        raise Illisible("Ce document contient trop de texte.")
    if r.returncode:
        raise Illisible("Ce PDF est abîmé, protégé ou impossible à lire.")
    return r.stdout.decode("utf-8")


def lire_texte(chemin):
    try:
        suffixe = chemin.suffix.lower()
        if suffixe in (".docx", ".xlsx", ".pptx"):
            parties = archive(chemin)
            if suffixe == ".docx":
                corps = xml(parties, "word/document.xml").find("body")
                texte = assembler(blocs_word(corps)) if corps is not None else ""
            else:
                texte = assembler((blocs_excel if suffixe == ".xlsx" else blocs_powerpoint)(parties))
        elif suffixe == ".pdf":
            texte = lire_pdf(chemin)
        else:
            brut = chemin.read_bytes()
            try:
                texte = brut.decode("utf-16" if brut.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig")
            except UnicodeDecodeError:
                texte = brut.decode("cp1252")
    except (zipfile.BadZipFile, ET.ParseError, KeyError, UnicodeError, OverflowError, RuntimeError) as e:
        raise Illisible("Ce document est abîmé ou impossible à lire.") from e
    except subprocess.TimeoutExpired as e:
        raise Illisible("Ce PDF prend trop de temps à lire.") from e
    except ValueError as e:
        if isinstance(e, Illisible):
            raise
        raise Illisible("Ce document est abîmé ou impossible à lire.") from e
    texte = texte.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(texte) > LIMITE_TEXTE:
        raise Illisible("Ce document contient trop de texte.")
    if not texte or CONTROLE.search(texte):
        raise Illisible("Aucun texte lisible. Pour un PDF, le texte doit pouvoir être sélectionné.")
    return texte


def ajouter(donnees, nom, theme, buts, brut):
    """Le nom fourni sert seulement à l'affichage. Chaque fichier porte un nom créé ici."""
    if not SUJET.fullmatch(theme) or not buts.get(theme):
        raise Illisible("Choisis un sujet dans « Mes buts ».")
    if not NOM_DOCUMENT.fullmatch(nom):
        raise Illisible("Ce nom de fichier est illisible.")
    suffixe = Path(nom).suffix.lower()
    if suffixe not in EXTENSIONS:
        raise Illisible("Choisis un fichier Word, Excel, PowerPoint, PDF ou texte.")
    if not 0 < len(brut) <= LIMITE_FICHIER:
        raise Illisible("Choisis un fichier non vide de 10 Mo au plus.")
    racine = Path(donnees) / "documents_prives"
    racine.mkdir(exist_ok=True, parents=True)
    but = racine / uuid4().hex
    with tempfile.TemporaryDirectory(dir=racine, prefix=".") as d:
        d = Path(d)
        fichier = d / ("original" + suffixe)
        fichier.write_bytes(brut)
        C.ecrire_atomique(d / "texte.txt", lire_texte(fichier))
        C.ecrire_atomique(d / "entree.json", json.dumps({"nom": nom, "theme": theme}, ensure_ascii=False))
        C.remplacer(d, but)
    return but


def dossiers(donnees):
    return sorted(p.parent for p in (Path(donnees) / "documents_prives").glob("*/entree.json")
                  if IDENTIFIANT.fullmatch(p.parent.name))


def liste(donnees):
    resultat = []
    for dossier in dossiers(donnees):
        doc = json.loads((dossier / "entree.json").read_text(encoding="utf-8"))
        nom, theme = doc.get("nom"), doc.get("theme")
        if not (isinstance(nom, str) and NOM_DOCUMENT.fullmatch(nom)
                and isinstance(theme, str) and SUJET.fullmatch(theme)):
            continue
        nombre = len(progression(dossier)["faits"]) if (dossier / "lu").is_file() else None
        resultat.append({"id": dossier.name, "nom": nom, "theme": theme, "nombre": nombre})
    return resultat


def a_lire(donnees):
    choix = []
    for p in dossiers(donnees):
        if not (p / "lu").exists():
            doc = json.loads((p / "entree.json").read_text(encoding="utf-8"))
            if C.actif(doc["theme"]):
                choix.append((p, doc))
    return sorted(choix, key=lambda x: (C.rang(x[1]["theme"]), (x[0] / "entree.json").stat().st_mtime_ns))


def progression(dossier):
    try:
        return json.loads((dossier / "lecture.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"position": 0, "faits": []}


def garder(dossier, position, faits):
    C.ecrire_atomique(dossier / "lecture.json", json.dumps({"position": position, "faits": faits}, ensure_ascii=False))


def faits(donnees):
    return [f for p in dossiers(donnees) for f in progression(p)["faits"]]
