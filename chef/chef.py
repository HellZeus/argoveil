"""Chef d'orchestre de la base commune : donne une petite tâche à chaque volontaire, contrôle la réponse, fait valider le fait par d'autres.
Pas d'IA ici, seulement SQLite et la bibliothèque standard.

  python chef.py <dossier> importer <faits.json|faits.jsonl> [volontaire]   ajoute des faits à vérifier (doublons sautés) ; avec le nom du volontaire à qui ils appartiennent, il ne les recevra jamais
  python chef.py <dossier> inviter <nom> [adresse du chef]     crée la clé d'un volontaire dans invitations\\<nom>.json
  python chef.py <dossier> retirer <nom>                       la clé du volontaire ne marche plus
  python chef.py <dossier> servir [ip] [port]                  écoute (127.0.0.1:8772 par défaut)
  python chef.py <dossier> etat                                avancement
  python chef.py <dossier> pieges <faux.json|faux.jsonl>       ajoute des faits FAUX exprès, pour repérer qui confirme n'importe quoi
  python chef.py <dossier> a_trancher                          faits que l'équipe doit trancher, avec les avis
  python chef.py <dossier> trancher <numéro> valide|refuse     décision de l'équipe
  python chef.py <dossier> exporter                            écrit validee.jsonl et a_valider.jsonl dans <dossier>
  python chef.py <dossier> site <fichier.jsonl>                faits pour le site : validés, puis en attente (sans preuve)
  python chef.py <dossier> preuves <faits.jsonl> <volontaire>   ses preuves pour ses faits déjà là : relues, elles comptent comme 1er avis
  python chef.py <dossier> votes <votes.jsonl> [nom_site=volontaire]   compte les avis donnés à la main sur le site
  python chef.py <dossier> ranger <faits.jsonl>               donne leur catégorie aux faits qui n'en ont pas
  python chef.py <dossier> relancer                            remet en file les tâches abandonnées
  python chef.py <dossier> limite <nom> <n>                    accorde n envois par jour à ce volontaire (300 sinon)
  python chef.py <dossier> role <nom> verifier|tout            « verifier » : sa clé ne sert qu'à vérifier (pas à proposer des faits) ; « tout » : sans restriction
  python chef.py test                                          contrôle rapide, sans réseau ni IA

Vie d'une tâche : a_faire -> en_cours -> recu -> un avis de plus, puis a_faire (il en faut d'autres) ou une fin :
valide, sans_preuve, equipe (l'équipe tranche : valide ou refuse), ou abandon après ESSAIS_MAX distributions sans réponse.
Chaque avis vient d'une personne différente, qui refait la recherche sans savoir que d'autres ont déjà répondu.
Les réponses des volontaires sont des données non fiables : taille limitée, page relue ici, statut recalculé ici."""
import hashlib
import http.client
import ipaddress
import json
import random
import re
import secrets
import socket
import sqlite3
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cycle"))
import categories as A  # noqa: E402
import connaissances as C  # noqa: E402
import qwen_doc  # noqa: E402
import qwen_verif  # noqa: E402

PORT = 8772
DUREE_PRET_S = 30 * 60   # sans réponse après ce délai, la tâche repart à un autre
ESSAIS_MAX = 6           # distributions d'une même tâche avant abandon (visible dans « etat », rien n'est effacé)
AVIS_MAX = 5             # avis sur un même fait avant de le donner à l'équipe
SANS_PREUVE = 2          # personnes qui ne trouvent rien, sans aucun avis pour : on arrête là
PART_PIEGES = 0.1        # une tâche sur dix est un piège, s'il y en a
CONTROLES_MAX = 3        # relectures d'une page que le chef n'arrive pas à ouvrir
ATTENTE_CONTROLE_S = 600
CORPS_MAX, PAGE_MAX, PAGE_DUREE_S = 64_000, 3_000_000, 20  # durée TOTALE d'une page : connexion, redirections, en-têtes, corps
PREUVES_MAX = 4
CONNEXIONS_MAX = 64      # fils en même temps ; au-delà, 503 tout de suite
ECHECS_PAR_MINUTE = 20   # clés fausses par adresse
LECTURES_GLOBALES_PAR_MINUTE = 600  # /lecture, toutes adresses ensemble
CHAMPS_PUBLICS = ("n", "id", "theme", "sujet", "texte", "type", "statut", "preuve", "note", "source", "date", "verifie_le", "version", "projet", "categorie")
SCHEMA = """
CREATE TABLE IF NOT EXISTS volontaires(nom TEXT PRIMARY KEY, empreinte TEXT UNIQUE NOT NULL, actif INTEGER NOT NULL DEFAULT 1, vu REAL);
CREATE TABLE IF NOT EXISTS taches(id INTEGER PRIMARY KEY, cle TEXT UNIQUE NOT NULL, fait TEXT NOT NULL, source TEXT NOT NULL,
  etat TEXT NOT NULL DEFAULT 'a_faire', volontaire TEXT, jeton TEXT, echeance REAL, essais INTEGER NOT NULL DEFAULT 0,
  reponse TEXT, controles INTEGER NOT NULL DEFAULT 0, controle_apres REAL NOT NULL DEFAULT 0, resultat TEXT);
CREATE INDEX IF NOT EXISTS taches_etat ON taches(etat);
CREATE TABLE IF NOT EXISTS refus(tache INTEGER, volontaire TEXT, raison TEXT, quand REAL);
CREATE TABLE IF NOT EXISTS avis(tache INTEGER, volontaire TEXT, sens TEXT NOT NULL, confs TEXT NOT NULL, note TEXT, quand REAL,
  PRIMARY KEY(tache, volontaire));
CREATE TABLE IF NOT EXISTS pieges(tache INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS proposes(tache INTEGER PRIMARY KEY, auteur TEXT NOT NULL, jour TEXT NOT NULL);
"""
# Tâches que ce volontaire peut encore faire : jamais un fait sur lequel il a déjà répondu
# ni un fait qu'il a lui-même proposé
PERMIS = ("id NOT IN (SELECT tache FROM refus WHERE volontaire=:nom) AND id NOT IN (SELECT tache FROM avis WHERE volontaire=:nom) "
          "AND id NOT IN (SELECT tache FROM proposes WHERE auteur=:nom) AND id {} (SELECT tache FROM pieges)")
PROPOSES_PAR_JOUR = 300  # par volontaire ; plus haut pour certains : limites.json, commande « limite NOM N »
LECTURES_PAR_MINUTE = 30  # /lecture sans clé, par adresse internet (une base de 2 500 faits se lit en 5 demandes)
PROPOSES_PAR_ENVOI = 100
VALIDEE_PAR_ENVOI = 500
# Ce qu'un fait proposé ne doit jamais contenir : adresse e-mail, adresse de la maison, dossier personnel, clé
PRIVE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|\b(?:10|127|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b|"
                   r"[A-Za-z]:[\\/]+Users[\\/]|\b(?:sk-|gh[pousr]_|AKIA|AIza)[\w-]{12,}", re.I)


# ---------- lecture d'une page donnée par un volontaire ----------
_local = threading.local()  # sockets de la lecture en cours, pour pouvoir la couper à l'échéance


def connexion_sure(adresse, timeout=20, source_address=None, **_):
    """Connexion seulement vers une adresse publique : sinon un volontaire ferait lire au chef une machine de la maison.
    Le contrôle porte sur l'adresse vraiment utilisée, à chaque redirection."""
    hote, port = adresse
    if port not in (80, 443):
        raise OSError("port refusé")
    for famille, genre, proto, _, cible in socket.getaddrinfo(hote, port, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(cible[0].split("%")[0])
        if not (getattr(ip, "ipv4_mapped", None) or ip).is_global or ip.is_multicast:
            raise OSError("adresse privée refusée")
        s = socket.socket(famille, genre, proto)
        s.settimeout(timeout)
        try:
            s.connect(cible)
            if (suivies := getattr(_local, "socks", None)) is not None:
                suivies.append(s.dup())  # shutdown sur la copie coupe aussi la connexion TLS qui détache s
            return s
        except OSError:
            s.close()
    raise OSError("site injoignable")


class _Http(http.client.HTTPConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connexion_sure


class _Https(http.client.HTTPSConnection):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._create_connection = connexion_sure


class _OuvreHttp(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_Http, req)


class _OuvreHttps(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Https, req, context=ssl.create_default_context())


class _Redir(urllib.request.HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # la source est classée d'après l'adresse donnée : une redirection vers un autre site ferait passer une page quelconque pour officielle
        if C.site(newurl) != C.site(req.full_url):
            raise urllib.error.HTTPError(req.full_url, code, "redirection vers un autre site refusée", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def lire_page(url):
    """Texte d'une page web publique. Lève OSError ou ValueError si elle n'est pas lisible ici."""
    if not re.match(r"https?://", url, re.I):
        raise ValueError("lien refusé")
    ouvreur = urllib.request.OpenerDirector()  # monté à la main : ni fichier local, ni ftp, ni proxy
    for h in (_OuvreHttp, _OuvreHttps, _Redir, urllib.request.HTTPDefaultErrorHandler,
              urllib.request.HTTPErrorProcessor):
        ouvreur.add_handler(h())
    fin, brut, socks, expire = time.time() + PAGE_DUREE_S, b"", [], []
    _local.socks = socks

    def couper():  # échéance totale : un serveur qui goutte-à-goutte ne garde pas le contrôle
        expire.append(1)
        for x in list(socks):
            try:
                x.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
    minuteur = threading.Timer(PAGE_DUREE_S, couper)
    minuteur.daemon = True
    minuteur.start()
    try:
        with ouvreur.open(urllib.request.Request(url, headers=qwen_doc.UA), timeout=PAGE_DUREE_S) as r:
            while len(brut) < PAGE_MAX and (bloc := r.read1(65536)):
                brut += bloc
                if time.time() > fin:
                    raise OSError("page trop lente")
            codage = r.headers.get_content_charset() or "utf-8"
    except http.client.HTTPException as e:
        raise OSError(f"réponse illisible : {type(e).__name__}") from e
    finally:
        minuteur.cancel()
        _local.socks = None
        for x in socks:
            x.close()
    if expire:
        raise OSError("page trop lente")
    if brut[:1024].lstrip().startswith(b"%PDF-"):  # shortcut: PDF pas relus par le chef, à ajouter quand des preuves en dépendront
        raise ValueError("PDF non relu par le chef")
    try:
        texte = qwen_doc.html_en_texte(brut.decode(codage, "replace"))
    except LookupError as e:
        raise ValueError("codage de page inconnu") from e
    if not texte or not qwen_doc.lisible(texte):
        raise ValueError("page vide ou illisible")
    return texte


# ---------- réponses ----------
def lire_reponse(d):
    """Réponse d'un volontaire remise au propre ; ValueError si elle n'a pas la bonne forme."""
    preuves = d.get("preuves")
    if not isinstance(preuves, list) or len(preuves) > PREUVES_MAX:
        raise ValueError("preuves attendues : une liste courte")
    propres, sites = [], set()
    for p in preuves:
        url, citation = (p.get("url"), p.get("citation")) if isinstance(p, dict) else (None, None)
        if not (isinstance(url, str) and isinstance(citation, str) and len(url) <= 2000 and len(citation) <= 1000
                and re.match(r"https?://[^\s]+$", url, re.I)):
            raise ValueError("preuve mal formée")
        if C.site(url) not in sites:
            sites.add(C.site(url))
            propres.append({"url": url, "citation": citation})
    return {"preuves": propres, "conflit": d.get("conflit") is True, "note": str(d.get("note") or "")[:600]}


def reponse_auteur(f):
    """La preuve que la personne a trouvée chez elle, mise en forme de réponse ; None si elle n'en a pas.
    Le chef la relit comme celle d'un volontaire : bonne, elle compte comme 1er avis."""
    try:
        r = lire_reponse({"preuves": list(f.get("preuves") or [])[:PREUVES_MAX]})
    except (ValueError, TypeError, AttributeError):
        return None
    return r if r["preuves"] else None


def controler(fait, reponse, page=lire_page):
    """(verdict, détail). verdict : « ok » ou « illisible » (détail = l'avis : sens, preuves relues, note), « faux » (preuve inventée)."""
    confs, illisibles = [], []
    for p in reponse["preuves"]:
        try:
            texte = page(p["url"])
        except (OSError, ValueError) as e:
            illisibles.append(f"{p['url']} : {e}")
            continue
        if not qwen_doc.citation_ok(p["citation"], texte):
            return "faux", f"phrase absente de la page : {p['url']}"
        if not qwen_doc.chiffres_ok(fait, texte):
            return "faux", f"un chiffre du fait manque dans la page : {p['url']}"
        confs.append((p["url"], C.niveau(p["url"]), f"Citation : « {p['citation'][:300]} »"))
    sens = "contre" if reponse["conflit"] else "pour" if confs else "sans"
    return ("illisible" if illisibles else "ok"), {"sens": sens, "confs": confs, "note": " ; ".join([reponse["note"], *illisibles])[:600]}


def decider(avis, autres=3):
    """Nouvel état d'un fait, d'après ses avis dans l'ordre d'arrivée (règles : docs/FEUILLE_DE_ROUTE.md, « Base commune »)."""
    sens = [a["sens"] for a in avis]
    if "contre" in sens:  # une personne de plus après le désaccord, puis l'équipe : jamais validé tout seul
        return "equipe" if len(sens) > sens.index("contre") + 1 else "a_faire"
    pour = [a["confs"] for a in avis if a["sens"] == "pour" and a["confs"]]  # un « c'est juste » sans preuve (site) ne valide jamais
    officielle = any(c[1] == "officielle" for confs in pour for c in confs)
    if len(pour) >= 2 and officielle:
        return "valide"
    sources = pour if autres == 2 else pour[1:]
    if len(pour) >= autres and len({C.site(c[0]) for confs in sources for c in confs}) >= 2:
        return "valide"
    if officielle and any(a["sens"] == "pour" and not a["confs"] for a in avis):
        return "equipe"  # preuve officielle + avis humain sans preuve : l'équipe relit avant de valider
    if "pour" not in sens and len(sens) >= SANS_PREUVE:
        return "sans_preuve"
    return "equipe" if len(sens) >= AVIS_MAX else "a_faire"


def conclusion(fait, source, avis):
    """Le fait et son statut, calculé avec toutes les preuves « pour ». Aucun nom de volontaire dedans."""
    confs = list({c[0]: tuple(c) for a in avis if a["sens"] == "pour" for c in a["confs"]}.values())
    sortie = qwen_verif.conclure({**fait, "statut": "non_verifie", "preuve": "", "note": ""}, confs)
    if any(a["sens"] == "contre" for a in avis):
        sortie.update(statut="conflit", note=f"Contradiction signalée. {sortie['note']}"[:600])
    return {**sortie, "source": source}


def source_propre(source):
    """Source d'un fait proposé : seulement video, url, minutage ; chaînes de 300 caractères au plus, url http(s)."""
    r = {k: v for k, v in (source if isinstance(source, dict) else {}).items() if k in ("video", "url", "minutage") and isinstance(v, str) and len(v) <= 300}
    if "url" in r and not re.match(r"https?://[^\s]+$", r["url"], re.I):
        del r["url"]
    return r


def publics(faits):
    """Liste blanche de champs ; un fait avec une donnée privée garde son numéro « n » seul, sinon la lecture tournerait en rond."""
    sortie = []
    for f in faits:
        p = {k: f[k] for k in CHAMPS_PUBLICS if k in f}
        if "note" in p and PRIVE.search(json.dumps(p["note"], ensure_ascii=False)):
            del p["note"]  # la note privée part, le fait reste
        sortie.append({"n": f["n"], "ecarte": True} if C.prive(f) or PRIVE.search(json.dumps(p, ensure_ascii=False)) else p)
    return sortie


def empreinte(cle):
    return hashlib.sha256(cle.encode()).hexdigest()


class Chef:
    fichier_db = "chef.sqlite"
    schema = SCHEMA
    permis = PERMIS
    minimum_equipe = 1
    decision = staticmethod(decider)

    def peut_verifier(self, db, nom, maintenant):
        return True

    def __init__(self, dossier):
        self.dossier = Path(dossier)
        self.dossier.mkdir(parents=True, exist_ok=True)
        self.verrou = threading.RLock()
        self.db = sqlite3.connect(self.dossier / self.fichier_db, timeout=30, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(self.schema)
        # avant la validation, « fini » = une seule réponse contrôlée : elle est recontrôlée et devient un premier avis
        self.db.execute("UPDATE taches SET etat='recu', controles=0, controle_apres=0 WHERE etat='fini'")

    @contextmanager
    def ecrire(self):
        """Tout ou rien : deux volontaires ne peuvent pas prendre la même tâche, une coupure ne laisse rien à moitié."""
        with self.verrou:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield self.db
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise

    # --- volontaires ---
    def inviter(self, nom):
        if not re.fullmatch(r"[\w-]{1,40}", nom):
            raise ValueError("nom : lettres, chiffres et tirets seulement")
        cle = secrets.token_urlsafe(32)
        with self.ecrire() as db:
            db.execute("INSERT INTO volontaires(nom, empreinte) VALUES(?,?) ON CONFLICT(nom) DO UPDATE SET empreinte=excluded.empreinte, actif=1",
                       (nom, empreinte(cle)))
        return cle  # seule son empreinte est gardée

    def retirer(self, nom):
        with self.ecrire() as db:
            n = db.execute("UPDATE volontaires SET actif=0 WHERE nom=?", (nom,)).rowcount
            db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND volontaire=?", (nom,))
        return n

    def qui(self, cle, maintenant=None):
        if not cle:
            return None
        t0 = maintenant or time.time()
        with self.verrou:  # lecture seule : une clé fausse n'ouvre pas de transaction d'écriture
            v = self.db.execute("SELECT nom, vu FROM volontaires WHERE empreinte=? AND actif=1", (empreinte(cle),)).fetchone()
        if v and t0 - (v["vu"] or 0) >= 60:  # « vu » au plus une fois par minute
            with self.ecrire() as db:
                db.execute("UPDATE volontaires SET vu=? WHERE nom=?", (t0, v["nom"]))
        return v["nom"] if v else None

    # --- tâches ---
    def ajouter_fait(self, db, f):
        sujet, texte, genre = str(f.get("sujet") or "")[:120], str(f.get("texte") or "")[:2000], f.get("type")
        if C.prive(f) or not texte.strip() or genre not in C.TYPES - {"avis", "pub"}:
            return None
        fait = {"theme": qwen_verif.theme_propre(f.get("theme")), "sujet": sujet, "texte": texte, "type": genre}
        cle = hashlib.sha256("\n".join(qwen_verif.mot_pour_mot(fait)).encode()).hexdigest()
        if f.get("categorie") in A.NOMS:  # après la clé : la catégorie ne change pas le doublon
            fait["categorie"] = f["categorie"]
        return db.execute("INSERT OR IGNORE INTO taches(cle, fait, source) VALUES(?,?,?)",
                          (cle, json.dumps(fait, ensure_ascii=False), json.dumps(f.get("source") or {}, ensure_ascii=False)))

    def proposer(self, nom, faits, resultats=None):
        """Faits envoyés par un volontaire (il les a vus et acceptés) : ajoutés à la file, jamais donnés à lui-même.
        Rend le nombre ajouté ; un doublon ou un texte avec une donnée privée est sauté.
        « resultats » (liste) reçoit un mot par fait, dans l'ordre : ajoute, doublon, refuse (définitifs) ou quota (à renvoyer demain)."""
        jour = time.strftime("%Y-%m-%d")
        n = 0
        res = resultats if resultats is not None else []
        with self.ecrire() as db:
            deja = db.execute("SELECT COUNT(*) FROM proposes WHERE auteur=? AND jour=?", (nom, jour)).fetchone()[0]
            place = max(0, self.limites().get(nom, PROPOSES_PAR_JOUR) - deja)
            for i, f in enumerate(faits):
                if i >= place:
                    res.append("quota")
                    continue
                if not isinstance(f, dict) or PRIVE.search(json.dumps(f, ensure_ascii=False)):
                    res.append("refuse")
                    continue
                ajout = self.ajouter_fait(db, {k: f.get(k) for k in ("theme", "sujet", "texte", "type", "categorie")}
                                          | {"source": source_propre(f.get("source"))})
                res.append("refuse" if ajout is None else "doublon" if not ajout.rowcount else "ajoute")
                if ajout is not None and ajout.rowcount:
                    db.execute("INSERT INTO proposes VALUES(?,?,?)", (ajout.lastrowid, nom, jour))
                    if r := reponse_auteur(f):  # contrôlée ensuite par la boucle du chef, comme une réponse reçue
                        db.execute("UPDATE taches SET etat='recu', volontaire=?, reponse=? WHERE id=?", (nom, json.dumps(r, ensure_ascii=False), ajout.lastrowid))
                    n += 1
        return n

    def limites(self):
        """Envois par jour accordés à certains volontaires au-delà de PROPOSES_PAR_JOUR (limites.json, écrit par « limite NOM N »)."""
        try:
            l = json.loads((self.dossier / "limites.json").read_text(encoding="utf-8"))
            return {k: v for k, v in l.items() if isinstance(k, str) and type(v) is int and v >= 0}
        except (OSError, ValueError, AttributeError):
            return {}

    def roles(self):
        """Volontaires dont la clé ne sert qu'à vérifier (roles.json, écrit par « role NOM verifier »)."""
        try:
            l = json.loads((self.dossier / "roles.json").read_text(encoding="utf-8"))
            return {k: v for k, v in l.items() if isinstance(k, str) and v == "verifier"}
        except (OSError, ValueError, AttributeError):
            return {}

    def validee_depuis(self, depuis, maxi=VALIDEE_PAR_ENVOI):
        """Faits validés après le numéro « depuis », dans l'ordre, chacun avec son numéro « n » : la base commune se télécharge par morceaux."""
        with self.verrou:
            return [{**json.loads(t["resultat"]), "n": t["id"]} for t in self.db.execute(
                "SELECT id, resultat FROM taches WHERE etat='valide' AND id>? ORDER BY id LIMIT ?", (depuis, maxi))]

    def importer(self, faits, piege=False, auteur=""):
        """auteur : le volontaire à qui appartiennent ces faits ; il ne les recevra jamais à vérifier."""
        n = 0
        with self.ecrire() as db:
            for f in faits:
                ajout = self.ajouter_fait(db, f)
                if ajout is not None and ajout.rowcount:
                    n += 1
                    if piege:
                        db.execute("INSERT INTO pieges VALUES(?)", (ajout.lastrowid,))
                    elif auteur:  # jour « import » : hors de la limite d'envois par jour
                        db.execute("INSERT INTO proposes VALUES(?,?,'import')", (ajout.lastrowid, auteur))
        return n

    def donner(self, nom, maintenant=None, hasard=random.random):
        """Une tâche pour ce volontaire, ou None. S'il en avait déjà une (logiciel coupé par un jeu), il retrouve la même."""
        t0 = maintenant or time.time()
        with self.ecrire() as db:
            if not self.peut_verifier(db, nom, t0):
                return None
            db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE etat='en_cours' AND echeance<?", (t0,))
            db.execute("UPDATE taches SET etat='abandon' WHERE etat='a_faire' AND essais>=?", (ESSAIS_MAX,))
            t = db.execute("SELECT * FROM taches WHERE etat='en_cours' AND volontaire=?", (nom,)).fetchone()
            jeton = t["jeton"] if t else secrets.token_urlsafe(16)
            deja = t is not None  # redemandée par le même volontaire : ni essai de plus, ni échéance repoussée
            if not t:  # les faits déjà commencés d'abord ; le piège est donné à la place d'un vrai, jamais quand il n'y a rien à faire
                choix = ("SELECT * FROM taches WHERE etat='a_faire' AND " + self.permis +
                         " ORDER BY id IN (SELECT tache FROM avis) DESC, essais, id LIMIT 1")
                t = db.execute(choix.format("NOT IN"), {"nom": nom}).fetchone()
                if t and hasard() < PART_PIEGES:
                    t = db.execute(choix.format("IN"), {"nom": nom}).fetchone() or t
            if not t:
                return None
            if not deja:
                db.execute("UPDATE taches SET etat='en_cours', volontaire=?, jeton=?, echeance=?, essais=essais+1 WHERE id=?",
                           (nom, jeton, t0 + DUREE_PRET_S, t["id"]))
        return {"id": t["id"], "jeton": jeton, "genre": "verifier_fait", "fait": json.loads(t["fait"])}

    def recevoir(self, nom, id_, jeton, reponse):
        """« recu », « deja_recu » (renvoyée après une coupure) ou « trop_tard » (la tâche est repartie à un autre)."""
        with self.ecrire() as db:
            t = db.execute("SELECT * FROM taches WHERE id=? AND volontaire=? AND jeton=?", (id_, nom, jeton)).fetchone()
            if not t:
                return "trop_tard"
            if t["etat"] != "en_cours":
                return "deja_recu"
            db.execute("UPDATE taches SET etat='recu', reponse=?, controles=0, controle_apres=0 WHERE id=?",
                       (json.dumps(reponse, ensure_ascii=False), id_))
        return "recu"

    def rendre(self, nom, id_, jeton):
        """Le volontaire ne peut pas la faire maintenant (recherche web en panne…) : elle repart tout de suite."""
        with self.ecrire() as db:
            return db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL WHERE id=? AND volontaire=? AND jeton=? "
                              "AND etat='en_cours'", (id_, nom, jeton)).rowcount == 1

    def controler_une(self, page=lire_page, maintenant=None):
        """Contrôle une réponse reçue. Faux s'il n'y a rien à contrôler."""
        t0 = maintenant or time.time()
        with self.verrou:
            t = self.db.execute("SELECT * FROM taches WHERE etat='recu' AND controle_apres<=? ORDER BY id LIMIT 1", (t0,)).fetchone()
        if not t:
            return False
        try:
            verdict, detail = controler(json.loads(t["fait"]), json.loads(t["reponse"]), page)  # hors verrou : le web est lent
        except Exception as e:  # noqa: BLE001 — sinon cette tâche resterait en tête pour toujours ; après CONTROLES_MAX essais elle devient un avis « sans »
            verdict, detail = "illisible", {"sens": "sans", "confs": [], "note": f"contrôle impossible : {type(e).__name__}"}
        with self.ecrire() as db:
            if not db.execute("SELECT 1 FROM taches WHERE id=? AND etat='recu' AND jeton IS ? AND controles=? "
                              "AND controle_apres=? AND volontaire IS ?", (t["id"], t["jeton"], t["controles"],
                                                                         t["controle_apres"], t["volontaire"])).fetchone():
                return True
            if verdict == "illisible" and t["controles"] + 1 < CONTROLES_MAX:
                db.execute("UPDATE taches SET controles=controles+1, controle_apres=? WHERE id=?", (t0 + ATTENTE_CONTROLE_S, t["id"]))
            elif verdict == "faux":
                db.execute("INSERT INTO refus VALUES(?,?,?,?)", (t["id"], t["volontaire"], detail, t0))
                db.execute("UPDATE taches SET etat='a_faire', volontaire=NULL, jeton=NULL, reponse=NULL WHERE id=?", (t["id"],))
            else:
                db.execute("INSERT OR IGNORE INTO avis VALUES(?,?,?,?,?,?)", (t["id"], t["volontaire"], detail["sens"],
                           json.dumps(detail["confs"], ensure_ascii=False), detail["note"], t0))
                piege = db.execute("SELECT 1 FROM pieges WHERE tache=?", (t["id"],)).fetchone()
                avis = self.avis(t["id"])
                etat = "a_faire" if piege else self.decision(avis)
                fin = conclusion(json.loads(t["fait"]), json.loads(t["source"]), avis) if etat == "valide" else None
                db.execute("UPDATE taches SET etat=?, resultat=?, volontaire=NULL, jeton=NULL, reponse=NULL, essais=0 WHERE id=?",
                           (etat, json.dumps(fin, ensure_ascii=False) if fin else None, t["id"]))
        return True

    def avis(self, tache):
        """Avis qui comptent : ceux des personnes retirées sont gardés dans la base mais ignorés."""
        with self.verrou:
            return [{**dict(a), "confs": json.loads(a["confs"])} for a in self.db.execute(
                "SELECT volontaire, sens, confs, note FROM avis WHERE tache=? AND volontaire IN (SELECT nom FROM volontaires WHERE actif=1) "
                "ORDER BY quand, rowid", (tache,))]

    def a_trancher(self):
        with self.verrou:
            return [{"numero": t["id"], "fait": json.loads(t["fait"]), "avis": self.avis(t["id"])}
                    for t in self.db.execute("SELECT * FROM taches WHERE etat='equipe' ORDER BY id").fetchall()]

    def trancher(self, tache, decision):
        if decision not in ("valide", "refuse"):
            raise ValueError("décision : valide ou refuse")
        with self.ecrire() as db:
            t = db.execute("SELECT * FROM taches WHERE id=? AND etat='equipe'", (tache,)).fetchone()
            if not t:
                raise ValueError("ce fait n'attend pas l'équipe")
            avis = [a for a in self.avis(tache) if a["sens"] == "pour"]
            fin = conclusion(json.loads(t["fait"]), json.loads(t["source"]), avis)
            if decision == "valide" and (len(avis) < self.minimum_equipe or not fin["preuve"]):
                raise ValueError("Il manque des preuves confirmées pour accepter cette information.")
            fin["note"] = f"Tranché par l'équipe. {fin['note']}"[:600]
            db.execute("UPDATE taches SET etat=?, resultat=? WHERE id=?", (decision, json.dumps(fin, ensure_ascii=False), tache))

    def relancer(self):
        with self.ecrire() as db:
            return db.execute("UPDATE taches SET etat='a_faire', essais=0 WHERE etat='abandon'").rowcount

    def validee(self):
        with self.verrou:
            return [json.loads(t["resultat"]) for t in self.db.execute("SELECT resultat FROM taches WHERE etat='valide' ORDER BY id")]

    def preuves_auteur(self, nom, faits):
        """Preuves de la personne pour ses faits déjà dans la file (partagés avant la 0.8.2). Rend le nombre mis à contrôler."""
        n = 0
        with self.ecrire() as db:
            for f in faits:
                if not (r := reponse_auteur(f)):
                    continue
                cle = hashlib.sha256("\n".join(qwen_verif.mot_pour_mot(f)).encode()).hexdigest()
                n += db.execute("UPDATE taches SET etat='recu', volontaire=?, reponse=?, controles=0, controle_apres=0 WHERE cle=? AND etat='a_faire' "
                                "AND id IN (SELECT tache FROM proposes WHERE auteur=?) AND id NOT IN (SELECT tache FROM avis WHERE volontaire=?)",
                                (nom, json.dumps(r, ensure_ascii=False), cle, nom, nom)).rowcount
        return n

    def votes_site(self, votes, alias=None):
        """Avis donnés à la main sur le site (« C'est juste » / « C'est faux »), relus depuis son votes.jsonl.
        Chaque personne du site devient le volontaire « site-NOM », sauf alias (la personne qui a partagé ces faits) ;
        jamais d'avis sur son propre fait ni sur un piège ; relire deux fois le même fichier ne compte rien en double.
        Rend le nombre d'avis ajoutés."""
        alias, n = alias or {}, 0
        for v in votes:
            try:
                nom = alias.get(v["nom"]) or "site-" + re.sub(r"[^\w-]", "", str(v["nom"]))[:35]
                tache, sens = int(v["id"][1:]), v["sens"]
                if not v["id"].startswith("C") or sens not in ("pour", "contre") or nom == "site-":
                    continue
            except (KeyError, TypeError, ValueError):
                continue
            with self.verrou:
                connu = self.db.execute("SELECT 1 FROM volontaires WHERE nom=?", (nom,)).fetchone()
            if not connu:
                self.inviter(nom)  # sa clé n'est jamais donnée : il ne passe que par le site
            with self.ecrire() as db:
                t = db.execute("SELECT * FROM taches WHERE id=? AND etat='a_faire' AND id NOT IN (SELECT tache FROM pieges) "
                               "AND id NOT IN (SELECT tache FROM proposes WHERE auteur=?)", (tache, nom)).fetchone()
                if not t or not db.execute("INSERT OR IGNORE INTO avis VALUES(?,?,?,?,?,?)", (tache, nom, sens, "[]",
                                           "Vérifié à la main sur le site.", time.time())).rowcount:
                    continue
                n += 1
                avis = self.avis(tache)
                etat = self.decision(avis)
                fin = conclusion(json.loads(t["fait"]), json.loads(t["source"]), avis) if etat == "valide" else None
                db.execute("UPDATE taches SET etat=?, resultat=? WHERE id=?", (etat, json.dumps(fin, ensure_ascii=False) if fin else None, tache))
        return n

    def ranger(self, faits):
        """Donne leur catégorie aux faits déjà là qui n'en ont pas (importés avant la 0.8.1). Rend le nombre rangé."""
        n = 0
        with self.ecrire() as db:
            for f in faits:
                if f.get("categorie") not in A.NOMS or f["categorie"] == "divers":
                    continue
                cle = hashlib.sha256("\n".join(qwen_verif.mot_pour_mot(f)).encode()).hexdigest()
                t = db.execute("SELECT id, fait FROM taches WHERE cle=?", (cle,)).fetchone()
                if t and "categorie" not in (fait := json.loads(t["fait"])):
                    db.execute("UPDATE taches SET fait=? WHERE id=?", (json.dumps({**fait, "categorie": f["categorie"]}, ensure_ascii=False), t["id"]))
                    n += 1
        return n

    def pour_site(self):
        """Faits pour le site en lecture seule : les validés, puis ceux qui attendent encore (statut « en_attente »,
        avec la page déjà relue par le chef s'il y en a une, pour que les personnes invitées puissent vérifier).
        Numéros « C… » : deux personnes peuvent avoir le même numéro F chez elles. Les pièges et les faits écartés ne sortent pas."""
        with self.verrou:
            lignes = self.db.execute("SELECT id, etat, fait, source, resultat FROM taches WHERE etat NOT IN ('refuse','abandon','sans_preuve') "
                                     "AND id NOT IN (SELECT tache FROM pieges) ORDER BY id").fetchall()
            pages = {}
            for a in self.db.execute("SELECT tache, confs FROM avis WHERE sens='pour' ORDER BY quand"):
                for c in json.loads(a["confs"]):
                    pages.setdefault(a["tache"], c[0])
        return [{**json.loads(t["resultat"]), "id": f"C{t['id']}"} if t["etat"] == "valide" else
                {**json.loads(t["fait"]), "source": json.loads(t["source"]), "id": f"C{t['id']}", "statut": "en_attente", "preuve": pages.get(t["id"], "")}
                for t in lignes]

    def a_valider(self):
        """Faits qui ont au moins un avis et attendent la suite. À part, jamais mélangés à la base validée."""
        with self.verrou:
            return [{**conclusion(json.loads(t["fait"]), json.loads(t["source"]), avis), "avis": len(avis), "attend": "l'équipe" if t["etat"] == "equipe" else "d'autres personnes"}
                    for t in self.db.execute("SELECT * FROM taches WHERE etat IN ('a_faire','en_cours','recu','equipe') AND id NOT IN "
                                             "(SELECT tache FROM pieges) ORDER BY id").fetchall() if (avis := self.avis(t["id"]))]

    def volontaires(self):
        """Pour l'équipe seulement, jamais envoyé sur le réseau : un volontaire ne doit pas savoir qu'il a eu un piège."""
        with self.verrou:
            return [dict(v) for v in self.db.execute(
                "SELECT nom, actif, (SELECT COUNT(*) FROM avis WHERE volontaire=nom AND tache NOT IN (SELECT tache FROM pieges)) avis, "
                "(SELECT COUNT(*) FROM refus WHERE volontaire=nom) preuves_inventees, "
                "(SELECT COUNT(*) FROM avis WHERE volontaire=nom AND tache IN (SELECT tache FROM pieges)) pieges_recus, "
                "(SELECT COUNT(*) FROM avis WHERE volontaire=nom AND sens='pour' AND tache IN (SELECT tache FROM pieges)) pieges_rates "
                "FROM volontaires ORDER BY nom")]

    def pour(self, nom):
        """Nombre de vraies tâches que ce volontaire peut faire maintenant."""
        with self.verrou:
            t0 = time.time()
            if not self.peut_verifier(self.db, nom, t0):
                return 0
            return self.db.execute("SELECT COUNT(*) FROM taches WHERE (etat='a_faire' OR etat='en_cours' AND (volontaire=:nom OR echeance<:t)) AND "
                                   + self.permis.format("NOT IN"), {"nom": nom, "t": t0}).fetchone()[0]

    def etat(self):
        with self.verrou:
            taches = {e: 0 for e in ("a_faire", "en_cours", "recu", "valide", "sans_preuve", "equipe", "refuse", "abandon")}
            taches.update(self.db.execute("SELECT etat, COUNT(*) FROM taches WHERE id NOT IN (SELECT tache FROM pieges) GROUP BY etat").fetchall())
            return {"taches": taches, "refus": self.db.execute("SELECT COUNT(*) FROM refus").fetchone()[0],
                    "volontaires": self.db.execute("SELECT COUNT(*) FROM volontaires WHERE actif=1").fetchone()[0],
                    "actifs_10_min": self.db.execute("SELECT COUNT(*) FROM volontaires WHERE actif=1 AND vu>?", (time.time() - 600,)).fetchone()[0]}


# ---------- réseau ----------
class Compteur:
    """Demandes par adresse sur la dernière minute ; au plus « adresses » adresses gardées (la plus ancienne part)."""
    def __init__(self, maxi, adresses=10_000):
        self.maxi, self.adresses, self.vus, self.verrou = maxi, adresses, {}, threading.Lock()

    def plein(self, adresse, t=None):
        t = time.time() if t is None else t
        with self.verrou:
            return sum(x > t - 60 for x in self.vus.get(adresse, ())) >= self.maxi

    def accepte(self, adresse, t=None):
        t = time.time() if t is None else t
        with self.verrou:
            q = [x for x in self.vus.pop(adresse, []) if x > t - 60]  # pop puis remise : l'ordre du dictionnaire suit l'activité
            if len(self.vus) >= self.adresses:
                del self.vus[next(iter(self.vus))]
            ok = len(q) < self.maxi
            self.vus[adresse] = q + [t] if ok else q
            return ok


def cle_adresse(a):
    """IPv6 comptée par préfixe /64 (une machine en a des milliards), IPv4 telle quelle."""
    try:
        ip = ipaddress.ip_address(a.split("%")[0])
    except ValueError:
        return a[:64]
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


class Serveur(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, *a, **k):
        self.places = threading.BoundedSemaphore(CONNEXIONS_MAX)  # un fil par connexion, mais plafonné
        super().__init__(*a, **k)

    def process_request(self, demande, adresse):
        if self.places.acquire(blocking=False):
            try:
                return super().process_request(demande, adresse)
            except BaseException:
                self.places.release()  # le fil n'a pas démarré : sans cela la place resterait prise
                raise
        try:
            demande.settimeout(1)
            demande.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        except OSError:
            pass
        self.shutdown_request(demande)

    def process_request_thread(self, demande, adresse):
        try:
            super().process_request_thread(demande, adresse)
        finally:
            self.places.release()


def serveur(chef, ip="127.0.0.1", port=PORT):
    lectures, lectures_toutes, echecs = Compteur(LECTURES_PAR_MINUTE), Compteur(LECTURES_GLOBALES_PAR_MINUTE), Compteur(ECHECS_PAR_MINUTE)

    class Porte(BaseHTTPRequestHandler):
        timeout = 30  # une connexion qui n'envoie rien est coupée

        def repondre(self, code, d):
            corps = json.dumps(d, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def do_POST(self):
            adresse = self.client_address[0]
            if adresse in ("127.0.0.1", "::1"):  # derrière Caddy : la vraie adresse est la dernière de X-Forwarded-For
                adresse = self.headers.get("X-Forwarded-For", adresse).split(",")[-1].strip()
            adresse = cle_adresse(adresse)
            if self.path == "/lecture":  # base validée, en lecture seule et sans clé : Argoveil la lit sans invitation
                if not (lectures.accepte(adresse) and lectures_toutes.accepte("*")):
                    return self.repondre(429, {"erreur": "trop de demandes, réessaie dans une minute"})
                try:
                    taille = int(self.headers.get("Content-Length", ""))
                    depuis = json.loads(self.rfile.read(taille) or b"{}").get("depuis", 0) if 0 <= taille <= 200 else None
                    if type(depuis) is not int or not 0 <= depuis < 2**63:
                        raise ValueError("depuis")
                except (ValueError, AttributeError, RecursionError):
                    return self.repondre(400, {"erreur": "envoi refusé"})
                lot = chef.validee_depuis(depuis)  # le numéro du dernier fait suit même s'il est écarté, sinon la lecture tournerait en rond
                return self.repondre(200, {"faits": publics(lot)})
            if echecs.plein(adresse):
                return self.repondre(429, {"erreur": "trop d'essais, réessaie dans une minute"})
            entete = self.headers.get("Authorization", "")
            nom = chef.qui(entete[7:] if entete.startswith("Bearer ") else "")  # préfixe exact, sans espace ni casse en trop
            if not nom:
                echecs.accepte(adresse)
                return self.repondre(401, {"erreur": "clé refusée"})
            if nom in chef.roles() and self.path not in ("/etat", "/tache", "/rendre", "/reponse", "/validee"):
                return self.repondre(403, {"erreur": "cette clé sert seulement à vérifier"})
            try:
                taille = int(self.headers.get("Content-Length", ""))
                if not 0 <= taille <= CORPS_MAX:
                    return self.repondre(413, {"erreur": "envoi trop gros"})
                d = json.loads(self.rfile.read(taille) or b"{}")
                if self.path == "/tache":
                    return self.repondre(200, {"tache": chef.donner(nom)})
                if self.path == "/etat":
                    return self.repondre(200, {**chef.etat(), "pour_toi": chef.pour(nom)})
                if self.path == "/proposer":
                    faits = d["faits"]
                    if not isinstance(faits, list) or len(faits) > PROPOSES_PAR_ENVOI:
                        raise ValueError("liste de faits")
                    resultats = []
                    return self.repondre(200, {"ajoutes": chef.proposer(nom, faits, resultats), "resultats": resultats})  # « ajoutes » pour les anciens PC
                if self.path == "/validee":
                    depuis = d.get("depuis", 0)
                    if type(depuis) is not int or not 0 <= depuis < 2**63:
                        raise ValueError("depuis")
                    return self.repondre(200, {"faits": publics(chef.validee_depuis(depuis))})
                if self.path not in ("/reponse", "/rendre"):
                    return self.repondre(404, {"erreur": "inconnu"})
                id_, jeton = d["id"], d["jeton"]
                if type(id_) is not int or not 0 < id_ < 2**63 or not isinstance(jeton, str):
                    raise ValueError("tâche mal désignée")
                if self.path == "/rendre":
                    return self.repondre(200, {"rendue": chef.rendre(nom, id_, jeton)})
                return self.repondre(200, {"resultat": chef.recevoir(nom, id_, jeton, lire_reponse(d))})
            except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
                return self.repondre(400, {"erreur": f"envoi refusé : {type(e).__name__}"})

        def log_message(self, *a):
            pass

    return Serveur((ip, port), Porte)


def servir(chef, ip="127.0.0.1", port=PORT):
    s = serveur(chef, ip, port)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f"Chef d'orchestre prêt sur {ip}:{port} (Ctrl+C pour arrêter)", flush=True)
    try:
        while True:
            try:
                rien = not chef.controler_une()
            except Exception as e:  # noqa: BLE001 — une réponse bizarre ne doit pas arrêter le contrôle des autres
                print(f"contrôle impossible : {type(e).__name__} {e}", flush=True)
                rien = True
            if rien:
                time.sleep(2)
    except KeyboardInterrupt:
        s.shutdown()


# ---------- test ----------
def test():
    import tempfile
    page = "La commande /plugins affiche la liste des plugins du serveur. Le port par défaut est 25565 partout."
    lire = lambda url: page  # noqa: E731
    f1 = {"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre", "source": {"video": "v1"}}
    f2 = {**f1, "sujet": "Plugins", "texte": "La commande /plugins affiche la liste.", "type": "astuce"}
    bonne = lire_reponse({"preuves": [{"url": "https://minecraft.wiki/w/Server", "citation": "Le port par défaut est 25565 partout."}]})
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows garde parfois chef.sqlite un instant
    c = Chef(d.name)
    for nom in ("bob", "zoe"):
        c.inviter(nom)
    try:
        assert c.importer([f1, f1, {**f1, "texte": "LE PORT  par défaut est 25565."}, f2, {**f2, "type": "pub"}, {**f2, "texte": ""},
                           {**f2, "texte": "Tiré d'un document.", "source": {"document_prive": True}}]) == 2
        assert C.site("https://www.exemple.com:443/a") == C.site("https://exemple.com/b")
        cle = c.inviter("ana")
        assert c.qui(cle) == "ana" and c.qui("fausse") is None and cle.encode() not in (c.dossier / "chef.sqlite").read_bytes()
        a, b = c.donner("ana"), c.donner("bob")
        assert a["id"] != b["id"] and "source" not in a["fait"] and c.donner("zoe") is None  # jamais la même à deux personnes
        assert c.donner("ana") == a  # logiciel coupé puis relancé : même tâche, même jeton
        avant = tuple(c.db.execute("SELECT essais, echeance FROM taches WHERE id=?", (a["id"],)).fetchone())
        assert c.donner("ana", time.time() + 500) == a and tuple(c.db.execute("SELECT essais, echeance FROM taches WHERE id=?", (a["id"],)).fetchone()) == avant
        n = c.db.total_changes  # clé fausse ou « vu » récent : aucune écriture
        assert c.qui("fausse") is None and c.qui(cle) == "ana" and c.qui(cle) == "ana" and c.db.total_changes == n
        # réponse envoyée deux fois : comptée une fois
        assert c.recevoir("ana", a["id"], a["jeton"], bonne) == "recu" and c.recevoir("ana", a["id"], a["jeton"], bonne) == "deja_recu"
        assert c.recevoir("bob", a["id"], a["jeton"], bonne) == "trop_tard"  # le jeton d'un autre ne sert à rien
        assert c.controler_une(lire) and not c.controler_une(lire)
        assert [(x["statut"], x["avis"], x["source"]["video"]) for x in c.a_valider()] == [("verifie", 1, "v1")] and not c.validee()
        assert c.donner("ana") is None and c.pour("ana") == 0  # jamais ses propres faits
        c.db.execute("UPDATE taches SET etat='valide' WHERE id=?", (a["id"],))  # rangé : la suite du test porte sur l'autre fait
        # PC éteint : la tâche repart à un autre, la réponse tardive est refusée
        plus_tard = time.time() + DUREE_PRET_S + 1
        z = c.donner("zoe", plus_tard)
        assert z["id"] == b["id"] and z["jeton"] != b["jeton"] and c.recevoir("bob", b["id"], b["jeton"], bonne) == "trop_tard"
        # preuve inventée : refusée, et pas redonnée à la même personne
        inventee = lire_reponse({"preuves": [{"url": "https://minecraft.wiki/x", "citation": "Cette phrase n'est pas dans la page."}]})
        assert c.recevoir("zoe", z["id"], z["jeton"], inventee) == "recu" and c.controler_une(lire)
        assert c.donner("zoe") is None and c.etat()["refus"] == 1
        b = c.donner("bob")
        assert c.rendre("bob", b["id"], b["jeton"]) and not c.rendre("bob", b["id"], b["jeton"])
        # redémarrage du chef : rien n'est perdu
        b = c.donner("bob")
        c.db.close()
        c = Chef(d.name)
        assert c.etat()["taches"] == {"a_faire": 0, "en_cours": 1, "recu": 0, "valide": 1, "sans_preuve": 0, "equipe": 0, "refuse": 0, "abandon": 0}

        def panne(url):
            raise OSError("site en panne")
        c.recevoir("bob", b["id"], b["jeton"], bonne)
        t = time.time()
        for i in range(CONTROLES_MAX):  # page illisible ici : on réessaie, puis la preuve ne compte pas
            assert c.etat()["taches"]["recu"] == 1 and c.controler_une(panne, t + i * (ATTENTE_CONTROLE_S + 1))
        assert c.a_valider()[-1]["statut"] == "non_verifie"
        # tâche qui fait planter à chaque fois : abandon visible, puis relance
        c.importer([{**f1, "texte": "Un autre réglage vaut 12."}])
        for _ in range(ESSAIS_MAX):
            u = c.donner("bob")
            assert u and c.rendre("bob", u["id"], u["jeton"])
        assert c.donner("bob") is None
        assert c.etat()["taches"]["abandon"] == 1 and c.relancer() == 1 and c.donner("bob")
        s = serveur(c, "127.0.0.1", 0)  # port libre choisi par le système, adresse locale seulement
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def poster(entete):
            h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
            h.request("POST", "/etat", b"{}", {"Authorization": entete})
            r = h.getresponse()
            r.read()
            h.close()
            return r.status
        assert poster("Bearer " + cle) == 200 and poster(cle) == 401 and poster("bearer " + cle) == 401 and poster("Bearer  " + cle) == 401
        for _ in range(ECHECS_PAR_MINUTE):
            poster("Bearer fausse")
        assert poster("Bearer " + cle) == 429  # trop d'échecs depuis cette adresse
        s.shutdown()
        s.server_close()
        k = Compteur(1, adresses=3)
        assert cle_adresse("2001:db8:1:2:aaaa::1") == cle_adresse("2001:db8:1:2:bbbb::2") != cle_adresse("2001:db8:1:3::1") and cle_adresse("::ffff:1.2.3.4") == "1.2.3.4"
        assert all(k.accepte(x, 0) for x in "abcd") and len(k.vus) == 3 and not k.accepte("d", 1) and k.plein("d", 1)
        assert source_propre({"video": "v", "url": "javascript:x", "minutage": "x" * 301, "autre": "y"}) == {"video": "v"} and source_propre("x") == {}
        assert source_propre({"url": "https://youtu.be/a"}) == {"url": "https://youtu.be/a"}
        assert publics([{"n": 1, "texte": "ok", "note": "interne", "x": 1}, {"n": 2, "texte": "écris à moi" + "@exemple.fr"}]) == [{"n": 1, "texte": "ok", "note": "interne"}, {"n": 2, "ecarte": True}]  # la note porte la citation de la preuve
        assert publics([{"n": 3, "texte": "ok", "note": "écris à moi" + "@exemple.fr"}]) == [{"n": 3, "texte": "ok"}]  # note privée retirée, fait gardé
        assert c.retirer("ana") == 1 and c.qui(cle) is None
        # chiffre absent de la page, conflit signalé
        assert controler({**f1, "texte": "Le port est 99."}, bonne, lire)[0] == "faux"
        assert controler(f1, {**bonne, "conflit": True}, lire)[1]["sens"] == "contre"
        for mauvais in ({}, {"preuves": "x"}, {"preuves": [1]}, {"preuves": [{"url": "file:///c:/x", "citation": "a"}]}, {"preuves": [{}] * 9}):
            try:
                lire_reponse(mauvais)
            except ValueError:
                continue
            raise AssertionError(mauvais)
        for url in ("http://127.0.0.1/", "http://localhost/", "http://[::1]/", "http://169.254.169.254/", "http://[::ffff:127.0.0.1]/",
                    "http://10.0.0." + "1/", "http://example.com:8766/", "file:///c:/windows/win.ini", "ftp://example.com/"):
            try:
                lire_page(url)
            except (OSError, ValueError) as e:
                assert any(m in str(e) for m in ("refusé", "refusée")), (url, e)
                continue
            raise AssertionError(url)
        # huit volontaires à la fois : chacun une tâche différente
        c.importer([{**f1, "texte": f"Réglage numéro {i}."} for i in range(8)])
        prises, fils = [], [threading.Thread(target=lambda n=n: prises.append(c.donner(f"v{n}")["id"])) for n in range(8)]
        [x.start() for x in fils], [x.join() for x in fils]
        assert len(set(prises)) == 8
    finally:
        c.db.close()
        d.cleanup()
    test_validation()
    test_audit()
    print("test ok")


def test_audit():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    c = Chef(d.name)
    cles = {n: c.inviter(n) for n in ("ana", "bob")}
    main([d.name, "role", "bob", "verifier"])
    assert c.roles() == {"bob": "verifier"}
    s = serveur(c, "127.0.0.1", 0)
    threading.Thread(target=s.serve_forever, daemon=True).start()

    def poster(nom, chemin):
        h = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=10)
        h.request("POST", chemin, b'{"faits": []}', {"Authorization": "Bearer " + cles[nom]})
        r = h.getresponse()
        r.read()
        h.close()
        return r.status
    assert [poster("bob", p) for p in ("/etat", "/proposer", "/validee", "/inconnu")] == [200, 403, 200, 403]
    assert poster("ana", "/proposer") == 200
    main([d.name, "role", "bob", "tout"])
    assert c.roles() == {} and poster("bob", "/proposer") == 200
    s.shutdown()
    s.server_close()
    # prêt encore valide redemandé au nombre maximal d'essais : renvoyé tel quel
    c.importer([{"theme": "x", "sujet": "S", "texte": "Un fait à vérifier.", "type": "chiffre"}])
    t = c.donner("bob")
    c.db.execute("UPDATE taches SET essais=?", (ESSAIS_MAX,))
    assert c.donner("bob") == t
    c.db.close()
    d.cleanup()


def test_validation():
    import tempfile
    phrase = "Le port par défaut est 25565 partout."
    off, rec, rec2, autre, autre2 = ("https://minecraft.wiki/a", "https://github.com/a", "https://modrinth.com/a", "https://blog.example/a", "https://site.example/a")
    noms = ["ana", "bob", "zoe", "leo", "mia", "tom"]

    def jouer(*avis, texte="Le port par défaut est 25565."):
        """Un fait, un avis par personne : un lien (pour), « sans » ou « contre ». Renvoie (état, fait, chef, dossier)."""
        d = tempfile.TemporaryDirectory()
        c = Chef(d.name)
        [c.inviter(n) for n in noms]
        c.importer([{"theme": "x", "sujet": "Port", "texte": texte, "type": "chiffre", "source": {"video": "v"}}])
        for nom, a in zip(noms, avis):
            t = c.donner(nom)
            assert t, f"plus rien à donner avant l'avis de {nom} : {c.etat()}"
            assert set(t) == {"id", "jeton", "genre", "fait"} and set(t["fait"]) == {"theme", "sujet", "texte", "type"}  # avis des autres caché
            preuves = [{"url": a, "citation": phrase}] if a.startswith("http") else []
            assert c.recevoir(nom, t["id"], t["jeton"], lire_reponse({"preuves": preuves, "conflit": a == "contre"})) == "recu"
            assert c.controler_une(lambda url: phrase)
        etat = c.db.execute("SELECT etat FROM taches").fetchone()[0]
        return etat, c, d

    def finir(c, d):
        c.db.close()
        d.cleanup()
    for avis, attendu, statut in (
            ((off,), "a_faire", None), ((off, off), "valide", "verifie"), ((rec, off), "valide", "verifie"), ((off, "sans"), "a_faire", None),
            ((off, "sans", rec), "valide", "verifie"), ((rec, rec2), "a_faire", None), ((rec, rec, rec2), "valide", "verifie"),
            ((rec, rec2, rec2), "a_faire", None),  # les deux autres personnes ont la même source
            ((autre, autre, autre2), "valide", "probable"),  # validé par trois personnes, mais le statut reste honnête
            (("sans",), "a_faire", None), (("sans", "sans"), "sans_preuve", None), ((rec, "sans", "sans", "sans"), "a_faire", None),
            ((rec, "sans", "sans", "sans", "sans"), "equipe", None),
            ((off, "contre"), "a_faire", None), ((off, "contre", off), "equipe", None), (("contre", off), "equipe", None)):
        etat, c, d = jouer(*avis)
        assert etat == attendu, (avis, etat)
        v = c.validee()
        assert [f["statut"] for f in v] == ([statut] if statut else []), (avis, v)
        assert not any(n in json.dumps(v) for n in noms)
        finir(c, d)
    # l'équipe tranche
    _, c, d = jouer(off, "contre", off)
    assert c.a_valider()[0]["statut"] == "conflit" and len(c.a_trancher()[0]["avis"]) == 3 and c.donner("tom") is None
    c.trancher(1, "valide")
    assert c.validee()[0]["statut"] == "verifie" and c.validee()[0]["note"].startswith("Tranché") and not c.a_valider()
    finir(c, d)
    for jeu, decision in (((off, "contre", off), "peut-être"), (("contre", "sans"), "valide"), ((off,), "valide")):
        _, c, d = jouer(*jeu)
        try:
            c.trancher(1, decision)
        except ValueError:
            finir(c, d)
            continue
        raise AssertionError((jeu, decision))
    # tricheur retiré : son avis ne compte plus
    _, c, d = jouer(off)
    c.retirer("ana")
    t = c.donner("bob")
    c.recevoir("bob", t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": phrase}]}))
    assert c.controler_une(lambda url: phrase) and c.etat()["taches"]["a_faire"] == 1 and not c.validee()
    finir(c, d)
    # piège : donné comme un vrai fait, jamais rangé, visible de l'équipe seulement
    _, c, d = jouer()
    faux = {"theme": "x", "sujet": "Port", "texte": "Le port par défaut est 25565 et il est impossible à changer.", "type": "chiffre"}
    assert c.importer([faux], piege=True) == 1 and c.etat()["taches"]["a_faire"] == 1 and c.pour("ana") == 1
    assert c.donner("bob", hasard=lambda: 0.5)["fait"]["texte"] != faux["texte"]
    assert c.donner("zoe", hasard=lambda: 0) is None  # rien d'autre à faire : pas de piège donné pour rien
    c.importer([{**faux, "texte": "Un vrai fait de plus."}])
    t = c.donner("ana", hasard=lambda: 0)
    assert t["fait"]["texte"] == faux["texte"] and set(t) == {"id", "jeton", "genre", "fait"}
    c.recevoir("ana", t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": phrase}]}))
    assert c.controler_une(lambda url: phrase) and not c.validee() and not c.a_valider()
    assert [(v["pieges_recus"], v["pieges_rates"]) for v in c.volontaires() if v["nom"] == "ana"] == [(1, 1)]
    assert c.donner("ana", hasard=lambda: 0)["fait"]["texte"] == "Un vrai fait de plus." and "piege" not in json.dumps(c.etat())
    finir(c, d)
    # base d'avant la validation : la réponse déjà contrôlée devient un premier avis
    _, c, d = jouer()
    t = c.donner("ana")
    c.recevoir("ana", t["id"], t["jeton"], lire_reponse({"preuves": [{"url": off, "citation": phrase}]}))
    c.db.execute("UPDATE taches SET etat='fini', resultat='{}'")
    c.db.close()
    c = Chef(d.name)
    assert c.controler_une(lambda url: phrase) and c.a_valider()[0]["avis"] == 1
    finir(c, d)


def test_partage():
    import tempfile
    d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows garde parfois chef.sqlite un instant
    c = Chef(d.name)
    for nom in ("ana", "bob"):
        c.inviter(nom)
    f = {"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre",
         "statut": "verifie", "note": "rien", "source": {"video": "v1", "url": "https://youtu.be/v1", "minutage": "00:01", "autre": "x"}}
    prives = [{**f, "texte": t} for t in ("Écris à moi" + "@exemple.fr.", "Le serveur est en 192." + "168.1.20.", "Dans C:" + "\\Users\\jean\\x.", "Clé ghp_" + "a" * 20)]  # coupés : faux exemples, pas pour la fouille
    r = []
    assert c.proposer("ana", [f, f, "pas un fait", *prives], r) == 1 and c.proposer("ana", [f]) == 0
    assert r == ["ajoute", "doublon", "refuse"] + ["refuse"] * 4, r
    t = json.loads(c.db.execute("SELECT fait, source FROM taches").fetchone()["source"])
    assert t == {"video": "v1", "url": "https://youtu.be/v1", "minutage": "00:01"}
    assert c.donner("ana") is None and c.donner("bob")["fait"]["texte"] == f["texte"]  # jamais son propre fait
    c.db.execute("UPDATE taches SET etat='valide', resultat=?", (json.dumps({"texte": "ok", "statut": "verifie"}),))
    k = Compteur(2)
    assert k.accepte("a", 0) and k.accepte("a", 1) and not k.accepte("a", 2) and k.accepte("b", 2) and k.accepte("a", 61)
    (Path(d.name) / "limites.json").write_text('{"bob": 1, "x": "beaucoup"}', encoding="utf-8")
    assert c.limites() == {"bob": 1}
    r = []
    assert c.proposer("bob", [{**f, "texte": "Un"}, {**f, "texte": "Deux"}], r) == 1 and r == ["ajoute", "quota"] and c.proposer("bob", [{**f, "texte": "Trois"}]) == 0
    c.db.execute("DELETE FROM taches WHERE id IN (SELECT tache FROM proposes WHERE auteur='bob')")
    c.db.execute("DELETE FROM proposes WHERE auteur='bob'")
    v = c.validee_depuis(0)
    assert [x["texte"] for x in v] == ["ok"] and c.validee_depuis(v[-1]["n"]) == []
    assert c.proposer("ana", [{**f, "texte": "Un second fait, pas encore vérifié."}]) == 1
    assert c.ranger([{**f, "texte": "Un second fait, pas encore vérifié.", "categorie": "jeux-video"}]) == 1
    s = c.pour_site()
    assert s[1]["categorie"] == "jeux-video"
    assert [(x["id"], x["statut"], x["texte"]) for x in s] == [("C1", "verifie", "ok"), ("C2", "en_attente", "Un second fait, pas encore vérifié.")] and s[1]["preuve"] == ""  # aucune page relue
    assert c.importer([{**f, "texte": "Un fait importé de chez bob."}], auteur="bob") == 1
    permis = lambda nom: c.db.execute(f"SELECT 1 FROM taches WHERE id=3 AND {PERMIS.format('NOT IN')}", {"nom": nom}).fetchone()  # noqa: E731
    assert not permis("bob") and permis("ana")  # jamais son propre fait importé
    c.db.execute("DELETE FROM taches WHERE id=3")
    c.db.execute("DELETE FROM proposes WHERE tache=3")
    c.db.execute("INSERT INTO pieges VALUES(2)")
    assert len(c.pour_site()) == 1  # un piège ne sort jamais
    # la preuve de la personne qui partage : relue, elle devient son avis « pour »
    phrase = "Le port par défaut du serveur est 25565."
    g = {**f, "texte": "Le port du serveur est 25565.", "preuves": [{"url": "https://minecraft.wiki/serveur", "citation": phrase}]}
    assert c.proposer("bob", [g]) == 1 and c.etat()["taches"]["recu"] == 1
    assert c.controler_une(lambda url: phrase) and [(a["volontaire"], a["sens"]) for a in c.avis(3)] == [("bob", "pour")]
    assert c.etat()["taches"]["a_faire"] == 1  # il faut encore une autre personne
    assert [x["preuve"] for x in c.pour_site() if x["id"] == "C3"] == ["https://minecraft.wiki/serveur"]  # page relue, montrée sur le site
    c.db.execute("UPDATE taches SET etat='a_faire' WHERE id=1")
    vieux = [{**f, "preuves": [{"url": "https://exemple.org/a", "citation": "rien"}]}]
    assert c.preuves_auteur("bob", vieux) == 0 and c.preuves_auteur("ana", [{**vieux[0], "preuves": []}]) == 0
    assert c.preuves_auteur("ana", vieux) == 1 and c.controler_une(lambda url: "page sans la phrase")
    assert c.db.execute("SELECT count(*) FROM refus WHERE volontaire='ana'").fetchone()[0] == 1  # preuve fausse : refusée, le fait reste à faire
    # avis à la main sur le site : fait 3 (preuve officielle de bob) + « juste » de lea = l'équipe relit (plus de validation sans 2e preuve) ; bob par son alias ne compte pas
    votes = [{"nom": "moi", "id": "C3", "sens": "pour"}, {"nom": "lea", "id": "C3", "sens": "pour"}, {"nom": "lea", "id": "C3", "sens": "pour"},
             {"nom": "lea", "id": "C1", "sens": "piraté"}, {"nom": "lea", "id": "X1", "sens": "pour"}]
    assert c.votes_site(votes, {"moi": "bob"}) == 1 and c.votes_site(votes, {"moi": "bob"}) == 0
    assert c.db.execute("SELECT etat FROM taches WHERE id=3").fetchone()[0] == "equipe"
    assert decider([{"sens": "pour", "confs": [["https://a.org", "officielle", ""]]}, {"sens": "pour", "confs": [["https://b.org", "autre", ""]]}]) == "valide"
    assert decider([{"sens": "pour", "confs": []}, {"sens": "pour", "confs": []}, {"sens": "pour", "confs": []}]) == "a_faire"  # trois « juste » sans preuve
    r = _Redir()
    try:
        r.redirect_request(urllib.request.Request("https://minecraft.wiki/a"), None, 302, "", {}, "https://pirate.example/b")
        raise AssertionError("redirection vers un autre site acceptée")
    except urllib.error.HTTPError:
        pass
    c.db.close()
    d.cleanup()


def main(args):
    if args == ["test"]:
        test_partage()
        return test()
    if len(args) < 2:
        raise SystemExit(__doc__)
    chef, ordre, reste = Chef(args[0]), args[1], args[2:]
    if ordre in ("importer", "pieges") and reste:
        p = Path(reste[0])
        faits = C.lire(p) if p.suffix == ".jsonl" else json.loads(p.read_text(encoding="utf-8")).get("faits", [])
        print(f"{chef.importer(faits, ordre == "pieges", reste[1] if len(reste) > 1 else "")} fait(s) ajouté(s) sur {len(faits)}")
    elif ordre == "inviter" and reste:
        adresse = reste[1] if len(reste) > 1 else f"http://127.0.0.1:{PORT}"
        cle = chef.inviter(reste[0])
        fiche = chef.dossier / "invitations" / f"{reste[0]}.json"
        C.ecrire_atomique(fiche, json.dumps({"adresse": adresse, "cle": cle}))
        print(f"Invitation écrite dans {fiche} : à donner seulement à cette personne.")  # la clé n'est jamais affichée
    elif ordre == "retirer" and reste:
        print("retiré" if chef.retirer(reste[0]) else "volontaire inconnu")
    elif ordre == "servir":
        servir(chef, reste[0] if reste else "127.0.0.1", int(reste[1]) if len(reste) > 1 else PORT)
    elif ordre == "etat":
        print(json.dumps({**chef.etat(), "detail_volontaires": chef.volontaires()}, ensure_ascii=False, indent=1))
    elif ordre == "a_trancher":
        print(json.dumps(chef.a_trancher(), ensure_ascii=False, indent=1))
    elif ordre == "trancher" and len(reste) == 2:
        chef.trancher(int(reste[0]), reste[1])
        print("décision enregistrée")
    elif ordre == "exporter":
        for nom, faits in (("validee", chef.validee()), ("a_valider", chef.a_valider())):
            C.ecrire_jsonl(chef.dossier / f"{nom}.jsonl", faits)
            print(f"{nom}.jsonl : {len(faits)} fait(s)")
    elif ordre == "site" and reste:  # puis : site/web.py preparer FICHIER DOSSIER_DU_SITE
        faits = chef.pour_site()
        C.ecrire_jsonl(Path(reste[0]), faits)
        C.ecrire_atomique(Path(reste[0]).parent / A.FICHIER, json.dumps({f["id"]: f["categorie"] for f in faits if f.get("categorie") in A.NOMS}))
        print(f"{reste[0]} : {sum(f['statut'] != 'en_attente' for f in faits)} validé(s), {sum(f['statut'] == 'en_attente' for f in faits)} en attente")
    elif ordre == "preuves" and len(reste) == 2:
        print(f"{chef.preuves_auteur(reste[1], C.lire(Path(reste[0])))} preuve(s) à contrôler ; la boucle du chef les relit")
    elif ordre == "votes" and reste:
        alias = dict(a.split("=", 1) for a in reste[1:] if "=" in a)
        p = Path(reste[0])
        print(f"{chef.votes_site(C.lire(p) if p.is_file() else [], alias)} avis du site ajouté(s)")
    elif ordre == "ranger" and reste:
        print(f"{chef.ranger(C.lire(Path(reste[0])))} fait(s) rangé(s) dans leur catégorie")
    elif ordre == "limite" and len(reste) == 2:
        l = chef.limites()
        l[reste[0]] = int(reste[1])
        C.ecrire_atomique(chef.dossier / "limites.json", json.dumps(l))
        print(f"{reste[0]} : {reste[1]} envoi(s) par jour")
    elif ordre == "role" and len(reste) == 2 and reste[1] in ("verifier", "tout"):
        r = chef.roles()
        r.pop(reste[0], None) if reste[1] == "tout" else r.update({reste[0]: "verifier"})
        C.ecrire_atomique(chef.dossier / "roles.json", json.dumps(r))
        print(f"{reste[0]} : {reste[1]}")
    elif ordre == "relancer":
        print(f"{chef.relancer()} tâche(s) remise(s) en file")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
