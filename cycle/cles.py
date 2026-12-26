"""Clés gratuites que la personne peut coller dans les Réglages : recherche web (Keenable, TinyFish) et suivi des projets (GitHub).
Gardées dans le coffre de Windows (DPAPI), lisibles seulement par sa session. Jamais dans reglages.json, les journaux, la page ou la base commune.
Test : python -I cles.py"""
import ctypes, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402

NOMS = ("keenable", "tinyfish", "github")
_LUES = {}


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_char))]


def coffre(octets, proteger):
    """Coffre de Windows (DPAPI) : lisible seulement par cette session Windows."""
    tampon = ctypes.create_string_buffer(octets, len(octets))
    entree, sortie = _Blob(len(octets), ctypes.cast(tampon, ctypes.POINTER(ctypes.c_char))), _Blob()
    f = ctypes.windll.crypt32.CryptProtectData if proteger else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(entree), None, None, None, None, 0, ctypes.byref(sortie)):
        raise OSError("coffre de Windows indisponible")
    try:
        return ctypes.string_at(sortie.pbData, sortie.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(sortie.pbData)


def fichier(nom, donnees=None):
    if nom not in NOMS:
        raise ValueError("clé inconnue")
    return Path(donnees or C.donnees()) / f"cle_{NOMS[NOMS.index(nom)]}.dpapi"  # le nom vient de la liste, jamais de la demande


def _marque(nom, donnees=None):
    return fichier(nom, donnees).with_suffix(".refusee")


def enregistrer(nom, cle, donnees=None):
    cle = str(cle).strip()
    if not re.fullmatch(r"[\x21-\x7e]{16,300}", cle):  # un saut de ligne ou un espace passerait dans un en-tête
        raise ValueError("cette clé n'a pas la bonne forme")
    f = fichier(nom, donnees)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(coffre(cle.encode("ascii"), True))
    _marque(nom, donnees).unlink(missing_ok=True)


def effacer(nom, donnees=None):
    fichier(nom, donnees).unlink(missing_ok=True)
    _marque(nom, donnees).unlink(missing_ok=True)


def lire(nom, donnees=None):
    """La clé, ou "" si elle n'existe pas, a été refusée par le site ou ne se lit pas ici."""
    try:
        f = fichier(nom, donnees)
        date = f.stat().st_mtime_ns
        if _marque(nom, donnees).exists():
            return ""
        if _LUES.get(f, (0,))[0] != date:
            _LUES[f] = date, coffre(f.read_bytes(), False).decode("ascii")
        return _LUES[f][1]
    except (OSError, ValueError, AttributeError, RuntimeError):  # AttributeError : pas de coffre Windows ici ; RuntimeError : pas de dossier de données
        return ""


def refusee(nom):
    """Le site refuse cette clé (401) : elle ne sert plus, et la page le dit, jusqu'à ce qu'une autre soit collée."""
    if fichier(nom).exists():
        _marque(nom).write_text("", encoding="ascii")


def etat(donnees=None):
    """Pour la page : jamais la clé, seulement si elle est là et si elle marche."""
    return {n: "absente" if not fichier(n, donnees).exists() else "gardee" if lire(n, donnees) else "refusee" for n in NOMS}


def test_moteurs():
    """Relais : Keenable sans clé, TinyFish, Keenable avec clé ; une limite, une panne ou une clé refusée passent au suivant."""
    import io, json, urllib.error, urllib.request
    from email.message import Message
    from types import SimpleNamespace
    from unittest.mock import patch
    heure, appels, reponses = [1000.0], [], []
    keenable = lambda texte, erreur=False: {"result": {"content": [{"text": texte}], "isError": erreur}}  # noqa: E731
    page = [{"url": "https://a.invalid", "title": "a"}]

    def web(req, timeout):
        appels.append(("tinyfish" if "tinyfish" in req.full_url else "keenable", req.get_header("X-api-key") or "", req.full_url))
        r = reponses.pop(0)
        if isinstance(r, int):
            raise urllib.error.HTTPError(req.full_url, r, "non", Message(), io.BytesIO(b""))
        return io.BytesIO(json.dumps(r).encode())
    horloge = SimpleNamespace(monotonic=lambda: heure[0], sleep=lambda s: heure.__setitem__(0, heure[0] + s + .01))
    ok, limite = keenable(json.dumps({"results": page})), keenable("Public API hourly limit reached. Retry after: 1800s", True)
    enregistrer("tinyfish", "t" * 20)
    enregistrer("keenable", "k" * 20)
    with patch.object(urllib.request, "urlopen", web), patch.object(C, "time", horloge), patch.object(C, "_CACHE_WEB", {}), patch.object(C, "_REPOS_WEB", {}):
        reponses[:] = [ok]
        assert C.recherche_web("un") == page and appels == [("keenable", "", C.KEENABLE)]
        reponses[:] = [limite, {"results": [{"url": "https://meta.stackoverflow.com/q"}, *page]}, {"results": page}]
        envoi = json.loads(C._arguments_keenable("tps", "a.test,b.test", 12, (), "", ""))["params"]["arguments"]
        assert envoi["query"] == "tps site:a.test OR site:b.test" and "site" not in envoi and json.loads(C._arguments_keenable("tps", "a.test", 3, (), "", ""))["params"]["arguments"]["site"] == "a.test"
        assert C.recherche_web("deux", exclure=("x.invalid",)) == page and C.recherche_web("trois", site="b.invalid", apres="7d") == page
        assert [a[:2] for a in appels[1:]] == [("keenable", ""), ("tinyfish", "t" * 20), ("tinyfish", "t" * 20)] and "recency_minutes=10080" in appels[-1][2]
        assert not any("t" * 20 in a[2] for a in appels)  # jamais dans l'adresse
        reponses[:] = [402, ok]
        assert C.recherche_web("quatre") == page and appels[-1][:2] == ("keenable", "k" * 20)
        reponses[:] = [401]
        try:
            C.recherche_web("cinq")  # sa clé ne marche plus, les deux autres se reposent encore longtemps
            raise AssertionError("tout est à la limite")
        except OSError as e:
            assert etat()["keenable"] == "refusee" and "k" * 20 not in str(e)
        heure[0] += 4000
        pannes = []
        with patch.object(urllib.request, "urlopen", lambda req, timeout: pannes.append(req) or (_ for _ in ()).throw(urllib.error.URLError("coupé"))):
            avant = heure[0]
            try:
                C.recherche_web("internet coupé")
                raise AssertionError("panne attendue")
            except OSError:
                assert heure[0] == avant and len(pannes) == 2  # un essai par moteur, aucune attente
        avant, reponses[:] = heure[0], [keenable("Retry after: 30s", True), 429, ok]
        assert C.recherche_web("limite courte") == page and avant + 30 <= heure[0] < avant + 31 and appels[-1][:2] == ("keenable", "")
        heure[0] += 100
        reponses[:] = [ok]
        assert C.recherche_web("courte vidéo", site="tiktok.com") == page and appels[-1][0] == "keenable"
        reponses[:] = [503, {"results": page}]
        assert C.recherche_web("six") == page and appels[-1][0] == "tinyfish"  # panne passagère : le suivant répond
    effacer("tinyfish")
    effacer("keenable")


def test():
    import os, tempfile
    with tempfile.TemporaryDirectory() as d:
        os.environ["CYCLE_DONNEES"] = d
        secret = "essai-" + "0123456789" * 2
        assert lire("github") == "" and etat() == dict.fromkeys(NOMS, "absente")
        enregistrer("github", f" {secret}\n")
        assert lire("github") == secret and secret.encode() not in fichier("github").read_bytes() and etat()["github"] == "gardee"
        refusee("github")
        assert lire("github") == "" and etat()["github"] == "refusee"
        enregistrer("github", secret + "b")
        assert lire("github") == secret + "b" and etat()["github"] == "gardee"
        for faux in ("court", "a" * 20 + "\r\nX: y", "é" * 20):
            try:
                enregistrer("github", faux)
                raise AssertionError(faux)
            except ValueError as e:
                assert faux not in str(e)
        try:
            fichier("../autre")
            raise AssertionError("nom inconnu accepté")
        except ValueError:
            pass
        test_moteurs()
        fichier("github").write_bytes(b"copie d'un autre PC")
        assert lire("github") == "" and etat()["github"] == "refusee"  # illisible ici : la page ne dit pas « gardée »
        effacer("github")
        refusee("github")
        assert lire("github") == "" and not list(Path(d).glob("cle_*"))
    print("test ok")


if __name__ == "__main__":
    test()
