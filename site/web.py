"""Site en lecture seule : la constellation et la recherche, pour des personnes invitées. Python seul, rien à installer.

  python -I web.py preparer FAITS.jsonl DOSSIER   fabrique le dossier à copier sur le serveur (sans note privée ni mot de l'auteur)
  python -I web.py inviter PRENOM                 crée un code, montré une seule fois
  python -I web.py retirer PRENOM                 ferme l'accès tout de suite
  python -I web.py liste                          qui est invité, et sa dernière venue
  python -I web.py lancer [PORT]                  ouvre le site sur cet ordinateur seulement (127.0.0.1)
  python -I web.py maison [PORT]                  pareil, et les ordinateurs de la maison peuvent y venir
  python -I web.py test

Avec « lancer », il n'écoute jamais le réseau : c'est le tunnel ou le serveur HTTPS devant lui qui le montre (voir README.md).

Sur un serveur loué, le site tourne sous son propre compte : SITE_ETAT = dossier de ses secrets (codes, clé de signature, votes), SITE_SORTIE = dossier où
il dépose son lot d'avis (votes.jsonl, avec l'accusé de réception votes_recus.json écrit par le chef dans donnees_site) pour le chef. Il ne lit les faits que dans donnees_site (écrit par le chef) et n'écrit nulle part ailleurs. Sans ces variables, tout est dans donnees_site."""
import base64
import hashlib
import hmac
import ipaddress
import itertools
import json
import os
import re
import secrets
import shutil
import socket
import sqlite3
import sys
import tempfile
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
DUREE_CONNEXION_S = 30    # durée totale d'une connexion : un client qui envoie un octet de temps en temps ne garde pas sa place
FILS_MAX = 64             # connexions traitées en même temps ; au-delà, la connexion est refermée
DEMANDES_PAR_MINUTE = 1500  # recherches et avis de toutes les personnes ensemble
DUREE = 30 * 86400  # une connexion dure 30 jours
LETTRES = "abcdefghjkmnpqrstuvwxyz23456789"  # sans i, l, o, 0, 1 : faciles à confondre
PUBLIC = ("id", "theme", "sujet", "texte", "type", "statut", "preuve", "source", "date", "verifie_le", "version", "projet")  # le reste ne sort jamais
PROTECTION = {"Content-Security-Policy": "default-src 'none'; img-src data:; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
              "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex, nofollow", "Cache-Control": "no-store"}


def lire_json(p, defaut):
    """Un fichier absent vaut « defaut » ; un fichier abîmé arrête tout, plutôt que d'effacer les invités à la prochaine écriture."""
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else defaut


def ecrire(p, texte, secret=False):
    """Écriture d'un bloc (fichier temporaire puis remplacement). secret : lisible par ce compte seul (600) dès sa création,
    jamais un instant ouvert aux autres comptes du serveur ; sinon 644 (lu par le chef ou un autre service)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.name + ".", suffix=".tmp")  # créé en 600
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as s:
            s.write(texte)
        if not secret:
            os.chmod(tmp, 0o644)
        os.replace(tmp, p)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class Acces:
    """Un code par personne. Seule son empreinte est gardée : le fichier volé ne donne aucun code."""

    def __init__(self, dossier):
        self.codes, self.secret, self.venues = dossier / "codes.json", dossier / "secret.txt", dossier / "venues.jsonl"
        self.verrou_venues = threading.Lock()
        if not self.secret.exists():
            ecrire(self.secret, secrets.token_hex(32), secret=True)
        for f in (self.secret, self.codes, self.venues):  # fichiers d'avant : refermés aux autres comptes
            if f.exists():
                os.chmod(f, 0o600)

    @staticmethod
    def empreinte(code):
        # 20 lettres au hasard (environ 99 bits) : impossible à deviner, une empreinte simple suffit
        return hashlib.sha256(re.sub(r"[^a-z0-9]", "", code.lower()).encode()).hexdigest()

    def inviter(self, nom):
        code = "-".join("".join(secrets.choice(LETTRES) for _ in range(5)) for _ in range(4))
        ecrire(self.codes, json.dumps({**lire_json(self.codes, {}), nom: self.empreinte(code)}, ensure_ascii=False, indent=1), secret=True)
        return code

    def retirer(self, nom):
        c = lire_json(self.codes, {})
        la = c.pop(nom, None)
        ecrire(self.codes, json.dumps(c, ensure_ascii=False, indent=1), secret=True)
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
            ecrire(self.venues, "\n".join(vieilles[-5000:]) + "\n", secret=True)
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


def compte(dossier):
    """Les chiffres de la minute (chef/compte.py) ; vide s'ils manquent ou datent : la page garde alors ceux de l'heure."""
    f = Path(dossier) / COMPTE
    try:
        return json.loads(f.read_text(encoding="utf-8")) if time.time() - f.stat().st_mtime < 600 else {}
    except (OSError, ValueError):
        return {}


def script_ciel():
    """savoir.js précédé des textes et de t(), pris dans la page du logiciel (il ne marche pas sans eux)."""
    textes = re.search(r"^const TEXTES = .*?(?=^</script>)", (RACINE / "app" / "page.html").read_text(encoding="utf-8"), re.S | re.M).group()
    return (textes + (RACINE / "app" / "savoir.js").read_text(encoding="utf-8")).encode()


def pages(avec_profils=False):
    """Les deux pages, tirées de celle du logiciel : un seul dessin à entretenir."""
    s = (RACINE / "app" / "page.html").read_text(encoding="utf-8")
    style = re.search(r"<style>.*?</style>", s, re.S).group()
    savoir = re.search(r'<div data-page="savoir" class="cache">(.*?)<div data-page="idees"', s, re.S).group(1).rsplit("</div>", 1)[0]
    savoir = (
        re.sub(r"<h1[^>]*>Le ciel du savoir</h1>", "<h1>Notre base de connaissances</h1>", savoir)
        .replace("dans ma base", "dans la base")
        .replace("de ma base", "de la base")
        .replace("de ta base", "de la base")
    )
    fichier_logo = RACINE / "app" / "logo.png"
    logo = base64.b64encode(fichier_logo.read_bytes()).decode() if fichier_logo.is_file() else ""
    image = f'<img src="data:image/png;base64,{logo}" alt="">' if logo else ""
    haut = f'<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Argoveil</title>{style}</head><body><div id="appli"><header><p class="marque">{image}Argoveil</p>'
    site = haut + f'<form method="post" action="/sortir"><button class="second">Sortir</button></form></header><main class="savoir-site"><div>{savoir}</div></main></div><script src="/savoir.js"></script><script src="/site.js"></script></body></html>'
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
/* Compteurs en direct : relus chaque minute. La liste et la carte, elles, sont refaites chaque heure. */
let direct = null;
const bilanHeure = bilanCiel;
bilanCiel = () => {
  const s = CIEL.stats;
  if (s) { s.heure ??= {n: s.n, verifies: s.verifies}; Object.assign(s, direct || s.heure); }
  bilanHeure();
};
async function compter() {
  if (document.hidden) return;
  const d = await fetch('/compte', {cache: 'no-store'}).then(r => r.ok ? r.json() : null).catch(() => null);
  if (d) { direct = d.n ? d : null; bilanCiel(); }  // chiffres trop vieux : retour à ceux de l'heure
}
compter(); setInterval(compter, 60000);
document.addEventListener('visibilitychange', compter);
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
  if (r && r.ok) { mesAvis.add(a.dataset.id); a.querySelector('.avisSite').innerHTML = '<p class="detail" role="status">Ton avis est noté. Merci ! Il est transmis à l’équipe, qui s’en sert comme indication.</p>'; }
  else { etat.textContent = 'Ton avis n’est pas parti. Réessaie dans un moment.'; b.parentNode.querySelectorAll('button').forEach(x => { x.disabled = false; }); }
});
"""
VOTES = "votes.jsonl"  # lot d'avis envoyé au chef (une indication pour l'équipe : il ne s'en sert jamais pour valider ou rejeter un fait)
ACCUSE = "votes_recus.json"  # accusé de réception : écrit par le chef dans donnees_site, {"seq": N, "journal": J} = tous les avis du journal J jusqu'à N sont reçus
ECARTES = "ecartes.json"  # combien de faits publics() laisse de côté : chef/compte.py les retire du compte
COMPTE = "compte.json"  # écrit chaque minute par chef/compte.py
LOT_VOTES = 1000  # avis au plus par lot
ID_COMMUNE = re.compile(r"C[0-9]{1,9}")


class Votes:
    """Un seul avis par personne et par fait (UNIQUE + UPSERT, votes.sqlite) : changer d'avis remplace la ligne et lui donne un nouveau numéro « seq ».
    Le lot déposé pour le chef (votes.jsonl) ne contient que les avis plus récents que l'accusé de réception du chef, LOT_VOTES au plus, une ligne par avis ;
    il est réécrit d'un bloc quand un avis change et quand l'accusé change (vérifié à chaque visite)."""

    def __init__(self, dossier, sortie=None, accuse=None):
        self.dossier, self.sortie, self.verrou = dossier, sortie or dossier, threading.Lock()  # sortie : le dossier que lit le chef
        self.accuse, self.vu_accuse, self.arret = accuse or self.sortie / ACCUSE, False, threading.Event()
        self.a_refaire = False  # levé tant qu'un export a échoué : la minuterie le refait même si l'accusé n'a pas changé
        neuf = not (dossier / "votes.sqlite").exists()
        self.db = sqlite3.connect(dossier / "votes.sqlite", isolation_level=None, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS votes(nom TEXT NOT NULL, id TEXT NOT NULL, sens TEXT NOT NULL, quand INTEGER NOT NULL, UNIQUE(nom, id))")
        if "seq" not in {c[1] for c in self.db.execute("PRAGMA table_info(votes)")}:  # base d'avant le lot numéroté
            self.db.execute("ALTER TABLE votes ADD COLUMN seq INTEGER")
            self.db.execute("UPDATE votes SET seq=rowid")
        if neuf and (dossier / VOTES).exists():  # journal d'avant la 0.9.0 (dans le dossier d'état avant le premier démarrage) : le dernier avis de chaque couple gagne
            self.db.execute("BEGIN")
            with open(dossier / VOTES, encoding="utf-8", errors="replace") as f:
                for ligne in itertools.islice(f, 2_000_000):
                    try:
                        v = json.loads(ligne)
                        self.noter(v["nom"], v["id"], v["sens"], int(v.get("quand") or 0), exporter=False)
                    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, sqlite3.Error):
                        continue
            self.db.execute("COMMIT")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta(cle TEXT PRIMARY KEY, valeur TEXT NOT NULL)")
        j = self.db.execute("SELECT valeur FROM meta WHERE cle='journal'").fetchone()
        self.journal = j[0] if j else self.renouveler_journal()  # identifiant du journal : l'accusé n'a de valeur que pour lui
        self.synchroniser()

    def renouveler_journal(self):
        """Nouvel identifiant de journal : à faire après toute restauration de votes.sqlite (les numéros « seq » repartent d'un état plus ancien et seraient réutilisés par de nouveaux avis ;
        l'ancien accusé, lié à l'ancien identifiant, ne couvre plus rien et tout est renvoyé par lots)."""
        self.journal = secrets.token_hex(8)
        self.db.execute("INSERT OR REPLACE INTO meta VALUES('journal', ?)", (self.journal,))
        return self.journal

    def noter(self, nom, i, sens, quand, exporter=True):
        if not (isinstance(nom, str) and 0 < len(nom) <= 100 and isinstance(i, str) and ID_COMMUNE.fullmatch(i) and sens in ("pour", "contre")):
            raise ValueError("avis mal formé")
        with self.verrou:
            suivant = "(SELECT COALESCE(MAX(seq), 0) + 1 FROM votes)"
            n = self.db.execute(f"INSERT INTO votes(nom, id, sens, quand, seq) VALUES(?,?,?,?,{suivant}) ON CONFLICT(nom, id) DO UPDATE SET "
                                f"sens=excluded.sens, quand=excluded.quand, seq={suivant} WHERE votes.sens<>excluded.sens", (nom, i, sens, quand)).rowcount
            if exporter and n:
                self.exporter()

    def lire_accuse(self):
        """Dernier numéro reçu par le chef. Absent, abîmé, d'un autre journal, ou plus grand que tout ce que ce site a donné (base du site refaite) : 0, on renvoie tout par lots."""
        try:
            d = json.loads(self.accuse.read_text(encoding="utf-8"))
            a, journal = d["seq"], d.get("journal")
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            return 0
        if journal != self.journal:  # accusé d'un autre journal (ou d'avant les identifiants) : ses numéros ne disent rien de celui-ci
            return 0
        return a if type(a) is int and 0 <= a <= self.db.execute("SELECT COALESCE(MAX(seq), 0) FROM votes").fetchone()[0] else 0

    def exporter(self):
        self.a_refaire = True
        lot = self.db.execute("SELECT seq, nom, id, sens, quand FROM votes WHERE seq>? ORDER BY seq LIMIT ?", (self.lire_accuse(), LOT_VOTES))
        ecrire(self.sortie / VOTES, "".join(json.dumps({"seq": q, "journal": self.journal, "nom": n, "id": i, "sens": s, "quand": t}, ensure_ascii=False) + "\n" for q, n, i, s, t in lot))
        self.a_refaire = False

    def synchroniser(self):
        """Appelé à chaque visite : si le chef a changé l'accusé de réception, le lot suivant est déposé."""
        try:  # date ET contenu : deux accusés écrits dans le même instant gardent parfois la même date
            m = (self.accuse.stat().st_mtime_ns, self.accuse.read_bytes()[:4096])
        except OSError:
            m = None
        with self.verrou:
            if m != self.vu_accuse or self.a_refaire:
                self.exporter()
                self.vu_accuse = m  # seulement après un export réussi : sinon la prochaine visite ou minute le refait

    def surveiller(self, periode=60):
        """Minuterie : l'accusé du chef (écrit chaque heure par argoveil-site-maj.timer) fait déposer le lot suivant même sans visite. Arrêt : self.arret.set()."""
        def boucle():
            while not self.arret.wait(periode):
                try:
                    self.synchroniser()
                except Exception as e:  # noqa: BLE001 — un dossier absent un instant ne doit pas tuer la minuterie
                    print(f"votes : lot non déposé ({type(e).__name__})", flush=True)
        threading.Thread(target=boucle, daemon=True).start()

    def de(self, nom):
        with self.verrou:
            return [i for (i,) in self.db.execute("SELECT id FROM votes WHERE nom=? ORDER BY rowid", (nom,))]


def de_la_maison(adresse, hote):
    """Vrai si la personne est sur le réseau local ET a tapé une adresse locale (un tunnel ou un nom de site sont refusés)."""
    try:
        return all(ipaddress.ip_address(a).is_private and not ipaddress.ip_address(a).is_unspecified for a in (adresse, hote))
    except ValueError:
        return False


def fabrique(dossier, maison=False, profils=None, etat=None, sortie=None):
    """dossier : les faits (écrits par le chef) ; etat : les secrets du site (codes, signature, votes), dossier par défaut ; sortie : où va votes.jsonl."""
    if profils is not None:
        from profils import BUT_COMMUN, CONFIRMATIONS, ENVOIS_PAR_JOUR, REFUS
    etat = etat or dossier
    acces = AccesProfils(profils) if profils is not None else Acces(etat)
    base = Base(dossier / "faits.jsonl")
    votes = Votes(etat, sortie, dossier / ACCUSE) if profils is None else None
    if votes:
        votes.surveiller()
    site, porte = pages(profils is not None)
    savoir_js = script_ciel()
    demandes, globales, verrou = defaultdict(deque), deque(), threading.Lock()
    nom_cookie = "entree_profils" if profils is not None else "entree"

    def trop(nom):
        """60 recherches par minute et par personne, DEMANDES_PAR_MINUTE pour tout le monde : le serveur reste libre pour les autres.
        Une demande refusée n'est pas comptée : les listes restent bornées."""
        with verrou:
            d, t = demandes[nom], time.time()
            while d and d[0] < t - 60:
                d.popleft()
            while globales and globales[0] < t - 60:
                globales.popleft()
            if len(d) >= 60 or len(globales) >= DEMANDES_PAR_MINUTE:
                return True
            d.append(t)
            globales.append(t)
            return False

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
            if nom and votes:
                votes.synchroniser()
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
                return self.json(votes.de(nom) if votes else [])
            if u.path in ("/savoir.js", "/site.js"):
                return self.envoyer(savoir_js if u.path == "/savoir.js" else SITE_JS.encode(), "text/javascript; charset=utf-8")
            if u.path == "/compte":
                if trop(nom):
                    return self.envoyer(b"{}", code=429)
                return self.json(compte(dossier))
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
            """« C'est juste » ou « C'est faux » sur un fait en attente : noté, transmis au chef par lots ; une indication pour l'équipe, jamais une validation."""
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
            votes.noter(nom, i, sens, int(time.time()))  # une ligne par couple (nom, fait) : changer d'avis la remplace
            return self.json({"ok": True})

        def log_message(self, *a):
            pass
    return Page


class Serveur(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 32
    places = threading.BoundedSemaphore(FILS_MAX)  # au-delà, la connexion est refermée au lieu de remplir la mémoire

    def process_request(self, demande, adresse):
        if self.places.acquire(blocking=False):
            super().process_request(demande, adresse)
        else:
            self.shutdown_request(demande)

    def handle_error(self, demande, adresse):
        if not isinstance(sys.exc_info()[1], OSError):  # connexion coupée (délai, client parti) : rien à raconter
            super().handle_error(demande, adresse)

    def process_request_thread(self, demande, adresse):
        def fermer():
            try:
                demande.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        coupe = threading.Timer(DUREE_CONNEXION_S, fermer)
        coupe.daemon = True
        coupe.start()
        try:
            super().process_request_thread(demande, adresse)
        finally:
            coupe.cancel()
            self.places.release()


def publics(faits, fouiller, mots):
    """Garde les champs publics et écarte les documents privés avant toute copie."""
    res = [{k: f[k] for k in PUBLIC if k in f} for f in faits if not f.get("remplace_par") and not R.prive(f)]
    import connaissances as C  # le site en ligne n'a pas ce fichier : seul « preparer », sur le serveur, passe ici
    for f in res:
        if not f.get("sujet") and f.get("statut") == "verifie":  # presque tous les faits communs arrivent sans sujet
            f["sujet"] = C.titre_page(f.get("preuve"))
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
    import carte
    import fouille
    liste = os.environ.get("FOUILLE_MOTS", "")
    if not liste:
        raise SystemExit("FOUILLE_MOTS doit donner le fichier des mots de l'auteur.")
    mots = [m.strip() for m in Path(liste).read_text(encoding="utf-8").splitlines() if m.strip()]
    tous = R.lire(faits)
    bons = publics(tous, fouille.fouiller, mots)
    for nom in ("app/chercher.py", "app/page.html", "app/savoir.js", "cycle/categories.py", "outils/fouille.py", "site/web.py", "site/README.md", "site/argoveil-site.service", "site/LANCER_SITE.cmd"):
        (dossier / nom).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(RACINE / nom, dossier / nom)
    base_publique = dossier / "donnees_site"
    base_locale = Path(faits).parent
    ecrire(base_publique / "faits.jsonl", "".join(json.dumps(f, ensure_ascii=False) + "\n" for f in bons))
    classement, places = categories_publiques(A.lire(base_locale), bons), places_publiques(R.places(base_locale), bons, fouille.fouiller, mots)
    ecrire(base_publique / A.FICHIER, json.dumps(classement))
    etats = lambda l: {"n": len(l), "verifies": sum(f.get("statut") == "verifie" for f in l)}  # noqa: E731
    ecrire(base_publique / ECARTES, json.dumps({k: v - etats(bons)[k] for k, v in etats(tous).items()}))
    ecrire(base_publique / "ciel_places.json", json.dumps(places, ensure_ascii=False))
    ecrire(base_locale / "carte.json", json.dumps(carte.fabriquer(bons, places, classement)))  # même contenu contrôlé, pour les Argoveil (route /carte du chef)
    print(f"{len(bons)} faits prêts, {len(tous) - len(bons)} laissés de côté" + ("" if bons else " : le site est vidé (un fait retiré ne doit pas rester affiché)"))


def test():
    import tempfile
    import urllib.error
    import urllib.request
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:  # Windows garde votes.sqlite ouvert un instant
        d = Path(d)
        faits = [{"id": "F1", "theme": "video-montage", "sujet": "Silences", "texte": "Couper les silences.", "statut": "verifie", "note": "secret de travail", "source": {"video": "v"}},
                 {"id": "F2", "theme": "video-montage", "sujet": "x", "texte": "Voir C:" + "\\Users\\jean\\truc", "statut": "probable"},
                 {"id": "F3", "theme": "video-montage", "sujet": "x", "texte": "Ancien", "statut": "perdu", "remplace_par": "F1"}]
        sys.path.insert(0, str(RACINE / "outils"))
        import fouille
        prive = {**faits[0], "id": "D1", "texte": "Passage confidentiel", "source": {"document_prive": True, "nom": "Carnet.md"}}
        assert publics([{"id": "C9", "texte": "x", "statut": "verifie", "preuve": "https://minecraft.wiki/w/Boss_bar"}], fouille.fouiller, [])[0]["sujet"] == "Boss bar · minecraft.wiki"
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
        assert b"<h1>Notre base de connaissances</h1>" in pages()[0]
        assert b"const TEXTES" in script_ciel() and b"function t(" in script_ciel() and b"chargerCiel" in script_ciel()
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
        assert aller("/compte")[0] == 401 and json.loads(aller("/compte", cookie=c)[1]) == {}
        (d / COMPTE).write_text('{"n": 3, "verifies": 1}', encoding="utf-8")
        assert json.loads(aller("/compte", cookie=c)[1]) == {"n": 3, "verifies": 1}
        os.utime(d / COMPTE, (1, 1))
        assert json.loads(aller("/compte", cookie=c)[1]) == {}  # trop vieux : jamais montré
        # avis à la main sur un fait en attente de la base commune
        ecrire(d / "faits.jsonl", (d / "faits.jsonl").read_text(encoding="utf-8") + json.dumps({"id": "C1", "sujet": "x", "texte": "En attente.", "statut": "en_attente"}) + "\n")
        js, envoi = {"Content-Type": "application/json"}, lambda x: json.dumps(x).encode()  # noqa: E731
        assert aller("/avis", envoi({"id": "C1", "sens": "pour"}), cookie=c, **js)[0] == 200 and aller("/avis", envoi({"id": "C1", "sens": "pour"}), **js)[0] == 401
        assert [aller("/avis", envoi(x), cookie=c, **js)[0] for x in ({"id": "F1", "sens": "pour"}, {"id": "C1", "sens": "oui"}, {"id": "C9", "sens": "pour"})] == [400, 400, 404]
        assert json.loads(aller("/mes_avis", cookie=c)[1]) == ["C1"] and json.loads((d / VOTES).read_text(encoding="utf-8"))["sens"] == "pour" and json.loads((d / VOTES).read_text(encoding="utf-8"))["seq"] == 1
        # même avis renvoyé ou avis changé, encore et encore : toujours une seule ligne pour (Léa, C1), avec le dernier avis
        for sens in ("pour", "contre", "pour", "contre"):
            assert aller("/avis", envoi({"id": "C1", "sens": sens}), cookie=c, **js)[0] == 200
        lignes = (d / VOTES).read_text(encoding="utf-8").splitlines()
        assert len(lignes) == 1 and json.loads(lignes[0])["sens"] == "contre" and json.loads(aller("/mes_avis", cookie=c)[1]) == ["C1"]
        try:
            v = Votes(d)
            v.db.execute("INSERT INTO votes VALUES('Léa','C1','pour',1,99)")
            raise AssertionError("doublon accepté")
        except sqlite3.IntegrityError:  # UNIQUE(nom, id)
            v.db.close()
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
        # secrets du site (codes, signature, votes) et votes pour le chef dans des dossiers à part : rien n'est écrit à côté des faits du chef
        etat_d, sortie_d, faits_d = d / "etat", d / "sortie", d / "faits_chef"
        faits_d.mkdir()
        shutil.copyfile(d / "faits.jsonl", faits_d / "faits.jsonl")
        avant = sorted(x.name for x in faits_d.iterdir())
        ecrire(etat_d / "essai.txt", "x", secret=True)
        z = Serveur(("127.0.0.1", 0), fabrique(faits_d, etat=etat_d, sortie=sortie_d))
        threading.Thread(target=z.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{z.server_port}"
        code_z = Acces(etat_d).inviter("Zoé")
        cz = aller("/entrer", ("code=" + code_z).encode())[2]["Set-Cookie"].split(";")[0]
        assert aller("/avis", envoi({"id": "C1", "sens": "pour"}), cookie=cz, **js)[0] == 200
        assert json.loads((sortie_d / VOTES).read_text(encoding="utf-8"))["nom"] == "Zoé"
        assert {x.name for x in etat_d.iterdir()} >= {"secret.txt", "codes.json", "votes.sqlite", "venues.jsonl"} and [x.name for x in sortie_d.iterdir()] == [VOTES]
        assert sorted(x.name for x in faits_d.iterdir()) == avant  # le dossier des faits n'a rien reçu
        # une connexion qui goutte-à-goutte est coupée à l'échéance totale, même si chaque octet arrive à temps
        globals()["DUREE_CONNEXION_S"] = 1
        lent = socket.create_connection(("127.0.0.1", z.server_port), timeout=0.3)
        lent.sendall(b"GET / HTTP/1.1\r\n")
        debut, coupee = time.time(), False
        while time.time() - debut < 4 and not coupee:
            try:
                lent.sendall(b"X-Lent: 1\r\n")
                coupee = lent.recv(10) == b""
            except TimeoutError:
                pass
            except OSError:
                coupee = True
            time.sleep(0.2)
        lent.close()
        globals()["DUREE_CONNEXION_S"] = 30
        assert coupee and time.time() - debut < 3.5
        # plafond de recherches pour tout le monde ensemble (en plus de celui de chaque personne)
        globals()["DEMANDES_PAR_MINUTE"] = 6  # l'avis de Zoé en a déjà compté un
        code_y = Acces(etat_d).inviter("Yann")
        cy = aller("/entrer", ("code=" + code_y).encode())[2]["Set-Cookie"].split(";")[0]
        codes = [aller("/ciel", cookie=x)[0] for x in (cz, cy, cz, cy, cz, cy)]
        assert codes == [200] * 5 + [429]
        globals()["DEMANDES_PAR_MINUTE"] = 1500
        z.shutdown()
        z.server_close()
        # journal de votes d'avant (une ligne par changement) : repris en une ligne par couple, le dernier avis gagne ; lignes abîmées ou trop imbriquées sautées une à une
        vieux_d = d / "vieux_votes"
        vieux_d.mkdir()
        (vieux_d / VOTES).write_text("".join(json.dumps({"nom": "Léa", "id": "C1", "sens": s_, "quand": q}) + "\n" for q, s_ in enumerate(["pour", "contre"] * 50)) + "abîmé\n"
                                     + "[" * 200000 + "\n" + json.dumps({"nom": "Zoé", "id": "pas-un-id", "sens": "pour"}) + "\n" + json.dumps({"nom": "Max", "id": "C2", "sens": "pour"}) + "\n", encoding="utf-8")
        v = Votes(vieux_d)
        lot = [json.loads(x) for x in (vieux_d / VOTES).read_text(encoding="utf-8").splitlines()]
        assert [(x["nom"], x["sens"]) for x in lot] == [("Léa", "contre"), ("Max", "pour")] and [x["seq"] for x in lot] == sorted(x["seq"] for x in lot)
        # lots bornés avec accusé de réception : seuls les avis plus récents que l'accusé sont déposés ; un avis changé repasse dans le lot suivant
        assert len({x["seq"] for x in lot}) == 2
        accuse = vieux_d / ACCUSE
        ecrire(accuse, json.dumps({"seq": lot[0]["seq"], "journal": v.journal}))
        v.synchroniser()
        assert [json.loads(x)["nom"] for x in (vieux_d / VOTES).read_text(encoding="utf-8").splitlines()] == ["Max"]
        ecrire(accuse, json.dumps({"seq": lot[1]["seq"], "journal": v.journal}))
        v.synchroniser()
        assert (vieux_d / VOTES).read_text(encoding="utf-8") == ""  # tout est reçu : lot vide
        v.noter("Léa", "C1", "contre", 5)  # même avis : rien ne bouge
        assert (vieux_d / VOTES).read_text(encoding="utf-8") == ""
        v.noter("Léa", "C1", "pour", 6)  # avis changé : nouveau numéro
        assert [(json.loads(x)["nom"], json.loads(x)["seq"]) for x in (vieux_d / VOTES).read_text(encoding="utf-8").splitlines()] == [("Léa", lot[1]["seq"] + 1)]
        globals()["LOT_VOTES"] = 2
        try:
            for i in range(5):
                v.noter(f"p{i}", "C3", "pour", 7)
            ecrire(accuse, json.dumps({"seq": 0, "journal": v.journal}))
            v.synchroniser()
            assert len((vieux_d / VOTES).read_text(encoding="utf-8").splitlines()) == 2  # un lot, jamais tout l'historique
            ecrire(accuse, json.dumps({"seq": 10 ** 6, "journal": v.journal}))  # plus grand que tout ce qu'on a donné (site refait, ou accusé truqué) : on repart du début
            v.synchroniser()
            assert len((vieux_d / VOTES).read_text(encoding="utf-8").splitlines()) == 2
            ecrire(accuse, "{pas du json")
            v.synchroniser()
            assert len((vieux_d / VOTES).read_text(encoding="utf-8").splitlines()) == 2  # accusé abîmé : pareil, sans erreur
        finally:
            globals()["LOT_VOTES"] = 1000
        # un export raté ne marque pas l'accusé « vu » : la visite ou la minute suivante le refait
        ecrire(accuse, json.dumps({"seq": 0, "journal": v.journal}))
        vrai_exporter, avant = v.exporter, v.vu_accuse
        v.exporter = lambda: (_ for _ in ()).throw(OSError("disque plein"))
        try:
            v.synchroniser()
            raise AssertionError("export raté accepté")
        except OSError:
            pass
        assert v.vu_accuse == avant  # pas marqué « vu »
        v.exporter = vrai_exporter
        (vieux_d / VOTES).write_text("", encoding="utf-8")
        v.synchroniser()
        assert (vieux_d / VOTES).read_text(encoding="utf-8")  # refait
        # export raté APRÈS l'enregistrement d'un vote, accusé inchangé : la minuterie le refait quand même (indicateur « à refaire »)
        vrai_ecrire = globals()["ecrire"]
        globals()["ecrire"] = lambda *a, **k: (_ for _ in ()).throw(OSError("disque plein"))
        try:
            v.noter("Zoé", "C2", "pour", 9)
            raise AssertionError("export raté accepté")
        except OSError:
            pass
        finally:
            globals()["ecrire"] = vrai_ecrire
        assert v.a_refaire and "Zoé" not in (vieux_d / VOTES).read_text(encoding="utf-8")
        v.synchroniser()  # accusé inchangé : sans l'indicateur, rien ne serait refait
        assert not v.a_refaire and "Zoé" in (vieux_d / VOTES).read_text(encoding="utf-8")
        # accusé lié au journal : après une restauration (journal renouvelé), l'ancien accusé ne couvre plus les numéros réutilisés
        assert Votes(vieux_d).journal == v.journal  # le journal est gardé avec la base
        ecrire(accuse, json.dumps({"seq": v.db.execute("SELECT MAX(seq) FROM votes").fetchone()[0], "journal": v.journal}))
        assert v.lire_accuse() > 0
        ecrire(accuse, json.dumps({"seq": 3}))  # accusé sans journal (ancien)
        assert v.lire_accuse() == 0
        ecrire(accuse, json.dumps({"seq": 3, "journal": v.journal}))
        avant_journal = v.journal
        assert v.lire_accuse() == 3 and v.renouveler_journal() != avant_journal and v.lire_accuse() == 0  # restauration : l'ancien accusé ne vaut plus rien
        v.exporter()
        assert all(json.loads(x)["journal"] == v.journal for x in (vieux_d / VOTES).read_text(encoding="utf-8").splitlines()) and (vieux_d / VOTES).read_text(encoding="utf-8")
        ecrire(accuse, json.dumps({"seq": v.db.execute("SELECT MAX(seq) FROM votes").fetchone()[0], "journal": v.journal}))
        # minuterie : sans aucune visite, un nouvel accusé du chef fait déposer le lot suivant
        ecrire(accuse, json.dumps({"seq": v.db.execute("SELECT MAX(seq) FROM votes").fetchone()[0], "journal": v.journal}))
        v.synchroniser()
        assert (vieux_d / VOTES).read_text(encoding="utf-8") == ""  # tout reçu
        v.surveiller(0.05)
        ecrire(accuse, json.dumps({"seq": 0, "journal": v.journal}))  # le chef écrit un autre accusé : personne ne visite, le lot revient quand même
        for _ in range(100):
            time.sleep(0.05)
            if (vieux_d / VOTES).read_text(encoding="utf-8"):
                break
        v.arret.set()
        assert len((vieux_d / VOTES).read_text(encoding="utf-8").splitlines()) > 2
        for mauvais in (("", "C1", "pour"), ("x" * 101, "C1", "pour"), ("a", "F1", "pour"), ("a", "C1", "peut-être"), (1, "C1", "pour")):
            try:
                v.noter(*mauvais, 1)
                raise AssertionError(mauvais)
            except ValueError:
                pass
        v.db.close()
        # base du site d'avant le lot numéroté (sans colonne seq) : numéros donnés dans l'ordre
        ancien_d = d / "ancien_site"
        ancien_d.mkdir()
        db_ = sqlite3.connect(ancien_d / "votes.sqlite")
        db_.execute("CREATE TABLE votes(nom TEXT NOT NULL, id TEXT NOT NULL, sens TEXT NOT NULL, quand INTEGER NOT NULL, UNIQUE(nom, id))")
        db_.executemany("INSERT INTO votes VALUES(?,?,?,?)", [("a", "C1", "pour", 1), ("b", "C1", "contre", 2)])
        db_.commit()
        db_.close()
        v = Votes(ancien_d)
        assert [json.loads(x)["seq"] for x in (ancien_d / VOTES).read_text(encoding="utf-8").splitlines()] == [1, 2]
        v.db.close()
        # fichiers secrets : créés en 600 (jamais un instant lisibles par un autre compte), et les anciens refermés au démarrage
        modes, chmod_vrai = [], os.chmod
        os.chmod = lambda f, m_: (modes.append((Path(f).name, m_)), chmod_vrai(f, m_))  # noqa: E731
        try:
            ecrire(d / "secret_essai.txt", "x", secret=True)
            ecrire(d / "public_essai.txt", "x")
            assert not [x for x in modes if x[0].startswith("secret_essai")] and ("public_essai.txt", 0o644) in [(x[0].split(".tmp")[0].rsplit(".", 1)[0], x[1]) for x in modes]
            modes.clear()
            Acces(d)
            assert {x for x in modes if x[1] == 0o600} >= {("secret.txt", 0o600), ("codes.json", 0o600), ("venues.jsonl", 0o600)}, modes
        finally:
            os.chmod = chmod_vrai
        if os.name == "posix":
            assert all((d / f).stat().st_mode & 0o777 == 0o600 for f in ("secret.txt", "codes.json", "venues.jsonl", "secret_essai.txt"))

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
    # plus aucun fait publiable : le site reçoit quand même un fichier vide (un fait retiré ne reste jamais affiché)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        d = Path(d)
        (d / "mots.txt").write_text("jean\n", encoding="utf-8")
        ecrire(d / "site" / "donnees_site" / "faits.jsonl", json.dumps({"id": "F9", "texte": "Ancien."}) + "\n")  # ce que le site montre encore
        ecrire(d / "faits.jsonl", json.dumps({"id": "D1", "theme": "video-montage", "sujet": "x", "texte": "Privé.", "statut": "verifie", "source": {"document_prive": True, "nom": "Carnet.md"}}) + "\n")
        vieux = os.environ.get("FOUILLE_MOTS")
        os.environ["FOUILLE_MOTS"] = str(d / "mots.txt")
        try:
            preparer(d / "faits.jsonl", d / "site")
            assert (d / "site" / "donnees_site" / "faits.jsonl").read_text(encoding="utf-8") == ""
            assert "version" in json.loads((d / "carte.json").read_text(encoding="utf-8"))
        finally:
            os.environ.pop("FOUILLE_MOTS") if vieux is None else os.environ.update(FOUILLE_MOTS=vieux)
    print("test ok")


def ouvrir_profils(dossier):
    sys.path.insert(0, str(RACINE / "chef"))
    from profils import Profils
    return Profils(dossier)


if __name__ == "__main__":
    quoi, *reste = sys.argv[1:] or ["lancer"]
    ici = RACINE / "donnees_site"
    etat = Path(os.environ["SITE_ETAT"]) if os.environ.get("SITE_ETAT") else ici
    sortie = Path(os.environ["SITE_SORTIE"]) if os.environ.get("SITE_SORTIE") else etat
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
    elif quoi == "journal-nouveau":  # après toute restauration de votes.sqlite : l'accusé du chef ne vaut plus que pour le nouveau journal
        v = Votes(etat, sortie, ici / ACCUSE)
        print(f"Nouveau journal des avis : {v.renouveler_journal()}")
        v.exporter()
    elif quoi == "preparer":
        preparer(Path(reste[0]), Path(reste[1]))
    elif quoi == "inviter":
        print(f"Code de {reste[0]}, à lui envoyer (il ne sera plus montré) : {Acces(etat).inviter(reste[0])}")
    elif quoi == "retirer":
        print("Accès fermé." if Acces(etat).retirer(reste[0]) else "Personne à ce nom.")
    elif quoi == "liste":
        venues = {}
        if Acces(etat).venues.exists():
            for l in Acces(etat).venues.read_text(encoding="utf-8").splitlines():
                venues[json.loads(l)["nom"]] = json.loads(l)["date"]
        for n in lire_json(Acces(etat).codes, {}):
            print(n, "· dernière entrée :", venues.get(n, "jamais"))
    elif quoi in ("lancer", "maison"):
        port = int(reste[0]) if reste else PORT
        print(f"Site ouvert sur http://127.0.0.1:{port}" + (" et pour les ordinateurs de la maison" if quoi == "maison" else ""))
        Serveur(("0.0.0.0" if quoi == "maison" else "127.0.0.1", port), fabrique(ici, quoi == "maison", etat=etat, sortie=sortie)).serve_forever()
    else:
        raise SystemExit(__doc__)
