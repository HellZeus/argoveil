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

PAS = 10.5          # place d'une étoile
PROCHES = 5         # liens cherchés par fait
SEUIL = {"sens": 0.62, "mots": 0.30}
GROUPE = 45         # faits par sous-sujet, environ
MAX_GROUPES = 14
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
    res = []
    for l in p.read_text(encoding="utf-8").splitlines():
        try:
            f = json.loads(l)
        except ValueError:  # ligne coupée par un arrêt
            continue
        if f.get("id") and f.get("texte") and not f.get("remplace_par"):
            res.append(f)
    return list({f["id"]: f for f in res}.values())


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


def proches(M, lignes, seuil):
    """Liens (i, j) des lignes demandées vers leurs plus proches, par paquets pour ménager la mémoire."""
    liens, nb = set(), min(PROCHES, len(M) - 1)
    for k in range(0, len(lignes) if nb > 0 else 0, 1024):
        lot = lignes[k:k + 1024]
        S = M[lot] @ M.T
        S[np.arange(len(lot)), lot] = -1
        for i, voisins, s in zip(lot, np.argpartition(-S, nb - 1, axis=1)[:, :nb], S):
            liens |= {(min(int(i), int(j)), max(int(i), int(j))) for j in voisins if s[j] >= seuil}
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


def placer_sujet(M, groupes, liens, hasard):
    """Positions des faits d'un sujet : les liens rapprochent, les étoiles se repoussent, chaque amas retient les siennes."""
    rayons = [PAS * math.sqrt(len(g)) * .56 + 7 for g in groupes]
    P = ranger(rayons, ressemblances(M, groupes) if len(groupes) > 1 else None)
    tous = [i for g in groupes for i in g]
    ou = {i: n for n, i in enumerate(tous)}
    Q, centre, rayon = np.zeros((len(tous), 2)), np.zeros((len(tous), 2)), np.zeros(len(tous))
    for g, p, r in zip(groupes, P, rayons):
        X = M[g] - M[g].mean(0)
        A = X @ np.linalg.svd(X, full_matrices=False)[2][:2].T if len(g) > 2 else hasard.normal(size=(len(g), 2))
        angle, rang = np.arctan2(A[:, 1], A[:, 0]), np.argsort(np.argsort(-(M[g] @ M[g].mean(0))))
        k = [ou[i] for i in g]
        Q[k] = p + np.stack([np.cos(angle), np.sin(angle)], 1) * (np.sqrt((rang + .5) / len(g)) * r)[:, None]
        centre[k], rayon[k] = p, r
    Q += hasard.normal(size=Q.shape) * .5
    E = np.array([(ou[a], ou[b]) for a, b in liens if a in ou and b in ou], int).reshape(-1, 2)
    poids = np.sqrt(np.bincount(E.ravel(), minlength=len(tous)) + 1)
    for tour in range(260):
        if len(E):
            d = Q[E[:, 1]] - Q[E[:, 0]]
            l = np.linalg.norm(d, axis=1, keepdims=True) + 1e-6
            tire = d / l * np.clip(l - PAS * .8, 0, 30) * .10 * (1 - tour / 300)
            np.add.at(Q, E[:, 0], tire / poids[E[:, 0]][:, None])
            np.add.at(Q, E[:, 1], -tire / poids[E[:, 1]][:, None])
        ecarter(Q, PAS)
        d = Q - centre
        l = np.linalg.norm(d, axis=1, keepdims=True)
        Q -= d / (l + 1e-6) * np.clip(l - rayon[:, None], 0, None) * .25
    return tous, Q - Q.mean(0)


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


def tout_placer(faits, M, par_mot, liens, ancien):
    hasard, df = np.random.default_rng(7), Counter(m for s in par_mot for m in s)
    sujets = [t for t, _ in Counter(f.get("theme", "divers") for f in faits).most_common()]
    noms = {}  # anciens sous-sujets nommés : un groupe resté presque le même garde son nom
    for i, (_, _, t, s) in ancien.get("etoiles", {}).items():
        if s >= 0 and ancien["themes"][t]["sous"][s].get("nom"):
            noms.setdefault((ancien["themes"][t]["nom"], ancien["themes"][t]["sous"][s]["nom"]), set()).add(i)
    places = []
    for t in sujets:
        I = np.array([i for i, f in enumerate(faits) if f.get("theme", "divers") == t])
        k = max(1, min(MAX_GROUPES, round(len(I) / GROUPE)))
        a = grouper(unite(M[I] - M[I].mean(0) * .7), k, hasard) if k > 1 else np.zeros(len(I), int)
        groupes = sorted(([int(i) for i in I[a == g]] for g in range(k) if (a == g).any()), key=lambda g: (-len(g), g[0]))
        sous, pris = [], set()
        for g in groupes:
            ids, s = {faits[i]["id"] for i in g}, {"mots": mots_du_groupe(g, par_mot, df, pris)}
            s["exemples"] = [faits[g[j]]["id"] for j in np.argsort(-(M[g] @ M[g].mean(0)))[:14]]
            for (theme, nom), avant in noms.items():
                if theme == t and len(ids & avant) > .6 * len(ids | avant) and nom not in [x.get("nom") for x in sous]:
                    s["nom"] = nom
            sous.append(s)
        tous, Q = placer_sujet(M, groupes, liens, hasard)
        places.append((t, groupes, sous, tous, Q, float(np.percentile(np.linalg.norm(Q, axis=1), 99)) + 8))
    P = ranger([p[5] * 1.06 + 14 for p in places], ressemblances(M, [p[3] for p in places]) if len(places) > 1 else None, 1.8)
    res, couleur = {"themes": [], "etoiles": {}}, {t["nom"]: t["c"] for t in ancien.get("themes", []) if t["nom"] in sujets}  # un sujet garde sa couleur
    for t in sujets:
        couleur.setdefault(t, min(set(range(len(sujets))) - set(couleur.values()) or {len(couleur)}))
    for n, ((t, groupes, sous, tous, Q, r), p) in enumerate(zip(places, P)):
        res["themes"].append({"nom": t, "x": round(float(p[0]), 1), "y": round(float(p[1]), 1), "r": round(r, 1), "c": couleur[t], "sous": sous})
        rang = {i: s for s, g in enumerate(groupes) for i in g}
        for i, q in zip(tous, Q + p):
            res["etoiles"][faits[i]["id"]] = [round(float(q[0]), 1), round(float(q[1]), 1), n, rang[i]]
    return res


def ajouter(faits, M, ancien, sujets, nouveaux):
    """Chaque nouveau fait se pose à côté du plus proche fait déjà placé de son sujet."""
    etoiles = {f["id"]: ancien["etoiles"][f["id"]] for k, f in enumerate(faits) if k not in nouveaux}
    for n in sorted(nouveaux):
        f = faits[n]
        t = sujets[f.get("theme", "divers")]
        deja = np.array([i for i, g in enumerate(faits) if g["id"] in etoiles and etoiles[g["id"]][2] == t])
        x, y, s = ancien["themes"][t]["x"], ancien["themes"][t]["y"], -1
        if len(deja) and M[n].any():
            x, y, _, s = etoiles[faits[deja[(M[deja] @ M[n]).argmax()]]["id"]]
        a = int(hashlib.md5(f["id"].encode()).hexdigest()[:6], 16)
        etoiles[f["id"]] = [round(x + math.cos(a) * PAS * .8, 1), round(y + math.sin(a) * PAS * .8, 1), t, s]
    return {"themes": ancien["themes"], "etoiles": etoiles}


def calculer(base):
    faits, sortie = lire(base / "faits.jsonl"), base / "ciel_places.json"
    try:
        ancien = json.loads(sortie.read_text(encoding="utf-8"))
        ancien["n"], ancien["etoiles"], ancien["themes"], ancien["liens"], ancien["par"]
    except (OSError, ValueError, KeyError, TypeError):
        ancien = {}
    if not faits:
        return
    par_mot = [mots(f) for f in faits]
    par, M = vecteurs(base, faits, par_mot)
    sujets = {t["nom"]: n for n, t in enumerate(ancien.get("themes", []))}
    place = lambda f: f["id"] in ancien.get("etoiles", {}) and ancien["etoiles"][f["id"]][2] == sujets.get(f.get("theme", "divers"))  # noqa: E731
    if not ancien or ancien["par"] != par or len(faits) > ancien["n"] * 1.2 or any(f.get("theme", "divers") not in sujets for f in faits):
        liens = proches(M, np.arange(len(faits)), SEUIL[par])
        res = {"n": len(faits), **tout_placer(faits, M, par_mot, liens, ancien)}
    else:
        nouveaux = {i for i, f in enumerate(faits) if not place(f)}
        rang = {f["id"]: i for i, f in enumerate(faits)}
        liens = {(rang[a], rang[b]) for a, b in ancien["liens"] if a in rang and b in rang and rang[a] not in nouveaux and rang[b] not in nouveaux}
        liens |= proches(M, np.array(sorted(nouveaux), int), SEUIL[par])
        res = {"n": ancien["n"], **ajouter(faits, M, ancien, sujets, nouveaux)}
    res.update(par=par, liens=[[faits[a]["id"], faits[b]["id"]] for a, b in sorted(liens)])
    tmp = sortie.with_name(sortie.name + ".tmp")
    tmp.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, sortie)


def test():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        base = Path(d)
        lit = lambda: json.loads((base / "ciel_places.json").read_text(encoding="utf-8"))  # noqa: E731
        ecrit = lambda faits: (base / "faits.jsonl").write_text("".join(json.dumps(f) + "\n" for f in faits), encoding="utf-8")  # noqa: E731
        sujets = ["four pain levure", "four tarte pomme", "vis perceuse mur", "scie planche bois"]
        faits = [{"id": f"F{i}", "theme": "cuisine" if i % 4 < 2 else "bricolage", "sujet": sujets[i % 4], "texte": f"{sujets[i % 4]} conseil{i % 9}"} for i in range(240)]
        for n in (0, 1, 2, 5):  # les toutes petites bases aussi
            (base / "ciel_places.json").unlink(missing_ok=True)
            ecrit(faits[:n])
            calculer(base)
            assert not n or len(lit()["etoiles"]) == n
        ecrit(faits)
        calculer(base)
        p = lit()
        assert p["par"] == "mots" and len(p["etoiles"]) == 240 and [len(t["sous"]) for t in p["themes"]] == [3, 3] and p["liens"]
        Q = np.array([e[:2] for e in p["etoiles"].values()])
        ecarts = np.linalg.norm(Q[:, None] - Q[None], axis=2) + np.eye(240) * 99
        assert ecarts.min() > PAS * .3 and all(t["r"] < 200 for t in p["themes"])  # ni empilées, ni éparpillées
        p["themes"][0]["sous"][0]["nom"] = "Gardé"
        (base / "ciel_places.json").write_text(json.dumps(p), encoding="utf-8")
        ecrit([*faits[1:], {"id": "N1", "theme": "cuisine", "sujet": "four pain levure", "texte": "pain"}])
        calculer(base)
        q = lit()
        assert "N1" in q["etoiles"] and "F0" not in q["etoiles"] and all(q["etoiles"][i] == e for i, e in p["etoiles"].items() if i != "F0")  # rien d'autre ne bouge
        assert any("N1" in l for l in q["liens"]) and not any("F0" in l for l in q["liens"])
        ecrit([*faits, {"id": "J1", "theme": "jardin", "sujet": "Semis", "texte": "tomate"}])  # nouveau sujet : tout est refait, noms et couleurs gardés
        calculer(base)
        r = lit()
        couleurs = lambda x: {t["nom"]: t["c"] for t in x["themes"]}  # noqa: E731
        assert couleurs(r) == {**couleurs(p), "jardin": 2} and "Gardé" in [s.get("nom") for t in r["themes"] for s in t["sous"]]
    print("test ok")


if __name__ == "__main__":
    test() if sys.argv[1] == "test" else calculer(Path(sys.argv[1]).resolve())
