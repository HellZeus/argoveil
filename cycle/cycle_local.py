"""Point d'entrée du cycle des connaissances (logiciel partagé). Un passage = UN paquet de travail, puis arrêt (code 0).

  python -I cycle_local.py tri      jusqu'à 40 analyses triées par Qwen en faits candidats
  python -I cycle_local.py verif    un lot de faits candidats vérifié par Qwen puis rangé dans la base
  python -I cycle_local.py pages    jusqu'à 15 notions qui manquent, lues sur des pages web par Qwen
  python -I cycle_local.py recherche  met de nouvelles vidéos courtes dans file\a_faire (chaînes fiables, puis manques sans page) ; sans Qwen
  python -I cycle_local.py a_faire  affiche {"tri": n, "verif": n, "pages": n, "recherche": n} sans démarrer Qwen
  python -I cycle_local.py test     contrôle rapide, sans Qwen

Variables d'environnement : CYCLE_DONNEES, CYCLE_REGLAGES, CYCLE_YT2MD, CYCLE_ANALYSES (voir REGLAGES_FORMAT.md).
Le processus peut être tué à tout moment : relancé, il reprend où il en était (chaque unité finie est déjà sur le disque).
Avancement : CYCLE_DONNEES\\avancement\\<etape>.json, écrit à chaque unité.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
import qwen_doc  # noqa: E402
import recherche  # noqa: E402
import qwen_tri  # noqa: E402
import qwen_verif  # noqa: E402

PAQUET_TRI, PAQUET_PAGES = 40, 15


def a_faire():
    return {"tri": len(qwen_tri.a_trier()), "verif": qwen_verif.reste(), "pages": len(qwen_doc.a_lire()), "recherche": recherche.reste()}


def avec_qwen(fonction):
    proc, url = qwen_tri.demarrer()
    try:
        return fonction(url)
    finally:
        proc.kill()
        proc.wait(timeout=30)


def lancer(etape):
    reste = a_faire()
    if etape == "tri":
        return avec_qwen(lambda u: qwen_tri.trier_paquet(u, PAQUET_TRI)) if reste["tri"] else C.Suivi("tri", 0).fin()
    if etape == "verif":
        return avec_qwen(qwen_verif.verifier_paquet) if reste["verif"] else C.Suivi("verif", 0).fin()
    if etape == "pages":  # Qwen ne démarre que si une page est trouvée
        return qwen_doc.lire_paquet(qwen_tri.demarrer, PAQUET_PAGES) if reste["pages"] else C.Suivi("pages", 0).fin()
    if etape == "recherche":
        return recherche.passage_recherche() if reste["recherche"] else C.Suivi("recherche", 0).fin()
    raise SystemExit(f"étape inconnue : {etape} (tri, verif, pages, recherche, a_faire, test)")


# ---------- test sans Qwen ----------
def test():
    import os
    import tempfile
    here = Path(__file__).resolve().parent
    interdits = ["D:" + "\\Claude", "192." + "168", "dyl" + "an", "antigra" + "vity"]
    for p in list(here.glob("*.py")) + list(here.glob("*.md")):
        texte = p.read_text(encoding="utf-8").lower()
        for mot in interdits:
            assert mot.lower() not in texte, f"{p.name} contient {mot}"

    tmp = Path(tempfile.mkdtemp(prefix="cycle_test_"))
    os.environ.update(CYCLE_DONNEES=str(tmp / "donnees"), CYCLE_REGLAGES=str(tmp / "reglages.json"),
                      CYCLE_YT2MD=str(tmp / "yt2md"), CYCLE_ANALYSES=str(tmp / "donnees" / "analyses"))
    (tmp / "reglages.json").write_text(json.dumps({"buts": {"minecraft-serveur": "gérer un serveur"}}), encoding="utf-8")
    ana = C.analyses()
    ana.mkdir(parents=True)

    class Arret(Exception):
        pass

    def avancement(etape):
        return json.loads((C.donnees() / "avancement" / f"{etape}.json").read_text(encoding="utf-8"))

    # --- fichier en ajout : une ligne coupée par un arrêt est terminée, pas collée ---
    (tmp / "t.txt").write_bytes(b"a\nb")
    C.ajouter_ligne(tmp / "t.txt", "c")
    assert (tmp / "t.txt").read_text(encoding="utf-8").split() == ["a", "b", "c"]
    assert C.lire(tmp / "t.txt") == [] and C.but_du_theme("minecraft-serveur") and not C.but_du_theme("roblox")

    # --- tri : arrêt au milieu, reprise sans perte ni doublon ---
    for i in (1, 2, 3):
        (ana / f"a{i}.md").write_text(f"# a{i}\n\n[Vidéo](https://x/{i})\n", encoding="utf-8")
    appels = []

    def faux_demander(arret_au):
        def f(url, texte, consigne=None):
            appels.append(texte[:4])
            if len(appels) == arret_au:
                raise Arret
            return [{"theme": "minecraft-serveur", "sujet": "s", "texte": "t", "type": "astuce", "minutage": "00:01"}], []
        return f

    assert len(qwen_tri.a_trier()) == 3 and a_faire()["tri"] == 3
    qwen_tri.demander = faux_demander(2)
    try:
        qwen_tri.trier_paquet(None)
        raise AssertionError("arrêt attendu")
    except Arret:
        pass
    assert qwen_tri.fichier_fait().read_text(encoding="utf-8").split() == ["a1"]
    assert not list((C.base() / "candidats").glob("*.tmp")) and avancement("tri")["fini"] is False
    appels.clear()
    qwen_tri.demander = faux_demander(99)
    assert qwen_tri.trier_paquet(None) == 2 and len(appels) == 2  # a2 et a3 seulement
    assert qwen_tri.fichier_fait().read_text(encoding="utf-8").split() == ["a1", "a2", "a3"]
    assert sorted(p.stem for p in (C.base() / "candidats").glob("*.json")) == ["a1", "a2", "a3"]
    assert avancement("tri")["fini"] and avancement("tri")["fait"] == 2 and a_faire()["tri"] == 0

    # --- verif : lot partiel, reprise au bon fait ---
    cand = C.base() / "candidats"
    for p in list(cand.glob("*.json"))[:3]:
        p.unlink()
    fait_cand = lambda i, v="": {"theme": "minecraft-serveur", "sujet": f"s{i}", "texte": f"t{i}{v}", "type": "astuce", "minutage": ""}  # noqa: E731
    for v in ("v1", "v2"):
        (cand / f"{v}.json").write_text(json.dumps({"video": v, "url": f"https://x/{v}", "faits": [fait_cand(0, v), fait_cand(1, v)],
                                                    "notions": [{"notion": f"n-{v}", "pourquoi": "p"}]}), encoding="utf-8")
    vus = []

    def faux_verifier(arret_au):
        def f(serveur, fait, video, url):
            vus.append((video, fait["sujet"]))
            if len(vus) == arret_au:
                raise Arret
            return {"theme": "minecraft-serveur", "sujet": fait["sujet"], "texte": fait["texte"], "type": "astuce",
                    "source": {"video": video, "url": url, "minutage": ""}, "statut": "montre", "preuve": "", "note": ""}
        return f

    vrai_verifier_fait = qwen_verif.verifier_fait
    qwen_verif.utile = lambda *a: True
    vrai_vide, qwen_verif.vide = qwen_verif.vide, lambda serveur, f: f["texte"] == "vide"
    assert a_faire()["verif"] == 4
    qwen_verif.verifier_fait = faux_verifier(3)  # arrêt au 3e fait (v2, s0)
    try:
        qwen_verif.verifier_paquet(None)
        raise AssertionError("arrêt attendu")
    except Arret:
        pass
    lot = C.base() / "lots" / "lot_en_cours"
    assert [u["cle"] for u in C.lire(lot / "unites.jsonl")] == ["v1#0", "v1#1", "v1#fin"]
    assert a_faire()["verif"] == 2 and avancement("verif")["fait"] == 2
    vus.clear()
    qwen_verif.verifier_fait = faux_verifier(99)
    assert qwen_verif.verifier_paquet(None) == 4
    assert vus == [("v2", "s0"), ("v2", "s1")]  # reprise exactement au fait où ça s'était arrêté
    faits = C.lire(C.base() / "faits.jsonl")
    assert [f["id"] for f in faits] == ["F00001", "F00002", "F00003", "F00004"] and not (C.base() / "lots" / "lot_en_cours").exists()
    assert sorted(p.name for p in (cand / "verifies").glob("v*.json")) == ["v1.json", "v2.json"]
    assert sorted(m["notion"] for m in C.lire(C.manques_fichier())) == ["n-v1", "n-v2"]
    nom = faits[0]["lot"]
    C.ajouter(faits[:2], nom)  # rangement rejoué après un arrêt : pas de doublon
    assert len(C.lire(C.base() / "faits.jsonl")) == 4 and a_faire()["verif"] == 0
    assert avancement("verif")["fini"] and (C.base() / "SOMMAIRE.md").exists()

    qwen_verif.verifier_fait = vrai_verifier_fait  # on remet la vraie fonction
    # --- règles de sources ---
    s = lambda: {"statut": "", "preuve": "", "note": ""}  # noqa: E731
    assert qwen_verif.conclure(s(), [("https://blog.fr/a", "autre", "n")])["statut"] == "probable"
    assert qwen_verif.conclure(s(), [("https://docs.papermc.io/a", "officielle", "n")])["statut"] == "verifie"
    deux = [("https://github.com/a", "reconnue", "n"), ("https://modrinth.com/b", "reconnue", "n")]
    assert qwen_verif.conclure(s(), deux)["statut"] == "verifie"
    assert qwen_verif.conclure(s(), [deux[0], ("https://github.com/b", "reconnue", "n")])["statut"] == "probable"
    assert qwen_verif.conclure(s(), [])["statut"] == "non_verifie"
    assert vrai_verifier_fait(None, {"theme": "x", "sujet": "s", "texte": "t", "type": "pub"}, "v", "u")["statut"] == "non_verifie"
    page = "The /mm reload command reloads all configs without restarting the server."
    assert qwen_verif.juger('{"verdict": "confirme", "citation": "The /mm reload command reloads all configs"}', page)[0] == "verifie"
    assert qwen_verif.juger('{"verdict": "confirme", "citation": "phrase inventée qui nest pas dans la page"}', page)[0] == "non_verifie"
    assert qwen_verif.juger("pas du json", page)[0] == "non_verifie"
    assert C.niveau("https://fr.minecraft.wiki/x") == "officielle" and C.niveau("https://hangar.papermc.io/x") == "reconnue"

    # --- pages : arrêt au milieu, reprise ---
    C.ecrire_jsonl(C.manques_fichier(), [{"theme": t, "notion": n, "pourquoi": "p", "source": "", "statut": "ouvert", "videos": [], "date": "x"}
                                         for t, n in (("minecraft-serveur", "alpha"), ("roblox", "ignore"), ("minecraft-serveur", "beta"))])
    qwen_doc.chercher_page = lambda notion, sites, but="": f"http://x/{notion}"
    lus = []

    def faux_telecharger(arret_sur):
        def f(url):
            lus.append(url)
            if url.endswith(arret_sur):
                raise Arret
            return "Intro. The reload command reloads every configuration file at once. Fin."
        return f

    class FauxProc:
        def kill(self):
            pass

    qwen_doc.bon_sujet = lambda serveur, m, url, texte: (True, "")
    qwen_tri.demander = lambda url, texte, consigne=None: ([{"sujet": "s", "texte": "t", "type": "astuce", "minutage": "",
                                                              "citation": "The reload command reloads every configuration file at once."}], [])
    qwen_doc.telecharger = faux_telecharger("beta")
    assert a_faire()["pages"] == 2
    try:
        qwen_doc.lire_paquet(lambda: (FauxProc(), "u"))
        raise AssertionError("arrêt attendu")
    except Arret:
        pass
    statuts = {m["notion"]: m["statut"] for m in C.lire(C.manques_fichier())}
    assert statuts == {"alpha": "doc_lue", "ignore": "ouvert", "beta": "ouvert"} and a_faire()["pages"] == 1
    lus.clear()
    qwen_doc.telecharger = faux_telecharger("zzz")
    assert qwen_doc.lire_paquet(lambda: (FauxProc(), "u")) == 1 and lus == ["http://x/beta"]
    assert sorted(p.name for p in cand.glob("doc_*.json")) == ["doc_alpha.json", "doc_beta.json"]
    assert a_faire()["pages"] == 0 and avancement("pages")["fini"]
    # --- page hors sujet : ni lue ni gardée ---
    C.ecrire_jsonl(C.manques_fichier(), [{"theme": "minecraft-serveur", "notion": "gamma", "pourquoi": "p", "statut": "ouvert", "videos": []}])
    qwen_doc.bon_sujet = lambda serveur, m, url, texte: (False, "voiture")
    assert qwen_doc.lire_paquet(lambda: (FauxProc(), "u")) == 0 and not (C.base() / "docs" / "gamma.txt").exists()
    assert C.lire(C.manques_fichier())[0]["statut"] == "doc_introuvable"
    # --- doublon mot pour mot et fait vide : à part, pas vérifiés ---
    (cand / "v3.json").write_text(json.dumps({"video": "v3", "url": "u", "notions": [], "faits": [
        fait_cand(0, "v1"), {**fait_cand(7), "texte": "vide"}, fait_cand(8), fait_cand(8)]}), encoding="utf-8")
    for p in cand.glob("doc_*.json"):
        p.unlink()
    avant, qwen_verif.verifier_fait = len(C.lire(C.base() / "faits.jsonl")), faux_verifier(99)
    vus.clear()
    assert qwen_verif.verifier_paquet(None) == 4 and vus == [("v3", "s8")]
    assert len(C.lire(C.base() / "faits.jsonl")) == avant + 1
    ecartes = [u for p in (C.base() / "lots").glob("ecartes_*.jsonl") for u in C.lire(p)]
    assert sorted(u["raison"] for u in ecartes) == ["doublon de F00001", "doublon de même lot", "vide"], ecartes
    qwen_verif.verifier_fait, qwen_verif.vide = vrai_verifier_fait, vrai_vide
    test_lecture()
    test_conflit_et_video()
    test_recherche(tmp)
    print("test ok")



def test_lecture():
    """Réponse coupée, chiffres, juge strict, PDF abîmé, sommaire d'un manuel."""
    assert qwen_tri.lire_reponse('{"faits": [{"texte": "a"}], "notions": [{"notion": "n"}, {"notion": "cou') == ([{"texte": "a"}], [{"notion": "n"}])
    assert qwen_tri.chiffres("0,05 et 238 609 311") == qwen_tri.chiffres("0.05 and 238,609,311") == {"0.05", "238609311"}
    page = "The default value of the heap option is 4 gigabytes on this server."
    rep = lambda **k: json.dumps({"verdict": "confirme", "citation": page, **k})  # noqa: E731
    assert qwen_verif.juger(rep(), page, "4 Go par défaut")[0] == "verifie"
    assert qwen_verif.juger(rep(), page, "8 Go par défaut")[0] == "non_verifie"
    assert qwen_verif.juger(rep(elements=[{"element": "Paper", "present": False}]), page, "4 Go")[0] == "non_verifie"
    assert qwen_doc.pdf_en_texte(b"%PDF-1.4 casse") == "" and qwen_doc.lisible("Réglage à 0,05") and not qwen_doc.lisible("ab\ufffd\x01cd")
    lignes_pdf = b"BT /F 12 Tf 40 700 Td (npm install --save-dev essai) Tj 0 -20 Td (claude mcp add essai) Tj 0 -20 Td (" + b"mot " * 60 + b") Tj ET"
    pdf = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
           b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 2000 800]/Contents 4 0 R/Resources<</Font<</F<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>endobj "
           b"4 0 obj<</Length " + str(len(lignes_pdf)).encode() + b">>stream\n" + lignes_pdf + b"\nendstream endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
    assert qwen_doc.pdf_en_texte(pdf).splitlines()[:2] == ["npm install --save-dev essai", "claude mcp add essai"]
    assert "Description de la vidéo" in qwen_tri.CONSIGNE
    corps = "Ouvrez le menu puis cliquez sur Exporter pour rendre la vidéo. " * 1500
    assert qwen_doc.apres_sommaire(corps) == 0 and qwen_doc.apres_sommaire("Chapitre du montage 12 " * 1300 + corps) >= 28_000


def test_conflit_et_video():
    """Texte à l'écran dans la consigne de tri, vérification dans la vidéo, statut « conflit » (fausses réponses de Qwen)."""
    import tempfile
    assert "Texte lu à l'écran" in qwen_tri.CONSIGNE and "préfère l'écran" in qwen_tri.CONSIGNE
    page = "The /mm reload command reloads all configs without restarting the server."
    autre = "The /mm reload command does not reload mobs at all, a restart is needed."
    assert qwen_verif.juger('{"verdict": "contredit", "citation": "The /mm reload command reloads all configs"}', page)[0] == "contredit"
    assert qwen_verif.juger('{"verdict": "contredit", "citation": "phrase inventée qui nest pas dans la page"}', page)[0] == "non_verifie"
    s = lambda: {"statut": "", "preuve": "", "note": ""}  # noqa: E731
    off, rec = ("https://docs.papermc.io/a", "officielle", "n"), ("https://github.com/a", "reconnue", "n")
    c = qwen_verif.conclure(s(), [rec], contres=[("https://minecraft.wiki/w/x", "officielle", "non")])
    assert c["statut"] == "conflit" and "github.com/a" in c["note"] and "minecraft.wiki" in c["note"]
    assert qwen_verif.conclure(s(), [off], contres=[("https://minecraft.wiki/w/x", "officielle", "non")])["statut"] == "conflit"
    assert qwen_verif.conclure(s(), [off], contres=[("https://github.com/b", "reconnue", "non")])["statut"] == "verifie"  # contre plus faible
    assert qwen_verif.conclure(s(), [("https://blog.fr/a", "autre", "n")], contres=[("https://blog.fr/b", "autre", "non")])["statut"] == "probable"
    assert qwen_verif.conclure(s(), [rec], contres=[("https://x.fr", "autre", "non")])["statut"] == "probable"
    pages = {"https://docs.papermc.io/a": page, "https://minecraft.wiki/w/x": autre}
    appels = []
    fait = {"theme": "minecraft-serveur", "sujet": "MythicMobs reload", "texte": "La commande /mm reload recharge MythicMobs", "type": "astuce"}

    def faux_qwen(serveur, texte, consigne):
        if consigne == qwen_verif.DANS_VIDEO_CONSIGNE:
            dedans = "reloads all" in texte
            return json.dumps({"verdict": "dit" if dedans else "absent", "citation": page[:60] if dedans else ""})
        if consigne == qwen_verif.A_VERIFIER_CONSIGNE:
            return '{"verifier": true}'
        pour = "does not reload" not in texte
        return json.dumps({"verdict": "confirme" if pour else "contredit", "citation": page[:60] if pour else autre[4:60], "raison": "r"})

    avant = (qwen_tri.brut, C.recherche_web, qwen_doc.telecharger, os.environ["CYCLE_ANALYSES"])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["CYCLE_ANALYSES"] = tmp
            Path(tmp, "v_dedans.md").write_text("Transcription : " + page, encoding="utf-8")
            Path(tmp, "v_dehors.md").write_text("Transcription : we talk about cats only.", encoding="utf-8")
            qwen_tri.brut = faux_qwen
            C.recherche_web = lambda q, **k: appels.append(q) or [{"url": u} for u in pages]
            qwen_doc.telecharger = lambda u: pages[u]
            ok = qwen_verif.verifier_fait("srv", fait, "v_dedans", "u")  # dans la vidéo : 2 pages officielles qui se contredisent
            assert appels and ok["statut"] == "conflit" and "docs.papermc.io" in ok["note"] and "minecraft.wiki" in ok["note"], ok
            C.valider(ok)
            appels.clear()
            ko = qwen_verif.verifier_fait("srv", fait, "v_dehors", "u")  # absent de la vidéo : aucune recherche web
            assert not appels and ko["statut"] == "non_verifie" and "Absent de la vidéo" in ko["note"], ko
            pages.pop("https://minecraft.wiki/w/x")
            assert qwen_verif.verifier_fait("srv", fait, "v_dedans", "u")["statut"] == "verifie"  # une seule source, sans conflit
            appels.clear()
            assert qwen_verif.dans_la_video("srv", fait, "v_inconnue") is None  # analyse introuvable : comme avant
            qwen_verif.verifier_fait("srv", fait, "v_inconnue", "u")
            assert appels
            # vidéo qui déforme : écartée sans recherche web
            qwen_tri.brut = lambda s, t, c: json.dumps({"verdict": "deforme", "citation": "Transcription : The /mm reload command", "raison": "r"}) \
                if c == qwen_verif.DANS_VIDEO_CONSIGNE else faux_qwen(s, t, c)
            appels.clear()
            df = qwen_verif.verifier_fait("srv", fait, "v_dedans", "u")
            assert not appels and df["statut"] == "non_verifie" and "déforme" in df["note"], df
    finally:
        qwen_tri.brut, C.recherche_web, qwen_doc.telecharger, os.environ["CYCLE_ANALYSES"] = avant


def test_recherche(tmp):
    """Recherche de vidéos avec un faux yt-dlp et une fausse recherche web : chaînes fiables, manques, doublons, limite, reprise."""
    import hashlib
    shutil_rmtree = __import__("shutil").rmtree
    shutil_rmtree(C.donnees(), ignore_errors=True)
    C.analyses().mkdir(parents=True)
    (tmp / "reglages.json").write_text(json.dumps({"buts": {"minecraft-serveur": "gérer un serveur"}, "videos_par_jour": 5}), encoding="utf-8")
    faits = [{"id": f"F{n}", "theme": "minecraft-serveur", "sujet": "Serveur rapide", "texte": "t", "type": "astuce",
              "source": {"video": f"_t{n}", "url": f"https://www.tiktok.com/@bon/video/{n}"}, "statut": "verifie", "preuve": "https://x", "note": ""}
             for n in range(12)]
    faits += [{**faits[0], "id": "Fx", "source": {"video": "_peu", "url": "https://www.tiktok.com/@peu/video/1"}}]
    C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
    C.ecrire_jsonl(C.manques_fichier(), [
        {"theme": "minecraft-serveur", "notion": "alpha", "pourquoi": "p", "statut": "doc_introuvable", "videos": [], "date": "x"},
        {"theme": "minecraft-serveur", "notion": "beta", "pourquoi": "p", "statut": "doc_introuvable", "videos": [], "date": "x"},
        {"theme": "roblox", "notion": "sans but", "pourquoi": "p", "statut": "doc_introuvable", "videos": [], "date": "x"}])
    lancees = []

    def faux_yt(args, timeout=180):
        lancees.append(args)
        if "-J" in args:  # recherche YouTube d'un manque : alpha a un short, beta rien
            requete = args[-1]
            return [json.dumps({"entries": [{"id": "ABCDEFGHIJK", "duration": 30, "title": "t"}, {"id": "LONGUELONGU", "duration": 900}]}
                                if "alpha" in requete else {"entries": [{"id": "LONGUELONGU", "duration": 900}]})]
        return ["n1|30|u|Mon serveur rapide", "n2|30|u|Recette de gâteau", "n3|500|u|Serveur long", "n4|20|u|Un autre serveur"]

    avant = (recherche._yt, C.recherche_web)
    recherche._yt = faux_yt
    C.recherche_web = lambda q, **k: [{"url": "https://www.tiktok.com/@zz/video/777?lang=fr", "title": "tt", "snippet": "Video · 0:40"},
                                      {"url": "https://www.tiktok.com/@zz/video/888", "snippet": "· 9:00"}]
    try:
        assert recherche.ident("https://www.youtube.com/watch?v=ABCDEFGHIJK") == "ABCDEFGHIJK"
        assert recherche.ident("https://x.fr/a") == "_" + hashlib.sha1(b"https://x.fr/a").hexdigest()[:10]
        assert a_faire()["recherche"] == 2 + 1  # alpha, beta, et la chaîne @bon (12 vérifiés sur 12)
        # chaîne @bon : n1 et n4 (n2 hors buts, n3 trop long) ; alpha : short YouTube ; beta : pas de short, TikTok
        assert recherche.passage_recherche() == 4
        dossier = C.donnees() / "file" / "a_faire"
        a = sorted(p.stem for p in dossier.glob("*.txt"))
        assert len(a) == 4 and "ABCDEFGHIJK" in a and all(len(i) == 11 or i.startswith("_") for i in a), a
        assert (dossier / "ABCDEFGHIJK.txt").read_text(encoding="utf-8").strip() == "https://www.youtube.com/watch?v=ABCDEFGHIJK"
        statuts = {m["notion"]: m["statut"] for m in C.lire(C.manques_fichier())}
        assert statuts == {"alpha": "video_en_file", "beta": "video_en_file", "sans but": "doc_introuvable"}, statuts
        assert a_faire()["recherche"] == 0 and avancement_recherche()["fini"]  # des vidéos attendent dans file\a_faire
        # arrêt entre « noté » et « fichier écrit » : le fichier manquant est refait, sans doublon
        (dossier / "ABCDEFGHIJK.txt").unlink()
        recherche.reparer()
        assert len(list(dossier.glob("*.txt"))) == 4
        # les vidéos passent en « fini » : rien de nouveau (chaîne déjà parcourue, manques servis)
        (C.donnees() / "file" / "fini").mkdir()
        for p in dossier.glob("*.txt"):
            os.replace(p, C.donnees() / "file" / "fini" / p.name)
        assert recherche.dans_la_file() >= set(a) and a_faire()["recherche"] == 0
        # limite par jour atteinte (4 sur 4) : plus rien à chercher même si de nouveaux manques arrivent
        (tmp / "reglages.json").write_text(json.dumps({"buts": {"minecraft-serveur": "gérer un serveur"}, "videos_par_jour": 4}), encoding="utf-8")
        C.manque("minecraft-serveur", "gamma", "p")
        assert recherche.restant_jour() == 0 and a_faire()["recherche"] == 0
    finally:
        recherche._yt, C.recherche_web = avant


def avancement_recherche():
    return json.loads((C.donnees() / "avancement" / "recherche.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "test":
        test()
    elif cmd == "a_faire":
        print(json.dumps(a_faire()))
    elif cmd:
        lancer(cmd)
    else:
        print(__doc__)
