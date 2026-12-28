"""Place chaque fait dans le ciel : sous-sujets, positions et vrais liens, d'après le sens des phrases (base\\sens.sqlite),
ou d'après leurs mots quand le modèle de sens n'est pas installé. Lancé par ciel.py avec le Python du moteur vidéo, qui a numpy.

  python -I ciel_places.py BASE     lit BASE\\faits.jsonl, écrit BASE\\ciel_places.json
  python -I ciel_places.py test

Un nouveau fait se range à côté du plus proche. Tout n'est recalculé que si la base a grandi d'un cinquième ou s'il y a un nouveau sujet :
les étoiles ne changent donc pas de place tous les jours."""
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import unicodedata
from collections import Counter
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")  # l'ordinateur reste libre pour la personne
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
import categories as A  # noqa: E402
import connaissances as C  # noqa: E402

PAS = 10.5          # place d'une étoile
PROCHES = 5         # liens cherchés par fait
SEUIL = {"sens": 0.62, "mots": 0.30}
AUTRE = .9          # lien vers une autre catégorie : son fait le plus proche, s'il ressemble assez (seuil × AUTRE)
ISOLE = .6          # son plus proche, même sous le seuil, tant qu'il ressemble un peu (seuil × ISOLE)
GRILLE = 28         # cases de la grille de répulsion, par côté
REPULSION, RESSORT, RESSORT_AUTRE = 2.4, .35, .25   # un lien entre catégories tire moins : les régions restent lisibles
ATTRAIT_CATEGORIE, ATTRAIT_GROUPE = .015, .03
TOURS = 220
GROUPE = 45         # faits par sous-sujet, environ
MAX_GROUPES = 24
PART_RANGEE_DEJA = .5  # une catégorie déjà passée aux rayons les garde jusque-là
PART_RANGEE = .8    # à partir de cette part de faits rangés, les rayons de la catégorie remplacent les groupes par ressemblance
MARQUE_NOMS, EXEMPLES_MIN = C.MARQUE_NOMS, C.EXEMPLES_MIN   # voir rafraichir_sous
EXEMPLES = 14
VIDES = set("""le la les un une des du de et en au aux dans sur pour par avec sans que qui quoi dont ou mais ne pas plus se son sa ses ce cet cette ces il elle ils elles on est sont etre avoir
peut peuvent doit doivent fait faire permet permettent utilise utiliser utilisation si comme entre vers chez plusieurs chaque tout tous toute toutes meme aussi bien tres lors apres avant depuis afin ainsi
leur leurs vous votre vos nous notre lorsque quand aucun aucune autre autres deux trois via selon sera sous nouveau nouvelle nouveaux exemple type nom liste option options valeur valeurs defaut
fichier fichiers version contient ajouter creer definir gerer outil outils the and for with from this that are to in is it by be an at as can not use using you your texte ligne code https http com www html""".split())


def plat(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if not unicodedata.combining(c))


def mots(f):
    """{mot sans accent: mot écrit} des mots utiles d'un fait."""
    t = re.sub(r"https?://\S+", " ", f"{f.get('sujet', '')} {f['texte']}")
    return {p: m for m in re.findall(r"[^\W\d_][\w-]+", t) if len(p := plat(m)) > 2 and p not in VIDES}


def lire(p):
    return list({f["id"]: f for f in C.lire(p) if isinstance(f, dict)
                 and f.get("id") and f.get("texte") and not f.get("remplace_par")}.values())


def unite(M):
    return M / (np.linalg.norm(M, axis=1, keepdims=True) + 1e-9)


def vecteurs(base, faits, par_mot):
    """(« sens » ou « mots », une ligne par fait). Une ligne de zéros = rien à comparer."""
    connus, p = {}, base / "sens.sqlite"
    if p.is_file():
        db = sqlite3.connect(p.as_uri() + "?mode=ro", uri=True)
        try:
            connus = dict(db.execute("SELECT cle, v FROM v"))
        finally:
            db.close()
    v = [connus.get(hashlib.sha1(f"{f.get('sujet', '')} : {f['texte']}".encode()).hexdigest()) for f in faits]  # même clé que sens.py
    if sum(x is not None for x in v) >= len(faits) / 2:
        taille = len(next(x for x in v if x is not None))
        return "sens", unite(np.stack([np.frombuffer(x if x is not None else bytes(taille), np.float32) for x in v]))
    M, df = np.zeros((len(faits), 1024), np.float32), Counter(m for s in par_mot for m in s)
    for i, s in enumerate(par_mot):
        for m in s:
            h = int.from_bytes(hashlib.md5(m.encode()).digest()[:4], "little")
            M[i, h % 1024] += (1 if h >> 31 else -1) * math.log(1 + len(faits) / df[m])
    return "mots", unite(M)


def proches(M, lignes, seuil, cat):
    """Liens (i, j) des lignes demandées vers leurs plus proches, plus le plus proche d'une autre catégorie quand le sens
    est proche : les catégories se relient entre elles. Par paquets pour ménager la mémoire."""
    liens, nb = set(), min(PROCHES, len(M) - 1)
    for k in range(0, len(lignes) if nb > 0 else 0, 1024):
        lot = lignes[k:k + 1024]
        S = M[lot] @ M.T
        S[np.arange(len(lot)), lot] = -1
        for i, voisins, s in zip(lot, np.argpartition(-S, nb - 1, axis=1)[:, :nb], S):
            liens |= {(min(int(i), int(j)), max(int(i), int(j))) for j in voisins if s[j] >= seuil}
            if s[j := int(s.argmax())] >= seuil * ISOLE:  # un fait isolé garde au moins son plus proche
                liens.add((min(int(i), j), max(int(i), j)))
            s[cat == cat[i]] = -1
            if s[j := int(s.argmax())] >= seuil * AUTRE:
                liens.add((min(int(i), j), max(int(i), j)))
    return liens


def grouper(X, k, hasard):
    """k groupes de phrases de sens proche (k-moyennes), départs bien écartés."""
    C = X[[int(hasard.integers(len(X)))]]
    for _ in range(k - 1):
        d = np.clip(1 - (X @ C.T).max(1), 1e-6, None) ** 2
        C = np.vstack([C, X[hasard.choice(len(X), p=d / d.sum())]])
    for _ in range(40):
        a = (X @ C.T).argmax(1)
        N = unite(np.stack([X[a == i].sum(0) if (a == i).any() else C[i] for i in range(k)]))
        if np.allclose(N, C, atol=1e-5):
            break
        C = N
    return a


def ranger(rayons, ressemblance, large=1):
    """Des cercles qui ne se touchent pas, les plus ressemblants côte à côte. large > 1 : plus étalés en largeur, comme un écran ;
    plusieurs départs sont essayés, le plus compact est gardé."""
    r, n, essais = np.array(rayons, float), len(rayons), []
    for depart in range(24 if large > 1 and n > 1 else 1):
        a = 2.4 * np.arange(n) + depart * .26
        P = np.stack([np.cos(a) * large, np.sin(a)], 1) * (np.sqrt(np.arange(n))[:, None] * r.mean() * 1.6)
        for _ in range(900 if n > 1 else 0):
            D = P[:, None] - P[None]
            d = np.sqrt((D ** 2).sum(2)) + 1e-6
            libre, u = d - (r[:, None] + r[None]), D / d[..., None]
            P -= P * (.012 / large, .012 * large) + (u * (np.clip(libre, 0, None) * ressemblance * .02)[..., None]).sum(1)
            P += (u * (np.clip(-libre, 0, None) * .5 * (1 - np.eye(n)))[..., None]).sum(1)
        cote = np.ptp(np.concatenate([P - r[:, None], P + r[:, None]]), axis=0)
        essais.append((max(cote[0] / large, cote[1]), depart, P))
    return min(essais, key=lambda e: e[:2])[2]


def ressemblances(M, groupes):
    c = np.stack([M[g].mean(0) for g in groupes])
    c = unite(c - c.mean(0))
    s = np.clip(c @ c.T, 0, None)
    np.fill_diagonal(s, 0)
    return s


def ecarter(Q, d):
    """Repousse les étoiles à moins de d l'une de l'autre. Seules les cases voisines d'une grille sont regardées."""
    case = np.floor(Q / d).astype(np.int64)
    cle = (case[:, 0] << 32) + case[:, 1]
    ordre = np.argsort(cle, kind="stable")
    uniques, debut, nombre = np.unique(cle[ordre], return_index=True, return_counts=True)
    rang = np.arange(len(Q)) - np.repeat(debut, nombre)
    garde = rang < 8
    table = np.full((len(uniques), 8), -1)
    table[np.repeat(np.arange(len(uniques)), nombre)[garde], rang[garde]] = ordre[garde]
    bouge = np.zeros_like(Q)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            k = cle + (dx << 32) + dy
            ou = np.minimum(np.searchsorted(uniques, k), len(uniques) - 1)
            voisins = np.where((uniques[ou] == k)[:, None], table[ou], -1)
            D = Q[:, None] - Q[voisins]
            l = np.sqrt((D ** 2).sum(2)) + 1e-3
            force = np.where((voisins >= 0) & (voisins != np.arange(len(Q))[:, None]) & (l < d), (d - l) / l * .28, 0)
            bouge += (D * force[..., None]).sum(1)
    Q += bouge


def repousser(Q):
    """Toutes les étoiles se repoussent (force en 1/distance). Approximation par grille : chaque étoile ne voit que le centre
    de chaque case, pondéré par son nombre d'étoiles ; n × cases opérations au lieu de n²."""
    bas, cote = Q.min(0), np.ptp(Q, 0).max() / GRILLE + 1e-6
    case = np.clip(((Q - bas) / cote).astype(np.int64), 0, GRILLE - 1)
    cle = case[:, 0] * GRILLE + case[:, 1]
    m = np.bincount(cle, minlength=GRILLE * GRILLE)
    plein = m > 0
    centres = np.stack([np.bincount(cle, Q[:, k], GRILLE * GRILLE)[plein] for k in (0, 1)], 1) / m[plein][:, None]
    F = np.zeros_like(Q)
    for k in range(0, len(Q), 2048):  # par paquets : la mémoire reste petite même à 5 000 faits
        D = (Q[k:k + 2048, None] - centres[None]).astype(np.float32)
        F[k:k + 2048] = (D * (m[plein] / ((D ** 2).sum(2) + (cote * .5) ** 2 + PAS ** 2))[..., None]).sum(1)
    return F


def forces(Q, E, ancre, groupe, cat, tours, chaleur):
    """Placement façon graphe : les liens attirent, toutes les étoiles se repoussent, la catégorie tire doucement vers
    son coin et le sous-sujet garde ses étoiles ensemble. Le pas maximal baisse à chaque tour (refroidissement)."""
    degre = np.sqrt(np.bincount(E.ravel(), minlength=len(Q)) + 1)[:, None]
    seul = np.where(degre > 1, 1, .15)  # un fait sans lien flotte plus librement : pas de petits disques serrés
    ressort = np.where(cat[E[:, 0]] == cat[E[:, 1]], RESSORT, RESSORT_AUTRE)[:, None]
    nb = np.bincount(groupe).clip(1)[:, None]
    for tour in range(tours):
        F = repousser(Q) * REPULSION - (Q - ancre) * ATTRAIT_CATEGORIE
        C = np.stack([np.bincount(groupe, Q[:, k]) for k in (0, 1)], 1) / nb
        F -= (Q - C[groupe]) * ATTRAIT_GROUPE * seul
        if len(E):
            d = Q[E[:, 1]] - Q[E[:, 0]]
            l = np.linalg.norm(d, axis=1, keepdims=True) + 1e-6
            tire = d * ((l - PAS * 1.2) / l) * ressort
            T = np.zeros_like(Q)
            np.add.at(T, E[:, 0], tire)
            np.add.at(T, E[:, 1], -tire)
            F += T / degre
        maxi = PAS * (chaleur * (1 - tour / tours) + .08)
        l = np.linalg.norm(F, axis=1, keepdims=True) + 1e-9
        Q += F * np.minimum(1, maxi / l)
        ecarter(Q, PAS * .9)
    return Q


def mots_du_groupe(g, par_mot, df, pris):
    """Deux mots fréquents ici et rares ailleurs : le nom du sous-sujet tant que l'IA locale ne lui en a pas donné un."""
    n = Counter(m for i in g for m in par_mot[i])
    note = {m: c / len(g) * math.log(1 + c / len(g) * len(par_mot) / (df[m] - c + 1)) for m, c in n.items() if c >= max(2, len(g) * .06) and m not in pris}
    choisis = []
    for m in sorted(note, key=lambda m: (-note[m], m)):
        if not any(m[:5] == c[:5] for c in choisis):
            choisis.append(m)
        if len(choisis) == 2:
            break
    pris |= set(choisis)
    ecrits = [Counter(par_mot[i][m] for i in g if m in par_mot[i]).most_common(1)[0][0] for m in choisis]
    return " · ".join(e[0].upper() + e[1:] for e in ecrits) or "Divers"


def nombre_groupes(nombre):
    return max(1, min(MAX_GROUPES, round(nombre / GROUPE)))


def par_rayon(faits, rayons, deja=()):
    """{catégorie: {id du fait: rayon}} pour les catégories assez rangées ; un fait pas encore rangé va avec « autre ».
    « deja » : catégories qui ont leurs rayons ; elles les gardent jusqu'à la moitié, sinon quelques faits nouveaux feraient bouger tout le ciel, puis revenir."""
    res = {}
    for t in A.SOUS:
        ici = [f["id"] for f in faits if f["categorie"] == t]
        ok = {i: rayons[i] for i in ici if A.rayon_valide(t, rayons.get(i))}
        if ici and len(ok) >= (PART_RANGEE_DEJA if t in deja else PART_RANGEE) * len(ici):
            res[t] = {i: ok.get(i, A.AUTRE) for i in ici}
    return res


def sous_rayon(categorie, rayon):
    return {"nom": A.SOUS[categorie][rayon][0] if rayon != A.AUTRE else "Autre", "rayon": rayon, "mots": "", "exemples": []}


def rassembler(res, faits, M, c, voulu):
    """La catégorie c passe aux rayons : une seule fois, ses étoiles se rangent en cercles côte à côte, un par rayon, dans son coin (sinon les noms
    des sous-sujets tomberaient tous au milieu). Chacune garde sa place relative ; les autres catégories ne bougent pas."""
    I = [i for i, f in enumerate(faits) if f["id"] in voulu and f["id"] in res["etoiles"]]
    groupes = [g for r in dict.fromkeys(voulu.values()) if (g := [i for i in I if voulu[faits[i]["id"]] == r])]
    if len(groupes) < 2:
        return
    Q = {i: np.array(res["etoiles"][faits[i]["id"]][:2], float) for i in I}
    coin = np.mean(list(Q.values()), axis=0)
    large = max(np.linalg.norm(q - coin) for q in Q.values()) + 1e-9
    rayons = [PAS * math.sqrt(len(g)) * .9 for g in groupes]
    centres = ranger(rayons, ressemblances(M, groupes))
    centres -= centres.mean(0)
    echelle = min(1, res["themes"][c]["r"] / max(np.linalg.norm(p) + r for p, r in zip(centres, rayons)))  # pas sur les catégories voisines
    for g, centre, r in zip(groupes, centres, rayons):
        for i in g:
            x, y = coin + (centre + (Q[i] - coin) / large * r) * echelle
            res["etoiles"][faits[i]["id"]][:2] = round(float(x), 1), round(float(y), 1)


def mettre_rayons(res, faits, M, voulus, deja):
    """Les sous-sujets d'une catégorie rangée sont ses rayons, dans l'ordre de la liste livrée, « Autre » en dernier."""
    for c, theme in enumerate(res["themes"]):
        if not (voulu := voulus.get(theme["nom"])):
            continue
        cles = [r for r in (*A.SOUS[theme["nom"]], A.AUTRE) if r in set(voulu.values())]
        theme["sous"] = [sous_rayon(theme["nom"], r) for r in cles]
        for i, r in voulu.items():
            if i in res["etoiles"]:
                res["etoiles"][i] = [*res["etoiles"][i][:2], c, cles.index(r)]
        if theme["nom"] not in deja:
            rassembler(res, faits, M, c, voulu)


def tout_placer(faits, M, par_mot, liens, ancien):
    hasard, df = np.random.default_rng(7), Counter(m for s in par_mot for m in s)
    presents = {f["categorie"] for f in faits}
    sujets = [t for t in A.NOMS if t in presents]
    noms, nom_de = {}, {}  # un groupe resté presque le même peut garder son nom (et la liste des faits publics d'où il vient)
    for i, (_, _, t, s) in ancien.get("etoiles", {}).items():
        if s >= 0 and "rayon" not in ancien["themes"][t]["sous"][s] and (nom := ancien["themes"][t]["sous"][s].get("nom")) and not re.fullmatch(r"Groupe \d+", nom):
            noms.setdefault((ancien["themes"][t]["nom"], nom), set()).add(i)
            nom_de[(ancien["themes"][t]["nom"], nom)] = ancien["themes"][t]["sous"][s].get("nom_de")
    places = []  # (catégorie, groupes, sous-sujets)
    for t in sujets:
        I = np.array([i for i, f in enumerate(faits) if f["categorie"] == t])
        k = nombre_groupes(len(I))
        a = grouper(unite(M[I] - M[I].mean(0) * .7), k, hasard) if k > 1 else np.zeros(len(I), int)
        groupes = sorted(([int(i) for i in I[a == g]] for g in range(k) if (a == g).any()), key=lambda g: (-len(g), g[0]))
        sous, pris = [], set()
        for g in groupes:
            ids, s = {faits[i]["id"] for i in g}, {"mots": mots_du_groupe(g, par_mot, df, pris)}
            s["exemples"] = [faits[g[j]]["id"] for j in np.argsort(-(M[g] @ M[g].mean(0)))[:14]]
            for (categorie, nom), avant in noms.items():
                if categorie == t and len(ids & avant) > .6 * len(ids | avant) and nom not in [x.get("nom") for x in sous]:
                    s["nom"], s["nom_de"] = nom, nom_de[(categorie, nom)]
            sous.append(s)
        places.append((t, groupes, sous))
    # le coin de chaque catégorie : les plus ressemblantes côte à côte ; une catégorie déjà là garde le sien
    tous = [[i for g in gs for i in g] for _, gs, _ in places]
    P = ranger([PAS * math.sqrt(len(c)) * 1.2 for c in tous], ressemblances(M, tous) if len(places) > 1 else None, 1.8)
    vieux = ancien.get("etoiles", {})
    connu = np.array([A.position(ancien, f["id"], f["categorie"]) is not None for f in faits], bool)
    Q = np.array([vieux[f["id"]][:2] if c else (0, 0) for f, c in zip(faits, connu)], float).reshape(-1, 2)
    if connu.any():
        bord = np.linalg.norm(Q[connu] - Q[connu].mean(0), axis=1).max()
        for c, I in enumerate(tous):
            garde = [i for i in I if connu[i]]
            if len(garde) > len(I) / 3:
                P[c] = Q[garde].mean(0)
            else:  # nouvelle catégorie : au bord du ciel actuel, du côté que lui donne ranger
                P[c] = Q[connu].mean(0) + P[c] / (np.linalg.norm(P[c]) + 1e-9) * (bord + PAS * math.sqrt(len(I)))
    ancre, groupe, rang, cat = np.zeros((len(faits), 2)), np.zeros(len(faits), int), np.zeros(len(faits), int), np.zeros(len(faits), int)
    k = 0
    for c, (_, groupes, _) in enumerate(places):
        for s, g in enumerate(groupes):
            ancre[g], groupe[g], rang[g], cat[g] = P[c], k, s, c
            k += 1
    # un fait nouveau part de son coin, un peu au hasard (mais toujours le même hasard)
    neuf = ~connu
    Q[neuf] = ancre[neuf] + hasard.normal(size=(int(neuf.sum()), 2)) * PAS * np.sqrt(np.bincount(cat)[cat[neuf]])[:, None] * .5
    E = np.array(sorted(liens), int).reshape(-1, 2)
    chaud = not (ancien.get("galaxie") and connu.mean() >= .8)  # déjà en galaxie : on retouche, on ne refait pas
    Q = forces(Q, E, ancre, groupe, cat, TOURS if chaud else TOURS // 4, 3 if chaud else .25)
    res, couleur = {"galaxie": True, "themes": [], "etoiles": {}}, {t: i for i, t in enumerate(A.NOMS)}
    for c, (t, groupes, sous) in enumerate(places):
        q = Q[tous[c]]
        p = q.mean(0)
        r = float(np.percentile(np.linalg.norm(q - p, axis=1), 97)) + 8
        res["themes"].append({"nom": t, "x": round(float(p[0]), 1), "y": round(float(p[1]), 1), "r": round(r, 1), "c": couleur[t], "sous": sous})
    for i in (i for I in tous for i in I):
        res["etoiles"][faits[i]["id"]] = [round(float(Q[i, 0]), 1), round(float(Q[i, 1]), 1), int(cat[i]), int(rang[i])]
    return res


def rafraichir_sous(res, faits, M, par_mot, publics):
    """Ce qui sert à NOMMER un sous-sujet vient seulement de faits publics (voir C.textes_publics : « publics » = {id: texte tel qu'il figure dans la base commune}) : « exemples » = les plus proches
    du centre du groupe parmi eux, « mots » = les mots de leurs textes PUBLICS (jamais le sujet ni le texte écrits chez la personne) ;
    moins de EXEMPLES_MIN faits publics : ni exemples ni mots (le nom sera « Groupe N »). Un nom dont les faits d'origine (« nom_de ») ne sont plus tous publics est effacé : il sera refait.
    Les étoiles ne bougent pas."""
    rang = {f["id"]: i for i, f in enumerate(faits)}
    par_pub = [mots({"texte": publics[f["id"]]}) if f["id"] in publics else {} for f in faits]  # les mots viennent des seuls textes publics
    df = Counter(m for s in par_pub for m in s)
    membres = {}
    for i, e in res.get("etoiles", {}).items():
        if i in rang and 0 <= e[2] < len(res["themes"]) and 0 <= e[3] < len(res["themes"][e[2]]["sous"]):
            membres.setdefault((e[2], e[3]), []).append(rang[i])
    for t, theme in enumerate(res.get("themes", [])):
        pris = set()
        for n, s in enumerate(theme["sous"]):
            if "rayon" in s:  # nom livré avec le logiciel : rien ne vient des faits de la personne
                continue
            g = membres.get((t, n), [])
            ok = [i for i in g if faits[i]["id"] in publics]
            if len(ok) >= EXEMPLES_MIN:
                s["mots"] = mots_du_groupe(ok, par_pub, df, pris)
                centre = M[ok].mean(0)
                s["exemples"] = [faits[ok[j]]["id"] for j in np.argsort(-(M[ok] @ centre))[:EXEMPLES]]
            else:
                s["mots"], s["exemples"] = "", []
            groupe_n = bool(s.get("nom")) and re.fullmatch(r"Groupe \d+", s["nom"])
            if s.get("nom") and (groupe_n and len(ok) >= EXEMPLES_MIN or not groupe_n and not (s.get("nom_de") and set(s["nom_de"]) <= publics.keys())):
                s.pop("nom", None)  # nom d'un groupe qui peut maintenant être nommé, ou venu de faits pas tous publics : à refaire
                s.pop("nom_de", None)
    res["noms"] = MARQUE_NOMS
    res["publics"] = C.signature_publics(publics)
    return res


def ajouter(faits, M, ancien, sujets, nouveaux, voulus):
    """Chaque nouveau fait se pose à côté du plus proche fait déjà placé de son sujet."""
    etoiles = {f["id"]: ancien["etoiles"][f["id"]] for k, f in enumerate(faits) if k not in nouveaux}
    for n in sorted(nouveaux):
        f = faits[n]
        t = sujets[f["categorie"]]
        deja = np.array([i for i, g in enumerate(faits) if g["id"] in etoiles and etoiles[g["id"]][2] == t])
        x, y, s = ancien["themes"][t]["x"], ancien["themes"][t]["y"], -1
        if rayons := voulus.get(f["categorie"]):  # à côté d'un fait du même rayon, s'il y en a un
            pareils = [i for i in deja if rayons.get(faits[i]["id"]) == rayons[f["id"]]]
            deja = np.array(pareils) if pareils else deja
        if len(deja) and M[n].any():
            x, y, _, s = etoiles[faits[deja[(M[deja] @ M[n]).argmax()]]["id"]]
        a = int(hashlib.md5(f["id"].encode()).hexdigest()[:6], 16)
        etoiles[f["id"]] = [round(x + math.cos(a) * PAS * .8, 1), round(y + math.sin(a) * PAS * .8, 1), t, s]
    return {"themes": ancien["themes"], "etoiles": etoiles}


def calculer(base):
    faits = A.appliquer(lire(base / "faits.jsonl"), A.lire(base))
    if not faits:
        return
    ancien = A.lire_places(base)
    par_mot = [mots(f) for f in faits]
    par, M = vecteurs(base, faits, par_mot)
    cat = np.array([f["categorie"] for f in faits])
    sujets = {t["nom"]: n for n, t in enumerate(ancien.get("themes", []))}
    rang = {f["id"]: i for i, f in enumerate(faits)}
    nouveaux = {i for i, f in enumerate(faits) if A.position(ancien, f["id"], f["categorie"]) is None}
    rayons = A.lire_rayons(base)
    deja = {t["nom"] for t in ancien.get("themes", []) if any("rayon" in s for s in t["sous"])}  # « deja - voulus » : une catégorie quitte les rayons, ses groupes sont à refaire
    voulus = par_rayon(faits, rayons, deja)
    if (ancien.get("par") != par or deja - set(voulus) or len(faits) > ancien.get("n", 0) * 1.2
            or {f["categorie"] for f in faits} - sujets.keys()):  # sinon, rien de ce qui est déjà placé ne bouge
        liens = proches(M, np.arange(len(faits)), SEUIL[par], cat)
        res = {"n": len(faits), **tout_placer(faits, M, par_mot, liens, ancien)}
    else:
        liens = {(rang[a], rang[b]) for a, b in ancien["liens"] if a in rang and b in rang}
        liens |= proches(M, np.array(sorted(nouveaux), int), SEUIL[par], cat)
        res = {"n": ancien["n"], **ajouter(faits, M, ancien, sujets, nouveaux, voulus)}
    mettre_rayons(res, faits, M, voulus, deja)
    res.update(rayons=A.signature_rayons(rayons), par_categories=True, par=par, liens=[[faits[a]["id"], faits[b]["id"]] for a, b in sorted(liens)])
    rafraichir_sous(res, faits, M, par_mot, C.textes_publics(base, faits))
    C.ecrire_atomique(base / "ciel_places.json", json.dumps(res, ensure_ascii=False, separators=(",", ":")))


def rafraichir(base):
    """Remet les exemples, les mots et les noms d'un ciel déjà placé d'après les seuls faits publics, sans bouger une étoile (ancien ciel, ou base commune qui a changé)."""
    faits = A.appliquer(lire(base / "faits.jsonl"), A.lire(base))
    ancien = A.lire_places(base)
    if not faits or not ancien.get("themes"):
        return
    par_mot = [mots(f) for f in faits]
    _, M = vecteurs(base, faits, par_mot)
    rafraichir_sous(ancien, faits, M, par_mot, C.textes_publics(base, faits))
    C.ecrire_atomique(base / "ciel_places.json", json.dumps(ancien, ensure_ascii=False, separators=(",", ":")))


def test():
    import tempfile
    dix = [{"id": f"F{i}", "categorie": "cuisine"} for i in range(10)]
    sept = {f"F{i}": "cu-pain" for i in range(7)}
    assert not par_rayon(dix, sept) and "cuisine" in par_rayon(dix, sept, {"cuisine"}) and not par_rayon(dix, {"F0": "cu-pain"}, {"cuisine"})
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        lit = lambda: json.loads((base / "ciel_places.json").read_text(encoding="utf-8"))  # noqa: E731
        ecrit = lambda faits: (base / "faits.jsonl").write_text("".join(json.dumps(f) + "\n" for f in faits), encoding="utf-8")  # noqa: E731
        sujets = ["four pain levure", "four tarte pomme", "vis perceuse mur", "scie planche bois"]
        faits = [{"id": f"F{i}", "theme": "mon-projet", "sujet": sujets[i % 4], "texte": f"{sujets[i % 4]} conseil{i % 9}"} for i in range(240)]
        classement = {f["id"]: "cuisine" if i % 4 < 2 else "bricolage-maison" for i, f in enumerate(faits)}
        classement.update(F240="cuisine", F241="jardin-nature")
        (base / A.FICHIER).write_text(json.dumps(classement), encoding="utf-8")
        assert nombre_groupes(120) == 3 and nombre_groupes(2400) == 24 and nombre_groupes(4800) == 24
        for n in (0, 1, 2, 5):  # les toutes petites bases aussi
            (base / "ciel_places.json").unlink(missing_ok=True)
            ecrit(faits[:n])
            calculer(base)
            assert not n or len(lit()["etoiles"]) == n
        ecrit(faits)
        (base / "ciel_places.json").write_text(json.dumps({"themes": [{"nom": "mon-projet"}], "etoiles": {"F0": [9999, 9999, 0, 0]}}), encoding="utf-8")
        calculer(base)
        p = lit()
        assert p["par_categories"] and [t["nom"] for t in p["themes"]] == ["bricolage-maison", "cuisine"]
        assert p["etoiles"]["F0"][2] == 1 and p["etoiles"]["F0"][:2] != [9999, 9999]
        assert p["par"] == "mots" and len(p["etoiles"]) == 240 and [len(t["sous"]) for t in p["themes"]] == [3, 3] and p["liens"]
        Q = np.array([e[:2] for e in p["etoiles"].values()])
        ecarts = np.linalg.norm(Q[:, None] - Q[None], axis=2) + np.eye(240) * 99
        assert ecarts.min() > PAS * .3 and all(t["r"] < 200 for t in p["themes"])  # ni empilées, ni éparpillées
        assert any(p["etoiles"][a][2] != p["etoiles"][b][2] for a, b in p["liens"])  # des liens entre catégories
        (base / "ciel_places.json").write_text(json.dumps({**p, "n": 1}), encoding="utf-8")  # tout recalculer depuis ces places
        calculer(base)
        bouge = [math.dist(e[:2], lit()["etoiles"][i][:2]) for i, e in p["etoiles"].items()]
        assert sorted(bouge)[len(bouge) // 2] < PAS * 2, sorted(bouge)[len(bouge) // 2]  # un fait déjà placé ne saute pas
        p["themes"][0]["sous"][0]["nom"] = "Gardé"
        (base / "ciel_places.json").write_text(json.dumps(p), encoding="utf-8")
        ecrit([*faits, {"id": "F240", "theme": "mon-projet", "sujet": "four pain levure", "texte": "pain"}])
        calculer(base)
        q = lit()
        assert "F240" in q["etoiles"] and all(q["etoiles"][i] == e for i, e in p["etoiles"].items())
        assert any("F240" in l for l in q["liens"])
        ecrit([*faits, {"id": "F241", "theme": "mon-projet", "sujet": "Semis", "texte": "tomate"}])
        calculer(base)
        r = lit()
        couleurs = lambda x: {t["nom"]: t["c"] for t in x["themes"]}  # noqa: E731
        assert couleurs(r) == {**couleurs(p), "jardin-nature": list(A.NOMS).index("jardin-nature")}
        assert "F240" not in r["etoiles"] and all("F240" not in l for l in r["liens"])
        classement["F0"] = "jardin-nature"
        (base / A.FICHIER).write_text(json.dumps(classement), encoding="utf-8")
        calculer(base)
        assert A.position(lit(), "F0", "jardin-nature") is not None
        # noms d'après les seuls faits publics (base commune reçue = base\\commune.jsonl)
        ecrit(faits)
        classement.update(F0="bricolage-maison")
        (base / A.FICHIER).write_text(json.dumps(classement), encoding="utf-8")
        (base / "ciel_places.json").unlink()
        (base / "commune.jsonl").write_text("".join(json.dumps({"n": k, "texte": f["texte"]}) + "\n" for k, f in enumerate(faits) if f["sujet"] == "four tarte pomme"), encoding="utf-8")
        calculer(base)
        tous = A.appliquer(lire(base / "faits.jsonl"), A.lire(base))
        publics = C.ids_publics(base, tous)
        assert publics and publics == {f["id"] for f in tous if f["sujet"] == "four tarte pomme"} and C.ids_publics(base, [{**faits[1], "statut": "document_prive"}]) == set()  # non privés
        p = lit()
        assert p["noms"] == C.MARQUE_NOMS and p["publics"] == C.signature_publics(publics)
        membres = {}
        for i, e in p["etoiles"].items():
            membres.setdefault((e[2], e[3]), []).append(i)
        vides = pleins = 0
        for t, theme in enumerate(p["themes"]):
            for n, s in enumerate(theme["sous"]):
                ok = [i for i in membres.get((t, n), []) if i in publics]
                assert set(s["exemples"]) <= publics and len(s["exemples"]) <= EXEMPLES  # jamais un fait pas public
                if len(ok) < EXEMPLES_MIN:
                    assert s["exemples"] == [] and s["mots"] == "", (theme["nom"], s)  # moins de 3 faits publics : ni exemples ni mots
                    vides += 1
                else:
                    assert s["exemples"] and s["mots"] and "four" not in "" and not any(i in s["exemples"] for i in membres.get((t, n), []) if i not in publics)
                    pleins += 1
        assert vides and pleins
        # un ciel d'avant (noms donnés à partir de n'importe quels faits, sans marque) : refait au prochain passage, sans bouger une étoile
        ancien_ciel = json.loads(json.dumps(p))
        for theme in ancien_ciel["themes"]:
            for k, s in enumerate(theme["sous"]):
                s["nom"], s["exemples"], s["mots"] = f"Nom {k}", [f"F{j}" for j in range(14)], "tout"  # exemples pris dans toute la base, dont des faits pas publics
                s.pop("nom_de", None)
        ancien_ciel.pop("noms"), ancien_ciel.pop("publics")
        (base / "ciel_places.json").write_text(json.dumps(ancien_ciel), encoding="utf-8")
        rafraichir(base)
        r = lit()
        assert r["etoiles"] == p["etoiles"] and r["noms"] == C.MARQUE_NOMS
        assert all("nom" not in s and set(s["exemples"]) <= publics for t in r["themes"] for s in t["sous"])  # les noms sont à refaire, les exemples sont publics
        s0 = next(s for t in r["themes"] for s in t["sous"] if s["exemples"])
        s0["nom"], s0["nom_de"] = "Gardé", list(s0["exemples"])  # nom donné d'après des faits publics : il reste
        (base / "ciel_places.json").write_text(json.dumps(r), encoding="utf-8")
        rafraichir(base)
        assert next(s for t in lit()["themes"] for s in t["sous"] if s.get("nom") == "Gardé")["nom_de"] == s0["exemples"]
        # les mots viennent des seuls textes PUBLICS (base commune), pas du sujet ni du texte écrits chez la personne
        mots_publics = {"serveur", "ouvre", "port", "reseau", "numero", "divers"}
        faits2 = [{**f, "note": f"Citation : « Le serveur ouvre le port reseau numero {1000 + i} »"} if f["sujet"] == "four tarte pomme" else f for i, f in enumerate(faits)]
        ecrit(faits2)
        (base / "commune.jsonl").write_text("".join(json.dumps({"n": i, "texte": f"Le serveur ouvre le port reseau numero {1000 + i}"}) + "\n" for i, f in enumerate(faits) if f["sujet"] == "four tarte pomme"), encoding="utf-8")
        (base / "ciel_places.json").unlink()
        calculer(base)
        avec_mots = [s for t in lit()["themes"] for s in t["sous"] if s["mots"]]
        assert avec_mots and all({plat(m) for m in s["mots"].split(" · ")} <= mots_publics for s in avec_mots), avec_mots  # que des mots du texte public
        assert not any("tarte" in s["mots"].lower() or "pomme" in s["mots"].lower() or "conseil" in s["mots"].lower() for t in lit()["themes"] for s in t["sous"])
        (base / "commune.jsonl").write_text("", encoding="utf-8")  # la base commune ne contient plus rien : le nom d'origine n'est plus public
        rafraichir(base)
        assert all("nom" not in s and s["exemples"] == [] for t in lit()["themes"] for s in t["sous"])
        # rayons : sous 80 % rien ne change ; à 80 % ils deviennent les sous-sujets, les autres catégories gardent les leurs
        ecrit(faits)
        calculer(base)
        avant = lit()
        cuisine = [i for i, c in A.lire(base).items() if c == "cuisine" and int(i[1:]) < 240]
        ranges = lambda n: (base / A.RAYONS).write_text(json.dumps({i: ("cu-pain", "cu-desserts", "autre")[k % 3] for k, i in enumerate(cuisine[:n])}), encoding="utf-8")  # noqa: E731
        ranges(int(len(cuisine) * .8) - 1)
        calculer(base)
        assert not any("rayon" in s for t in lit()["themes"] for s in t["sous"]) and lit()["etoiles"] == avant["etoiles"]
        ranges(int(len(cuisine) * .8) + 1)
        calculer(base)
        p = lit()
        t = next(n for n, x in enumerate(p["themes"]) if x["nom"] == "cuisine")
        assert [s["nom"] for s in p["themes"][t]["sous"]] == ["Autre", "Desserts et pâtisserie", "Pain et pâtes"] or {s["nom"] for s in p["themes"][t]["sous"]} == {"Autre", "Desserts et pâtisserie", "Pain et pâtes"}
        assert p["themes"][t]["sous"][p["etoiles"][cuisine[0]][3]]["rayon"] == "cu-pain" and p["themes"][t]["sous"][p["etoiles"][cuisine[-1]][3]]["rayon"] == "autre"  # pas rangé : « Autre »
        assert not any("rayon" in s for x in p["themes"] if x["nom"] != "cuisine" for s in x["sous"]) and p["rayons"] == A.signature_rayons(A.lire_rayons(base)) != ""
        autres = sorted(math.dist(e[:2], p["etoiles"][i][:2]) for i, e in avant["etoiles"].items() if i not in cuisine)
        assert max(autres) == 0 and p["liens"] == avant["liens"]  # les autres catégories ne bougent pas
        centres = {n: np.mean([p["etoiles"][i][:2] for i in cuisine if p["etoiles"][i][3] == n], axis=0) for n in range(3)}
        assert np.mean([min(centres, key=lambda n: math.dist(centres[n], p["etoiles"][i][:2])) == p["etoiles"][i][3] for i in cuisine]) > .8  # rassemblées par rayon
        ranges(len(cuisine))  # un rangement de plus : seul le sous-sujet des étoiles change
        calculer(base)
        q = lit()
        assert {i: e[:3] for i, e in q["etoiles"].items()} == {i: e[:3] for i, e in p["etoiles"].items()} and q["themes"][t]["sous"][q["etoiles"][cuisine[-1]][3]]["rayon"] != "autre"
        classement["F242"] = "cuisine"
        (base / A.FICHIER).write_text(json.dumps(classement), encoding="utf-8")
        ecrit([*faits, {"id": "F242", "theme": "mon-projet", "sujet": "four pain levure", "texte": "pain"}])
        (base / A.RAYONS).write_text(json.dumps({**A.lire_rayons(base), "F242": "cu-pain"}), encoding="utf-8")
        calculer(base)  # un fait nouveau se pose dans son rayon, rien d'autre ne bouge
        n = lit()
        assert all(n["etoiles"][i] == e for i, e in q["etoiles"].items()) and n["themes"][t]["sous"][n["etoiles"]["F242"][3]]["rayon"] == "cu-pain"
        (base / A.RAYONS).unlink()  # plus de rayons : retour au regroupement par ressemblance
        calculer(base)
        assert not any("rayon" in s for x in lit()["themes"] for s in x["sous"]) and lit()["rayons"] == ""
    print("test ok")


if __name__ == "__main__":
    test() if sys.argv[1] == "test" else (rafraichir if sys.argv[2:] == ["rafraichir"] else calculer)(Path(sys.argv[1]).resolve())
