"""Étape « Ciel du savoir » : classe les faits, place les étoiles, puis nomme les sous-sujets."""
import json
import re
import subprocess
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import carte  # noqa: E402
import categories as A  # noqa: E402
import commune  # noqa: E402
import connaissances as C  # noqa: E402
import documents  # noqa: E402
import qwen_tri  # noqa: E402
import sens  # noqa: E402

CONSIGNE = """Donne un nom court et précis, en français simple, à ce groupe d'informations.
Choisis le point commun à la plupart des informations.
Dans « jeu », écris le jeu vidéo dont parle le groupe (Minecraft, Roblox…), ou rien s'il y en a plusieurs ou aucun. Ne répète pas le jeu dans « nom ».
Choisis un sujet différent de tous les titres déjà pris. Un synonyme, un pluriel ou des mots dans un autre ordre comptent comme le même titre.
Évite le nom de la catégorie seule. Si tu ne trouves pas de nom différent, rends un nom vide.
Réponds avec un objet JSON qui contient les clés « jeu » et « nom »."""
qwen_tri.astra_texte.petites(CONSIGNE, A.CONSIGNE)
FORME = {"type": "json_object", "schema": {"type": "object", "required": ["jeu", "nom"], "properties": {"jeu": {"type": "string", "maxLength": 20}, "nom": {"type": "string", "maxLength": 34}}}}


def fichier():
    return C.base() / "ciel_places.json"


def panne():
    return C.base() / "ciel_panne.txt"


def panne_du_jour():
    return panne().exists() and panne().read_text(encoding="utf-8") == str(date.today())


def lire():
    return A.lire_places(C.base())


def faits_publics():
    return [f for f in C.lire(C.base() / "faits.jsonl") if isinstance(f, dict) and f.get("id") and f.get("texte")]


def sans_nom(p):
    return [(t, n, s) for t in p.get("themes", []) if len(t["sous"]) > 1
            for n, s in enumerate(t["sous"], 1) if not s.get("nom")]


def sans_place(faits, classement, p):
    return sum(A.position(p, f["id"], classement.get(f["id"], "divers")) is None for f in faits)


def qwen_utilisable():
    """Les rayons sont rangés par Qwen seulement, avec une carte graphique : jamais avec le quota ChatGPT."""
    try:
        return (not qwen_tri.astra_texte.choisi() and C.reglages().get("profil") != "potato"
                and bool(C.memoire_nvidia() or C.carte_amd()) and (C.nv() / "bin" / "llama-server.exe").is_file())
    except (RuntimeError, OSError, ValueError):
        return False


def a_rayonner(actifs, classement):
    """Les faits sans rayon : ceux du PC, et, sur une machine de l'équipe, ceux de la base commune que le serveur n'a pas encore rangés."""
    if not qwen_utilisable():
        return []
    donnees = C.donnees()
    faits = A.appliquer(actifs + documents.faits(donnees), classement)
    if commune.lire_commune(donnees) and commune.lire_etat(donnees).get("equipe") is True:
        faits += [f for f in carte.lire(C.base()).get("faits", []) if isinstance(f, dict) and not f.get("rayon")]
    return A.sans_rayon(faits, A.lire_rayons(C.base()))


def rayons_changes(p):
    return bool(p.get("themes")) and p.get("rayons", "") != A.signature_rayons(A.lire_rayons(C.base()))


def a_rafraichir(p, actifs):
    """Vrai si les exemples et les noms du ciel ne viennent pas encore des seuls faits publics, ou si ces faits ont changé depuis."""
    actifs = {f["id"]: f for f in actifs}.values()  # un numéro en double : le dernier gagne, comme dans ciel_places.lire (sinon les deux comptes diffèrent toujours et l'étape recommence sans fin)
    return bool(p.get("themes")) and (p.get("noms") != C.MARQUE_NOMS or p.get("publics") != C.signature_publics(C.ids_publics(C.base(), actifs)))


def reste():
    """Compte le classement même si le calcul des places doit attendre demain."""
    publics, classement = faits_publics(), A.lire(C.base())
    a_ranger = A.sans_categorie(publics + documents.faits(C.donnees()), classement)
    ids = {f["id"] for f in a_ranger}
    actifs = [f for f in publics if not f.get("remplace_par") and f["id"] not in ids]
    rayons = len([f for f in a_rayonner(actifs, classement) if f["id"] not in ids])
    if panne_du_jour():
        return len(a_ranger) + rayons
    p = lire()
    return len(a_ranger) + rayons + sans_place(actifs, classement, p) + rayons_changes(p) + len(sans_nom(p)) + a_rafraichir(p, actifs)


def placer(*option):
    """Vrai si le calcul a marché. option « rafraichir » : seulement les exemples, mots et noms d'après les faits publics (les étoiles ne bougent pas)."""
    python = C.nv().parent.parent / ".venv" / "Scripts" / "python.exe"
    r = subprocess.run([str(python), "-I", str(Path(__file__).with_name("ciel_places.py")), str(C.base()), *option], stderr=subprocess.PIPE,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) if python.is_file() else None
    if r and r.returncode == 0:
        return True
    print("Le calcul du ciel a échoué." if r else "Le Python du moteur vidéo est introuvable.", file=sys.stderr)
    C.ecrire_atomique(panne(), str(date.today()))
    return False


def cle_nom(nom):
    texte = "".join(c for c in unicodedata.normalize("NFD", nom.casefold()) if not unicodedata.combining(c))
    return sorted(m.rstrip("sx") or m for m in re.findall(r"[a-z0-9]+", texte))


def nommer(url, suivi, p, faits):
    publics = C.textes_publics(C.base(), faits)  # {id: texte tel qu'il figure dans la base commune} : seuls ces textes sont montrés à l'IA
    faits = {f["id"]: f for f in faits}
    for t, n, s in sans_nom(p):
        categorie = A.NOMS[t["nom"]]
        pris = [x["nom"] for x in t["sous"] if x.get("nom")]
        exemples = [i for i in s.get("exemples", []) if i in faits and i in publics]  # seulement des faits déjà publics et non privés
        lignes = "\n".join(f"- {publics[i][:160]}" for i in exemples)  # le texte public, jamais le sujet ni le texte écrits chez la personne
        texte = f"Catégorie : {categorie}\nMots fréquents : {s['mots']}\nTitres déjà pris : {', '.join(pris) or 'aucun'}\n\n{lignes}"
        try:
            if len(exemples) < C.EXEMPLES_MIN:
                raise ValueError("pas assez de faits publics pour nommer")  # ni IA ni mots tirés du privé : repli plus bas
            rep = json.loads(qwen_tri.brut(url, texte, CONSIGNE, FORME))
            jeu, nom = (" ".join(str(rep.get(k) or "").split()).strip(" .:\"«»") for k in ("jeu", "nom"))
            if t["nom"] == "jeux-video" and nom and jeu and jeu.casefold() not in nom.casefold():
                nom = f"{jeu} : {nom[0].lower() if nom[1:2].islower() else nom[0]}{nom[1:]}"
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            nom = ""
        cle = cle_nom(nom)
        if (2 <= len(nom) <= 56 and cle and not re.fullmatch(r"groupe \d+", nom.casefold())
                and cle not in [cle_nom(x) for x in [categorie, *pris]]):
            s["nom"], s["nom_de"] = nom[0].upper() + nom[1:], exemples
        elif len(exemples) >= C.EXEMPLES_MIN and s.get("mots") and cle_nom(s["mots"]) not in [cle_nom(x) for x in pris]:
            s["nom"], s["nom_de"] = s["mots"], exemples  # mots tirés des seuls faits publics du groupe
        else:
            s["nom"] = f"Groupe {n}"
        C.ecrire_atomique(fichier(), json.dumps(p, ensure_ascii=False, separators=(",", ":")))
        suivi.fait(f"{categorie} : {s['nom']}")


def passage():
    publics, classement = faits_publics(), A.lire(C.base())
    actifs = [f for f in publics if not f.get("remplace_par")]
    a_ranger = A.sans_categorie(publics + documents.faits(C.donnees()), classement)
    suivi = C.Suivi("ciel", (len(a_ranger) + A.TAILLE - 1) // A.TAILLE)
    if a_ranger or a_rayonner(actifs, classement):
        suivi.en_cours("Range les faits par catégorie")
        proc, url = qwen_tri.demarrer()
        try:
            for n in A.ranger(C.base(), url, a_ranger, classement):
                suivi.fait(f"{n} faits rangés")
            if lot := a_rayonner(actifs, classement):  # après les catégories : un fait tout juste classé a son rayon dans la foulée
                suivi.etat["total"] += sum((sum(f["categorie"] == c for f in lot) + A.TAILLE - 1) // A.TAILLE for c in A.SOUS)
                suivi.en_cours("Range les faits par sous-sujet")
                for n in A.ranger_rayons(C.base(), url, lot, A.lire_rayons(C.base())):
                    suivi.fait(f"{n} faits rangés par sous-sujet")
        finally:
            proc.kill()
            proc.wait(timeout=30)

    p = lire()
    if not panne_du_jour() and (sans_place(actifs, classement, p) or rayons_changes(p)):
        suivi.etat["total"] += 1
        suivi.en_cours("Place les étoiles")
        if url := sens.serveur():
            try:
                sens.vecteurs_faits(url, actifs)
            except (OSError, ValueError, KeyError):
                pass
            finally:
                sens.fermer()
        if not placer():
            suivi.fin()
            return
        panne().unlink(missing_ok=True)
        p = lire()
        suivi.fait("Étoiles placées")
    if a_rafraichir(p, actifs) and not panne_du_jour():  # ciel d'une ancienne version, ou faits publics changés : exemples, mots et noms refaits d'après le public
        suivi.etat["total"] += 1
        suivi.en_cours("Met à jour les noms d'après les faits publics")
        if not placer("rafraichir"):
            suivi.fin()
            return
        p = lire()
        if a_rafraichir(p, actifs):  # toujours pas à jour : recommencer ne changera rien, le reste du travail passe ; nouvel essai demain
            C.ecrire_atomique(panne(), str(date.today()))
        suivi.fait("Noms mis à jour")
    a_nommer = sans_nom(p)
    if a_nommer and not panne_du_jour():
        suivi.etat["total"] += len(a_nommer)
        suivi.en_cours("Nomme les sous-sujets")
        proc, url = qwen_tri.demarrer()
        try:
            nommer(url, suivi, p, actifs)
        finally:
            proc.kill()
            proc.wait(timeout=30)
    suivi.fin()


def test():
    """nommer : l'IA ne voit que des faits publics (base commune reçue) et non privés ; moins de 3 = pas d'IA, repli « mots » ou « Groupe N ». Un nom venu d'exemples pas publics est à refaire."""
    import os
    import tempfile
    from types import SimpleNamespace
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        os.environ["CYCLE_DONNEES"] = d
        base = C.base()
        # chez la personne : sujet et texte à elle ; la citation partie (dans la note) est ce qui figure dans la base commune
        faits = [{"id": f"F{i}", "sujet": f"Sujet {i}", "texte": f"Texte du fait numéro {i} sur le serveur", "note": f"Citation : « Texte public {i} du serveur de test »"} for i in range(12)]
        (base / "commune.jsonl").write_text("".join(json.dumps({"n": i, "texte": f"Texte public {i} du serveur de test"}) + "\n" for i in (0, 1, 2, 3, 4, 5)), encoding="utf-8")  # F0..F5 publics
        vues = []
        vrai_brut, qwen_tri.brut = qwen_tri.brut, lambda url, texte, consigne, forme: (vues.append(texte), json.dumps({"jeu": "", "nom": "Réglages du serveur"}))[1]
        suivi = SimpleNamespace(fait=lambda *a: None)
        try:
            sous = lambda **x: {"mots": "Serveur", "exemples": [f"F{i}" for i in range(12)], **x}  # le ciel d'avant listait des exemples de toute la base, dont des faits pas publics
            p = {"themes": [{"nom": "jeux-video", "sous": [sous(), sous(exemples=["F0", "F1", "F9"], mots="Port"), sous(exemples=["F0", "F1", "F2"], mots="Moteur")]}]}
            nommer("http://x", suivi, p, faits)
            tout = "".join(vues)
            assert len(vues) == 2 and "Texte public 9" not in tout and all(f"Texte public {i} " not in tout for i in range(6, 12))  # que des faits publics
            assert "Texte public 3 " in vues[0] and "Texte public 0 " in vues[1]
            assert "Sujet" not in tout and "Texte du fait numéro" not in tout  # le texte public seulement : jamais le sujet ni le texte écrits chez la personne
            s1, s2, s3 = p["themes"][0]["sous"]
            assert s2["nom"] == "Groupe 2" and "nom_de" not in s2  # 2 faits publics seulement : pas d'IA, et les mots (« Port ») ne sont pas repris
            assert s1["nom"] == "Réglages du serveur" and set(s1["nom_de"]) <= {f"F{i}" for i in range(6)} and s3["nom"] == "Moteur"  # le titre déjà pris n'est pas redonné : mots du groupe
        finally:
            qwen_tri.brut = vrai_brut
        # repli : au moins 3 faits publics mais l'IA ne répond pas bien : les mots (venus du public), sinon « Groupe N »
        qwen_tri.brut = lambda *a: "pas du json"
        try:
            q = {"themes": [{"nom": "jeux-video", "sous": [{"mots": "Moteur", "exemples": ["F0", "F1", "F2"]}, {"mots": "", "exemples": []}]}]}
            nommer("http://x", suivi, q, faits)
            assert [s["nom"] for s in q["themes"][0]["sous"]] == ["Moteur", "Groupe 2"]
        finally:
            qwen_tri.brut = vrai_brut
        # un ciel d'avant ou des faits publics changés : à rafraîchir ; un nom sans fait d'origine public est à refaire
        publics = C.ids_publics(base, faits)
        assert publics == {f"F{i}" for i in range(6)}
        a_jour = {"themes": [{"nom": "x", "sous": []}], "noms": C.MARQUE_NOMS, "publics": C.signature_publics(publics)}
        assert not a_rafraichir(a_jour, faits) and a_rafraichir({"themes": [{"nom": "x", "sous": []}]}, faits) and a_rafraichir({**a_jour, "publics": "autre"}, faits) and not a_rafraichir({}, faits)
        double = [faits[0], *faits[1:], {**faits[0], "texte": "Un autre fait, gardé chez la personne", "note": ""}]  # même numéro, deux faits : c'est le dernier qui compte
        assert a_rafraichir(a_jour, double) and not a_rafraichir({**a_jour, "publics": C.signature_publics(publics - {"F0"})}, double)
        # rayons : rien sans carte graphique ; les faits communs seulement sur une machine de l'équipe ; rangés au passage, puis plus redemandés
        C.ecrire_jsonl(base / "faits.jsonl", faits[:2])
        (base / A.FICHIER).write_text(json.dumps({"F0": "cuisine", "F1": "divers"}), encoding="utf-8")
        C.ecrire_atomique(base / carte.FICHIER, json.dumps({"faits": [{"id": "C1", "texte": "a", "categorie": "cuisine"}, {"id": "C2", "texte": "b", "categorie": "cuisine", "rayon": "cu-pain"}]}))
        global qwen_utilisable
        vraie, vrais = qwen_utilisable, (commune.lire_commune, commune.lire_etat, qwen_tri.demarrer, qwen_tri.brut, qwen_tri.paralleles)
        try:
            classement, actifs = A.lire(base), faits[:2]
            qwen_utilisable = lambda: False  # noqa: E731
            assert a_rayonner(actifs, classement) == []
            qwen_utilisable = lambda: True  # noqa: E731
            commune.lire_commune, commune.lire_etat = lambda d: True, lambda d: {}
            assert [f["id"] for f in a_rayonner(actifs, classement)] == ["F0"]
            commune.lire_etat = lambda d: {"equipe": True}
            assert [f["id"] for f in a_rayonner(actifs, classement)] == ["F0", "C1"]
            faux = SimpleNamespace(kill=lambda: None, wait=lambda timeout: None)
            qwen_tri.demarrer, qwen_tri.paralleles = lambda: (faux, "local"), lambda: 1
            qwen_tri.brut = lambda url, texte, consigne, forme: json.dumps(dict.fromkeys(json.loads(texte), "Pain et pâtes"))
            panne().write_text(str(date.today()), encoding="utf-8")  # placement en panne : le rangement se fait quand même
            assert reste() == 2
            passage()
            assert A.lire_rayons(base) == {"F0": "cu-pain", "C1": "cu-pain"} and reste() == 0
        finally:
            qwen_utilisable = vraie
            commune.lire_commune, commune.lire_etat, qwen_tri.demarrer, qwen_tri.brut, qwen_tri.paralleles = vrais
    print("test ok")


if __name__ == "__main__" and sys.argv[1:] == ["test"]:
    test()
