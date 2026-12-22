"""Étape « comptes » : les chaînes YouTube et comptes TikTok que la personne suit (réglage « comptes », [{cle, url, anciennes}]).
Toutes les 6 heures, la page publique de chaque compte est lue ; une vidéo jamais vue va dans la file d'analyse. Sans IA.
Première lecture : « anciennes » = ses dernières vidéos aussi, sinon elles sont seulement notées comme vues.
État gardé dans base\\comptes.json. comptes_avis.json : nouveautés à annoncer, lu puis effacé par app\\travailleur.py.
Instagram : pas possible sans se connecter, et ses conditions interdisent la lecture automatique."""
import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
import recherche  # noqa: E402

TOUS_LES, APRES_PANNE = 6 * 3600, 3600  # secondes
ANCIENNES, NOUVELLES = 50, 15  # vidéos lues par page : première fois, puis à chaque passage
DUREE_MAX = 2 * 3600  # un direct de 5 heures bloquerait la file
MAXI = 50  # comptes suivis
VUS_MAX = 1000


def lire_lien(texte):
    """(clé, adresse) d'un compte à partir de son lien. ValueError avec la phrase à montrer."""
    lien = str(texte or "").strip()
    m = re.match(r"(?:https?://)?(?:www\.|m\.|vm\.|vt\.)?(youtube\.com|tiktok\.com|instagram\.com)/([^?#]*)", lien, re.I)
    if not m:
        raise ValueError("Colle le lien d’une chaîne YouTube ou d’un compte TikTok.")
    site, chemin = m[1].lower(), unquote(m[2]).strip("/")  # un nom accentué copié du navigateur arrive en %C3%89
    if site == "instagram.com":
        raise ValueError("Instagram ne laisse pas suivre un compte sans s’y connecter. Beaucoup de créateurs publient aussi sur TikTok ou YouTube : colle plutôt ce lien-là.")
    if site == "tiktok.com" and (n := re.match(r"@[\w.]{2,40}(?=/|$)", chemin)):
        return "tt:" + n[0].lower(), f"https://www.tiktok.com/{n[0]}"
    if site == "youtube.com" and (n := re.match(r"(?:@[\w.·-]{2,60}|channel/UC[\w-]{22}|(?:c|user)/[\w.-]{1,60})(?=/|$)", chemin)):
        return "yt:" + (n[0] if n[0].startswith("channel/") else n[0].lower()), f"https://www.youtube.com/{n[0]}"
    raise ValueError("Ce lien ne mène pas à un compte. Ouvre la page de la chaîne ou du compte, puis copie son adresse.")


def suivis(reglages):
    return [c for c in reglages.get("comptes") or [] if isinstance(c, dict) and c.get("cle") and c.get("url")]


def lire_etat(base):
    try:
        d = json.loads((Path(base) / "comptes.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def public(base, reglages):
    """Pour la fenêtre : chaque compte, sa dernière lecture et sa dernière vidéo."""
    etat = lire_etat(base)
    return [{"cle": c["cle"], "url": c["url"], **{k: etat.get(c["cle"], {}).get(k) for k in ("quand", "panne", "ajoutees", "derniere")},
             "vide": bool((e := etat.get(c["cle"], {})).get("quand") and not e.get("vus"))} for c in suivis(reglages)]


def a_faire():
    etat, t = lire_etat(C.base()), time.time()
    if not recherche.restant_jour():
        return []
    return [c for c in suivis(C.reglages()) if t - etat.get(c["cle"], {}).get("quand", 0) >= TOUS_LES and t - etat.get(c["cle"], {}).get("panne", 0) >= APRES_PANNE]


def oublier(base, cle):
    """Compte suivi de nouveau : il repart de zéro, sinon « anciennes vidéos » serait ignoré. Une vidéo déjà en file ou analysée n'est pas reprise (recherche.pris)."""
    etat = lire_etat(base)
    if etat.pop(cle, None) is not None:
        C.ecrire_atomique(Path(base) / "comptes.json", json.dumps(etat, ensure_ascii=False))


def lister(page, combien):
    """[{id, url, titre, duree}] d'une page de compte, la plus récente d'abord. Les directs pas finis sont laissés pour plus tard."""
    sortie = []
    for ligne in recherche._yt(["--flat-playlist", "--playlist-end", str(combien), "--print", "%(id)s|%(duration)s|%(live_status)s|%(title)s", page], 120):
        i, duree, direct, titre = (ligne.split("|", 3) + ["", "", ""])[:4]
        if not re.fullmatch(r"[\w-]{5,30}", i) or direct in ("is_live", "is_upcoming"):
            continue
        url = f"https://www.youtube.com/watch?v={i}" if page.startswith("https://www.youtube.com/") else f"{page}/video/{i}"
        sortie.append({"id": recherche.ident(url), "url": url, "titre": titre[:150], "duree": float(duree) if re.fullmatch(r"\d+(?:\.\d+)?", duree) else 0})
    return sortie


def passage():
    """Lit chaque compte à voir. Renvoie le nombre de vidéos mises en file."""
    recherche.reparer()
    comptes, total, avis = a_faire(), 0, []
    suivi, pris = C.Suivi("comptes", len(comptes)), recherche.pris()
    for c in comptes:
        nom = c["cle"].split(":", 1)[1]
        suivi.en_cours(nom)
        e = dict(lire_etat(C.base()).get(c["cle"], {}))
        vus, lues, neuves, ratees = list(e.get("vus", [])), list(e.get("pages", [])), [], 0
        pages = [c["url"] + "/shorts", c["url"] + "/videos"] if c["cle"].startswith("yt:") else [c["url"]]
        for page in pages:
            premiere = page not in lues  # par page : une page en panne la première fois ne passe pas pour 50 nouveautés ensuite
            try:
                videos = lister(page, ANCIENNES if premiere else NOUVELLES)
            except (OSError, subprocess.SubprocessError) as x:
                if not re.search(r"does not have a \w+ tab", str(getattr(x, "stderr", None) or "")):
                    ratees += 1
                    continue
                videos = []  # onglet qui n'existe pas encore : page lue et vide, sa première vidéo sera une nouveauté
                if premiere:
                    lues.append(page)
            coupee = False
            for v in videos:
                if v["id"] in vus:
                    continue
                if premiere and not c.get("anciennes") or v["duree"] > DUREE_MAX or v["id"] in pris:
                    vus.append(v["id"])
                elif recherche.restant_jour():  # limite du jour atteinte : pas notée vue, elle passera demain
                    recherche.mettre_en_file(v["id"], v["url"], compte=nom, titre=v["titre"])
                    vus.append(v["id"])
                    pris.add(v["id"])
                    neuves.append(v)
                    if not premiere:
                        avis.append({"compte": nom, "url": v["url"], "titre": v["titre"]})
                else:
                    coupee = True
            if premiere and videos and not coupee:  # coupée par la limite du jour : les anciennes qui restent seront reprises demain
                lues.append(page)
        if ratees == len(pages):
            e["panne"] = time.time()
        else:
            e.update(quand=time.time(), panne=0, vus=vus[-VUS_MAX:], pages=lues, ajoutees=e.get("ajoutees", 0) + len(neuves))
            if neuves:
                e["derniere"] = {"titre": neuves[0]["titre"], "url": neuves[0]["url"]}
        if avis:
            C.ecrire_atomique(C.donnees() / "comptes_avis.json", json.dumps(avis, ensure_ascii=False))
        C.ecrire_atomique(C.base() / "comptes.json", json.dumps({**lire_etat(C.base()), c["cle"]: e}, ensure_ascii=False))
        total += len(neuves)
        suivi.fait(f"{nom} : page illisible, nouvel essai dans une heure" if e.get("panne") else f"{nom} : {len(neuves)} vidéo(s) à regarder")
    suivi.fin()
    return total


def test():
    import os
    import tempfile
    from unittest.mock import patch
    for lien, cle, url in (("https://www.youtube.com/@Bon.Nom/videos?x=1", "yt:@bon.nom", "https://www.youtube.com/@Bon.Nom"), ("tiktok.com/@a_b/video/123", "tt:@a_b", "https://www.tiktok.com/@a_b"),
                           ("https://www.youtube.com/@%C3%89milie", "yt:@émilie", "https://www.youtube.com/@Émilie"), ("https://youtube.com/channel/UC" + "a" * 22, "yt:channel/UC" + "a" * 22, "https://www.youtube.com/channel/UC" + "a" * 22)):
        assert lire_lien(lien) == (cle, url), lien
    for lien, mot in (("https://www.instagram.com/x/", "Instagram"), ("https://www.youtube.com/watch?v=aaaaaaaaaaa", "compte"), ("https://evil.example/youtube.com/@x", "Colle"), ("https://vm.tiktok.com/ZMabc/", "compte"), ("https://www.youtube.com/@a%20--exec", "compte"), ("--exec x", "Colle"), (None, "Colle")):
        try:
            lire_lien(lien)
            raise AssertionError(lien)
        except ValueError as e:
            assert mot in str(e), (lien, e)
    with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, {"CYCLE_DONNEES": d, "CYCLE_REGLAGES": str(Path(d, "r.json")), "CYCLE_ANALYSES": str(Path(d, "a"))}):
        def regler(anciennes, **k):
            Path(d, "r.json").write_text(json.dumps({"comptes": [{"cle": "yt:@x", "url": "https://www.youtube.com/@x", "anciennes": anciennes}], **k}), encoding="utf-8")
        ligne = lambda i, duree="60", direct="NA": f"{i * 11}|{duree}|{direct}|Titre | {i}"  # noqa: E731
        pages = {"shorts": subprocess.CalledProcessError(1, "x"), "videos": [ligne("a"), ligne("b")]}

        def faux(args, delai):
            p = pages[args[-1].rsplit("/", 1)[1]]
            if isinstance(p, Exception):
                raise p
            return p[:int(args[2])]

        def encore():
            e = lire_etat(C.base())
            e["yt:@x"].update(quand=0, panne=0)
            C.ecrire_atomique(C.base() / "comptes.json", json.dumps(e))
        file = lambda: sorted(p.stem[0] for p in Path(d, "file", "a_faire").glob("*.txt"))  # noqa: E731
        avis = Path(d, "comptes_avis.json")
        with patch.object(recherche, "_yt", lambda *a: ["7722257662485875999|9|NA|T"]):
            assert lister("https://www.tiktok.com/@youtube.com", 1)[0]["url"] == "https://www.tiktok.com/@youtube.com/video/7722257662485875999"
        with patch.object(recherche, "_yt", faux):
            regler(False)
            assert len(a_faire()) == 1 and passage() == 0 and not file() and not avis.exists() and not a_faire()  # anciennes seulement notées
            pages["videos"] = [ligne("f", direct="is_upcoming"), ligne("d", "18000"), ligne("c"), ligne("a")]
            pages["shorts"] = [ligne("s")]  # onglet lu pour la première fois : pas une nouveauté
            encore()
            assert passage() == 1 and file() == ["c"] and [a["titre"] for a in json.loads(avis.read_text(encoding="utf-8"))] == ["Titre | c"]
            pages["videos"].insert(0, ligne("f"))  # le direct est fini
            encore()
            assert passage() == 1 and file() == ["c", "f"]
            encore()
            assert passage() == 0
            p = public(C.base(), C.reglages())[0]
            assert p["ajoutees"] == 2 and p["derniere"]["titre"] == "Titre | f"
            pages["videos"], pages["shorts"] = OSError("coupé"), OSError("coupé")
            encore()
            assert passage() == 0 and public(C.base(), C.reglages())[0]["panne"] and not a_faire()  # panne : pas en boucle
            (C.base() / "comptes.json").unlink()
            avis.unlink()
            regler(True, videos_par_jour=4)  # anciennes voulues, limite du jour : 2 déjà mises en file, 2 de plus
            pages["videos"], pages["shorts"] = [ligne(x) for x in "ghi"], []
            assert passage() == 2 and file() == ["c", "f", "g", "h"] and not a_faire()
            regler(True)
            encore()
            assert passage() == 1 and "i" in file() and not avis.exists()  # la fin des anciennes n'est pas une nouveauté
            # jamais eu de Shorts, puis un premier : c'est une nouveauté
            sans = subprocess.CalledProcessError(1, "x", stderr="ERROR: [youtube:tab] @x: This channel does not have a shorts tab")
            oublier(C.base(), "yt:@x")
            regler(False)
            pages["shorts"] = sans
            assert passage() == 0
            pages["shorts"] = [ligne("n")]
            encore()
            assert passage() == 1 and "n" in file() and avis.exists()
            # suivi de nouveau avec ses anciennes : la case compte
            oublier(C.base(), "yt:@x")
            regler(True)
            pages["videos"] = [ligne("p"), ligne("g")]
            assert passage() == 1 and "p" in file()
            oublier(C.base(), "yt:@x")
            pages["videos"] = pages["shorts"] = sans
            assert passage() == 0 and public(C.base(), C.reglages())[0]["vide"]  # mauvaise adresse : la fenêtre le dit
    print("comptes.py : test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
