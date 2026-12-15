"""Travailleur du logiciel : lance chaque étape comme un programme à part, l'arrête net (arbre entier)
dès qu'il faut faire une pause, et la relance ensuite : chaque étape reprend là où elle en était
(vidéo déjà téléchargée, transcription gardée, images décrites gardées groupe par groupe, faits gardés un par un).
Ordre : vidéos d'abord, puis tri, vérification, pages web.  Test : python -I travailleur.py test"""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ICI = Path(__file__).resolve().parent
sys.path.insert(0, str(ICI))  # lancé avec -I : le dossier du script n'est pas dans le chemin
import garde  # noqa: E402
RACINE = ICI.parent
SANS_FENETRE = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DEFAUT = {"premier_lancement_fait": False, "base": "ma_base", "buts": {}, "reprise": "auto", "delai_reprise_min": 5,
          "pause_programmes": [], "heures": {"debut": "00:00", "fin": "23:59"}, "yt2md": "",
          "modele_gguf": "Qwen3.5-9B-Q4_K_M.gguf",
          # phase 2 (banc d'essai) : jamais de clé ici, elle va dans le coffre de Windows
          "ia_reliee": "aucune", "ia_url": "", "ia_modele": "", "disque": "", "dossier_modeles": "", "banc": {"fait": False}}


def ecrire_json(chemin, donnees):
    """Écriture sans fichier à moitié écrit, même si le programme est coupé au milieu."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_suffix(chemin.suffix + ".tmp")
    tmp.write_text(json.dumps(donnees, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, chemin)


def lire_json(chemin, defaut=None):
    try:
        return json.loads(Path(chemin).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return defaut


def ident(url):
    """Nom court d'une vidéo : l'identifiant YouTube (11 signes), sinon '_' + 10 signes tirés du lien."""
    m = re.search(r"(?:v=|youtu\.be/|shorts/)([-\w]{11})", url)
    return m[1] if m else "_" + hashlib.sha1(url.encode()).hexdigest()[:10]


class Travailleur:
    def __init__(self, donnees):
        self.donnees = Path(donnees)
        self.file = self.donnees / "file"
        for d in ("a_faire", "fini", "erreurs"):
            (self.file / d).mkdir(parents=True, exist_ok=True)
        self.proc, self.etape = None, ""
        self.pause_main = False
        self.banc_requis = False     # posé par le serveur si le banc d'essai est installé : pas de travail avant qu'il soit fait
        self.banc_en_cours = False   # le banc ou le téléchargement du modèle prend la carte graphique et le disque
        self.accord = False          # la personne a cliqué « Reprendre » (mode « demander »)
        self.raison, self.libre_depuis, self.etat = "", None, "démarrage"
        self.journal = []
        self.arret = threading.Event()

    # --- réglages et journal -------------------------------------------------
    @property
    def chemin_reglages(self):
        return self.donnees / "reglages.json"

    def reglages(self):
        return {**DEFAUT, **(lire_json(self.chemin_reglages, {}) or {})}

    def noter(self, texte):
        ligne = f"{datetime.now():%Y-%m-%d %H:%M:%S} {texte}"
        self.journal = (self.journal + [ligne])[-200:]
        with open(self.donnees / "journal.log", "a", encoding="utf-8") as f:
            f.write(ligne + "\n")

    def dossier_travail(self, r):
        """Vidéos et sons provisoires : YT2MD refuse (sécurité) tout fichier hors de son dossier, donc dans son cache,
        un dossier par base de données."""
        if not r["yt2md"]:
            return self.donnees / "travail"
        return Path(r["yt2md"]) / "cache" / ("argoveil_" + hashlib.sha1(str(self.donnees.resolve()).lower().encode()).hexdigest()[:8])

    def env(self, r):
        e = dict(os.environ)
        e.update(CYCLE_DONNEES=str(self.donnees), CYCLE_REGLAGES=str(self.chemin_reglages), CYCLE_YT2MD=r["yt2md"],
                 CYCLE_ANALYSES=str(self.donnees / "analyses"), CYCLE_TRAVAIL=str(self.dossier_travail(r)),
                 PYTHONUTF8="1")
        return e

    def python_moteur(self, r):
        p = Path(r["yt2md"]) / ".venv" / "Scripts" / "python.exe"
        return str(p if p.exists() else sys.executable)

    # --- file des vidéos -----------------------------------------------------
    def ajouter(self, liens):
        n = 0
        for url in liens:
            url = url.strip()
            if not url.startswith("http"):
                continue
            i = ident(url)
            if not any((self.file / d / f"{i}.txt").exists() for d in ("a_faire", "fini")):
                (self.file / "a_faire" / f"{i}.txt").write_text(url + "\n", encoding="utf-8")
                n += 1
        if n:
            self.noter(f"{n} vidéo(s) ajoutée(s) à la file")
        return n

    def ranger_videos(self):
        """Vidéos finies -> fini ; en échec (bilan du moteur) -> erreurs. Rien n'est supprimé."""
        analyses = self.donnees / "analyses"
        echecs = (lire_json(analyses / "bilan_lot.json", {}) or {}).get("erreurs", {})
        for f in (self.file / "a_faire").glob("*.txt"):
            if (analyses / f"{f.stem}.json").is_file() and (analyses / f"{f.stem}.md").is_file():
                os.replace(f, self.file / "fini" / f.name)
                self.noter(f"vidéo finie : {f.stem}")
            elif f.stem in echecs and self.proc is None:
                os.replace(f, self.file / "erreurs" / f.name)
                self.noter(f"vidéo en échec : {f.stem} ({str(echecs[f.stem])[:120]})")

    def preparer_lot(self):
        """Écrit la liste des vidéos à analyser pour le moteur (ids_actifs.txt + liens\\<id>.txt)."""
        travail = self.dossier_travail(self.reglages())
        (travail / "liens").mkdir(parents=True, exist_ok=True)
        ids = []
        for f in sorted((self.file / "a_faire").glob("*.txt"), key=lambda p: p.stat().st_mtime):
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

    def prochaine_etape(self, r):
        """(nom, commande) de la prochaine étape à lancer, ou None s'il n'y a rien à faire."""
        if not r.get("yt2md"):
            return None
        # Chaque étape du savoir finie en entier d'abord ; les vidéos seulement quand tout est vérifié.
        restes = self.a_faire_cycle(r)
        for cle, nom in (("tri", "Tri par Qwen"), ("verif", "Vérification par Qwen"), ("pages", "Pages web"),
                         ("recherche", "Recherche de vidéos")):
            if restes.get(cle):
                return nom, [sys.executable, "-I", str(RACINE / "cycle" / "cycle_local.py"), cle]
        if any((self.file / "a_faire").glob("*.txt")) and self.preparer_lot():
            return "Analyse des vidéos", [self.python_moteur(r), "-I", str(RACINE / "moteur" / "lot.py")]
        return None

    def lancer(self, nom, cmd, r):
        self.etape = nom
        cwd = RACINE / ("moteur" if "lot.py" in cmd[-1] else "cycle")
        self.proc = subprocess.Popen(cmd, cwd=cwd, env=self.env(r), creationflags=SANS_FENETRE,
                                     stdout=subprocess.DEVNULL, stderr=open(self.donnees / "erreurs.log", "a"))
        self.noter(f"début : {nom}")

    def arreter(self, pourquoi):
        """Arrête l'étape en cours tout de suite, avec tous ses sous-programmes (Qwen, téléchargement...)."""
        if self.proc and self.proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(self.proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=SANS_FENETRE)
            self.proc.wait(timeout=30)
            self.noter(f"pause ({pourquoi}) : {self.etape} arrêtée, elle reprendra où elle en était")
        self.proc = None

    # --- boucle --------------------------------------------------------------
    def tour(self):
        r = self.reglages()
        if not r["premier_lancement_fait"]:
            self.etat, self.raison = "attente du premier lancement", ""
            return
        if self.banc_en_cours or (self.banc_requis and not (r["banc"] or {}).get("fait")):
            if self.proc:
                self.arreter("banc d'essai")
            self.etat = "banc d'essai en cours" if self.banc_en_cours else "attente du banc d'essai"
            self.raison = ""
            return
        raison = garde.raison_pause(r, self.pause_main)
        if raison:
            if self.proc:
                self.arreter(raison)
            self.raison, self.libre_depuis, self.accord = raison, None, False
            self.etat = "pause"
            return
        if self.raison:  # la pause vient de finir : on attend le délai, ou l'accord de la personne
            self.libre_depuis = self.libre_depuis or time.time()
            attente = r["delai_reprise_min"] * 60 - (time.time() - self.libre_depuis)
            if r["reprise"] == "demander" and not self.accord:
                self.etat = "attente de ton accord pour reprendre"
                return
            if r["reprise"] == "auto" and attente > 0:
                self.etat = f"reprise dans {int(attente // 60)} min {int(attente % 60):02d} s"
                return
            self.noter("reprise")
            self.raison, self.accord = "", False
        if self.proc and self.proc.poll() is None:
            self.etat = "travail"
            return
        if self.proc:  # étape finie
            self.noter(f"fin : {self.etape} (code {self.proc.returncode})")
            self.proc = None
        self.ranger_videos()
        suite = self.prochaine_etape(r)
        if suite:
            self.lancer(*suite, r)
            self.etat = "travail"
        else:
            self.etape, self.etat = "", "rien à faire"

    def boucle(self):
        while not self.arret.is_set():
            try:
                self.tour()
            except Exception as e:  # noqa: BLE001 — la boucle ne doit jamais s'arrêter seule
                self.noter(f"erreur du travailleur : {type(e).__name__} {e}")
            self.arret.wait(2)
        self.arreter("logiciel fermé")

    def etat_public(self):
        return {"etat": self.etat, "etape": self.etape, "raison": self.raison, "pause_main": self.pause_main,
                "file": {d: sum(1 for _ in (self.file / d).glob("*.txt")) for d in ("a_faire", "fini", "erreurs")},
                "journal": self.journal[-15:]}


def test():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        t = Travailleur(d)
        assert ident("https://www.youtube.com/watch?v=abcdefghijk") == "abcdefghijk"
        assert ident("https://youtube.com/shorts/abcdefghijk") == "abcdefghijk"
        assert len(ident("https://www.tiktok.com/@x/video/1")) == 11
        assert t.ajouter(["https://youtu.be/abcdefghijk", "pas un lien", "https://youtu.be/abcdefghijk"]) == 1
        assert t.preparer_lot() == ["abcdefghijk"]
        moteur = Path(d) / "yt2md"
        assert t.dossier_travail({"yt2md": str(moteur)}).is_relative_to(moteur) and t.dossier_travail({"yt2md": ""}) == t.donnees / "travail"
        # lancé avec -I : le moteur vidéo doit trouver ses fichiers voisins (il s'arrête ensuite sur la variable absente)
        s = subprocess.run([sys.executable, "-I", "-c", f"import runpy; runpy.run_path({str(RACINE / 'moteur' / 'lot.py')!r})"],
                           capture_output=True, text=True, env={k: v for k, v in os.environ.items() if not k.startswith("CYCLE_")})
        assert "No module named 'base_lot'" not in s.stderr, s.stderr[-300:]
        t.tour()
        assert t.etat == "attente du premier lancement"
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True})
        t.pause_main = True
        t.tour()
        assert t.etat == "pause" and t.raison == "pause demandée"
        t.pause_main = False
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True, "reprise": "demander"})
        t.tour()
        assert t.etat.startswith("attente de ton accord"), t.etat
        ecrire_json(t.chemin_reglages, {"premier_lancement_fait": True, "reprise": "auto", "delai_reprise_min": 5})
        t.tour()
        assert t.etat.startswith("reprise dans"), t.etat
        t.banc_requis = True
        t.tour()
        assert t.etat == "attente du banc d'essai", t.etat
        t.banc_en_cours = True
        t.tour()
        assert t.etat == "banc d'essai en cours", t.etat
        # arrêt réel d'un arbre de processus : un faux travail qui dort
        t.proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], creationflags=SANS_FENETRE)
        t.etape = "essai"
        debut = time.time()
        t.arreter("essai")
        assert t.proc is None and time.time() - debut < 5
    print("test ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["test"]:
        test()
