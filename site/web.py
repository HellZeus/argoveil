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
from html import escape
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / "app"))
import chercher as R  # noqa: E402
import categories as A  # noqa: E402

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
        self.verrou_venues = threading.Lock()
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
        with self.verrou_venues:  # un seul écrivain à la fois, et le fichier ne grossit pas sans fin
            vieilles = self.venues.read_text(encoding="utf-8").splitlines() if self.venues.exists() else []
            vieilles.append(json.dumps({"nom": nom, "date": time.strftime("%Y-%m-%d %H:%M")}, ensure_ascii=False))
            ecrire(self.venues, "\n".join(vieilles[-5000:]) + "\n")
        return f"{nom.encode().hex()}.{fin}.{self.signer(nom, fin, e)}"

    def empreinte_active(self, nom):
        return lire_json(self.codes, {}).get(nom)

    def qui(self, jeton):
        try:
            h, fin, signe = jeton.split(".")
            nom = bytes.fromhex(h).decode()
            e = self.empreinte_active(nom)
            return nom if e and int(fin) > time.time() and hmac.compare_digest(signe.encode(), self.signer(nom, int(fin), e).encode()) else None
        except (ValueError, UnicodeError):
            return None


class AccesProfils(Acces):
    def __init__(self, profils):
        super().__init__(profils.dossier / "profils_site")
        self.profils = profils

    def empreinte_active(self, nom):
        return self.profils.empreinte_active(nom)

    def entrer(self, code):
        nom = self.profils.qui(code.strip())
        e = self.empreinte_active(nom)
        if e:
            fin = int(time.time()) + DUREE
            return f"{nom.encode().hex()}.{fin}.{self.signer(nom, fin, e)}"
        return None


class Base:
    """La base en mémoire, relue seulement quand le fichier change."""

    def __init__(self, fichier):
        self.fichier, self.vu, self.faits, self.places, self.verrou = fichier, None, [], {}, threading.Lock()

    def lire(self):
        with self.verrou:
            base = self.fichier.parent
            fichiers = (self.fichier, base / "ciel_places.json", base / A.FICHIER)
            vu = [p.stat().st_mtime_ns if p.exists() else None for p in fichiers]
            if vu != self.vu:
                self.faits = R.avec_categories(R.lire(self.fichier), base)
                p = R.places(base)
                ids = {f.get("id") for f in self.faits if not f.get("remplace_par")}
                self.places = p if ids.issuperset(p.get("etoiles", {})) else {}
                self.vu = vu
            return self.faits, self.places


def pages(avec_profils=False):
    """Les deux pages, tirées de celle du logiciel : un seul dessin à entretenir."""
    s = (RACINE / "app" / "page.html").read_text(encoding="utf-8")
    style = re.search(r"<style>.*?</style>", s, re.S).group()
    savoir = re.search(r'<div data-page="savoir" class="cache">(.*?)<div data-page="monia"', s, re.S).group(1).rsplit("</div>", 1)[0]
    savoir = savoir.replace("<h1>Savoir</h1>", "<h1>Notre base de connaissances</h1>").replace("dans ma base", "dans la base").replace("de ma base", "de la base").replace("de ta base", "de la base")
    fichier_logo = RACINE / "app" / "logo.png"
    logo = base64.b64encode(fichier_logo.read_bytes()).decode() if fichier_logo.is_file() else ""
    image = f'<img src="data:image/png;base64,{logo}" alt="">' if logo else ""
    haut = f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Argoveil</title>{style}</head><body><div id="appli"><header><p class="marque">{image}Argoveil</p>'
    site = haut + f'<form method="post" action="/sortir"><button class="second">Sortir</button></form></header><main><div>{savoir}</div></main></div><script src="/savoir.js"></script><script src="/site.js"></script></body></html>'
    porte = haut + """</header><main><div><h1>Bienvenue</h1><section class="carte hl"><h2>Entrer</h2><p>Cette base est ouverte aux personnes invitées. Colle le code que tu as reçu.</p>%ERREUR%
      <form method="post" action="/entrer"><label for="code">Ton code</label><input id="code" name="code" type="password" maxlength="60" autocomplete="current-password" required autofocus>
      <div class="actions"><button>Entrer</button></div></form></section></div></main></div></body></html>"""
    if avec_profils:
        site = haut + """<form method="post" action="/sortir"><button class="second">Sortir</button></form>
        </header><main><div style="width:100%;min-width:0;overflow-wrap:anywhere">%PROFIL%</div></main></div></body></html>"""
        porte = porte.replace("Cette base est ouverte aux personnes invitées.", "Les profils sont à l’essai sur cet ordinateur.")
    return site.encode(), porte


def contenu_profil(p, message, but, minimum, raisons, limite):
    alerte = f'<p class="erreur" role="alert">{escape(message)}</p>' if message else ""
    pseudo = escape(p["pseudo"] or "")
    profil = f"""<section class="carte"><h2>Mon profil</h2>
      <p>Ton numéro est <strong>{p["numero"]}</strong>. Ton statut est <strong>{p["statut"]}</strong>.</p>
      <form method="post" action="/pseudo"><label for="pseudo">Ton pseudo</label>
        <input type="text" id="pseudo" name="pseudo" value="{pseudo}" minlength="3" maxlength="24" required>
        <div class="actions"><button>Enregistrer le pseudo</button></div>
      </form></section>"""
    titre = "<h1>Ce que j’ai envoyé</h1>" + alerte
    if not pseudo:
        return titre + profil + "<p>Choisis un pseudo pour commencer.</p>"
    lignes = []
    for e in p["envois"]:
        etat = e["etat"]
        if etat == "valide":
            statut = "Accepté"
        elif etat in raisons:
            statut = "Refusé — " + raisons[etat]
        else:
            statut = f"En attente — {e['confirmations']} confirmation(s), {minimum} au minimum."
        lignes.append(f'<li><p>{escape(e["texte"])}</p><p><strong>{escape(statut)}</strong></p></li>')
    historique = "<ul>" + "".join(lignes) + "</ul>" if lignes else "<p>Tu n’as encore rien envoyé.</p>"
    return titre + f"""<section class="carte"><h2>Notre but commun</h2>
      <p>{p["total"]} information(s) acceptée(s). Notre but est d’en accepter {but}.</p></section>
      <section class="carte"><h2>Mes envois</h2>{historique}</section>
      <section class="carte"><h2>Envoyer une information</h2>
        <p>Essai sur cet ordinateur. Tu peux envoyer jusqu’à {limite} informations par jour.</p>
        <form method="post" action="/envoyer"><label for="texte">Information à vérifier</label>
          <textarea id="texte" name="texte" rows="4" minlength="10" maxlength="2000" required></textarea>
          <div class="actions"><button>Envoyer</button></div>
        </form></section>{profil}
      <section class="carte"><h2>Supprimer mon profil</h2>
        <p>Tes informations acceptées restent, sans lien avec ton profil. Tes autres envois sont retirés.</p>
        <form method="post" action="/supprimer">
          <label><input type="checkbox" name="confirme" value="oui" required> Je veux supprimer mon profil</label>
          <div class="actions"><button class="second">Supprimer mon profil</button></div>
        </form></section>"""


SITE_JS = r"""document.querySelector('#rStatut option[value=perdu]').remove();
chargerCiel(); chercher();
/* Base commune : chaque personne invitée peut dire si un fait en attente est juste, après avoir ouvert sa preuve. */
let mesAvis = new Set();
fetch('/mes_avis', {cache: 'no-store'}).then(r => r.ok ? r.json() : []).then(l => { mesAvis = new Set(l); boutonsAvis(); });
function boutonsAvis() {
  document.querySelectorAll('article.fait[data-id^="C"]:not([data-avis])').forEach(a => {
    if (!a.querySelector('.badge.en_attente')) return;
    a.dataset.avis = '1';
    const b = document.createElement('div');
    b.className = 'avisSite';
    b.innerHTML = mesAvis.has(a.dataset.id) ? '<p class="detail">Ton avis est noté. Merci !</p>' :
      '<p class="detail">Tu peux aider : ouvre la preuve, puis dis si le fait est juste.</p><div class="actions"><button data-sens="pour">C’est juste</button><button class="second" data-sens="contre">C’est faux</button></div><p class="detail" role="status"></p>';
    a.append(b);
  });
}
new MutationObserver(boutonsAvis).observe(document.body, {childList: true, subtree: true});
document.addEventListener('click', async e => {
  const b = e.target.closest('.avisSite [data-sens]');
  if (!b) return;
  const a = b.closest('article'), etat = a.querySelector('.avisSite [role=status]');
  b.parentNode.querySelectorAll('button').forEach(x => { x.disabled = true; });
  const r = await fetch('/avis', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: a.dataset.id, sens: b.dataset.sens})}).catch(() => null);
  if (r && r.ok) { mesAvis.add(a.dataset.id); a.querySelector('.avisSite').innerHTML = '<p class="detail" role="status">Ton avis est noté. Merci ! Le fait change d’état dans l’heure.</p>'; }
  else { etat.textContent = 'Ton avis n’est pas parti. Réessaie dans un moment.'; b.parentNode.querySelectorAll('button').forEach(x => { x.disabled = false; }); }
});
"""
VOTES = "votes.jsonl"  # avis des personnes invitées, relus chaque heure par le chef (chef.py … votes)
ID_COMMUNE = re.compile(r"C[0-9]{1,9}")


def de_la_maison(adresse, hote):
    """Vrai si la personne est sur le réseau local ET a tapé une adresse locale (un tunnel ou un nom de site sont refusés)."""
    try:
        return all(ipaddress.ip_address(a).is_private and not ipaddress.ip_address(a).is_unspecified for a in (adresse, hote))
    except ValueError:
        return False


def fabrique(dossier, maison=False, profils=None):
    if profils is not None:
        from profils import BUT_COMMUN, CONFIRMATIONS, ENVOIS_PAR_JOUR, REFUS
    acces = AccesProfils(profils) if profils is not None else Acces(dossier)
    base = Base(dossier / "faits.jsonl")
    site, porte = pages(profils is not None)
    savoir_js = (RACINE / "app" / "savoir.js").read_bytes()
    demandes, verrou = defaultdict(deque), threading.Lock()
    nom_cookie = "entree_profils" if profils is not None else "entree"

    def trop(nom):
        """60 recherches par minute et par personne : le serveur reste libre pour les autres."""
        with verrou:
            d, t = demandes[nom], time.time()
            while d and d[0] < t - 60:
                d.popleft()
            d.append(t)
            return len(d) > 60

    echecs = {}  # adresse (ou préfixe /64 en IPv6) -> instants des codes faux

    def essais_epuises(ip, noter=False):
        """10 codes faux par minute et par adresse, sans bloquer de place ; mémoire bornée."""
        with verrou:
            t = time.time()
            if len(echecs) > 5000:
                for k in [k for k, d in echecs.items() if not d or d[-1] < t - 60]:
                    del echecs[k]
                if len(echecs) > 5000:
                    echecs.clear()  # shortcut: tout oublier si 5000 adresses actives, rare
            d = echecs.setdefault(ip, deque())
            while d and d[0] < t - 60:
                d.popleft()
            if noter:
                d.append(t)
            return len(d) >= 10

    class Page(BaseHTTPRequestHandler):
        def parse_request(self):
            if not super().parse_request():
                return False
            if maison and not de_la_maison(self.client_address[0], (self.headers.get("Host") or "").split(":")[0]):
                self.close_connection = True
                self.envoyer(b"", "text/plain", 403)
                return False
            if profils is not None:
                hote = f"127.0.0.1:{self.server.server_port}"
                if (self.server.server_address[0] != "127.0.0.1" or self.client_address[0] != "127.0.0.1"
                        or self.headers.get_all("Host") != [hote]
                        or self.command == "POST" and self.headers.get_all("Origin") != [f"http://{hote}"]):
                    self.close_connection = True
                    self.envoyer("Ouvre la page Argoveil sur cet ordinateur.".encode(), "text/plain; charset=utf-8", 403)
                    return False
            return True

        timeout = 10  # une connexion qui traîne est coupée
        server_version, sys_version = "Argoveil", ""

        def envoyer(self, corps, type_="application/json; charset=utf-8", code=200, **entetes):
            self.send_response(code)
            protection = {**PROTECTION, "Referrer-Policy": "same-origin"} if profils is not None else PROTECTION
            for k, v in {**protection, "Content-Type": type_, "Content-Length": str(len(corps)), **entetes}.items():
                self.send_header(k.replace("_", "-"), v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(corps)

        def adresse(self):
            """Derrière Caddy (connexion locale), la vraie adresse est le dernier X-Forwarded-For ; IPv6 compté par /64."""
            a = self.client_address[0]
            if a in ("127.0.0.1", "::1") and self.headers.get("X-Forwarded-For"):
                a = self.headers.get("X-Forwarded-For").split(",")[-1].strip()
            try:
                ip = ipaddress.ip_address(a)
            except ValueError:
                return a[:64]
            return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)

        def json(self, x):
            self.envoyer(json.dumps(x, ensure_ascii=False).encode())

        def aller(self, cookie=None):
            self.envoyer(b"", "text/plain", 303, Location="/", **({"Set_Cookie": cookie} if cookie is not None else {}))

        def cookie(self, valeur, duree):
            # le cookie ne voyage jamais en clair ; seule exception, l'essai sur cet ordinateur
            sur = "" if maison or (self.headers.get("Host") or "").split(":")[0] in ("127.0.0.1", "localhost") else "; Secure"
            return f"{nom_cookie}={valeur}; Path=/; Max-Age={duree}; HttpOnly; SameSite=Strict{sur}"

        def nom(self):
            try:
                c = SimpleCookie(self.headers.get("Cookie") or "").get(nom_cookie)
            except Exception:  # noqa: BLE001 — cookie illisible : personne
                return None
            return acces.qui(c.value) if c else None

        def afficher_profil(self, nom, message="", code=200):
            p = profils.lire_profil(nom)
            if not p:
                return self.aller(self.cookie("", 0))
            contenu = contenu_profil(p, message, BUT_COMMUN, CONFIRMATIONS, REFUS, ENVOIS_PAR_JOUR)
            return self.envoyer(site.replace(b"%PROFIL%", contenu.encode()), "text/html; charset=utf-8", code)

        def do_GET(self):
            nom = self.nom()
            if profils is not None:
                if self.path != "/":
                    return self.envoyer(b"{}", code=404 if nom else 401)
                if nom:
                    return self.afficher_profil(nom)
            u = urlparse(self.path)
            if not nom:
                return self.envoyer(porte.replace("%ERREUR%", "").encode(), "text/html; charset=utf-8") if u.path == "/" else self.envoyer(b"{}", code=401)
            q = {k: v[0][:300] for k, v in parse_qs(u.query).items()}
            if u.path == "/":
                return self.envoyer(site, "text/html; charset=utf-8")
            if u.path == "/mes_avis":
                if trop(nom):
                    return self.envoyer(b"{}", code=429)
                try:
                    lignes = (dossier / VOTES).read_text(encoding="utf-8").splitlines()
                except OSError:
                    lignes = []
                return self.json([v["id"] for v in map(json.loads, filter(None, lignes)) if v.get("nom") == nom])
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
            if not 0 <= n <= (26000 if profils is not None else 1000):
                self.close_connection = True
                return self.envoyer("L’envoi est trop long.".encode(), "text/plain; charset=utf-8", 413)
            corps = self.rfile.read(n).decode("utf-8", "replace")
            if self.path == "/sortir":
                return self.aller(self.cookie("", 0))
            if profils is not None:
                if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                    return self.envoyer("Formulaire illisible.".encode(), "text/plain; charset=utf-8", 415)
                try:
                    champs = parse_qs(corps, max_num_fields=4)
                except ValueError:
                    return self.envoyer("Formulaire illisible.".encode(), "text/plain; charset=utf-8", 400)
                if self.path in ("/pseudo", "/envoyer", "/supprimer"):
                    nom = self.nom()
                    if not nom:
                        return self.aller(self.cookie("", 0))
                    try:
                        if self.path == "/pseudo":
                            profils.renommer(nom, champs.get("pseudo", [""])[0])
                        elif self.path == "/envoyer":
                            profils.envoyer(nom, champs.get("texte", [""])[0])
                        else:
                            if champs.get("confirme") != ["oui"]:
                                raise ValueError("Coche la case pour confirmer la suppression.")
                            profils.supprimer(nom)
                            return self.aller(self.cookie("", 0))
                    except ValueError as e:
                        return self.afficher_profil(nom, str(e), 400)
                    return self.aller()
            elif self.path == "/avis":
                return self.avis(corps)
            else:
                champs = parse_qs(corps)
            if self.path != "/entrer":
                return self.envoyer(b"{}", code=404)
            ip = self.adresse()
            if essais_epuises(ip):
                return self.envoyer("Trop d’essais. Réessaie dans une minute.".encode(), "text/plain; charset=utf-8", 429)
            jeton = acces.entrer(champs.get("code", [""])[0])
            if jeton:
                return self.aller(self.cookie(jeton, DUREE))
            essais_epuises(ip, noter=True)
            self.envoyer(porte.replace("%ERREUR%", '<p class="erreur" role="alert">Ce code ne marche pas. Vérifie-le, ou demande-en un nouveau.</p>').encode(), "text/html; charset=utf-8", 403)

        def avis(self, corps):
            """« C'est juste » ou « C'est faux » sur un fait en attente : noté dans votes.jsonl, compté par le chef."""
            nom = self.nom()
            if not nom:
                return self.envoyer(b"{}", code=401)
            if trop(nom):
                return self.envoyer(b"{}", code=429)
            if self.headers.get_content_type() != "application/json":
                return self.envoyer(b"{}", code=415)
            try:
                d = json.loads(corps)
                i, sens = d["id"], d["sens"]
                if not (isinstance(i, str) and ID_COMMUNE.fullmatch(i) and sens in ("pour", "contre")):
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                return self.envoyer(b"{}", code=400)
            faits, _ = base.lire()
            if not any(f.get("id") == i and f.get("statut") == "en_attente" for f in faits):
                return self.envoyer(b"{}", code=404)
            with verrou:
                try:
                    anciens = (dossier / VOTES).read_text(encoding="utf-8").splitlines()
                except OSError:
                    anciens = []
                for l in reversed(anciens):  # même avis que le dernier de cette personne sur ce fait : rien à réécrire
                    try:
                        v = json.loads(l)
                    except ValueError:
                        continue
                    if v.get("nom") == nom and v.get("id") == i:
                        if v.get("sens") == sens:
                            return self.json({"ok": True})
                        break
                with open(dossier / VOTES, "a", encoding="utf-8", newline="\n") as s:
                    s.write(json.dumps({"nom": nom, "id": i, "sens": sens, "quand": int(time.time())}, ensure_ascii=False) + "\n")
            return self.json({"ok": True})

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
    """Garde les champs publics et écarte les documents privés avant toute copie."""
    res = [{k: f[k] for k in PUBLIC if k in f} for f in faits if not f.get("remplace_par") and not R.prive(f)]
    return [f for f in res if not fouiller(json.dumps(f, ensure_ascii=False).replace("\\\\", "\\"), mots)]


def categories_publiques(classement, bons):
    return {f["id"]: classement[f["id"]] for f in bons if f.get("id") in classement}


def places_publiques(p, bons, fouiller, mots):
    """Le placement sans les faits écartés ni les noms qui viennent d'eux."""
    ids = {f.get("id") for f in bons}
    if not A.places_valides(p):
        return {}
    themes = []
    for t in p["themes"]:
        sous = []
        for i, s in enumerate(t["sous"], 1):
            nom = s.get("nom") or f"Groupe {i}"
            if not ids.issuperset(s.get("exemples", [])) or fouiller(nom, mots):
                nom = f"Groupe {i}"
            sous.append({"nom": nom})
        themes.append({**{k: t[k] for k in ("nom", "x", "y", "r", "c")}, "sous": sous})
    return {"par_categories": True, "themes": themes, "etoiles": {i: e for i, e in p["etoiles"].items() if i in ids},
            "liens": [l for l in p.get("liens", []) if ids.issuperset(l)]}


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
    for nom in ("app/chercher.py", "app/page.html", "app/savoir.js", "cycle/categories.py", "outils/fouille.py", "site/web.py", "site/README.md", "site/argoveil-site.service", "site/LANCER_SITE.cmd"):
        (dossier / nom).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RACINE / nom, dossier / nom)
    base_publique = dossier / "donnees_site"
    base_locale = Path(faits).parent
    ecrire(base_publique / "faits.jsonl", "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in bons))
    ecrire(base_publique / A.FICHIER, json.dumps(categories_publiques(A.lire(base_locale), bons)))
    ecrire(base_publique / "ciel_places.json", json.dumps(places_publiques(R.places(base_locale), bons, fouille.fouiller, mots), ensure_ascii=False))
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
        prive = {**faits[0], "id": "D1", "texte": "Passage confidentiel", "source": {"document_prive": True, "nom": "Carnet.md"}}
        bons = publics([*faits, prive], fouille.fouiller, ["jean"])
        assert [f["id"] for f in bons] == ["F1"] and "note" not in bons[0]
        ecrire(d / "faits.jsonl", "".join(json.dumps(f) + "\n" for f in [*bons, prive, {**prive, "id": "D2", "remplace_par": "F1"}]))
        classement = {"F1": "video-photo", "F2": "informatique", "D1": "cuisine"}
        public = categories_publiques(classement, bons)
        assert public == {"F1": "video-photo"}
        ecrire(d / A.FICHIER, json.dumps(public))
        p = {"par_categories": True, "themes": [{"nom": "video-photo", "x": 0, "y": 0, "r": 9, "c": 0, "sous": [{"nom": "Coupe", "exemples": ["F1"]}, {"nom": "Truc de Jean"}]}], "etoiles": {"F1": [1, 2, 0, 0]}, "liens": [["F1", "F2"]]}
        assert list(places_publiques({**p, "etoiles": {**p["etoiles"], "F2": [3, 4, 0, 0]}}, bons, fouille.fouiller, ["jean"])["etoiles"]) == ["F1"]
        assert not places_publiques({**p, "par_categories": False}, bons, fouille.fouiller, ["jean"])
        p = places_publiques(p, bons, fouille.fouiller, ["jean"])
        assert p["themes"][0]["sous"] == [{"nom": "Coupe"}, {"nom": "Groupe 2"}] and list(p["etoiles"]) == ["F1"] and not p["liens"]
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
        assert json.loads(aller("/fait?id=D1", cookie=c)[1])["total"] == 0
        assert "Passage confidentiel" not in aller("/fait?id=F1", cookie=c)[1]
        ciel = json.loads(aller("/ciel", cookie=c)[1])
        assert [e[0] for e in ciel["etoiles"]] == ["F1"] and ciel["etoiles"][0][6:] == [1, 2, 0]
        assert [t["libelle"] for t in ciel["themes"]] == ["Vidéo et photo"]
        assert json.loads(aller("/chercher?categorie=video-photo&sous=0", cookie=c)[1])["total"] == 1
        assert json.loads(aller("/chercher?categorie=video-photo&sous=1", cookie=c)[1])["total"] == 0
        assert json.loads(aller("/chercher?categorie=cuisine", cookie=c)[1])["total"] == 0
        assert aller("/categories.json", cookie=c)[0] == 404
        assert "constellation" in aller("/", cookie=c)[1].lower() and "frame-ancestors 'none'" in aller("/", cookie=c)[2]["Content-Security-Policy"]
        assert "onclick=" not in aller("/", cookie=c)[1] and aller("/codes.json", cookie=c)[0] == 404
        # avis à la main sur un fait en attente de la base commune
        ecrire(d / "faits.jsonl", (d / "faits.jsonl").read_text(encoding="utf-8") + json.dumps({"id": "C1", "sujet": "x", "texte": "En attente.", "statut": "en_attente"}) + "\n")
        js, envoi = {"Content-Type": "application/json"}, lambda x: json.dumps(x).encode()  # noqa: E731
        assert aller("/avis", envoi({"id": "C1", "sens": "pour"}), cookie=c, **js)[0] == 200 and aller("/avis", envoi({"id": "C1", "sens": "pour"}), **js)[0] == 401
        assert [aller("/avis", envoi(x), cookie=c, **js)[0] for x in ({"id": "F1", "sens": "pour"}, {"id": "C1", "sens": "oui"}, {"id": "C9", "sens": "pour"})] == [400, 400, 404]
        assert json.loads(aller("/mes_avis", cookie=c)[1]) == ["C1"] and json.loads((d / VOTES).read_text(encoding="utf-8"))["sens"] == "pour"
        # même avis renvoyé : une seule ligne ; avis changé : une seconde
        assert aller("/avis", envoi({"id": "C1", "sens": "pour"}), cookie=c, **js)[0] == 200 and len((d / VOTES).read_text(encoding="utf-8").splitlines()) == 1
        assert aller("/avis", envoi({"id": "C1", "sens": "contre"}), cookie=c, **js)[0] == 200 and len((d / VOTES).read_text(encoding="utf-8").splitlines()) == 2
        # cookie trafiqué, périmé, ou code retiré : dehors
        h_, fin, sg = c.removeprefix("entree=").split(".")
        assert aller("/ciel", cookie=f"entree={h_}.{int(fin) + 9}.{sg}")[0] == 401 and aller("/ciel", cookie="entree=é.1.2".encode().decode("latin-1"))[0] == 401
        vieux = int(time.time()) - 1
        assert a.qui(f"{h_}.{vieux}.{a.signer('Léa', vieux, a.empreinte(code))}") is None
        assert 429 in [aller("/ciel", cookie=c)[0] for _ in range(61)]
        assert aller("/mes_avis", cookie=c)[0] == 429
        # essais de code : 10 faux par minute et par adresse (dernier X-Forwarded-For, IPv6 par /64), les autres adresses passent
        assert [aller("/entrer", b"code=x", **{"X-Forwarded-For": "1.1.1.1, 9.9.9.9"})[0] for _ in range(11)] == [403] * 10 + [429]
        assert aller("/entrer", b"code=x", **{"X-Forwarded-For": "9.9.9.8"})[0] == 403
        assert [aller("/entrer", b"code=x", **{"X-Forwarded-For": f"2001:db8:1:2::{i}"})[0] for i in range(1, 12)] == [403] * 10 + [429]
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
        m.server_close()

        p = ouvrir_profils(d / "essai")
        profils = Serveur(("127.0.0.1", 0), fabrique(p.dossier, profils=p))
        threading.Thread(target=profils.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{profils.server_port}"
        formulaire = {"Origin": url, "Content-Type": "application/x-www-form-urlencoded"}

        def connecter(code):
            st, _, h = aller("/entrer", ("code=" + code).encode(), **formulaire)
            assert st == 303 and "entree_profils=" in h["Set-Cookie"]
            return h["Set-Cookie"].split(";")[0]

        try:
            code = p.inviter()
            assert aller("/", Host="un-autre-site.example")[0] == 403
            assert aller("/entrer", b"code=x")[0] == 403
            assert aller("/entrer", b"code=x", Origin="http://127.0.0.1:99")[0] == 403
            assert aller("/envoyer", b"texte=Contenu+hors+session", **formulaire)[0] == 303
            a, b = connecter(code), connecter(p.inviter())
            assert aller("/pseudo", b"pseudo=Nuage", a, **formulaire)[0] == 303
            assert aller("/pseudo", b"pseudo=Tulipe", b, **formulaire)[0] == 303
            assert aller("/envoyer", b"texte=Une+information+en+%3Ctest%3E.", a, **formulaire)[0] == 303
            page = aller("/", cookie=a)[1]
            assert "Ce que j’ai envoyé" in page and "Notre but commun" in page and "En attente" in page
            assert "&lt;test&gt;" in page and "<test>" not in page and code not in page
            assert "information en" not in aller("/", cookie=b)[1] and aller("/chercher", cookie=a)[0] == 404
            p.db.execute("UPDATE taches SET etat='sans_preuve'")
            assert "Refusé" in aller("/", cookie=a)[1] and "aucune preuve" in aller("/", cookie=a)[1]
            p.db.execute("UPDATE taches SET etat='valide', resultat=fait")
            assert "Accepté" in aller("/", cookie=a)[1]
            assert aller("/supprimer", b"", a, **formulaire)[0] == 400
            assert aller("/supprimer", b"confirme=oui", a, **formulaire)[0] == 303
            assert "Ton code" in aller("/", cookie=a)[1] and p.qui(code) is None
        finally:
            profils.shutdown()
            profils.server_close()
            p.db.close()
    print("test ok")


def ouvrir_profils(dossier):
    sys.path.insert(0, str(RACINE / "chef"))
    from profils import Profils
    return Profils(dossier)


if __name__ == "__main__":
    quoi, *reste = sys.argv[1:] or ["lancer"]
    ici = RACINE / "donnees_site"
    if quoi == "profils" and len(reste) == 1:
        dossier = Path(reste[0])
        p = ouvrir_profils(dossier)
        try:
            print(f"Profils à l’essai sur http://127.0.0.1:{PORT}")
            with Serveur(("127.0.0.1", PORT), fabrique(dossier, profils=p)) as s:
                s.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            p.db.close()
    elif quoi == "test":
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
