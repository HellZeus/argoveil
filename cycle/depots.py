"""Suivi des projets GitHub qui servent de preuve : nouvelle version, projet archivé, renommé, disparu ou remplacé. Aucune IA ici.
Un fait dont le projet a bougé depuis son dernier contrôle repasse en premier dans la revérification (qwen_verif.a_revoir).
Fichier : base\\depots.jsonl, une ligne par projet. Test : python -I depots.py"""
import re, sys, time, urllib.error
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
from liens import PAS_DEPOT, api  # noqa: E402 — {} si introuvable, une panne remonte

PAQUET, ATTENTE_H = 25, 1  # sans compte, GitHub accepte 60 demandes par heure ; un projet en prend 2 au plus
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


def regarder(nom, avant, api=api):
    """Nouvel état du projet. « repere » change quand il faut recontrôler les faits ; « repere_le » = depuis quand."""
    jour, d = date.today().isoformat(), api(f"repos/{nom}")
    r = {**avant, "depot": nom, "vu_le": jour}
    if not d:
        return {**r, "etat": "introuvable", **({} if avant.get("etat") == "introuvable" else {"repere": "introuvable", "repere_le": jour})}
    if avant.get("id") and avant["id"] != d["id"]:  # même adresse, autre projet : une copie piégée peut prendre un nom libéré
        return {**r, "etat": "remplace", **({} if avant.get("etat") == "remplace" else {"repere": "remplace", "repere_le": jour})}
    r.update(id=d["id"], nom=d["full_name"], etat="archive" if d.get("archived") else "renomme" if d["full_name"].lower() != nom else "suivi")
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


def suivre_paquet(maxi=PAQUET, api=api):
    """Regarde au plus maxi projets. Limite atteinte ou panne : on garde ce qui est fait, et on attend une heure."""
    choix, suivis = a_suivre()[:maxi], connus()
    suivi = C.Suivi("depots", len(choix))
    for nom in choix:
        try:
            d = regarder(nom, suivis.get(nom, {}), api)
        except (OSError, ValueError, KeyError):
            C.ecrire_atomique(C.base() / "depots_pause.txt", "attente\n")
            break
        neuf = d.get("repere") != suivis.get(nom, {}).get("repere")
        suivis[nom] = d
        C.ecrire_jsonl(fichier(), suivis.values())
        suivi.fait(f"[{d['etat']}]  {nom} {d.get('version') or 'sans version'}{' · nouveau' if neuf else ''}")
    else:
        if len(choix) == maxi:  # le reste dans une heure : jamais plus de 60 demandes par heure
            C.ecrire_atomique(C.base() / "depots_pause.txt", "attente\n")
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

        # limite de GitHub atteinte : rien n'est perdu ni conclu, et on attend
        def refuse(c):
            raise urllib.error.HTTPError("u", 403, "limite", {}, None)
        C.ecrire_jsonl(fichier(), [d])
        suivre_paquet(api=refuse)
        assert connus()["bon/outil"] == d and a_suivre() == []
    print("depots : ok")


if __name__ == "__main__":
    test()
