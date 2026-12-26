"""Suivi des projets GitHub qui servent de preuve : nouvelle version, projet archivé, renommé, disparu ou remplacé. Aucune IA ici.
Un fait dont le projet a bougé depuis son dernier contrôle repasse en premier dans la revérification (qwen_verif.a_revoir).
Fichier : base\\depots.jsonl, une ligne par projet. Test : python -I depots.py"""
import re, sys, time, urllib.error
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
from liens import PAS_DEPOT, RESTE, api  # noqa: E402 — {} si introuvable, une panne remonte

PAQUET, ATTENTE_H = 25, 1  # sans compte, GitHub accepte 60 demandes par heure ; un projet en prend 2 au plus
RESERVE = 10  # demandes laissées chaque heure à la mise à jour d'Argoveil et aux projets cités dans les vidéos
ETOILES, ENTRE_RECHERCHES = 200, 7  # GitHub accepte 10 recherches par minute, comptées à part
PREUVE = re.compile(r"https?://(?:www\.)?(?:github\.com|raw\.githubusercontent\.com)/([\w-]+)/([\w.-]+)", re.I)


def depot(f):
    m = PREUVE.match(f.get("preuve") or "")
    return f"{m[1]}/{re.sub(r'[.]git$', '', m[2])}".lower() if m and m[1].lower() not in PAS_DEPOT else ""


def fichier():
    return C.base() / "depots.jsonl"


def connus():
    return {d["depot"]: d for d in C.lire(fichier())}


def a_suivre(faits=None):
    """Projets pas encore regardés aujourd'hui, les plus anciens d'abord ; rien pendant l'attente qui suit un refus ou une panne."""
    pause = C.base() / "depots_pause.txt"
    if pause.exists() and time.time() - pause.stat().st_mtime < ATTENTE_H * 3600:
        return []
    faits = C.lire(C.base() / "faits.jsonl") if faits is None else faits
    vus, jour = connus(), date.today().isoformat()
    noms = {depot(f) for f in faits if not f.get("remplace_par") and C.actif(f.get("theme", ""))} - {""}
    return sorted((n for n in noms if vus.get(n, {}).get("vu_le", "") < jour), key=lambda n: (vus.get(n, {}).get("vu_le", ""), n))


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
            n += 1
    if n:
        C.ecrire_jsonl(C.base() / "faits.jsonl", faits)
        C.generer()
    return n


def suivre_paquet(maxi=PAQUET, api=api):
    """Regarde au plus maxi projets. Limite presque atteinte ou panne : on garde ce qui est fait, et on attend une heure."""
    choix, suivis, recherche = a_suivre()[:maxi], connus(), True
    suivi = C.Suivi("depots", len(choix))
    for nom in choix:
        if RESTE.get("core", RESERVE) < RESERVE:
            C.ecrire_atomique(C.base() / "depots_pause.txt", "attente\n")
            break
        try:
            d = regarder(nom, suivis.get(nom, {}), api, recherche)
        except (OSError, ValueError, KeyError):
            C.ecrire_atomique(C.base() / "depots_pause.txt", "attente\n")
            break
        if d["etat"] in ("suivi", "renomme", "archive") and "original" not in d:
            recherche = False  # recherche refusée : ne pas insister pendant ce paquet, les projets suivants passent quand même
        neuf = d.get("repere") != suivis.get(nom, {}).get("repere")
        suivis[nom] = d
        C.ecrire_jsonl(fichier(), suivis.values())
        suivi.fait(f"[{d['etat']}]  {nom} {d.get('version') or 'sans version'}{' · nouveau' if neuf else ''}")
    else:
        if len(choix) == maxi:  # le reste dans une heure : jamais plus de 60 demandes par heure
            C.ecrire_atomique(C.base() / "depots_pause.txt", "attente\n")
    confirmer_officiel()
    suivi.fin()
    return len(choix)


def test():
    import os
    import tempfile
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
        C.ecrire_jsonl(C.base() / "faits.jsonl", [{**f("F1", page), **dit, "type": "outil", "statut": "probable", "note": appui, "source": {"video": "v"}},
                                                  {**f("F2", page), "sujet": "x", "texte": "Un autre outil.", "type": "outil", "statut": "probable", "note": appui, "source": {"video": "v"}},
                                                  *({**f(i, git), "sujet": "git", "texte": t, "type": "astuce", "statut": "probable", "note": n + appui.replace(page, git), "source": {"video": "v"}}
                                                    for i, t, n in (("F3", "git log liste les commits.", ""), ("F4", "git log est 3 fois plus rapide.", ""), ("F5", "git log liste tout.", "Doc officielle, mais le juge ne retrouve pas tout le fait ; ")))])
        assert confirmer_officiel() == 2 and confirmer_officiel() == 0
        a, b, *docs = C.lire(C.base() / "faits.jsonl")
        assert [x["statut"] for x in docs] == ["verifie", "probable", "probable"], docs
        assert (a["statut"], b["statut"]) == ("verifie", "probable") and a["note"].startswith(f"[officielle] {page} : "), a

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

        # limite de GitHub atteinte : rien n'est perdu ni conclu, et on attend
        def refuse(c):
            raise urllib.error.HTTPError("u", 403, "limite", {}, None)
        C.ecrire_jsonl(fichier(), [d])
        suivre_paquet(api=refuse)
        assert connus()["bon/outil"] == d and a_suivre() == []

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
