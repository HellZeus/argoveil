"""Site en lecture seule : la constellation et la recherche, pour des personnes invitées. Python seul, rien à installer.

  python -I web.py preparer FAITS.jsonl DOSSIER   fabrique le dossier à copier sur le serveur (sans note privée ni mot de l'auteur)
  python -I web.py inviter PRENOM                 crée un code, montré une seule fois
  python -I web.py retirer PRENOM                 ferme l'accès tout de suite
  python -I web.py liste                          qui est invité, et sa dernière venue
  python -I web.py lancer [PORT]                  ouvre le site sur cet ordinateur seulement (127.0.0.1)
  python -I web.py maison [PORT]                  pareil, et les ordinateurs de la maison peuvent y venir
  python -I web.py test

Avec « lancer », il n'écoute jamais le réseau : c'est le tunnel ou le serveur HTTPS devant lui qui le montre (voir README.md)."""
import base64
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
from collections import defaultdict, deque
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "app"))
import chercher as R  # noqa: E402

PORT = 8790
DUREE = 30 * 86400  # une connexion dure 30 jours
LETTRES = "abcdefghjkmnpqrstuvwxyz23456789"  # sans i, l, o, 0, 1 : faciles à confondre
PUBLIC = ("id", "theme", "sujet", "texte", "type", "statut", "preuve", "source", "date", "verifie_le", "version", "projet")  # le reste ne sort jamais
PROTECTION = {"Content-Security-Policy": "default-src 'none'; img-src data:; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
              "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"}


def lire_json(p, defaut):
    """Un fichier absent vaut « defaut » ; un fichier abîmé arrête tout, plutôt que d'effacer les invités à la prochaine écriture."""
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else defaut


def ecrire(p, texte):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(texte, encoding="utf-8")
    os.replace(tmp, p)


class Acces:
    """Un code par personne. Seule son empreinte est gardée : le fichier volé ne donne aucun code."""

    def __init__(self, dossier):
        self.codes, self.secret, self.venues = dossier / "codes.json", dossier / "secret.txt", dossier / "venues.jsonl"
        if not self.secret.exists():
            ecrire(self.secret, secrets.token_hex(32))

    @staticmethod
    def empreinte(code):
        # 20 lettres au hasard (environ 99 bits) : impossible à deviner, une empreinte simple suffit
        return hashlib.sha256(re.sub(r"[^a-z0-9]", "", code.lower()).encode()).hexdigest()

    def inviter(self, nom):
        code = "-".join("".join(secrets.choice(LETTRES) for _ in range(5)) for _ in range(4))
        ecrire(self.codes, json.dumps({**lire_json(self.codes, {}), nom: self.empreinte(code)}, ensure_ascii=False, indent=1))
        return code

    def retirer(self, nom):
        c = lire_json(self.codes, {})
        la = c.pop(nom, None)
        ecrire(self.codes, json.dumps(c, ensure_ascii=False, indent=1))
        return bool(la)

    def signer(self, nom, fin, empreinte):
        # l'empreinte du code entre dans la signature : code retiré ou changé = connexion fermée aussitôt
        return hmac.new(self.secret.read_bytes(), f"{nom}|{fin}|{empreinte}".encode(), "sha256").hexdigest()

    def entrer(self, code):
        e = self.empreinte(code)
        nom = next((n for n, x in lire_json(self.codes, {}).items() if hmac.compare_digest(x, e)), None)
        if not nom:
            return None
        fin = int(time.time()) + DUREE
        with self.venues.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"nom": nom, "date": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False) + "\n")
        return f"{nom.encode().hex()}.{fin}.{self.signer(nom, fin, e)}"

    def qui(self, jeton):
        try:
            h, fin, signe = jeton.split(".")
            nom = bytes.fromhex(h).decode()
            e = lire_json(self.codes, {}).get(nom)
            return nom if e and int(fin) > time.time() and hmac.compare_digest(signe.encode(), self.signer(nom, int(fin), e).encode()) else None
        except (ValueError, UnicodeError):
            return None


class Base:
    """La base en mémoire, relue seulement quand le fichier change."""

    def __init__(self, fichier):
        self.fichier, self.vu, self.faits, self.places, self.verrou = fichier, None, [], {}, threading.Lock()

    def lire(self):
        with self.verrou:
            vu = [p.stat().st_mtime_ns if p.exists() else None for p in (self.fichier, self.fichier.with_name("ciel_places.json"))]
            if vu != self.vu:
                self.faits, self.places, self.vu = R.lire(self.fichier), R.places(self.fichier.parent), vu
            return self.faits, self.places


def pages():
    """Les deux pages, tirées de celle du logiciel : un seul dessin à entretenir."""
    s = (RACINE / "app" / "page.html").read_text(encoding="utf-8")
    style = re.search(r"<style>.*?</style>", s, re.S).group()
    savoir = re.search(r'<div data-page="savoir" class="cache">(.*?)<div data-page="monia"', s, re.S).group(1).rsplit("</div>", 1)[0]
    savoir = savoir.replace("<h1>Savoir</h1>", "<h1>Notre base de connaissances</h1>").replace("dans ma base", "dans la base").replace("de ma base", "de la base").replace("de ta base", "de la base")
    logo = base64.b64encode((RACINE / "app" / "logo.png").read_bytes()).decode()
    haut = f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Argoveil</title>{style}</head><body><div id="appli"><header><p class="marque"><img src="data:image/png;base64,{logo}" alt="">Argoveil</p>'
    site = haut + f'<form method="post" action="/sortir"><button class="second">Sortir</button></form></header><main><div>{savoir}</div></main></div><script src="/savoir.js"></script><script src="/site.js"></script></body></html>'
    porte = haut + """</header><main><div><h1>Bienvenue</h1><section class="carte hl"><h2>Entrer</h2><p>Cette base est ouverte aux personnes invitées. Colle le code que tu as reçu.</p>%ERREUR%
      <form method="post" action="/entrer"><label for="code">Ton code</label><input id="code" name="code" type="password" maxlength="60" autocomplete="current-password" required autofocus>
      <div class="actions"><button>Entrer</button></div></form></section></div></main></div></body></html>"""
    return site.encode(), porte


SITE_JS = "document.querySelector('#rStatut option[value=perdu]').remove();\nchargerCiel(); chercher();\n"


def de_la_maison(adresse, hote):
    """Vrai si la personne est sur le réseau local ET a tapé une adresse locale (un tunnel ou un nom de site sont refusés)."""
    try:
        return all(ipaddress.ip_address(a).is_private and not ipaddress.ip_address(a).is_unspecified for a in (adresse, hote))
    except ValueError:
        return False


def fabrique(dossier, maison=False):
    acces, base = Acces(dossier), Base(dossier / "faits.jsonl")
    site, porte = pages()
    savoir_js = (RACINE / "app" / "savoir.js").read_bytes()
    demandes, verrou = defaultdict(deque), threading.Lock()

    def trop(nom):
        """60 recherches par minute et par personne : le serveur reste libre pour les autres."""
        with verrou:
            d, t = demandes[nom], time.time()
            while d and d[0] < t - 60:
                d.popleft()
            d.append(t)
            return len(d) > 60

    class Page(BaseHTTPRequestHandler):
        def parse_request(self):
            if not super().parse_request():
                return False
            if maison and not de_la_maison(self.client_address[0], (self.headers.get("Host") or "").split(":")[0]):
                self.close_connection = True
                self.envoyer(b"", "text/plain", 403)
                return False
            return True

        timeout = 10  # une connexion qui traîne est coupée
        server_version, sys_version = "Argoveil", ""

        def envoyer(self, corps, type_="application/json; charset=utf-8", code=200, **entetes):
            self.send_response(code)
            for k, v in {**PROTECTION, "Content-Type": type_, "Content-Length": str(len(corps)), **entetes}.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(corps)

        def json(self, x):
            self.envoyer(json.dumps(x, ensure_ascii=False).encode())

        def aller(self, cookie=None):
            self.envoyer(b"", "text/plain", 303, Location="/", **({"Set_Cookie": cookie} if cookie is not None else {}))

        def cookie(self, valeur, duree):
            # le cookie ne voyage jamais en clair ; seule exception, l'essai sur cet ordinateur
            sur = "" if maison or (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost") else "; Secure"
            return f"entree={valeur}; Path=/; Max-Age={duree}; HttpOnly; SameSite=Strict{sur}"

        def nom(self):
            try:
                c = SimpleCookie(self.headers.get("Cookie") or "").get("entree")
            except Exception:  # noqa: BLE001 — cookie illisible : personne
                return None
            return acces.qui(c.value) if c else None

        def do_GET(self):
            u = urlparse(self.path)
            nom = self.nom()
            if not nom:
                return self.envoyer(porte.replace("%ERREUR%", "").encode(), "text/html; charset=utf-8") if u.path == "/" else self.envoyer(b"{}", code=401)
            q = {k: v[0][:300] for k, v in parse_qs(u.query).items()}
            if u.path == "/":
                return self.envoyer(site, "text/html; charset=utf-8")
            if u.path in ("/savoir.js", "/site.js"):
                return self.envoyer(savoir_js if u.path == "/savoir.js" else SITE_JS.encode(), "text/javascript; charset=utf-8")
            if u.path not in ("/ciel", "/chercher", "/fait"):
                return self.envoyer(b"{}", code=404)
            if trop(nom):
                return self.envoyer(b"{}", code=429)
            faits, places = base.lire()
            if u.path == "/ciel":
                return self.json(R.ciel(faits, places))
            if u.path == "/fait":
                return self.json(R.chercher([f for f in faits if f.get("id") == q.get("id")], ""))
            self.json(R.repondre(faits, q, places))

        def do_POST(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 <= n <= 1000:
                self.close_connection = True
                return self.envoyer(b"{}", code=413)
            corps = self.rfile.read(n).decode("utf-8", "replace")
            if self.path == "/sortir":
                return self.aller(self.cookie("", 0))
            if self.path != "/entrer":
                return self.envoyer(b"{}", code=404)
            jeton = acces.entrer(parse_qs(corps).get("code", [""])[0])
            if jeton:
                return self.aller(self.cookie(jeton, DUREE))
            time.sleep(.5)
            self.envoyer(porte.replace("%ERREUR%", '<p class="erreur" role="alert">Ce code ne marche pas. Vérifie-le, ou demande-en un nouveau.</p>').encode(), "text/html; charset=utf-8", 403)

        def log_message(self, *a):
            pass
    return Page


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    places = threading.BoundedSemaphore(64)  # au-delà, la connexion est refermée au lieu de remplir la mémoire

    def process_request(self, demande, adresse):
        if self.places.acquire(blocking=False):
            super().process_request(demande, adresse)
        else:
            self.shutdown_request(demande)

    def process_request_thread(self, demande, adresse):
        try:
            super().process_request_thread(demande, adresse)
        finally:
            self.places.release()


def publics(faits, fouiller, mots):
    """Garde les champs publics ; écarte un fait où il reste un mot de l'auteur, une adresse privée, un chemin ou une clé."""
    res = [{k: f[k] for k in PUBLIC if k in f} for f in faits if not f.get("remplace_par")]
    return [f for f in res if not fouiller(json.dumps(f, ensure_ascii=False).replace("\\\\", "\\"), mots)]


def places_publiques(p, bons, fouiller, mots):
    """Le ciel des faits montrés seulement ; un nom de sous-sujet douteux est remplacé."""
    ids = {f["id"] for f in bons}
    themes = [{**t, "sous": [{"mots": f"Groupe {i}" if fouiller(s.get("nom") or s["mots"], mots) else s.get("nom") or s["mots"]} for i, s in enumerate(t["sous"], 1)]} for t in p.get("themes", [])]
    return {"themes": themes, "etoiles": {i: e for i, e in p.get("etoiles", {}).items() if i in ids}, "liens": [l for l in p.get("liens", []) if ids.issuperset(l)]}


def preparer(faits, dossier):
    sys.path.insert(0, str(RACINE / "outils"))
    import fouille
    liste = os.environ.get("FOUILLE_MOTS", "")
    if not liste:
        raise SystemExit("FOUILLE_MOTS doit donner le fichier des mots de l'auteur.")
    mots = [m.strip() for m in Path(liste).read_text(encoding="utf-8").splitlines() if m.strip()]
    tous = R.lire(faits)
    bons = publics(tous, fouille.fouiller, mots)
    if not bons:
        raise SystemExit("Aucun fait à montrer : rien n'est écrit.")
    for nom in ("app/chercher.py", "app/page.html", "app/savoir.js", "outils/fouille.py", "site/web.py", "site/README.md", "site/argoveil-site.service", "site/LANCER_SITE.cmd"):
        (dossier / nom).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RACINE / nom, dossier / nom)
    ecrire(dossier / "donnees_site" / "faits.jsonl", "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in bons))
    ecrire(dossier / "donnees_site" / "ciel_places.json", json.dumps(places_publiques(R.places(Path(faits).parent), bons, fouille.fouiller, mots), ensure_ascii=False))
    print(f"{len(bons)} faits prêts, {len(tous) - len(bons)} laissés de côté")


def test():
    import tempfile
    import urllib.error
    import urllib.request
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        faits = [{"id": "F1", "theme": "video-montage", "sujet": "Silences", "texte": "Couper les silences.", "statut": "verifie", "note": "secret de travail", "source": {"video": "v"}},
                 {"id": "F2", "theme": "video-montage", "sujet": "x", "texte": "Voir C:" + "\\Users\\jean\\truc", "statut": "probable"},
                 {"id": "F3", "theme": "video-montage", "sujet": "x", "texte": "Ancien", "statut": "perdu", "remplace_par": "F1"}]
        sys.path.insert(0, str(RACINE / "outils"))
        import fouille
        bons = publics(faits, fouille.fouiller, ["jean"])
        assert [f["id"] for f in bons] == ["F1"] and "note" not in bons[0]
        ecrire(d / "faits.jsonl", "".join(json.dumps(f) + "\n" for f in bons))
        p = {"themes": [{"nom": "video-montage", "x": 0, "y": 0, "r": 9, "c": 0, "sous": [{"mots": "Coupe", "exemples": ["F2"]}, {"mots": "x", "nom": "Truc de Jean"}]}], "etoiles": {"F1": [1, 2, 0, 0], "F2": [3, 4, 0, 0]}, "liens": [["F1", "F2"]]}
        p = places_publiques(p, bons, fouille.fouiller, ["jean"])
        assert p["themes"][0]["sous"] == [{"mots": "Coupe"}, {"mots": "Groupe 2"}] and list(p["etoiles"]) == ["F1"] and not p["liens"]
        ecrire(d / "ciel_places.json", json.dumps(p))
        a = Acces(d)
        code = a.inviter("Léa")
        assert code not in (d / "codes.json").read_text(encoding="utf-8") and a.entrer("") is None and a.entrer("mauvais") is None
        s = Serveur(("127.0.0.1", 0), fabrique(d))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{s.server_port}"

        class Rester(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *x):
                return None
        ouvrir = urllib.request.build_opener(Rester).open

        def aller(chemin, corps=None, cookie="", **h):
            try:
                r = ouvrir(urllib.request.Request(url + chemin, corps, {"Cookie": cookie, **h}), timeout=5)
            except urllib.error.HTTPError as e:
                r = e
            return r.status, r.read().decode(), r.headers
        # sans code : la porte, et rien d'autre
        assert aller("/")[0] == 200 and "Couper" not in aller("/")[1] and "Ton code" in aller("/")[1]
        assert [aller(c)[0] for c in ("/ciel", "/chercher?q=silences", "/fait?id=F1", "/savoir.js", "/../app/chercher.py", "/codes.json")] == [401] * 6
        assert aller("/entrer", b"code=faux")[0] == 403 and aller("/entrer", b"x" * 1001)[0] == 413
        st, _, h = aller("/entrer", ("code=" + code.upper()).encode(), Host="base.example")
        assert st == 303 and all(x in h["Set-Cookie"] for x in ("HttpOnly", "Secure", "SameSite=Strict"))
        c = h["Set-Cookie"].split(";")[0]
        assert json.loads(aller("/chercher?q=silences", cookie=c)[1])["ids"] == ["F1"] and "secret de travail" not in aller("/fait?id=F1", cookie=c)[1]
        assert json.loads(aller("/ciel", cookie=c)[1])["etoiles"][0][6:] == [1, 2, 0] and json.loads(aller("/chercher?theme=video-montage&sous=1", cookie=c)[1])["total"] == 0
        assert "constellation" in aller("/", cookie=c)[1].lower() and "frame-ancestors 'none'" in aller("/", cookie=c)[2]["Content-Security-Policy"]
        assert "onclick=" not in aller("/", cookie=c)[1] and aller("/codes.json", cookie=c)[0] == 404
        # cookie trafiqué, périmé, ou code retiré : dehors
        h_, fin, sg = c.removeprefix("entree=").split(".")
        assert aller("/ciel", cookie=f"entree={h_}.{int(fin) + 9}.{sg}")[0] == 401 and aller("/ciel", cookie="entree=é.1.2".encode().decode("latin-1"))[0] == 401
        vieux = int(time.time()) - 1
        assert a.qui(f"{h_}.{vieux}.{a.signer('Léa', vieux, a.empreinte(code))}") is None
        assert 429 in [aller("/ciel", cookie=c)[0] for _ in range(61)]
        a.retirer("Léa")
        assert aller("/ciel", cookie=c)[0] == 401
        s.shutdown()
        # mode maison : réseau local seulement, par une adresse locale
        ici_ = "192." + "168.1.5"
        assert de_la_maison(ici_, ici_) and not de_la_maison("8.8.8.8", ici_) and not de_la_maison(ici_, "8.8.8.8") and not de_la_maison("127.0.0.1", "base.example")
        m = Serveur(("127.0.0.1", 0), fabrique(d, maison=True))
        threading.Thread(target=m.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{m.server_port}"
        code = a.inviter("Léa")
        assert aller("/")[0] == 200 and aller("/", Host="base.example")[0] == 403 and aller("/entrer", b"code=x", Host="base.example")[0] == 403
        assert "Secure" not in aller("/entrer", ("code=" + code).encode(), Host=ici_ + ":8790")[2]["Set-Cookie"]
        m.shutdown()
    print("test ok")


if __name__ == "__main__":
    quoi, *reste = sys.argv[1:] or ["lancer"]
    ici = RACINE / "donnees_site"
    if quoi == "test":
        test()
    elif quoi == "preparer":
        preparer(Path(reste[0]), Path(reste[1]))
    elif quoi == "inviter":
        print(f"Code de {reste[0]}, à lui envoyer (il ne sera plus montré) : {Acces(ici).inviter(reste[0])}")
    elif quoi == "retirer":
        print("Accès fermé." if Acces(ici).retirer(reste[0]) else "Personne à ce nom.")
    elif quoi == "liste":
        venues = {}
        if Acces(ici).venues.exists():
            for l in Acces(ici).venues.read_text(encoding="utf-8").splitlines():
                venues[json.loads(l)["nom"]] = json.loads(l)["date"]
        for n in lire_json(Acces(ici).codes, {}):
            print(n, "· dernière entrée :", venues.get(n, "jamais"))
    elif quoi in ("lancer", "maison"):
        port = int(reste[0]) if reste else PORT
        print(f"Site ouvert sur http://127.0.0.1:{port}" + (" et pour les ordinateurs de la maison" if quoi == "maison" else ""))
        Serveur(("0.0.0.0" if quoi == "maison" else "127.0.0.1", port), fabrique(ici, quoi == "maison")).serve_forever()
    else:
        raise SystemExit(__doc__)
