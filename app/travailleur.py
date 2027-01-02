"""Travailleur du logiciel : lance chaque étape comme un programme à part, l'arrête net (arbre entier)
dès qu'il faut faire une pause, et la relance ensuite : chaque étape reprend là où elle en était
(vidéo déjà téléchargée, transcription gardée, images décrites gardées groupe par groupe, faits gardés un par un).
Ordre : tri, vérification, pages web et recherches d'abord, traductions ensuite, puis une seule vidéo (voir prochaine_etape).  Test : python -I travailleur.py test"""
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))  # lancé avec -I : le dossier du script n'est pas dans le chemin
import connexion as C  # noqa: E402
import garde  # noqa: E402
import machine  # noqa: E402
import moteur_video  # noqa: E402
import sauvegardes  # noqa: E402
from skills import TravailSkills  # noqa: E402
RACINE = ICI.parent
sys.path.insert(1, str(RACINE / "cycle"))
import mesures  # noqa: E402
import commune  # noqa: E402
ETAPE_CONSEILS = ("conseils", "Je cherche ta réponse")
AVEC_IA = {ETAPE_CONSEILS[1], "Tri par Qwen", "Vérification par Qwen", "Recherche poussée", "Traduction des faits communs"}  # en panne en même temps que l'analyse : le moteur est en cause, pas la vidéo
LOT_MAX = 1             # vidéos analysées d'affilée avant de trier, vérifier, chercher et traduire
ESSAIS_MAX = 3          # arrêts anormaux de suite d'une même étape avant de ne plus la relancer tout de suite
ATTENTE_PANNE_S = 600  # puis un nouvel essai toutes les 10 min
ATTENTES_CHATGPT_S = (60, 120, 300, 600)  # ChatGPT ne répond pas, sans date de retour connue : attente après chaque échec de suite
ECHEC_VIDEO_S = 1800  # deux échecs de ChatGPT sur une vidéo comptent pour un s'ils sont plus proches : une panne courte ne jette pas de vidéo
COMPTE_S = 1800  # comptage du travail avant « Base commune » : au plus toutes les 30 min
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FENETRE_S = 90  # sans signe de vie d'une fenêtre depuis ce temps : pause (une fenêtre réduite ne donne signe qu'une fois par minute)
def langue_windows():
    """« fr » si Windows est en français, sinon « en » (0.9.2)."""
    try:
        return "fr" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0C else "en"
    except (AttributeError, OSError):
        return "en"


DEFAUT = {"langue": langue_windows(), "premier_lancement_fait": False, "base": "les_deux", "commune_lire": True, "commune_demandee": "",
          "buts": {}, "pauses": [], "priorites": [], "veille": {}, "comptes": [], "reprise": "auto", "delai_reprise_min": 5,
          "commune_choix": "",  # « commune » (accès en échange du partage et de l'aide) ou « chez_moi » ; vide = pas encore répondu = chez moi
          "chercher_videos": False,  # version légère + « ChatGPT seul » : chercher aussi des vidéos sur les sujets de la personne (la version complète le fait toujours)
          "prives_partir": False,  # case « mes autres machines aident » : les faits pas prouvés passent par le serveur, pour les machines de la même personne seulement
          "mesures": None,  # case « durées de travail », cochée au départ : None = pas encore annoncée (rien ne part), True dès que la page l'a montrée, False = refusée
          "commune_videos": False,  # case « analyser aussi des vidéos de la liste commune » (carte graphique) : jamais sans l'accord de la personne
          "pause_programmes": [], "heures": {"debut": "00:00", "fin": "23:59"}, "yt2md": "", "profil": "",  # profil : « potato » (sans carte graphique) ou « complet » ; vide = mesuré une fois puis gardé
          "modele_gguf": "Qwen3.5-9B-Q4_K_M.gguf",
          "analyse": "qwen",  # moteur d'analyse des vidéos : « qwen » (sur ce PC), « astra » (Codex de la personne, la vidéo part chez OpenAI ; Qwen en secours) ou « astra_seul » (sans secours : la vidéo attend)
          "quota_fond": 50, "quota_videos": 20,  # % du quota ChatGPT où il s'arrête : travail de fond (« astra_seul »), vidéos et demandes de la personne (aussi en mode « astra »)
          # phase 2 (banc d'essai) : jamais de clé ici, elle va dans le coffre de Windows
          "maj_auto": False,  # installer aussi la nouvelle version sans clic avant une nouvelle tâche (app\\maj.py, avant_tache) : jamais sans l'accord de la personne
          "croix": "",  # fenêtre fermée : « reduire » (icône près de l'horloge, le travail continue) ou « fermer » ; vide = demander
          "notifications": True,  # notification Windows : file de vidéos finie, ou Argoveil a besoin de la personne
          "maj": True,  # avis de mise à jour : une demande par jour à GitHub, sans donnée de la personne
          "ia_reliee": "aucune", "ia_url": "", "ia_modele": "", "disque": "", "dossier_modeles": "", "banc": {"fait": False}}


def ecrire_json(chemin, donnees):
    """Écriture sans fichier à moitié écrit, même si le programme est coupé au milieu."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(chemin.suffix + ".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    for n in range(40):  # Windows refuse si un autre programme lit le fichier à cet instant : on réessaie 2 s
        try:
            return os.replace(tmp, chemin)
        except PermissionError:
            if n == 39:
                raise
            time.sleep(0.05)


def lire_json(chemin, defaut=None):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return defaut


def ident(url):
    """Nom court d'une vidéo : l'identifiant YouTube (11 signes), sinon '_' + 10 signes tirés du lien."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([-\w]{11})", url)
    return m[1] if m else "_" + hashlib.sha1(url.encode()).hexdigest()[:10]


# L'étape attend d'être dans son groupe Windows avant de lancer ses sous-programmes.
ATTENDRE_GROUPE = (
    "import runpy, sys; "
    "sys.stdin.buffer.read(1) == b'1' or sys.exit(1); "
    "sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name='__main__')"
)


def actifs_du_groupe(k, groupe):
    compte = (ctypes.c_uint32 * 12)()  # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
    if not k.QueryInformationJobObject(groupe, 1, compte, ctypes.sizeof(compte), None):
        raise ctypes.WinError(ctypes.get_last_error())
    return compte[10]  # ActiveProcesses


def vider_groupe(proc):
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    groupe = proc.travail
    if actifs_du_groupe(k, groupe) and not k.TerminateJobObject(groupe, 1):
        raise ctypes.WinError(ctypes.get_last_error())
    limite = time.monotonic() + 30
    while actifs_du_groupe(k, groupe):
        if time.monotonic() >= limite:
            raise TimeoutError("L’étape en cours ne s’arrête pas.")
        time.sleep(0.05)
    proc.wait(timeout=1)
    k.CloseHandle(groupe)


MUETTE_S = 45 * 60  # une tâche qui n'écrit plus rien depuis ce temps est signalée (jamais arrêtée)


def choix_ia(r):
    return [r.get(k) for k in ("analyse", "quota_fond", "quota_videos")]


RAISONS_ECHEC = (("age", r"confirm your age|age.restricted"), ("robot", r"not a bot|HTTP Error 429|Too Many Requests"), ("bloquee", r"IP address is blocked|HTTP Error 403"),
                 ("privee", r"private|members.only|log ?in|sign in"), ("pays", r"your country|geo.?restrict"),
                 ("absente", r"unavailable|not available|removed|HTTP Error 404|does not exist|terminated"), ("sans_video", r"No video formats|sans vidéo|sans image|Unsupported URL"),
                 ("sans_son", r"does not contain any stream|no audio|matches no streams|sans son"), ("place", r"No space left|not enough space|Errno 28|WinError 112"),
                 ("reseau", r"getaddrinfo|timed out|Connection|Unable to download|résolution"), ("site", r"Unable to extract"))


ROBOT_ATTENTE_S = 6 * 3600  # « pris pour un robot » : pas de nouvel essai avant, ni après le dernier refus de ce genre


def raison_echec(texte):
    """Code court d'un échec de vidéo ; la fenêtre en fait une phrase (v.raison.<code>)."""
    dite = str(texte).split(" | Command ", 1)[0]
    return next((code for code, motif in RAISONS_ECHEC if re.search(motif, dite, re.I)), "inconnue") if "Command '[" not in dite else "inconnue"


class Travailleur:
    def __init__(self, donnees):
        self.donnees = Path(donnees)
        self.skills = TravailSkills(self.donnees / "base")
        self.file = self.donnees / "file"
        for d in ("a_faire", "fini", "erreurs"):
            (self.file / d).mkdir(parents=True, exist_ok=True)
        self.proc, self.etape = None, ""
        self.pause_main, self.pause_jusqua = False, 0.0  # heure de reprise choisie (« Pause 2 h ») ; 0 = jusqu'au clic
        self.prevenir = lambda titre, texte: None  # posé par le serveur : notification Windows
        self.neuves = []  # nouvelles vidéos des comptes suivis, à annoncer
        self.file_avant, self.besoin_avant = None, ""
        self.banc_requis = False     # posé par le serveur si le banc d'essai est installé : pas de travail avant qu'il soit fait
        self.banc_en_cours = False   # le banc ou le téléchargement du modèle prend la carte graphique et le disque
        self.maj_avant = lambda: False  # posé par le serveur : vrai si une mise à jour sans clic s'installe avant la tâche
        self.installation = False    # le moteur vidéo s'installe : rien d'autre ne tourne
        self.echanges, self.echanges_a = False, 0.0  # vrai : l'étape en cours n'est que l'échange avec la base commune, sans carte graphique
        self.repos_note = 0          # dernier repos de la recherche web écrit au journal
        self.tour_pauvres = False    # vrai : un paquet de catégories presque vides vient de passer, le reste passe une fois avant le suivant
        self.tour_anciens = False    # vrai : la dernière recherche poussée était pour des faits neufs, la suivante est pour les anciens
        self.accord = False          # la personne a cliqué « Reprendre » (mode « demander »)
        self.raison, self.libre_depuis, self.etat = "", None, "démarrage"
        self.erreurs_a, self.veille_a, self.veille_depuis = 0, 0.0, 0.0  # début de cette étape dans erreurs.log ; dernier regard sur elle (inf = déjà signalée), et début de ces regards
        self.regarder_avant = None  # ce que la base commune demande au propriétaire de regarder
        self.en_relais = False       # l'étape en cours est faite par le petit Qwen, faute de quota ChatGPT
        self.choix_lance = None      # choix de l'IA au lancement de l'étape en cours
        self.echecs, self.pannes, self.debut_etape = {}, {}, 0.0  # arrêts anormaux de suite et fin de mise de côté, par étape
        self.rates_astra, self.compte_astra = 0, {}  # échecs de suite de ChatGPT ; dernier échec compté, par vidéo
        self.astra, self.echecs_astra = {}, {}  # « Astra seul » : attentes en cours (« video » et « texte »), pannes de suite par vidéo
        self.journal = []
        self.arret, self.verrou = threading.Event(), threading.Lock()
        self.reveil = threading.Event()
        self.maj_vue, self.epargnees = 0.0, {}
        self.acces = threading.Lock()  # requêtes de la fenêtre
        self.verrou_tour = threading.Lock()  # lancement ou arrêt d'une étape
        self.profil_mesure = None
        self.tour_perso = False      # vrai : la base commune vient de passer, l'étape suivante est pour le travail de ce PC
        self.restes = None           # reste à faire par étape, au dernier comptage
        self.compte_a = 0.0          # quand
        self.passees = []            # tâches finies depuis ce démarrage, la dernière d'abord : le suivi de la fenêtre
        self.vie = None  # dernier signe de vie d'une fenêtre d'Argoveil (le travail n'a lieu que fenêtre ouverte) ; None = aucun depuis le démarrage : aucun travail
        self.premiere_vie = threading.Event()  # posé au premier signal authentifié de la page

    def fenetre_ouverte(self):
        return self.vie is not None and time.monotonic() - self.vie <= FENETRE_S

    def signe_de_vie(self):
        """Une fenêtre est ouverte : le travail continue, ou reprend tout de suite s'il était en pause pour cela."""
        fermee = not self.fenetre_ouverte()
        self.vie = time.monotonic()
        self.premiere_vie.set()
        if fermee:
            self.reveil.set()

    def attendre_fenetre(self):
        """Pour les téléchargements de travail : rien ne démarre avant le premier signal de la page, et ils attendent quand la fenêtre est fermée."""
        while not (self.fenetre_ouverte() or self.arret.is_set()):
            self.arret.wait(1)

    # --- réglages et journal -------------------------------------------------
    @property
    def chemin_reglages(self):
        return self.donnees / "reglages.json"

    def reglages(self):
        return {**DEFAUT, **(lire_json(self.chemin_reglages, {}) or {})}

    def regler(self, **change):
        """Change seulement ces réglages, un changement à la fois : une page ouverte et l'installation ne s'écrasent pas."""
        with self.verrou:
            r = {**self.reglages(), **change}
            ecrire_json(self.chemin_reglages, r)
        return r

    def profil(self, r):
        """« potato » ou « complet » ; mesuré une seule fois, puis gardé dans les réglages (la personne peut le forcer)."""
        if r.get("profil") in ("potato", "complet"):
            return r["profil"]
        if self.profil_mesure is None:
            self.profil_mesure = machine.profil(r)
            if self.profil_mesure == "potato":
                self.regler(profil="potato")
        return self.profil_mesure

    def leger_chatgpt(self, r):
        """Version légère + ChatGPT (seul, ou avec l'IA du PC) : ChatGPT fait tout, vidéos comprises, sans carte graphique ni moteur installé."""
        return r.get("analyse") in ("astra", "astra_seul") and self.profil(r) == "potato"

    def relais(self, r):
        """« ChatGPT et l'IA du PC » sans carte graphique, plus de quota pour le travail de fond : le petit Qwen aide la base commune en attendant."""
        return bool(r.get("analyse") == "astra" and self.petit_qwen(r) and self.leger_chatgpt(r) and self.attente_astra(r, "texte"))

    def petit_qwen(self, r):
        """Le modèle qui vérifie au processeur est-il téléchargé ?"""
        import qwen_tri as Q
        modeles = Path(r.get("yt2md") or self.donnees / "aucun") / "models" / "native-vision" / "models"
        return any((d / Q.MODELE_CPU).is_file() for d in (modeles / Q.DOSSIER_CPU, modeles))

    def commune_a_faire(self, r):
        return commune.a_faire(self.donnees, commune.C.ia_du_moment(r, self.relais(r)))

    def attend(self, r):
        """Version complète : ce qui manque avant de travailler, « moteur », « banc », ou "". Le moteur de la version légère ne sait pas
        regarder les vidéos : il ne compte pas. Cartes AMD : pas de banc d'essai, le modèle est choisi à l'installation."""
        profil = (moteur_video.lire(Path(r["yt2md"]) / moteur_video.MARQUE, {}) or {}).get("profil") if r.get("yt2md") else "potato"
        if profil == "potato":
            return "moteur"
        fait = profil == "amd" or (r.get("banc") or {}).get("fait") or commune.C.carte_amd(r["yt2md"])  # moteur AMD branché à la main : sans marque
        return "banc" if self.banc_requis and not fait else ""

    def noter(self, texte):
        ligne = f"{datetime.now():%Y-%m-%d %H:%M:%S} {texte}"
        self.journal = (self.journal + [ligne])[-200:]
        try:
            with open(self.donnees / "journal.log", "a", encoding="utf-8") as f:
                f.write(ligne + "\n")
        except OSError:  # disque plein : la boucle de travail ne doit pas s'arrêter pour une ligne de journal
            pass

    def dossier_travail(self, r):
        """Vidéos et sons provisoires : YT2MD refuse (sécurité) tout fichier hors de son dossier, donc dans son cache,
        un dossier par base de données."""
        if not r["yt2md"]:
            return self.donnees / "travail"
        return Path(r["yt2md"]) / "cache" / ("argoveil_" + hashlib.sha1(str(self.donnees.resolve()).lower().encode()).hexdigest()[:8])

    def env(self, r):
        e, travail = dict(os.environ), self.dossier_travail(r)
        if not r["yt2md"] and self.leger_chatgpt(r):  # rien d'installé : les petits outils vidéo vont ici (moteur\\leger.py)
            r = {**r, "yt2md": str(self.donnees / "outils_video" / "code")}
        e.update(CYCLE_DONNEES=str(self.donnees), CYCLE_REGLAGES=str(self.chemin_reglages), CYCLE_YT2MD=r["yt2md"],
                 CYCLE_ANALYSES=str(self.donnees / "analyses"), CYCLE_TRAVAIL=str(travail),
                 PYTHONUTF8="1", LLAMA_ARG_CACHE_RAM="0")  # sinon chaque serveur d'IA garde jusqu'à 8 Go d'anciens textes en mémoire
        ff = Path(r["yt2md"] or ".").parent / "ffmpeg" / "bin"  # fourni par l'installation du moteur (moteur_video.py)
        if r["yt2md"] and (ff / "ffmpeg.exe").is_file():
            e.update(PATH=f"{ff}{os.pathsep}{e.get('PATH', '')}", CYCLE_FFMPEG=str(ff / "ffmpeg.exe"))
        return e

    def python_moteur(self, r):
        p = Path(r["yt2md"]) / ".venv" / "Scripts" / "python.exe"
        return str(p if p.exists() else sys.executable)

    # --- file des vidéos -----------------------------------------------------
    def premiers(self):
        """Vidéos demandées « en premier » et pas encore analysées, dans l'ordre demandé."""
        f = self.file / "en_premier.txt"
        return [i for i in (f.read_text(encoding="utf-8").split() if f.exists() else []) if (self.file / "a_faire" / f"{i}.txt").exists()]

    def ajouter(self, liens, premier=False):
        n, ids = 0, []
        for url in liens:
            url = url.strip()
            if not url.startswith("http"):
                continue
            i = ident(url)
            commune.C.reprendre_video(i, self.donnees)
            if not any((self.file / d / f"{i}.txt").exists() for d in ("a_faire", "fini")):
                (self.file / "a_faire" / f"{i}.txt").write_text(url + "\n", encoding="utf-8")
                n += 1
            ids.append(i)
        if premier:
            (self.file / "en_premier.txt").write_text("\n".join(dict.fromkeys(self.premiers() + ids)) + "\n", encoding="utf-8")
        if n:
            self.noter(f"{n} vidéo(s) ajoutée(s) à la file")
        return n

    def ranger_videos(self):
        """Vidéos finies -> fini ; en échec (bilan du moteur) -> erreurs. Rien n'est supprimé."""
        analyses = self.donnees / "analyses"
        bilan = analyses / "bilan_lot.json"
        echecs = (lire_json(bilan, {}) or {}).get("erreurs", {})
        quand = bilan.stat().st_mtime if echecs else 0
        for f in (self.file / "a_faire").glob("*.txt"):
            if (analyses / f"{f.stem}.json").is_file() and (analyses / f"{f.stem}.md").is_file():
                os.replace(f, self.file / "fini" / f.name)
                self.noter(f"vidéo finie : {f.stem}")
            elif f.stem in echecs and self.proc is None and f.stat().st_mtime <= quand:  # remise dans la file après le bilan : on la refait
                os.replace(f, self.file / "erreurs" / f.name)
                self.noter_raison(f.stem, raison_echec(echecs[f.stem]))
                self.noter(f"vidéo en échec : {f.stem} ({str(echecs[f.stem])[:120]})")

    def noter_raison(self, video, code):
        """Pourquoi une vidéo a échoué (code de RAISONS_ECHEC) : lu par la fenêtre."""
        p = self.donnees / "video_echecs.json"
        ecrire_json(p, dict(list({**(lire_json(p, {}) or {}), video: code}.items())[-500:]))
        if code == "robot":
            self.noter_robot(video)
        mesures.alerter(f"vidéo {code}", self.reglages())

    def noter_robot(self, video, essai=False):
        """Heure du refus « robot », et si le seul nouvel essai automatique est déjà parti (gardé après un redémarrage)."""
        p = self.donnees / "video_robot.json"
        tous = lire_json(p, {}) or {}
        avant = tous.get(video) or {}
        tous[video] = {"refus": avant["refus"] if essai else time.time(), "essai": essai or bool(avant.get("essai"))}
        ecrire_json(p, tous)

    def reprendre_robot(self):
        """Remet UNE vidéo refusée « robot » en fin de file, une seule fois chacune, ROBOT_ATTENTE_S après le dernier refus :
        pour ne pas insister auprès de YouTube. Un second échec reste dans « erreurs »."""
        erreurs = [p for p in (self.file / "erreurs").glob("*.txt")]
        if not erreurs:
            return
        raisons = lire_json(self.donnees / "video_echecs.json", {}) or {}
        tous = lire_json(self.donnees / "video_robot.json", {}) or {}
        if any(x.get("essai") and (self.file / "a_faire" / f"{i}.txt").exists() for i, x in tous.items()):
            return  # l'essai précédent n'est pas fini : une à la fois
        attendent = [p for p in erreurs if raisons.get(p.stem) == "robot" and not (tous.get(p.stem) or {}).get("essai")
                     and not any((self.file / d / p.name).exists() for d in ("a_faire", "fini"))]  # déjà reprise à la main
        for p in attendent:
            if p.stem not in tous:  # refus d'avant cette version : son heure n'est pas connue, on compte à partir de maintenant
                self.noter_robot(p.stem)
                tous[p.stem] = {"refus": time.time()}
        if not attendent or time.time() - max(x["refus"] for x in tous.values()) < ROBOT_ATTENTE_S:
            return
        p = min(attendent, key=lambda p: tous[p.stem]["refus"])
        self.noter_robot(p.stem, essai=True)  # noté avant : un arrêt ici ne donne jamais un deuxième essai
        os.replace(p, self.file / "a_faire" / p.name)
        os.utime(self.file / "a_faire" / p.name)  # en fin de file
        (self.file / "en_premier.txt").write_text("".join(i + "\n" for i in self.premiers() if i != p.stem), encoding="utf-8")
        self.noter(f"vidéo remise dans la file pour un seul nouvel essai : {p.stem}")

    def erreurs_de_l_etape(self):
        try:
            with open(self.donnees / "erreurs.log", "rb") as f:
                f.seek(max(self.erreurs_a, f.seek(0, os.SEEK_END) - 65536))
                return f.read().decode("utf-8", errors="replace")
        except OSError:
            return ""

    def noter_alerte(self, code):
        """Étape arrêtée sur une erreur : sa signature (mesures.signature), ou seulement son code si elle n'a rien écrit."""
        cle = mesures.signature(self.erreurs_de_l_etape())
        if cle.startswith("erreur Blocage "):  # relevé d'un long silence dont l'étape est repartie : ce n'est pas la cause de l'arrêt
            cle = ""
        mesures.alerter(cle or f"arrêt {code} {self.etape}", self.reglages())

    def veiller(self):
        """Chaque minute : l'étape en cours écrit-elle encore son avancement ? Sinon, signalée une fois."""
        t0 = time.time()
        if t0 - self.veille_a < 60:
            return
        if t0 - self.veille_a > 300:  # début de l'étape, ou PC sorti de veille : le silence d'avant ne compte pas
            self.veille_depuis = t0
        self.veille_a = t0
        try:
            travail = self.dossier_travail(self.reglages())  # une longue vidéo n'écrit que fenetre.json, image par image
            ecrits = [p.stat().st_mtime for p in (*(self.donnees / "avancement").glob("*.json"), travail / "progression.json", travail / "fenetre.json") if p.exists()]
        except OSError:
            return
        if t0 - max([self.veille_depuis, *ecrits]) > MUETTE_S:
            self.veille_a = float("inf")
            self.noter(f"sans avancer depuis {MUETTE_S // 60} min : {self.etape}")
            mesures.alerter(f"sans avancer {self.etape}", self.reglages())
            if (lieu := mesures.signature(self.erreurs_de_l_etape())).startswith("erreur Blocage "):
                self.noter(f"arrêtée à {lieu.split()[-1]}")
                mesures.alerter(lieu, self.reglages())

    def preparer_lot(self, seulement=()):
        """Écrit la liste des vidéos à analyser pour le moteur (ids_actifs.txt + liens\\<id>.txt) : LOT_MAX au plus, pour qu'une
        question posée entre-temps n'attende pas toute la file ; seulement = les vidéos demandées en premier, ou celle de la question en cours."""
        travail = self.dossier_travail(self.reglages())
        (travail / "liens").mkdir(parents=True, exist_ok=True)
        ids = []
        choix = [p for i in seulement if (p := self.file / "a_faire" / f"{i}.txt").exists()] if seulement else sorted(
            (self.file / "a_faire").glob("*.txt"), key=lambda p: p.stat().st_mtime)
        for f in choix[:LOT_MAX]:
            (travail / "liens" / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            ids.append(f.stem)
        (travail / "ids_actifs.txt").write_text("\n".join(ids) + "\n", encoding="utf-8")
        (self.donnees / "analyses" / "bilan_lot.json").unlink(missing_ok=True)
        return ids

    # --- étapes --------------------------------------------------------------
    def a_faire_cycle(self, r):
        try:
            s = subprocess.run([sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "a_faire"],
                               capture_output=True, text=True, timeout=120, env=self.env(r), creationflags=SANS_FENETRE)
            return json.loads(s.stdout.strip().splitlines()[-1])
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            return {}

    def boite_conseils(self):
        return {p for p in (self.donnees / "conseils_a_ajouter").glob("*.json") if p.is_file()}

    def conseils_a_faire(self):
        return bool(self.boite_conseils()) or any(
            q.get("etat") in ("recue", "cherche", "choisit") for q in C.fiches_conseils(self.donnees))

    def prochaine_etape(self, r):
        """(nom, commande) de la prochaine étape à lancer, ou None s'il n'y a rien à faire."""
        cle, nom = ETAPE_CONSEILS
        reste = int(self.conseils_a_faire())
        self.restes = {**(self.restes or {}), cle: reste}
        video_permise, fond_permis = not self.attente_astra(r), not self.attente_astra(r, "texte")  # « Astra seul » sans quota
        if reste and video_permise and not self.en_panne(nom):
            return nom, [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), cle]
        if not self.en_panne("Tes autres machines") and commune.prives.a_passer(self.donnees, r):  # quelques secondes, sans carte graphique : jamais les 30 min de la base commune
            return "Tes autres machines", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "prives"]
        leger = self.leger_chatgpt(r)
        if self.profil(r) == "potato" and not leger:  # sans carte graphique : ni moteur vidéo, ni Qwen, ni ciel ; seulement lire la base commune
            return ("Base commune", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "commune"]) if not self.en_panne("Base commune") and self.commune_a_faire(r) else None
        if not leger and self.attend(r):
            return None
        if video_permise and not self.en_panne("Explication d'un skill") and self.skills.en_attente():
            return "Explication d'un skill", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "skills"]
        # une étape pour la base commune, une pour le travail de ce PC : aucun des deux n'attend la fin de l'autre
        if not self.tour_perso and not self.en_panne("Base commune") and self.commune_a_faire(r):
            self.tour_perso = True
            if time.time() - self.compte_a >= COMPTE_S:  # au démarrage, le comptage plus bas n'a pas encore eu lieu : sans cela, l'écran dit « pas encore compté »
                self.compte_a, self.restes = time.time(), {**self.restes, **self.a_faire_cycle(r)}
            return "Base commune", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "commune"]
        self.tour_perso = False
        # Le savoir déjà là d'abord (vérifié, approfondi, revu, rangé dans le ciel), puis une vidéo demandée en premier,
        # puis les anciens faits et les traductions, et seulement ensuite la vidéo suivante de la file.
        restes = self.restes = self.a_faire_cycle(r)
        repos = restes.get("web_repos") or 0
        if repos > time.time() and repos != self.repos_note:
            self.repos_note = repos
            self.noter(f"recherche web saturée : nouvel essai à {datetime.fromtimestamp(repos):%H:%M}")
        if leger:  # le ciel demande la carte graphique ; des vidéos cherchées toutes seules : seulement si la case est cochée (quota de la personne)
            restes.pop("ciel", None)
            if r.get("chercher_videos") is not True:
                restes.pop("recherche", None)
        analyse = "Analyse des vidéos", [sys.executable if leger else self.python_moteur(r), "-I", str(RACINE / "moteur" / ("leger.py" if leger else "lot.py"))]
        for cle, nom in (ETAPE_CONSEILS, ("comptes", "Comptes suivis"), ("tri", "Tri par Qwen"), ("verif", "Vérification par Qwen"), ("ciel", "Ciel du savoir"), ("veille", "Actualité du jour"),
                         ("documents", "Lecture des documents"), ("pages", "Pages web"), ("questions", "Demandes de ton IA"), ("pauvres", "Pages web"),
                         ("approfondir", "Recherche poussée"), ("depots", "Suivi des projets GitHub"), ("idees", "Idées à essayer"),
                         ("bouge", "Revérification des vieux faits"), ("revoir", "Revérification des vieux faits"),
                         ("video_question", ""), ("relire", "Recherche poussée"), ("traduire", "Traduction des faits communs"), ("recherche", "Recherche de vidéos")):
            if cle == "video_question":  # la question de la personne passe avant le reste de la file
                if video_permise and not self.en_panne(analyse[0]) and (ids := self.premiers() or ([restes[cle]] if restes.get(cle) else [])) and self.preparer_lot(ids):
                    return analyse
            elif self.en_panne(nom) or cle in ("approfondir", "relire") and repos > time.time():
                continue
            elif cle == "pauvres":  # un tour sur deux, jamais avant une vidéo demandée
                self.tour_pauvres = bool(not self.tour_pauvres and restes.get(cle) and fond_permis and not (self.premiers() or restes.get("video_question")))
                if self.tour_pauvres:
                    return nom, [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), cle]
            elif cle == "approfondir" and self.tour_anciens and restes.get("relire") and fond_permis and not (self.premiers() or restes.get("video_question")):  # une recherche sur deux, jamais avant une vidéo demandée : après toutes les vidéos, les anciens ne passaient jamais
                self.tour_anciens = False
                return nom, [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "anciens"]
            elif cle == "traduire":  # jamais avec ChatGPT (commune.a_traduire) : son quota ne compte pas
                if restes.get(cle) and not leger:
                    return nom, [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), cle]
            elif restes.get(cle) and (cle in ("depots", "comptes") or (video_permise if cle in ("documents", "questions") else fond_permis)):
                self.tour_anciens = self.tour_anciens or cle == "approfondir"
                return nom, [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), {"bouge": "revoir", "relire": "anciens"}.get(cle, cle)]
        # une vidéo à la fois, et seulement quand plus rien n'attend une recherche ou une traduction (voulu le 02/01/2027 : 549 min de vidéos contre 58 de recherches en un jour, les faits s'entassaient)
        if video_permise and not self.en_panne(analyse[0]) and any((self.file / "a_faire").glob("*.txt")) and self.preparer_lot():
            return analyse
        # plus rien d'autre à faire : la base commune passe même deux fois de suite
        if not self.en_panne("Base commune") and self.commune_a_faire(r):
            self.tour_perso = True
            return "Base commune", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "commune"]
        # les 2es recherches des faits que la 1re n'a pas prouvés : 1 sur 100 réussit, donc après tout le reste, même les vidéos et la base commune (voulu le 02/01/2027)
        if restes.get("secondes") and (not restes.get("pauvres") or self.en_panne("Pages web")) and fond_permis and not self.en_panne("Recherche poussée") and repos <= time.time():
            return "Recherche poussée", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "secondes"]
        return None

    def recherches_avant(self, r):
        """Des recherches ou des traductions passent-elles avant la prochaine vidéo de la file ?"""
        x = self.restes or {}
        recherches = (x.get("approfondir") or x.get("relire")) and not (x.get("web_repos") or 0) > time.time() and not self.en_panne("Recherche poussée") and not self.attente_astra(r, "texte")
        return bool(recherches or x.get("traduire") and not self.leger_chatgpt(r) and not self.en_panne("Traduction des faits communs"))

    def attente_astra(self, r, pour="video"):
        """{texte, reprise, pour} tant que « Astra seul » attend (quota, Codex absent…), sinon None. « video » : vidéos et demandes de la
        personne ; « texte » : travail de fond, qui lui laisse une plus grande part du quota. Les vidéos arrêtées arrêtent aussi le fond."""
        if r.get("analyse") != "astra_seul" and not self.leger_chatgpt(r):
            return None
        return next((a for p in dict.fromkeys(("video", pour)) if (a := self.astra.get(p)) and time.time() < a["reprise"]), None)

    def attendre_astra(self, a, pour):
        maintenant = time.time()
        attente = ATTENTES_CHATGPT_S[min(self.rates_astra, len(ATTENTES_CHATGPT_S) - 1)]
        self.rates_astra += not a.get("retour")
        self.astra[pour] = {"texte": str(a["texte"]), "pour": pour,
                            "reprise": min(max(a.get("retour") or maintenant + attente, maintenant + 60), maintenant + 3600)}
        self.noter(f"Astra seul, {'vidéos et demandes' if pour == 'video' else 'travail de fond'} en attente : {a['texte']}")

    def lire_attente_astra(self):
        """L'étape qui vient de finir s'est arrêtée faute de quota (cycle\\astra_texte.py, noter_attente)."""
        f = self.donnees / "astra_attente.json"
        a = lire_json(f)
        f.unlink(missing_ok=True)
        if isinstance(a, dict) and a.get("texte"):
            self.attendre_astra(a, "texte" if a.get("pour") == "texte" else "video")
            if self.relais(self.reglages()):  # le petit Qwen commence tout de suite, sans le délai donné à ChatGPT
                commune.noter_etat(self.donnees, prochain=0)
        elif not self.en_relais and self.etape in AVEC_IA - {"Analyse des vidéos"} | {"Base commune"}:  # l'analyse le dit dans son bilan (noter_astra) ; une tâche sans IA ne prouve rien
            self.rates_astra = 0

    def noter_astra(self, bilan):
        """Suite d'un lot « Astra seul » arrêté : nouvel essai au retour du quota, une heure au plus. Une panne inconnue sur la même vidéo :
        elle passe en fin de file, puis dans « erreurs » après ESSAIS_MAX fois, pour ne pas vider le quota dessus."""
        a = bilan.get("astra_attente")
        if not a:
            self.astra.pop("video", None)
            self.rates_astra = 0
            return
        self.attendre_astra(a, "video")
        fiche = self.file / "a_faire" / f"{a.get('video')}.txt"
        if a.get("video") and fiche.exists():
            if time.time() - self.compte_astra.get(fiche.stem, 0) < ECHEC_VIDEO_S:
                return os.utime(fiche)
            self.compte_astra[fiche.stem] = time.time()
            n = self.echecs_astra[fiche.stem] = self.echecs_astra.get(fiche.stem, 0) + 1
            if n < ESSAIS_MAX:
                return os.utime(fiche)
            self.echecs_astra.pop(fiche.stem)
            os.replace(fiche, self.file / "erreurs" / fiche.name)
            self.noter_raison(fiche.stem, "chatgpt")
            self.noter(f"vidéo en échec : {fiche.stem} (Astra a échoué {ESSAIS_MAX} fois dessus)")

    def en_panne(self, nom):
        """Cette étape s'est arrêtée plusieurs fois de suite : mise de côté un moment. Les autres continuent."""
        return time.time() < self.pannes.get(nom, 0)

    def noter_passee(self, code):
        """Garde ce que la tâche finie a fait, pour la fenêtre."""
        debut, lignes = self.debut_etape, []
        if self.etape == "Analyse des vidéos":
            depuis = f"{datetime.fromtimestamp(debut):%Y-%m-%d %H:%M:%S}"
            lignes = [f"{l[11:16]}  {l[20:]}" for l in self.journal if l[:19] >= depuis and l[20:].startswith("vidéo")]
        else:
            try:
                fichiers = [(p.stat().st_mtime, p) for p in (self.donnees / "avancement").glob("*.json")]
            except OSError:
                fichiers = []
            if fichiers and max(fichiers)[0] >= debut:  # une tâche à la fois : le dernier écrit est le sien
                lignes = (lire_json(max(fichiers)[1], {}) or {}).get("derniers") or []
        self.passees = [{"etape": self.etape, "debut": debut, "duree_s": round(time.time() - debut), "code": code, "lignes": lignes[-12:]}, *self.passees][:12]

    def noter_echec(self, code):
        """Étape arrêtée sur une erreur. Après ESSAIS_MAX fois de suite : la vidéo en cours va dans « erreurs » ;
        si aucune vidéo n'est en cause (moteur en panne dès le lancement), la file est gardée et on attend."""
        self.noter_passee(code)
        mesures.ajouter(self.etape, time.time() - self.debut_etape, code != 0, self.reglages())
        if code != 0:
            self.noter_alerte(code)
        if code == 0:
            self.echecs.pop(self.etape, None)
            self.pannes.pop(self.etape, None)
            return
        self.echecs[self.etape] = self.echecs.get(self.etape, 0) + 1
        if self.echecs[self.etape] < ESSAIS_MAX:
            return
        if self.etape == "Analyse des vidéos":
            suivi = self.dossier_travail(self.reglages()) / "progression.json"
            video = (lire_json(suivi, {}) or {}).get("video") if suivi.exists() and suivi.stat().st_mtime >= self.debut_etape else ""
            fiche = self.file / "a_faire" / f"{video}.txt"
            if video and fiche.exists() and AVEC_IA & set(self.pannes) and self.epargnees.get(video, 0) < 2:  # deux fois au plus : une mauvaise vidéo finit par sortir
                self.epargnees[video] = self.epargnees.get(video, 0) + 1
                os.utime(fiche)  # en fin de file, même si elle était demandée en premier
                (self.file / "en_premier.txt").write_text("".join(i + "\n" for i in self.premiers() if i != video), encoding="utf-8")
            elif video and fiche.exists():
                os.replace(fiche, self.file / "erreurs" / fiche.name)
                self.noter_raison(video, "moteur")
                self.noter(f"vidéo en échec : {video} (le moteur s'est arrêté {ESSAIS_MAX} fois dessus)")
                self.echecs.pop(self.etape)
                return
        # même fin pour toutes : un seul nouvel essai groupé, une seule notification
        self.pannes[self.etape] = max([f for f in self.pannes.values() if time.time() < f], default=time.time() + ATTENTE_PANNE_S)
        self.noter(f"panne : {self.etape} s'est arrêtée {self.echecs[self.etape]} fois de suite (détail dans erreurs.log)")

    def lancer(self, nom, cmd, r, echanges=False):
        self.echanges = echanges
        if not echanges and self.maj_avant():  # pas de redémarrage pendant que la personne travaille dans Blender
            self.etape = ""
            self.noter("mise à jour avant la prochaine tâche")
            return
        self.etape, self.debut_etape = nom, time.time()
        self.en_relais = nom == "Base commune" and self.relais(r)
        cwd = RACINE / ("moteur" if cmd[-1].endswith(("lot.py", "leger.py")) else "cycle")
        commande = [cmd[0], "-I", "-c", ATTENDRE_GROUPE, *cmd[2:]]
        with open(self.donnees / "erreurs.log", "a", encoding="utf-8") as erreurs:
            proc = subprocess.Popen(commande, cwd=cwd, env=self.env(r) | ({"CYCLE_RELAIS": "1"} if self.en_relais else {}) | ({"CYCLE_RECHERCHES": "1"} if self.recherches_avant(r) else {}), creationflags=SANS_FENETRE,
                                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=erreurs)
            self.erreurs_a, self.veille_a = os.fstat(erreurs.fileno()).st_size, 0.0
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        try:
            with proc.stdin:
                moteur_video.lier(proc)
                membre = ctypes.c_int()
                if not proc.travail or not proc.travail.value or not k.IsProcessInJob(
                    ctypes.c_void_p(int(proc._handle)), proc.travail, ctypes.byref(membre)
                ) or not membre.value:
                    raise OSError("Impossible de préparer l’arrêt de cette étape.")
                proc.stdin.write(b"1")
        except Exception:
            proc.kill()
            proc.wait(timeout=30)
            if getattr(proc, "travail", None):
                k.CloseHandle(proc.travail)
            raise
        self.proc = proc
        self.choix_lance = choix_ia(r)
        self.noter(f"début : {nom}")

    def arreter(self, pourquoi):
        """Attend que l'étape et tous ses sous-programmes soient arrêtés."""
        if self.proc:
            vivante = self.proc.poll() is None
            if vivante and self.etape:  # coupée par un jeu, une pause… : son temps compte aussi
                self.noter_passee(-1)
                mesures.ajouter(self.etape, time.time() - self.debut_etape, False, self.reglages())
            vider_groupe(self.proc)
            self.proc = None
            if vivante:
                self.noter(f"arrêt ({pourquoi}) : {self.etape} arrêtée, elle reprendra où elle en était")

    # --- boucle --------------------------------------------------------------
    def commune_d_abord(self, r):
        """Une nouvelle installation lit la base commune dès que la personne l'a choisie (quelques secondes), sans attendre la fin de
        l'explication, les gros téléchargements du moteur ni le banc d'essai. Vrai si ce tour s'en est occupé."""
        if r["commune_choix"] != "commune" or self.banc_en_cours and not self.installation or not self.fenetre_ouverte():
            return False
        pret = self.leger_chatgpt(r) or r["yt2md"] and (self.profil(r) == "potato" or not self.attend(r))
        if pret and r["premier_lancement_fait"] and not self.installation or garde.raison_pause(r, self.pause_main):
            return False  # la marche normale
        if self.proc:
            if self.etape != "Base commune":
                return False
            if self.proc.poll() is None:
                self.etat = "travail"
                return True
            code = self.proc.returncode
            self.arreter("")
            self.noter(f"fin : {self.etape} (code {code})")
            self.lire_attente_astra()
            self.noter_echec(code)
            self.etape = ""
        if self.en_panne("Base commune") or not self.commune_a_faire(r):
            return False
        self.tour_perso = True
        self.lancer("Base commune", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "commune"], r)
        self.etat = "travail"
        return True

    def pauser(self, minutes=0):
        """Pause demandée ; avec une durée, le travail repart tout seul."""
        self.pause_main, self.pause_jusqua, self.accord = True, time.time() + minutes * 60 if minutes else 0.0, False
        self.reveil.set()

    def reprendre(self):
        self.pause_main, self.pause_jusqua, self.accord = False, 0.0, True
        self.reveil.set()

    def besoin(self):
        """Ce qui attend une action de la personne, "" si rien."""
        if any(q.get("etat") == "attente" for q in C.fiches_conseils(self.donnees)):
            return "question"
        return "accord" if self.etat.startswith("attente de ton accord") else "panne" if self.pannes else ""

    def nouveautes(self):
        """Vidéos que les comptes suivis viennent de publier (cycle\\comptes.py) : regardées avant les autres vidéos de la file. Rend la liste, une seule fois."""
        p = self.donnees / "comptes_avis.json"
        if self.proc or not p.exists():  # l'étape peut encore y écrire
            return []
        liste = [a for a in lire_json(p, []) or [] if isinstance(a, dict) and a.get("url")]
        p.unlink(missing_ok=True)
        attend = [a for a in liste if (self.file / "a_faire" / f"{ident(a['url'])}.txt").exists()]  # déjà regardée ou ratée entre-temps : pas remise
        avant = time.time() - 10 * 365 * 86400
        for n, a in enumerate(attend):
            os.utime(self.file / "a_faire" / f"{ident(a['url'])}.txt", (avant + n, avant + n))  # la file suit les dates : devant les autres vidéos, mais après les recherches (personne ne l'a demandée)
        return attend

    def annoncer(self):
        """Une notification quand la file de vidéos vient de se vider, et quand Argoveil a besoin de la personne ; jamais deux fois la même chose de suite."""
        file, besoin = len(list((self.file / "a_faire").glob("*.txt"))), self.besoin()
        avant, self.file_avant = self.file_avant, file
        besoin_avant, self.besoin_avant = self.besoin_avant, besoin
        r, neuves, self.neuves = self.reglages(), self.neuves + self.nouveautes(), []
        regarder = commune.lire_etat(self.donnees).get("a_regarder") or []
        sujets = {re.split(r" » | : ", x)[0]: x for x in regarder}  # sans les nombres, qui bougent : une notification par problème, pas par mesure
        neufs = [] if self.regarder_avant is None else [x for k, x in sujets.items() if k not in self.regarder_avant]
        self.regarder_avant = set(sujets)
        if not r["notifications"]:
            return
        en = r.get("langue") == "en"
        if neuves:
            noms = ", ".join(dict.fromkeys(str(a.get("compte")) for a in neuves))[:80]
            self.prevenir(("New video from " if en else "Nouvelle vidéo de ") + noms if len(neuves) == 1 else (f"{len(neuves)} new videos from " if en else f"{len(neuves)} nouvelles vidéos de ") + noms,
                          str(neuves[0].get("titre", ""))[:120] + (" — Argoveil will watch it." if en else " — Argoveil va regarder ça."))
        if avant and not file:
            self.prevenir("Your videos are done" if en else "Tes vidéos sont finies",
                          "Argoveil has watched the whole queue. The facts are in “Knowledge”." if en else "Argoveil a regardé toute la file. Les faits arrivent dans « Savoir ».")
        if neufs:
            self.prevenir(f"Shared base: {len(regarder)} thing(s) to look at" if en else f"Base commune : {len(regarder)} chose(s) à regarder", neufs[0][:120])
        if besoin and besoin != besoin_avant:
            self.prevenir("Argoveil needs you" if en else "Argoveil a besoin de toi", {
                "question": "It has a question before it can answer you." if en else "Il a une question à te poser avant de pouvoir te répondre.",
                "accord": "It is waiting for your OK to resume." if en else "Il attend ton accord pour reprendre.",
                "panne": "A step failed several times. Open Argoveil to see why." if en else "Une étape a échoué plusieurs fois. Ouvre Argoveil pour voir pourquoi."}[besoin])

    def echanger(self, r):
        """Un logiciel de création tient la carte graphique : l'échange avec la base commune continue seul (envoi des faits prouvés, réception), sans aucun modèle."""
        if self.proc:
            if self.proc.poll() is None:
                return self.veiller()
            self.finir_echange("")
        if self.profil(r) != "potato" and time.time() - self.echanges_a >= commune.ATTENTE_S and commune.a_faire(self.donnees, r):
            self.echanges_a = time.time()  # une panne ne relance donc rien avant dix minutes
            self.lancer("Base commune", [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), "echanges"], r, echanges=True)

    def finir_echange(self, pourquoi):
        """Relevé tout de suite, même si la reprise attend un accord : sinon sa durée compterait cette attente."""
        code = self.proc.poll()
        self.arreter(pourquoi)
        if code is not None:
            self.noter(f"fin : {self.etape}, échanges seulement (code {code})")
        self.etape, self.echanges = "", False

    def tour(self):
        r = self.reglages()
        # une panne finie reste connue encore un délai, le temps du nouvel essai ; ensuite l'étape n'a plus rien à faire : oubliée
        self.pannes = {nom: fin for nom, fin in self.pannes.items() if time.time() < fin + ATTENTE_PANNE_S}
        if self.commune_d_abord(r):
            return
        if not r["premier_lancement_fait"]:
            if self.proc:
                self.arreter("premier lancement")
            self.etat, self.raison = "attente du premier lancement", ""
            return
        if not self.fenetre_ouverte():  # aucune fenêtre ouverte, ou pas encore de premier signal depuis le démarrage : l'étape et son modèle sont arrêtés, rien n'est perdu
            if self.proc:
                self.arreter("fenêtre fermée")
            self.etape, self.etat = "", "en pause : la fenêtre d'Argoveil est fermée"
            return
        if self.banc_en_cours:
            if self.proc:
                self.arreter("banc d'essai")
            self.etat = "installation du moteur" if self.installation else "banc d'essai en cours"
            self.raison = ""
            return
        fin_choisie = self.pause_main and self.pause_jusqua and time.time() >= self.pause_jusqua
        if fin_choisie:
            self.noter("fin de la pause choisie")
            self.reprendre()
        raison = garde.raison_pause(r, self.pause_main)
        creation = garde.creation(raison)
        if self.echanges and self.proc and not creation:
            self.finir_echange(raison or "carte graphique libre")
        if raison:
            if self.proc and not (self.echanges and creation):
                self.arreter(raison)
            if fin_choisie or not self.raison:  # ni la fin d'une pause minutée, ni un clic d'avant cette pause ne valent accord ; un clic pendant la pause est gardé jusqu'à la reprise
                self.accord = False
            self.raison, self.libre_depuis = raison, None
            self.restes = {**(self.restes or {}), "conseils": int(self.conseils_a_faire())}
            self.pannes, self.astra = {}, {}  # après une pause, nouvel essai sans attendre
            self.etat = "pause"
            if creation:
                self.echanger(r)
            return
        if self.raison:  # la pause vient de finir : on attend le délai, ou l'accord de la personne
            self.libre_depuis = self.libre_depuis or time.time()
            attente = r["delai_reprise_min"] * 60 - (time.time() - self.libre_depuis)
            if r["reprise"] == "demander" and not self.accord:
                self.etat = "attente de ton accord pour reprendre"
                return
            if r["reprise"] == "auto" and attente > 0 and not self.accord:  # « Reprendre » cliqué : tout de suite
                self.etat = f"reprise dans {int(attente // 60)} min {int(attente % 60):02d} s"
                return
            self.noter("reprise")
            if self.echanges_a:  # l'aide à la vérification n'attend pas la fin des dix minutes
                self.echanges_a = 0.0
                commune.noter_etat(self.donnees, prochain=0)
            self.raison, self.accord = "", False
        if self.proc and self.proc.poll() is None:
            if self.etape != ETAPE_CONSEILS[1] and not self.en_panne(ETAPE_CONSEILS[1]) and any(
                "demande" in a or "reponses" in a
                for p in self.boite_conseils() if isinstance(a := lire_json(p), dict)
            ):
                self.arreter("nouvelle question ou réponse")
            elif self.choix_lance and self.choix_lance != choix_ia(r):  # l'étape a lu les réglages à son départ : sans cela, le nouveau choix attendrait la fin du lot de vidéos
                self.arreter("nouveau choix de l'IA")
            else:
                self.etat = "travail"
                self.veiller()
                return
        if self.proc:  # étape finie
            code = self.proc.returncode
            self.arreter("")
            self.noter(f"fin : {self.etape} (code {code})")
            if self.etape == "Analyse des vidéos":
                bilan = lire_json(self.donnees / "analyses" / "bilan_lot.json", {}) or {}
                if bilan.get("astra"):
                    self.noter(bilan["astra"])  # Astra en échec : message clair, ses vidéos ont été analysées avec Qwen
                self.noter_astra(bilan)
            self.lire_attente_astra()
            self.ranger_videos()
            self.noter_echec(code)
        conseil_attend = not self.en_panne(ETAPE_CONSEILS[1]) and self.conseils_a_faire()
        attend = self.profil(r) != "potato" and not conseil_attend and self.attend(r)
        if attend and (self.banc_requis or r["yt2md"]):
            self.etape = ""
            self.etat = "attente du banc d'essai" if attend == "banc" else "moteur vidéo à installer"
            return
        self.ranger_videos()
        self.reprendre_robot()
        self.neuves += self.nouveautes()  # avant de choisir la suite : la nouvelle vidéo passe devant les autres, annoncer() le dit juste après
        suite = self.prochaine_etape(r)
        if suite:
            self.lancer(*suite, r)
            self.etat = "travail"
        elif fins := [f for f in self.pannes.values() if time.time() < f]:
            self.etape = ""
            self.etat = f"en panne, nouvel essai dans {int((min(fins) - time.time()) // 60) + 1} min (détail dans erreurs.log)"
            if time.time() - self.maj_vue >= 60:  # la réparation est peut-être déjà en ligne : elle n'attend pas la fin du délai
                self.maj_vue = time.time()
                if self.maj_avant():
                    self.noter("mise à jour pendant une panne")
        else:
            self.etape, self.etat = "", "rien à faire"

    def boucle(self):
        while not self.arret.is_set():
            self.reveil.clear()
            boite = self.boite_conseils()
            try:
                with self.verrou_tour:
                    if not sauvegardes.en_cours(self.donnees):
                        self.tour()
                        self.annoncer()
            except Exception as e:  # noqa: BLE001 — la boucle ne doit jamais s'arrêter seule
                self.noter(f"erreur du travailleur : {type(e).__name__} {e}")
                mesures.alerter(mesures.signature(traceback.format_exc()), self.reglages())
            # Le connecteur IA tourne dans un autre programme et écrit directement dans la boîte.
            for _ in range(10):
                if self.reveil.wait(0.2) or self.arret.is_set() or self.boite_conseils() - boite:
                    break
        with self.verrou_tour:
            self.arreter("logiciel fermé")

    def etat_public(self):
        return {"etat": self.etat, "etape": self.etape, "raison": self.raison, "pause_main": self.pause_main, "accord": self.accord, "pause_jusqua": self.pause_jusqua if self.pause_main else 0, "restes": self.restes or {}, "astra": self.attente_astra(r_ := self.reglages(), "texte"), "relais": self.relais(r_) and commune.lire_etat(self.donnees).get("mode") != commune.MODE_LECTURE,
                "file": {d: sum(1 for _ in (self.file / d).glob("*.txt")) for d in ("a_faire", "fini", "erreurs")},
                "pannes": {nom: int((fin - time.time()) // 60) + 1 for nom, fin in list(self.pannes.items()) if time.time() < fin},
                "passees": self.passees, "journal": self.journal[-15:]}


def test():
    import tempfile
    from types import SimpleNamespace
    from unittest.mock import patch
    with tempfile.TemporaryDirectory() as d:
        t = Travailleur(d)
        t.profil_mesure = "complet"  # le test ne mesure pas la vraie machine
        assert ident("https://www.youtube.com/watch?v=abcdefghijk") == "abcdefghijk"
        assert ident("https://youtube.com/shorts/abcdefghijk") == "abcdefghijk"
        assert len(ident("https://www.tiktok.com/@x/video/1")) == 11
        assert t.ajouter(["https://youtu.be/abcdefghijk", "pas un lien", "https://youtu.be/abcdefghijk"]) == 1
        assert t.env({"yt2md": ""})["LLAMA_ARG_CACHE_RAM"] == "0"
        vrai_attente, t.skills.en_attente = t.skills.en_attente, lambda: True
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "skills"
        assert t.prochaine_etape({"yt2md": ""}) is None
        t.skills.en_attente = vrai_attente
        vraie_commune, commune.a_faire = commune.a_faire, lambda *a: True
        assert t.prochaine_etape({"yt2md": d, "profil": "potato"})[0] == "Base commune"  # potato : ni vidéo ni Qwen, même avec un moteur et des vidéos en attente
        commune.a_faire = lambda *a: False
        assert t.prochaine_etape({"yt2md": "", "profil": "potato"}) is None and t.profil({"profil": "potato"}) == "potato" and t.profil({"profil": "complet"}) == "complet"
        seul_leger, vrai_reste = {"yt2md": "", "profil": "potato", "analyse": "astra_seul"}, t.a_faire_cycle
        t.a_faire_cycle = lambda r: {"ciel": 3, "recherche": 2}
        nom, cmd = t.prochaine_etape(seul_leger)  # petit PC + « ChatGPT seul » : ChatGPT regarde les vidéos, sans moteur installé
        assert nom == "Analyse des vidéos" and cmd[0] == sys.executable and cmd[-1].endswith("leger.py") and t.leger_chatgpt(seul_leger)
        assert Path(t.env(seul_leger)["CYCLE_YT2MD"]) == t.donnees / "outils_video" / "code" and Path(t.env(seul_leger)["CYCLE_TRAVAIL"]) == t.dossier_travail(seul_leger) and t.env({**seul_leger, "analyse": "qwen"})["CYCLE_YT2MD"] == ""
        assert t.prochaine_etape({**seul_leger, "chercher_videos": True})[0] == "Recherche de vidéos"  # case cochée : il en cherche tout seul
        t.a_faire_cycle = lambda r: {"tri": 1}
        assert t.prochaine_etape(seul_leger)[0] == "Tri par Qwen"
        # « ChatGPT et l'IA du PC » sans carte graphique : ChatGPT fait tout ; sans quota, le petit Qwen aide la base commune
        duo = {**seul_leger, "analyse": "astra", "yt2md": d}
        assert t.prochaine_etape(duo)[0] == "Tri par Qwen" and not t.relais(duo) and commune.C.ia_du_moment(duo)["analyse"] == "astra_seul" and duo["analyse"] == "astra"
        assert commune.C.ia_du_moment({**duo, "profil": "complet"})["analyse"] == "astra" and not t.leger_chatgpt({**duo, "profil": "complet"})
        attente, vus = {"texte": "il reste 0 %", "pour": "video", "reprise": time.time() + 900}, []
        t.astra = {"video": attente}
        commune.a_faire = lambda _, r: vus.append(r["analyse"]) or True
        t.tour_perso = True
        assert not t.relais(duo)  # petit modèle pas encore téléchargé : ChatGPT est attendu, rien n'est annoncé
        import qwen_tri
        petit = Path(d) / "models" / "native-vision" / "models" / qwen_tri.MODELE_CPU
        petit.parent.mkdir(parents=True, exist_ok=True)
        petit.write_bytes(b"x")
        assert t.relais(duo) and t.prochaine_etape(duo)[0] == t.prochaine_etape(duo)[0] == "Base commune" and set(vus) == {"qwen"}  # le tri attend ChatGPT, la base commune avance
        assert not t.relais({**duo, "yt2md": ""}) and not t.relais(seul_leger) and not t.relais({**duo, "profil": "complet"})
        with patch.object(t, "reglages", lambda: {**DEFAUT, **duo}), patch.object(commune, "noter_etat") as note:
            ecrire_json(t.donnees / "astra_attente.json", {"texte": "il reste 0 %", "retour": 0, "pour": "texte"})
            t.lire_attente_astra()
            assert note.call_args.kwargs == {"prochain": 0} and t.etat_public()["relais"]  # tout de suite, sans les 10 minutes données à ChatGPT
            t.etape, t.en_relais, t.rates_astra = "Base commune", True, 3
            t.lire_attente_astra()
            assert t.rates_astra == 3  # le petit Qwen a travaillé : cela ne prouve pas que ChatGPT est revenu
        for relais in (False, True):
            with patch.object(t, "relais", lambda r, v=relais: v), patch.object(t, "maj_avant", lambda: False), patch.object(subprocess, "Popen", side_effect=OSError) as lance:
                try:
                    t.lancer("Base commune", ["python", "-I", "x.py"], {**DEFAUT, **duo})
                except OSError:
                    pass
                assert ("CYCLE_RELAIS" in lance.call_args.kwargs["env"]) is relais
        t.etape, t.en_relais, t.rates_astra, t.astra, t.tour_perso, commune.a_faire = "", False, 0, {}, False, lambda *a: False
        t.a_faire_cycle = vrai_reste
        commune.a_faire = vraie_commune
        assert t.preparer_lot() == ["abcdefghijk"]
        t.ajouter(["https://youtu.be/bbbbbbbbbbb"])
        commune.a_faire, vrai_reste = lambda *a: True, t.a_faire_cycle
        t.a_faire_cycle = lambda r: {"tri": 5}
        assert [t.prochaine_etape({"yt2md": d, "profil": "complet"})[0] for _ in range(4)] == ["Base commune", "Tri par Qwen"] * 2  # chacun son tour
        t.restes, t.compte_a = None, 0.0
        assert t.prochaine_etape({"yt2md": d, "profil": "complet"})[0] == "Base commune" and t.restes["tri"] == 5  # le reste est compté quand même
        vrai_prives, commune.prives.a_passer = commune.prives.a_passer, lambda *a: True
        assert t.prochaine_etape({"yt2md": d, "profil": "complet"})[1][-1] == "prives"  # sans prendre le tour de personne
        commune.prives.a_passer = vrai_prives
        assert t.prochaine_etape({"yt2md": d, "profil": "complet"})[0] == "Tri par Qwen"
        # plus de vidéo : une étape pour ses anciens faits, une pour la base commune, avec ou sans sujet
        t.a_faire_cycle, permis, t.preparer_lot = lambda r: {"relire": 2800}, t.preparer_lot, lambda *a: False
        for buts in ({}, {"x": "y"}):
            assert (vu := [t.prochaine_etape({"yt2md": d, "profil": "complet", "buts": buts})[0] for _ in range(4)]) == ["Base commune", "Recherche poussée"] * 2, vu
        t.a_faire_cycle = lambda r: {}
        assert [t.prochaine_etape({"yt2md": d, "profil": "complet"})[0] for _ in range(3)] == ["Base commune"] * 3  # plus rien à lui : la base commune sans arrêt
        t.a_faire_cycle = lambda r: {"tri": 5}
        assert t.prochaine_etape({"yt2md": d, "profil": "complet"})[0] == "Tri par Qwen"  # du travail arrive pendant ce temps : c'est son tour
        t.preparer_lot = permis
        commune.a_faire, t.a_faire_cycle = vraie_commune, vrai_reste
        vrai_reste, t.a_faire_cycle = t.a_faire_cycle, lambda r: {"video_question": "bbbbbbbbbbb", "recherche": 3}
        assert t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos"
        assert (t.dossier_travail(t.reglages()) / "ids_actifs.txt").read_text(encoding="utf-8").split() == ["bbbbbbbbbbb"]  # la question d'abord
        assert t.ajouter(["https://youtu.be/ccccccccccc", "https://youtu.be/abcdefghijk"], True) == 1 and t.premiers() == ["ccccccccccc", "abcdefghijk"]
        t.a_faire_cycle = lambda r: {"traduire": 5, "relire": 2, "sans_but": 7}
        assert t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos"  # demandée en premier : devant les recherches et les traductions
        gardees, t.premiers = t.premiers, lambda: []
        # une vidéo, puis toutes ses recherches et toutes les traductions, puis seulement la vidéo suivante
        attend = {}
        t.a_faire_cycle = lambda r: {**attend, "recherche": 0}
        suite = []
        for _ in range(12):
            nom, cmd = t.prochaine_etape({"yt2md": d})
            suite.append("vidéo" if nom == "Analyse des vidéos" else cmd[-1])
            if suite[-1] == "vidéo":
                assert len((t.dossier_travail(t.reglages()) / "ids_actifs.txt").read_text(encoding="utf-8").split()) == 1
                attend.update(relire=3, traduire=2)
            else:
                attend[{"anciens": "relire"}.get(cmd[-1], cmd[-1])] -= 1
        assert suite == ["vidéo", "anciens", "anciens", "anciens", "traduire", "traduire"] * 2, suite
        t.a_faire_cycle = lambda r: {"relire": 3, "traduire": 2, "recherche": 4}
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "anciens"  # aucune nouvelle vidéo n'est cherchée non plus
        t.pannes["Recherche poussée"] = time.time() + 60
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "traduire"
        t.pannes["Traduction des faits communs"] = time.time() + 60
        t.a_faire_cycle = lambda r: {"relire": 3, "traduire": 2}
        assert t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos"  # en panne : mises de côté, les vidéos ne sont jamais bloquées
        t.pannes.clear()
        complet = {**DEFAUT, "yt2md": d, "profil": "complet"}
        t.a_faire_cycle = lambda r: {"secondes": 5}
        assert t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos"  # une 2e recherche ne passe jamais avant une vidéo
        file_, t.file = t.file, Path(d, "file_vide")
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "secondes"
        t.a_faire_cycle = lambda r: {"secondes": 5, "pauvres": 9}
        assert {(e := t.prochaine_etape({"yt2md": d})) and e[1][-1] for _ in range(4)} == {"pauvres", None}  # un tour sur deux pour les pages : l'autre n'est pas pour elles
        t.pannes["Pages web"] = time.time() + 60
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "secondes"  # pages mises de côté après une panne : on ne les attend pas
        del t.pannes["Pages web"]
        t.a_faire_cycle, communes = lambda r: {"secondes": 5}, t.commune_a_faire
        t.commune_a_faire = lambda r: True
        assert {t.prochaine_etape({"yt2md": d})[1][-1] for _ in range(4)} == {"commune"}
        t.commune_a_faire, t.tour_perso = communes, False
        t.a_faire_cycle = lambda r: {"secondes": 5, "recherche": 1}
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "recherche"
        t.a_faire_cycle = lambda r: {"secondes": 5, "web_repos": time.time() + 600}
        assert t.prochaine_etape({"yt2md": d}) is None
        t.file = file_
        t.restes = {"secondes": 5}
        assert not t.recherches_avant(complet)  # n'empêche pas de prendre une vidéo commune
        t.a_faire_cycle = lambda r: {"relire": 3, "approfondir": 4, "web_repos": time.time() + 600}
        assert [t.prochaine_etape({"yt2md": d})[0] for _ in range(2)] == ["Analyse des vidéos"] * 2 and not t.recherches_avant(complet)  # web saturé : les vidéos passent, le compte reste vrai
        assert t.restes["relire"] == 3 and sum("recherche web saturée" in x for x in t.journal) == 3  # une ligne par repos (ici l'heure change à chaque appel)
        for restes, avant in (({"relire": 1}, True), ({"approfondir": 1}, True), ({"traduire": 1}, True), ({"relire": 0, "tri": 5}, False), (None, False)):
            t.restes = restes
            assert t.recherches_avant(complet) is avant, restes
        t.restes, t.astra = {"relire": 1}, {"texte": {"texte": "x", "pour": "texte", "reprise": time.time() + 60}}
        assert not t.recherches_avant({**complet, "analyse": "astra_seul"}) and t.recherches_avant(complet)  # quota ChatGPT du travail de fond épuisé : la vidéo commune peut être prise
        t.astra = {}
        t.premiers = gardees
        t.a_faire_cycle = lambda r: {"approfondir": 9}
        assert t.prochaine_etape({"yt2md": d})[0] == "Recherche poussée"  # le savoir déjà là d'abord, même avant une vidéo demandée
        demandees, t.premiers = t.premiers, lambda: []
        t.a_faire_cycle, t.tour_anciens = lambda r: {"approfondir": 9, "relire": 7000}, False
        assert [t.prochaine_etape({"yt2md": d})[1][-1] for _ in range(4)] == ["approfondir", "anciens"] * 2  # une recherche sur deux pour les anciens
        t.a_faire_cycle = lambda r: {"approfondir": 9, "relire": 7000, "tri": 1}
        assert t.prochaine_etape({"yt2md": d})[0] == "Tri par Qwen"
        t.a_faire_cycle, t.tour_anciens = lambda r: {"approfondir": 0, "relire": 7000}, True
        assert [t.prochaine_etape({"yt2md": d})[1][-1] for _ in range(3)] == ["anciens"] * 3  # jusqu'au dernier, avant les vidéos
        t.premiers, t.tour_anciens = demandees, True
        assert t.premiers() and t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos" and t.tour_anciens  # vidéo demandée : d'abord, et le tour est gardé
        t.tour_anciens = False
        t.a_faire_cycle = lambda r: {"recherche": 3}
        assert t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos"  # demandées en premier : avant la recherche de vidéos
        assert (t.dossier_travail(t.reglages()) / "ids_actifs.txt").read_text(encoding="utf-8").split() == ["ccccccccccc"]  # une à la fois, dans l'ordre demandé
        (t.file / "a_faire" / "ccccccccccc.txt").unlink()
        (t.file / "en_premier.txt").unlink()
        t.premiers, t.a_faire_cycle = lambda: [], lambda r: {"pauvres": 9, "approfondir": 9}
        assert [t.prochaine_etape({"yt2md": d})[1][-1] for _ in range(4)] == ["pauvres", "approfondir"] * 2  # chacun son tour
        t.premiers, t.tour_pauvres = lambda: ["abcdefghijk"], False
        t.a_faire_cycle = lambda r: {"pauvres": 9}
        assert t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos"  # vidéo demandée : d'abord
        t.premiers, t.a_faire_cycle = demandees, lambda r: {"documents": 1, "pages": 2}
        t.tour_anciens = False
        nom, cmd = t.prochaine_etape({"yt2md": d})
        assert nom == "Lecture des documents" and cmd[-1] == "documents"
        t.a_faire_cycle = lambda r: {"revoir": 2, "bouge": 1}
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "revoir"  # un projet a bougé : avant les vidéos
        t.a_faire_cycle = lambda r: {"revoir": 2}
        assert t.prochaine_etape({"yt2md": d})[1][-1] == "revoir"  # les vieux faits sont revus avant une nouvelle vidéo
        t.a_faire_cycle = lambda r: {"depots": 4}
        assert t.prochaine_etape({"yt2md": d})[0] == "Suivi des projets GitHub"
        t.a_faire_cycle = lambda r: {}
        assert t.prochaine_etape({"yt2md": d})[0] == "Analyse des vidéos"
        # « Astra seul » sans quota : les vidéos attendent, le reste continue ; une heure au plus ; un autre réglage ne change rien
        seul = {"yt2md": d, "analyse": "astra_seul", "profil": "complet"}
        t.noter_astra({"astra_attente": {"texte": "il reste 3 %", "retour": time.time() + 90_000, "video": ""}})
        assert 3500 < t.astra["video"]["reprise"] - time.time() <= 3600 and t.attente_astra(seul)["texte"] == "il reste 3 %"
        assert (t.prochaine_etape(seul) or ("",))[0] != "Analyse des vidéos" and t.prochaine_etape({**seul, "analyse": "qwen"})[0] == "Analyse des vidéos"
        t.astra["video"]["reprise"] = 0
        # travail de fond sans quota : la vérification attend, les vidéos et les demandes continuent
        ecrire_json(t.donnees / "astra_attente.json", {"texte": "il reste 40 %", "retour": 0, "pour": "texte"})
        t.lire_attente_astra()
        reste_d_avant, t.a_faire_cycle = t.a_faire_cycle, lambda r: {"verif": 5, "questions": 1}
        assert t.prochaine_etape(seul)[0] == "Demandes de ton IA" and t.prochaine_etape({**seul, "analyse": "astra"})[0] == "Vérification par Qwen"
        assert not (t.donnees / "astra_attente.json").exists() and t.attente_astra(seul, "texte")["pour"] == "texte" and not t.attente_astra(seul)
        t.a_faire_cycle = lambda r: {"verif": 5}
        assert t.prochaine_etape(seul)[0] == "Analyse des vidéos"
        t.astra.pop("texte")
        assert t.prochaine_etape(seul)[0] == "Vérification par Qwen"
        t.a_faire_cycle = reste_d_avant
        assert t.prochaine_etape(seul)[0] == "Analyse des vidéos"
        # même vidéo en panne : gardée en file deux fois, mise de côté la troisième
        reprise = lambda: round(t.astra["video"]["reprise"] - time.time())  # noqa: E731
        t.rates_astra, attentes = 0, []
        for _ in range(5):  # panne courte de ChatGPT : essais rapprochés, la vidéo ne compte qu'un échec
            t.noter_astra({"astra_attente": {"texte": "erreur de Codex", "retour": 0, "video": "bbbbbbbbbbb"}})
            attentes.append(reprise())
        assert attentes == [60, 120, 300, 600, 600] and t.echecs_astra == {"bbbbbbbbbbb": 1}, attentes
        t.etape = "Base commune"
        t.lire_attente_astra()
        assert t.rates_astra == 0  # une tâche finie sans attente : la prochaine panne repart d'une minute
        t.etape, t.echecs_astra = "", {}
        for n in range(1, ESSAIS_MAX + 1):
            t.compte_astra.clear()
            t.noter_astra({"astra_attente": {"texte": "panne", "retour": 0, "video": "bbbbbbbbbbb"}})
            assert (t.file / "a_faire" / "bbbbbbbbbbb.txt").exists() == (n < ESSAIS_MAX), n
        os.replace(t.file / "erreurs" / "bbbbbbbbbbb.txt", t.file / "a_faire" / "bbbbbbbbbbb.txt")
        t.noter_astra({})
        assert not t.astra and not t.echecs_astra
        t.a_faire_cycle = vrai_reste
        (t.file / "a_faire" / "bbbbbbbbbbb.txt").unlink()
        moteur = Path(d) / "yt2md"
        assert t.dossier_travail({"yt2md": str(moteur)}).is_relative_to(moteur) and t.dossier_travail({"yt2md": ""}) == t.donnees / "travail"
        # lancé avec -I : le moteur vidéo doit trouver ses fichiers voisins (il s'arrête ensuite sur la variable absente)
        s = subprocess.run([sys.executable, "-I", "-c", f"import runpy; runpy.run_path({str(RACINE / 'moteur' / 'lot.py')!r})"],
                           capture_output=True, text=True, env={k: v for k, v in os.environ.items() if not k.startswith("CYCLE_")})
        assert "No module named 'base_lot'" not in s.stderr, s.stderr[-300:]
        t.tour()
        assert t.etat == "attente du premier lancement"
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True})
        # aucun signal de vie depuis le démarrage (lancement sans fenêtre) : aucune étape lancée, et les téléchargements de travail attendent
        from unittest.mock import patch as simule
        assert t.vie is None and not t.fenetre_ouverte()
        with simule.object(t, "lancer") as lancer, simule.object(t, "prochaine_etape", return_value=("x", ["y"])):
            t.tour()
            lancer.assert_not_called()
        assert t.etat.startswith("en pause : la fenêtre") and not t.premiere_vie.is_set()
        fini = threading.Event()
        attente = threading.Thread(target=lambda: (t.attendre_fenetre(), fini.set()), daemon=True)
        attente.start()
        assert not fini.wait(0.3)
        t.signe_de_vie()  # premier signal authentifié de la page
        assert fini.wait(5) and t.premiere_vie.is_set() and t.fenetre_ouverte()
        t.vie = time.monotonic() - FENETRE_S - 1
        assert not t.fenetre_ouverte()
        # mise à jour sans clic : regardée au départ d'une tâche, qui n'est alors pas lancée ; l'étape en cours, elle, n'est jamais coupée
        with simule.object(t, "maj_avant", return_value=True) as avant, simule.object(subprocess, "Popen") as ouvrir:
            t.lancer("Base commune", [sys.executable, "-I", "x.py"], t.reglages())
            assert avant.called and not ouvrir.called and t.proc is None and t.etape == ""
        # bilan d'échec plus vieux que la vidéo remise dans la file : elle reste à faire ; plus récent : elle part en échec
        (t.donnees / "analyses").mkdir(exist_ok=True)
        b, v = t.donnees / "analyses" / "bilan_lot.json", t.file / "a_faire" / "abcdefghijk.txt"
        b.write_text('{"erreurs": {"abcdefghijk": "panne"}}', encoding="utf-8")
        os.utime(b, (1000, 1000)), os.utime(v, (2000, 2000))
        t.ranger_videos()
        assert v.exists()
        os.utime(b, (3000, 3000))
        t.ranger_videos()
        assert not v.exists() and (t.file / "erreurs" / "abcdefghijk.txt").exists()
        os.replace(t.file / "erreurs" / "abcdefghijk.txt", v), b.unlink()
        # « pris pour un robot » : un seul nouvel essai, 6 h après, une vidéo à la fois, en fin de file, retenu après un redémarrage
        ids_r = ("rrrrrrrrrr1", "rrrrrrrrrr2")
        for i in ids_r:
            (t.file / "erreurs" / f"{i}.txt").write_text("https://youtu.be/" + i + "\n", encoding="utf-8")
            t.noter_raison(i, "robot")
        dans = lambda dossier: sorted(p.stem for p in (t.file / dossier).glob("rrr*.txt"))
        avant_r = time.time()
        t.reprendre_robot()
        assert not dans("a_faire")
        with simule.object(time, "time", lambda: avant_r + ROBOT_ATTENTE_S + 60):
            t.reprendre_robot()
            t.reprendre_robot()
            assert dans("a_faire") == [ids_r[0]] and dans("erreurs") == [ids_r[1]]
            t2 = Travailleur(t.donnees)  # redémarrage : l'essai est retenu
            os.replace(t2.file / "a_faire" / f"{ids_r[0]}.txt", t2.file / "erreurs" / f"{ids_r[0]}.txt")
            t2.noter_raison(ids_r[0], "robot")  # second refus : elle reste dans les erreurs, et l'autre attend encore 6 h
            t2.reprendre_robot()
            assert not dans("a_faire")
        with simule.object(time, "time", lambda: avant_r + 3 * ROBOT_ATTENTE_S):
            t2.reprendre_robot()
            assert dans("a_faire") == [ids_r[1]] and dans("erreurs") == [ids_r[0]]
        for p in [*t.file.glob("*/rrr*.txt"), t.donnees / "video_robot.json"]:
            p.unlink()
        # fenêtre fermée depuis plus de FENETRE_S : pause, l'étape en cours est arrêtée ; une fenêtre revient : on repart
        from unittest.mock import Mock, patch
        t.vie = time.monotonic() - FENETRE_S - 1
        t.reveil.clear()
        with patch.object(t, "arreter") as arreter:
            t.proc = Mock()
            t.tour()
            arreter.assert_called_once_with("fenêtre fermée")
        t.proc = None
        assert t.etat.startswith("en pause : la fenêtre") and not t.reveil.is_set()
        t.signe_de_vie()
        assert t.reveil.is_set()
        t.pause_main = True
        t.tour()
        assert t.etat == "pause" and t.raison == "pause demandée"
        # « Pause 2 heures » : repart tout seul à l'heure dite, jamais avant ; une pause sans durée ne finit pas seule
        t.pauser(120)
        t.tour()
        assert t.pause_main and 7100 < t.etat_public()["pause_jusqua"] - time.time() <= 7200
        t.pauser()
        t.tour()
        assert t.pause_main and t.pause_jusqua == 0
        t.pauser(120)
        t.pause_jusqua = time.time() - 1
        with simule.object(garde, "raison_pause", lambda r, p=False: "x" if not p else "pause demandée"):
            t.tour()
        assert not t.pause_main and t.raison == "x"
        for texte, code in (("Transcription ou préparation : ERROR: [TikTok] 7: Your IP address is blocked from accessing this post | Command '['x', 'private']' returned", "bloquee"),
                            ("x : ERROR: [youtube] a: Private video. Sign in if you've been granted access", "privee"), ("ERROR: [youtube] a: Sign in to confirm you’re not a bot", "robot"),
                            ("Transcription ou préparation : Command '['yt-dlp', '--no-check-connection']'", "inconnue"), ("ERROR: [Instagram] D: No video formats found!", "sans_video")):
            assert raison_echec(texte) == code, (texte, raison_echec(texte))
        c = Travailleur(Path(d) / "comptes")
        tt = "https://www.tiktok.com/@x/video/7722257662485875999"  # vidéo de la liste commune ajoutée ensuite par la personne : elle devient la sienne
        ecrire_json(c.donnees / "commune_videos.json", {ident(tt): {"theme": "divers", "but": "tout"}, "ddddddddddd": {"theme": "ia", "but": "b"}})
        c.ajouter([tt])
        assert list(lire_json(c.donnees / "commune_videos.json", {})) == ["ddddddddddd"]
        (c.file / "a_faire" / f"{ident(tt)}.txt").unlink()
        c.regler(notifications=True, langue="fr")
        dits_c = []
        c.prevenir = lambda titre, texte: dits_c.append(titre)
        c.ajouter(["https://youtu.be/aaaaaaaaaaa", "https://youtu.be/bbbbbbbbbbb"])
        ecrire_json(c.donnees / "comptes_avis.json", [{"compte": "@x", "url": "https://youtu.be/bbbbbbbbbbb", "titre": "T"}])
        c.annoncer(), c.annoncer()
        assert dits_c == ["Nouvelle vidéo de @x"] and c.premiers() == [] and min((c.file / "a_faire").glob("*.txt"), key=lambda p: p.stat().st_mtime).stem == "bbbbbbbbbbb" and not (c.donnees / "comptes_avis.json").exists(), dits_c
        # l'étape « comptes » vient de finir avec d'autres vidéos en attente : annoncée au même tour, et seule dans le lot
        c.profil_mesure, fini = "complet", SimpleNamespace(returncode=0, poll=lambda: 0)
        c.regler(premier_lancement_fait=True, yt2md=str(d), commune_choix="chez_moi")
        c.ajouter(["https://youtu.be/ccccccccccc"])
        ecrire_json(c.donnees / "comptes_avis.json", [{"compte": "@x", "url": f"https://youtu.be/{i * 11}", "titre": "T"} for i in "cz"])
        (c.file / "a_faire" / "bbbbbbbbbbb.txt").unlink()
        c.proc, c.etape, dits_c[:] = fini, "Comptes suivis", []
        c.arreter = lambda raison: setattr(c, "proc", None)
        c.fenetre_ouverte, c.commune_d_abord, c.attend, c.a_faire_cycle = lambda: True, lambda r: False, lambda r: "", lambda r: {}
        c.lancer = lambda nom, cmd, r: setattr(c, "proc", fini)
        with simule.object(garde, "raison_pause", lambda r, p=False: ""):
            c.tour()
        c.annoncer()
        assert dits_c == ["Nouvelle vidéo de @x"] and (c.dossier_travail(c.reglages()) / "ids_actifs.txt").read_text(encoding="utf-8").split() == ["ccccccccccc"], dits_c
        assert not (c.file / "a_faire" / "zzzzzzzzzzz.txt").exists()  # plus dans la file : pas remise
        c.a_faire_cycle = lambda r: {"tri": 9, "verif": 99, "comptes": 1}
        assert c.prochaine_etape(c.reglages())[0] == "Comptes suivis"  # quelques secondes : n'attend pas des milliers de faits à vérifier
        c.noter_raison("aaaaaaaaaaa", "privee")
        assert lire_json(c.donnees / "video_echecs.json") == {"aaaaaaaaaaa": "privee"}
        # notifications : file qui vient de se vider, besoin nouveau ; une seule fois, et jamais si la case est décochée
        dits, n = [], Travailleur(Path(d) / "notifications")  # sa propre file, vide
        n.prevenir, n.etat = lambda a, b: dits.append(a), "travail"
        seule = n.file / "a_faire" / "n.txt"
        with simule.object(C, "fiches_conseils", lambda d: []):
            n.annoncer()
            seule.write_text("u", encoding="utf-8")
            n.annoncer()
            seule.unlink()
            for _ in range(3):
                n.annoncer()
            assert dits == ["Tes vidéos sont finies"], dits
            n.pannes = {"Tri par Qwen": 1.0}
            n.annoncer()
            n.annoncer()
            assert dits[1:] == ["Argoveil a besoin de toi"], dits
            n.regler(notifications=False, langue="en")
            n.etat = "attente de ton accord pour reprendre"
            n.annoncer()
            assert len(dits) == 2
        t.pause_main = False
        vrai, garde.raison_pause = garde.raison_pause, lambda *a: ""  # le test ne dépend pas d'un jeu ouvert sur ce PC
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True, "reprise": "demander"})
        t.tour()
        assert t.etat.startswith("attente de ton accord"), t.etat
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True, "reprise": "auto", "delai_reprise_min": 5})
        t.tour()
        assert t.etat.startswith("reprise dans"), t.etat
        t.accord = True  # « Reprendre » cliqué : plus d'attente
        t.tour()
        assert not t.etat.startswith("reprise dans") and not t.raison and not t.accord, t.etat
        # Blender : seul l'échange avec la base commune passe, une fois par dix minutes ; un jeu l'arrête aussi
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True, "reprise": "demander", "commune_choix": "commune"})
        lances, arrets, prise, etats = [], [], ["carte graphique prise par : blender"], []
        class Etape:
            fini, returncode = None, 0
            poll = lambda self: self.fini  # noqa: E731
        def lancer_(nom, cmd, r_, echanges=False):
            lances.append(cmd[-1])
            t.proc, t.etape, t.echanges = Etape(), nom, echanges
        def arreter_(pourquoi):
            arrets.append(pourquoi)
            t.proc = None
        with simule.object(garde, "raison_pause", lambda r, p=False: prise[0]), simule.object(t, "lancer", lancer_), simule.object(t, "arreter", arreter_), \
                simule.object(t, "veiller", lambda: None), simule.object(t, "commune_d_abord", lambda r_: False), simule.object(commune, "a_faire", lambda *a: True), simule.object(commune, "noter_etat", lambda d_, **x: etats.append(x)):
            t.proc, t.etape, t.echanges = Etape(), "Vérification par Qwen", False
            t.tour()
            assert lances == ["echanges"] and arrets == ["carte graphique prise par : blender"] and t.etat == "pause"  # l'étape lourde s'arrête d'abord
            t.tour()
            assert t.proc and len(arrets) == 1
            t.proc.fini = 0
            t.tour()
            t.tour()
            assert lances == ["echanges"] and t.proc is None  # pas avant dix minutes, même après une panne
            t.echanges_a -= commune.ATTENTE_S
            t.tour()
            prise[0] = "jeu lancé : x"
            t.tour()
            assert lances == ["echanges"] * 2 and arrets[-1] == "jeu lancé : x" and t.proc is None
            t.echanges_a = 0.0
            t.tour()
            assert len(lances) == 2  # un jeu : rien
            prise[0] = "carte graphique prise par : blender"
            t.tour()
            prise[0] = ""
            t.tour()  # Blender fermé : l'échange est relevé avant l'accord
            assert t.proc is None and arrets[-1] == "carte graphique libre" and not t.echanges and t.etat.startswith("attente de ton accord")
            t.raison, t.etape, t.echanges, t.echanges_a = "", "", False, 0.0
        # « Reprendre » cliqué pendant que la carte est encore prise : on attend qu'elle soit libre, puis on repart sans second clic ; une nouvelle pause redemande
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True, "reprise": "demander"})
        prise = [""]
        with simule.object(garde, "raison_pause", lambda r, p=False: "pause demandée" if p else prise[0]):
            t.reprendre()  # aucune pause en cours : ce clic ne vaut pas pour la suivante
            prise[0] = "jeu lancé : x"
            t.tour()
            prise[0] = ""
            t.tour()
            assert t.etat.startswith("attente de ton accord"), t.etat
            t.pauser()
            t.tour()
            t.reprendre()
            prise[0] = "carte graphique prise par : x"
            t.tour()
            assert t.etat == "pause" and t.accord
            prise[0] = ""
            t.tour()
            assert not t.raison and not t.accord, t.etat
            t.pauser()
            t.tour()
            t.reprendre()
            prise[0] = "carte graphique prise par : x"
            t.tour()
            assert t.etat_public()["accord"]  # la page montre alors « Pause », pour changer d'avis
            t.pauser()  # il change d'avis : l'ancien clic ne compte plus
            t.pause_main = False
            prise[0] = ""
            t.tour()
            assert t.etat.startswith("attente de ton accord"), t.etat
            # pause minutée finie fenêtre fermée, puis jeu : ce n'est pas un clic
            t.pauser(120)
            t.tour()
            t.pause_jusqua, vie, t.vie = time.time() - 1, t.vie, None
            t.tour()
            t.vie, prise[0] = vie, "jeu lancé : x"
            t.tour()
            prise[0] = ""
            t.tour()
            assert t.etat.startswith("attente de ton accord"), t.etat
            # clic pendant un jeu, puis banc d'essai qui efface la raison : le clic ne vaut pas pour le jeu suivant
            prise[0] = "jeu lancé : x"
            t.tour()
            t.reprendre()
            t.banc_en_cours = True
            t.tour()
            t.banc_en_cours = False
            t.tour()
            prise[0] = ""
            t.tour()
            assert t.etat.startswith("attente de ton accord"), t.etat
            t.reprendre()
            t.tour()
        from unittest.mock import Mock, patch
        message = t.donnees / "conseils_a_ajouter" / "1.json"
        ecrire_json(message, {"demande": "Quelle peinture choisir ?"})
        assert t.prochaine_etape({"yt2md": ""})[1][-1] == "conseils"
        with patch.object(t, "lancer") as lancer, patch.object(garde, "raison_pause", return_value="jeu lancé"):
            t.tour()
            assert t.etat == "pause"
            lancer.assert_not_called()
        t.raison = ""
        with patch.object(t, "lancer") as lancer, patch(__name__ + ".vider_groupe") as vider:
            t.proc, t.etape = Mock(**{"poll.return_value": None}), "Tri par Qwen"
            t.tour()
            vider.assert_called_once()
            assert lancer.call_args.args[1][-1] == "conseils" and not t.echecs and not t.pause_main
            vider.reset_mock()
            lancer.reset_mock()
            t.proc, t.etape = Mock(**{"poll.return_value": None}), ETAPE_CONSEILS[1]
            t.tour()
            vider.assert_not_called()
            lancer.assert_not_called()
        t.proc, t.etape = None, ""
        message.unlink()
        t.banc_requis = True
        t.tour()
        assert t.etat == "moteur vidéo à installer", t.etat
        # passé de la version légère à la complète (vu sur une RX 5700 XT, 22/12/2026) : le moteur léger reste branché, il faut installer le moteur vidéo, pas lancer un essai
        faux = Path(d) / "moteur_marque"
        faux.mkdir()
        for profil, fait, voulu in (("potato", False, "moteur"), ("potato", True, "moteur"), ("amd", False, ""), ("", False, "banc"), ("", True, "")):
            ecrire_json(faux / moteur_video.MARQUE, {"profil": profil} if profil else {})
            assert t.attend({"yt2md": str(faux), "banc": {"fait": fait}}) == voulu, (profil, fait)
        assert t.attend({"yt2md": ""}) == "moteur"
        # moteur AMD branché à la main (workstation, 24/12/2026) : prêt sans banc ni marque, et la reprise choisie après un jeu est respectée
        ecrire_json(faux / moteur_video.MARQUE, {})
        dll = faux / "models" / "native-vision" / "bin" / "ggml-vulkan.dll"
        dll.parent.mkdir(parents=True)
        dll.touch()
        with patch.object(commune.C, "memoire_nvidia", lambda: 11000):
            assert t.attend({"yt2md": str(faux), "banc": {"fait": False}}) == "banc"
        pris = {**t.reglages(), "commune_choix": "commune", "profil": "complet", "yt2md": str(faux), "banc": {"fait": False}, "premier_lancement_fait": True, "reprise": "demander"}
        with patch.object(commune.C, "memoire_nvidia", lambda: 0), patch.object(commune, "a_faire", lambda *a: True), patch.object(garde, "raison_pause", lambda *a: ""), \
                patch.object(t, "reglages", lambda: pris), patch.object(t, "lancer") as parti, patch.object(t, "raison", "jeu", create=True), patch.object(t, "accord", False):
            assert t.attend(pris) == ""
            t.tour()
            assert t.etat == "attente de ton accord pour reprendre" and not parti.called, t.etat
        t.banc_en_cours = True
        t.tour()
        assert t.etat == "banc d'essai en cours", t.etat
        # moteur qui plante : jamais relancé sans fin (vraies étapes qui s'arrêtent sur une erreur)
        t.banc_requis = t.banc_en_cours = False
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True, "yt2md": str(moteur), "commune_lire": False})  # sans la vraie base commune
        t.raison, t.a_faire_cycle = "", lambda r: {}
        suivi = t.dossier_travail(t.reglages()) / "progression.json"

        def planter(video):
            """Fait tourner la boucle avec un moteur qui plante ; renvoie le nombre de lancements (10 = sans fin)."""
            code = "import sys; sys.exit(3)" if not video else (
                f"import pathlib, sys; pathlib.Path({str(suivi)!r}).write_text('{{\"video\": \"{video}\"}}'); sys.exit(3)")
            script = Path(d) / "panne.py"
            script.write_text(code, encoding="utf-8")
            lancer, n = t.lancer, []
            t.lancer = lambda nom, cmd, r: (n.append(1), lancer(nom, [sys.executable, "-I", str(script)], r))
            while len(n) < 10:
                t.tour()
                if not t.proc:
                    break
                t.proc.wait()
            t.lancer = lancer
            return len(n)
        assert planter("") == ESSAIS_MAX and t.etat.startswith("en panne"), t.etat
        assert (t.file / "a_faire" / "abcdefghijk.txt").exists()  # aucune vidéo en cause : rien n'est perdu
        # une étape en panne ne bloque plus les autres ; la réparation en ligne est prise pendant l'attente, une demande par minute au plus
        assert t.en_panne("Analyse des vidéos") and t.prochaine_etape(t.reglages()) is None
        vrai_reste, t.a_faire_cycle = t.a_faire_cycle, lambda r: {"tri": 1, "video_question": "abcdefghijk"}
        assert t.prochaine_etape(t.reglages())[0] == "Tri par Qwen"
        t.pannes["Tri par Qwen"] = time.time() + 60
        assert t.prochaine_etape(t.reglages()) is None
        del t.pannes["Tri par Qwen"]
        t.a_faire_cycle, vraie_maj, demandes, t.maj_vue = vrai_reste, t.maj_avant, [], 0.0
        t.maj_avant = lambda: demandes.append(1)
        t.tour()
        t.tour()
        assert len(demandes) == 1 and t.etat.startswith("en panne"), (demandes, t.etat)
        t.maj_avant = vraie_maj
        t.pannes["Analyse des vidéos"] = 1.0
        assert planter("") == 1 and t.etat.startswith("en panne")  # au nouvel essai : un seul lancement, puis attente
        # question en attente et sa recherche en panne : l'étape en cours n'est pas coupée
        vraie_boite, t.boite_conseils = t.boite_conseils, lambda: [Path(d) / "question.json"]
        ecrire_json(Path(d) / "question.json", {"demande": "?"})
        t.pannes, t.proc, t.etape, t.choix_lance = {ETAPE_CONSEILS[1]: time.time() + 60}, SimpleNamespace(poll=lambda: None), "Tri par Qwen", None
        t.tour()
        assert t.proc and t.etat == "travail" and list(t.etat_public()["pannes"]) == [ETAPE_CONSEILS[1]], t.etat
        t.boite_conseils, t.proc, t.etape = vraie_boite, None, ""
        (Path(d) / "question.json").unlink()
        # le tri est en panne aussi : c'est le moteur, la vidéo reste en file ; même fin pour les deux ; une panne de réseau ne compte pas
        fin = time.time() + 60
        t.pannes, t.echecs = {"Tri par Qwen": fin}, {}
        assert planter("abcdefghijk") == ESSAIS_MAX and t.pannes["Analyse des vidéos"] == fin
        assert (t.file / "a_faire" / "abcdefghijk.txt").exists() and t.besoin() == "panne"
        t.pannes, t.echecs = {"Tri par Qwen": time.time() - 5}, {}  # délai fini à l'instant : le moteur est encore suspect, la vidéo est épargnée
        assert planter("abcdefghijk") == ESSAIS_MAX and (t.file / "a_faire" / "abcdefghijk.txt").exists() and t.epargnees == {"abcdefghijk": 2}
        t.pannes = {"Tri par Qwen": time.time() - 5}
        assert planter("abcdefghijk") == 1 and (t.file / "erreurs" / "abcdefghijk.txt").exists()  # la troisième fois, elle sort
        os.replace(t.file / "erreurs" / "abcdefghijk.txt", t.file / "a_faire" / "abcdefghijk.txt")
        t.pannes, t.echecs, t.epargnees = {"Base commune": time.time() + 60, "Tri par Qwen": 1.0}, {}, {}  # réseau, ou vieille panne oubliée : la vidéo est en cause
        assert planter("abcdefghijk") == ESSAIS_MAX and list(t.pannes) == ["Base commune"], (t.etat, t.pannes)
        assert (t.file / "erreurs" / "abcdefghijk.txt").exists()
        t.etape = "Base commune"
        t.noter_echec(0)
        assert not t.pannes and not t.besoin()  # réussie : plus rien à signaler
        # la base commune signale un problème : une notification, pas une de plus quand ses nombres changent, aucune au démarrage
        dites, vrai_lire, vrai_prevenir = [], commune.lire_etat, t.prevenir
        try:
            t.prevenir, t.regarder_avant = lambda titre, texte: dites.append(texte), None
            for liste, n in ((["erreur KeyError cycle/a.py:1 : 2 fois"], 0), (["erreur KeyError cycle/a.py:1 : 5 fois", "« lecture de page » échoue 25 % du temps (10 sur 40)"], 1),
                             (["« lecture de page » échoue 27 % du temps (12 sur 44)"], 1), (["« recherche web » échoue 27 % du temps (12 sur 44)"], 2)):
                commune.lire_etat = lambda d, l=liste: {**vrai_lire(d), "a_regarder": l}
                t.annoncer()
                assert len([x for x in dites if "échoue" in x or "erreur" in x]) == n, dites
        finally:
            commune.lire_etat, t.prevenir = vrai_lire, vrai_prevenir
        # une étape muette est signalée une seule fois, jamais arrêtée ; un PC sorti de veille ne l'est pas
        dites, vrai_alerter, mesures.alerter = [], mesures.alerter, lambda cle, r=None: dites.append(cle)
        try:
            t.etape, t.veille_a = "Tri par Qwen", 0.0
            for age, attendu in ((0, 0), (MUETTE_S + 9, 1), (MUETTE_S + 9, 1)):
                for p in filter(Path.exists, (*(t.donnees / "avancement").glob("*.json"), t.dossier_travail(t.reglages()) / "progression.json")):
                    os.utime(p, (time.time() - age,) * 2)
                t.veiller()
                t.veille_depuis -= age
                t.veille_a -= 61
                t.veiller()
                assert dites == ["sans avancer Tri par Qwen"] * attendu, dites
            dites.clear()
            travail = t.dossier_travail(t.reglages())  # vidéo de plus de 45 min : seule fenetre.json avance
            travail.mkdir(parents=True, exist_ok=True)
            fenetre = travail / "fenetre.json"
            avant_f = fenetre.read_bytes() if fenetre.exists() else None
            fenetre.write_text("{}", encoding="utf-8")
            t.veille_a, t.veille_depuis = time.time() - 61, time.time() - MUETTE_S - 9
            t.veiller()
            assert not dites
            fenetre.write_bytes(avant_f) if avant_f is not None else fenetre.unlink()
            t.veille_a = time.time() - 3600
            t.veiller()
            assert not dites
            (t.donnees / "erreurs.log").write_text("vieux\n", encoding="utf-8")
            t.erreurs_a = 6
            t.noter_alerte(5)
            with open(t.donnees / "erreurs.log", "a", encoding="utf-8") as f:
                f.write(f'Traceback (most recent call last):\n  File "{Path(__file__).resolve()}", line 7, in x\nKeyError: 1\n')
            t.noter_alerte(5)
            assert dites == ["arrêt 5 Tri par Qwen", "erreur KeyError app/travailleur.py:7"], dites
        finally:
            mesures.alerter, t.etape = vrai_alerter, "Base commune"
        # temps des tâches, compté dans la fenêtre : elle a CYCLE_DONNEES, jamais CYCLE_REGLAGES
        env = {k: os.environ.pop(k, None) for k in ("CYCLE_DONNEES", "CYCLE_REGLAGES")}
        os.environ["CYCLE_DONNEES"] = str(t.donnees)
        etat_commune, lus = t.donnees / "commune_etat.json", t.reglages
        avant = etat_commune.read_bytes() if etat_commune.exists() else None
        try:
            etat_commune.write_text('{"equipe": true}', encoding="utf-8")
            t.reglages = lambda: {**lus(), "commune_choix": "commune"}
            t.debut_etape = time.time() - 60
            (t.donnees / "avancement").mkdir(exist_ok=True)
            (t.donnees / "avancement" / "commune.json").write_text('{"derniers": ["04:06  [confirme] Un fait."]}', encoding="utf-8")
            t.noter_echec(0)
            assert (x := t.etat_public()["passees"][0])["etape"] == "Base commune" and x["duree_s"] == 60 and x["code"] == 0 and x["lignes"] == ["04:06  [confirme] Un fait."], x
            assert [(x[1], x[2], round(x[3]), x[4]) for x in mesures.lignes()] == [("Base commune", 1, 60, 0)]
        finally:
            t.reglages = lus
            etat_commune.write_bytes(avant) if avant is not None else etat_commune.unlink()
            del os.environ["CYCLE_DONNEES"]
            os.environ.update({k: v for k, v in env.items() if v is not None})
        t.etape = ""
        garde.raison_pause = vrai
        # choix de l'IA changé pendant une étape : elle s'arrête et repart avec le nouveau choix ; inchangé : elle continue
        vrais_ = garde.raison_pause, t.reglages, t.lancer, t.arreter, t.prochaine_etape, t.banc_requis
        r_, faits_ = {**t.reglages(), "premier_lancement_fait": True, "commune_choix": "chez_moi", "analyse": "qwen"}, []
        garde.raison_pause, t.reglages, t.banc_requis = (lambda *a: ""), (lambda: r_), False
        t.lancer, t.prochaine_etape = (lambda nom, cmd, r: faits_.append((nom, r["analyse"]))), (lambda r: ("Analyse des vidéos", []))

        def arreter_(pourquoi):
            faits_.append(pourquoi)
            t.proc = None
        t.arreter, t.proc, t.etape, t.choix_lance = arreter_, SimpleNamespace(poll=lambda: None), "Analyse des vidéos", choix_ia(r_)
        t.tour()
        assert not faits_, faits_
        r_["analyse"] = "astra"
        t.tour()
        assert faits_ == ["nouveau choix de l'IA", ("Analyse des vidéos", "astra")], faits_
        t.proc, t.etape = None, ""
        garde.raison_pause, t.reglages, t.lancer, t.arreter, t.prochaine_etape, t.banc_requis = vrais_
        # Nouvelle installation : la base commune d'abord, avant la fin de l'explication, pendant l'installation du moteur et avant le banc d'essai
        garde_vraie = garde.raison_pause, t.lancer, commune.a_faire, t.reglages, t.banc_requis
        lances, choix = [], {**t.reglages(), "commune_choix": "commune", "profil": "complet", "yt2md": "", "banc": {"fait": False}, "premier_lancement_fait": False}
        garde.raison_pause, commune.a_faire, t.banc_requis = (lambda *a: ""), (lambda *a: True), True
        t.lancer, t.reglages = (lambda nom, cmd, r: lances.append(nom)), (lambda: choix)
        t.tour()
        choix["premier_lancement_fait"] = t.banc_en_cours = t.installation = True
        t.tour()
        assert lances == ["Base commune"] * 2 and t.etat == "travail", (lances, t.etat)
        t.installation = False  # le banc mesure la machine : rien d'autre ne tourne
        t.tour()
        assert len(lances) == 2 and t.etat == "banc d'essai en cours"
        t.banc_en_cours = False
        choix["commune_choix"] = "chez_moi"  # pas choisie : jamais
        t.tour()
        choix["commune_choix"], commune.a_faire = "commune", lambda *a: False
        t.tour()
        assert len(lances) == 2 and t.etat == "moteur vidéo à installer", (lances, t.etat)
        garde.raison_pause, t.lancer, commune.a_faire, t.reglages, t.banc_requis = garde_vraie
        # L'étape peut se terminer avant son sous-programme. Celui-ci doit aussi s'arrêter.
        script = Path(d) / "groupe.py"
        script.write_text("import subprocess, sys\n"
                          "subprocess.Popen([sys.executable, '-I', '-c', 'import time; time.sleep(60)'])\n",
                          encoding="utf-8")
        t.lancer("essai", [sys.executable, "-I", str(script)], t.reglages())
        proc = t.proc
        proc.wait(timeout=10)
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        assert actifs_du_groupe(k, proc.travail) >= 1
        debut = time.time()
        t.arreter("essai")
        assert t.proc is None and time.time() - debut < 5
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
