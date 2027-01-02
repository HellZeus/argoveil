"""Point d'entrée du cycle des connaissances (logiciel partagé). Un passage = UN paquet de travail, puis arrêt (code 0).

  python -I cycle_local.py tri      jusqu'à 40 analyses triées par Qwen en faits candidats
  python -I cycle_local.py verif    un lot de faits candidats vérifié par Qwen puis rangé dans la base
  python -I cycle_local.py pages    jusqu'à 15 notions qui manquent, lues sur des pages web par Qwen
  python -I cycle_local.py documents  lit un document privé sur cet ordinateur
  python -I cycle_local.py questions  juge la question en cours de la personne, ou lui choisit une vidéo
  python -I cycle_local.py conseils  cherche des solutions pour une demande de conseil
  python -I cycle_local.py approfondir  jusqu'à 20 faits « Probable », puis « En conflit » ou « Non vérifié » faute de page, cherchés plus loin sur le web
  python -I cycle_local.py comptes    toutes les 6 heures, nouvelles vidéos des comptes suivis (réglage « comptes ») ; sans Qwen
  python -I cycle_local.py veille     une fois par jour, pages récentes sur les mots suivis (réglage « veille ») ; sans Qwen
  python -I cycle_local.py secondes   quand rien d'autre n'attend : la 2e recherche des faits que la 1re n'a pas prouvés
  python -I cycle_local.py recherche  met de nouvelles vidéos courtes dans file\a_faire (chaînes fiables, puis manques sans page) ; sans Qwen
  python -I cycle_local.py revoir     revérifie jusqu'à 10 faits « Vérifié » (90 jours passés, ou nouveau fait très proche) ; remplace ceux dont la valeur a changé
  python -I cycle_local.py depots     regarde les projets GitHub qui servent de preuve (nouvelle version, archivé, disparu) ; sans Qwen
  python -I cycle_local.py idees      une fois par jour et par sujet, quelques idées à essayer tirées des faits nouveaux
  python -I cycle_local.py ciel       place les nouveaux faits dans le ciel du savoir et nomme ses sous-sujets
  python -I cycle_local.py a_faire  affiche {"tri": n, "verif": n, "pages": n, "questions": n, "conseils": n, "video_question": id, "veille": n, "approfondir": n, "relire": n, "secondes": n, "recherche": n, "depots": n, "idees": n, "revoir": n, "bouge": n, "ciel": n} sans démarrer Qwen
  python -I cycle_local.py test     contrôle rapide, sans Qwen

Variables d'environnement : CYCLE_DONNEES, CYCLE_REGLAGES, CYCLE_YT2MD, CYCLE_ANALYSES (voir REGLAGES_FORMAT.md).
Le processus peut être tué à tout moment : relancé, il reprend où il en était (chaque unité finie est déjà sur le disque).
Avancement : CYCLE_DONNEES\\avancement\\<etape>.json, écrit à chaque unité.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import astra_texte  # noqa: E402
import ciel  # noqa: E402
import commune  # noqa: E402
import connaissances as C  # noqa: E402
import conseil  # noqa: E402
import depots  # noqa: E402
import documents  # noqa: E402
import idees  # noqa: E402
import liens  # noqa: E402
import lire_skill  # noqa: E402
import questions  # noqa: E402
import prives  # noqa: E402
import qwen_doc  # noqa: E402
import recherche  # noqa: E402
import qwen_tri  # noqa: E402
import qwen_verif  # noqa: E402
import sens  # noqa: E402
import veille  # noqa: E402
import comptes  # noqa: E402

PAQUET_PAUVRES = 5  # petit : les vidéos et le reste attendent derrière
PAQUET_TRI, PAQUET_PAGES, PAQUET_POUSSE, PAQUET_REVOIR, PAQUET_TRADUIRE = 40, 15, 20, 10, 100


def revoir():
    """« bouge » = faits dont le projet GitHub a changé : ils passent avant les autres vieux faits ; tous, avant la vidéo suivante."""
    faits, suivis = qwen_verif.a_revoir(), depots.connus()
    return {"revoir": len(faits), "bouge": sum(depots.bouge(f, suivis) for f in faits)}


def pousser():
    """« relire » = anciens faits dits absents de la vidéo, ou à chercher encore une fois : parfois plus de mille, tous finis avant la vidéo suivante."""
    tous = C.lire(C.base() / "faits.jsonl")
    faits = qwen_verif.a_approfondir(tous)
    relire = sum(map(qwen_verif.apres, faits))
    # « a_chercher », pour l'écran « À vérifier » : aussi ceux d'un sujet en pause, déjà essayés aujourd'hui ou confiés à une autre machine
    return {"approfondir": len(faits) - relire, "relire": relire, "secondes": len(qwen_verif.a_seconder(tous)), "a_chercher": sum(qwen_verif.a_pousser(f) or qwen_verif.prives.ailleurs(f) or qwen_verif.seconde_attend(f) for f in tous if not f.get("remplace_par"))}


def a_faire():
    try:
        qwen_verif.reprendre_faux_avis()  # une seule fois ; ici, entre deux étapes : personne d'autre n'écrit la base
        qwen_verif.reprendre_absents()  # pareil
    except OSError:  # fichier occupé : au prochain passage
        pass
    return {"tri": len(qwen_tri.a_trier()), "verif": qwen_verif.reste(), "pages": len(qwen_doc.a_lire()), "pauvres": len(qwen_doc.pauvres(C.lire(C.manques_fichier()))),
            "documents": len(documents.a_lire(C.donnees())),
            "questions": questions.reste(), "conseils": conseil.reste(), "video_question": questions.video_attendue(),
            "veille": len(veille.a_faire()), "comptes": len(comptes.a_faire()), **pousser(), "recherche": recherche.reste(), "depots": len(depots.a_suivre()), "idees": len(idees.faits_neufs()), **revoir(), "ciel": ciel.reste(), "traduire": len(commune.a_traduire(C.donnees())), "web_repos": qwen_verif.web_repos(), **qwen_verif.arretes()}


def avec_qwen(fonction):
    proc, url = qwen_tri.demarrer()
    try:
        return fonction(url)
    finally:
        proc.kill()
        proc.wait(timeout=30)


def outils_video():
    if C.reglages().get("profil") == "potato":  # version légère : yt-dlp n'est pas livré avec le moteur
        import leger
        leger.preparer()


def lancer(etape):
    if etape == "skills":
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
        from skills import TravailSkills
        return TravailSkills(C.base()).expliquer(avec_qwen, qwen_tri.brut)
    if etape == "documents":
        choix = documents.a_lire(C.donnees())
        return avec_qwen(lambda u: qwen_doc.lire_document(u, *choix[0])) if choix else C.Suivi("documents", 0).fin()
    if etape == "questions":
        return questions.passage()
    if etape == "conseils":
        return conseil.passage()
    if etape == "veille":
        return veille.passage()
    if etape == "comptes":
        outils_video()
        return comptes.passage()
    if etape == "ciel":
        return ciel.passage()
    if etape == "depots":
        return depots.suivre_paquet()
    if etape == "commune":
        return commune.passage()
    if etape == "echanges":
        return commune.passage(echanges=True)
    if etape == "prives":
        return prives.passage()
    if etape == "traduire":
        return avec_qwen(lambda u: commune.traduire(u, C.donnees(), PAQUET_TRADUIRE)) if commune.a_traduire(C.donnees()) else C.Suivi("traduire", 0).fin()
    # à partir d'ici seulement : relire toute la base prend plusieurs secondes, inutile avant chaque petit échange
    reste = a_faire()
    if etape == "tri":
        if reste["tri"] and qwen_tri.sans_qwen(PAQUET_TRI):  # paquet tout Astra : ses faits sont déjà relevés
            return qwen_tri.trier_paquet(None, PAQUET_TRI)
        return avec_qwen(lambda u: qwen_tri.trier_paquet(u, PAQUET_TRI)) if reste["tri"] else C.Suivi("tri", 0).fin()
    if etape == "verif":
        return avec_qwen(qwen_verif.verifier_paquet) if reste["verif"] else C.Suivi("verif", 0).fin()
    if etape == "pages":  # Qwen ne démarre que si une page est trouvée
        return qwen_doc.lire_paquet(qwen_tri.demarrer, PAQUET_PAGES) if reste["pages"] else C.Suivi("pages", 0).fin()
    if etape == "pauvres":
        return qwen_doc.lire_paquet(qwen_tri.demarrer, PAQUET_PAUVRES, qwen_doc.pauvres) if reste["pauvres"] else C.Suivi("pages", 0).fin()
    if etape in ("approfondir", "anciens"):
        return avec_qwen(lambda u: qwen_verif.approfondir_paquet(u, PAQUET_POUSSE, etape == "anciens")) if reste["approfondir"] or reste["relire"] else C.Suivi("approfondir", 0).fin()
    if etape == "secondes":
        return avec_qwen(lambda u: qwen_verif.approfondir_paquet(u, PAQUET_POUSSE, secondes=True)) if reste["secondes"] else C.Suivi("approfondir", 0).fin()
    if etape == "revoir":
        return avec_qwen(lambda u: qwen_verif.revoir_paquet(u, PAQUET_REVOIR)) if reste["revoir"] else C.Suivi("revoir", 0).fin()
    if etape == "idees":
        return idees.lancer(avec_qwen) if reste["idees"] else C.Suivi("idees", 0).fin()
    if etape == "recherche":
        if reste["recherche"]:
            outils_video()
        return recherche.passage_recherche() if reste["recherche"] else C.Suivi("recherche", 0).fin()
    raise SystemExit(f"étape inconnue : {etape} (commune, prives, tri, verif, veille, comptes, pages, questions, conseils, approfondir, anciens, secondes, recherche, depots, idees, revoir, ciel, traduire, a_faire, test)")


# ---------- test sans Qwen ----------
def test_web():
    """Recherche web saturée (429) : on attend ce que le site demande, puis on réessaie."""
    import io
    import urllib.error
    import urllib.request
    from email.message import Message
    reponses, attentes = [], []
    entete = Message()
    entete["Retry-After"] = "3"
    ok = io.BytesIO(json.dumps({"result": {"content": [{"text": json.dumps({"results": [{"url": "https://a.invalid"}]})}]}}).encode())
    def faux(req, timeout):
        reponses.append(1)
        if len(reponses) < 3:
            raise urllib.error.HTTPError(req.full_url, 429, "trop", entete, None)
        return ok
    avant = urllib.request.urlopen, C.time.sleep
    urllib.request.urlopen, C.time.sleep = faux, attentes.append
    try:
        assert C.recherche_web("x") == [{"url": "https://a.invalid"}] and attentes == [3.0, 3.0]
        reponses.clear()
        urllib.request.urlopen = lambda req, timeout: (_ for _ in ()).throw(urllib.error.HTTPError(req.full_url, 404, "non", Message(), None))
        try:
            C.recherche_web("x")
            raise AssertionError("une page introuvable ne doit pas être réessayée")
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        urllib.request.urlopen, C.time.sleep = avant
    assert 10 <= C.attente_web(0) <= 15 and C.attente_web(2, "999") == 120.0


def test_lancer():
    """Toute étape que la fenêtre peut lancer a son module : une importation oubliée (0.9.70, « prives ») ne se voyait qu'en vrai."""
    import builtins
    import dis
    manquent = {i.argval for i in dis.get_instructions(lancer) if i.opname.startswith("LOAD_GLOBAL") and i.argval not in globals() and not hasattr(builtins, i.argval)}
    assert not manquent, manquent


def test():
    test_lancer()
    import io
    import os
    import tempfile
    import urllib.error
    import urllib.request
    from email.message import Message
    from types import SimpleNamespace
    from unittest.mock import patch

    # --- cache web, veille, reprise partagée et dernier essai ---
    attentes, appels = [], []
    avance = [0]
    horloge = SimpleNamespace(monotonic=lambda: avance[0] + sum(attentes), sleep=attentes.append)
    entete = Message()
    entete["Retry-After"] = "3"
    ok = {"result": {"content": [{"text": json.dumps({"results": [{"url": "https://a.invalid"}]})}]}}

    def faux_web(req, timeout):
        appels.append(req)
        reponse = next(reponses)
        if isinstance(reponse, int):
            raise urllib.error.HTTPError(req.full_url, reponse, "essai", entete, None)
        return io.BytesIO(json.dumps(reponse).encode())

    with (patch.object(urllib.request, "urlopen", faux_web), patch.object(C, "time", horloge),
          patch.object(C, "_CACHE_WEB", {}), patch.object(C, "_REPRISE_WEB", 0)):
        reponses = iter([429] * 4 + [ok, ok, ok, ok, 404, ok] + [{}] * 4)
        try:
            C.recherche_web("limite")
            raise AssertionError("429 attendu")
        except urllib.error.HTTPError as e:
            assert e.code == 429 and attentes == [3, 3, 3]
        assert C.recherche_web("suite") == [{"url": "https://a.invalid"}] and attentes == [3] * 4
        assert C.recherche_web("suite") and len(appels) == 5
        avance[0] += 600
        assert C.recherche_web("suite") and len(appels) == 6
        assert C.recherche_web("limite", apres="7d") and C.recherche_web("limite", apres="7d") and len(appels) == 8
        try:
            C.recherche_web("introuvable")
            raise AssertionError("404 attendu")
        except urllib.error.HTTPError as e:
            assert e.code == 404 and len(appels) == 9
        assert C.recherche_web("introuvable") and len(appels) == 10
        attentes.clear()
        try:
            C.recherche_web("illisible")
            raise AssertionError("réponse illisible attendue")
        except OSError:
            assert len(attentes) == 3 and len(appels) == 14
    assert 10 <= C.attente_web(0) <= 15 and C.attente_web(2, "999") == 120.0

    # --- même page pendant un fait, confiance sur le site d'arrivée ---
    url, arrivee = "https://docs.papermc.io/offre", "https://autre.invalid/offre"
    phrase = "Le serveur conserve les réglages du monde."
    fait = {"theme": "minecraft-serveur", "sujet": "Réglages", "texte": phrase, "type": "outil",
            "statut": "verifie", "preuve": url, "revoir_rate": "2020-01-01"}

    def fausse_page(*a, **k):
        r = io.BytesIO(phrase.encode())
        r.url, r.headers = arrivee, Message()
        return r

    avis = json.dumps({"verdict": "confirme", "citation": phrase, "fait_dit": "", "page_dit": "", "oppose": False})
    with (patch.object(urllib.request, "urlopen", side_effect=fausse_page) as lire,
          patch.object(qwen_tri, "brut", return_value=avis),
          patch.object(C, "recherche_web", return_value=[{"url": arrivee}]),
          patch.object(qwen_doc, "ARRIVEES", {})):
        for n in (1, 2):
            change = qwen_verif.revoir_fait("s", fait)
            assert change["statut"] == "probable" and change["preuve"] == arrivee and lire.call_count == n, change
    with patch.object(qwen_tri, "brut", return_value='{"requetes": ["a", "a", "b"]}'):
        assert qwen_verif.requetes_poussees("s", fait) == ["a", "b"]

    # --- même analyse pour deux faits, puis modification du fichier ---
    p = Path("analyse_cache.md")
    with (patch.object(C, "analyses", return_value=p.parent),
          patch.object(Path, "stat", side_effect=[SimpleNamespace(st_mtime_ns=n) for n in (1, 1, 2)]),
          patch.object(Path, "read_text", side_effect=["avant", "après"]) as lire,
          patch.object(qwen_tri, "brut", return_value='{"verdict": "dit"}') as brut):
        for texte in ("avant", "avant", "après"):
            qwen_verif.dans_la_video("s", fait, p.stem)
            assert brut.call_args.args[1].endswith(texte)
        assert lire.call_count == 2

    here = Path(__file__).resolve().parent
    interdits = ["D:" + "\\Claude", "192." + "168", "dyl" + "an", "antigra" + "vity"]
    for p in list(here.glob("*.py")) + list(here.glob("*.md")):
        texte = p.read_text(encoding="utf-8").lower()
        for mot in interdits:
            assert mot.lower() not in texte, f"{p.name} contient {mot}"

    tmp = Path(tempfile.mkdtemp(prefix="cycle_test_"))
    os.environ.update(CYCLE_DONNEES=str(tmp / "donnees"), CYCLE_REGLAGES=str(tmp / "reglages.json"),
                      CYCLE_YT2MD=str(tmp / "yt2md"), CYCLE_ANALYSES=str(tmp / "donnees" / "analyses"))
    (tmp / "reglages.json").write_text(json.dumps({"buts": {"x": "y"}}), encoding="utf-8")
    assert C.buts() == {"x": "y"}  # réglages gardés en mémoire, mais relus dès que le fichier change
    (tmp / "reglages.json").write_text(json.dumps({"buts": {"minecraft-serveur": "gérer un serveur"}}), encoding="utf-8")
    assert C.buts() == {"minecraft-serveur": "gérer un serveur"}
    C._carte[:] = [0]  # une demande à la fois : ordre des appels connu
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

    # --- 2e lecture : le texte de l'écran seul (tout le texte, sans la description), avec les faits déjà connus ---
    vus = []
    qwen_tri.demander = lambda u, t, c=None: (vus.append((t, c)), ([{"theme": "minecraft-serveur", "sujet": "s", "texte": f"fait {len(vus)}"}], []))[1]
    (ana / "ec.md").write_text("# ec\n\n[Vidéo](https://x/ec)\n\n## Texte lu à l'écran\n\n- 00:01 /mm reload\n" + "- 00:02 x\n" * 1500 + "- 00:03 FIN\n\n## Description de la vidéo\n\n- pub\n", encoding="utf-8")
    assert qwen_tri.trier_paquet(None) == 1
    assert ["CETTE FOIS" in (c or "") for _, c in vus] == [False, True, True] and "/mm reload" in vus[1][0] and "- fait 1" in vus[1][0] and "- fait 2" in vus[2][0]
    assert avancement("tri")["parties"] == {"fait": 3, "trouves": 3, "total": 3}  # la barre suit les parties lues, pas les vidéos
    assert "FIN" in vus[2][0] and not any("- pub" in t for t, c in vus if "CETTE FOIS" in (c or "")) and vus[1][1].endswith(qwen_tri.EN_PLUS)
    # la parole seule est relue aussi, avec les faits déjà connus ; ni les images ni la description n'y sont
    vus.clear()
    (ana / "pa.md").write_text("# pa\n\n[Vidéo](https://x/pa)\n\n## Transcription\n\n- 00:01 tape reload\n\n## Images\n\n- 00:01 un chat\n\n## Description de la vidéo\n\n- pub\n", encoding="utf-8")
    assert qwen_tri.trier_paquet(None) == 1 and len(vus) == 2 and vus[1][1].endswith(qwen_tri.MANQUES)
    assert "- fait 1" in vus[1][0] and "tape reload" in vus[1][0] and "un chat" not in vus[1][0] and "pub" not in vus[1][0]
    assert len(json.loads((C.base() / "candidats" / "pa.json").read_text(encoding="utf-8"))["faits"]) == 2
    (C.base() / "candidats" / "pa.json").unlink()
    ecran = C.base() / "candidats" / "ec.json"
    assert len(json.loads(ecran.read_text(encoding="utf-8"))["faits"]) == 3 and "availability" not in json.loads(ecran.read_text(encoding="utf-8"))  # pas YouTube : rien à noter
    ecran.unlink()
    # --- répétitions : retirées dès le tri, sans perdre deux faits différents ---
    f_ = lambda s, t: {"sujet": s, "texte": t}  # noqa: E731
    assert qwen_tri.sans_doublons([f_("a", "Commande : /plugin install x"), f_("b", "Commande :  /plugin install x")]) == [f_("a", "Commande : /plugin install x")]
    assert len(qwen_tri.sans_doublons([f_("a", "Une phrase."), f_("A", "Une phrase.")])) == 1
    for x, y in ((f_("prix de A", "20 $ par mois"), f_("prix de B", "20 $ par mois")), (f_("A", "Tape /reload pour appliquer."), f_("B", "Tape /reload pour appliquer.")),
                 (f_("a", "git branch -d x"), f_("a", "git branch -D x")), (f_("a", "git add ."), f_("a", "git add")), (f_("a", "/cmd un deux"), f_("a", "/cmd un deux trois"))):
        assert len(qwen_tri.sans_doublons([x, y])) == 2, (x, y)
    qwen_tri.demander = lambda u, t, c=None: ([f_("s", "/mm reload")], [{"notion": "Mob"}, {"notion": "Bloc"}, {"notion": "mob"}])
    qwen_tri.fichier_fait().write_text(qwen_tri.fichier_fait().read_text(encoding="utf-8").replace("ec\n", ""), encoding="utf-8")
    assert qwen_tri.trier_paquet(None) == 1
    relu = json.loads(ecran.read_text(encoding="utf-8"))
    assert len(relu["faits"]) == 1 and [n["notion"] for n in relu["notions"]] == ["Mob", "Bloc"]
    ecran.unlink()
    # visibilité d'une vidéo YouTube (yt-dlp) notée avec ses faits ; sans réponse : pas de champ (elle sera redemandée avant tout partage)
    vraie_visibilite = C.visibilite_video
    (ana / "yt.md").write_text("# yt\n\n[Vidéo](https://www.youtube.com/watch?v=abcdefghijk)\n\n## Transcription\n\n- 00:01 /mm reload\n", encoding="utf-8")
    try:
        C.visibilite_video = lambda u, delai=25: "unlisted"
        assert qwen_tri.trier_paquet(None) == 1
        assert json.loads((C.base() / "candidats" / "yt.json").read_text(encoding="utf-8"))["availability"] == "unlisted"
        (C.base() / "candidats" / "yt.json").unlink()
        qwen_tri.fichier_fait().write_text(qwen_tri.fichier_fait().read_text(encoding="utf-8").replace("yt\n", ""), encoding="utf-8")
        C.visibilite_video = lambda u, delai=25: ""
        assert qwen_tri.trier_paquet(None) == 1 and "availability" not in json.loads((C.base() / "candidats" / "yt.json").read_text(encoding="utf-8"))
    finally:
        C.visibilite_video = vraie_visibilite
    (C.base() / "candidats" / "yt.json").unlink()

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
    qwen_verif.utile = qwen_verif.notion_utile = lambda *a: True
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
    # vidéo de la liste commune, sujet que la personne n'a pas : ses faits sont vérifiés, ses notions sont cherchées sur des pages, et les faits de ces pages vérifiés aussi
    ici = os.environ["CYCLE_DONNEES"]
    os.environ["CYCLE_DONNEES"] = str(tmp / "commune_chemin")
    try:
        (C.base() / "candidats").mkdir(parents=True)
        (C.donnees() / "commune_videos.json").write_text(json.dumps({"vc": {"theme": "ia", "but": "connaître les outils"}}), encoding="utf-8")
        f_ia = {"theme": "ia", "sujet": "s", "texte": "Un outil.", "type": "outil", "minutage": ""}
        (C.base() / "candidats" / "vc.json").write_text(json.dumps({"video": "vc", "url": "https://x/vc", "faits": [f_ia], "notions": [{"notion": "prompt caching", "pourquoi": "p"}]}), encoding="utf-8")
        (C.base() / "candidats" / "vp.json").write_text(json.dumps({"video": "vp", "url": "https://x/vp", "faits": [{**f_ia, "texte": "Autre."}], "notions": [{"notion": "à personne", "pourquoi": "p"}]}), encoding="utf-8")
        vus.clear()
        qwen_verif.verifier_paquet(None)
        assert vus == [("vc", "s")] and [(m["theme"], m["notion"], m["source"]) for m in qwen_doc.a_lire()] == [("ia", "prompt caching", "vc")]
        (C.base() / "candidats" / "doc_x.json").write_text(json.dumps({"video": "doc_x", "origine": "vc", "url": "https://x/d", "faits": [{**f_ia, "texte": "Lu sur une page."}], "notions": []}), encoding="utf-8")
        qwen_verif.verifier_paquet(None)
        assert vus[1:] == [("doc_x", "s")]
    finally:
        os.environ["CYCLE_DONNEES"] = ici
    vus.clear()
    faits = C.lire(C.base() / "faits.jsonl")
    assert [f["id"] for f in faits] == ["F00001", "F00002", "F00003", "F00004"] and not (C.base() / "lots" / "lot_en_cours").exists()
    assert sorted(p.name for p in (cand / "verifies").glob("v*.json")) == ["v1.json", "v2.json"]
    assert sorted(m["notion"] for m in C.lire(C.manques_fichier())) == ["n-v1", "n-v2"]
    nom = faits[0]["lot"]
    assert [C.numero_suivant(x) for x in ([], [{"id": "F00007"}], [{"id": "D1-2"}, {}])] == [1, 8, 3]  # des lignes retirées ne font jamais redonner un numéro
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
    tableau = qwen_doc.html_en_texte("<table><tr><th>Field</th><th>Required</th></tr><tr><td><p>tools</p></td><td>No</td><td><div>Tools the subagent can use</div></td></tr></table><p>fin</p>")
    assert tableau == "Field | Required\ntools | No | Tools the subagent can use\nfin", tableau
    assert qwen_doc.citation_ok("tools No Tools the subagent can use", tableau)
    projet = {"title": "Exemple", "slug": "exemple", "description": "Un plugin.", "loaders": ["paper"], "updated": "2026-12-10T20:31:22Z", "downloads": 9000,
              "license": {"id": "MIT", "name": "MIT License"}, "game_versions": ["1.20", "26.2"], "body": "# Aide **en** `gras`\n![i](x) Voir [la page](http://x) <p>fin</p>"}
    vrai_api, vues = qwen_doc.api_modrinth, []
    qwen_doc.api_modrinth = lambda c: vues.append(c) or ({"hits": [{**projet, "downloads": 10, "slug": "autre"}, projet]} if c.startswith("search") else projet)
    try:
        assert qwen_doc.plugin_modrinth("exemple") == "https://modrinth.com/plugin/exemple" and qwen_doc.plugin_modrinth("exempl") == "" == qwen_doc.plugin_modrinth("é")
        fiche = qwen_doc.telecharger("https://modrinth.com/plugin/exemple?x=1")
        assert vues[-1] == "project/exemple" and fiche.startswith("Exemple marche avec paper, pour Minecraft 1.20 à 26.2 (mis à jour le 2026-12-10 sur Modrinth, licence MIT License).\n") and "Voir la page" in fiche and "Aide en gras" in fiche and "![" not in fiche and "<p>" not in fiche, fiche
        assert not qwen_doc.FICHE_MODRINTH.match("https://modrinth.com/plugin/exemple/version/1") and not qwen_doc.FICHE_MODRINTH.match("https://modrinth.com.faux.fr/plugin/a")
    finally:
        qwen_doc.api_modrinth = vrai_api
    court = {"sujet": "Arrêt", "texte": "/stop", "citation": "Run /stop to end the session."}
    assert qwen_doc.complet(court) == "Arrêt : /stop (page : « Run /stop to end the session. »)"
    assert qwen_doc.complet({**court, "texte": "La commande /stop arrête la session."}) == "La commande /stop arrête la session."
    assert qwen_doc.complet({"sujet": "view-distance", "texte": "Paper : La valeur doit être au moins 0.0", "devant": "Paper"}) == "Paper : view-distance : La valeur doit être au moins 0.0"
    assert qwen_verif.verifier_fait(None, {"theme": "a", "sujet": "s", "texte": "t", "type": "avis", "original": "o"}, "v", "u")["original"] == "o"  # le texte anglais suit le fait jusque dans la base
    assert qwen_doc.titrer("Valeur minimale", "/spreadplayers") == "/spreadplayers : Valeur minimale" and qwen_doc.titrer("/stop : arrêt", "/stop") == "/stop : arrêt"
    assert qwen_doc.complet({"sujet": "/x : minimum", "texte": "La valeur doit être au moins 0.0"}) == "/x : minimum : La valeur doit être au moins 0.0"
    class Coupee:  # connexion coupée en route : la partie reçue est gardée, l'étape continue
        url, headers = "https://exemple.org/a", __import__("email.message").message.Message()
        __enter__, __exit__ = lambda self: self, lambda self, *a: None

        def read(self, n):
            raise qwen_doc.http.client.IncompleteRead(("<p>" + "Le plugin garde les objets du joueur. " * 40).encode())
    avant_ouvrir, qwen_doc.ouvrir = qwen_doc.ouvrir, lambda *a, **k: Coupee()
    try:
        assert "garde les objets" in qwen_doc.telecharger("https://exemple.org/a")
    finally:
        qwen_doc.ouvrir = avant_ouvrir
    refus = {"statut": "non_verifie", "note": "Aucune page ne le confirme.", "texte": "Le plugin protège les objets."}
    assert [qwen_verif.a_repousser({**refus, **k}) for k in ({}, {"texte": "Durée 600"}, {"texte": "m" * qwen_verif.LONG}, {"statut": "conflit", "texte": "Durée 600"})] == [True, False, False, True]
    assert [qwen_doc.decoder("é".encode(), c) for c in (None, "none", "utf-8")] == ["é"] * 3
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
    vrai_telecharger, vrai_bon_sujet = qwen_doc.telecharger, qwen_doc.bon_sujet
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
    assert sorted(p.name[:-14] for p in cand.glob("doc_*.json")) == ["doc_alpha", "doc_beta"]
    assert a_faire()["pages"] == 0 and avancement("pages")["fini"]
    # --- page hors sujet : ni lue ni gardée ---
    C.ecrire_jsonl(C.manques_fichier(), [{"theme": "minecraft-serveur", "notion": "gamma", "pourquoi": "p", "statut": "ouvert", "videos": []}])
    qwen_doc.bon_sujet = lambda serveur, m, url, texte: (False, "voiture")
    assert qwen_doc.lire_paquet(lambda: (FauxProc(), "u")) == 0 and not list((C.base() / "docs").glob("gamma*"))
    assert C.lire(C.manques_fichier())[0]["statut"] == "doc_introuvable"
    # --- la même phrase sous un autre sujet, avec ou sans le produit devant ---
    p_ = lambda t, **k: {"sujet": "s", "texte": t, "statut": "verifie", "source": {"url": "https://a.org/x"}, **k}  # noqa: E731
    phrase = "La commande /fast active le mode de traitement rapide"
    dits = qwen_verif.DejaDit([p_(phrase + ".", id="F1"), p_("vLLM : le serveur écoute sur le port 8000 par défaut", id="F2"), p_("La valeur par défaut est de 1000 pour ce paramètre", id="F3"),
                               p_("Cette autre phrase complète attend encore une preuve", id="F4", statut="probable")])
    assert [dits.chercher(p_(t)) for t in (phrase, "Hermes : " + phrase, "le serveur écoute sur le port 8000 par défaut", "Ollama : le serveur écoute sur le port 8000 par défaut",
                                           "La valeur par défaut est de 1000 pour ce paramètre", "Cette autre phrase complète attend encore une preuve", phrase.replace("fast", "Fast"))] == ["F1", "F1", "F2", "", "", "", ""]
    ailleurs = {"source": {"url": "https://b.org/x"}}
    assert [dits.chercher(p_(t, **ailleurs)) for t in (phrase, "Ollama : le serveur écoute sur le port 8000 par défaut", "vLLM : le serveur écoute sur le port 8000 par défaut")] == ["", "", "F2"]
    assert [dits.chercher({"sujet": "v", "texte": t}) for t in (phrase, "Claude Code : " + phrase, "Ollama : le serveur écoute sur le port 8000 par défaut")] == ["F1", "F1", ""]  # tiré d'une vidéo : pas encore de site
    assert qwen_verif.DejaDit([p_(phrase, id="F5")]).chercher(p_("llama.cpp : " + phrase)) == "F5"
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
    test_paralleles(tmp)
    test_attention(tmp)
    test_sens()
    test_conflit_et_video()
    test_recherche(tmp)
    test_sujets(tmp)
    test_fichier_lu(tmp)
    test_pourcents()
    test_revoir(tmp)
    test_sans_sujet(tmp)
    test_depots(tmp)
    qwen_doc.telecharger, qwen_doc.bon_sujet = vrai_telecharger, vrai_bon_sujet
    test_defauts(tmp)
    test_questions(tmp)
    test_ciel()
    liens.test()
    lire_skill.test()
    print("test ok")



def test_paralleles(tmp):
    """Deux demandes à la fois : ordre gardé, avancement écrit sans conflit, rien de neuf lancé après une erreur, lot complet."""
    import time
    C._carte[:] = [11264]
    try:
        assert [(c, r) for c, r in qwen_tri.en_parallele(lambda x: (time.sleep(0.02 * (3 - x)), x * 2)[1], [0, 1, 2, 3])] == [(0, 0), (1, 2), (2, 4), (3, 6)]
        vus = []

        def casse(x):
            vus.append(x)
            if x == 0:
                raise OSError
            time.sleep(0.05)
        try:
            list(qwen_tri.en_parallele(casse, range(9)))
            raise AssertionError("erreur attendue")
        except OSError:
            assert len(vus) <= 3, vus
        debut = time.monotonic()  # un long et quatre courts : 0,3 s ; avant, l'autre fil attendait la fin du long
        assert [r for _, r in qwen_tri.en_parallele(lambda x: (time.sleep(x), x)[1], [0.3, 0.06, 0.06, 0.06, 0.06])] == [0.3, 0.06, 0.06, 0.06, 0.06]
        assert time.monotonic() - debut < 0.4
        s = C.Suivi("essai", 60)
        list(qwen_tri.en_parallele(lambda x: s.en_cours(str(x)), range(60)))
        garde = qwen_verif.verifier_fait, qwen_verif.vide
        qwen_verif.vide = lambda *a: False
        qwen_verif.verifier_fait = lambda serveur, f, video, url: {**f, "source": {"video": video, "url": url, "minutage": ""}, "statut": "montre", "preuve": "", "note": ""}
        faits = [{"theme": "minecraft-serveur", "sujet": f"p{i}", "texte": f"deux à la fois {i % 5}", "type": "astuce"} for i in range(6)] \
            + [{"theme": "minecraft-serveur", "sujet": "p0", "texte": "deux à la fois 0", "type": "astuce"}]
        (C.base() / "candidats" / "pp.json").write_text(json.dumps({"video": "pp", "url": "u", "availability": "unlisted", "faits": faits, "notions": []}), encoding="utf-8")
        avant = len(C.lire(C.base() / "faits.jsonl"))
        assert qwen_verif.verifier_paquet(None) == 7
        assert [f["sujet"] for f in C.lire(C.base() / "faits.jsonl")[avant:]] == [f"p{i}" for i in range(6)]  # 7e : même lot, écarté
        assert all(f["source"]["availability"] == "unlisted" for f in C.lire(C.base() / "faits.jsonl")[avant:])  # la visibilité de la vidéo suit chaque fait
        qwen_verif.verifier_fait, qwen_verif.vide = garde
    finally:
        C._carte[:] = [0]


def test_attention(tmp):
    """AMD : réglage à part et modèle de sens lancé ; rien ne change sur une carte NVIDIA, même si le moteur Vulkan est resté là."""
    from unittest.mock import patch
    garde, C.nv = C.nv, lambda: Path(tmp) / "nv_amd"

    def sens_lance():
        sens.fermer()
        try:
            return sens.serveur() is not None
        finally:
            sens._etat.update(essai=False, url=None, proc=None)
    faux = patch.object(sens, "fichier_modele", lambda *a: "m.gguf"), patch.object(sens, "demarrer", lambda *a, **k: (None, "http://127.0.0.1:1"))
    try:
        [p.start() for p in faux]
        assert qwen_tri.attention() == ["-fa", "on"] and not sens_lance()  # petite carte NVIDIA, ou aucune
        (C.nv() / "bin").mkdir(parents=True)
        (C.nv() / "bin" / "ggml-vulkan.dll").touch()
        assert qwen_tri.attention() == ["-fa", "off", "-ub", "1024"] and sens_lance()
        C._carte[:] = [8192]  # l'AMD a été remplacée par une NVIDIA de 8 Go
        assert qwen_tri.attention() == ["-fa", "on"] and not sens_lance()
        C._carte[:] = [11264]
        assert sens_lance()
    finally:
        [p.stop() for p in faux]
        C._carte[:] = [0]
        C.nv = garde


def test_sens():
    """Passage et doublon par le sens avec de fausses empreintes ; sans le modèle : les mots, comme avant."""
    from unittest.mock import patch
    assert sens.serveur() is None and sens.Index.ouvrir() is None
    f = {"sujet": "outil", "texte": "La commande /voir montre le coût"}
    longue = "a" * 3000 + " montre le coût " + "b" * 6000
    assert "montre le coût" in qwen_verif.passage_sens(longue, f)
    garde = sens.serveur, sens.empreintes, qwen_tri.brut
    calcules = []

    def faux(url, textes):
        calcules.extend(textes)
        return [sens.array("f", (1.0, 0.0) if "coût" in t else (0.0, 1.0)) for t in textes]
    sens.serveur, sens.empreintes = lambda: "srv", faux
    qwen_tri.brut = lambda *a: '{"verdict": "doublon"}'
    try:
        assert "montre le coût" in qwen_verif.passage_sens(longue, f) and len(qwen_verif.passage_sens(longue, f)) < len(longue)
        enorme = " ".join(map(str, range(10000))) + " montre le coût " + " ".join(map(str, range(10000, 20000)))

        def oublier():
            qwen_verif._empreintes_page.cache_clear()
            (C.donnees() / "pages_sens.sqlite").unlink(missing_ok=True)
        for cpu in (False, True):  # au processeur, les mots trient d'abord : 24 morceaux (et le fait) ; sur la carte, toute la page est lue
            calcules.clear()
            oublier()
            sens._etat["processeur"] = cpu
            assert "montre le coût" in qwen_verif.passage_sens(enorme, f)
            # « ChatGPT seul » sans modèle de sens : des passages de toute la page, dans l'ordre, sans moteur ; sans ChatGPT, une seule fenêtre comme avant
            with patch.object(sens, "serveur", lambda: None), patch.object(sens, "empreintes", side_effect=AssertionError):
                assert "montre le coût" in (large := qwen_verif.passages_mots(enorme, f)) and len(large) <= 12 * 1250 and all(x in enorme for x in large.split("\n[…]\n"))
                for seul in (True, False):
                    with patch.object(qwen_verif.qwen_tri.astra_texte, "choisi", lambda: seul):
                        assert qwen_verif.passage_sens(enorme, f) == (large if seul else qwen_verif.passage(enorme, f)) and qwen_verif.passage_sens("court", f) == "court"
            assert len(calcules) == qwen_verif.MORCEAUX_CPU + 1 if cpu else len(calcules) > 100
        for n in (6001, 6800, 7399, 7400, 7401, 9999):  # les derniers signes de la page sont lus aussi (il en manquait jusqu'à 200)
            calcules.clear()
            oublier()
            page = "".join(chr(0x4E00 + i) for i in range(n))
            sens._etat["processeur"] = False
            qwen_verif.passage_sens(page, f)
            assert set(page) <= set("".join(calcules)), n
            lus = len(calcules)
            qwen_verif.passage_sens(page, {"sujet": "autre", "texte": "fait"})
            assert len(calcules) == lus + 1, "page relue"
            qwen_verif._empreintes_page.cache_clear()  # programme relancé : la page est retrouvée dans le fichier
            qwen_verif.passage_sens(page, f)
            assert len(calcules) == lus + 2, "page recalculée après un redémarrage"
            garde_txt = qwen_verif.passage_sens(page, f).replace("\n[…]\n", "")
            assert garde_txt and len(garde_txt) == len(set(garde_txt)) and garde_txt == "".join(sorted(garde_txt)), "passages en double ou en désordre"
        # un texte trop dense refusé par le modèle : lu en deux moitiés, les autres du paquet gardent leur empreinte
        import io
        import urllib.error
        def dense(r, timeout):
            textes = json.loads(r.data)["input"]
            if any(len(t) > 600 for t in textes):
                raise urllib.error.HTTPError("u", 400, "trop long", None, None)
            return io.BytesIO(json.dumps({"data": [{"index": i, "embedding": [3.0, 4.0] if "x" in t else [0.0, 2.0]} for i, t in enumerate(textes)]}).encode())
        vrai_local, C.ouvrir_local = C.ouvrir_local, dense
        try:
            v = garde[1]("http://127.0.0.1:1", ["x", "y" * 1200, "y"])
            assert [[round(n, 3) for n in x] for x in v] == [[0.6, 0.8], [0.0, 1.0], [0.0, 1.0]], v
        finally:
            C.ouvrir_local = vrai_local
        sens._etat["processeur"] = False
        ix = sens.Index.ouvrir([f])
        n = len(calcules)
        assert qwen_verif.doublon_par_le_sens("s", {"sujet": "x", "texte": "/voir affiche le coût"}, ix) == "même lot"
        assert qwen_verif.doublon_par_le_sens("s", {"sujet": "x", "texte": "/cacher masque le coût"}, ix) == ""  # autre commande : jamais un doublon
        assert qwen_verif.doublon_par_le_sens("s", {"sujet": "x", "texte": "y"}, None) == ""
        vieux, neuf = {"id": "F7", "statut": "verifie", "texte": "prix 10", "date": "2026-01-01"}, {"sujet": "x", "texte": "prix 20"}
        for score, attendu in ((0.9, "F7"), (0.7, None)):  # très proche mais autre valeur : noté comme ancienne version possible
            neuf.pop("voisin", None)
            assert qwen_verif.doublon_par_le_sens("s", neuf, type("I", (), {"voisin": lambda s, f: (score, vieux)})()) == "" and neuf.get("voisin") == attendu
        calcules.clear()
        assert sens.Index.ouvrir() and not calcules and n  # empreintes de la base déjà gardées
        base = C.lire(C.base() / "faits.jsonl") or [f]
        sens.vecteurs_faits("srv", base + [{"id": "Fcout", **f}])
        assert sens.proches(C.donnees(), "", base, ["x"]) == [{}]  # sans le modèle : rien, la recherche reste par les mots
        vrais = sens.fichier_modele, sens.demarrer
        faux_proc = type("P", (), {"kill": lambda s: None, "wait": lambda s, timeout: None, "job": None})()
        sens.fichier_modele, sens.demarrer = lambda nv=None: Path("x"), lambda nv, processeur: (faux_proc, "srv")
        try:
            assert list(sens.proches(C.donnees(), "yt", [{"id": "Fcout", **f}, {"id": "Fneuf", "texte": "sans empreinte"}], ["le coût", "autre"])[0]) == ["Fcout"]
        finally:
            sens.fichier_modele, sens.demarrer = vrais
            sens._empreintes_questions.cache_clear()
        # classement : None sans modèle, {} tant que ce n'est pas calculé, puis gardé ; une réponse incomplète est refusée
        assert sens.classer("", "q", base) is None and sens.classer("yt", "q", base) is None
        import io
        vrais, partis = (sens.fichier_modele, sens.demarrer, C.ouvrir_local), []
        deux = [{"id": "A", "texte": "un"}, {"id": "B", "texte": "deux"}]
        sens.fichier_modele, sens.demarrer = lambda *a: Path("x"), lambda nv, processeur, classement: (faux_proc, "http://127.0.0.1:1")
        try:
            C.ouvrir_local = lambda r, timeout: partis.append(1) or io.BytesIO(json.dumps({"results": [{"index": 1, "relevance_score": 3}]}).encode())
            assert sens.classer("yt", "q", deux, False) == {} and not partis and sens.classer("yt", "q", deux) == {}
            C.ouvrir_local = lambda r, timeout: partis.append(1) or io.BytesIO(json.dumps({"results": [{"index": 1, "relevance_score": 3}, {"index": 0, "relevance_score": -1}]}).encode())
            assert sens.classer("yt", "q", deux) == {"B": 3.0, "A": -1.0} == sens.classer("yt", "q", deux, False) and len(partis) == 2
        finally:
            sens.fichier_modele, sens.demarrer, C.ouvrir_local = vrais
            sens._notes.clear()
    finally:
        sens.serveur, sens.empreintes, qwen_tri.brut = garde


def test_relecteur():
    """Vrai programme à part, avec un faux service : notes lues, panne sans plantage et sans nouvel essai."""
    import tempfile
    from types import SimpleNamespace
    R = qwen_verif.relecteur
    garde = R.dossier, R.subprocess, dict(R._etat)
    lances = []
    try:
        R.dossier = lambda: None
        assert R.note("a", "b") is None and not R._etat["panne"]  # pas installé : on garde la seconde lecture
        with tempfile.TemporaryDirectory() as d:
            service = Path(d, "service.py")
            service.write_text("import json, sys\nfor l in sys.stdin:\n    a, b = json.loads(l)\n    print({'é': 0.9, 'nan': 'NaN', 'stop': ''}[b], flush=True)\n", encoding="utf-8")

            def popen(cmd, **k):
                lances.append(cmd)
                return subprocess.Popen([sys.executable, "-I", "-X", "utf8", str(service)], **k)
            with zipfile.ZipFile(Path(d, "programme.zip"), "w") as z:
                z.writestr("python/python.exe", "x")
            R.dossier = lambda: Path(d)
            R.subprocess = SimpleNamespace(Popen=popen, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL)
            assert R.note("a", "é") == R.note("a", "é") == 0.9 and len(lances) == 1  # un seul lancement
            assert lances[0][0] == str(Path(d, "programme", "python", "python.exe")) and Path(lances[0][0]).is_file() and not list(Path(d).glob("programme-*"))
            for mauvais in ("nan", "stop"):
                assert R.note("a", mauvais) is None and R._etat == {"proc": None, "panne": True}
                assert R.note("a", "é") is None  # en panne : pas relancé à chaque fait
                R._etat["panne"] = False
            R.fermer()
            shutil.rmtree(Path(d, "programme"))
            Path(d, "programme.zip").write_text("abîmé")
            assert R.note("a", "é") is None and R._etat["panne"] and not list(Path(d).glob("programme*/"))  # rien à moitié sorti
    finally:
        R.fermer()
        R.dossier, R.subprocess = garde[:2]
        R._etat.update(garde[2])


def test_lecture():
    """Réponse coupée, chiffres, juge strict, PDF abîmé, sommaire d'un manuel."""
    assert qwen_tri.lire_reponse('{"faits": [{"texte": "a"}], "notions": [{"notion": "n"}, {"notion": "cou') == ([{"texte": "a"}], [{"notion": "n"}])
    assert qwen_tri.chiffres("0,05 et 238 609 311") == qwen_tri.chiffres("0.05 and 238,609,311") == {"0.05", "238609311"}
    page = "The default value of the heap option is 4 gigabytes on this server."
    rep = lambda **k: json.dumps({"verdict": "confirme", "citation": page, **k})  # noqa: E731
    assert qwen_verif.juger(rep(), page, "4 Go par défaut")[0] == "verifie"
    assert qwen_verif.juger(rep(), page, "8 Go par défaut")[0] == "non_verifie"
    assert qwen_verif.juger(rep(elements=[{"element": "Paper", "present": False}]), page, "4 Go")[0] == "non_verifie"
    assert qwen_verif.juger(rep(), page, page)[0] == "verifie"
    # phrase recopiée presque au mot près : retrouvée et rendue telle que la page l'écrit ; mots absents, ordre inversé, morceau inventé : refusée
    doc = "# Guide\n`scripts/seed.ts` populates a **fresh** DB with sample data. It never deletes the old rows by itself.\nRun `/advisor opus` to set it, or /advisor opus-mini.\n"
    r_ = qwen_doc.retrouver
    assert r_("scripts/seed.ts populates a fresh DB with sample data.", doc) == "scripts/seed.ts` populates a **fresh** DB with sample data."
    assert "never deletes" in r_("scripts/seed.ts populates a fresh DB ... the old rows by itself.", doc)  # ce que l'IA a sauté est montré
    assert r_("the old rows by itself. ... scripts/seed.ts populates a fresh DB", doc) == r_("scripts/seed.ts populates a fresh DB ... and removes all the users", doc) == r_("court", doc) == r_("scripts/seed.ts really ... populates a fresh DB with sample data.", doc) == ""
    long_ = "The /backup command saves the world. " + "word " * 80 + "It keeps ten copies.\n[…]\nAll inventories are wiped on restart. You can use C to write it."
    assert r_("The /backup command saves the world. ... It keeps ten copies.", long_) == "The /backup command saves the world."  # trop long à montrer : le vrai morceau, jamais un collage
    assert "[…]" not in r_("It keeps ten copies. ... All inventories are wiped on restart.", long_) and r_("You can use C# to write it.", long_) == ""
    danger = "Never run `git push --force` on the main branch, it destroys history."
    assert r_("git push --force is the best way.", danger, "git push --force") == r_("", danger, "git push --force") == "" and "Never run" in r_("git push --force", danger, "git push --force")
    assert "/advisor opus`" in r_("/advisor opus", doc, "/advisor opus") and r_("/advisor son", doc, "/advisor son") == r_("/advisor mini", doc, "opus") == ""
    assert all(C.passage_normal(r_(c_, doc, c_)) in C.passage_normal(doc) for c_ in ("scripts/seed.ts populates a fresh DB with sample data.", "/advisor opus"))  # le serveur commun la relit dans la page
    partiel = lambda e, texte: qwen_verif.juger(json.dumps({"verdict": "partiel", "citation": page, "elements": [{"element": e, "present": False}]}), texte, "4 Go")[0]  # noqa: E731
    assert partiel("HEAP option", page) == "verifie" and partiel("slash heap", page.replace("heap", "/heap")) == "non_verifie"  # la phrase citée n'est plus la même
    assert partiel("heap", page) == partiel("Paper", page) == partiel("eap option", page) == partiel("4", page) == "non_verifie"  # écrit tel quel : l'IA l'a vu, homonyme possible
    assert qwen_verif.autre_forme("slash heap", "use /heap") and qwen_verif.juger(json.dumps({"verdict": "partiel", "citation": page, "elements": []}), page, "4 Go")[0] == "non_verifie"
    assert not qwen_verif.autre_forme("HTTPS", "served over HTTP on port 80") and qwen_verif.juger('{"verdict": "absent", "elements": 5}', page)[0] == "non_verifie"
    tourne = page.replace("heap", "disk")  # une phrase de la page avec un mot changé : refusée sans IA
    assert "heap → disk" in qwen_verif.juger(rep(), page, tourne)[2] and qwen_verif.mot_remplace("4 Go par défaut", page) == ""
    garde, vus, note = qwen_tri.brut, [], qwen_verif.relecteur.note
    qwen_verif.relecteur.note = lambda *a: None  # relecteur absent : la seconde lecture reste
    try:
        for oppose, attendu in ((False, "verifie"), (True, "non_verifie"), (None, "non_verifie")):  # None : réponse illisible
            def brut(s, txt, c, forme=None, o=oppose):
                vus.append(c)
                return rep() if c == qwen_verif.CONSIGNE else "{" if o is None else json.dumps({"fait_dit": "a", "page_dit": "b", "oppose": o})
            qwen_tri.brut = brut
            assert qwen_verif.lire_fait("http://x", "4 Go par défaut", "https://d.org", page)[0] == attendu
        assert vus.count(qwen_verif.CONSIGNE_RELIRE) == 3
        assert qwen_verif.lire_fait(qwen_tri.astra_texte.URL, "4 Go par défaut", "https://d.org", page)[0] == "verifie" and len(vus) == 7  # ChatGPT : une seule lecture
        assert qwen_verif.lire_fait("http://x", "8 Go par défaut", "https://d.org", page)[0] == "non_verifie" and len(vus) == 8  # déjà refusé : pas de seconde lecture
        for n, attendu in ((qwen_verif.relecteur.SEUIL, "verifie"), (0.001, "non_verifie")):  # relecteur installé : il décide, sans seconde lecture
            qwen_verif.relecteur.note = lambda preuve, fait, n=n: n if (preuve, fait) == (page, "4 Go par défaut") else 1 / 0
            assert qwen_verif.lire_fait("http://x", "4 Go par défaut", "https://d.org", page)[0] == attendu
        assert len(vus) == 11 and vus.count(qwen_verif.CONSIGNE_RELIRE) == 3 and vus.count(qwen_verif.CONTREDIRE) == 1  # refus du relecteur : le contradicteur relit (ici, réponse sans verdict : refus gardé)
        for avis, attendu in (("tout", "verifie"), ("partie", "non_verifie"), ("non", "non_verifie")):
            lus = []
            qwen_tri.brut = lambda s, txt, c, forme=None, a=avis: rep() if c == qwen_verif.CONSIGNE else lus.append((c, forme, txt)) or json.dumps({"verdict": a})  # noqa: B023
            assert qwen_verif.lire_fait("http://x", "4 Go par défaut", "https://d.org", page, "Mémoire")[::2] == ((attendu, "") if avis == "tout" else (attendu, "Relecteur : la phrase de la page ne prouve pas tout le fait"))
            assert [x[:2] for x in lus] == [(qwen_verif.CONTREDIRE, qwen_verif.CONTREDIRE_FORME)] and lus[0][2].startswith("FAIT (Mémoire) : 4 Go") and page in lus[0][2]
        assert qwen_verif.lire_fait("http://x", "8 Go par défaut", "https://d.org", page)[0] == "non_verifie" and len(lus) == 1  # refusé par le premier juge : jamais rattrapé
        qwen_tri.LEGERS.add("http://x")  # petit modèle : pas mesuré, le refus du relecteur reste
        assert qwen_verif.lire_fait("http://x", "4 Go par défaut", "https://d.org", page)[0] == "non_verifie" and len(lus) == 1
        qwen_tri.LEGERS.clear()
        def lent(s, txt, c, forme=None):  # trop lent pendant la relecture : l'erreur remonte, la page est sautée par l'appelant
            if c == qwen_verif.CONSIGNE:
                return rep()
            raise TimeoutError("timed out")
        qwen_tri.brut = lent
        try:
            raise AssertionError(qwen_verif.lire_fait("http://x", "4 Go par défaut", "https://d.org", page))
        except TimeoutError:
            pass
    finally:
        qwen_tri.brut, qwen_verif.relecteur.note = garde, note
    test_relecteur()
    assert qwen_doc.pdf_en_texte(b"%PDF-1.4 casse") == "" and qwen_doc.lisible("Réglage à 0,05") and not qwen_doc.lisible("ab\ufffd\x01cd")
    lignes_pdf = b"BT /F 12 Tf 40 700 Td (npm install --save-dev essai) Tj 0 -20 Td (claude mcp add essai) Tj 0 -20 Td (" + b"mot " * 60 + b") Tj ET"
    pdf = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj "
           b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 2000 800]/Contents 4 0 R/Resources<</Font<</F<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>endobj "
           b"4 0 obj<</Length " + str(len(lignes_pdf)).encode() + b">>stream\n" + lignes_pdf + b"\nendstream endobj\ntrailer<</Root 1 0 R>>\n%%EOF")
    assert qwen_doc.pdf_en_texte(pdf).splitlines()[:2] == ["npm install --save-dev essai", "claude mcp add essai"]
    import tempfile
    with tempfile.TemporaryDirectory() as d:  # même lecteur pour un PDF ajouté par la personne
        (Path(d) / "a.pdf").write_bytes(pdf)
        assert documents.lire_texte(Path(d) / "a.pdf").startswith("npm install --save-dev essai")
    assert "Description de la vidéo" in qwen_tri.CONSIGNE
    f = [{"texte": "Commande : /rnm reload"}, {"texte": "view-distance=8"}]
    qwen_tri.marquer_lecteur2(f, "- 00:05 view-distance=8 | [lecteur 2] /rnm rel0ad\n- 00:09 reload")
    assert f[0].get("lecteur2") and "lecteur2" not in f[1]
    llama, azure = {"sujet": "-t", "texte": "cœurs", "source": {"video": "doc_llama_cpp"}}, "https://learn.microsoft.com/fr-fr/azure/x"
    assert C.niveau(azure, llama) == "autre" and C.niveau(azure, {"texte": "Sous Windows 11"}) == "officielle"
    assert C.niveau("https://github.com/ggml-org/llama.cpp/blob/master/docs/x.md", llama) == "officielle"
    assert C.niveau("https://git-scm.com/docs/git-commit", {"texte": "git commit --amend"}) == "officielle" and C.niveau("https://git-scm.com/docs/git-commit", llama) == "autre"
    vllm = {"texte": "vLLM : --max-model-len fixe la longueur maximale."}  # la doc à jour seulement, pas celle d'une ancienne version
    assert [C.niveau(f"https://docs.vllm.ai/en/{v}/x", vllm) for v in ("latest", "stable", "v0.8.5")] == ["officielle", "officielle", "autre"]
    assert {C.niveau(u, vllm) for u in ("https://docs.vllm.ai/en/latest/../v0.8.5/x", "https://docs.vllm.ai/en/latest/%2E%2e/v0.8.5/x", "https://mal.com\\@docs.vllm.ai/en/latest/x")} == {"autre"}
    ray, xinf = {"sujet": "Port RPC", "texte": "Ray : le port est 55555"}, {"sujet": "max_num_seqs", "texte": "Xinference : 16 par défaut"}
    assert C.niveau("https://docs.ray.io/en/latest/serve/x", ray) == "officielle" == C.niveau("https://inference.readthedocs.io/en/latest/x", xinf)
    assert C.niveau("https://docs.ray.io/en/releases-2.9/x", ray) == "autre" == C.niveau("https://autre.readthedocs.io/en/latest/x", xinf) == C.niveau("https://docs.ray.io/en/latest/x", xinf) == C.niveau("https://docs.ray.io/en/latest/x", {"texte": "Le plugin anti X-ray cache les minerais."})
    assert C.niveau("https://docs.vllm.ai/en/latest/x", llama) == "autre" == C.niveau("https://docs.vllm.ai.mal.com/en/latest/x", vllm)
    assert C.niveau("https://code.claude.com/docs/x", llama) == "autre" and C.niveau("https://code.claude.com/docs/x", {"theme": "outils-ia", "texte": "x"}) == "officielle"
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

    avis2 = []

    def faux_qwen(serveur, texte, consigne, forme=None):
        if consigne == qwen_verif.SECOND_AVIS:
            return json.dumps({"verdict": avis2.pop(0) if avis2 else "doute"})
        if consigne == qwen_verif.DANS_VIDEO_CONSIGNE:
            dedans = "reloads all" in texte
            return json.dumps({"verdict": "dit" if dedans else "absent", "citation": page[:60] if dedans else ""})
        if consigne == qwen_verif.A_VERIFIER_CONSIGNE:
            return '{"verifier": true}'
        if consigne == qwen_verif.MEME_CONSIGNE:
            return '{"origine": "MythicMobs", "page": "MythicMobs", "meme": true}'
        pour = "does not reload" not in texte
        return json.dumps({"verdict": "confirme" if pour else "contredit", "citation": page[:60] if pour else autre[4:60], "raison": "r", "fait_dit": "", "page_dit": "", "oppose": False})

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
            for reponses, attendu in ((["fait_tient"] * 3 + ["fait_faux"], "conflit"), (["fait_tient"] * 4, "verifie")):  # second avis : 4 sur 4
                avis2[:] = reponses
                deux = qwen_verif.verifier_fait("srv", fait, "v_dedans", "u")
                assert not avis2 and deux["statut"] == attendu and ("fausse alerte" in deux["note"]) == (attendu == "verifie"), deux
            Path(tmp, "v_l2.md").write_text("- 00:05 a | [lecteur 2] view-distance=3 pour le serveur | view-distance=8 pour le serveur", encoding="utf-8")
            for verdict, cite, attendu in (("deforme", "view-distance=3 pour le serveur", None), ("deforme", "view-distance=8 pour le serveur", "non_verifie"),
                                           ("dit", "view-distance=3 pour le serveur", "lecteur2"), ("dit", "view-distance=8 pour le serveur", None)):
                qwen_tri.brut = lambda *a, **k: json.dumps({"verdict": verdict, "citation": cite})
                assert (qwen_verif.dans_la_video("srv", fait, "v_l2") or [None])[0] == attendu, (verdict, cite)
            qwen_tri.brut = faux_qwen
            appels.clear()
            ko = qwen_verif.verifier_fait("srv", fait, "v_dehors", "u")  # absent de la vidéo : aucune recherche web
            assert not appels and ko["statut"] == "non_verifie" and "Absent de la vidéo" in ko["note"], ko
            pages.pop("https://minecraft.wiki/w/x")
            assert qwen_verif.verifier_fait("srv", fait, "v_dedans", "u")["statut"] == "verifie"  # une seule source, sans conflit
            appels.clear()
            assert qwen_verif.dans_la_video("srv", fait, "v_inconnue") is None  # analyse introuvable : comme avant
            qwen_verif.verifier_fait("srv", fait, "v_inconnue", "u")
            assert appels
            # recherche poussée d'un fait « Probable » : confirmé par une page officielle, puis plus repris
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{**fait, "id": "F00001", "source": {"video": "v"}, "statut": "probable", "preuve": "https://blog.fr/a", "note": "n", "date": "x"}])
            assert len(qwen_verif.a_approfondir()) == 1 and qwen_verif.approfondir_paquet("srv") == 1
            pousse = C.lire(C.base() / "faits.jsonl")[0]
            assert pousse["date"] == "x" and pousse["verifie_le"] == qwen_verif.date.today().isoformat()  # nouvelle conclusion, nouvelle date
            assert pousse["statut"] == "verifie" and pousse["approfondi"] and not qwen_verif.a_approfondir(), pousse
            # 2 recherches prévues : la 2e ne part pas, la 1re a déjà prouvé le fait
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{**fait, "id": "F00002", "source": {"video": "v"}, "statut": "probable", "preuve": "https://blog.fr/a", "note": "n", "date": "x"}])
            vraies, qwen_verif.requetes_poussees = qwen_verif.requetes_poussees, lambda s, f: ["q1", "q2"]
            appels.clear()
            assert qwen_verif.approfondir_paquet("srv") == 1 and {q.split()[0] for q in appels} == {"q1"}, appels
            # rien trouvé : la 2e attend la fin de tout le reste, avec ce que la 1re a lu, puis ne revient plus
            lu, seul = [], lambda: C.lire(C.base() / "faits.jsonl")[0]
            pages_, preuves_ = qwen_verif.pages_poussees, qwen_verif.chercher_preuves
            def rien(s, sortie, f, confs, pages, sauf, contres, **k):
                lu.append((pages, set(sauf), [tuple(c) for c in confs], list(contres)))
                contres.append(("https://c.fr/x", "autre", "contredit", "extrait"))
                return {"statut": "probable", "preuve": "https://blog.fr/a", "note": "n"}
            qwen_verif.pages_poussees, qwen_verif.chercher_preuves = lambda f, q, deja: [f"https://{q}.fr/p"], rien
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{**fait, "id": "F00003", "source": {"video": "v"}, "statut": "probable", "preuve": "https://blog.fr/a", "note": "n", "date": "x"}])
            assert qwen_verif.approfondir_paquet("srv") == 1 and len(lu) == 1 and seul()["seconde"]["requete"] == "q2", seul()
            assert pousser() == {"approfondir": 0, "relire": 0, "secondes": 1, "a_chercher": 1} and not qwen_verif.a_approfondir()
            assert not qwen_verif.a_seconder([{**seul(), "statut": "verifie"}]) and not qwen_verif.a_seconder([{**seul(), "reessayer": True}])  # prouvé autrement, ou déjà dans la file normale
            from unittest.mock import patch
            deux_sujets = [{**seul(), "id": "AUTRE", "theme": "inconnu-x"}, seul()]
            with patch.object(C, "but_du_theme", lambda t: t == fait["theme"]), patch.object(C, "a_prouver", lambda t: True):
                assert [f["id"] for f in qwen_verif.a_seconder(deux_sujets)] == ["F00003", "AUTRE"]  # les sujets suivis d'abord, comme la 1re recherche
            with patch.object(C, "garde_au_travail", lambda t: True), patch.object(C, "en_pause", lambda t: True):
                assert qwen_verif.arretes()["en_pause"] == 1  # l'écran dit pourquoi elle ne partira pas
            qwen_verif.pages_poussees = lambda *a: (_ for _ in ()).throw(OSError())
            assert qwen_verif.approfondir_paquet("srv", secondes=True) == 1 and seul()["seconde"] and (pousser()["secondes"], pousser()["a_chercher"]) == (0, 1)  # web en panne : gardée pour demain, et toujours dite « à chercher »
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{k: v for k, v in seul().items() if k != "approfondi_essai"}])
            qwen_verif.pages_poussees = lambda f, q, deja: [f"https://{q}.fr/p"]
            assert qwen_verif.approfondir_paquet("srv", secondes=True) == 1 and "seconde" not in seul() and not pousser()["secondes"], seul()
            assert lu[1] == (["https://q2.fr/p"], {"blog.fr", "q1.fr"}, lu[0][2], [("https://c.fr/x", "autre", "contredit", "extrait")]), lu
            lu.clear()
            assert "seconde" not in qwen_verif.pousser_un("srv", seul(), deux=True) and [x[0] for x in lu] == [["https://q1.fr/p"], ["https://q2.fr/p"]]  # pour une autre machine : les deux de suite
            qwen_verif.pages_poussees, qwen_verif.chercher_preuves = pages_, preuves_
            qwen_verif.requetes_poussees = vraies
            # « Non vérifié » faute de page et « En conflit » : repris ; un avis ou une erreur de lecture de la vidéo : jamais
            auj, vieux = ((qwen_verif.date.today() - qwen_verif.timedelta(days=n)).isoformat() for n in (0, 31))
            C.ecrire_jsonl(C.base() / "faits.jsonl", [
                {**fait, "id": "F1", "source": {"video": "v"}, "statut": "non_verifie", "preuve": "", "note": "Aucune page ne le confirme. x", "date": "x"},
                {**fait, "id": "F2", "source": {"video": "v"}, "statut": "conflit", "preuve": "https://blog.fr/a", "note": "En conflit.", "date": "x", "approfondi": vieux},
                {**fait, "id": "F3", "source": {"video": "v"}, "statut": "non_verifie", "preuve": "", "note": "Avis ou pub : jamais vérifié.", "date": "x"},
                {**fait, "id": "F4", "source": {"video": "v"}, "statut": "conflit", "preuve": "https://blog.fr/a", "note": "En conflit.", "date": "x",
                 "approfondi": qwen_verif.date.today().isoformat()}])
            assert [f["id"] for f in qwen_verif.a_approfondir()] == ["F1", "F2"]
            assert qwen_verif.approfondir_paquet("srv") == 2
            repris = {f["id"]: f for f in C.lire(C.base() / "faits.jsonl")}
            assert repris["F1"]["statut"] == "verifie" and repris["F1"]["approfondi"] and not qwen_verif.a_approfondir(), repris
            # « reessayer » : un fait déjà cherché repart une seule fois, après les faits neufs et les vidéos ; web en panne : il garde sa place
            neuf = {**fait, "source": {"video": "v"}, "statut": "probable", "preuve": "https://blog.fr/a", "note": "n", "date": "x"}
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{**neuf, "id": "F1", "approfondi": auj, "reessayer": True}, {**neuf, "id": "F2"}])
            compte = lambda: tuple(qwen_verif.arretes()[k] for k in ("sans_but", "en_pause"))  # noqa: E731
            assert compte() == (0, 0)
            deux, garde = C.lire(C.base() / "faits.jsonl"), (C.but_du_theme, C.en_pause)
            C.but_du_theme = lambda t: ""  # sujet sans but : ses 2 faits n'avanceraient jamais, l'accueil doit le dire
            sans, noms = compte(), qwen_verif.arretes()["sujets_sans_but"]
            C.but_du_theme, C.en_pause = lambda t: "x", lambda t: True
            candidat, attend = C.base() / "candidats" / "pause_essai.json", C.en_attente
            candidat.parent.mkdir(exist_ok=True)
            candidat.write_text(json.dumps({"faits": [deux[0]]}), encoding="utf-8")
            C.en_attente = C.en_pause
            pause = compte()  # les 2 faits de la base et celui qui n'est pas encore vérifié
            candidat.unlink()
            C.but_du_theme, C.en_pause, C.en_attente = *garde, attend
            assert len(deux) == 2 and sans == (2, 0) and noms == [(deux[0]["theme"], 2)] and pause == (0, 3), (sans, noms, pause)
            assert pousser() == {"approfondir": 1, "relire": 1, "secondes": 0, "a_chercher": 2} and [f["id"] for f in qwen_verif.a_approfondir()] == ["F2", "F1"]
            fige = C.lire(C.base() / "faits.jsonl")
            assert qwen_verif.approfondir_paquet("srv", anciens=True) == 1 and pousser() == {"approfondir": 1, "relire": 0, "secondes": 0, "a_chercher": 1}  # le tour des anciens laisse le fait neuf
            C.ecrire_jsonl(C.base() / "faits.jsonl", fige)
            assert qwen_verif.approfondir_paquet("srv") == 1 and pousser() == {"approfondir": 0, "relire": 1, "secondes": 0, "a_chercher": 1}
            vraies, qwen_verif.pages_poussees = qwen_verif.pages_poussees, lambda *a: (_ for _ in ()).throw(OSError())
            assert qwen_verif.approfondir_paquet("srv") == 1 and C.lire(C.base() / "faits.jsonl")[0]["reessayer"] and not qwen_verif.a_approfondir()
            assert pousser() == {"approfondir": 0, "relire": 0, "secondes": 0, "a_chercher": 1}  # recherche web en panne : plus aujourd'hui, mais pas « déjà cherché »
            # recherche web saturée : 3 échecs de suite arrêtent le paquet, les autres faits gardent leur tour pour dans une heure (les vidéos passent, voir travailleur.py)
            fige = C.lire(C.base() / "faits.jsonl")
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{**neuf, "id": f"W{n}"} for n in range(20)])
            assert pousser()["approfondir"] == 20 and not qwen_verif.web_repos()
            qwen_verif.approfondir_paquet("srv")
            marque = C.donnees() / "web_panne.txt"
            assert sum("approfondi_essai" in f for f in C.lire(C.base() / "faits.jsonl")) == 3 and pousser()["approfondir"] == 17 and 3500 < qwen_verif.web_repos() - time.time() <= 3600
            marque.write_text(str(time.time() - qwen_verif.WEB_REPOS_S - 1), encoding="utf-8")
            assert not qwen_verif.web_repos()  # une heure après : elles reprennent
            marque.unlink()
            sans = {**neuf, "id": "S1", "statut": "non_verifie", "preuve": "", "note": f"{qwen_verif.SANS_WEB} : 503", "texte": "Paper 1.21 demande Java 21."}
            C.ecrire_jsonl(C.base() / "faits.jsonl", [sans])
            assert [f["id"] for f in qwen_verif.a_approfondir()] == ["S1"]  # le web était en panne à sa première vérification : il repart
            qwen_verif.pages_poussees = lambda *a: []
            assert qwen_verif.approfondir_paquet("srv") == 1 and not qwen_verif.a_approfondir() and not C.lire(C.base() / "faits.jsonl")[0]["note"].startswith(qwen_verif.SANS_WEB)  # cherché : une seule fois
            C.ecrire_jsonl(C.base() / "faits.jsonl", fige)
            qwen_verif.pages_poussees = vraies
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{**f, "approfondi_essai": ""} for f in C.lire(C.base() / "faits.jsonl")])
            assert qwen_verif.approfondir_paquet("srv") == 1 and "reessayer" not in C.lire(C.base() / "faits.jsonl")[0] and not qwen_verif.a_approfondir()
            # vidéo qui déforme : écartée sans recherche web
            qwen_tri.brut = lambda s, t, c, f=None: json.dumps({"verdict": "deforme", "citation": "Transcription : The /mm reload command", "raison": "r"}) \
                if c == qwen_verif.DANS_VIDEO_CONSIGNE else faux_qwen(s, t, c)
            appels.clear()
            df = qwen_verif.verifier_fait("srv", fait, "v_dedans", "u")
            assert not appels and df["statut"] == "non_verifie" and "déforme" in df["note"], df
    finally:
        qwen_tri.brut, C.recherche_web, qwen_doc.telecharger, os.environ["CYCLE_ANALYSES"] = avant


def test_fichier_lu(tmp):
    """Un fichier ouvert par un autre programme pendant qu'on le remplace : on attend qu'il soit libre."""
    import threading
    p = tmp / "lu.json"
    C.ecrire_atomique(p, "1")
    f = open(p)  # noqa: SIM115
    threading.Timer(0.4, f.close).start()
    C.ecrire_atomique(p, "2")
    assert p.read_text() == "2"


def test_sujets(tmp):
    """Sujets en pause, en priorité, et actualité quotidienne."""
    __import__("shutil").rmtree(C.donnees(), ignore_errors=True)
    regler = lambda **k: (tmp / "reglages.json").write_text(json.dumps({"buts": {"a": "but a", "b": "but b", "c": "but c"}, **k}), encoding="utf-8")  # noqa: E731
    cand = C.base() / "candidats"
    for nom, themes in (("va", ["a"]), ("vb", ["b"]), ("vbc", ["b", "c"]), ("vide", []), ("inconnu", ["zzz"])):
        C.ecrire_atomique(cand / f"{nom}.json", json.dumps({"faits": [{"theme": t, "texte": "t"} for t in themes]}))
    C.ecrire_jsonl(C.base() / "faits.jsonl", [{"id": f"F{t}", "theme": t, "texte": "t", "statut": "probable", "source": {"video": "v"}, "preuve": ""} for t in "abc"])
    C.ecrire_jsonl(C.manques_fichier(), [{"theme": t, "notion": t, "statut": "doc_a_lire", "videos": []} for t in "abc"])
    vus = lambda: {p.stem for p in qwen_verif.candidats_en_attente()}  # noqa: E731
    sujets = lambda l: [x["theme"] for x in l]  # noqa: E731
    regler()
    assert len(vus()) == 5 and sujets(qwen_doc.a_lire()) == ["a", "b", "c"]
    regler(pauses=["b"])  # b attend ; un fichier mêlé passe ; un sujet sans but n'est pas « en attente »
    assert vus() == {"va", "vbc", "vide", "inconnu"} and sujets(qwen_doc.a_lire()) == sujets(qwen_verif.a_approfondir()) == ["a", "c"]
    regler(priorites=["c"])  # aucune vidéo en attente : c d'abord, puis les autres
    assert len(vus()) == 5 and qwen_verif.candidats_en_attente()[0].stem == "vbc" and sujets(qwen_doc.a_lire()) == ["c", "a", "b"]
    C.ecrire_atomique(C.donnees() / "file" / "a_faire" / "x.txt", "u")  # une vidéo attend : les autres sujets passent après elle
    assert vus() == {"vbc", "vide", "inconnu"} and sujets(qwen_doc.a_lire()) == ["c"] and qwen_verif.reste() == 4
    regler(priorites=["c"], pauses=["c"])
    assert not C.actif("c")  # la pause gagne
    (C.donnees() / "file" / "a_faire" / "x.txt").unlink()

    appels, avant = [], C.recherche_web
    page = lambda u: {"url": u, "title": "Titre\nlong"}  # noqa: E731
    try:
        C.recherche_web = lambda q, **k: appels.append((q, k)) or (_ for _ in ()).throw(OSError("panne"))
        regler(veille={"a": "mot un, mot deux", "b": " ", "c": "x"}, pauses=["c"])
        assert a_faire()["veille"] == 1 and lancer("veille") == 0 and a_faire()["veille"] == 0  # panne : nouvel essai plus tard
        assert veille.etat()["a"].get("jour") is None
        C.ecrire_atomique(veille.fichier(), "{}")
        C.recherche_web = lambda q, **k: appels.append((q, k)) or [page("https://s.fr/1"), page("https://www.youtube.com/watch?v=1"), page("https://s.fr/" + q[-2:]), page("https://s.fr/9")]
        appels.clear()
        assert lancer("veille") == 4 and [q for q, _ in appels] == ["mot un", "mot deux"] and appels[0][1]["apres"] == "7d"
        neufs = [m for m in C.lire(C.manques_fichier()) if m.get("source") == "veille"]
        assert len({m["url"] for m in neufs}) == 4 and neufs[0]["notion"] == "Titre long" and a_faire()["veille"] == 0
        assert (C.base() / "VEILLE.md").read_text(encoding="utf-8").count("https://") == 4
        C.ecrire_atomique(veille.fichier(), "{}")
        assert lancer("veille") == 0  # mêmes pages : rien en double
    finally:
        C.recherche_web = avant


def test_recherche(tmp):
    """Recherche de vidéos avec un faux yt-dlp et une fausse recherche web : chaînes fiables, manques, doublons, limite, reprise."""
    import hashlib
    shutil_rmtree = __import__("shutil").rmtree
    shutil_rmtree(C.donnees(), ignore_errors=True)
    C.analyses().mkdir(parents=True)
    (tmp / "reglages.json").write_text(json.dumps({"profil": "potato", "buts": {"minecraft-serveur": "gérer un serveur"}, "videos_par_jour": 5}), encoding="utf-8")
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
        (tmp / "reglages.json").write_text(json.dumps({"profil": "potato", "buts": {"minecraft-serveur": "gérer un serveur"}, "videos_par_jour": 4}), encoding="utf-8")
        C.manque("minecraft-serveur", "gamma", "p")
        assert recherche.restant_jour() == 0 and a_faire()["recherche"] == 0
    finally:
        recherche._yt, C.recherche_web = avant


def test_pourcents():
    r = json.dumps({"verdict": "confirme", "citation": "Le coût de la recherche est connu."})
    for page, attendu in (("a coûté 179 $ au total", "non_verifie"), ("baisse de 179 percent", "verifie"), ("baisse de 179 %", "verifie")):
        assert qwen_verif.juger(r, "Le coût de la recherche est connu. " + page, "Le coût baisse de 179%")[0] == attendu, page


def test_revoir(tmp):
    """Vieux fait : phrase toujours là, page changée mais confirmée ailleurs, panne, deux échecs, puis fait retrouvé."""
    from datetime import date, timedelta
    (tmp / "reglages.json").write_text(json.dumps({"buts": {"minecraft-serveur": "gérer un serveur"}}), encoding="utf-8")
    il_y_a = lambda n: (date.today() - timedelta(days=n)).isoformat()  # noqa: E731
    phrase, off, jour = "The /mm reload command reloads all configs.", "https://docs.papermc.io/a", il_y_a(0)
    fait = {"id": "F00001", "theme": "minecraft-serveur", "sujet": "s", "texte": "/mm reload recharge tout", "type": "outil", "source": {"video": "v"},
            "statut": "verifie", "preuve": off, "note": f"[officielle] {off} : Qwen : oui Citation : « {phrase} »", "date": il_y_a(200)}
    f = lambda **k: {**fait, **k}  # noqa: E731
    assert [x["id"] for x in qwen_verif.a_revoir([f(id="a", date=il_y_a(100)), f(id="b"), f(id="c", verifie_le=il_y_a(3)), f(id="d", statut="probable"),
            f(id="e", theme="roblox"), f(id="g", revoir_rate=il_y_a(6)), f(id="h", date=il_y_a(150), revoir_rate=il_y_a(7))])] == ["b", "h", "a"]
    # fait daté (version ou année) : revu après 30 jours, pas 90 ; « 1.0 » seul n'est pas une version
    assert [x["id"] for x in qwen_verif.a_revoir([f(id="v", texte="MythicMobs 5.5.1 est sorti", date=il_y_a(40)),
            f(id="w", texte="température 1.0", date=il_y_a(40)), f(id="x", texte="en 2026", date=il_y_a(20))])] == ["v"]
    deux = f(preuve="https://github.com/a", note="[reconnue] https://github.com/a : Citation : « une phrase » ; [reconnue] https://spigotmc.org/b : Qwen : x Citation : « deux")
    assert qwen_verif.preuves_notees(deux) == [("https://github.com/a", "une phrase"), ("https://spigotmc.org/b", "")]  # note coupée : pas de citation
    pages, avis, web = {off: "Intro. " + phrase}, [], []
    avant = qwen_tri.brut, C.recherche_web, qwen_doc.telecharger

    def lire(u):
        if u not in pages:
            raise OSError("404")
        return pages[u]

    def chercher(q, **k):
        if web is None:
            raise OSError("panne")
        return [{"url": u} for u in web]

    def qwen(s, t, c, forme=None):
        avis.append(t)
        return json.dumps({"verdict": "confirme" if phrase in t else "absent", "citation": phrase if phrase in t else "", "raison": "r", "fait_dit": "", "page_dit": "", "oppose": False})

    def passer(x):
        C.ecrire_jsonl(C.base() / "faits.jsonl", [x])
        assert qwen_verif.revoir_paquet("srv") == 1
        return C.lire(C.base() / "faits.jsonl")[0]
    qwen_tri.brut, C.recherche_web, qwen_doc.telecharger = qwen, chercher, lire
    try:
        r = passer(fait)
        assert not avis and r["verifie_le"] == jour and r["note"] == fait["note"] and r["date"] == fait["date"]  # sans IA
        pages[off], pages["https://docs.papermc.io/b"], web[:] = "Autre texte.", phrase, ["https://docs.papermc.io/b"]
        r = passer(fait)
        assert avis and r["statut"] == "verifie" and r["preuve"].endswith("/b") and r["verifie_le"] == jour  # nouvelle preuve
        web = None
        r = passer(fait)
        assert r["statut"] == "verifie" and r["revoir_essai"] == jour and "verifie_le" not in r and not r.get("revoir_rate")  # panne : rien n'est compté
        web = []
        r = passer(fait)
        assert r["statut"] == "verifie" and r["revoir_rate"] == jour and not qwen_verif.a_revoir([r])  # premier échec : encore « Vérifié »
        r = passer({**r, "revoir_rate": il_y_a(8)})
        assert r["statut"] == "non_verifie" and r["avant"]["preuve"] == off and r["avant"]["date"] == il_y_a(200) and "plus confirmé" in r["note"], r
        C.ecrire_jsonl(C.base() / "faits.jsonl", [{**r, "statut": "probable", "preuve": "https://blog.fr/a"}])
        web = ["https://docs.papermc.io/b"]
        assert qwen_verif.approfondir_paquet("srv") == 1 and "avant" not in C.lire(C.base() / "faits.jsonl")[0]  # retrouvé

        # la page officielle donne maintenant une autre valeur : nouvelle version, l'ancienne est gardée avec ses dates
        avis_version, ecrit = [], ["Le prix est de 20 dollars."]
        neuve = "The current price is 20 dollars per month."

        def qwen2(s, t, c, forme=None):
            if c == qwen_verif.CONSIGNE_REECRIRE:
                return json.dumps({"texte": ecrit[0]})
            if c == qwen_verif.CONSIGNE_VERSION:
                return json.dumps({"verdict": avis_version.pop(0)})
            if c == qwen_verif.CONSIGNE_ACTUEL:
                return json.dumps({"verdict": "actuel"})
            return json.dumps({"verdict": "contredit" if "10 dollars" in t.split("Extrait")[0] else "confirme", "citation": neuve, "raison": "r", "fait_dit": "", "page_dit": "", "oppose": False})
        qwen_tri.brut, web = qwen2, []
        prix = f(texte="Le prix est de 10 dollars.", note=f"[officielle] {off} : Citation : « The price is 10 dollars per month. »")
        pages[off] = neuve
        base = lambda: C.lire(C.base() / "faits.jsonl")  # noqa: E731
        for reponses, texte in ((["remplace", "autre"], ecrit[0]), ([], ""), ([], "Le prix est de 30 dollars.")):  # doute, rien d'écrit, chiffre inventé
            avis_version[:], ecrit[0] = reponses, texte
            assert passer(prix)["statut"] == "verifie" and len(base()) == 1 and not avis_version
        avis_version[:], ecrit[0] = ["remplace"] * 2, "Le prix est de 20 dollars."
        passer(prix)
        a, b = base()
        assert a["remplace_par"] == b["id"] == "F00002" and a["statut"] == "non_verifie" and a["avant"]["date"] == il_y_a(200) and a["verifie_le"] == jour, a
        assert b["statut"] == "verifie" and b["preuve"] == off and b["date"] == jour and not qwen_verif.a_revoir() and not qwen_verif.a_approfondir()
        C.valider(b)
        pages["https://docs.papermc.io/neuf"], avis_version[:] = neuve, ["autre"]
        C.ecrire_jsonl(C.base() / "faits.jsonl", [{**prix, "date": jour}, {**b, "preuve": "https://docs.papermc.io/neuf", "compare": "F00001"}])
        assert qwen_verif.revoir_paquet("srv") == 1 and base()[0] == {**prix, "date": jour} and "compare" not in base()[1]  # deux choses différentes : rien ne change
        # un nouveau fait très proche : l'ancien est revu tout de suite, même récent
        for page, remplace in ((neuve, True), ("The price is 10 dollars per month.", False)):  # sa phrase est toujours là : les deux restent
            pages[off], pages["https://docs.papermc.io/neuf"] = page, neuve
            avis_version[:] = ["remplace"] * 2
            C.ecrire_jsonl(C.base() / "faits.jsonl", [{**prix, "date": jour}, {**b, "preuve": "https://docs.papermc.io/neuf", "compare": "F00001"}])
            assert qwen_verif.revoir_paquet("srv") == 1 and len(base()) == 2
            a, b2 = base()
            assert (a.get("remplace_par") == "F00002") == remplace and "compare" not in b2 and not qwen_verif.a_revoir(), a
    finally:
        qwen_tri.brut, C.recherche_web, qwen_doc.telecharger = avant


def test_defauts(tmp):
    """Défauts trouvés en relecture le 16/12/2026 : un contrôle par défaut."""
    # une page officielle qui renvoie ailleurs compte pour le site où elle arrive
    import io
    import urllib.request
    from datetime import date, timedelta

    class Reponse(io.BytesIO):
        url, headers = "https://blog.exemple.fr/x", __import__("email.message").message.Message()
    (tmp / "reglages.json").write_text(json.dumps({"buts": {"minecraft-serveur": "gérer un serveur", "minecraft-plugins": "choisir"}}), encoding="utf-8")
    off, phrase = "https://docs.papermc.io/prix", "The plan costs 10 dollars per month."
    avant = urllib.request.urlopen, qwen_tri.brut, C.recherche_web, qwen_doc.telecharger, qwen_doc.chercher_page, qwen_doc.bon_sujet, qwen_tri.demander
    confirme = lambda s, t, c, forme=None: json.dumps({"verdict": "confirme", "citation": phrase, "raison": "r", "fait_dit": "", "page_dit": "", "oppose": False})  # noqa: E731
    f = {"theme": "minecraft-serveur", "sujet": "offre", "texte": "L'offre coûte 10 dollars par mois.", "type": "outil", "source": {"video": "v"}}
    try:
        urllib.request.urlopen = lambda *a, **k: Reponse(phrase.encode())
        qwen_tri.brut, C.recherche_web = confirme, lambda q, **k: [{"url": off}]
        r = qwen_verif.chercher_preuves("s", {**f, "statut": "non_verifie", "preuve": "", "note": ""}, f, [])
        assert r["statut"] != "verifie" and r["preuve"] == Reponse.url and qwen_doc.arrivee(off) == Reponse.url, r
        # page trop lente pour le modèle : la page suivante est lue ; moteur arrêté : l'erreur remonte (jamais « rien trouvé » à la place)
        def lent(s_, t_, c, forme=None):
            assert forme is (qwen_verif.RELIRE_FORME if c == qwen_verif.CONSIGNE_RELIRE else qwen_verif.JUGEMENT)
            if "/lente" in t_:
                raise TimeoutError("timed out")
            return confirme(s_, t_, c)
        qwen_tri.brut, qwen_doc.telecharger = lent, lambda u, *a, **k: phrase
        r = qwen_verif.chercher_preuves("s", {**f, "statut": "non_verifie", "preuve": "", "note": ""}, f, confs_ := [], pages=["https://docs.papermc.io/lente", "https://minecraft.wiki/w/prix"])
        assert len(confs_) == 1 and "minecraft.wiki" in confs_[0][0], (r, confs_)
        # déjà une preuve : une page quelconque n'est plus lue (elle ne peut rien changer), une officielle l'est ; sans preuve, ou pour la base commune, tout est lu
        quelconque, lues = ["https://blog.exemple.fr/a", "https://autre.exemple.org/b"], []
        qwen_tri.brut, qwen_doc.telecharger = confirme, lambda u, *a, **k: lues.append(u) or phrase
        deja = lambda: [("https://un.exemple.com/x", "autre", "n")]  # noqa: E731
        for confs_, pages, contre, attendu in ((deja(), quelconque, None, []), (deja(), [*quelconque, "https://docs.papermc.io/prix"], None, ["https://docs.papermc.io/prix"]),
                                               ([], quelconque, None, quelconque[:1]), (deja(), quelconque, [], quelconque)):
            lues.clear()
            r = qwen_verif.chercher_preuves("s", {**f, "statut": "non_verifie", "preuve": "", "note": ""}, f, confs_, pages=pages, contre_out=contre)
            assert lues == attendu and r["statut"] == ("verifie" if "papermc" in str(attendu) else "probable"), (lues, r)
        qwen_doc.telecharger = lambda u, *a, **k: phrase
        def arrete(*a, **k):
            raise ConnectionRefusedError("moteur arrêté")
        qwen_tri.brut = arrete
        try:
            qwen_verif.chercher_preuves("s", {**f, "statut": "non_verifie", "preuve": "", "note": ""}, f, [], pages=["https://minecraft.wiki/w/prix"])
            raise AssertionError("moteur arrêté passé sous silence")
        except ConnectionRefusedError:
            pass
        qwen_tri.brut, qwen_doc.telecharger = confirme, avant[3]
        qwen_doc.ARRIVEES.clear()
        # 179 % n'est pas 179 $, même quand la phrase citée est dans la page
        assert not qwen_doc.chiffres_ok({"texte": "Baisse de 179 %"}, "a coûté 179 $") and qwen_doc.chiffres_ok({"texte": "Baisse de 179 %"}, "down 179 percent")
        # l'ancien prix est encore écrit dans l'historique de la page : il n'est plus reconfirmé, même si Qwen le retrouve là ou ailleurs sur ce site
        page = "The plan now costs 20 dollars per month. History: " + phrase
        qwen_doc.telecharger, C.recherche_web = lambda u: page, lambda q, **k: [{"url": off}, {"url": "https://docs.papermc.io/autre"}]
        vieux = {**f, "id": "F00001", "statut": "verifie", "preuve": off, "note": f"[officielle] {off} : Citation : « {phrase} »", "date": (date.today() - timedelta(days=200)).isoformat()}
        for verdict, attendu in (("actuel", "verifie_le"), ("ancien", "revoir_rate")):
            qwen_tri.brut = lambda s, t, c, forme=None, v=verdict: json.dumps({"verdict": v}) if c == qwen_verif.CONSIGNE_ACTUEL else json.dumps({"texte": ""}) if c == qwen_verif.CONSIGNE_REECRIRE else confirme(s, t, c)
            change = qwen_verif.revoir_fait("s", vieux)
            assert change.get(attendu) and ("verifie_le" in change) == (verdict == "actuel"), (verdict, change)
        qwen_tri.brut = lambda s, t, c, forme=None: json.dumps({"verdict": "ancien" if c == qwen_verif.CONSIGNE_ACTUEL else "remplace" if c == qwen_verif.CONSIGNE_VERSION else "confirme",
                                                                "citation": "The plan now costs 20 dollars per month.", "raison": "r", "texte": "L'offre coûte 20 dollars par mois.", "fait_dit": "", "page_dit": "", "oppose": False})
        assert qwen_verif.revoir_fait("s", vieux)["nouveau"]["texte"].startswith("L'offre coûte 20")
        # deux sujets, la même notion : deux fichiers
        for p in (C.base() / "candidats").glob("*.json"):
            p.unlink()
        C.ecrire_jsonl(C.manques_fichier(), [{"theme": t, "notion": "Offre", "pourquoi": "", "statut": "ouvert"} for t in ("minecraft-serveur", "minecraft-plugins")])
        qwen_doc.chercher_page, qwen_doc.bon_sujet = lambda *a: off, lambda *a: (True, "")
        qwen_tri.demander = lambda *a: ([{**f, "citation": phrase}], [])
        assert qwen_doc.lire_paquet(lambda: (type("P", (), {"kill": lambda s: None})(), "s")) == 2
        assert len(qwen_verif.candidats_en_attente()) == 2
        # lot arrêté après son dernier fait : il reste à le ranger dans la base
        lot, noms = qwen_verif.dossier_lots() / "lot_en_cours", [p.name for p in qwen_verif.candidats_en_attente()]
        C.ecrire_atomique(lot / "plan.json", json.dumps({"nom": "lot_essai", "fichiers": noms}))
        C.ecrire_jsonl(lot / "unites.jsonl", [x for n in noms for x in ({"cle": f"{Path(n).stem}#0", "fait": {**f, "statut": "non_verifie", "preuve": "", "note": ""}}, {"cle": f"{Path(n).stem}#fin"})])
        assert qwen_verif.reste() == 1 and qwen_verif.verifier_paquet("s") == 2 and qwen_verif.reste() == 0
        # la question n'est jamais envoyée en entier, ni une adresse ou un numéro
        question, partis = "Comment facturer le client Durand ?", []
        assert [x for x in ("invoice client tutorial", question, "comment facturer le client DURAND, tutoriel", "a@b facture", "z:/dossier/x", "0470 12 34 56", "") if questions.sans_prive(x, question)] == ["invoice client tutorial"]
        yt, recherche._yt = recherche._yt, lambda args, *a: partis.append(str(args)) or ['{"entries": []}']
        C.recherche_web = lambda q, **k: partis.append(q + str(k)) or []
        p = dict(texte=question, manque="", recherches=[], mots=["invoice client tutorial", question])
        try:
            assert questions.chercher(None, {}, p) is None and len(partis) == 3 and "Durand" not in str(partis), partis
        finally:
            recherche._yt = yt
    finally:
        (urllib.request.urlopen, qwen_tri.brut, C.recherche_web, qwen_doc.telecharger, qwen_doc.chercher_page, qwen_doc.bon_sujet, qwen_tri.demander) = avant
        qwen_doc.ARRIVEES.clear()


def test_sans_sujet(tmp):
    """Les faits d'un sujet que la personne ne suit plus sont vérifiés pour la base commune, au lieu d'être mis à part."""
    from unittest.mock import patch
    garde = {p: p.read_bytes() for p in (tmp / "reglages.json", C.base() / "faits.jsonl") if p.exists()}
    candidat = C.base() / "candidats" / "sans_sujet.json"
    candidat.parent.mkdir(exist_ok=True)
    fait = lambda serveur, f, video, url: {**f, "statut": "non_verifie", "preuve": "", "note": "", "source": {"video": video, "url": url}}  # noqa: E731
    try:
        for reglage, attendus in (({"commune_choix": "commune", "buts": {}}, ["cuisine", "divers"]), ({"commune_choix": "commune", "buts": {"ia": "x"}}, ["cuisine"]),
                                  ({"commune_choix": "chez_moi", "buts": {}}, [])):
            for p in candidat.parent.glob("*.json"):
                p.unlink()
            (tmp / "reglages.json").write_text(json.dumps(reglage), encoding="utf-8")
            C.ecrire_jsonl(C.base() / "faits.jsonl", [])
            candidat.write_text(json.dumps({"video": "sansSujet01", "faits": [{"theme": t, "sujet": t, "texte": f"Un fait sur {t}.", "type": "astuce"} for t in ("cuisine", "divers")]}), encoding="utf-8")
            with patch.object(qwen_verif, "verifier_fait", fait), patch.object(qwen_verif, "vide", lambda *a: False), patch.object(qwen_verif, "doublon_par_le_sens", lambda *a: ""), \
                    patch.object(qwen_verif, "utile", lambda *a: 1 / 0):  # sans but : l'IA n'est pas interrogée
                qwen_verif.verifier_paquet("s")
            assert (vus := [f["theme"] for f in C.lire(C.base() / "faits.jsonl")]) == attendus, (reglage, vus)
    finally:
        for p, octets in garde.items():
            p.write_bytes(octets)


def test_depots(tmp):
    """Le projet de la preuve a bougé : le fait est revu en premier, une seule fois, même si son contrôle est récent."""
    from datetime import date, timedelta
    garde = {p: p.read_bytes() for p in (tmp / "reglages.json", C.base() / "faits.jsonl") if p.exists()}
    (tmp / "reglages.json").write_text(json.dumps({"buts": {"outils-ia": "x"}}), encoding="utf-8")
    hier, jour = (date.today() - timedelta(days=1)).isoformat(), date.today().isoformat()
    f = lambda i, d: {"id": i, "theme": "outils-ia", "sujet": i, "texte": f"fait {i}", "type": "outil", "source": {"video": "v"}, "statut": "verifie", "preuve": f"https://github.com/a/{d}/blob/main/README.md", "note": "", "date": hier}  # noqa: E731
    base = C.base() / "faits.jsonl"
    C.ecrire_jsonl(base, [f("F00001", "calme"), f("F00002", "bouge"), {**f("F00003", "bouge"), "compare": "F00001"}])
    C.ecrire_jsonl(depots.fichier(), [{"depot": "a/calme", "etat": "suivi", "repere": "v1", "repere_le": "2020-01-01"}, {"depot": "a/bouge", "etat": "suivi", "repere": "v2", "repere_le": jour}])
    avant = qwen_verif.revoir_fait
    try:
        assert revoir() == {"revoir": 3, "bouge": 2}
        qwen_verif.revoir_fait = lambda s, x, n=None: {"verifie_le": jour, "revoir_rate": ""} if x["id"] == "F00002" else {}
        qwen_verif.revoir_paquet("", 10)
        faits = {x["id"]: x for x in C.lire(base)}
        assert faits["F00002"]["version"] == "v2" and "version" not in faits["F00001"] and revoir() == {"revoir": 0, "bouge": 0}, faits
    finally:
        qwen_verif.revoir_fait = avant
        depots.fichier().unlink()
        for p, contenu in garde.items():
            p.write_bytes(contenu)


def test_questions(tmp):
    """Boucle d'une question : demande de la fenêtre, vidéo, échec qui ne compte pas, réponse prouvée, abandon, réseau en panne, arrêt."""
    __import__("shutil").rmtree(C.donnees(), ignore_errors=True)
    C.analyses().mkdir(parents=True)
    boite, file_ = C.donnees() / "questions_a_ajouter", C.donnees() / "file"
    garde = questions.chercher, questions.projets
    n = iter(range(99))

    class Faux:
        faits, oui, exacte = [], False, True

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def trouver(self, parties):
            return [list(Faux.faits) for _ in parties]

        def demander(self, t, c):
            return {"repondu": Faux.oui, "faits": ["F00001", "F99999"], "reponse": "Lance /voir.", "manque": "la commande", "recherches": ["mots"], "exacte": Faux.exacte}

    fait = lambda t: {"id": "F00001", "sujet": "s", "texte": t, "statut": "verifie", "type": "astuce", "preuve": "https://x.org", "source": {}}  # noqa: E731
    lues = lambda: C.lire(questions.fichier())  # noqa: E731

    def demander(**d):
        C.ecrire_atomique(boite / f"{len(lues())}.json", json.dumps(d))

    def ranger(video, ou):
        (file_ / ou).mkdir(parents=True, exist_ok=True)
        os.replace(file_ / "a_faire" / f"{video}.txt", file_ / ou / f"{video}.txt")

    passer = lambda: questions.passage(Faux)  # noqa: E731
    questions.chercher, questions.projets = lambda m, q, p: (f"v{next(n)}", "https://x/v", "t"), lambda *a: None
    try:
        assert questions.reste() == 0 and passer() == ""
        demander(question="Quelle commande ?", theme="roblox")  # thème sans but : refusée
        assert questions.reste() == 1 and passer() == "" and not lues()
        demander(question="Quelle  commande ?", theme="minecraft-serveur")
        assert passer() == "v0" and questions.video_attendue() == "v0" and a_faire()["video_question"] == "v0" and questions.reste() == 0
        (file_ / "a_faire" / "v0.txt").unlink()  # arrêt avant l'écriture du fichier : la même vidéo est remise
        assert questions.reste() == 1 and passer() == "v0" and questions.video_attendue() == "v0"
        ranger("v0", "erreurs")
        assert passer() == "v1" and lues()[0]["parties"][0]["tours"] == 0  # un échec ne compte pas
        ranger("v1", "fini")
        assert passer() == "v2" and lues()[0]["parties"][0]["tours"] == 1
        Faux.faits, Faux.oui = [fait("La commande /voir montre le coût.")], True
        ranger("v2", "fini")
        assert passer() == "" and lues()[0]["etat"] == "finie" and lues()[0]["parties"][0]["faits"] == ["F00001"]
        assert "Réponse trouvée" in (questions.syntheses() / "Q001.md").read_text(encoding="utf-8")
        Faux.faits = [fait("La commande /aide aide.")]  # la réponse cite une commande absente du fait : refusée
        demander(question="Inventée ?", theme="minecraft-serveur")
        tours = 0
        while v := passer():
            ranger(v, "fini")
            tours += 1
        assert tours == questions.ABANDON and lues()[1]["parties"][0]["etat"] == "pas_trouve"

        def panne(*a):
            raise OSError("réseau")
        questions.chercher = panne
        demander(question="Réseau ?", theme="minecraft-serveur")
        assert passer() == "" and lues()[2]["etat"] == "ouverte" and questions.reste() == 0  # pas relancée en boucle
        demander(arreter="Q003")
        assert passer() == "" and lues()[2]["etat"] == "arrêtée"
        assert questions.duree_ok({"duration": 240, "channel_id": next(iter(questions.OFFICIELLES))}) and not questions.duree_ok({"duration": 91, "channel": "Anthropic"})
        C.ecrire_jsonl(C.base() / "faits.jsonl", [fait("La commande /voir montre le coût."), {**fait("Recette de crêpes."), "id": "F00002"}])
        assert [f["id"] for f in questions.Moteurs().trouver(["commande pour voir le coût"])[0]] == ["F00001"]  # sans modèle de sens : par les mots
    finally:
        questions.chercher, questions.projets = garde


def test_ciel():
    """Le classement des documents reste sur le PC et reprend même si le placement est en panne."""
    from tempfile import TemporaryDirectory
    from unittest.mock import patch

    class Faux:
        def kill(self): pass
        def wait(self, timeout): pass

    def placer(*option):  # le vrai calcul ne garde comme exemples que des faits publics (ici F0 à F2, présents dans la base commune reçue)
        p = {"par_categories": True, "themes": [{"nom": "jeux-video",
             "sous": [{"mots": m, "exemples": ["F0", "F1", "F2"]} for m in ("A", "B", "C")]}],
             "etoiles": {f"F{i}": [0, 0, 0, i] for i in range(3)}, "noms": C.MARQUE_NOMS, "publics": C.signature_publics({"F0", "F1", "F2"})}
        C.ecrire_atomique(ciel.fichier(), json.dumps(p))
        return True

    noms = iter(['{"jeu": "Minecraft", "nom": "Sauvegardes."}', '{"jeu": "", "nom": "Sauvegarde Minecraft"}', "{coupé"])

    def brut(url, texte, consigne, forme):
        if consigne == ciel.CONSIGNE:
            return next(noms)
        return json.dumps({n: "cuisine" if "pâte" in f["information"] else "jeux-video"
                           for n, f in json.loads(texte).items()})

    with TemporaryDirectory() as d, patch.dict(os.environ, {"CYCLE_DONNEES": d}):
        f = C.base() / "faits.jsonl"
        C.ecrire_jsonl(f, [{"id": f"F{i}", "theme": "cuisine", "sujet": "Minecraft", "texte": f"Texte public du fait numéro {i}"} for i in range(3)])
        C.ecrire_jsonl(C.base() / "commune.jsonl", [{"n": i, "texte": f"Texte public du fait numéro {i}"} for i in range(3)])  # base commune reçue : ces 3 faits sont publics
        avant = f.read_bytes()
        doc = documents.ajouter(C.donnees(), "note.txt", "cuisine", {"cuisine": "Une recette"}, b"Une note")
        identifiant = f"D{doc.name}-1"
        documents.garder(doc, 8, [{"id": identifiant, "theme": "cuisine", "texte": "Garder la pâte au frais."}])
        assert ciel.reste() == 4
        ciel.panne().write_text(str(ciel.date.today()), encoding="utf-8")
        with (patch.object(ciel, "placer", side_effect=placer) as place,
              patch.object(sens, "serveur", return_value=None),
              patch.object(qwen_tri, "demarrer", return_value=(Faux(), "local")),
              patch.object(qwen_tri, "paralleles", return_value=1),
              patch.object(qwen_tri, "brut", side_effect=brut)):
            assert ciel.reste() == 4
            ciel.passage()
            place.assert_not_called()
            assert ciel.A.lire(C.base()) == {"F0": "jeux-video", "F1": "jeux-video", "F2": "jeux-video", identifiant: "cuisine"}
            ciel.panne().write_text("2020-01-01", encoding="utf-8")
            assert ciel.reste() == 3
            ciel.passage()
        assert [s["nom"] for s in ciel.lire()["themes"][0]["sous"]] == ["Minecraft : sauvegardes", "B", "C"]
        assert ciel.reste() == 0 and not ciel.panne().exists() and f.read_bytes() == avant
        # ciel d'une version d'avant (sans la marque des noms d'après les faits publics) : le passage le fait rafraîchir, puis les noms sont refaits
        ancien = ciel.lire()
        ancien.pop("noms"), ancien.pop("publics")
        ancien["themes"][0]["sous"][0]["nom"] = "Nom d'avant"
        C.ecrire_atomique(ciel.fichier(), json.dumps(ancien))
        assert ciel.reste() >= 1
        appels = []

        def rafraichir(*option):
            appels.append(option)
            p = ciel.lire()
            p["noms"], p["publics"] = C.MARQUE_NOMS, C.signature_publics(C.ids_publics(C.base(), ciel.faits_publics()))
            del p["themes"][0]["sous"][0]["nom"]  # le vrai calcul efface le nom dont les faits d'origine ne sont pas publics
            C.ecrire_atomique(ciel.fichier(), json.dumps(p))
            return True
        with (patch.object(ciel, "placer", side_effect=rafraichir),
              patch.object(sens, "serveur", return_value=None),
              patch.object(qwen_tri, "demarrer", return_value=(Faux(), "local")),
              patch.object(qwen_tri, "brut", side_effect=lambda *a: '{"jeu": "", "nom": "Nom refait"}')):
            ciel.passage()
        assert appels == [("rafraichir",)] and ciel.lire()["themes"][0]["sous"][0]["nom"] == "Nom refait" and ciel.reste() == 0


def avancement_recherche():
    return json.loads((C.donnees() / "avancement" / "recherche.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "test":
        test()
    elif cmd == "a_faire":
        print(json.dumps(a_faire()))
    elif cmd:
        if cmd in astra_texte.URGENTES:
            astra_texte.demande_personne["oui"] = True
        try:
            lancer(cmd)
        except astra_texte.Erreur as e:  # « Astra seul » : ce n'est pas une panne, l'étape reprendra où elle en était
            astra_texte.noter_attente(e)
    else:
        print(__doc__)
