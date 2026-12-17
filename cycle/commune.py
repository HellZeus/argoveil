"""Base commune, côté PC : envoie les faits que la personne a acceptés, télécharge la base validée, aide à vérifier.
Rien ne part sans invitation (donnees\\chef.json) ni sans l'accord de la personne (page « Mes sujets », « La base commune »).
Sans invitation, la base validée se lit quand même à l'adresse publique (app\\version.json, « commune »), si la personne garde
le choix « Ma base + la base commune » (réglage commune_lire) ; seul le numéro du dernier fait reçu part alors.

  python commune.py test   contrôle complet avec un vrai chef local, sans IA ni recherche web"""
import json
import re
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "chef")]
import categories as A  # noqa: E402
import connaissances as C  # noqa: E402

ATTENTE_S = 600   # rien à faire chez le chef : on repasse dans 10 minutes
TACHES = 5        # tâches de vérification par passage, puis la main revient aux sujets de la personne
PAR_ENVOI = 100   # comme PROPOSES_PAR_ENVOI du chef
CITATION = re.compile(r"Citation(?: de la page)? : « (.*?) »", re.S)
PHRASE_PAGE = re.compile(r"Citation de la page : « (.*?) »", re.S)
PAGE_ET_PHRASE = re.compile(r"\[(?:officielle|reconnue|autre)\] (https?://\S+) : [^«\[]*?Citation(?: de la page)? : « (.*?) »", re.S)


def preuve_et_phrase(f):
    """(page, phrase qui prouve le fait), lues dans la note ; la page citée dans la note passe avant le lien « preuve »."""
    note = f.get("note") or ""
    if m := PAGE_ET_PHRASE.search(note):
        return m[1], m[2]
    if m := PHRASE_PAGE.search(note):
        return f.get("preuve") or "", m[1]
    # « Citation : « … » » seule = ce qui est dit dans la vidéo ; la phrase de la page, s'il y en a une, vient après
    phrases = re.findall(r"« (.*?) »", note, re.S)[1 if note.lstrip().startswith("Citation : «") else 0:]
    return f.get("preuve") or "", phrases[-1] if phrases else ""


def adresse_publique():
    """Base commune ouverte à tous, en lecture seule : vide tant qu'aucune n'est en ligne."""
    try:
        a = json.loads((Path(__file__).resolve().parents[1] / "app" / "version.json").read_text(encoding="utf-8")).get("commune", "")
        return a if isinstance(a, str) else ""
    except (OSError, ValueError, AttributeError):
        return ""


def lire_commune(donnees):
    """Choix de la personne : vrai = « Ma base + la base commune », faux = « Seulement ma base »."""
    try:
        return json.loads((Path(donnees) / "reglages.json").read_text(encoding="utf-8")).get("commune_lire", True) is not False
    except (OSError, ValueError, AttributeError):
        return True


def invitation(donnees):
    try:
        i = json.loads((Path(donnees) / "chef.json").read_text(encoding="utf-8"))
        return i if isinstance(i.get("adresse"), str) and isinstance(i.get("cle"), str) else None
    except (OSError, ValueError, AttributeError):
        return None


def V_client(adresse, cle):
    """Contrôle l'adresse comme le fera le volontaire (https hors de la maison) ; lève ValueError sinon."""
    import volontaire as V
    return V.Client(adresse, cle)


def lire_etat(donnees):
    try:
        e = json.loads((Path(donnees) / "commune_etat.json").read_text(encoding="utf-8"))
        return e if isinstance(e, dict) else {}
    except (OSError, ValueError):
        return {}


def noter_etat(donnees, **valeurs):
    C.ecrire_atomique(Path(donnees) / "commune_etat.json", json.dumps({**lire_etat(donnees), **valeurs}, ensure_ascii=False))


def a_faire(donnees, reglages):
    """Vrai si l'étape « Base commune » doit passer maintenant."""
    if not invitation(donnees) and not (adresse_publique() and lire_commune(donnees)):
        return False
    attente = time.time() < float(lire_etat(donnees).get("prochain", 0) or 0)
    envois = (Path(donnees) / "commune_a_envoyer.jsonl").is_file()
    return envois or not attente


def norme(texte):
    return re.sub(r"\W+", " ", str(texte).lower()).strip()


def faits(donnees, propres=()):
    """Faits validés par d'autres personnes, pour la recherche et l'IA : numéro « C… », marqués « commune ».
    Ceux que la personne a déjà dans sa base ne sont pas montrés deux fois. Rien si elle a choisi « Seulement ma base »."""
    if not lire_commune(donnees):
        return []
    deja = {norme(f.get("texte")) for f in propres}
    vus, sortie = set(), []
    for f in C.lire(Path(donnees) / "base" / "commune.jsonl"):
        n = norme(f.get("texte"))
        if n and n not in deja and n not in vus and isinstance(f.get("n"), int):
            vus.add(n)
            sortie.append({**f, "id": f"C{f['n']}", "commune": True})
    return sortie


def vus(donnees):
    """Numéros des faits déjà montrés à la personne : partagés (+) ou gardés pour elle (-)."""
    try:
        return {l[1:] for l in (Path(donnees) / "commune_vus.txt").read_text(encoding="utf-8").split() if l[:1] in "+-"}
    except OSError:
        return set()


def a_partager(donnees, propres):
    """Faits vérifiés de la personne pas encore montrés : ce qui partirait, avec sa source et la phrase qui le prouve."""
    deja = vus(donnees)
    return [{"id": f["id"], "sujet": f.get("sujet", ""), "texte": f["texte"], "theme": f.get("theme", ""), "preuve": (p := preuve_et_phrase(f))[0],
             "citation": p[1], "video": (f.get("source") or {}).get("url", "")}
            for f in propres if f.get("statut") == "verifie" and f.get("id") and f["id"] not in deja and not C.prive(f)]


def partager(donnees, propres, oui, non):
    """La personne a choisi : « oui » part au prochain passage, « non » ne lui est plus montré. Rend le nombre mis en attente."""
    a_montrer = {f["id"]: f for f in a_partager(donnees, propres)}
    originaux = {f.get("id"): f for f in A.appliquer(propres, A.lire(Path(donnees) / "base"))}  # la catégorie part avec le fait
    oui = [i for i in dict.fromkeys(oui) if i in a_montrer]
    non = [i for i in dict.fromkeys(non) if i in a_montrer and i not in oui]
    if oui:
        with open(Path(donnees) / "commune_a_envoyer.jsonl", "a", encoding="utf-8", newline="\n") as s:
            for i in oui:
                f = originaux[i]  # le fait complet (type, source), pas l'aperçu montré à la personne
                m = a_montrer[i]  # sa preuve et sa phrase : relues par le serveur, elles comptent comme 1er avis
                preuves = [{"url": m["preuve"], "citation": m["citation"]}] if m["preuve"].startswith("http") and m["citation"] else []
                s.write(json.dumps({**{k: f.get(k) for k in ("theme", "sujet", "texte", "type", "source", "categorie")}, "preuves": preuves},
                                   ensure_ascii=False) + "\n")
    with open(Path(donnees) / "commune_vus.txt", "a", encoding="utf-8", newline="\n") as s:
        s.writelines([f"+{i}\n" for i in oui] + [f"-{i}\n" for i in non])
    return len(oui)


def envoyer(client, donnees):
    """Envoie la file par paquets ; ce qui n'est pas parti reste dans le fichier pour la fois suivante."""
    fichier = Path(donnees) / "commune_a_envoyer.jsonl"
    file, n = C.lire(fichier), 0
    while file:
        n += client.envoyer("/proposer", faits=file[:PAR_ENVOI])["ajoutes"]
        file = file[PAR_ENVOI:]
        if file:
            C.ecrire_jsonl(fichier, file)
        else:
            fichier.unlink()
    return n


def telecharger(client, donnees, chemin="/validee"):
    """Ajoute à base\\commune.jsonl les faits validés depuis la dernière fois (« /lecture » : sans invitation)."""
    depuis, n = int(lire_etat(donnees).get("depuis", 0) or 0), 0
    while lot := client.envoyer(chemin, depuis=depuis)["faits"]:
        if any(type(f.get("n")) is not int or f["n"] <= depuis for f in lot):
            raise OSError("réponse illisible")  # sinon la lecture pourrait tourner en rond
        with open(Path(donnees) / "base" / "commune.jsonl", "a", encoding="utf-8", newline="\n") as s:
            s.writelines(json.dumps(f, ensure_ascii=False) + "\n" for f in lot if not f.get("ecarte"))
        depuis, n = lot[-1]["n"], n + sum(not f.get("ecarte") for f in lot)
        noter_etat(donnees, depuis=depuis)
    return n


def passage(aider=None):
    import volontaire as V
    d = C.donnees()
    inv = invitation(d)
    suivi = C.Suivi("commune", 3)
    if not inv:
        try:
            if (adresse := adresse_publique()) and lire_commune(d):
                suivi.fait(f"{telecharger(V.Client(adresse, ''), d, '/lecture')} fait(s) validé(s) reçu(s)")
            noter_etat(d, prochain=time.time() + ATTENTE_S * 6, erreur="", dernier=time.time())  # lecture seule : une fois par heure suffit
        except (OSError, ValueError) as e:
            noter_etat(d, prochain=time.time() + ATTENTE_S, erreur=f"La base commune ne répond pas ({type(e).__name__}).")
        return suivi.fin()
    client = V.Client(inv["adresse"], inv["cle"])
    try:
        suivi.fait(f"{envoyer(client, d)} fait(s) partagé(s)")
        suivi.fait(f"{telecharger(client, d)} fait(s) validé(s) reçu(s)")
        aide = C.reglages().get("base", "les_deux") == "les_deux"
        r = (aider or V.faire)(TACHES) if aide else "rien"
        suivi.fait(f"aide à la vérification : {r}")
        noter_etat(d, prochain=time.time() + (ATTENTE_S if r in ("rien", "pause", None) else 0), erreur="", dernier=time.time())
    except OSError as e:  # chef éteint ou réseau coupé : on réessaie plus tard, rien n'est perdu
        noter_etat(d, prochain=time.time() + ATTENTE_S, erreur=f"Le serveur de la base commune ne répond pas ({type(e).__name__}).")
    return suivi.fin()


def test():
    import os
    import tempfile
    import threading

    import chef as K
    global adresse_publique
    vraie, adresse_publique = adresse_publique, lambda: ""  # l'essai ne contacte jamais la vraie base commune
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as racine:  # Windows garde parfois chef.sqlite un instant
        d = Path(racine) / "donnees"
        (d / "base").mkdir(parents=True)
        (d / "reglages.json").write_text('{"base": "les_deux"}', encoding="utf-8")
        os.environ.update(CYCLE_DONNEES=str(d), CYCLE_REGLAGES=str(d / "reglages.json"))
        chef = K.Chef(Path(racine) / "chef")
        serveur = K.serveur(chef, "127.0.0.1", 0)
        threading.Thread(target=serveur.serve_forever, daemon=True).start()
        f1 = {"id": "F1", "theme": "minecraft-serveur", "sujet": "Port", "texte": "Le port par défaut est 25565.", "type": "chiffre", "statut": "verifie",
              "note": "Page officielle. Citation : « port par défaut 25565 »", "preuve": "https://minecraft.wiki/x", "source": {"video": "v1", "url": "https://youtu.be/v1"}}
        f2 = {**f1, "id": "F2", "texte": "Une autre info vérifiée."}
        f3 = {**f1, "id": "F3", "statut": "probable", "texte": "Pas encore sûr."}
        propres = [f1, f2, f3]
        assert not a_faire(d, {})  # sans invitation : rien ne part
        assert [x["id"] for x in a_partager(d, propres)] == ["F1", "F2"] and a_partager(d, propres)[0]["citation"] == "port par défaut 25565"
        (d / "base" / A.FICHIER).write_text('{"F1": "jeux-video"}', encoding="utf-8")
        assert partager(d, propres, ["F1", "F1", "F9"], ["F2"]) == 1 and a_partager(d, propres) == []
        assert preuve_et_phrase({"preuve": "https://a.org", "note": "[officielle] https://b.org/x : Citation de la page : « phrase b »"}) == ("https://b.org/x", "phrase b")
        assert preuve_et_phrase({"preuve": "https://a.org", "note": "Citation : « dit en vidéo » La page dit : « phrase a »."}) == ("https://a.org", "phrase a")
        assert preuve_et_phrase({"preuve": "https://a.org", "note": "Citation : « dit en vidéo »"}) == ("https://a.org", "")
        envoi = C.lire(d / "commune_a_envoyer.jsonl")[0]
        assert envoi["categorie"] == "jeux-video" and envoi["preuves"] == [{"url": "https://minecraft.wiki/x", "citation": "port par défaut 25565"}]
        C.ecrire_atomique(d / "chef.json", json.dumps({"adresse": f"http://127.0.0.1:{serveur.server_address[1]}", "cle": chef.inviter("pc")}))
        assert a_faire(d, {})
        passage(aider=lambda n: "rien")
        assert not (d / "commune_a_envoyer.jsonl").exists() and chef.etat()["taches"]["recu"] == 1 and not a_faire(d, {})  # preuve à relire
        assert chef.donner("pc") is None  # son propre fait ne lui revient pas
        chef.db.execute("UPDATE taches SET etat='valide', resultat=?", (json.dumps({**f1, "id": "X", "texte": "Validé par d'autres."}),))
        noter_etat(d, prochain=0)
        passage(aider=lambda n: "recu")
        assert json.loads(chef.db.execute("SELECT fait FROM taches").fetchone()[0])["categorie"] == "jeux-video"
        assert [f["id"] for f in faits(d, propres)] == ["C1"] and faits(d, [{"texte": "validé par d'autres"}]) == []
        assert lire_etat(d)["prochain"] <= time.time() and lire_etat(d)["depuis"] == 1
        # sans invitation : lecture seule à l'adresse publique, rien d'autre ne part ; « Seulement ma base » coupe tout
        garde, adresse_publique = adresse_publique, lambda: f"http://127.0.0.1:{serveur.server_address[1]}"
        try:
            inv = (d / "chef.json").read_bytes()
            (d / "chef.json").unlink()
            (d / "base" / "commune.jsonl").unlink()
            noter_etat(d, prochain=0, depuis=0)
            chef.importer([{**f1, "texte": "Écris à moi" + "@exemple.fr."}, {**f1, "texte": "Un fait de plus."}])  # coupé : faux exemple
            chef.db.execute("UPDATE taches SET etat='valide', resultat=json_object('texte', 'Écris à moi' || '@exemple.fr', 'statut', 'verifie') WHERE id=2")
            chef.db.execute("UPDATE taches SET etat='valide', resultat=json_object('texte', 'Un fait de plus.', 'statut', 'verifie') WHERE id=3")
            assert chef.db.execute("SELECT COUNT(*) FROM taches").fetchone()[0] == 3, "le fait privé doit être en base pour l'essai"
            (d / "reglages.json").write_text('{"commune_lire": false}', encoding="utf-8")
            assert not a_faire(d, {}) and faits(d) == []
            (d / "reglages.json").write_text('{"commune_lire": true}', encoding="utf-8")
            assert a_faire(d, {})
            passage(aider=lambda n: 1 / 0)  # sans invitation, jamais d'aide ni d'envoi
            assert [f["texte"] for f in faits(d)] == ["Validé par d'autres.", "Un fait de plus."] and lire_etat(d)["depuis"] == 3 and not a_faire(d, {})
            assert "@" not in (d / "base" / "commune.jsonl").read_text(encoding="utf-8")
        finally:
            adresse_publique = garde
        (d / "chef.json").write_bytes(inv)
        serveur.shutdown()
        serveur.server_close()
        noter_etat(d, prochain=0)
        partager(d, [{**f1, "id": "F4", "texte": "Encore une."}], ["F4"], [])
        passage(aider=lambda n: "rien")  # chef éteint : le fait reste en file, l'erreur est notée
        assert (d / "commune_a_envoyer.jsonl").exists() and lire_etat(d)["erreur"].startswith("Le serveur")
        chef.db.close()
    adresse_publique = vraie
    print("test ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else passage()
