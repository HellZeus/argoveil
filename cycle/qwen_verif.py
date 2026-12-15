"""Étape « verif » : Qwen (local, gratuit) vérifie les faits candidats, puis les range dans la base.

Règles :
  - avis ou pub : jamais « Vérifié » ;
  - fait tiré d'une page (source.doc) : sa citation a déjà été retrouvée mot pour mot dans la page ;
  - fait tiré d'une vidéo : recherche web écrite, Qwen lit jusqu'à 3 pages et dit confirme / contredit / absent avec
    une citation ; le verdict n'est gardé que si la citation est vraiment dans la page ;
  - « Vérifié » = une source officielle, ou deux sources reconnues de sites différents ; une seule autre source = « Probable » ;
  - « Montré en vidéo » : étapes visibles à l'écran, à essayer, pas de preuve web ;
  - fait vide ou déjà dans la base mot pour mot : mis à part (lots\\ecartes_<lot>.jsonl) ;
  - fait hors des buts de l'utilisateur : pas vérifié, mis à part (lots\\hors_but_<lot>.jsonl).

Un lot = des fichiers candidats choisis (environ FAITS_PAR_LOT faits), figés dans lots\\lot_en_cours\\plan.json.
Chaque unité finie (un fait, la fin d'un fichier) est ajoutée tout de suite à unites.jsonl. Après un arrêt, le lot
reprend au premier fait pas encore dans ce journal. Le rangement final est rejouable sans doublon.
"""
import json
import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C  # noqa: E402
import qwen_doc  # noqa: E402
import qwen_tri  # noqa: E402

FAITS_PAR_LOT = 40
FENETRE_VIDEO = 4000  # extrait court de l'analyse de la vidéo
RANG = {"officielle": 0, "reconnue": 1, "autre": 2}
FENETRE = 6000  # caractères de page donnés à Qwen (le passage qui parle le plus du fait)
CONSIGNE = """Tu vérifies UN fait pour une base de connaissances. On te donne le fait, puis un extrait d'une page web.
1. Découpe le fait en éléments : chaque nom (commande, plugin, réglage, outil, menu), chaque chiffre, version ou
   unité, chaque condition (plateforme, version, « seulement si »), et l'affirmation principale.
2. Pour chaque élément, dis s'il est écrit dans l'extrait avec la MÊME valeur et pour la MÊME chose
   (attention aux homonymes : un mot identique qui désigne autre chose ne compte pas).
3. Verdict :
   "confirme" seulement si TOUS les éléments sont dans l'extrait ;
   "partiel" si l'idée y est mais qu'au moins un élément manque, est plus vague ou est ajouté par le fait ;
   "contredit" si l'extrait donne CLAIREMENT une autre valeur pour la même chose ;
   "absent" si l'extrait n'en parle pas ou parle d'autre chose.
"citation" = UNE phrase de l'extrait recopiée MOT POUR MOT (au moins 20 caractères) ; "" si "absent". N'invente rien.
Réponds en JSON seulement :
{"elements": [{"element": "...", "present": true}], "verdict": "confirme|partiel|contredit|absent", "citation": "...", "raison": "courte, en français"}"""
DANS_VIDEO_CONSIGNE = """On te donne un fait et un extrait de l'analyse de la vidéo d'où il vient (transcription, images, texte à l'écran, description écrite par l'auteur).
Dis si la vidéo DIT ou MONTRE bien ce fait : "dit" ; si le fait DÉFORME la vidéo (elle dit autre chose,
un autre chiffre, un autre nom) : "deforme" ; si l'extrait n'en parle pas du tout : "absent".
"citation" = UNE phrase de l'extrait recopiée MOT POUR MOT (au moins 20 caractères) ; "" si "absent". N'invente rien.
Réponds en JSON seulement : {"verdict": "dit|deforme|absent", "citation": "...", "raison": "courte, en français"}"""
BUT_CONSIGNE = """On te donne le but de l'utilisateur et une notion (ou un fait) relevé dans une vidéo.
Réponds en JSON {"utile": true|false}.
false seulement s'il est CLAIREMENT hors du but : autre jeu ou autre logiciel, chose que le but écarte,
publicité d'un hébergeur, simple description de ce qu'on voit à l'écran.
Tout ce qui peut aider (plugin, réglage, mécanique, astuce, outil, chiffre de performance) -> true.
En cas de doute -> true."""
A_VERIFIER_CONSIGNE = """On te donne un fait relevé dans une vidéo de tutoriel. Dis s'il faut le VÉRIFIER sur le web.
Réponds en JSON {"verifier": true|false}.
false (pas besoin : la vidéo le montre, on peut l'essayer en une minute) : étapes de construction (blocs,
formes, dimensions d'une construction), idées de décor, couleurs, ce qu'on voit à l'écran, gestes dans un logiciel.
true (une erreur casserait quelque chose ou coûterait) : commande, réglage ou fichier de configuration, nom d'un
plugin ou d'un outil (existe-t-il, gratuit ou payant), compatibilité (version, mods), chiffre de
performance, prix, abonnement, quota, fonction d'une IA.
En cas de doute -> true."""


# fait vide (« Commande pour X » sans la commande) : écarté seulement si les deux consignes disent « vide »
_VIDE = """On te donne un fait (sujet + texte) pour une base de connaissances. Dis s'il est VIDE.
VIDE = il annonce une information sans la donner, ou décrit une scène sans rien apprendre :
- « Commande pour retirer les modificateurs » (quelle commande ?) ; « Valeur par défaut du contexte » (combien ?) ;
  « Qualité de A comparée à B » (quel résultat ?) ; « Le joueur frappe un monstre avec une épée ».
PAS VIDE = une personne peut s'en servir ou apprend quelque chose de précis :
- la commande, la valeur, le chemin ou la touche est écrit (même sans phrase : « Commande : rtk gain », « port = 25565 ») ;
- il dit à quoi sert un outil, un réglage ou une méthode NOMMÉ dans le sujet ou le texte ;
- %s
En cas de doute : pas vide.
Réponds en JSON seulement : {"vide": true|false}"""
CONSIGNES_VIDE = (_VIDE % """il affirme une règle, une condition, une limite, une cause ou une façon de faire, même très courte :
  « X est nécessaire pour Y », « X se produit quand Y », « X est dans le fichier Y », « vérifier X avant Y »,
  « les critères de X sont A, B et C ».""", _VIDE % "il donne une règle, une condition, une limite ou une façon de faire.")


def vide(serveur, f):
    try:
        return all(json.loads(qwen_tri.brut(serveur, f"Sujet : {f.get('sujet', '')}\nTexte : {f.get('texte', '')}", c)).get("vide") is True
                   for c in CONSIGNES_VIDE)
    except (OSError, ValueError, AttributeError):  # panne : on garde le fait
        return False


def mot_pour_mot(f):
    return qwen_doc.norm(str(f.get("sujet", ""))), qwen_doc.norm(str(f.get("texte", "")))


def theme_propre(t):
    t = str(t or "").split("|")[0].strip().lower()
    return t if re.fullmatch(r"[a-z0-9-]+", t) else "divers"


def passage(texte, fait, fenetre=FENETRE):
    """Le morceau de page où les mots du fait reviennent le plus."""
    mots = {m for m in re.findall(r"[a-z0-9/._-]{4,}", (fait.get("sujet", "") + " " + fait.get("texte", "")).lower())}
    if len(texte) <= fenetre:
        return texte
    morceaux = [texte[i:i + fenetre] for i in range(0, len(texte), fenetre // 2)]
    return max(morceaux, key=lambda m: sum(m.lower().count(x) for x in mots))


def juger(reponse, extrait, fait=""):
    """(statut, citation, raison) à partir de la réponse JSON de Qwen ; la citation doit être dans l'extrait.
    « confirme » refusé si Qwen marque un élément absent, ou si un chiffre du fait manque dans la page."""
    try:
        d = json.loads(reponse)
    except ValueError:
        return "non_verifie", "", "réponse de Qwen illisible"
    verdict, citation = str(d.get("verdict", "")), str(d.get("citation") or "")
    if verdict == "confirme" and qwen_doc.citation_ok(citation, extrait):
        manquants = [str(e.get("element")) for e in d.get("elements") or [] if isinstance(e, dict) and e.get("present") is False]
        absents = sorted(qwen_tri.chiffres(fait) - qwen_tri.chiffres(extrait))
        if manquants or absents:
            return "non_verifie", "", f"Partiel : élément absent de la page : {(manquants + absents)[:3]}"[:200]
        return "verifie", citation, str(d.get("raison", ""))[:200]
    # Qwen dit parfois « contredit » à tort -> jamais « faux » d'office ;
    # une contradiction ne devient « conflit » que face à une source fiable (voir conclure)
    if verdict == "contredit" and qwen_doc.citation_ok(citation, extrait):
        return "contredit", citation, str(d.get("raison", ""))[:180]
    return "non_verifie", "", str(d.get("raison", ""))[:200]


def dans_la_video(serveur, f, video):
    """La vidéo dit-elle vraiment ce fait ? Renvoie (statut, note) pour l'écarter sans recherche web, ou None
    (présent, analyse introuvable, réponse illisible : on continue). « non_verifie » dans les deux cas : jamais « faux » d'office."""
    p = C.analyses() / f"{video}.md"
    if not p.is_file():
        return None
    extrait = passage(p.read_text(encoding="utf-8", errors="replace"), f, FENETRE_VIDEO)
    try:
        d = json.loads(qwen_tri.brut(serveur, f"Fait : {f.get('texte', '')}\n\nExtrait de l'analyse de la vidéo :\n{extrait}",
                                     DANS_VIDEO_CONSIGNE))
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict):
        return None
    verdict, raison = str(d.get("verdict", "")), str(d.get("raison", ""))[:150]
    if verdict == "absent":
        return "non_verifie", f"Absent de la vidéo : écarté sans recherche web. {raison}"
    if verdict == "deforme" and qwen_doc.citation_ok(d.get("citation"), extrait):
        return "non_verifie", f"Le fait déforme la vidéo : écarté sans recherche web. {raison} Vidéo : « {str(d['citation'])[:200]} »"
    return None


def a_verifier(serveur, f):
    """Les tutos montrés en vidéo (construction, décor) ne se vérifient pas sur le web."""
    try:
        return json.loads(qwen_tri.brut(serveur, f"Fait : {f.get('texte', '')} (sujet : {f.get('sujet', '')})",
                                        A_VERIFIER_CONSIGNE)).get("verifier") is not False
    except (OSError, ValueError, AttributeError):
        return True  # dans le doute, on vérifie


def utile(serveur, notion, pourquoi, but):
    """Une notion ou un fait n'est gardé que si Qwen le juge utile au but."""
    try:
        return json.loads(qwen_tri.brut(serveur, f"But : {but}\nNotion : {notion} ({pourquoi})", BUT_CONSIGNE)).get("utile") is True
    except (OSError, ValueError, AttributeError):
        return False


def montre(sortie, url_video):
    sortie.update(statut="montre", preuve=url_video or "",
                  note="Montré en vidéo : à essayer, pas de preuve web nécessaire (tri par Qwen).")
    return sortie


def conclure(sortie, confs, raisons=(), contres=()):
    """confs : [(url, niveau, note)]. Vérifié = 1 officielle ou 2 reconnues de sites différents ; 1 autre = Probable.
    Si une source fiable confirme et qu'une source de niveau égal ou supérieur contredit (contres) -> « conflit », deux liens."""
    off = [c for c in confs if c[1] == "officielle"]
    rec = {C.site(c[0]): c for c in confs if c[1] == "reconnue"}
    fiables = off + list(rec.values())
    if fiables:
        pour = min(fiables, key=lambda c: RANG[c[1]])
        contre = next((c for c in contres if RANG[c[1]] <= RANG[pour[1]]), None)
        if contre:
            sortie.update(statut="conflit", preuve=pour[0], note=(f"En conflit. Confirme [{pour[1]}] {pour[0]} : {pour[2]} ; "
                                                                  f"contredit [{contre[1]}] {contre[0]} : {contre[2]}")[:600])
            return sortie
    if off or len(rec) >= 2:
        garde = off[:1] or list(rec.values())[:2]
        sortie.update(statut="verifie", preuve=garde[0][0], note=" ; ".join(f"[{c[1]}] {c[0]} : {c[2]}" for c in garde)[:600])
    elif confs:
        sortie.update(statut="probable", preuve=confs[0][0],
                      note=("Une seule source, pas officielle : " + " ; ".join(f"[{c[1]}] {c[0]} : {c[2]}" for c in confs))[:600])
    else:
        sortie.update(statut="non_verifie", preuve="", note=("Aucune page ne le confirme. " + " ; ".join(raisons))[:400])
    return sortie


def chercher_preuves(serveur, sortie, f, confs, maxi_pages=3):
    """Recherche web écrite ; pages officielles lues d'abord ; arrêt dès que « Vérifié » est acquis."""
    requete = f"{sortie['sujet']} {sortie['texte'][:200]}"
    try:
        pages = [r["url"] for r in C.recherche_web(requete, maxi=5, exclure=qwen_doc.VIDEO_SITES) if r.get("url", "").startswith("http")]
    except (OSError, ValueError, KeyError, IndexError) as e:
        sortie["note"] = f"Recherche web impossible : {e}"
        return sortie
    raisons, contres, vus = [], [], {C.site(c[0]) for c in confs}
    pages = sorted((u for u in pages if C.site(u) not in vus), key=lambda u: RANG[C.niveau(u)])[:maxi_pages]
    for i, url in enumerate(pages):
        try:
            extrait = passage(qwen_doc.telecharger(url), f)
        except (OSError, ValueError) as e:
            raisons.append(f"{url} illisible ({type(e).__name__})")
            continue
        statut, citation, raison = juger(qwen_tri.brut(serveur, f"Fait : {sortie['texte']}\n\nExtrait de {url} :\n{extrait}", CONSIGNE), extrait, sortie["texte"])
        if statut == "verifie":
            confs.append((url, C.niveau(url), f"Qwen : {raison} Citation : « {citation[:300]} »"))
            # on s'arrête dès « Vérifié », sauf si la page suivante est de niveau égal ou supérieur (elle pourrait contredire)
            if conclure(dict(sortie), confs)["statut"] == "verifie" and (
                    i + 1 == len(pages) or RANG[C.niveau(pages[i + 1])] > min(RANG[c[1]] for c in confs)):
                break
            continue
        if statut == "contredit":  # « conflit » seulement si une source fiable confirme (voir conclure)
            contres.append((url, C.niveau(url), f"{raison} Citation : « {citation[:200]} »"))
            raisons.append(f"{url} : Qwen pense que la page contredit : {raison} Citation : « {citation[:200]} »")
            continue
        raisons.append(f"{url} : {raison or 'rien sur ce fait'}")
    return conclure(sortie, confs, raisons, contres)


def verifier_fait(serveur, f, video, url_video):
    sortie = {"theme": theme_propre(f.get("theme")), "sujet": str(f.get("sujet", ""))[:120],
              "texte": str(f.get("texte", "")), "type": f.get("type") if f.get("type") in C.TYPES else "avis",
              "source": {"video": video, "url": url_video, "minutage": str(f.get("minutage", ""))},
              "statut": "non_verifie", "preuve": "", "note": ""}
    if sortie["type"] in ("avis", "pub"):
        sortie["note"] = "Avis ou pub : jamais vérifié."
        return sortie
    doc = (f.get("source") or {}).get("doc", "")
    confs = []
    if doc.startswith("http"):
        sortie["source"]["url"] = doc
        if f.get("citation"):  # déjà retrouvée dans la page par qwen_doc ; retirée si un chiffre du fait n'y est pas
            confs.append((doc, C.niveau(doc), f"Citation de la page : « {f['citation'][:300]} »"))
            if confs[0][1] == "officielle":
                return conclure(sortie, confs)
    elif serveur:
        ecart = dans_la_video(serveur, f, video)  # absent ou déformé : pas de recherche web
        if ecart:
            sortie.update(statut=ecart[0], note=ecart[1])
            return sortie
        if not a_verifier(serveur, f):
            return montre(sortie, url_video)
    return chercher_preuves(serveur, sortie, f, confs)


# ---------- le lot : choix, reprise, rangement ----------
def dossier_lots():
    return C.base() / "lots"


def candidats_en_attente():
    d = C.base() / "candidats"
    return sorted(d.glob("*.json"), key=lambda p: (p.stat().st_mtime, p.name)) if d.exists() else []


def nb_faits(p):
    return len(json.loads(Path(p).read_text(encoding="utf-8")).get("faits", []))


def choisir():
    choix, total = [], 0
    for p in candidats_en_attente():
        n = nb_faits(p)
        if choix and total + n > FAITS_PAR_LOT:
            break
        choix.append(p)
        total += n
    return choix, total


def fait_fini(u):
    return "fait" in u or "hors_but" in u or "ecarte" in u


def reste():
    """Faits encore à vérifier (candidats en attente, moins ceux déjà faits dans le lot en cours)."""
    lot = dossier_lots() / "lot_en_cours"
    faits = sum(max(1, nb_faits(p)) for p in candidats_en_attente())  # un fichier sans fait (notions seules) compte 1
    return max(0, faits - sum(fait_fini(u) for u in C.lire(lot / "unites.jsonl")))


def chemin_candidat(nom):
    """Le candidat est dans candidats\\ ; s'il a déjà été rangé avant un arrêt, il est dans candidats\\verifies\\."""
    p = C.base() / "candidats" / nom
    return p if p.exists() else C.base() / "candidats" / "verifies" / nom


def verifier_paquet(serveur):
    """Vérifie UN lot et le range dans la base. Renvoie le nombre de faits traités (0 = rien à faire)."""
    lot = dossier_lots() / "lot_en_cours"
    plan = lot / "plan.json"
    if not plan.exists():
        choix, total = choisir()
        if not total and not choix:
            C.Suivi("verif", 0).fin()
            return 0
        C.ecrire_atomique(plan, json.dumps({"nom": f"lot_{datetime.now():%Y%m%d_%H%M%S_%f}",
                                            "fichiers": [p.name for p in choix]}, ensure_ascii=False))
    noms = json.loads(plan.read_text(encoding="utf-8"))
    unites = C.lire(lot / "unites.jsonl")
    faits_lot = sum(nb_faits(chemin_candidat(n)) for n in noms["fichiers"])
    suivi = C.Suivi("verif", faits_lot, fait=sum(fait_fini(u) for u in unites))
    deja = {u["cle"] for u in unites}
    nb_manques = sum(len(u.get("manques", [])) for u in unites)

    connus = {mot_pour_mot(f): f.get("id", "?") for f in C.lire(C.base() / "faits.jsonl")}
    connus.update({mot_pour_mot(u["fait"]): "même lot" for u in unites if "fait" in u})

    def noter(u):
        C.ajouter_ligne(lot / "unites.jsonl", json.dumps(u, ensure_ascii=False))  # écrit tout de suite
        deja.add(u["cle"])

    for nom in noms["fichiers"]:
        stem = Path(nom).stem
        d = json.loads(chemin_candidat(nom).read_text(encoding="utf-8"))
        video, url = d.get("video", stem), d.get("url", "")
        for i, f in enumerate(d.get("faits", [])):
            cle = f"{stem}#{i}"
            if cle in deja:
                continue
            suivi.en_cours(f"{stem} : {str(f.get('sujet', ''))[:80]}")
            but_f = C.but_du_theme(theme_propre(f.get("theme")))
            if not but_f or not utile(serveur, f.get("texte", ""), f.get("sujet", ""), but_f):
                noter({"cle": cle, "hors_but": {**f, "video": video}})
                suivi.fait(f"[hors_but]  {str(f.get('texte', ''))[:90]}")
                continue
            pareil = connus.get(mot_pour_mot(f))
            raison = f"doublon de {pareil}" if pareil else "vide" if f.get("type") not in ("avis", "pub") and vide(serveur, f) else ""
            if raison:  # gardé à part, rien n'est effacé
                noter({"cle": cle, "ecarte": {**f, "video": video, "raison": raison}})
                suivi.fait(f"[{raison}]  {str(f.get('texte', ''))[:90]}")
                continue
            sortie = verifier_fait(serveur, f, video, url)
            connus[mot_pour_mot(f)] = "même lot"
            noter({"cle": cle, "fait": sortie})
            suivi.fait(f"[{sortie['statut']}]  {sortie['texte'][:90]}")
        cle = f"{stem}#fin"
        if cle in deja:
            continue
        themes = [theme_propre(f.get("theme")) for f in d.get("faits", [])]
        theme = max(set(themes), key=themes.count) if themes else "divers"
        but = C.but_du_theme(theme)
        manques = []
        for n in d.get("notions", []):
            if but and nb_manques + len(manques) < 5 and utile(serveur, n["notion"], n.get("pourquoi", ""), but):
                manques.append(f"{theme} | {n['notion']} | {str(n.get('pourquoi', 'notion citée sans explication'))[:100]} | {video}")
        noter({"cle": cle, "manques": manques, "sans_fait": video if not d.get("faits") else ""})
        nb_manques += len(manques)
    total = importer(lot, noms)
    suivi.fin()
    return total


def importer(lot, noms):
    """Range le lot dans la base. Rejouable après un arrêt : chaque étape ne fait rien si elle est déjà faite."""
    unites = C.lire(lot / "unites.jsonl")
    faits, hors_but, ecartes, sans_fait, manques = [], [], [], [], []
    for u in unites:
        if "fait" in u:
            faits.append(u["fait"])
        elif "hors_but" in u:
            hors_but.append(u["hors_but"])
        elif "ecarte" in u:
            ecartes.append(u["ecarte"])
        else:
            manques += u.get("manques", [])
            if u.get("sans_fait"):
                sans_fait.append(u["sans_fait"])
    for f in faits:
        if f.get("type") not in C.TYPES:
            f["type"] = "avis"
        try:
            C.valider(f)
        except ValueError:  # preuve ou type refusés : le fait reste en base, mais non vérifié
            f.update(statut="non_verifie", preuve="", note=(f.get("note", "") + " (refusé par le contrôle)").strip())
    nom = noms["nom"]
    C.ecrire_jsonl(dossier_lots() / f"hors_but_{nom}.jsonl", hors_but)
    C.ecrire_jsonl(dossier_lots() / f"ecartes_{nom}.jsonl", ecartes)
    C.ajouter(faits, nom, sans_fait)
    for ligne in manques[:5]:
        morceaux = [m.strip() for m in ligne.split("|")]
        if len(morceaux) == 4 and all(morceaux[:3]):
            C.manque(*morceaux)
    C.generer()
    rangement = C.base() / "candidats" / "verifies"
    rangement.mkdir(exist_ok=True)
    for n in noms["fichiers"]:
        p = C.base() / "candidats" / n
        if p.is_file():
            os.replace(p, rangement / n)
    bilan = {s: sum(f["statut"] == s for f in faits) for s in ("verifie", "probable", "montre", "conflit", "faux", "non_verifie")}
    C.ecrire_atomique(lot / "bilan.md", f"Vérifié par Qwen le {datetime.now():%d/%m %H:%M} : {len(faits)} faits, {bilan}\n")
    cible = dossier_lots() / nom
    if cible.exists():
        shutil.rmtree(cible)
    os.replace(lot, cible)  # lot_en_cours disparaît : le prochain passage prépare un nouveau lot
    return len(faits) + len(hors_but) + len(ecartes)
