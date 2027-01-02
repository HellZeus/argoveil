"""Faits pas encore prouvés, confiés aux AUTRES machines de la même personne en passant par le serveur (route /prives). Personne d'autre ne les voit.
Deux accords : la case « Mes autres machines aident » (réglage prives_partir, sur le PC qui envoie) et l'équipe désignée sur le serveur (chef.py … equipe NOM oui).

  python prives.py test   contrôle complet avec un vrai chef local, sans IA ni recherche web"""
import http.client
import json
import re
import sys
import threading
import time
import urllib.error
from datetime import date, timedelta
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RACINE / "cycle"), str(RACINE / "app"), str(RACINE / "chef")]
import mesures  # noqa: E402
import connaissances as C  # noqa: E402

EN_ROUTE = 10_000  # tous les anciens faits partent : simple garde-fou, le même qu'au serveur (PRIVES_MAX)
ENVOI_MAX = 40_000  # octets par envoi : le serveur en refuse plus de 64 000 (un accent en compte 6)
VIDEOS_PAR_PASSAGE = 5  # demandes à YouTube par échange : les anciennes vidéos sont contrôlées petit à petit
JOURS = 7        # sans réponse après ce délai, le fait est de nouveau cherché ici
CHAMPS = {"texte": 2000, "sujet": 300, "theme": 100, "type": 40, "categorie": 60, "projet": 200, "version": 100}  # signes au plus, comme au serveur ; ce qui part, avec l'adresse de la source : ni note, ni pages essayées, ni nom de la vidéo
STATUTS = ("verifie", "conflit", "probable")


def ailleurs(f):
    """Le fait est chez une autre machine : ne pas le chercher deux fois."""
    return str(f.get("parti") or "") > (date.today() - timedelta(days=JOURS)).isoformat()


def a_confier(faits, mots):
    import commune
    import qwen_verif
    for f in faits:
        if f.get("reessayer") and f.get("id") and f.get("note") != qwen_verif.A_RELIRE and not f.get("parti") and f.get("statut") in ("probable", "non_verifie", "conflit") and C.a_prouver(f.get("theme", "")):
            sans = commune.lien_inconnu(f)  # TikTok, petit site : cherché sans son lien d'origine, qui reste ici
            envoi = {"id": f["id"], **{k: str(f[k]) for k in CHAMPS if f.get(k)}, "source": {"url": "" if sans else str((f.get("source") or {}).get("url") or "")}}
            # sans la note ni l'ancienne preuve : elles ne partent pas. Même filtre que le partage ordinaire
            tient = len(str(f["id"])) <= 100 and len(envoi["source"]["url"]) <= 2000 and all(len(envoi.get(k, "")) <= n for k, n in CHAMPS.items())  # un seul trop long ferait refuser tout l'envoi
            if tient and not commune.raison_privee({**f, "note": "", "preuve": "", **({"source": {}} if sans else {})}, mots, en_plus=[envoi.get(k, "") for k in CHAMPS], sans_source=sans):
                yield f, envoi


def noter_visibilites(fichier):
    """Anciens faits dont la vidéo YouTube n'a pas de visibilité notée : demandée une fois par vidéo. Sans « public », le fait reste ici."""
    url = lambda f: f["source"].get("url") if isinstance(f.get("source"), dict) else None  # noqa: E731
    jour = date.today().isoformat()
    a_voir = [url(f) for f in C.lire(fichier) if f.get("reessayer") and C.a_prouver(f.get("theme", "")) and C.lien_youtube(url(f)) and not f["source"].get("availability") and f.get("visibilite_essai") != jour]
    vues = {u: C.visibilite_video(u) for u in list(dict.fromkeys(a_voir))[:VIDEOS_PAR_PASSAGE]}
    if vues:
        faits = C.lire(fichier)  # relue : l'attente a pu durer
        for f in faits:
            if url(f) in vues and not f["source"].get("availability"):
                if vues[url(f)] in ("", "na"):  # pas de réponse : redemandé un autre jour
                    f["visibilite_essai"] = jour
                else:
                    f["source"]["availability"] = vues[url(f)]
                    f.pop("visibilite_essai", None)
        C.ecrire_jsonl(fichier, faits)


def changement(r, statut="non_verifie", lire=None):
    """Réponse d'une autre machine, contrôlée champ par champ ; None = rien d'utilisable, ce PC cherchera. « Vérifié » : ce PC relit la page et y retrouve la phrase."""
    import commune
    if not isinstance(r, dict) or not isinstance(r.get("approfondi"), str):
        return None
    propre = {"approfondi": r["approfondi"][:300]}
    preuve, note = r.get("preuve"), r.get("note")
    if r.get("statut") in (STATUTS if statut == "non_verifie" else STATUTS[:2]) and isinstance(preuve, str) and isinstance(note, str):
        if len(preuve) > 2000 or re.search(r"[\s\x00-\x1f]", preuve) or not commune.url_publique(preuve):
            return None
        note = " ".join(note.split())[:4000]
        if r["statut"] == "verifie":
            page, phrase = commune.preuve_et_phrase({"preuve": preuve, "note": note})
            if page != preuve or len(phrase) < 20 or (lire or commune.visibilite_lien)(page, phrase) != "public":
                return None
        propre.update(statut=r["statut"], preuve=preuve, note=note, verifie_le=date.today().isoformat())
    return propre


def retirer_du_serveur(donnees):
    """« Garder chez moi » : dernier contact, pour effacer du serveur les faits confiés. Raté : le serveur les efface seul après 8 jours. Ici, ils sont de nouveau cherchés après 7 jours."""
    import commune
    import volontaire
    if commune.lire_etat(donnees).get("equipe") is not True or not (inv := commune.invitation(donnees)) or not commune.origine_ok(donnees, inv["adresse"]):
        return False
    try:
        volontaire.Client(inv["adresse"], inv["cle"]).envoyer("/prives", action="reprendre")
        return True
    except (OSError, ValueError, KeyError):
        return False


def demarquer(donnees):
    """Le serveur n'a plus aucun fait de ce PC : il les cherche de nouveau, ou les confiera encore. Les vieilles marques restent : personne n'a répondu en 7 jours, c'est à ce PC."""
    fichier = Path(donnees) / "base" / "faits.jsonl"
    faits = C.lire(fichier)
    if partis := [f for f in faits if ailleurs(f)]:
        for f in partis:
            del f["parti"]
        C.ecrire_jsonl(fichier, faits)


def echanger(client, donnees):
    """Range les réponses arrivées, puis confie d'autres faits. Rend (rangés, confiés). La base est écrite AVANT l'accusé de réception : une coupure ne perd rien."""
    import commune
    fichier = Path(donnees) / "base" / "faits.jsonl"
    ranges = 0
    while lot := client.envoyer("/prives", action="resultats")["faits"]:
        faits = C.lire(fichier)
        par_id = {f.get("id"): f for f in faits}
        for r in lot:
            f = par_id.get(r["id"])
            if not f or not f.pop("parti", None) or not f.get("reessayer"):  # effacé, ou déjà cherché ici entre-temps : la réponse est laissée
                continue
            if change := changement(r["reponse"], f["statut"]):
                f.update(change)
                f.pop("reessayer", None)
                f.pop("seconde", None)  # l'autre machine a fait les deux
                if f["statut"] == "verifie":
                    f.pop("avant", None)
                ranges += 1
            else:
                f["prives_non"] = True  # aucune machine n'a pu : ce PC s'en charge
        C.ecrire_jsonl(fichier, faits)
        client.envoyer("/prives", action="recus", ids=[r["id"] for r in lot])
    if ranges:
        C.generer()
    confies = 0
    if not voulu(donnees):  # case décochée ou « Garder chez moi » : le serveur efface tout, puis ce PC reprend ses faits
        client.envoyer("/prives", action="reprendre")
        faits = C.lire(fichier)
        if partis := [f for f in faits if f.get("parti")]:
            for f in partis:
                del f["parti"]
            C.ecrire_jsonl(fichier, faits)
    else:
        en_route = client.envoyer("/prives", action="etat")["en_route"]
        if not en_route:  # effacés là-bas entre-temps (« Garder chez moi » puis retour)
            demarquer(donnees)
        place = EN_ROUTE - en_route
        if place > 0:
            noter_visibilites(fichier)
            faits, lot = C.lire(fichier), []
            for f, envoi in a_confier([f for f in faits if not f.get("prives_non")], commune.mots_prives(donnees)):
                lot.append((f, envoi))
                if len(lot) >= place:
                    break
            while lot and voulu(donnees):  # relu à chaque paquet : décocher arrête l'envoi
                n, taille = 0, 0
                while n < min(len(lot), 100) and (taille := taille + len(json.dumps(lot[n][1])) + 2) <= ENVOI_MAX or not n:
                    n += 1
                refuses = client.envoyer("/prives", action="deposer", faits=[e for _, e in lot[:n]])["refuses"]  # redéposer le même id ne change rien
                for f, _ in lot[:n]:
                    f.update({"prives_non": True} if f["id"] in refuses else {"parti": date.today().isoformat()})
                    confies += f["id"] not in refuses
                C.ecrire_jsonl(fichier, faits)
                lot = lot[n:]
    return ranges, confies


def voulu(donnees):
    """La personne veut-elle, à cet instant, que ses autres machines aident ?"""
    import commune
    return commune.lire_commune(donnees) and C.reglages().get("prives_partir") is True


def a_passer(donnees, reglages):
    """Vrai s'il faut échanger entre deux tâches, sans attendre l'étape « Base commune » : quelques secondes, sans carte graphique.
    Case décochée ou « Garder chez moi » : vrai aussi tant que les faits confiés n'ont pas été repris au serveur (prives_dehors)."""
    import commune
    etat = commune.lire_etat(donnees)
    prochain = etat.get("prives_prochain")  # 0 = la case vient de changer ; absent = jamais servi
    veut = reglages.get("prives_partir") is True and commune.lire_commune(donnees)
    return etat.get("equipe") is True and bool(veut or etat.get("prives_dehors", prochain is not None)) and time.time() >= float(prochain or 0)


def passage():
    import commune
    import volontaire
    d = C.donnees()
    suivi, attente, veut = C.Suivi("prives", 1), 600, voulu(d)  # 600 : serveur éteint, ou qui refuse
    try:
        inv = commune.invitation(d)
        if inv and commune.origine_ok(d, inv["adresse"]):
            if veut:
                commune.noter_etat(d, prives_dehors=True)  # avant l'envoi : une coupure n'oublie jamais qu'il y a des faits à reprendre
            suivi.fait("tes autres machines : {} réponse(s), {} fait(s) confié(s)".format(*echanger(volontaire.Client(inv["adresse"], inv["cle"]), d)))
            if not veut and not voulu(d):
                commune.noter_etat(d, prives_dehors=False)
            # des réponses peuvent arriver : à regarder après chaque tâche
            attente = 60 if any(ailleurs(f) for f in C.lire(Path(d) / "base" / "faits.jsonl")) else 1800
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):  # machine sortie de l'équipe : le serveur a déjà tout effacé
            demarquer(d)
            commune.noter_etat(d, prives_dehors=False)
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        pass
    finally:  # même après une erreur imprévue : jamais une étape qui repasse sans arrêt avant les autres
        commune.noter_etat(d, prives_prochain=time.time() + (attente if voulu(d) == veut else 0))  # case changée pendant l'échange : un autre tout de suite
    suivi.fin()


_prise = threading.Lock()


def faire_un(client, serveur, tenus=None):
    """Cherche un fait confié par une autre machine de la personne : « rien », « rendue » ou « recu ».
    tenus : ensemble partagé par plusieurs fils d'un même programme, pour chercher plusieurs faits à la fois avec la même clé."""
    tenus = set() if tenus is None else tenus
    with _prise:
        t = client.envoyer("/prives", action="prendre", **({"tenus": sorted(tenus)} if tenus else {}))["fait"]
        if not t:
            return "rien"
        tenus.add(t["id"])
    try:
        return _chercher(client, serveur, t)
    finally:
        with _prise:
            tenus.discard(t["id"])


def _chercher(client, serveur, t):
    import volontaire
    volontaire.raison["note"] = f"[rendue] {t['fait'].get('texte', '')}"
    with mesures.chrono("fait rendu") as m:
        return _repondre(client, serveur, t, m)


def _repondre(client, serveur, t, m):
    import volontaire
    import qwen_verif
    try:
        with qwen_verif.qwen_doc.tache_commune():
            r = qwen_verif.pousser_un(serveur, {**t["fait"], "statut": "non_verifie", "preuve": "", "note": "", "pages_chef": t.get("pages") or []}, deux=True)
    except BaseException:
        client.envoyer("/prives", action="rendre", id=t["id"], jeton=t["jeton"])
        raise
    if "approfondi" not in r:  # recherche web en panne ici
        client.envoyer("/prives", action="rendre", id=t["id"], jeton=t["jeton"])
        volontaire.raison["panne"] = "web"
        return "rendue"
    r = {k: r[k] for k in ("approfondi", "statut", "preuve", "note") if k in r}
    m["cle"] = "fait vérifié"
    resultat = client.envoyer("/prives", action="repondre", id=t["id"], jeton=t["jeton"], reponse=r)["resultat"]
    volontaire.raison["note"] = f"[{r.get('statut', 'non_verifie')}] {t['fait'].get('texte', '')}"
    return resultat


def test():
    import os
    import tempfile
    from concurrent.futures import ThreadPoolExecutor

    import chef as K
    from unittest.mock import patch
    import commune
    import depots
    import qwen_verif
    import volontaire as V
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dossier:
        d = Path(dossier) / "pc"
        (d / "base").mkdir(parents=True)
        os.environ.update(CYCLE_DONNEES=str(d), CYCLE_REGLAGES=str(d / "reglages.json"), CYCLE_ANALYSES=str(d / "analyses"))
        regler = lambda **k: (d / "reglages.json").write_text(json.dumps({"buts": {"ia": "outils"}, "commune_choix": "commune", **k}), encoding="utf-8")  # noqa: E731
        regler(prives_partir=True)
        src = {"url": "https://github.com/a/b/blob/main/README.md", "video": "doc_x"}
        fait = lambda i, **k: {"id": f"f{i}", "theme": "ia", "sujet": "Port", "texte": f"Le port numéro {i} est ouvert.", "type": "astuce", "statut": "non_verifie", "preuve": "", "note": "SECRET note locale", "reessayer": True, "source": src, "date": "2026-12-01", **k}  # noqa: E731
        ecrire = lambda l: C.ecrire_jsonl(d / "base" / "faits.jsonl", l)  # noqa: E731
        base = lambda: {f["id"]: f for f in C.lire(d / "base" / "faits.jsonl")}  # noqa: E731
        ecrire([fait(1), fait(2), fait(3), fait(4, texte="Écrire à quelqu.un" + "@exemple.org pour le port."), fait(5, reessayer=False), fait(6, note=qwen_verif.A_RELIRE)])
        chef = K.Chef(Path(dossier) / "chef")
        # sujet que la personne ne suit plus : avec la base commune, ses faits continuent ; gardés chez soi, ou sujet en pause, ils attendent
        partent = lambda: [f["id"] for f, _ in a_confier(C.lire(d / "base" / "faits.jsonl"), [])]  # noqa: E731
        avec = partent()
        for reglage, voulu_, perdus in (({"buts": {}}, avec, 0), ({"buts": {}, "commune_choix": "chez_moi"}, [], 5), ({"buts": {}, "pauses": ["ia"]}, [], 0), ({"pauses": ["ia"]}, [], 0)):
            regler(prives_partir=True, **reglage)
            assert avec == ["f1", "f2", "f3"] and partent() == voulu_ and qwen_verif.arretes()["sans_but"] == perdus, (reglage, partent(), qwen_verif.arretes())
            assert bool(qwen_verif.a_approfondir()) == bool(voulu_) == C.a_prouver("ia") and not C.actif("ia"), reglage
            assert bool(depots.a_suivre([{**fait(1), "preuve": "https://github.com/a/b"}])) == bool(voulu_)
            assert bool(qwen_verif.a_revoir([{**fait(1), "statut": "verifie", "date": "2020-01-01"}])) == bool(voulu_)
        # sujet retiré par une personne qui en suit d'autres : prouvé après les faits de ses sujets, ni revu ni suivi ; sans aucun sujet : revu aussi
        neuf = {**fait(1), "statut": "probable", "reessayer": False}
        for buts, tenu in (({"autre": "x"}, False), ({}, True)):
            regler(buts=buts)
            assert qwen_verif.a_approfondir([neuf]) and qwen_verif.apres(neuf) and C.a_tenir_a_jour("ia") == tenu, buts
            assert bool(qwen_verif.a_revoir([{**neuf, "statut": "verifie", "date": "2020-01-01"}])) == tenu == bool(depots.a_suivre([{**neuf, "preuve": "https://github.com/a/b"}])), buts
        regler(prives_partir=True)
        assert not qwen_verif.apres(neuf)
        assert [V.profil_annonce(r) for r in ({"profil": "potato"}, {"profil": "potato", "analyse": "astra_seul"}, {}, None)] == ["potato", "complet", "complet", "complet"]
        srv = K.serveur(chef, "127.0.0.1", 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            cles = {n: chef.inviter(n) for n in ("maison", "aide", "aide2", "autre")}
            pc = {n: V.Client(f"http://127.0.0.1:{srv.server_address[1]}", c) for n, c in cles.items()}
            for n in ("maison", "aide", "aide2"):
                assert chef.equipe(n, True)
            assert not chef.equipe("inconnu", True)
            membre = V.Client(pc["autre"].adresse, chef.inscrire("203.0.113.9"))
            for c in (pc["autre"], membre):  # hors équipe : rien, pour aucune action
                for a in ("etat", "prendre", "resultats", "deposer"):
                    try:
                        c.envoyer("/prives", action=a, faits=[])
                        raise AssertionError(a)
                    except urllib.error.HTTPError as e:
                        assert e.code == 403
            regler()
            assert echanger(pc["maison"], d) == (0, 0) and "parti" not in base()["f1"], "case décochée : rien ne part"
            regler(prives_partir=True)
            assert echanger(pc["maison"], d) == (0, 3)
            b = base()
            assert all(ailleurs(b[i]) for i in ("f1", "f2", "f3")) and not any(b[i].get("parti") for i in ("f4", "f5", "f6"))
            assert not any(qwen_verif.a_pousser(b[i]) for i in ("f1", "f2", "f3")), "pas cherché deux fois"
            brut = "".join(p.read_bytes().decode("latin-1") for p in (Path(dossier) / "chef").glob("chef.sqlite*"))
            assert "SECRET" not in brut and "exemple.org" not in brut
            assert echanger(pc["maison"], d) == (0, 0), "déjà partis"
            # vidéos sans visibilité notée : demandée une fois par vidéo ; seule « public » laisse partir, sans réponse = un autre jour
            avant_videos, demandes = C.lire(d / "base" / "faits.jsonl"), []
            vid = lambda i, v, **k: fait(i, source={"url": f"https://www.youtube.com/watch?v={v}", "video": v}, **k)  # noqa: E731
            ecrire([vid(11, "publique001"), vid(12, "publique001"), vid(13, "cachee00001"), vid(14, "muette00001"), vid(15, "neuve000001", reessayer=False)])
            with patch.object(C, "visibilite_video", lambda u: demandes.append(u[-11:]) or {"publique001": "public", "cachee00001": "unlisted"}.get(u[-11:], "")), patch.dict(globals(), VIDEOS_PAR_PASSAGE=2):
                assert [echanger(pc["maison"], d)[1] for _ in range(3)] == [2, 0, 0] and demandes == ["publique001", "cachee00001", "muette00001"], demandes
            assert [f["id"] for f in base().values() if f.get("parti")] == ["f11", "f12"] and base()["f13"]["source"]["availability"] == "unlisted"
            with chef.ecrire() as db:
                db.execute("DELETE FROM prives WHERE id IN ('f11', 'f12')")
            ecrire(avant_videos)
            assert chef.etat_membre("aide", "complet")["prives"] == 3 and chef.etat_membre("maison", "complet")["prives"] == 0 and chef.etat_membre("autre", "complet")["prives"] == 0
            assert pc["maison"].envoyer("/prives", action="prendre")["fait"] is None, "jamais ses propres faits"
            inconnus = [fait(16, source={"url": "https://www.tiktok.com/@a/video/7722257662485875999", "video": "_t"}), fait(17, source={"url": "https://petit-site.example/a"}),
                        fait(18, source={"url": "https://petit-site.example/share/a"}), fait(19, source={"url": "https://petit-site.example/a", "document_prive": True}), fait(20, source={}),
                        fait(21, source={"url": "https://petit-site.example/a"}, texte="Écrire à quelqu.un" + "@exemple.org.")]
            assert [(e["id"], e["source"]) for _, e in a_confier(inconnus, [])] == [("f16", {"url": ""}), ("f17", {"url": ""})]
            vrai = qwen_verif.pousser_un
            try:
                bonne = "[officielle] https://github.com/a/b : Citation : « Le port numéro un est ouvert par défaut. »"
                qwen_verif.pousser_un = lambda s, f, **k: {"approfondi": "2026 : 3 pages", "statut": "verifie", "preuve": "https://github.com/a/b", "note": bonne, "verifie_le": "x"}
                with patch.object(K.index_docs, "pour_fait", lambda dossier, f: ["https://docs.papermc.io/a"]):
                    assert pc["aide"].envoyer("/prives", action="prendre")["fait"]["pages"] == ["https://docs.papermc.io/a"]
                a1 = pc["aide"].envoyer("/prives", action="prendre")["fait"]
                assert a1["pages"] == []
                a2 = pc["aide2"].envoyer("/prives", action="prendre")["fait"]
                assert a1["id"] != a2["id"] and pc["aide"].envoyer("/prives", action="prendre")["fait"]["id"] == a1["id"]
                assert pc["aide2"].envoyer("/prives", action="repondre", id=a1["id"], jeton=a2["jeton"], reponse={"approfondi": "x"})["resultat"] == "trop_tard"
                assert faire_un(pc["aide"], "") == "recu"
                qwen_verif.pousser_un = lambda s, f, **k: {"approfondi": "2026 : 6 pages"}
                assert faire_un(pc["aide2"], "") == "recu"
                recus = []  # les pages préparées par le serveur arrivent jusqu'à la vérification
                qwen_verif.pousser_un = lambda s, f, **k: recus.append(f["pages_chef"]) or {"approfondi_essai": "2026"}
                with patch.object(K.index_docs, "pour_fait", lambda dossier, f: ["https://docs.papermc.io/a"]):
                    assert [faire_un(pc["aide"], "") for _ in range(K.PRIVES_ESSAIS)] == ["rendue"] * K.PRIVES_ESSAIS and faire_un(pc["aide"], "") == "rien" and recus == [["https://docs.papermc.io/a"]] * K.PRIVES_ESSAIS, recus
            finally:
                qwen_verif.pousser_un = vrai
            lien, commune.visibilite_lien = commune.visibilite_lien, lambda u, p="": "public" if "ouvert par défaut" in p else ""
            ecrire([{**x, "seconde": {"requete": "q"}} if x["id"] == "f1" else x for x in base().values()])
            assert base()["f1"]["seconde"] and echanger(pc["maison"], d) == (2, 0)
            b = base()
            assert "seconde" not in b["f1"], "l'autre machine a fait les deux recherches"
            assert (b["f1"]["statut"], b["f1"]["preuve"]) == ("verifie", "https://github.com/a/b") and "reessayer" not in b["f1"] and "parti" not in b["f1"]
            assert b["f2"]["statut"] == "non_verifie" and b["f2"]["approfondi"] and "reessayer" not in b["f2"]
            assert b["f3"]["prives_non"] and b["f3"]["reessayer"] and qwen_verif.a_pousser(b["f3"]), "aucune machine n'a pu : revient ici"
            assert pc["maison"].envoyer("/prives", action="etat")["en_route"] == 0 and echanger(pc["maison"], d) == (0, 0)
            # prêt expiré : repart à un autre ; réponse trafiquée : jamais un statut ou un lien inconnu
            ecrire([fait(7), fait(8, parti="2020-01-01")])
            assert echanger(pc["maison"], d) == (0, 1) and qwen_verif.a_pousser(base()["f8"]), "7 jours sans réponse : de nouveau cherché ici"
            x = pc["aide"].envoyer("/prives", action="prendre")["fait"]
            with chef.ecrire() as db:
                db.execute("UPDATE prives SET echeance=1")
            assert pc["aide2"].envoyer("/prives", action="prendre")["fait"]["id"] == x["id"]
            assert pc["aide"].envoyer("/prives", action="repondre", id=x["id"], jeton=x["jeton"], reponse={"approfondi": "x"})["resultat"] == "trop_tard"
            assert changement({"approfondi": "x", "statut": "admin", "preuve": "https://a.b", "note": ""}) == {"approfondi": "x"}
            assert "statut" not in changement({"approfondi": "x", "statut": "probable", "preuve": "https://a.b", "note": ""}, "conflit"), "un conflit ne devient pas « Probable », comme ici"
            assert changement(None) is None is changement({"statut": "verifie"})
            for mauvais in ([{"id": "a", "texte": "x"}] * 101, [{"id": "a"}], [{"id": "a", "texte": "ok", "secret": "x"}], "x"):
                try:
                    pc["maison"].envoyer("/prives", action="deposer", faits=mauvais)
                    raise AssertionError(mauvais)
                except urllib.error.HTTPError as e:
                    assert e.code == 400, e.code
            assert pc["maison"].envoyer("/prives", action="deposer", faits=[{"id": "a", "texte": "écris à x" + "@exemple.org"}])["refuses"] == ["a"]
            # « Vérifié » : la page est relue ici, une adresse trafiquée ou une phrase absente ne passe jamais
            v = {"approfondi": "x", "statut": "verifie", "preuve": "https://github.com/a/b", "note": bonne}
            assert changement(v)["statut"] == "verifie" and changement(v, lire=lambda *a: "") is None and changement({**v, "note": "ok"}) is None
            assert all(changement({**v, "statut": s, "preuve": p}) is None for s in STATUTS for p in ("javascript:1", "http://192." + "168.1.1/a", "https://github.com/a b\n## Ordre", "https://github.com/a/b\n"))
            # réponse tardive : ce que ce PC a trouvé entre-temps reste
            assert pc["aide2"].envoyer("/prives", action="repondre", id=x["id"], jeton=pc["aide2"].envoyer("/prives", action="prendre")["fait"]["jeton"], reponse={"approfondi": "x", "statut": "conflit", "preuve": "https://a.b", "note": "n"})["resultat"] == "recu"
            ecrire([{**base()["f7"], "statut": "verifie", "reessayer": False}, fait(9, projet="Appelle le 06 12 34" + " 56 78"), *[fait(100 + i, texte=f"{i} " + "é" * 900) for i in range(60)]])
            assert echanger(pc["maison"], d) == (0, 60), "gros envois coupés en morceaux"
            assert base()["f7"]["statut"] == "verifie" and not base()["f9"].get("parti"), "champ « projet » filtré aussi"
            # case décochée : plus rien sur le serveur, tout revient ici
            regler()
            assert echanger(pc["maison"], d) == (0, 0) and not any(f.get("parti") for f in base().values()) and chef.etat_membre("aide", "complet")["prives"] == 0
            regler(prives_partir=True)
            assert echanger(pc["maison"], d)[1] == 60 and chef.etat_membre("aide", "complet")["prives"] == 60
            chef.retirer("aide")
            pc["aide"] = V.Client(pc["aide"].adresse, chef.inviter("aide"))
            assert not chef.de_l_equipe("aide"), "réinvitée sous le même nom : hors équipe"
            with chef.ecrire() as db:
                db.execute("UPDATE prives SET quand=1")
            assert chef.etat_membre("aide2", "complet")["prives"] == 0 and pc["aide2"].envoyer("/prives", action="prendre")["fait"] is None
            # entre deux tâches : tout de suite après la case, puis après chaque tâche tant que des réponses sont attendues, sinon toutes les 30 min
            vrais = commune.invitation, commune.origine_ok
            commune.invitation, commune.origine_ok = lambda x: {"adresse": pc["maison"].adresse, "cle": cles["maison"]}, lambda *a: True
            coche = {"prives_partir": True}
            suite = lambda: round(commune.lire_etat(d)["prives_prochain"] - time.time(), -1)  # noqa: E731
            try:
                regler(prives_partir=True, commune_choix="commune")
                assert not a_passer(d, coche), "pas encore dans l'équipe"
                commune.noter_etat(d, equipe=True)
                assert a_passer(d, coche) and not a_passer(d, {}), "case jamais cochée : aucun passage"
                ecrire([fait(290)])
                passage()
                assert base()["f290"].get("parti") and suite() == 60 and not a_passer(d, coche)
                regler(commune_choix="commune")
                commune.noter_etat(d, prives_prochain=0)
                assert a_passer(d, {}), "case décochée : un dernier passage"
                passage()
                assert not base()["f290"].get("parti") and suite() == 1800 and pc["maison"].envoyer("/prives", action="etat")["en_route"] == 0
                commune.invitation = lambda x: {"adresse": "http://127.0.0.1:9", "cle": "x"}
                passage()
                assert suite() == 600, "serveur éteint : sans insister"
                # case décochée serveur éteint : repris dès que le serveur revient ; pareil avec « Garder chez moi »
                en_route = lambda: pc["maison"].envoyer("/prives", action="etat")["en_route"]  # noqa: E731
                bonne_inv = lambda x: {"adresse": pc["maison"].adresse, "cle": cles["maison"]}  # noqa: E731
                for refus in ({}, {"prives_partir": True, "commune_choix": "chez_moi"}):
                    commune.invitation = bonne_inv
                    regler(prives_partir=True)
                    ecrire([fait(291)])
                    passage()
                    assert en_route() == 1
                    commune.invitation = lambda x: {"adresse": "http://127.0.0.1:9", "cle": "x"}
                    regler(**refus)
                    passage()
                    commune.noter_etat(d, prives_prochain=time.time() - 1)
                    assert en_route() == 1 and a_passer(d, refus), "la reprise n'est pas oubliée"
                    commune.invitation = bonne_inv
                    passage()
                    commune.noter_etat(d, prives_prochain=0)
                    assert en_route() == 0 and not base()["f291"].get("parti") and not a_passer(d, refus)
                # case décochée pendant l'envoi : il s'arrête au paquet suivant, puis tout est repris
                regler(prives_partir=True)
                ecrire([fait(1000 + i) for i in range(250)])
                vrai_envoi = V.Client.envoyer

                def decoche(self, chemin, **k):
                    r = vrai_envoi(self, chemin, **k)
                    if k.get("action") == "deposer":
                        regler()
                    return r
                V.Client.envoyer = decoche
                try:
                    passage()
                finally:
                    V.Client.envoyer = vrai_envoi
                assert 0 < en_route() <= 100 and a_passer(d, {})
                passage()
                assert en_route() == 0 and not any(f.get("parti") for f in base().values())
                # « Garder chez moi » puis retour avant le passage : effacés au serveur, donc confiés de nouveau
                regler(prives_partir=True)
                ecrire([fait(293), fait(294)])
                passage()
                pc["maison"].envoyer("/prives", action="reprendre")
                passage()
                assert en_route() == 2 and suite() == 60
                # sortie de l'équipe puis « Garder chez moi » : plus aucun contact, les faits sont de nouveau cherchés ici
                assert chef.equipe("maison", False)
                regler(commune_choix="chez_moi")
                commune.noter_etat(d, prives_prochain=0)
                passage()
                commune.noter_etat(d, prives_prochain=0)
                assert not a_passer(d, {}) and not any(f.get("parti") for f in base().values())
                assert chef.equipe("maison", True)
                # vieille marque sans réponse : pas un échange par minute ; erreur imprévue : l'heure suivante est notée quand même
                regler(prives_partir=True)
                ecrire([fait(292, parti="2020-01-01", reessayer=False)])
                passage()
                assert suite() == 1800
                V.Client.envoyer = lambda *a, **k: 1 / 0
                try:
                    passage()
                except ZeroDivisionError:
                    pass
                finally:
                    V.Client.envoyer = vrai_envoi
                assert suite() == 600
            finally:
                commune.invitation, commune.origine_ok = vrais
                regler(prives_partir=True)
            # un champ trop long ne bloque pas les autres ; « Garder chez moi » vide le serveur ; une machine de la maison n'est jamais retirée pour inactivité
            assert {"id": 100, **CHAMPS} == K.PRIVES_CHAMPS and EN_ROUTE <= K.PRIVES_MAX
            assert chef.equipe("maison", True)
            ecrire([fait(300, sujet="x" * 301), fait(301, source={"url": "https://github.com/" + "a" * 2000}), fait(302)])
            assert echanger(pc["maison"], d) == (0, 1) and base()["f302"].get("parti") and not base()["f300"].get("parti")
            vrais = commune.lire_etat, commune.invitation, commune.origine_ok
            commune.lire_etat, commune.invitation, commune.origine_ok = lambda x: {"equipe": True}, lambda x: {"adresse": pc["maison"].adresse, "cle": cles["maison"]}, lambda *a: True
            try:
                assert retirer_du_serveur(d) and chef.db.execute("SELECT COUNT(*) FROM prives").fetchone()[0] == 0
            finally:
                commune.lire_etat, commune.invitation, commune.origine_ok = vrais
            nom = chef.qui(membre.cle)
            with chef.ecrire() as db:
                db.execute("UPDATE inscrits SET travail_depuis=1 WHERE nom=?", (nom,))
            assert chef.equipe(nom, True) and chef.qui(membre.cle) == nom and chef.equipe(nom, False) and chef.qui(membre.cle) is None
            # plusieurs faits à la fois avec une seule clé : jamais deux fois le même, chacun une seule réponse
            assert chef.equipe("aide", True)
            regler(prives_partir=True)
            ecrire([fait(200 + i) for i in range(12)])
            assert echanger(pc["maison"], d) == (0, 12)
            cherches, tenus, ensemble, barriere = [], set(), [], threading.Barrier(4, timeout=20)

            def lent(s, f, **k):
                cherches.append(f["id"])
                barriere.wait()
                ensemble.append(len(tenus))
                return {"approfondi": "x"}
            qwen_verif.pousser_un = lent
            try:
                with ThreadPoolExecutor(4) as ex:
                    assert list(ex.map(lambda _: faire_un(pc["aide"], "", tenus), range(12))) == ["recu"] * 12
            finally:
                qwen_verif.pousser_un = vrai
            # même chose pour la base commune : une machine du propriétaire en tient plusieurs, toute autre clé un seul même si elle ment sur « tenus »
            chef.importer([{"theme": "ia", "sujet": "Port", "texte": f"Le port commun numéro {i} est ouvert.", "type": "astuce", "source": src} for i in range(12)])
            assert pc["aide"].envoyer("/etat")["ensemble"] is True and pc["autre"].envoyer("/etat")["ensemble"] is False
            pris, ici, plus, tenus2 = [], [0], [0], set()

            def cherche(serveur, f, *a):
                with verrou2:
                    pris.append(f["texte"])
                    ici[0] += 1
                    plus[0] = max(plus[0], ici[0])
                time.sleep(.1)
                with verrou2:
                    ici[0] -= 1
                return {"code": "introuvable", "preuves": [], "preuves_contre": [], "conflit": False}
            verrou2 = threading.Lock()
            un, deux = (pc["autre"].envoyer("/tache", tenus=t)["tache"] for t in ([], [1, 2]))
            assert un["id"] == deux["id"]
            assert pc["autre"].envoyer("/tache", tenus=[un["id"]])["tache"]["id"] == un["id"] and pc["autre"].envoyer("/rendre", id=un["id"], jeton=un["jeton"], panne="")
            with patch.object(V, "verifier", cherche), ThreadPoolExecutor(4) as ex:
                finis = list(ex.map(lambda _: V.faire_une(pc["aide"], "", "fort", tenus2), range(12)))
            assert finis == ["recu"] * 12 and len(set(pris)) == 12 and plus[0] == 4 and not tenus2, (finis, len(set(pris)), plus)
            assert len(set(cherches)) == len(cherches) == 12 and max(ensemble) == 4 and not tenus and faire_un(pc["aide"], "", tenus) == "rien"
            # temps passé : totaux remplacés et jamais ajoutés, rien hors de la liste fermée
            jour = time.strftime("%Y-%m-%d")
            for _ in range(2):
                assert pc["aide"].envoyer("/mesures", lignes=[[jour, "recherche web", 4, 2.5, 1]]) == {"ok": True}
            assert [tuple(x) for x in chef.db.execute("SELECT * FROM mesures")] == [(jour, "aide", "recherche web", 4, 2.5, 1)]
            for qui, l, code in [("aide", x, 400) for x in ("x", [[jour, "mon sujet", 1, 1, 0]], [["2020-01-01", "recherche web", 1, 1, 0]], [[jour, "recherche web", 1, float("nan"), 0]],
                                 [[jour, "recherche web", True, 1, 0]], [[jour, "recherche web", 1, 1, 2]], [[jour, "recherche web", 1, 1]], [[jour, "recherche web", 1, "1", 0]], [[[], "recherche web", 1, 1, 0]])]:
                try:
                    pc[qui].envoyer("/mesures", lignes=l)
                    raise AssertionError(l)
                except urllib.error.HTTPError as e:
                    assert e.code == code, (l, e.code)
            assert chef.db.execute("SELECT COUNT(*) FROM mesures").fetchone()[0] == 1
            assert pc["autre"].envoyer("/mesures", lignes=[[jour, "recherche web", 1, 9, 0]]) == {"ok": True}  # hors de l'équipe : reçu aussi, rangé sous sa clé
            assert chef.db.execute("SELECT n FROM mesures ORDER BY nom").fetchall()[0][0] == 4 and chef.db.execute("SELECT COUNT(*) FROM mesures").fetchone()[0] == 2
            # alertes : signatures seulement, résumées pour le propriétaire, jamais montrées aux autres
            pc_ = {"carte": "amd", "carte_go": 8, "memoire_go": 32, "ia": "qwen"}
            err = "erreur KeyError cycle/commune.py:512"
            for qui, v in (("aide", "0.9.81"), ("autre", "0.9.81"), ("autre", "0.9.81")):
                assert pc[qui].envoyer("/mesures", lignes=[[jour, "lecture de page", 40, 9, 10]], alertes=[[jour, v, err, 3], [jour, v, "vidéo site", 1]], pc=pc_) == {"ok": True}
            for x in ({"alertes": "x"}, {"alertes": [[jour, "0.9.81", "mon fait secret", 1]]}, {"alertes": [[jour, "x", err, 1]]}, {"alertes": [[jour, "0.9.81", "vidéo privee", 1]]}, {"alertes": [[jour, "0.9.81", "erreur MartinDupont cycle/commune.py:5", 1]]}, {"alertes": [[jour, "0.9.81", err, True]]}, {"alertes": [[jour, "0.9.81", err, 1]] * 101}, {"pc": {"nom": "secret"}}, {"pc": []}):
                try:
                    pc["autre"].envoyer("/mesures", lignes=[], **x)
                    raise AssertionError(x)
                except urllib.error.HTTPError as e:
                    assert e.code == 400, (x, e.code)
            chef.regarde = (0.0, [])
            dit = ["« lecture de page » échoue 25 % du temps (20 sur 80 en 3 jours)", err + " : 6 fois sur 2 PC, version 0.9.81", "vidéo site : 2 fois sur 2 PC, version 0.9.81"]
            assert pc["aide"].envoyer("/etat")["a_regarder"] == dit and "a_regarder" not in pc["autre"].envoyer("/etat"), chef.a_regarder()
            assert chef.a_regarder(vu=True) == dit and chef.a_regarder() == [] == chef.a_regarder(maintenant=time.time())
            chef.noter_mesures("autre", [], [[jour, "0.9.81", err, 5]])
            assert chef.a_regarder(maintenant=time.time()) == []  # même version : déjà vue
            chef.noter_mesures("autre", [], [[jour, "0.9.82", err, 1]])
            assert chef.a_regarder(maintenant=time.time()) == [err + " : 1 fois sur 1 PC, version 0.9.82"]  # pas vraiment corrigée
            chef.version_publiee("0.9.82")
            chef.noter_mesures("autre", [], [[jour, "9999.0.0", err, 5]])
            chef.a_regarder(vu=True)
            chef.version_publiee("0.9.83")
            chef.noter_mesures("autre", [], [[jour, "0.9.83", err, 2]])
            assert chef.a_regarder(maintenant=time.time()) == [err + " : 2 fois sur 1 PC, version 0.9.83"]  # une version inventée ne cache rien
            chef.expirer(maintenant=time.time() + 32 * 86400)
            assert [chef.db.execute(f"SELECT COUNT(*) FROM {x}").fetchone()[0] for x in ("mesures", "alertes", "pcs")] == [0, 0, 0]  # gardé 30 jours
            for mauvais in ("x", ["1"], [True], [-1], [2**70], list(range(1, 17))):
                try:
                    pc["aide"].envoyer("/prives", action="prendre", tenus=mauvais)
                    raise AssertionError(mauvais)
                except urllib.error.HTTPError as e:
                    assert e.code == 400, (mauvais, e.code)
            assert chef.equipe("maison", False) and chef.db.execute("SELECT COUNT(*) FROM prives").fetchone()[0] == 0
            commune.visibilite_lien = lien
        finally:
            srv.shutdown()
            srv.server_close()
            chef.db.close()
    print("test ok")


if __name__ == "__main__":
    test() if sys.argv[1:] == ["test"] else print(__doc__)
