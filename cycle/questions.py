"""Étape « questions » : une question de la personne -> une vidéo courte -> bilan des manques -> une autre vidéo, jusqu'à la réponse.
Les questions arrivent de la fenêtre dans CYCLE_DONNEES\\questions_a_ajouter\\*.json ; elles vivent dans base\\questions.jsonl, la réponse
et ses preuves dans base\\questions\\<id>.md. Un passage choisit UNE vidéo ; l'analyse, le tri et la vérification suivent, puis on juge.
Les projets GitHub vus dans la vidéo sont confirmés et expliqués (texte seulement, rien n'est lancé).
Arrêt à tout moment : questions.jsonl est remplacé d'un coup, et une vidéo choisie mais pas mise en file y est remise."""
import json, re, shutil, sqlite3, subprocess, sys, time, urllib.parse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import connaissances as C, liens, lire_skill, qwen_tri as Q, recherche, sens

MAXI_VIDEOS, ABANDON = 10, 4  # vidéos par question (garde contre une panne) ; vidéos sans réponse avant d'abandonner une partie
# 4 minutes au plus pour ces chaînes officielles, 90 s pour les autres. Par identifiant de chaîne : un nom se copie. Lus sur YouTube le 16/12/2026.
OFFICIELLES = {"UCrDwWp7EBBv4NwvScIpBDOA": "Anthropic", "UCV03SRZXJEz-hchIAogeJOg": "Claude", "UCXZCJLdBC09xxGZ6gcdrc6A": "OpenAI", "UCs5Y5_7XK8HLDX0SLNwkd3w": "Visual Studio Code", "UC7c3Kb6jYCRj4JOHHZTxKsQ": "GitHub"}
ATTENTE = 1800  # secondes avant un nouvel essai quand internet manque


def fichier(): return C.base() / "questions.jsonl"
def syntheses(): return C.base() / "questions"
def fichier_liens(): return C.base() / "liens.jsonl"


CITABLES = {"verifie": "vérifié", "montre": "montré en vidéo, à essayer"}
CONSIGNE = """Tu vérifies si des faits de notre base répondent à une question. N'utilise que ces faits, jamais tes connaissances.
« repondu » vaut true seulement si un fait donne l'information demandée elle-même (la commande, le réglage, l'explication), pas s'il parle juste du même sujet.
Réponds en JSON : {"repondu": true ou false, "faits": ["F01234"], "reponse": "réponse courte en français tirée des faits, sinon vide", "manque": "ce qui manque, en une phrase, sinon vide", "recherches": ["4 recherches différentes de 3 à 6 mots, 3 en anglais et 1 en français, pour trouver une vidéo qui donne ce qui manque ; elles partent sur internet : jamais un nom de personne, de client ou d'entreprise privée, ni une adresse, un mot de passe, un chemin de fichier ou un identifiant"]}"""
MOTS = """On cherche une vidéo pour répondre à une question. Donne 4 recherches différentes de 3 à 6 mots, 3 en anglais et 1 en français. Elles partent sur internet : jamais un nom de personne, de client ou d'entreprise privée, ni une adresse, un mot de passe, un chemin de fichier ou un identifiant.
Réponds en JSON : {"recherches": ["..."]}"""
CRITIQUE = """Tu contrôles une réponse avant de la montrer à quelqu'un. Lis la question, la réponse et les faits cités.
« exacte » vaut true seulement si la personne peut agir ou comprendre avec cette seule réponse, pour son cas complet, et si chaque morceau vient des faits. Cas voisin, cas partiel, commande pour autre chose : false. La question demande « quels » ou « quel » : sans au moins un nom précis, false.
Réponds en JSON : {"defaut": "ce qui ne va pas, sinon vide", "exacte": true ou false}"""
CHOIX = """On cherche UNE vidéo courte pour répondre à une question. D'après les titres et les chaînes, quel numéro a le plus de chances d'expliquer vraiment la réponse ?
Écarte les pubs, les promesses vagues et les sujets voisins. Aucun ne convient : 0. Réponds en JSON : {"numero": 3}"""


def ranger_demandes():
    """Questions ajoutées ou arrêtées dans la fenêtre. Un seul programme écrit questions.jsonl : celui-ci."""
    qs = C.lire(fichier())
    for p in sorted((C.donnees() / "questions_a_ajouter").glob("*.json")):
        try: d = json.loads(p.read_text(encoding="utf-8"))
        except ValueError: d = {}
        for x in qs:
            if x["id"] == d.get("arreter") and x["etat"] == "ouverte": x["etat"] = "arrêtée"
        texte, theme = " ".join(str(d.get("question") or "").split())[:300], str(d.get("theme") or "")
        if texte and C.but_du_theme(theme) and not any(x["question"] == texte and x["etat"] == "ouverte" for x in qs):  # sans but, ses faits ne seraient pas vérifiés
            qs.append(dict(id=f"Q{len(qs) + 1:03d}", question=texte, theme=theme, etat="ouverte", prochaine=None, videos=[], notes=[], date=time.strftime("%Y-%m-%d"),
                           parties=[dict(texte=texte, etat="sans_reponse", faits=[], reponse="", manque="", recherches=[], mots=[], tours=0)]))
        C.ecrire_jsonl(fichier(), qs); p.unlink()  # écrit avant d'être retiré : un arrêt entre les deux ne perd rien
    return qs


def ouverte(qs): return next((q for q in qs if q["etat"] == "ouverte"), None)
def dans(nom, i): return (recherche.dossier_file(nom) / f"{i}.txt").is_file()


def video_attendue():
    """La vidéo à analyser tout de suite pour la question en cours, ou ""."""
    q = ouverte(C.lire(fichier())); a = q and q["prochaine"]
    return a["id"] if a and dans("a_faire", a["id"]) else ""


def reste():
    """1 s'il faut juger la question en cours ou lui choisir une vidéo."""
    if any((C.donnees() / "questions_a_ajouter").glob("*.json")): return 1
    q = ouverte(C.lire(fichier()))
    return int(bool(q) and not video_attendue() and time.time() - q.get("essai", 0) > ATTENTE)


class Moteurs:
    """Qwen, et le modèle de sens s'il est installé."""
    def trouver(self, parties):
        F = [f for f in C.lire(C.base()/"faits.jsonl") if f["statut"] in CITABLES and f["type"] not in ("avis", "pub")]; T = [f"{f['sujet']}\n{f['texte']}" for f in F]
        if not F: return [[] for _ in parties]
        u = sens.serveur(); par_sens = [[] for _ in parties]
        if u:
            try:
                M = sens.vecteurs_faits(u, F)
                par_sens = [sorted(range(len(F)), key=lambda i: -sens.proche(v, M[i]))[:50] for v in sens.empreintes(u, [sens.CONSIGNE + x for x in parties])]
            except (OSError, ValueError, KeyError, sqlite3.Error): pass  # modèle de sens en panne : les mots suffisent
        db = sqlite3.connect(":memory:"); db.execute("create virtual table t using fts5(x, tokenize='unicode61 remove_diacritics 2')"); db.executemany("insert into t(rowid,x) values(?,?)", enumerate(T, 1)); res = []
        for x, L1 in zip(parties, par_sens):  # par le sens et par les mots, rangs fusionnés
            m = [w for w in re.findall(r"\w{4,}", x.lower()) if w not in ("dans", "quel", "quelle", "comment", "pour", "avec", "claude", "code", "sont", "faire")]
            mots = [r[0]-1 for r in db.execute("select rowid from t where t match ? order by bm25(t) limit 50", (" OR ".join(f'"{w}"' for w in m),))] if m else []
            s = {}
            for L in (L1, mots):
                for r, i in enumerate(L): s[int(i)] = s.get(int(i), 0) + 1/(60+r)
            res.append([F[i] for i in sorted(s, key=lambda i: -s[i])[:10]])
        return res
    def __enter__(self): self.p, self.u = Q.demarrer(); return self
    def __exit__(self, *_): self.p.kill(); self.p.wait()
    def demander(self, texte, consigne): return json.loads(Q.brut(self.u, texte, consigne))


def sans_prive(mots, question):
    """Filet en plus de la consigne : ni la question entière, ni adresse, chemin, lien ou long numéro ne part sur internet."""
    nette = lambda t: " ".join(re.findall(r"\w+", str(t).lower()))  # noqa: E731
    return nette(mots) != "" and nette(question) not in nette(mots) and not re.search(r"@|://|\\|\b[a-z]:/|\d{6,}|\d+\.\d+\.\d+\.\d+|(?:\d[ .-]?){8,}", str(mots), re.I)


def juger(m, p, faits):
    """Répondu seulement si Qwen répond avec un fait réellement montré, si rien n'est inventé, et si une deuxième lecture ne trouve pas de défaut."""
    ligne = lambda f: f"{f['id']} ({CITABLES[f['statut']]}) : {f['sujet']} : {f['texte']}"
    def lire(texte, consigne):
        try: r = m.demander(texte, consigne); return r if isinstance(r, dict) else {}
        except ValueError: return {}
    r = lire(f"QUESTION : {p['texte']}\n\nDéjà cherché (prends d'autres mots) : {'; '.join(p['recherches']) or 'rien'}\n\nFAITS :\n" + ("\n".join(map(ligne, faits)) or "aucun"), CONSIGNE)
    cites = [f for f in faits if isinstance(r.get("faits"), list) and f["id"] in r["faits"]]; rep = str(r.get("reponse") or ""); manque = str(r.get("manque") or "")
    # un chiffre ou une commande de la réponse doit exister dans les faits cités
    preuve = " ".join(f["texte"] + " " + f["sujet"] for f in cites)
    inventes = {c for c in re.findall(r"(?<!\w)/[a-z][\w-]{2,}", rep) if c not in preuve} | (Q.chiffres(re.sub(r"F\d{5}", "", rep)) - Q.chiffres(preuve))
    ok = r.get("repondu") is True and bool(cites) and bool(rep) and not inventes
    if ok:
        c = lire(f"QUESTION : {p['texte']}\n\nRÉPONSE : {rep}\n\nFAITS CITÉS :\n" + "\n".join(map(ligne, cites)), CRITIQUE); ok = c.get("exacte") is True; manque = str(c.get("defaut") or "")
    garder = lambda L: [str(x)[:100] for x in (L if isinstance(L, list) else []) if sans_prive(x, p["texte"])][:4]  # noqa: E731
    p["mots"] = [] if ok else garder(r.get("recherches")) or garder(lire(f"QUESTION : {p['texte']}\nMANQUE : {manque}", MOTS).get("recherches"))
    p.update(etat="repondue" if ok else "sans_reponse", faits=[f["id"] for f in cites] if ok else [], reponse=rep if ok else "", manque="" if ok else manque[:300]); return ok


def duree_ok(e): return 0 < (e.get("duration") or 0) <= (240 if e.get("channel_id") in OFFICIELLES else 90)


def candidates(mots, deja):
    """Vidéos de 90 s au plus (4 min pour une chaîne officielle), YouTube et TikTok : [(id, url, titre, chaîne, durée)]. OSError si le réseau manque."""
    L = {}
    for adresse in (f"ytsearch25:{mots} #shorts", f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(mots)}&sp=EgIYAQ%3D%3D"):  # la 2e : filtre « moins de 4 minutes »
        lignes = recherche._yt(["--flat-playlist", "--playlist-end", "25", "-J", adresse], 120)
        try: E = json.loads("\n".join(lignes)).get("entries") or []
        except ValueError: raise OSError("recherche YouTube sans réponse") from None
        for e in E:
            if re.fullmatch(r"[\w-]{11}", e.get("id") or "") and duree_ok(e): L[e["id"]] = (e["id"], f"https://www.youtube.com/watch?v={e['id']}", e.get("title") or "", e.get("channel") or "", int(e["duration"]))
    for e in C.recherche_web(f"TikTok short tutorial {mots}", site="tiktok.com", maxi=8, objectif=f"Courte vidéo récente sur : {mots}"):
        a = re.match(r"https?://(?:www\.)?tiktok\.com/(@[\w.]+)/video/(\d+)", e.get("url", ""))
        if not a: continue  # profil ou page de mots-clés
        url = f"https://www.tiktok.com/{a[1]}/video/{a[2]}"; i = recherche.ident(url)
        if i in deja: continue
        d = re.search(r"· (\d+):(\d\d)\b", e.get("snippet", "")); s = int(d[1])*60 + int(d[2]) if d else 0
        if not s:  # durée absente de l'extrait : lue à la source
            try: s = int(float((re.match(r"[\d.]+", "".join(recherche._yt(["--print", "%(duration)s", url], 60)[:1])) or ["0"])[0]))
            except subprocess.SubprocessError: continue  # vidéo effacée ou privée : la suivante
        if 0 < s <= recherche.DUREE_MAX: L[i] = (i, url, e.get("title") or "", a[1], s)
    return [x for x in L.values() if x[0] not in deja]


def chercher(m, q, p):
    """Une vidéo choisie par Qwen parmi les titres ; chaque formulation est essayée une fois. None si rien ne convient."""
    deja = recherche.pris() | {v for x in C.lire(fichier()) for v in x["videos"]}
    for mots in [x for x in p["mots"] if x not in p["recherches"] and sans_prive(x, p["texte"])]:
        L = candidates(mots, deja); p["recherches"].append(mots); vues_de = q.setdefault("chaines", [])
        L = sorted(L, key=lambda e: e[3] in vues_de)[:20]  # une autre chaîne d'abord : avis variés
        if not L: continue
        try: n = int(m.demander(f"QUESTION : {p['texte']}\nMANQUE : {p['manque']}\n\n" + "\n".join(f"{i}. {e[2][:200]} (chaîne {e[3]}, {e[4]} s)" for i, e in enumerate(L, 1)), CHOIX).get("numero") or 0)
        except (ValueError, TypeError, AttributeError): n = 0
        if 1 <= n <= len(L): vues_de.append(L[n-1][3]); return L[n-1][:3]


def projets(m, q, v):
    """Liens de la vidéo : confirmés, puis lus comme du texte et expliqués. Une panne de GitHub ne bloque pas la boucle."""
    md = C.analyses()/f"{v}.md"
    if not md.is_file() or any(x["video"] == v for x in C.lire(fichier_liens())): return
    try: L = liens.confirmer(md.read_text(encoding="utf-8"))
    except OSError as e: q["notes"].append(f"{v} : liens non contrôlés ({type(e).__name__})"); return
    for x in L:
        x.update(video=v, question=q["id"], lu_le=time.strftime("%Y-%m-%d"), fiches=[])
        if x["etat"] == "confirme":
            try: x["fiches"] = lire_projet(m, x["retenu"], md.read_text(encoding="utf-8"))
            except (OSError, ValueError, KeyError) as e: q["notes"].append(f"{x['retenu']} : lecture incomplète ({type(e).__name__} {str(e)[:80]})")
    with open(fichier_liens(), "a", encoding="utf-8") as f: f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in L))


def lire_projet(m, depot, texte=""):
    """Au plus 3 skills du dépôt ; sans SKILL.md, sa page de présentation seulement. Texte copié, jamais lancé."""
    d = C.base()/"projets_lus"/depot.replace("/", "__"); info = liens.api(f"repos/{depot}"); arbre = liens.api(f"repos/{depot}/git/trees/{info['default_branch']}?recursive=1").get("tree", []); sortie = []
    # seulement les skills proposés aux gens, pas les copies de travail du dépôt (.claude, .agents…)
    S = sorted({str(Path(x["path"]).parent.as_posix()) for x in arbre if x["path"].endswith("SKILL.md") and not re.search(r"(^|/)\.", x["path"])}, key=lambda c: (Path(c).name.lower() not in texte.lower(), c.count("/"), c))[:3]  # ceux que la vidéo nomme d'abord
    for c in S or ["README.md"]:
        but = d/(re.sub(r"[^\w-]", "_", c) if S else "presentation"); shutil.rmtree(but, ignore_errors=True)  # copie à nous, refaisable
        if S: lire_skill.prendre(depot, "." if c == "." else c, but)
        else:
            import base64
            but.mkdir(parents=True); r = liens.api(f"repos/{depot}/readme"); (but/"README.md").write_bytes(base64.b64decode(r.get("content", "")))
            (but/"ORIGINE.json").write_text(json.dumps(dict(depot=depot, commit=liens.api(f"repos/{depot}/commits/{info['default_branch']}").get("sha", ""), licence=(info.get("license") or {}).get("spdx_id"), lu_le=time.strftime("%Y-%m-%d"))), encoding="utf-8")
        s = lire_skill.lire(but)
        if not S: s.update(nom=depot, description=info.get("description") or "", pas_lu=["tout le code du projet : seule sa page de présentation a été lue"]); s["alertes"] = [a for a in s["alertes"] if a["regle"] != "pas de SKILL.md"]
        e = lire_skill.expliquer(None, s, lambda _, t, c: json.dumps(m.demander(t, c))); (syntheses()/"fiches").mkdir(parents=True, exist_ok=True)
        f = syntheses()/"fiches"/f"{depot.replace('/', '__')}__{but.name}.md"; f.write_text(lire_skill.fiche(s, e), encoding="utf-8"); sortie.append(dict(fichier=f"fiches/{f.name}", phrase=e["en_une_phrase"], alertes=sorted({a["constat"] for a in s["alertes"]})))
    return sortie


def synthese(q):
    F = {f["id"]: f for f in C.lire(C.base()/"faits.jsonl")}; noms = {"repondue": "Réponse trouvée", "sans_reponse": "Pas encore de réponse", "pas_trouve": "Pas trouvé"}
    t = [f"# {q['question']}", "", f"État : {q['etat']}. Vidéos analysées pour cette question : {len(q['videos'])}. Mis à jour le {time.strftime('%d/%m/%Y à %H:%M')}.", ""]
    for p in q["parties"]:
        t += [f"## {p['texte']}", f"**{noms[p['etat']]}.** {p['reponse'] or p['manque']}"]
        for i in p["faits"]:
            f = F.get(i, {}); t.append(f"- {i} ({CITABLES.get(f.get('statut'), '?')}) : {f.get('texte', '')} Preuve : {f.get('preuve') or f.get('source', {}).get('url', '')}")
        if p["etat"] == "pas_trouve": t.append("- Déjà cherché : " + "; ".join(p["recherches"]))
        t.append("")
    L = [x for x in C.lire(fichier_liens()) if x["question"] == q["id"]]
    if L:
        t.append("## Projets vus dans les vidéos")
        for x in L:
            if x["etat"] == "confirme":
                t.append(f"- **{x['retenu']}** : https://github.com/{x['retenu']} (licence {x['infos']['licence']}). Confirmé par : {', '.join(x['preuves'])}")
                t += [f"  - {f['phrase']} [Fiche]({f['fichier']}). À surveiller : {' '.join(f['alertes']) or 'rien trouvé par nos contrôles, ce qui ne prouve pas qu’il n’y a rien.'}" for f in x["fiches"]]
            else: t.append(f"- `{x['vu']}` : " + ("introuvable sur GitHub, sans doute mal lu." if x["etat"] == "introuvable" else "à relire avant de s'y fier. " + "; ".join(x["alertes"] or ["pas assez de preuves"])))
    if q["notes"]: t += ["", "## Notes"] + [f"- {n}" for n in q["notes"][-10:]]
    syntheses().mkdir(exist_ok=True); (syntheses()/f"{q['id']}.md").write_text("\n".join(t) + "\n", encoding="utf-8")


def passage(moteurs=Moteurs):
    """Juge la question en cours, puis lui choisit une vidéo si la réponse manque. Réseau en panne : nouvel essai plus tard, le tour ne compte pas."""
    q = ouverte(qs := ranger_demandes())
    if not q or not reste(): C.Suivi("questions", 0).fin(); return ""
    suivi = C.Suivi("questions", 1); suivi.en_cours(q["question"]); a, vid = q["prochaine"], None
    finie, ratee = bool(a) and dans("fini", a["id"]), bool(a) and dans("erreurs", a["id"])
    if a and not finie and not ratee: vid = (a["id"], a["url"])  # choisie juste avant un arrêt : remise en file
    else:
        ouvertes = [p for p in q["parties"] if p["etat"] == "sans_reponse"]
        try:
            with moteurs() as m:
                trouves = m.trouver([p["texte"] + " " + p["manque"] for p in ouvertes])
                if finie: projets(m, q, a["id"])
                for p, faits in zip(ouvertes, trouves):
                    ok = juger(m, p, faits)
                    if finie and a["partie"] == q["parties"].index(p) and not ok: p["tours"] += 1
                    if p["tours"] >= ABANDON: p["etat"] = "pas_trouve"
                for p in [p for p in q["parties"] if p["etat"] == "sans_reponse"]:
                    if len(q["videos"]) >= MAXI_VIDEOS: break
                    vid = chercher(m, q, p)
                    if vid: break
                    p["etat"] = "pas_trouve"; p["manque"] += " (aucune vidéo courte convenable trouvée)"
        except (OSError, subprocess.TimeoutExpired) as e:
            qs = C.lire(fichier()); ouverte(qs)["essai"] = time.time(); C.ecrire_jsonl(fichier(), qs)
            suivi.fait(f"nouvel essai dans 30 min ({type(e).__name__})"); suivi.fin(); return ""
        if vid: q["prochaine"] = dict(id=vid[0], url=vid[1], titre=vid[2], partie=q["parties"].index(p)); q["videos"].append(vid[0])
        else:
            q["prochaine"] = None
            if len(q["videos"]) >= MAXI_VIDEOS: q["etat"] = "en pause (10 vidéos, à relire)"
            elif all(p["etat"] != "sans_reponse" for p in q["parties"]): q["etat"] = "finie"
        q.pop("essai", None); C.ecrire_jsonl(fichier(), qs)
    synthese(q)
    if vid: recherche.mettre_en_file(vid[0], vid[1], question=q["id"])
    suivi.fait(f"{q['id']} : {'vidéo choisie' if vid else q['etat']}"); suivi.fin()
    return vid[0] if vid else ""

