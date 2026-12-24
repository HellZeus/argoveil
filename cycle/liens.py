"""Projets GitHub cités dans une vidéo : relevés, confirmés, lus comme du texte. Aucune IA ici.
Un nom ressemblant est seulement une piste : des copies piégées de vrais projets existent."""
import json, re, sys, urllib.error, urllib.request
from pathlib import Path

NOM = r"([A-Za-z0-9][\w-]{0,38})/([A-Za-z0-9_][\w.-]{0,80})"
FORMES = [re.compile(r"github\.com\s*/\s*" + NOM, re.I), re.compile(r"(?:npx\s+skills\s+add|plugin\s+marketplace\s+add|gh\s+repo\s+clone)\s+(?:https?://github\.com/)?" + NOM, re.I)]
PAS_DEPOT = {"features", "topics", "orgs", "sponsors", "marketplace", "settings", "search", "login", "about", "apps", "collections", "trending", "explore"}

RESTE = {}  # « core » : demandes que GitHub permet encore cette heure à cette adresse internet, lues dans ses réponses


def noter_reste(entetes):
    n = str(entetes.get("X-RateLimit-Remaining") or "")
    if n.isdigit() and entetes.get("X-RateLimit-Resource", "core") == "core":  # les recherches sont comptées à part
        RESTE["core"] = int(n)


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def octets_github(hote, chemin, limite):
    if hote not in ("api.github.com", "raw.githubusercontent.com") or chemin.startswith("/"):
        raise ValueError("destination GitHub invalide")
    ouverture = urllib.request.build_opener(urllib.request.ProxyHandler({}), SansRedirection())
    req = urllib.request.Request("https://" + hote + "/" + chemin,
                                 headers={"User-Agent": "lecteur", "Accept": "application/vnd.github+json"})
    with ouverture.open(req, timeout=12) as r:
        octets = r.read(limite + 1)
    if len(octets) > limite:
        raise ProjetTropGros()
    return octets


class ProjetTropGros(ValueError):
    pass


def api_stricte(chemin):
    return api(chemin, stricte=True)


def api(chemin, *, stricte=False):
    """Réponse de GitHub, {} si introuvable (404). Les autres pannes remontent : ce n'est pas « introuvable »."""
    try:
        if stricte:
            return json.loads(octets_github("api.github.com", chemin, 8_000_000))
        with urllib.request.urlopen(urllib.request.Request("https://api.github.com/" + chemin, headers={"User-Agent": "lecteur", "Accept": "application/vnd.github+json"}), timeout=30) as r:
            noter_reste(r.headers)
            return json.load(r)
    except urllib.error.HTTPError as e:
        noter_reste(e.headers or {})
        if e.code in (404, 451) or (stricte and e.code == 409):
            return {}
        raise


def relever(texte):
    """{dépôt: {vu, lignes, origines}} ; origine = titre de la section (description, écran, parole)."""
    res, section = {}, "parole"
    for l in texte.splitlines():
        if l.startswith("#"):
            t = l.lower(); section = "description" if "description" in t else "ecran" if "écran" in t or "image" in t else "parole"
        for f in FORMES:
            for a, b in f.findall(l):
                b = re.sub(r"\.git$|[.,;:…]+$", "", b)
                if a.lower() in PAS_DEPOT or not b: continue
                x = res.setdefault(f"{a}/{b}".lower(), {"vu": f"{a}/{b}", "lignes": [], "origines": []}); x["lignes"].append(l.strip()[:200])
                if section not in x["origines"]: x["origines"].append(section)
    return res


def proches(a, b):
    import difflib
    return a != b and difflib.SequenceMatcher(None, a, b).ratio() >= 0.72


def confirmer(texte, date_video="", api=api):
    """Confirmé = le dépôt existe et a 2 preuves, sans alerte. Sinon « à relire » ou « introuvable »."""
    R, sortie = relever(texte), []
    for k, x in R.items():
        d = api(f"repos/{x['vu']}"); x.update(retenu=d.get("full_name", ""), existe=bool(d), preuves=[], alertes=[], infos={})
        if d:
            x["infos"] = dict(description=d.get("description") or "", licence=(d.get("license") or {}).get("spdx_id") or "non trouvée", cree=d["created_at"][:10], branche=d["default_branch"])
            if "description" in x["origines"]: x["preuves"].append("adresse écrite par l'auteur dans la description")
            if d.get("fork"): x["alertes"].append("copie (fork) de " + (d.get("parent") or {}).get("full_name", "un autre projet"))
            if x["retenu"].lower() != k: x["alertes"].append("le projet a changé de nom : " + x["retenu"])
            if date_video and x["infos"]["cree"] > date_video: x["alertes"].append("projet créé après la vidéo")
            if re.search(r"[-_](improved|pro|free|official|cracked)$", k): x["alertes"].append("nom qui imite souvent un autre projet")
        sortie.append(x)
    for x in sortie:
        if not x["existe"]: x["etat"] = "introuvable"; continue
        autres = [y for y in sortie if y is not x and proches(x["vu"].lower(), y["vu"].lower())]
        if any(y["existe"] for y in autres): x["alertes"].append("un autre projet existant a presque le même nom dans la vidéo")
        elif len(x["lignes"]) >= 2: x["preuves"].append(f"même adresse lue {len(x['lignes'])} fois")
        if len(x["preuves"]) < 2:
            lisez = api(f"repos/{x['retenu']}/readme")
            if lisez:
                import base64
                t = re.sub(r"\s+", " ", base64.b64decode(lisez.get("content", "")).decode("utf-8", "replace")).lower()
                # une commande particulière (avec un tiret, un / ou un @) vue dans la vidéo et présente dans la présentation du projet
                ailleurs = {m.lower() for m in re.findall(r"(?:npx|npm|pip|claude|uvx?|brew|/plugin)\s+[\w@/. :-]{6,60}", texte, re.I)}
                if any(c.strip() in t and x["retenu"].split("/")[1].lower() in c for c in ailleurs): x["preuves"].append("commande de la vidéo retrouvée dans la présentation du projet")
        x["etat"] = "a_relire" if x["alertes"] or len(x["preuves"]) < 2 else "confirme"
    return sortie


def test():
    from unittest.mock import MagicMock, patch

    vrai = {"full_name": "bon/outil-net", "created_at": "2026-01-01T", "default_branch": "main", "fork": False}
    import base64

    assert SansRedirection().redirect_request(None, None, 301, "", {}, "https://exemple.invalid") is None
    with patch.object(urllib.request, "build_opener") as construire:
        reponse = MagicMock()
        construire.return_value.open.return_value.__enter__.return_value = reponse
        reponse.read.return_value = b"{}"
        assert api_stricte("repos/bon/outil-net") == {}
        assert construire.return_value.open.call_args.args[0].full_url == "https://api.github.com/repos/bon/outil-net"
        try:
            octets_github("api.github.com", "repos/bon/outil-net", 1)
            assert False
        except ProjetTropGros:
            reponse.read.assert_called_with(2)
    try:
        with patch.object(urllib.request, "urlopen") as ouvrir:
            rep = ouvrir.return_value.__enter__.return_value
            rep.read.return_value = b"{}"
            for entetes in ({"X-RateLimit-Remaining": "12", "X-RateLimit-Resource": "core"}, {"X-RateLimit-Remaining": "3", "X-RateLimit-Resource": "search"}, {}):
                rep.headers = entetes
                assert api("repos/a/b") == {} and RESTE == {"core": 12}, RESTE
            ouvrir.side_effect = urllib.error.HTTPError("u", 404, "absent", {"X-RateLimit-Remaining": "11"}, None)
            assert api("repos/a/b") == {} and RESTE == {"core": 11}
    finally:
        RESTE.clear()
    faux = lambda c: ({"content": base64.b64encode(b"Run npx outil-net start now").decode()} if c.endswith("/readme") else {**vrai, "full_name": c[6:]} if "bon/" in c or "bom/" in c else {})
    t = "# x\n## Texte lu à l'écran\n- github.com/bon/outil-net | npx outil-net start\n- github.com/bon/outil-net.\n- github.com/bno/outil-net\n"
    r = {x["vu"]: x for x in confirmer(t, api=faux)}
    assert r["bon/outil-net"]["etat"] == "confirme" and r["bno/outil-net"]["etat"] == "introuvable", r
    r = {x["vu"]: x for x in confirmer(t + "- github.com/bom/outil-net\n", api=faux)}; assert r["bon/outil-net"]["etat"] == r["bom/outil-net"]["etat"] == "a_relire"  # deux vrais presque pareils : on ne choisit pas
    assert confirmer(t, "2025-01-01", faux)[0]["etat"] == "a_relire" and not relever("github.com/features/actions")
    print("liens : ok")
