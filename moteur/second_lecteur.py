"""Second lecteur du texte à l'écran.
Qwen saute des phrases quand l'écran est plein. Windows relit les mêmes images, en taille d'origine, sur le processeur ;
seules les lignes que Qwen n'a pas lues sont ajoutées, marquées « [lecteur 2] ». Jamais bloquant.
  python -X utf8 second_lecteur.py test"""
from collections import Counter
from difflib import get_close_matches
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from time import monotonic, sleep

MARQUE = "[lecteur 2] "
GRILLE = 30  # même grille que base_lot.images


def mots(texte):
    return re.findall(r"[^\W_]{4,}", texte.lower())


def colle(texte):
    return re.sub(r"[\W_]", "", texte.lower())


# Signe au milieu ou au début d'un mot, ou chiffre accentué : lecture ratée (« •uoesAP », « leve•l », « 2û3û »).
RATE = re.compile(r"\w[•±»*]\w|(?:^|\s)[•*:]\w|\w\)\w|\dû")


def lire(source, frames, dossier, delai=600, vus=None):
    """{instant en ms: [lignes lues par Windows]} : images gardées + 4 par seconde (un texte bref est alors vu deux fois).
    « vus » (dict) est rempli au fur et à mesure : la lecture des images s'en sert sans attendre la fin. Ce qu'il contient déjà n'est pas relu."""
    vus = {} if vus is None else vus
    frames = [*frames, *({"startMs": ms} for ms in range(0, frames[-1]["endMs"], 250))]
    numeros = [n for n in sorted({round(f["startMs"] * GRILLE / 1000) for f in frames}) if round(n * 1000 / GRILLE) not in vus]
    if not numeros:
        return vus
    termes = [f"eq(n,{n})" for n in numeros]
    while len(termes) > 10:  # même regroupement que base_lot.images : ffmpeg refuse plus de 100 termes à la suite
        termes = ["(" + "+".join(termes[k:k+10]) + ")" for k in range(0, len(termes), 10)]
    cache = subprocess.CREATE_NO_WINDOW
    with tempfile.TemporaryDirectory(dir=dossier) as d:
        filtre = Path(d) / "filtre.txt"
        filtre.write_text(f"fps={GRILLE},select='" + "+".join(termes) + "'", encoding="utf-8")
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(source), "-an", "-/vf", str(filtre),
                        "-fps_mode", "vfr", "-q:v", "2", str(Path(d) / "%06d.jpg")], check=True, timeout=delai, creationflags=cache)
        commande = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(Path(__file__).with_name("lecteur_windows.ps1")), d]
        limite, k = monotonic() + delai, 1
        with subprocess.Popen(commande, creationflags=cache, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as lecteur:
            try:
                while lecteur.poll() is None:
                    if monotonic() > limite:
                        raise subprocess.TimeoutExpired(commande, delai)
                    while k < len(numeros) and (Path(d) / f"{k + 1:06}.txt").is_file():  # le suivant est commencé : celui-ci est entier
                        texte = Path(d) / f"{k:06}.txt"
                        vus[round(numeros[k - 1] * 1000 / GRILLE)] = texte.read_text(encoding="utf-8").splitlines() if texte.is_file() else []
                        k += 1
                    sleep(0.2)
            finally:
                lecteur.kill()
        if lecteur.returncode:
            raise subprocess.CalledProcessError(lecteur.returncode, commande)
        textes = sorted(Path(d).glob("*.txt"), key=lambda p: p.stem)
        lus = {round(n * 1000 / GRILLE): (Path(d) / f"{k:06}.txt").read_text(encoding="utf-8").splitlines()
               for k, n in enumerate(numeros, 1) if (Path(d) / f"{k:06}.txt").is_file() and textes}
        vus.update(lus)  # les dernières images, écrites après le dernier passage de la boucle
        return vus


def cle(ms):
    """Instant d'une image tel que « lire » le rend."""
    return round(round(ms * GRILLE / 1000) * 1000 / GRILLE)


def frequences(lus):
    return Counter(m for lignes in lus.values() for m in {m for l in lignes for m in mots(l)})


PRECIS = re.compile(r"(?:https?://|www\.)\S{4,}|\d[\w.,:/%-]*\d")  # adresse, ou nombre d'au moins deux chiffres


def marquer(ligne):
    """Le tri arrête la marque à « | » : une commande « a | b » est marquée des deux côtés."""
    return MARQUE + re.sub(r"\|\s*(?=\S)", "| " + MARQUE, ligne)


def precis(lignes):
    """Nombres et adresses entiers de ces lignes."""
    return {colle(x) for t in lignes for x in PRECIS.findall(t)}


def non_confirmes(lignes, vu, entiers=()):
    """{ligne: ses nombres et adresses absents de « vu » (texte proche, passé par colle) et d'« entiers » (precis de toute la vidéo)}.
    Qwen en invente quand l'écran est écrit trop petit."""
    doutes = {t: [p for x in PRECIS.findall(t) if len(p := colle(x)) >= 3 and p not in vu and p not in entiers] for t in lignes if not t.startswith(MARQUE)}
    return {t: d for t, d in doutes.items() if d}


def completer(images, lus):
    """Ajoute à chaque groupe les lignes lues par Windows et absentes de la lecture de Qwen. Renvoie le nombre de lignes."""
    vues = frequences(lus)
    qwen = [set(mots(" ".join(i["screenText"]))) for i in images]
    ajoutes, gardees, n = set(), [], 0
    for k, image in enumerate(images):
        proches = set().union(*qwen[max(0, k-1):k+2])
        voisines = [colle(t) for i in images[max(0, k-1):k+2] for t in i["screenText"] if not t.startswith(MARQUE)]
        for ms in sorted(t for t in lus if image["debut_ms"] <= t < image["fin_ms"]):
            for ligne in lus[ms]:
                m = mots(ligne)
                neufs = [x for x in m if x not in proches and x not in ajoutes
                         and not get_close_matches(x, proches, 1, 0.75)]  # « ceUX » ou « IJn » : même mot mal lu
                # Un mot isolé vu sur une seule image est presque toujours une erreur de lecture.
                if not neufs or len(neufs) < len(m) * 0.3 or (len(m) < 4 and max(vues[x] for x in neufs) < 2):
                    continue
                c = colle(ligne)  # « UV E diting » = « UV Editing » : même inscription, mal découpée
                if RATE.search(ligne) or any(c in v for v in voisines) or get_close_matches(c, voisines + gardees, 1, 0.75):
                    continue
                gardees.append(c)
                image["screenText"] = image["screenText"] + [MARQUE + " ".join(ligne.split())]
                ajoutes.update(m)
                n += 1
    return n


def test_vus():
    """« vus » se remplit pendant la lecture, et il est complet à la fin."""
    run, popen, vus, pendant = subprocess.run, subprocess.Popen, {}, []
    ecrit = "import sys,time\nfor k in range(1,6): open(f'{sys.argv[1]}/{k:06}.txt','w').write(f'texte {k}'); time.sleep(.3 if k<3 else 0)"
    subprocess.run = lambda *a, **k: None

    def faux(commande, **options):
        lecteur = popen([sys.executable, "-c", ecrit, commande[-1]], **options)
        poll = lecteur.poll
        lecteur.poll = lambda: pendant.append(len(vus)) or poll()
        return lecteur
    subprocess.Popen = faux
    try:
        with tempfile.TemporaryDirectory() as d:
            lus = lire("x", [{"startMs": 0, "endMs": 1250}], d, 60, vus)
            assert len(vus) == 5 and any(0 < n < 5 for n in pendant), (vus, pendant)
            # reprise après une pause : seul le reste est lu
            reste = {ms: ["gardé"] for ms in list(vus)[:3]}
            lire("x", [{"startMs": 0, "endMs": 1250}], d, 60, reste)
            assert list(reste) == list(vus) and list(reste.values()) == [["gardé"]] * 3 + [["texte 1"], ["texte 2"]], reste
    finally:
        subprocess.run, subprocess.Popen = run, popen
    assert vus == lus == {ms: [f"texte {k}"] for k, ms in enumerate(vus, 1)}, vus


def test():
    test_vus()
    assert marquer("cat x | head -n 200") == "[lecteur 2] cat x | [lecteur 2] head -n 200"
    images = [{"debut_ms": 0, "fin_ms": 2000, "screenText": ["Montre-moi le plan"]},
              {"debut_ms": 2000, "fin_ms": 3000, "screenText": []}]
    lus = {0: ["Montre-moi le pian", "regroupe ceux qui veulent la même réponse", "xqzt"],
           1000: ["regroupe ceux qui veulent la même réponse"], 2000: ["regroupe ceux qui veulent la même réponse"]}
    assert completer(images, lus) == 1
    assert images[0]["screenText"] == ["Montre-moi le plan", MARQUE + "regroupe ceux qui veulent la même réponse"]
    assert images[1]["screenText"] == []  # déjà ajouté une fois : pas répété
    menu = [{"debut_ms": 0, "fin_ms": 2000, "screenText": ["UV Editing"]}]
    assert completer(menu, {0: ["UV E diting", "•uoesAP Global"], 1000: ["UV E diting", "•uoesAP Global"]}) == 0
    assert completer([{"debut_ms": 0, "fin_ms": 1, "screenText": ["a"]}], {}) == 0
    print("test second lecteur : ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
