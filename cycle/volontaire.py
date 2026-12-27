"""Côté volontaire : demande une tâche au chef d'orchestre, vérifie le fait avec l'IA locale, renvoie les preuves.
Rien ne part sans invitation : il faut CYCLE_DONNEES\\chef.json ({"adresse", "cle"}), écrit par « chef.py inviter ».
Seuls partent des liens de pages publiques, la phrase qui prouve le fait et une courte note.

  python volontaire.py faire [nombre]   fait jusqu'à [nombre] tâches (1 par défaut), s'arrête si le PC sert à autre chose
  python volontaire.py test             contrôle complet avec un vrai chef local, sans IA ni recherche web"""
import contextlib
import ctypes
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE / "cycle"), str(RACINE / "app"), str(RACINE / "chef")]
import mesures  # noqa: E402
import connaissances as C  # noqa: E402
import machine  # noqa: E402
import prives  # noqa: E402
import qwen_tri  # noqa: E402
import qwen_verif  # noqa: E402
import sens  # noqa: E402


LECTURE_MAX = 4_000_000  # un lot de 500 faits (texte 2 000 + note 600 signes chacun) peut dépasser 1 Mo
CODES_REPONSE = ("confirme", "contredit", "introuvable", "preuve_non_publique")  # liste fermée : le chef refuse tout autre code ; « preuve_non_publique » = des pages trouvées, aucune ne peut partir
ECHEANCE_S = 120         # durée totale d'un échange, pas seulement d'une lecture


class Raison(threading.local):
    """Une par fil : plusieurs faits peuvent être vérifiés à la fois."""
    code = panne = note = ""  # note : « [code] texte du fait », pour le suivi à l'écran de ce PC
    attente = None  # faits que le chef peut confier à ce PC ; None = pas demandé

    def __getitem__(self, nom):
        return getattr(self, nom)

    def __setitem__(self, nom, valeur):
        setattr(self, nom, valeur)


raison = Raison()  # pourquoi le dernier « faire » n'a rien pris : un code de chef.RAISONS, jamais un nom de jeu, de fichier ou de compte


def raison_attente(texte):
    """Code de la raison à partir du message montré à la personne (garde.raison_pause, moteur\\astra.py)."""
    for debut, code in (("en dehors des heures", "heures"), ("carte graphique prise", "carte"), ("Codex introuvable", "codex_absent"), ("quota ChatGPT illisible", "quota_illisible"),
                        ("Codex n'est pas connecté", "codex_deconnecte"), ("il reste", "quota"), ("plus de quota", "quota"), ("erreur de Codex", "codex_erreur"), ("ChatGPT n'a pas répondu", "codex_erreur")):
        if texte.startswith(debut):
            return code
    return "pause" if texte.startswith(("pause demandée", "jeu lancé", "programme choisi", "plein écran")) else "autre"


class SansRedirection(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):  # la clé ne doit pas suivre vers une autre adresse
        return None


class Client:
    def __init__(self, adresse, cle, profil="complet", delai=30):
        u = urlparse(adresse)
        if u.scheme != "https" and not (u.scheme == "http" and maison(u.hostname)):
            raise ValueError("adresse du chef : https obligatoire hors de la maison")
        self.adresse, self.cle, self.profil, self.delai = adresse.rstrip("/"), cle, profil, delai
        self.ouvreur = urllib.request.build_opener(SansRedirection)

    @C.reponse_du_site()
    def envoyer(self, chemin, **d):
        if self.profil != "complet" and chemin in ("/tache", "/etat"):
            d["profil"] = self.profil  # le chef ne donne qu'un travail de texte à un PC sans carte graphique
        req = urllib.request.Request(self.adresse + chemin, json.dumps(d).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.cle}"})
        fin, brut = time.monotonic() + ECHEANCE_S, b""
        with self.ouvreur.open(req, timeout=self.delai) as r:
            while len(brut) <= LECTURE_MAX and (bloc := r.read1(65536)):
                brut += bloc
                if time.monotonic() > fin:  # un chef qui goutte-à-goutte ne bloque pas le passage (seuil vérifié à chaque bloc)
                    raise OSError("réponse trop lente")
        if len(brut) > LECTURE_MAX:
            raise OSError("réponse trop grosse")
        return json.loads(brut)


def maison(hote):
    return hote in ("localhost", "127.0.0.1", "::1")  # une IP privée du réseau ne passe pas : le http en clair reste sur ce PC


def verifier(serveur, fait, sites=(), pages=()):
    """Réponse à envoyer au chef, ou None si la recherche web est en panne (la tâche est alors rendue)."""
    garder = lambda u: C.url_partageable(u) and not deja_prouve(u, sites)  # noqa: E731 — une page d'un site inconnu ne pourra jamais partir : ne pas la lire
    lire = lambda **k: qwen_verif.chercher_preuves(serveur, {**fait, "statut": "non_verifie", "preuve": "", "note": ""}, fait, confs, contre_out=contre, garder=garder, contres=contres, **k)  # noqa: E731
    contres = []  # contradictions lues : gardées de la page préparée à la recherche web
    confs, contre = [], []  # rempli par chercher_preuves : (lien, niveau, « … Citation : « phrase » »), et la page qui contredit vraiment (lien, niveau, note, extrait)
    with qwen_verif.qwen_doc.tache_commune():  # jamais de lecteur de PDF sur un document trouvé sur le web
        s = lire(pages=pages) if (pages := [u for u in pages if isinstance(u, str) and garder(u)][:2]) else None  # préparées par le chef : si elles tranchent, aucune recherche web
        if not s or s["statut"] not in ("verifie", "conflit"):
            s = lire()
    if s["note"].startswith("Recherche web impossible"):
        raison["panne"] = "web"
        return None
    # Ni note libre ni texte de l'IA : un code de la liste fermée CODES_REPONSE. Les citations qui CONFIRMENT (« preuves ») et celles qui CONTREDISENT (« preuves_contre » : seulement la page que
    # qwen_verif retient en conflit) partent séparément, jamais ensemble. Seule une PAGE (jamais une vidéo) d'un site connu, publication confirmée, peut servir ; « conflit » reste pour les chefs qui ne lisent pas encore « code ».
    def publiques(liste):
        return [{"url": C.url_partageable(u), "citation": m[1]} for u, note in liste if (m := re.search(r"Citation : « (.*) »$", note, re.S)) and C.url_partageable(u)
                and C.page_preuve_confirmee(C.url_partageable(u)) == "public"]  # l'adresse qui part est l'adresse nettoyée : ni fragment ni paramètre inconnu
    if s["statut"] == "conflit":
        contre_ok = publiques([(u, note) for u, _, note, *_ in contre])
        return {"code": "contredit" if contre_ok else "preuve_non_publique" if contre or confs else "introuvable", "preuves": [], "preuves_contre": contre_ok[:1], "conflit": bool(contre_ok)}
    pour = publiques([(u, note) for u, _, note in confs])
    return {"code": "confirme" if pour else "preuve_non_publique" if confs else "introuvable", "preuves": pour[:4], "preuves_contre": [], "conflit": False}


def deja_prouve(url, sites):
    """La page est sur un site qui a déjà prouvé ce fait : une seconde preuve de là ne compterait pas."""
    return any(isinstance(s, str) and f".{C.site(url)}".endswith("." + s) for s in sites)


OCCUPE_S = 3
_source = threading.Lock()  # le chef n'accepte qu'un appel /source_publique à la fois par clé


def sources_publiques(client, reponse):
    """Même flux que les propositions : chaque citation (confirme ou contre) passe par /source_publique (adresse + empreinte + longueur, jamais le texte) ; le chef relit la page lui-même.
    Rend la réponse réduite aux pages « publiques », ou None si l'une doit être retentée (« a_retenter ») ou si le chef ne répond pas : la tâche est alors rendue et attend. Une page « refus » ne part pas."""
    import commune
    pages = [{"url": p["url"], "empreinte": C.empreinte_passage(p["citation"]), "longueur": len(C.passage_normal(p["citation"]))}
             for p in (*reponse["preuves"], *reponse["preuves_contre"]) if 20 <= len(C.passage_normal(p["citation"])) <= 2000]
    try:
        with _source:
            for essai in range(4):
                try:
                    etats = commune.pages_publiques(client, pages) if pages else {}
                    break
                except urllib.error.HTTPError as e:
                    if e.code != 429 or essai == 3:
                        raise
                    time.sleep(OCCUPE_S)  # d'autres machines au même moment : la réponse de l'IA n'est pas jetée pour ça
    except OSError as e:
        raison["panne"] = "limite" if getattr(e, "code", 0) == 429 else "serveur"
        return None
    cles = {(p["url"], p["empreinte"]): etats.get((p["url"], p["empreinte"])) for p in pages}
    if "a_retenter" in cles.values():
        raison["panne"] = "page"  # une page que le chef n'a pas pu lire : ce fait seulement, ce PC va bien
        return None
    garde = lambda l: [p for p in l if cles.get((p["url"], C.empreinte_passage(p["citation"]))) == "publique"]  # noqa: E731
    pour, contre = garde(reponse["preuves"]), garde(reponse["preuves_contre"])
    if reponse["code"] == "contredit":
        return {**reponse, "preuves_contre": contre, "code": "contredit" if contre else "preuve_non_publique", "conflit": bool(contre)}
    return {**reponse, "preuves": pour, "code": "confirme" if pour else "preuve_non_publique" if reponse["preuves"] else reponse["code"]}


_prise = threading.Lock()


def faire_une(client, serveur, modele="petit", tenus=None):
    """« rien », « rendue », ou la réponse du chef : « recu », « deja_recu », « trop_tard ».
    « modele » : « petit » (Qwen3-4B au processeur) ou « fort » (carte graphique, ChatGPT), annoncé au chef : un avis « petit » prépare, il ne valide jamais seul. Par défaut « petit » : dans le doute, le plus prudent.
    tenus : ensemble partagé par plusieurs fils, comme prives.faire_un."""
    raison["panne"] = ""  # cause d'une tâche rendue, un code de chef.PANNES
    with _prise:
        t = client.envoyer("/tache", **({} if tenus is None else {"tenus": sorted(tenus)}))["tache"]
        if not t or t["id"] in (tenus or ()):
            return "rien"
        if tenus is not None:
            tenus.add(t["id"])
    try:
        return _faire(client, serveur, modele, t)
    except BaseException as e:  # quota ChatGPT fini, IA en panne : le fait repart tout de suite à un autre PC
        with contextlib.suppress(OSError, ValueError):
            client.envoyer("/rendre", id=t["id"], jeton=t["jeton"], panne="ia" if getattr(e, "cause", "") == "codex" else "")
        raise
    finally:
        with _prise:
            (tenus or set()).discard(t["id"])


def _faire(client, serveur, modele, t):
    raison["note"] = f"[rendue] {t['fait'].get('texte', '')}"
    with mesures.chrono("fait rendu") as m:
        reponse = verifier(serveur, t["fait"], t.get("sites") or (), t.get("pages") or ()) if t.get("genre") == "verifier_fait" else None
        if reponse is not None:
            reponse = sources_publiques(client, reponse)
        if reponse is None:
            client.envoyer("/rendre", id=t["id"], jeton=t["jeton"], panne=raison["panne"])
            return "rendue"
        m["cle"] = "fait vérifié"
        resultat = client.envoyer("/reponse", id=t["id"], jeton=t["jeton"], modele=modele, **reponse)["resultat"]
        raison["note"] = f"[{reponse['code']}] {t['fait'].get('texte', '')}"  # après l'envoi : jamais « confirmé » à l'écran si le serveur n'a rien reçu
        return resultat


def relire(client, serveur):
    """Relit des preuves déjà trouvées par un autre PC sur une doc officielle : la phrase dit-elle tout le fait ? Rend le nombre de faits relus.
    149 faits étiquetés à la main (24/12/2026) : 77 bons gardés sur 124, 2 mauvais passés sur 25 ; un second lecteur, plus sévère, en trouve quelques-uns de plus. Pas avec ChatGPT : pas mesuré.
    Un raté ici n'empêche jamais la vérification normale, qui suit : l'IA ou le réseau en panne s'y verra."""
    import garde
    if serveur == qwen_tri.astra_texte.URL:
        return 0
    avis = []
    try:
        for f in client.envoyer("/relire", modele="fort")["faits"]:  # clé inscrite ou ancien chef : refusé, rien à relire
            if garde.raison_pause(C.reglages()):
                break
            try:
                lit = lambda: qwen_verif.contredire(serveur, f["texte"], f["url"], f["citation"])  # noqa: B023, E731
                verdict = lit() or lit()  # illisible : un second essai, puis « non », sinon ce fait reviendrait à chaque passage
            except OSError as e:
                if qwen_verif.moteur_tombe(e):
                    break  # les réponses déjà faites partent quand même
                continue  # trop lent ou refusé : ce fait seulement, il reviendra
            avis.append({"id": f["id"], "preuve": f["preuve"], "tout": verdict == "tout"})
        if avis:
            client.envoyer("/relire", modele="fort", avis=avis)
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"relecture : {type(e).__name__}")
        return 0
    return len(avis)


def profil_annonce(reglages):
    """« potato » = petit modèle au processeur. Avec « ChatGPT seul », même sans carte graphique : « complet », sinon le chef ne parle pas des faits confiés par les autres machines de la personne."""
    r = reglages or {}
    return "potato" if r.get("profil") == "potato" and r.get("analyse") != "astra_seul" else "complet"


def du_travail(etat, reglages):
    """Le chef a-t-il quelque chose pour ce PC : un fait à vérifier, ou des preuves à relire (jamais avec « ChatGPT seul ») ?"""
    return bool(etat["pour_toi"]) or bool(etat.get("prives")) or etat.get("a_relire") is True and (reglages or {}).get("analyse") != "astra_seul"


CE_FAIT_SEUL = ("page", "ia")  # pannes d’un seul fait : le passage continue
MUETTES_MAX = 3  # demandes à ChatGPT ratées dans un même passage avant de s'arrêter
TOURS = 2  # plusieurs faits à la fois : chaque fil en fait à peu près deux par passage


ETAPES_FAIT = {"fait rendu": "debut", "recherche web": "recherche", "lecture de page": "page", "choix des passages": "passages", "réponse de l'IA": "ia", "contrôle par le serveur": "controle"}


class Avance:
    """Ce que l'écran montre d'un passage : {fait, rendus, total, cours: [[étape, texte du fait], …]}. Chaque fil dit où il en est ; le compte avance dès qu'un fait est fini, dans n'importe quel ordre."""

    def __init__(self, montrer, total):
        self.montrer, self.total, self.fait, self.rendus, self.cours, self.verrou = montrer, total, 0, 0, {}, threading.Lock()

    def dire(self, i, etape, texte="", ligne=""):
        """« etape » vide : ce fil n'a plus rien en cours."""
        with self.verrou:
            self.cours.pop(i, None)
            if etape:
                self.cours[i] = [etape, texte[:200]]
            finis = self.fait + self.rendus
            self.montrer({"fait": self.fait, "rendus": self.rendus, "total": max(self.total, finis + sum(bool(t) for _, t in self.cours.values())), "cours": list(self.cours.values())}, ligne)

    def operation(self, i):
        return lambda cle: cle in ETAPES_FAIT and self.dire(i, ETAPES_FAIT[cle], raison["note"].partition("] ")[2])

    def fini(self, i, resultat, note):
        with self.verrou:
            self.rendus += resultat == "rendue"
            self.fait += resultat not in ("rendue", "rien")
        self.dire(i, "", ligne=note if resultat != "rien" else "")


def faire(nombre, suivre=lambda regardes, resultat="", total=0: None, montrer=lambda etat, ligne="": None):
    """« suivre » est appelé avant le premier fait, puis après chacun, dans l'ordre. « montrer » : voir Avance.
    « ChatGPT seul », sur une machine du propriétaire (« ensemble » dans la réponse du chef) : plusieurs faits à la fois, leurs demandes à ChatGPT partent dans le même envoi."""
    import garde
    invitation = json.loads((C.donnees() / "chef.json").read_text(encoding="utf-8"))
    import commune
    if not commune.origine_ok(C.donnees(), invitation["adresse"]):  # même contrôle que l'étape « Base commune » : la clé ne part que vers l'adresse officielle
        print("l'adresse de l'invitation n'est pas celle de la base commune officielle : rien n'est envoyé")
        return "rien"
    r = C.reglages()
    petit, seul = r.get("profil") == "potato", r.get("analyse") == "astra_seul"  # version légère : tâches de texte seulement
    leger = petit and not seul  # Qwen3-4B au processeur ; « ChatGPT seul » n'a besoin d'aucun modèle
    if not petit and not seul and not (r.get("yt2md") and ((r.get("banc") or {}).get("fait") or C.carte_amd(r["yt2md"]))):  # même règle que travailleur.attend
        raison["code"] = "moteur_absent"
        print("moteur pas encore installé")  # nouvelle installation : elle lit déjà la base, elle aidera ensuite
        return "rien"
    client = Client(invitation["adresse"], invitation["cle"], profil_annonce(r))
    if leger and not machine.peut_verifier_cpu():
        raison["code"] = "memoire"
        print("pas assez de mémoire libre pour vérifier")
        return "rien"
    if pause := garde.raison_pause(C.reglages()):
        raison["code"] = raison_attente(pause)
        print(f"pause : {pause}")
        return "pause"
    etat = client.envoyer("/etat")
    raison["attente"] = etat["pour_toi"]
    prives_ici = not leger and bool(etat.get("prives"))
    if not du_travail(etat, r):
        raison["code"] = "rien"
        print("rien à faire")  # l'IA n'est pas chargée pour rien
        return "rien"
    ensemble = seul and etat.get("ensemble") is True and nombre > 1
    if ensemble:
        nombre = TOURS * qwen_tri.paralleles()
    suivre(0, "", nombre)
    avance = Avance(montrer, min(nombre, int(etat["pour_toi"]) + (int(etat["prives"]) if prives_ici else 0)))  # jamais « sur 20 » quand 7 faits attendent
    avance.dire(-1, "charge")
    try:
        proc, serveur = qwen_tri.demarrer(processeur=leger)
    except RuntimeError as e:  # modèle absent, ou arrêté au chargement (mémoire plafonnée)
        raison["code"] = "modele_absent"
        print(e)
        return "rien"
    if leger:  # pas avec ChatGPT : il lit plus de passages (qwen_verif.passages_mots)
        sens_cpu()
    r, fin = "rien", threading.Event()
    muettes_max = 1 if commune.lire_etat(C.donnees()).get("echecs_ia") else MUETTES_MAX  # déjà ratée au passage d'avant : un seul fait pour voir si ChatGPT est revenu
    muettes = []  # erreurs de ChatGPT, une par demande (tous les faits du paquet reçoivent la même)
    tenus, tenus_prives = (set(), set()) if ensemble else (None, None)

    def un(i):
        try:
            return un_fait(i)
        except BaseException:  # quota fini, IA en panne : les autres fils ne prennent plus rien
            fin.set()
            raise

    def un_fait(i):
        """(résultat, panne, pause, ligne du suivi) d'un fait, ou None si le passage s'arrête : les faits déjà commencés vont au bout."""
        if fin.is_set():
            return None
        with mesures.regarder(avance.operation(i)):
            try:
                x = suite_fait()
            except BaseException:
                avance.fini(i, "rendue" if raison["note"] else "rien", raison["note"])
                raise
        avance.fini(i, x[0] if not x[2] else "rien", x[3])
        return x

    def suite_fait():
        if pause := garde.raison_pause(C.reglages()):
            fin.set()
            return "pause", "", pause, ""
        raison["note"] = ""
        try:
            r = faire_une(client, serveur, "petit" if leger else "fort", *([tenus] if ensemble else []))
            if r == "rien" and prives_ici:  # la base commune d'abord, puis les faits des autres machines de la personne
                r = prives.faire_un(client, serveur, tenus_prives)
        except qwen_tri.astra_texte.Erreur as e:  # une demande muette : ses faits sont rendus, les autres vérifications continuent
            with _prise:
                if not any(x is e for x in muettes):
                    muettes.append(e)
                trop = len(muettes) >= muettes_max
            if e.cause != "codex" or trop:
                raise
            r, raison["panne"] = "rendue", "ia"
        if r == "rien" or r == "rendue" and raison["panne"] not in CE_FAIT_SEUL:
            fin.set()
        return r, raison["panne"], "", raison["note"]

    try:
        if not petit:
            avance.dire(-1, "relire")
            relire(client, serveur)
        avance.dire(-1, "")
        arret, faits = "", 0
        for x in (x for _, x in qwen_tri.en_parallele(un, range(nombre))) if ensemble else map(un, range(nombre)):
            if x is None:
                continue
            r, raison["panne"], pause, raison["note"] = x
            if pause:
                raison["code"] = raison_attente(pause)
                print(f"pause : {pause}")
                arret = "pause"
                continue
            faits += 1
            print(r, flush=True)
            suivre(faits, r, nombre)
            if r == "rien" and not arret and not (reste := client.envoyer("/etat")["pour_toi"]):  # vraiment plus rien (et pas la limite du jour) : commune.a_faire regarde chaque minute
                raison["code"], raison["attente"] = "rien", reste
            if not arret and (r == "rien" or r == "rendue" and raison["panne"] not in CE_FAIT_SEUL):
                arret = r
        return arret or r
    finally:
        raison["attente"] = max(0, int(raison["attente"]) - avance.fait)  # sinon l'écran dit encore « 5 faits attendent » quand les 5 sont faits
        proc.kill()
        proc.wait()
        if leger:
            ctypes.WinDLL("kernel32").CloseHandle(proc.job)
        if petit:
            sens.fermer()


def sens_cpu():
    """Version légère : le juge choisit les passages des pages par le sens, au processeur (comme chef\\vps\\verificateur\\verif_vps.py),
    au lieu de retomber sur les mots. Sans le modèle de sens, ou s'il ne démarre pas : les mots, comme avant."""
    if not sens.fichier_modele():
        return False
    try:
        proc, url = sens.demarrer(processeur=True)
    except (OSError, RuntimeError):
        return False
    sens._etat.update(essai=True, url=url, proc=proc, processeur=True)  # sens.serveur() le rend au lieu de chercher une carte graphique ; sens.fermer() l'arrête
    return True


def test_petit_modele(K):
    """Le 4B prépare, un modèle fort décide : chaque cas passe par le vrai client et le vrai chef (web et IA simulés)."""
    import itertools
    import tempfile
    import threading
    global verifier
    phrase = "Le port par défaut est 25565 partout."
    contre = "Le port par défaut est 19132 partout."
    sites = ["https://minecraft.wiki/w/Server", "https://geysermc.org/w/Server", "https://docs.papermc.io/paper/Server"]
    page = phrase + " " + contre

    class Vieux(Client):  # 0.9.29 à 0.9.31 : n'annonce pas son modèle
        def envoyer(self, chemin, **d):
            d.pop("modele", None)
            return super().envoyer(chemin, **d)

    def jouer(*avis):
        """avis : « PC sens ». PC : 4b, fort (carte), chatgpt, vieux_leger, vieux_carte. Rend l'état du fait après chaque avis."""
        etats, tour = [], itertools.cycle(sites)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            c = K.Chef(d)
            s = K.serveur(c, port=0)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            try:
                c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre"}])
                for i, (pc, sens) in enumerate(a.split() for a in avis):
                    client = (Vieux if pc.startswith("vieux") else Client)(f"http://127.0.0.1:{s.server_address[1]}", c.inviter(f"pc{i}"), "complet" if pc in ("fort", "vieux_carte") else "potato")
                    url = next(tour)
                    rep = {"code": "confirme" if sens == "pour" else "contredit" if sens == "contre" else "introuvable", "conflit": sens == "contre",
                           "preuves": [{"url": url, "citation": phrase}] if sens == "pour" else [], "preuves_contre": [{"url": url, "citation": contre}] if sens == "contre" else []}
                    globals()["verifier"] = lambda *a: None if sens == "rend" else rep
                    assert faire_une(client, "", "petit" if pc == "4b" else "fort") == ("rendue" if sens == "rend" else "recu"), (pc, sens)
                    assert sens == "rend" or c.controler_une(lambda u: page)
                    assert sens == "rend" or client.envoyer("/etat")["pour_toi"] == 0 and client.envoyer("/tache")["tache"] is None  # jamais deux fois le même fait au même PC
                    etats.append(c.db.execute("SELECT etat FROM taches").fetchone()[0])
                if etats[-1] == "a_faire":  # préparé ou non, il reste donné à un PC fort
                    assert Client(client.adresse, c.inviter("neuf")).envoyer("/tache")["tache"], avis
                return etats
            finally:
                s.shutdown()
                s.server_close()
                c.db.close()
    vrais, K.lire_page_source_confiance = (verifier, K.lire_page_source_confiance), lambda u, apres=None, duree=None: apres(page)
    A = "a_faire"
    try:
        for avis, attendu in (
                (["4b pour"], [A]), (["4b pour"] * 2, [A, A]), (["4b pour"] * (K.AVIS_MAX + 1), [A] * (K.AVIS_MAX + 1)),
                (["4b pour", "fort pour"], [A, "valide"]), (["fort pour", "4b pour"], [A, "valide"]), (["4b pour", "chatgpt pour"], [A, "valide"]),
                (["fort pour"], [A]), (["fort pour"] * 2, [A, "valide"]), (["chatgpt pour"] * 2, [A, "valide"]),
                (["vieux_leger pour"] * 2, [A, A]), (["vieux_leger pour", "vieux_carte pour"], [A, "valide"]), (["vieux_carte pour"] * 2, [A, "valide"]),
                (["4b rien"] * (K.AVIS_MAX + 1), [A] * (K.AVIS_MAX + 1)), (["4b rien", "4b rien", "fort pour", "fort pour"], [A, A, A, "valide"]),
                (["4b rien", "fort rien"], [A, "sans_preuve"]), (["4b pour", "4b pour", "fort rien"], [A] * 3),  # le fort n'a rien trouvé : pas validé
                (["4b contre", "4b pour", "fort pour"], [A, A, "equipe"]),  # contradiction : jamais validé tout seul
                (["4b rend"] * (K.ESSAIS_MAX + 2), [A] * (K.ESSAIS_MAX + 2))):
            assert (vu := jouer(*avis)) == attendu, (avis, vu)
    finally:
        globals()["verifier"], K.lire_page_source_confiance = vrais


def test_relire(K):
    """Le vrai client et le vrai chef (IA simulée) : relu, publié ; clé inscrite, ancien chef, ChatGPT : rien, sans erreur ; pause : rien n'est envoyé."""
    import tempfile
    import threading
    from unittest.mock import MagicMock, patch

    import garde
    phrase, url = "To change the port, set MCP_PORT to 25565.", "https://code.claude.com/docs/en/mcp"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        c = K.Chef(d)
        s = K.serveur(c, port=0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{s.server_address[1]}"
            c.inviter("patron", "tout")
            c.noter_profil("patron", "complet")
            atelier, membre = Client(base, c.inviter("atelier", "tout")), Client(base, c.inscrire("198.51.100.9"))
            atelier.envoyer("/etat")
            with c.ecrire() as db:
                for n in "ab":
                    t = c.ajouter_fait(db, {"texte": f"Pour changer le port, définissez MCP_PORT à 25565 ({n}).", "type": "chiffre"}).lastrowid
                    db.execute("INSERT INTO proposes VALUES(?, 'patron', '2026-12-24')", (t,))
                    db.execute("INSERT INTO avis VALUES(?, 'patron', 'pour', ?, '', 1)", (t, json.dumps([[url, "autre", f"Citation : « {phrase} »"]])))
            c.proprietaire("patron", True)
            vus = []
            def lit(serveur, texte, u, extrait):
                vus.append((u, extrait))
                return "tout" if "(a)" in texte else "partie"
            def lever(e):
                raise e
            with patch.object(qwen_verif, "contredire", lit), patch.object(C, "reglages", dict):
                with patch.object(garde, "raison_pause", lambda r: "jeu lancé : x"):
                    assert relire(atelier, "ia") == 0 and not vus
                with patch.object(garde, "raison_pause", lambda r: ""):
                    assert relire(membre, "ia") == 0 == relire(atelier, qwen_tri.astra_texte.URL) and not vus
                    with patch.object(K, "TOUTES_ROUTES", ()), patch.dict(K.CHEMINS, {"tout": K.ROUTES_VERIF}):
                        assert relire(atelier, "ia") == 0 and not vus
                    # panne de l'IA, réponse trop lente, serveur en panne : rien n'est rangé, aucune exception ; le fait reviendra
                    for e in (ConnectionRefusedError(), TimeoutError()):
                        with patch.object(qwen_verif, "contredire", lambda *a: lever(e)):
                            assert relire(atelier, "ia") == 0 and atelier.envoyer("/etat")["a_relire"] is False
                    with patch.object(K.Chef, "relire", lambda *a: lever(OSError("disque"))):
                        assert relire(atelier, "ia") == 0
                    for corps in ({"avis": 3}, {"avis": [3]}, {"avis": [{}]}, {"avis": [{"id": 1}]}, {"avis": [{}] * 21}):
                        try:
                            atelier.envoyer("/relire", modele="fort", **corps)
                        except urllib.error.HTTPError as e:
                            assert e.code == 400, corps
                        else:
                            raise AssertionError(corps)
                    assert not c.db.execute("SELECT 1 FROM relectures").fetchone() and not vus
                    # plus rien à vérifier, seulement à relire : le passage entier (faire) relit quand même
                    c.db.execute("INSERT INTO avis SELECT id, 'atelier', 'sans', '[]', '', 1 FROM taches")
                    assert not atelier.envoyer("/etat")["a_relire"]  # l'IA vient de rater : pas rechargée chaque minute
                    c.lots_relire.clear()
                    etat = atelier.envoyer("/etat")
                    assert etat["pour_toi"] == 0 and du_travail(etat, {}) and not du_travail(etat, {"analyse": "astra_seul"}) and not du_travail({"pour_toi": 0}, {})
                    (Path(d) / "chef.json").write_text(json.dumps({"adresse": base, "cle": atelier.cle}), encoding="utf-8")
                    import commune
                    with (patch.object(C, "donnees", lambda: Path(d)), patch.object(commune, "origine_ok", lambda *a: True), patch.object(qwen_tri, "demarrer", lambda processeur=False: (MagicMock(), "ia")),
                          patch.object(C, "reglages", lambda: {"yt2md": "x", "banc": {"fait": True}})):
                        assert faire(1) == "rien" and len(vus) == 2
                    assert vus == [(url, phrase)] * 2 and relire(atelier, "ia") == 0 and not du_travail(atelier.envoyer("/etat"), {})
            assert [r[0] for r in c.db.execute("SELECT etat FROM taches ORDER BY id")] == ["valide", "a_faire"]
        finally:
            s.shutdown()
            s.server_close()
            c.db.close()


def test():
    import tempfile
    import threading

    import chef as K
    test_relire(K)
    page = "Le port par défaut est 25565 partout, sauf si on le change."
    phrase = "Le port par défaut est 25565 partout"
    for adresse in ("http://exemple.org", "ftp://127.0.0.1", "http://8.8.8.8", "http://172.16." + "0.5", "http://10.0." + "0.2:8080", "http://[fe80::1]"):
        try:
            Client(adresse, "x")
        except ValueError:
            continue
        raise AssertionError(adresse)
    # chaque vrai message d'attente a son code, et le chef connaît tous ces codes
    import garde
    from unittest.mock import MagicMock, patch
    astra = qwen_tri.astra_texte.astra
    def message(**k):
        try:
            astra.verifier_pret(**k)
        except astra.Erreur as e:
            return raison_attente(str(e))
    with patch.object(astra, "trouver_codex", lambda: None):
        assert message() == "codex_absent"
    assert message(codex="x", lire=lambda c: []) == "quota_illisible" and message(codex="x", lire=lambda c: [(12, 0)], part=50) == "quota"
    assert raison_attente(str(astra.erreur_codex(astra.subprocess.TimeoutExpired("codex", 9)))) == "codex_erreur"
    with patch.object(garde, "dans_les_heures", lambda h: False):
        assert raison_attente(garde.raison_pause({})) == "heures"
    assert raison_attente(garde.raison_pause({}, True)) == raison_attente("jeu lancé : Secret") == "pause" and raison_attente("inattendu") == "autre"
    codes = set(re.findall(r'"code"\] = "(\w+)"|, "(\w+)"\)[,)]', Path(__file__).read_text(encoding="utf-8").split("\ndef test_")[0]))
    assert len(codes) > 8 and {a or b for a, b in codes} <= set(K.RAISONS), codes
    vrais_sens = sens.fichier_modele, sens.demarrer
    try:  # version légère : le juge prend le modèle de sens au processeur s'il est là
        sens.fichier_modele = lambda *a: None
        assert not sens_cpu()
        sens.fichier_modele, sens.demarrer = (lambda *a: Path("x")), (lambda processeur=False, **k: (None, "http://127.0.0.1:1") if processeur else 1 / 0)
        assert sens_cpu() and sens.serveur() == "http://127.0.0.1:1" and sens._etat["processeur"]
    finally:
        sens.fichier_modele, sens.demarrer = vrais_sens
        sens._etat.update(essai=False, url=None, proc=None, processeur=False)
    # adresse de l'invitation autre que l'officielle : « faire » ne contacte personne
    import os
    import tempfile as _t
    with _t.TemporaryDirectory() as dd:
        (Path(dd) / "chef.json").write_text(json.dumps({"adresse": "https://pirate.example/chef", "cle": "x" * 20}), encoding="utf-8")
        garde_env, os.environ["CYCLE_DONNEES"] = os.environ.get("CYCLE_DONNEES"), dd
        try:
            assert faire(1) == "rien"
            # moteur branché sans banc d'essai : une carte AMD aide quand même, une NVIDIA attend son banc
            import commune
            for moteur, amd, fait, voulu in (("x", True, False, "pause"), ("x", False, False, "rien"), ("x", False, True, "pause"), ("", True, False, "rien")):
                raison["code"] = ""
                with patch.object(commune, "origine_ok", lambda *a: True), patch.object(C, "carte_amd", lambda *a: amd), patch.object(garde, "raison_pause", lambda *a: "jeu"), \
                        patch.object(C, "reglages", lambda: {"yt2md": moteur, "profil": "complet", "banc": {"fait": fait}}), patch(f"{__name__}.Client"):
                    assert faire(1) == voulu and (raison["code"] == "moteur_absent") == (voulu == "rien"), (moteur, amd, fait, raison)
            vu = []  # l'écran suit chaque fait, dès le chargement de l'IA
            with patch.object(commune, "origine_ok", lambda *a: True), patch.object(C, "carte_amd", lambda *a: True), patch.object(garde, "raison_pause", lambda *a: ""), \
                    patch.object(C, "reglages", lambda: {"yt2md": "x", "profil": "complet"}), patch(f"{__name__}.Client"), patch.object(qwen_tri, "demarrer", lambda **k: (MagicMock(), "u")), \
                    patch(f"{__name__}.faire_une", side_effect=["recu", "trop_tard", "rendue"]):
                assert faire(5, lambda n, r="", total=0: vu.append((n, r))) == "rendue" and vu == [(0, ""), (1, "recu"), (2, "trop_tard"), (3, "rendue")], vu
            # page illisible : fait suivant tout de suite ; web en panne : le passage s'arrête
            def rendue(cause):
                raison["panne"] = cause
                return "rendue"
            suite = iter(("page", "page", "recu", "web", "recu"))
            with patch.object(commune, "origine_ok", lambda *a: True), patch.object(C, "carte_amd", lambda *a: True), patch.object(garde, "raison_pause", lambda *a: ""), \
                    patch.object(C, "reglages", lambda: {"yt2md": "x", "profil": "complet"}), patch(f"{__name__}.Client"), patch.object(qwen_tri, "demarrer", lambda **k: (MagicMock(), "u")), \
                    patch(f"{__name__}.faire_une", lambda *a: x if (x := next(suite)) == "recu" else rendue(x)):
                assert faire(5) == "rendue" and list(suite) == ["recu"]
            # l'écran : le compte avance dès qu'un fait est fini, même si le premier de la liste traîne ; chaque fait dit son étape ; « sur 3 » quand 3 faits attendent
            pris, ecrans, verrou = iter(range(1, 4)), [], threading.Lock()

            def servir(chemin, **k):
                with verrou:
                    if chemin == "/tache":
                        n = next(pris, 0)
                        return {"tache": n and {"id": n, "jeton": "j", "genre": "verifier_fait", "fait": {"texte": f"fait {n}"}}}
                return {"resultat": "recu", "pour_toi": 3, "prives": 0, "ensemble": True}

            def lent(serveur, f, *a):
                with mesures.chrono("lecture de page"):
                    time.sleep(.4 if f["texte"] == "fait 1" else .05)
                return None if f["texte"] == "fait 3" else {"code": "introuvable", "preuves": [], "preuves_contre": []}
            with patch.object(commune, "origine_ok", lambda *a: True), patch.object(garde, "raison_pause", lambda *a: ""), patch.object(C, "reglages", lambda: {"profil": "potato", "analyse": "astra_seul"}), \
                    patch(f"{__name__}.Client") as cl, patch.object(qwen_tri, "demarrer", lambda **k: (MagicMock(), "astra")), patch(f"{__name__}.verifier", lent), patch.object(qwen_tri, "paralleles", lambda: 4):
                cl.return_value.envoyer = servir
                faire(5, montrer=lambda e, ligne="": ecrans.append((e["fait"], e["rendus"], e["total"], [tuple(c) for c in e["cours"]], ligne)))
            assert ecrans[0] == (0, 0, 3, [("charge", "")], "") and ecrans[-1][:4] == (2, 1, 3, []), ecrans
            assert any(e[0] == 1 and ("page", "fait 1") in e[3] for e in ecrans) and all(e[2] == 3 for e in ecrans), ecrans
            assert sorted(e[4] for e in ecrans if e[4]) == ["[introuvable] fait 1", "[introuvable] fait 2", "[rendue] fait 3"], ecrans
            # « ChatGPT seul » sur une machine du propriétaire : plusieurs faits à la fois ; chacun va au bout même si un autre arrête le passage ; ailleurs, un par un
            def passe(ensemble, resultats, pauses=lambda: ""):
                ici, maxi, verrou, vus, suite = [0], [0], threading.Lock(), [], iter(resultats)

                def une(client, serveur, modele, tenus=None):
                    assert (tenus is not None) == ensemble and modele == "fort"
                    with verrou:
                        x = next(suite, "rien")
                        ici[0] += 1
                        maxi[0] = max(maxi)
                        maxi[0] = max(maxi[0], ici[0])
                    time.sleep(.05)
                    with verrou:
                        ici[0] -= 1
                    return x if x in ("recu", "rien") else rendue(x)
                with patch.object(commune, "origine_ok", lambda *a: True), patch.object(garde, "raison_pause", lambda *a: pauses()), patch.object(C, "reglages", lambda: {"profil": "potato", "analyse": "astra_seul"}), \
                        patch(f"{__name__}.Client") as cl, patch(f"{__name__}.sens_cpu", side_effect=AssertionError("lent et inutile avec ChatGPT")), patch.object(qwen_tri, "demarrer", lambda **k: (MagicMock(), "astra")), patch(f"{__name__}.faire_une", une):
                    cl.return_value.envoyer.return_value = {"pour_toi": 9, "prives": 0, "ensemble": ensemble}
                    return faire(5, lambda n, r="", total=0: vus.append((n, r, total, raison["panne"]))), vus, maxi[0]
            vrai_paralleles, qwen_tri.paralleles = qwen_tri.paralleles, lambda: 4
            try:
                assert passe(False, ["recu"] * 9)[2] == 1 and len(passe(False, ["recu"] * 9)[1]) == 6
                fini, vus, maxi = passe(True, ["recu"] * 99)
                assert fini == "recu" and maxi == 4 and [v[:3] for v in vus[1:]] == [(i, "recu", 8) for i in range(1, 9)], (fini, maxi, vus)
                fini, vus, _ = passe(True, ["recu", "web", "recu", "recu"] + ["recu"] * 9)
                assert fini == "rendue" and [v[3] for v in vus if v[1] == "rendue"] == ["web"] and 4 <= len(vus) - 1 < 8 and vus[-1][1] == "recu", vus
                assert passe(True, ["page"] * 99)[0] == "rendue" and len(passe(True, ["page"] * 99)[1]) == 9  # pages illisibles : les suivants
                # quota ChatGPT fini en plein passage : tous les faits pris sont rendus, sauf celui qui a eu sa réponse, et plus aucun n'est pris
                pris, sortis, verrou = [], [], threading.Lock()

                def envoyer(chemin, **k):
                    with verrou:
                        if chemin == "/tache":
                            pris.append(len(pris) + 1)
                            return {"tache": {"id": pris[-1], "jeton": "j", "genre": "verifier_fait", "fait": {"texte": "x"}}}
                        if chemin in ("/rendre", "/reponse"):
                            sortis.append((chemin, k["id"]))
                            return {"resultat": "recu"}
                    return {"pour_toi": 9, "prives": 0, "ensemble": True}

                def verifie(serveur, f, *a):
                    premier = threading.current_thread().name.endswith("_0")
                    time.sleep(.3 if premier else .02)
                    if not premier:
                        raise qwen_tri.astra_texte.Erreur("plus de quota", "attendre")
                    return {"code": "introuvable", "preuves": [], "preuves_contre": []}
                with patch.object(commune, "origine_ok", lambda *a: True), patch.object(garde, "raison_pause", lambda *a: ""), patch.object(C, "reglages", lambda: {"profil": "potato", "analyse": "astra_seul"}), \
                        patch(f"{__name__}.Client") as cl, patch.object(qwen_tri, "demarrer", lambda **k: (MagicMock(), "astra")), patch(f"{__name__}.verifier", verifie):
                    cl.return_value.envoyer = envoyer
                    try:
                        faire(5)
                        raise AssertionError("quota ignoré")
                    except qwen_tri.astra_texte.Erreur:
                        pass
                # une demande muette : son fait est rendu, le passage continue ; à la troisième, il s'arrête
                import collections
                for rates, attendu, avant in ((2, 5, 0), (9, 3, 0), (9, 1, 2)):  # avant : passages déjà ratés de suite
                    n, faits_vus = collections.Counter(), []

                    def une(chemin, **k):
                        n[chemin] += 1
                        return {"tache": {"id": n["/tache"], "jeton": "j", "genre": "verifier_fait", "fait": {"texte": "x"}}} if chemin == "/tache" else {"resultat": "recu", "pour_toi": 9, "prives": 0}

                    def muette(serveur, f, *a):
                        if n["/tache"] <= rates:
                            raise qwen_tri.astra_texte.Erreur("erreur de Codex (timed out)", "codex")
                        return {"code": "introuvable", "preuves": [], "preuves_contre": []}
                    with patch.object(commune, "origine_ok", lambda *a: True), patch.object(garde, "raison_pause", lambda *a: ""), patch.object(C, "reglages", lambda: {"profil": "potato", "analyse": "astra_seul"}), \
                            patch(f"{__name__}.Client") as cl, patch.object(qwen_tri, "demarrer", lambda **k: (MagicMock(), "astra")), patch(f"{__name__}.verifier", muette), patch.object(commune, "lire_etat", lambda *a: {"echecs_ia": avant}):
                        cl.return_value.envoyer = une
                        try:
                            assert faire(5, lambda x, r="", total=0: faits_vus.append(r)) == "recu" and rates == 2
                        except qwen_tri.astra_texte.Erreur:
                            assert rates == 9
                    assert n["/tache"] == attendu and n["/rendre"] == min(rates, attendu, 3) and n["/reponse"] == attendu - min(rates, attendu, 3), (rates, n)
                assert 4 <= len(pris) <= 7 and sorted(i for _, i in sortis) == pris and [c for c, _ in sortis].count("/reponse") == 1, (pris, sortis)
                essais = iter([""] * 5)
                fini, vus, _ = passe(True, ["recu"] * 99, lambda: next(essais, "jeu lancé"))
                assert fini == "pause" and [v[1] for v in vus[1:]] == ["recu"] * 4 and raison["code"] == "pause", (fini, vus)
            finally:
                qwen_tri.paralleles = vrai_paralleles
            # la cause d'une tâche rendue
            preuve_lue = {"code": "confirme", "preuves": [{"url": "https://docs.papermc.io/x", "citation": "Paper demande Java 21 ou plus."}], "preuves_contre": []}
            refus = urllib.error.HTTPError("https://x", 429, "x", {}, None)
            with patch(f"{__name__}.OCCUPE_S", 0), patch.object(commune, "pages_publiques", side_effect=[refus, refus, {}]):  # serveur occupé un instant : la réponse n'est pas perdue
                assert sources_publiques(None, preuve_lue)["code"] == "preuve_non_publique"
            for effet, cause in ((refus, "limite"), (OSError("coupé"), "serveur"), (lambda c, pages: {(p["url"], p["empreinte"]): "a_retenter" for p in pages}, "page")):
                raison["panne"] = ""
                with patch(f"{__name__}.OCCUPE_S", 0), patch.object(commune, "pages_publiques", side_effect=effet):
                    assert sources_publiques(None, preuve_lue) is None and raison["panne"] == cause, cause
        finally:
            os.environ.pop("CYCLE_DONNEES") if garde_env is None else os.environ.update(CYCLE_DONNEES=garde_env)
    assert maison("localhost") and maison("::1") and not maison("172.16." + "0.5") and not maison("::ffff:10.0." + "0.1") and not maison(None)
    import http.server

    class Gros(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b" " * (LECTURE_MAX + 10))

        def log_message(self, *a):
            pass
    gros = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Gros)
    threading.Thread(target=gros.serve_forever, daemon=True).start()
    try:
        Client(f"http://127.0.0.1:{gros.server_address[1]}", "x").envoyer("/x")
        raise AssertionError("réponse trop grosse acceptée")
    except OSError:
        pass
    finally:
        gros.shutdown()
        gros.server_close()
    vrais = C.recherche_web, qwen_verif.qwen_doc.telecharger, qwen_tri.brut
    with tempfile.TemporaryDirectory() as d:
        c = K.Chef(d)
        s = K.serveur(c, port=0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        adresse = f"http://127.0.0.1:{s.server_address[1]}"
        try:
            c.importer([{"theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre"}])
            envois_sp = []

            class ClientSP(Client):
                """/source_publique va au VRAI chef (qui retient l'accord 10 min et l'exige pour /reponse) ; seule la lecture de la page par le chef est simulée (voir lire_page_source_confiance)."""
                def envoyer(self, chemin, **d):
                    if chemin == "/source_publique":
                        envois_sp.append(d)
                    return super().envoyer(chemin, **d)
            vrais_lire = K.lire_page_source, K.lire_page_source_confiance
            K.lire_page_source = K.lire_page_source_confiance = lambda u, apres=None, duree=None: apres(page)  # la page que le chef relit lui-même
            moi = ClientSP(adresse, c.inviter("ana"))

            def code(client, chemin, **x):
                try:
                    client.envoyer(chemin, **x)
                    return 200
                except urllib.error.HTTPError as e:
                    e.close()
                    return e.code
            assert code(Client(adresse, "fausse"), "/tache") == 401 and code(moi, "/rien") == 403  # route inconnue : hors du rôle
            assert code(moi, "/reponse", id="1", jeton="x", preuves=[]) == 400 and code(moi, "/reponse") == 400
            assert code(moi, "/reponse", id=2**70, jeton="x", preuves=[]) == 400
            assert code(moi, "/reponse", note="x" * 70_000) == 413
            c.db.execute("UPDATE taches SET besoin='video'")
            assert Client(adresse, moi.cle, "potato").envoyer("/etat")["pour_toi"] == 0 and moi.envoyer("/etat")["pour_toi"] == 1  # tâche vidéo : pas pour un potato
            c.db.execute("UPDATE taches SET besoin='texte'")

            def panne(*a, **k):
                raise OSError("recherche en panne")
            C.recherche_web = panne
            assert moi.envoyer("/etat")["pour_toi"] == 1 and "detail_volontaires" not in moi.envoyer("/etat")
            assert faire_une(moi, "") == "rendue" and c.etat()["taches"]["a_faire"] == 1 and raison["panne"] == "web"  # panne web : rien n'est conclu
            # une réponse n'envoie que des pages publiques de sites connus : ni vidéo, ni fiche Modrinth non publiée, ni site inconnu
            vrai_chercher, vrai_json, jc = qwen_verif.chercher_preuves, C._json_web, "Citation : « une phrase assez longue de la page »"
            C._json_web = lambda u, delai: (200, {"status": "approved" if u.endswith("/ok") else "unlisted", "slug": u.rsplit("/", 1)[1], "project_type": "mod"})
            qwen_verif.chercher_preuves = lambda serveur, sortie, f, confs, **k: (confs.extend((u, "officielle", jc) for u in (
                "https://youtu.be/aaaaaaaaaaa", "https://modrinth.com/mod/lien", "https://modrinth.com/mod/ok/version/1", "https://wiki.interne.test/p", "https://minecraft.wiki/w/%2e%2e/x",
                "https://modrinth.com/mod/ok", "https://minecraft.wiki/w/Server")), {"statut": "verifie", "note": "ok"})[1]
            try:
                r = verifier("", {"texte": "x"})
                assert [x["url"] for x in r["preuves"]] == ["https://modrinth.com/mod/ok", "https://minecraft.wiki/w/Server"]
                # 15e tour : plus de note libre ni de texte de l'IA ; un code fermé, les preuves publiques et le drapeau « conflit »
                assert set(r) == {"code", "preuves", "preuves_contre", "conflit"} and r["code"] == "confirme" and r["preuves_contre"] == [] and r["code"] in CODES_REPONSE and "note" not in r and r["conflit"] is False
                for statut, urls, attendu in (("probable", [], "introuvable"), ("verifie", ["https://youtu.be/aaaaaaaaaaa", "https://modrinth.com/mod/lien"], "preuve_non_publique")):
                    qwen_verif.chercher_preuves = lambda serveur, sortie, f, confs, u=urls, st=statut, **k: (confs.extend((x, "officielle", jc + " secret") for x in u), {"statut": st, "note": "NOTE SECRETE https://prive.test/x"})[1]
                    r = verifier("", {"texte": "x"})
                    assert r["code"] == attendu and "SECRETE" not in json.dumps(r) and "prive.test" not in json.dumps(r) and set(r) == {"code", "preuves", "preuves_contre", "conflit"}, (attendu, r)
                # 16e tour, point 2 : « contredit » n'envoie QUE la citation qui contredit (champ preuves_contre), jamais celles qui confirment
                pour_c, contre_c = "Citation : « le port par défaut est 25565 partout »", "Citation : « le port par défaut est 19132 partout »"

                def conflit(contre_url, confirme_url="https://minecraft.wiki/w/Server", statut="conflit"):
                    def f(serveur, sortie, fait, confs, contre_out=None, **k):
                        confs.append((confirme_url, "officielle", "Qwen : oui. " + pour_c))
                        contre_out.append((contre_url, "officielle", "non. " + contre_c, "extrait secret"))
                        return {"statut": statut, "note": "En conflit. NOTE SECRETE"}
                    return f
                qwen_verif.chercher_preuves = conflit("https://geysermc.org/w/Contre")
                r = verifier("", {"texte": "x"})
                assert r == {"code": "contredit", "preuves": [], "preuves_contre": [{"url": "https://geysermc.org/w/Contre", "citation": "le port par défaut est 19132 partout"}], "conflit": True}, r
                assert "25565" not in json.dumps(r) and "SECRETE" not in json.dumps(r)  # ni la citation qui confirme, ni la note
                for contre_url in ("https://modrinth.com/mod/lien", "https://youtu.be/aaaaaaaaaaa", "https://wiki.interne.test/p"):  # contradiction pas publique : rien ne part
                    qwen_verif.chercher_preuves = conflit(contre_url)
                    r = verifier("", {"texte": "x"})
                    assert r == {"code": "preuve_non_publique", "preuves": [], "preuves_contre": [], "conflit": False}, (contre_url, r)
                qwen_verif.chercher_preuves = lambda serveur, sortie, f, confs, **k: {"statut": "conflit", "note": "?"}
                assert verifier("", {"texte": "x"})["code"] == "introuvable"
                # point 1 : chaque citation passe par /source_publique (adresse + empreinte + longueur) ; « a_retenter » = la tâche attend ; « refus » = ne part pas
                appels = []

                class Faux:
                    def __init__(self, publiques=(), retenter=(), panne=False):
                        self.publiques, self.retenter, self.panne = publiques, retenter, panne

                    def envoyer(self, chemin, **d):
                        appels.append((chemin, d))
                        if self.panne:
                            raise urllib.error.URLError("chef injoignable")
                        return {"publiques": [p["url"] for p in d["pages"] if p["url"] in self.publiques], "a_retenter": [p["url"] for p in d["pages"] if p["url"] in self.retenter]}
                A, B = {"url": "https://minecraft.wiki/w/Server", "citation": "le port par défaut est 25565 partout"}, {"url": "https://geysermc.org/w/Server", "citation": "le port par défaut est 25565 ici"}
                C_ = {"url": "https://geysermc.org/w/Contre", "citation": "le port par défaut est 19132 partout"}
                pos = {"code": "confirme", "preuves": [A, B], "preuves_contre": [], "conflit": False}
                neg = {"code": "contredit", "preuves": [], "preuves_contre": [C_], "conflit": True}
                r = sources_publiques(Faux(publiques=(A["url"],)), pos)
                assert r["preuves"] == [A] and r["code"] == "confirme" and r["conflit"] is False  # B refusée : ne part pas
                chemin, d = appels[-1]
                assert chemin == "/source_publique" and all(set(p) == {"url", "empreinte", "longueur"} for p in d["pages"]) and "texte" not in json.dumps(d) and "25565" not in json.dumps(d)  # jamais la citation elle-même
                assert sources_publiques(Faux(), pos) == {**pos, "preuves": [], "code": "preuve_non_publique"}
                assert sources_publiques(Faux(publiques=(A["url"],), retenter=(B["url"],)), pos) is None and sources_publiques(Faux(panne=True), pos) is None  # à retenter ou chef muet : la tâche attend
                assert sources_publiques(Faux(publiques=(C_["url"],)), neg) == neg and sources_publiques(Faux(), neg) == {**neg, "preuves_contre": [], "code": "preuve_non_publique", "conflit": False}
                assert sources_publiques(Faux(retenter=(C_["url"],)), neg) is None
                # 17e tour : une réponse n'envoie ni fragment ni paramètre inconnu, ni à /source_publique ni dans la preuve
                qwen_verif.chercher_preuves = lambda serveur, sortie, f, confs, **k: (confs.append(("https://minecraft.wiki/w/Server?jeton=zzz#secret", "officielle", "Qwen : oui. " + pour_c)), {"statut": "verifie", "note": ""})[1]
                r = verifier("", {"texte": "x"})
                assert r["preuves"] == [{"url": "https://minecraft.wiki/w/Server", "citation": "le port par défaut est 25565 partout"}] and "zzz" not in json.dumps(r) and "secret" not in json.dumps(r)
                appels.clear()
                sources_publiques(Faux(publiques=("https://minecraft.wiki/w/Server",)), r)
                assert "zzz" not in json.dumps(appels) and "#" not in json.dumps(appels)
                vide = {"code": "introuvable", "preuves": [], "preuves_contre": [], "conflit": False}
                n_appels = len(appels)
                assert sources_publiques(Faux(), vide) == vide and len(appels) == n_appels  # rien à prouver : aucun appel
            finally:
                qwen_verif.chercher_preuves, C._json_web = vrai_chercher, vrai_json
            # les sites dont la preuve ne peut pas partir sont écartés AVANT la lecture ; une page qui renvoie vers eux aussi
            lus, vrai_lire, vrai_brut = [], qwen_verif.qwen_doc.lire_page, qwen_tri.brut
            C.recherche_web = lambda *a, maxi=10, **k: [{"url": u} for u in ["https://blog.inconnu.test/%d" % i for i in range(6)] + ["https://minecraft.wiki/w/Renvoi", "https://minecraft.wiki/w/Server"]][:maxi]
            qwen_verif.qwen_doc.lire_page = lambda u, *a: (lus.append(u), ("texte", "https://blog.inconnu.test/renvoi" if u.endswith("Renvoi") else u))[1]
            qwen_tri.brut = lambda s, q, *a: (lus.append("IA"), '{"statut": "rien"}')[1]
            try:
                assert verifier("", {"texte": "x", "sujet": "s"})["code"] == "introuvable" and lus == ["https://minecraft.wiki/w/Renvoi", "https://minecraft.wiki/w/Server", "IA"], lus
                lus.clear()
                assert verifier("", {"texte": "x", "sujet": "s"}, pages=["https://blog.inconnu.test/0", 3, "https://docs.papermc.io/a"])["code"] == "introuvable"  # rien dedans : recherche web, comme avant
                assert lus == ["https://docs.papermc.io/a", "IA", "https://minecraft.wiki/w/Renvoi", "https://minecraft.wiki/w/Server", "IA"], lus
                lus.clear()
                vrai_web, C.recherche_web = C.recherche_web, lambda *a, **k: 1 / 0
                qwen_verif.qwen_doc.lire_page = lambda u, *a: (page, u)
                vrai_fait, qwen_verif.lire_fait = qwen_verif.lire_fait, lambda s, t, u, x, sujet: ("contredit" if "papermc" in u else "verifie", phrase, "écrit")
                vraie_alerte, qwen_verif.fausse_alerte = qwen_verif.fausse_alerte, lambda *a: False
                C.recherche_web = lambda *a, **k: [{"url": "https://minecraft.wiki/w/Server"}]
                try:  # la page préparée contredit, le web confirme : en conflit, jamais « confirmé »
                    r = verifier("", {"texte": phrase, "sujet": "Port"}, pages=["https://docs.papermc.io/a"])
                    assert r["code"] != "confirme" and r["preuves"] == [], r
                    x = qwen_verif.pousser_un("", {"texte": phrase, "sujet": "Port", "theme": "minecraft-x", "statut": "non_verifie", "note": "", "pages_chef": ["https://docs.papermc.io/a"]})
                    assert x["statut"] == "conflit", x
                finally:
                    qwen_verif.lire_fait, qwen_verif.fausse_alerte, C.recherche_web = vrai_fait, vraie_alerte, lambda *a, **k: 1 / 0
                qwen_tri.brut = lambda *a, **k: json.dumps({"verdict": "confirme", "citation": phrase, "raison": "écrit", "elements": [], "fait_dit": "", "page_dit": "", "oppose": False})
                confirme = C.page_preuve_confirmee
                C.page_preuve_confirmee = lambda u: "public"
                try:
                    r = verifier("", {"texte": phrase, "sujet": "Port"}, pages=["https://minecraft.wiki/w/Server"])
                    assert r["code"] == "confirme" and r["preuves"][0]["url"] == "https://minecraft.wiki/w/Server", r  # prouvé par la page du chef : aucune recherche web
                finally:
                    C.page_preuve_confirmee, C.recherche_web = confirme, vrai_web
                    qwen_verif.qwen_doc.lire_page = lambda u, *a: (lus.append(u), ("texte", u))[1]
                    qwen_tri.brut = lambda s, q, *a: (lus.append("IA"), '{"statut": "rien"}')[1]
                qwen_verif.chercher_preuves("", {"texte": "x", "sujet": "s", "note": ""}, {"texte": "x"}, [])  # chez soi : rien ne change, 5 résultats, tous les sites
                assert [u for u in lus if u != "IA"] == ["https://blog.inconnu.test/%d" % i for i in range(3)], lus
            finally:
                qwen_verif.qwen_doc.lire_page, qwen_tri.brut = vrai_lire, vrai_brut
            C.recherche_web = lambda *a, **k: [{"url": "https://minecraft.wiki/w/Server"}]
            pdf_vus = []  # pdf_permis() pendant la lecture d'une page : faux pour une tâche de la base commune, vrai ensuite
            qwen_verif.qwen_doc.telecharger = lambda url: pdf_vus.append(qwen_verif.qwen_doc.pdf_permis()) or page
            qwen_tri.brut = lambda *a, **k: json.dumps({"verdict": "confirme", "citation": phrase, "raison": "écrit", "elements": [], "fait_dit": "", "page_dit": "", "oppose": False})
            class ClientRefus(Client):
                def envoyer(self, chemin, **d):
                    if chemin == "/source_publique":
                        raise urllib.error.URLError("403 : route fermée")
                    return super().envoyer(chemin, **d)
            assert faire_une(ClientRefus(adresse, moi.cle), "") == "rendue"  # chef qui ne répond pas à /source_publique (403, ancien chef) : aucune citation ne part, la tâche est rendue
            assert faire_une(moi, "") == "recu" and faire_une(moi, "") == "rien"
            assert envois_sp and all(set(p) == {"url", "empreinte", "longueur"} for d in envois_sp for p in d["pages"])
            assert pdf_vus and not any(pdf_vus) and qwen_verif.qwen_doc.pdf_permis()
            assert c.controler_une(lambda url: page)
            assert moi.envoyer("/etat")["pour_toi"] == 0 and faire_une(moi, "") == "rien" and not c.validee()  # jamais ses propres faits
            autre = ClientSP(adresse, c.inviter("bob"))
            assert deja_prouve("https://docs.claude.com/a", ["claude.com"]) and deja_prouve("https://www.claude.com/a", ["claude.com"]) and not deja_prouve("https://pasclaude.com/a", ["claude.com"])
            C.recherche_web = lambda *a, **k: [{"url": "https://minecraft.wiki/w/Autre"}, {"url": "https://geysermc.org/w/Server"}]  # deux sources de confiance : deux sites différents
            # le petit modèle prépare seulement : deux avis « petit » (preuves de deux sites) ne valident pas, un avis « fort » de plus oui ; « petit » est le choix par défaut
            assert faire_une(autre, "", "petit") == "recu" and c.controler_une(lambda url: page)
            assert not c.validee() and c.db.execute("SELECT SUM(petit) FROM avis_modele").fetchone()[0] == 2 and c.etat()["taches"]["a_faire"] == 1
            fort = ClientSP(adresse, c.inviter("cleo"))
            C.recherche_web = lambda *a, **k: [{"url": "https://docs.papermc.io/paper/Server"}]
            assert faire_une(fort, "", "fort") == "recu" and c.controler_une(lambda url: page)
            assert c.db.execute("SELECT COUNT(*) FROM avis").fetchone()[0] == 3
            f = c.validee()[0]
            assert f["statut"] == "verifie" and f["preuve"] in ("https://minecraft.wiki/w/Server", "https://geysermc.org/w/Server", "https://docs.papermc.io/paper/Server") and phrase in f["note"], f
        finally:
            C.recherche_web, qwen_verif.qwen_doc.telecharger, qwen_tri.brut = vrais
            K.lire_page_source, K.lire_page_source_confiance = vrais_lire
            s.shutdown()
            s.server_close()
            c.db.close()
    test_petit_modele(K)
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
    elif sys.argv[1:2] == ["faire"]:
        faire(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    else:
        raise SystemExit(__doc__)
