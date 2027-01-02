"""Suivi des projets GitHub qui servent de preuve : nouvelle version, projet archivé, renommé, disparu ou remplacé. Aucune IA ici.
Un fait dont le projet a bougé depuis son dernier contrôle repasse en premier dans la revérification (qwen_verif.a_revoir).
Fichier : base\\depots.jsonl, une ligne par projet. Test : python -I depots.py"""
import hashlib, http.client, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cles  # noqa: E402
import connaissances as C  # noqa: E402
from liens import PAS_DEPOT, RESTE, api, limite_github  # noqa: E402 — {} si introuvable, une panne remonte

PAQUET, ATTENTE_H = 25, 1  # sans compte, GitHub accepte 60 demandes par heure ; un projet en prend 2 au plus
PAQUET_CLE = 200  # avec la clé des Réglages (5 000 demandes par heure) ; plus long, la vidéo demandée par la personne attendrait trop
API_JOURS = 7  # projet sans nouvelle étiquette : l'API seulement une fois par semaine (archivé, renommé, disparu)
RESERVE = 10  # demandes laissées chaque heure à la mise à jour d'Argoveil et aux projets cités dans les vidéos
MUETS = 3  # pages GitHub sans réponse, l'une après l'autre : plus d'internet
ETOILES, ENTRE_RECHERCHES = 200, 7  # GitHub accepte 10 recherches par minute, comptées à part
PREUVE = re.compile(r"https?://(?:www\.)?(?:github\.com|raw\.githubusercontent\.com)/([\w-]+)/([\w.-]+)", re.I)


def depot(f):
    m = PREUVE.match(f.get("preuve") or "")
    return f"{m[1]}/{re.sub(r'[.]git$', '', m[2])}".lower() if m and m[0].isascii() and m[1].lower() not in PAS_DEPOT else ""  # GitHub n'a pas de nom accentué


def fichier():
    return C.base() / "depots.jsonl"


def connus():
    return {d["depot"]: d for d in C.lire(fichier())}


def a_suivre(faits=None):
    """Projets pas encore regardés aujourd'hui, le plus ancien passage par l'API d'abord (sinon les mêmes prendraient toujours les places permises) ; rien pendant l'attente qui suit un refus ou une panne."""
    pause = C.base() / "depots_pause.txt"
    if pause.exists() and time.time() - pause.stat().st_mtime < ATTENTE_H * 3600:
        return []
    faits = C.lire(C.base() / "faits.jsonl") if faits is None else faits
    vus, jour = connus(), date.today().isoformat()
    noms = {depot(f) for f in faits if not f.get("remplace_par") and C.a_tenir_a_jour(f.get("theme", ""))} - {""}
    return sorted((n for n in noms if vus.get(n, {}).get("vu_le", "") < jour), key=lambda n: (vus.get(n, {}).get("api_le") or vus.get(n, {}).get("vu_le", ""), n))


def est_original(d, api=api):
    """Vrai si ce projet n'est pas une copie : ni « fork », ni un nom repris d'un projet plus connu (des copies piégées existent). Peu connu : faux, dans le doute.
    None si GitHub refuse la recherche : à redemander un autre jour."""
    if d.get("fork") or (d.get("stargazers_count") or 0) < ETOILES:
        return False
    nom = d["full_name"].partition("/")[2].lower()
    time.sleep(ENTRE_RECHERCHES)
    try:
        res = api(f"search/repositories?q={nom}+in:name+fork:true&sort=stars&per_page=20").get("items") or []
    except urllib.error.HTTPError:
        return None
    memes = [x["full_name"].lower() for x in res if x["full_name"].partition("/")[2].lower() == nom]
    return memes[:1] == [d["full_name"].lower()]


def regarder(nom, avant, api=api, recherche=True):
    """Nouvel état du projet. « repere » change quand il faut recontrôler les faits ; « repere_le » = depuis quand."""
    jour, d = date.today().isoformat(), api(f"repos/{nom}")
    r = {**avant, "depot": nom, "vu_le": jour}
    if not d:
        return {**r, "etat": "introuvable", **({} if avant.get("etat") == "introuvable" else {"repere": "introuvable", "repere_le": jour})}
    if avant.get("id") and avant["id"] != d["id"]:  # même adresse, autre projet : une copie piégée peut prendre un nom libéré
        return {**r, "etat": "remplace", **({} if avant.get("etat") == "remplace" else {"repere": "remplace", "repere_le": jour})}
    r.update(id=d["id"], nom=d["full_name"], etat="archive" if d.get("archived") else "renomme" if d["full_name"].lower() != nom else "suivi")
    if "original" not in avant and recherche and (original := est_original(d, api)) is not None:  # inconnu : sa page ne compte pas encore comme officielle
        r["original"] = original
    if "version" in avant and avant.get("pousse") == d.get("pushed_at"):  # rien n'a bougé : une seule demande
        return r
    v = api(f"repos/{d['full_name']}/releases/latest")
    r.update(pousse=d.get("pushed_at"), version=v.get("tag_name", ""), version_le=(v.get("published_at") or "")[:10])
    if r["version"] and r["version"] != avant.get("version"):
        r.update(repere=r["version"], repere_le=r["version_le"] or jour)
    return r


def bouge(f, suivis):
    """Vrai si le projet de la preuve a changé depuis le dernier contrôle du fait. « version » = le repère déjà contrôlé."""
    d = suivis.get(depot(f)) or {}
    return bool(d.get("repere")) and f.get("version") != d["repere"] and d["repere_le"] >= str(f.get("verifie_le") or f.get("date") or "")


def confirmer_officiel():
    """Un fait « Probable » dont la preuve est devenue officielle (projet reconnu comme l'original, doc ajoutée à la liste) devient « Vérifié »,
    sauf si le juge n'y a pas tout retrouvé, ou si l'éditeur se vante."""
    faits, n = C.lire(C.base() / "faits.jsonl"), 0
    for f in faits:
        note = str(f.get("note") or "")
        if f["statut"] == "probable" and f.get("type") not in ("avis", "pub") and not f.get("remplace_par") and "Citation" in note and not note.startswith("Doc officielle, mais") \
                and not C.VANTE.search(f["texte"]) and C.niveau(f.get("preuve") or "", f) == "officielle":
            f.update(statut="verifie", verifie_le=date.today().isoformat(),
                     note=re.sub(r"\[(?:autre|reconnue)\](?= " + re.escape(f["preuve"]) + ")", "[officielle]", note.removeprefix("Une seule source, pas officielle : "), count=1))
            f.pop("avant", None)
            f.pop("seconde", None)  # prouvé : s'il perd « Vérifié » un jour, il repart d'une recherche neuve
            n += 1
    if n:
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        C.generer()
    return n


def etiquettes(nom):
    """Empreinte des noms de versions du projet, demandés par « git » (comme git ls-remote) : ce chemin ne compte pas dans la limite de l'API. "" si illisible."""
    try:
        with urllib.request.urlopen(urllib.request.Request(f"https://github.com/{nom}.git/info/refs?service=git-upload-pack",
                                                           headers={"User-Agent": "git/2.0 (argoveil)"}), timeout=20) as r:
            brut = r.read(20_000_001)
    except (OSError, ValueError, http.client.HTTPException):
        return ""
    if len(brut) > 20_000_000 or b"service=git-upload-pack" not in brut[:100] or not brut.endswith(b"0000"):
        return ""  # réponse coupée ou autre page : l'API tranchera
    return hashlib.sha256(b"\n".join(sorted(set(re.findall(rb" refs/tags/([^\s^\0]+)", brut))))).hexdigest()[:16]


def derniere(nom):
    """Dernière version publiée, lue sur la page GitHub du projet (elle renvoie vers la version) : hors de la limite de l'API. "" sans version, None si illisible."""
    try:
        c = http.client.HTTPSConnection("github.com", timeout=20)
        try:
            c.request("HEAD", f"/{nom}/releases/latest", headers={"User-Agent": "argoveil"})
            r = c.getresponse()
            vers = r.getheader("Location") or ""
        finally:
            c.close()
    except (OSError, ValueError, http.client.HTTPException):
        return None
    page = f"https://github.com/{nom}/releases".lower()
    if r.status != 302 or not vers.lower().startswith(page):  # projet disparu, renommé ou GitHub occupé : l'API tranchera
        return None
    return urllib.parse.unquote(vers[len(page):].removeprefix("/tag/"))


def suivre_paquet(maxi=None, api=api, etiquettes=etiquettes, derniere=derniere):
    """Regarde les projets du jour. Aucune nouvelle version selon git : l'API n'est pas appelée. Sinon, au plus maxi projets par l'API.
    Limite presque atteinte ou panne : on garde ce qui est fait, et le reste attend une heure."""
    maxi = maxi or (PAQUET_CLE if cles.lire("github") else PAQUET)
    choix, suivis, recherche, par_api = a_suivre(), connus(), True, 0
    jour, semaine = date.today().isoformat(), (date.today() - timedelta(days=API_JOURS)).isoformat()
    suivi, attente, panne, faits, muets = C.Suivi("depots", len(choix)), False, False, 0, 0
    for nom in choix:
        avant = suivis.get(nom, {})
        attente = attente or par_api >= maxi or RESTE.get("core", RESERVE) < RESERVE
        complet = avant.get("etat") in ("suivi", "renomme", "archive") and "original" in avant and "version" in avant
        api_le = avant.get("api_le") or avant.get("vu_le", "")
        # déjà connu mais jamais lu par git : ses étiquettes sont notées sans l'API ; limite atteinte : git suffit aussi, l'API de la semaine attendra son tour
        premier = complet and "etiquettes" not in avant and api_le > semaine
        par_git = premier or complet and bool(avant.get("etiquettes")) and (attente or api_le > semaine)
        if attente and not par_git:
            continue
        vues = etiquettes(nom)
        muets = 0 if vues else muets + 1
        if attente and muets >= MUETS:  # plus d'internet : inutile d'essayer les autres
            break
        if vues and par_git and (derniere(avant.get("nom") or nom) == avant["version"] if premier else vues == avant["etiquettes"]):
            suivis[nom] = {**avant, "vu_le": jour, "etiquettes": vues, "api_le": api_le}
            C.ecrire_jsonl(fichier(), suivis.values())
            faits += 1
            suivi.fait(f"[{avant['etat']}]  {nom} {avant.get('version') or 'sans version'}")
            continue
        if attente:  # les projets suivants passent encore par git
            continue
        par_api += 1
        try:
            vieux = avant.get("api_le", "") <= semaine  # une fois par semaine, la version publiée est relue même si le code n'a pas bougé
            d = {**regarder(nom, {**avant, "pousse": None} if vieux and avant else avant, api, recherche), "etiquettes": vues, "api_le": jour}
            if avant.get("etiquettes") and vues not in ("", avant["etiquettes"]) and d.get("version") == avant.get("version"):
                d.update(etiquettes="", pousse=None)  # étiquette posée, version pas encore publiée : redemandée demain, une fois
        except urllib.error.HTTPError as e:
            if limite_github(e) or e.code >= 500:
                attente, panne = True, not limite_github(e)
                continue
            d = {"etat": "illisible", **avant, "depot": nom, "vu_le": jour}  # refus propre à ce projet : demain, sans bloquer les autres
        except (OSError, ValueError, KeyError):  # plus d'internet : inutile d'essayer les autres
            attente, muets = True, MUETS
            break
        if d["etat"] in ("suivi", "renomme", "archive") and "original" not in d:
            recherche = False  # recherche refusée : ne pas insister pendant ce paquet, les projets suivants passent quand même
        neuf = d.get("repere") != suivis.get(nom, {}).get("repere")
        suivis[nom] = d
        faits += 1
        C.ecrire_jsonl(fichier(), suivis.values())
        suivi.fait(f"[{d['etat']}]  {nom} {d.get('version') or 'sans version'}{' · nouveau' if neuf else ''}")
    if attente:  # le reste dans une heure : jamais plus de 60 demandes par heure
        C.ecrire_atomique(C.base() / "depots_pause.txt", "attente\n")
        if faits < len(choix):
            suivi.ligne(f"{'GitHub ne répond pas' if muets >= MUETS else 'GitHub est en panne' if panne else 'limite de GitHub atteinte'} : {len(choix) - faits} logiciel(s) à regarder dans une heure")
    confirmer_officiel()
    suivi.fin()
    return faits


def test_etiquettes():
    import io
    from unittest.mock import patch
    ligne = lambda x: b"003f" + b"a" * 40 + b" " + x + b"\n"  # noqa: E731
    page = lambda *t: b"001e# service=git-upload-pack\n0000" + ligne(b"HEAD\0multi_ack") + b"".join(ligne(b"refs/tags/" + x) for x in t) + b"0000"  # noqa: E731
    with patch.object(urllib.request, "urlopen", lambda req, timeout: io.BytesIO(rep)):
        rep = page(b"v1", b"v1^{}")
        un = etiquettes("a/b")
        rep = page(b"v1")
        assert un and etiquettes("a/b") == un
        rep = page(b"v1", b"v2")
        assert etiquettes("a/b") not in ("", un)
        for rep in (page(b"v1")[:-30], b"<html>limite</html>"):
            assert etiquettes("a/b") == ""
    with patch.object(urllib.request, "urlopen", lambda req, timeout: "é".encode("ascii")):  # adresse accentuée, comme http.client
        assert etiquettes("a/projeté") == ""
    for code, vers, attendu in ((302, "https://github.com/A/b/releases/tag/v1%2B2", "v1+2"), (302, "https://github.com/a/b/releases", ""), (302, "https://github.com/a/neuf/releases/latest", None),
                                (302, "https://github.com/login", None), (404, None, None), (429, None, None)):
        with patch.object(http.client, "HTTPSConnection") as c:
            c.return_value.getresponse.return_value.status, c.return_value.getresponse.return_value.getheader = code, lambda n: vers
            assert derniere("a/b") == attendu, (code, vers)


def test():
    import os
    import tempfile
    from functools import partial
    from unittest.mock import patch
    test_etiquettes()
    suivre_paquet = partial(globals()["suivre_paquet"], etiquettes=lambda nom: "")  # sans internet : l'API, comme avant
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CYCLE_DONNEES"], os.environ["CYCLE_REGLAGES"] = tmp, str(Path(tmp) / "reglages.json")
        Path(tmp, "reglages.json").write_text('{"buts": {"outils": "x"}}', encoding="utf-8")
        C.base().mkdir(parents=True, exist_ok=True)
        f = lambda i, p, **x: {"id": i, "theme": "outils", "statut": "verifie", "preuve": p, "date": "2026-01-10", **x}  # noqa: E731
        faits = [f("F1", "https://github.com/Bon/Outil/blob/main/README.md"), f("F2", "https://raw.githubusercontent.com/bon/outil/main/a.md"), f("F3", "https://github.com/topics/ia"), f("F4", "https://exemple.com/github.com/a/b")]
        assert [depot(x) for x in faits] == ["bon/outil", "bon/outil", "", ""]
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        appels, projet, sortie = [], {"id": 7, "full_name": "Bon/Outil", "pushed_at": "a"}, {"tag_name": "v1", "published_at": "2026-01-05T00:00:00Z"}

        def faux(c):
            appels.append(c)
            return dict(sortie if "releases" in c else projet)
        assert a_suivre() == ["bon/outil"] and suivre_paquet(api=faux) == 1 and a_suivre() == []
        assert not bouge(faits[0], connus())  # version sortie avant le contrôle
        # lendemain, rien n'a bougé : une seule demande
        d = {**connus()["bon/outil"], "vu_le": "2026-01-11"}
        appels.clear()
        assert regarder("bon/outil", d, faux)["version"] == "v1" and len(appels) == 1
        # nouvelle version : le fait est à revoir, une seule fois
        projet["pushed_at"], sortie["tag_name"], sortie["published_at"] = "b", "v2", "2026-02-01T00:00:00Z"
        n = {"bon/outil": regarder("bon/outil", d, faux)}
        assert bouge(faits[0], n) and not bouge({**faits[0], "version": "v2"}, n) and not bouge({**faits[0], "verifie_le": "2026-02-02"}, n)
        # archivé, renommé, disparu, remplacé par un autre projet
        assert regarder("bon/outil", d, lambda c: {**faux(c), "archived": True})["etat"] == "archive"
        assert regarder("bon/outil", d, lambda c: {**faux(c), "full_name": "Autre/Outil"} if "releases" not in c else faux(c))["etat"] == "renomme"
        parti = regarder("bon/outil", d, lambda c: {})
        assert parti["etat"] == "introuvable" and bouge(faits[0], {"bon/outil": parti})
        assert regarder("bon/outil", {**parti, "repere_le": "2026-03-01"}, lambda c: {})["repere_le"] == "2026-03-01"
        assert regarder("bon/outil", d, lambda c: {**faux(c), "id": 8})["etat"] == "remplace"

        # page du projet : officielle pour lui seul, jamais pour une copie, un ticket, un commit, un autre outil ni une vantardise
        globals()["ENTRE_RECHERCHES"] = 0
        sosie = {"full_name": "Faux/Super-Outil", "stargazers_count": 600}
        vrai = {"full_name": "Bon/Super-Outil", "stargazers_count": 900}
        cherche = lambda c: {"items": [vrai, sosie]}  # noqa: E731
        assert est_original(vrai, cherche) and not est_original(sosie, cherche) and not est_original({**vrai, "fork": True}, cherche) and not est_original({**vrai, "stargazers_count": 3}, cherche)
        C.ecrire_jsonl(fichier(), [{"depot": "bon/super-outil", "etat": "suivi", "original": True}, {"depot": "faux/super-outil", "etat": "suivi", "original": False}])
        dit, page = {"sujet": "Super Outil", "texte": "Super-Outil s'installe avec pip."}, "https://github.com/Bon/Super-Outil"
        for u in ("", "/", ".git", "?tab=readme", "/blob/main/README.md", "/tree/main", "/releases/tag/v1"):
            assert C.niveau(page + u, dit) == "officielle", u
        assert C.niveau("https://raw.githubusercontent.com/bon/super-outil/main/README.md", dit) == "officielle"
        for u in ("/issues/4", "/wiki/x", "/discussions/1", "/pull/2", "/commit/abcdef1", "/blob/" + "a1" * 20 + "/R.md", "s"):
            assert C.niveau(page + u, dit) != "officielle", u
        for u in ("https://raw.githubusercontent.com/bon/super-outil/" + "a1" * 20 + "/R.md", "https://github.com/faux/super-outil", "https://github.com.mal.com/bon/super-outil", "http://github.com/bon/super-outil"):
            assert C.niveau(u, dit) != "officielle", u
        for t in ("Super-Outil réduit les jetons de 90 %.", "Super-Outil est 3 fois plus rapide.", "Super-Outil est meilleur que les autres.", "Cet outil s'installe avec pip.", "Super-Outil répond en 15.3 ms.", "Commande : npx skills add Bom/Super-Outil"):
            assert C.niveau(page, {"sujet": "x", "texte": t}) != "officielle", t
        git = "https://git-scm.com/docs/git-log"
        appui = f"Une seule source, pas officielle : [autre] {page} : Qwen : oui Citation : « pip install »"
        C.ecrire_jsonl(C.base() / "faits.jsonl", [{**f("F1", page), **dit, "type": "outil", "statut": "probable", "note": appui, "seconde": {"requete": "q"}, "source": {"video": "v"}},
                                                  {**f("F2", page), "sujet": "x", "texte": "Un autre outil.", "type": "outil", "statut": "probable", "note": appui, "seconde": {"requete": "q"}, "source": {"video": "v"}},
                                                  *({**f(i, git), "sujet": "git", "texte": t, "type": "astuce", "statut": "probable", "note": n + appui.replace(page, git), "source": {"video": "v"}}
                                                    for i, t, n in (("F3", "git log liste les commits.", ""), ("F4", "git log est 3 fois plus rapide.", ""), ("F5", "git log liste tout.", "Doc officielle, mais le juge ne retrouve pas tout le fait ; ")))])
        assert confirmer_officiel() == 2 and confirmer_officiel() == 0
        a, b, *docs = C.lire(C.base() / "faits.jsonl")
        assert [x["statut"] for x in docs] == ["verifie", "probable", "probable"], docs
        assert (a["statut"], b["statut"]) == ("verifie", "probable") and ("seconde" in a, "seconde" in b) == (False, True) and a["note"].startswith(f"[officielle] {page} : "), a

        # GitHub refuse seulement ses recherches : les projets passent tous, une seule recherche est tentée, et l'original reste à contrôler
        def sans_recherche(c):
            appels.append(c)
            if c.startswith("search/"):
                raise urllib.error.HTTPError("u", 403, "limite", {}, None)
            nom = c.split("/")[2]
            return {"tag_name": "v1"} if "releases" in c else {"id": nom, "full_name": f"bon/{nom}", "stargazers_count": 900, "pushed_at": "a"}
        fichier().unlink()
        C.ecrire_jsonl(C.base() / "faits.jsonl", [f(f"F{i}", f"https://github.com/bon/outil{i}") for i in range(3)])
        appels.clear()
        assert suivre_paquet(api=sans_recherche) == 3 and sum(c.startswith("search/") for c in appels) == 1
        assert [(x["version"], "original" in x) for x in connus().values()] == [("v1", False)] * 3 and a_suivre() == [] and not (C.base() / "depots_pause.txt").exists()
        assert regarder("bon/outil0", connus()["bon/outil0"], lambda c: {"items": [{"full_name": "bon/outil0"}]} if c.startswith("search/") else sans_recherche(c))["original"] is True
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)

        # git ne montre aucune nouvelle version : l'API n'est plus appelée avant une semaine ; une nouvelle version, et elle l'est
        fichier().unlink()
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        vues, hier = ["e1"], (date.today() - timedelta(days=1)).isoformat()
        projet.update(id=7, stargazers_count=1)
        par_git = partial(suivre_paquet, api=faux, etiquettes=lambda nom: vues[0])
        veille = lambda **x: C.ecrire_jsonl(fichier(), [{**connus()["bon/outil"], "vu_le": hier, **x}])  # noqa: E731
        assert par_git() == 1 and connus()["bon/outil"]["etiquettes"] == "e1"
        for change, demandes in (({}, 0), ({"api_le": "2026-01-01"}, 2), ({"etiquettes": "e0"}, 1)):
            veille(**change)
            appels.clear()
            assert par_git() == 1 and len(appels) == demandes and a_suivre() == [], (change, appels)
        # projet connu avant git : sa page suffit si la version est la même, sinon l'API ; limite atteinte : git suffit même après une semaine
        ancien = {k: v for k, v in connus()["bon/outil"].items() if k not in ("etiquettes", "api_le")}
        for page, demandes in ((ancien["version"], 0), ("v99", 1), (None, 1)):
            C.ecrire_jsonl(fichier(), [{**ancien, "vu_le": hier}])
            appels.clear()
            assert partial(par_git, derniere=lambda nom: page)() == 1 and bool(appels) == bool(demandes), (page, appels)
            assert connus()["bon/outil"]["etiquettes"] == "e1" and connus()["bon/outil"]["api_le"] == (hier if not demandes else date.today().isoformat())
        with patch.dict(RESTE, core=0):
            veille(api_le="2026-01-01")
            appels.clear()
            assert par_git() == 1 and not appels and connus()["bon/outil"]["api_le"] == "2026-01-01"
            (C.base() / "depots_pause.txt").unlink()
            veille(etiquettes="e0")  # il a bougé : il attend l'API, et l'écran le dit
            assert par_git() == 0 and "limite de GitHub atteinte : 1 " in (C.donnees() / "avancement" / "depots.json").read_text(encoding="utf-8")
            (C.base() / "depots_pause.txt").unlink()
        veille(etiquettes="e1")
        # le plus ancien passage par l'API d'abord, même après l'alphabet
        ancien = [f(f"F{i}", f"https://github.com/bon/o{i}") for i in range(6)]
        connu = {**connus()["bon/outil"], "vu_le": hier, "api_le": hier}
        C.ecrire_jsonl(fichier(), [{**connu, "depot": f"bon/o{i}", **({"api_le": "2026-01-01"} if i == 5 else {})} for i in range(6)])
        assert a_suivre(ancien)[0] == "bon/o5"
        # internet coupé une fois la limite atteinte : trois essais, pas toute la liste, et rien n'est conclu
        C.ecrire_jsonl(C.base() / "faits.jsonl", ancien)
        essais = []
        with patch.dict(RESTE, core=0):
            assert partial(suivre_paquet, etiquettes=lambda nom: essais.append(nom) or "")(api=faux) == 0 and len(essais) == MUETS and len(a_suivre(ancien)) == 0
        assert "GitHub ne répond pas : 6 " in (C.donnees() / "avancement" / "depots.json").read_text(encoding="utf-8") and all(x["vu_le"] == hier for x in connus().values())
        (C.base() / "depots_pause.txt").unlink()
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        C.ecrire_jsonl(fichier(), [{**connu, "etiquettes": "e1"}])
        # l'étiquette arrive un jour, la version est publiée le lendemain : elle est vue le lendemain
        veille(version="v0", etiquettes="e0")
        projet_v = lambda v: lambda c: {"tag_name": v} if "releases" in c else faux(c)  # noqa: E731
        assert partial(par_git, api=projet_v("v0"))() == 1 and connus()["bon/outil"]["version"] == "v0"
        veille()
        assert partial(par_git, api=projet_v("v9"))() == 1 and (connus()["bon/outil"]["version"], connus()["bon/outil"]["etiquettes"]) == ("v9", "e1")
        assert depot({"preuve": "https://github.com/a/projeté"}) == ""
        veille()
        vues[0] = ""  # git muet : l'API
        appels.clear()
        assert par_git() == 1 and appels
        (C.base() / "depots_pause.txt").unlink(missing_ok=True)

        # limite de GitHub atteinte : rien n'est perdu ni conclu, et on attend
        def refuse(c):
            raise urllib.error.HTTPError("u", 403, "limite", {"X-RateLimit-Remaining": "0"}, None)
        C.ecrire_jsonl(fichier(), [d])
        suivre_paquet(api=refuse)
        assert connus()["bon/outil"] == d and a_suivre() == []
        ligne_ = lambda: (C.donnees() / "avancement" / "depots.json").read_text(encoding="utf-8")  # noqa: E731
        assert "limite de GitHub atteinte : 1 " in ligne_()

        # GitHub en panne (erreur 5xx) : l'écran ne parle pas de limite
        def en_panne(c):
            raise urllib.error.HTTPError("u", 503, "panne", {}, None)
        (C.base() / "depots_pause.txt").unlink()
        suivre_paquet(api=en_panne)
        assert connus()["bon/outil"] == d and "GitHub est en panne : 1 " in ligne_() and "limite" not in ligne_()

        # un seul projet refusé : les suivants passent quand même, et il sera redemandé demain
        def un_refus(c):
            if c == "repos/a/bloque":
                raise urllib.error.HTTPError("u", 403, "bloqué", {}, None)
            return sans_recherche(c)
        (C.base() / "depots_pause.txt").unlink()
        fichier().unlink()
        C.ecrire_jsonl(C.base() / "faits.jsonl", [f("F1", "https://github.com/a/bloque"), f("F2", "https://github.com/bon/outil2")])
        assert suivre_paquet(api=un_refus) == 2 and a_suivre() == [] and not (C.base() / "depots_pause.txt").exists()
        assert connus()["a/bloque"]["etat"] == "illisible" and connus()["bon/outil2"]["version"] == "v1"

        # maximum atteint : git n'est demandé que là où sa réponse peut servir
        C.ecrire_jsonl(C.base() / "faits.jsonl", [f(f"F{i}", f"https://github.com/bon/outil{i}") for i in range(5)])
        fichier().unlink()
        par_git = []
        assert globals()["suivre_paquet"](2, sans_recherche, lambda nom: par_git.append(nom) or "e") == 2 and len(par_git) == 2
        C.ecrire_jsonl(fichier(), [d])

        # il reste peu de demandes : le suivi s'arrête avant de tout prendre, et reprend dans une heure
        (C.base() / "depots_pause.txt").unlink()
        fichier().unlink()
        C.ecrire_jsonl(C.base() / "faits.jsonl", [f(f"F{i}", f"https://github.com/bon/outil{i}") for i in range(5)])
        restant = [RESERVE + 3]

        def compte(c):
            restant[0] -= 1
            RESTE["core"] = restant[0]
            return {}
        try:
            suivre_paquet(api=compte)
        finally:
            RESTE.clear()
        assert restant == [RESERVE - 1] and len(connus()) == 4 and a_suivre() == [], (restant, connus())
    print("depots : ok")


if __name__ == "__main__":
    test()
