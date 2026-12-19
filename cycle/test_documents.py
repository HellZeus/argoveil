"""Essais sans carte graphique. L'unique serveur de l'essai écoute sur cet ordinateur."""
import json
import os
import socket
import sys
import tempfile
import threading
import urllib.error
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cycle_local as cycle
import documents as D


REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def echoue(fonction, message):
    try:
        fonction()
    except D.Illisible as e:
        assert message in str(e), str(e)
    else:
        raise AssertionError("Le fichier aurait dû être refusé.")


def zip_test(d, nom, parties):
    fichier = d / nom
    with zipfile.ZipFile(fichier, "w") as z:
        for chemin, texte in parties.items():
            z.writestr(chemin, texte)
    return fichier


def relations(*liens):
    return "<Relationships>" + "".join(f'<Relationship Id="{i}" Type="{REL}/{genre}" Target="{p}"/>'
                                       for i, genre, p in liens) + "</Relationships>"


def formats(d):
    word = """<w:document xmlns:w="urn:word"><w:body>
    <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Horaire</w:t></w:r></w:p>
    <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Jour</w:t></w:r></w:p></w:tc></w:tr>
    <w:tr><w:tc><w:p><w:r><w:t>Lundi</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
    </w:body></w:document>"""
    p = zip_test(d, "exemple.docx", {"word/document.xml": word})
    assert D.lire_texte(p) == "# Horaire\nJour\nJour : Lundi"
    for enc in ("utf-8", "utf-16", "utf-16-be", "utf-16-le"):
        p = zip_test(d, "interdit.docx", {"word/document.xml": word,
                                         "autre.xml": '<!DOCTYPE r [<!ENTITY x SYSTEM "https://exemple.invalid/a">]><r/>'.encode(enc)})
        echoue(lambda: D.lire_texte(p), "interdite")
    p = zip_test(d, "interdit.docx", {"word/document.xml": word, "autre.xml": "<!ENTITY x 'a'>"})
    echoue(lambda: D.lire_texte(p), "interdite")
    p = zip_test(d, "abime.docx", {"word/document.xml": word})
    p.write_bytes(p.read_bytes().replace(b"Horaire", b"Couleur"))
    echoue(lambda: D.lire_texte(p), "abîmé")
    with patch.object(D, "LIMITE_ARCHIVE", 10):
        p = zip_test(d, "grand.docx", {"word/document.xml": word})
        echoue(lambda: D.lire_texte(p), "trop de place")

    xlsx = zip_test(d, "exemple.xlsx", {
        "xl/workbook.xml": f'<workbook xmlns:r="{REL}"><sheets><sheet name="Sorties" r:id="r1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": relations(("r1", "worksheet", "/xl/worksheets/sheet3.xml"),
                                               ("r2", "styles", "styles.xml"), ("r3", "sharedStrings", "sharedStrings.xml")),
        "xl/sharedStrings.xml": "<sst><si><t>Nom</t></si><si><r><t>Mar</t></r><r><t>di</t></r></si></sst>",
        "xl/styles.xml": '<styleSheet><numFmts><numFmt numFmtId="165" formatCode="dd/mm/yyyy hh:mm"/></numFmts>'
                         '<cellXfs><xf numFmtId="0"/><xf numFmtId="165"/></cellXfs></styleSheet>',
        "xl/worksheets/sheet3.xml": '<worksheet><sheetData><row><c r="A1" t="s"><v>0</v></c>'
                                   '<c r="C1" t="inlineStr"><is><t>Date</t></is></c></row>'
                                   '<row><c r="A2" t="s"><v>1</v></c><c r="C2" s="1"><v>61.5</v></c></row>'
                                   '<row><c r="C3" t="d"><v>2026-03-04</v></c></row></sheetData></worksheet>',
    })
    assert D.lire_texte(xlsx) == "# Feuille Sorties\nNom | Date\nNom : Mardi | Date : 01/03/1900 12:00:00\nDate : 04/03/2026"
    assert D.date_excel("0", "date", True) == "01/01/1904"
    assert D.date_excel("60", "date", False) == "29/02/1900"
    assert D.date_excel("1.5", "duree", False) == "36:00:00"
    assert D.genre_date(165, '#,##0 "mètres"') == ""
    pptx = zip_test(d, "exemple.pptx", {
        "ppt/presentation.xml": f'<presentation xmlns:r="{REL}"><sldIdLst><sldId id="7" r:id="b"/>'
                                '<sldId id="8" r:id="a"/></sldIdLst></presentation>',
        "ppt/_rels/presentation.xml.rels": relations(("a", "slide", "slides/slide2.xml"), ("b", "slide", "slides/slide9.xml")),
        "ppt/slides/slide9.xml": '<sld><sp><nvSpPr><nvPr><ph type="title"/></nvPr></nvSpPr><txBody><p><r><t>Départ</t></r></p>'
                                 '</txBody></sp><tbl><tr><tc><txBody><p><t>Heure</t></p></txBody></tc></tr>'
                                 '<tr><tc><txBody><p><t>Midi</t></p></txBody></tc></tr></tbl></sld>',
        "ppt/slides/slide2.xml": "<sld><sp><txBody><p><t>Arrivée</t></p></txBody></sp></sld>",
    })
    assert D.lire_texte(pptx) == "# Diapo 1\n## Départ\nHeure\nHeure : Midi\n# Diapo 2\nArrivée"
    for suffixe, enc in (("md", "utf-8-sig"), ("txt", "utf-16"), ("txt", "cp1252")):
        p = d / ("exemple." + suffixe)
        p.write_bytes("# Départ\r\nÉcole".encode(enc))
        assert D.lire_texte(p) == "# Départ\nÉcole"
    with patch.object(D, "LIMITE_TEXTE", 5):
        echoue(lambda: D.lire_texte(p), "trop de texte")
    pdf = d / "exemple.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    with patch.object(D.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout=b"Page lue.")) as appel:
        assert D.lire_texte(pdf) == "Page lue."
        assert appel.call_args.args[0][-3:] == [str(D.Path(D.__file__).with_name("lire_pdf.py")), str(pdf), str(D.LIMITE_TEXTE)]
        appel.return_value.returncode = 2
        echoue(lambda: D.lire_texte(pdf), "trop de texte")
    pdf.write_bytes(b"faux PDF")
    echoue(lambda: D.lire_texte(pdf), "PDF est illisible")


def lecture_privee(d):
    phrase = "Le mot lueur désigne cette mesure de travail."
    nom = "Carnet réservé.md"
    requetes = []

    class Qwen(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "https://exemple.invalid/")
            self.end_headers()

        def do_POST(self):
            requetes.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            exemple = {"type": "astuce", "sujet": "Lueur", "texte": phrase, "citation": phrase}
            resultat = {"faits": [exemple, exemple, {**exemple, "citation": phrase.upper()},
                                   {**exemple, "texte": "Il y a 27 mesures.", "citation": phrase}],
                        "notions": [{"notion": "Nom privé à ne jamais chercher"}]}
            corps = json.dumps({"choices": [{"message": {"content": json.dumps(resultat)}}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

    class Processus:
        def kill(self):
            pass

        def wait(self, timeout):
            assert timeout == 30

    donnees = d / "donnees"
    reglages = d / "reglages.json"
    buts = {"notes": "Retrouver les mesures"}
    reglages.write_text(json.dumps({"buts": buts, "pauses": ["notes"]}), encoding="utf-8")
    eloigne = AssertionError("Une requête extérieure a été tentée.")
    connexion = socket.create_connection
    with HTTPServer(("127.0.0.1", 0), Qwen) as serveur:
        fil = threading.Thread(target=serveur.serve_forever, daemon=True)
        fil.start()
        url = f"http://127.0.0.1:{serveur.server_port}"

        def connexion_locale(adresse, *a, **k):
            assert adresse == ("127.0.0.1", serveur.server_port), adresse
            return connexion(adresse, *a, **k)

        try:
            with patch.dict(os.environ, {"CYCLE_DONNEES": str(donnees), "CYCLE_REGLAGES": str(reglages),
                                         "http_proxy": "http://exemple.invalid:3128", "no_proxy": ""}), \
                 patch("socket.create_connection", side_effect=connexion_locale) as appels, \
                 patch.object(cycle.C, "recherche_web", side_effect=eloigne) as web, \
                 patch.object(cycle.qwen_doc, "telecharger", side_effect=eloigne) as page, \
                 patch.object(cycle.recherche, "_yt", side_effect=eloigne), \
                 patch.object(cycle.qwen_tri, "demarrer", return_value=(Processus(), url)):
                contenu = ("# Mesure\n" + phrase).encode()
                echoue(lambda: D.ajouter(donnees, "../note.txt", "notes", buts, contenu), "nom")
                echoue(lambda: D.ajouter(donnees, nom, "ailleurs", buts, contenu), "sujet")
                echoue(lambda: D.ajouter(donnees, nom, "notes", buts, b""), "10 Mo")
                p = D.ajouter(donnees, nom, "notes", buts, contenu)
                assert (p / "original.md").read_bytes() == contenu
                assert not D.a_lire(donnees) and not D.faits(donnees)
                reglages.write_text(json.dumps({"buts": buts}), encoding="utf-8")
                assert cycle.a_faire()["documents"] == 1
                cycle.lancer("documents")
                assert not D.a_lire(donnees)
                f, = D.faits(donnees)
                assert f["statut"] == "document_prive" and f["source"] == {
                    "document_prive": True, "nom": nom, "citation": phrase}
                assert (f["theme"], f["preuve"], f["texte"]) == ("notes", "", phrase)
                assert D.progression(p)["position"] == len(contenu.decode())
                assert len(requetes) == 1 and requetes[0][0] == "/v1/chat/completions"
                assert phrase in requetes[0][1]["messages"][1]["content"] and nom not in str(requetes)
                base = donnees / "base"
                assert not any((base / n).exists() for n in ("faits.jsonl", "manques.jsonl", "candidats"))
                # Même un fait marqué privé copié par erreur dans la base publique reste hors du cycle.
                cycle.C.ecrire_jsonl(base / "faits.jsonl", [{**f, "statut": "verifie", "date": "2000-01-01",
                                                            "preuve": "https://github.com/exemple/projet"}])
                assert cycle.C.lire(base / "faits.jsonl") == []
                restes = cycle.a_faire()
                etapes = ("verif", "pages", "questions", "approfondir", "revoir", "depots", "veille")  # « recherche » : un sujet neuf en lance une, avec ses mots à lui, jamais ceux du document
                assert all(restes[e] == 0 for e in etapes)
                for etape in (*etapes, "documents"):
                    cycle.lancer(etape)
                assert appels.call_count == 1 and not web.called and not page.called
                assert len(requetes) == 1 and D.faits(donnees) == [f]
                try:
                    cycle.C.ouvrir_local(url + "/health", timeout=2)
                except urllib.error.HTTPError as e:
                    assert e.code == 302
                else:
                    raise AssertionError("La redirection aurait dû être refusée.")
                assert appels.call_count == 2
        finally:
            serveur.shutdown()
            fil.join()


def test():
    with tempfile.TemporaryDirectory() as d:
        formats(Path(d))
        lecture_privee(Path(d))
    print("test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
