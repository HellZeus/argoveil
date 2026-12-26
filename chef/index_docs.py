"""Index des documentations officielles, sur le serveur commun : quelles pages parlent de quoi. Les adresses et les titres sont gardés, jamais le texte.
Le serveur joint les pages en rapport à chaque fait qu'il donne à vérifier : le PC les lit avant de chercher sur le web.

  python index_docs.py DOSSIER            relit les sites dont l'index a plus d'un jour (un site en panne garde son ancien index)
  python index_docs.py DOSSIER SUJET TEXTE  les pages jointes à ce fait
  python index_docs.py test"""
import contextlib
import gzip
import os
import re
import sqlite3
import sys
import time
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

UA = {"User-Agent": "argoveil-index/1.0", "Accept-Encoding": "gzip"}
AGE_S = 20 * 3600          # un site est relu une fois par jour
PAGE_MAX = 200_000         # caractères indexés par page : les référentiels d'API de plusieurs Mo répètent les mêmes champs
FICHIER_MAX = 200_000_000  # octets lus par adresse
PAGES_MAX = 1000           # pages lues une par une, par site
RARE = 0.03                # un mot présent dans plus de 3 % des parties d'un site ne prouve pas qu'une page parle du fait


def lignes(url):
    """Lignes d'une adresse, au fur et à mesure : un gros fichier ne tient jamais entier en mémoire."""
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        lus = 0
        for ligne in gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r:
            lus += len(ligne)
            if lus > FICHIER_MAX:
                raise ValueError("réponse trop grosse")
            yield ligne.decode("utf-8", "replace")
        if r.length:  # connexion coupée avant la fin
            raise ValueError("réponse incomplète")


def lire(url):
    return "".join(lignes(url))


def pages_md(source, titre, adresse):
    """Un fichier « toute la documentation » : une page commence par une ligne de titre, puis son adresse."""
    page, corps, taille, avant = None, [], 0, ""
    for ligne in source:
        if ligne.startswith(adresse + "https://") and avant.startswith(titre):
            if page:
                yield *page, parties_md("".join(corps))
            page, corps, taille = (ligne[len(adresse):].strip(), avant[len(titre):].strip().strip('"')), [], 0
        elif page and taille < PAGE_MAX:
            corps.append(ligne)
            taille += len(ligne)
        avant = ligne
    if page:
        yield *page, parties_md("".join(corps))


def parties_md(texte):
    """[(titre de la partie, texte)] ; un « # » dans un bloc de code n'est pas un titre."""
    parties, titre, lignes, code = [], "", [], False
    for ligne in texte[:PAGE_MAX].split("\n"):
        if ligne.lstrip().startswith("```"):
            code = not code
        m = None if code else re.match(r"#{1,3} +(.*)", ligne)
        if m:
            parties.append((titre, "\n".join(lignes)))
            titre, lignes = m[1], []
        else:
            lignes.append(ligne)
    parties.append((titre, "\n".join(lignes)))
    return [p for p in parties if p[0] or p[1].strip()]


class _Page(HTMLParser):
    """Texte de <main>, coupé aux titres, sans menus ni scripts."""
    HORS = ("script", "style", "nav", "footer", "aside", "svg")

    def __init__(self):
        super().__init__()
        self.main, self.hors, self.tete, self.titre, self.parties = 0, 0, False, "", [["", ""]]

    def handle_starttag(self, tag, attrs):
        self.main += tag == "main"
        self.hors += tag in self.HORS
        if tag in ("h1", "h2", "h3"):
            self.tete = True
            self.parties.append(["", ""])

    def handle_endtag(self, tag):
        self.main -= tag == "main" and self.main > 0
        self.hors -= tag in self.HORS and self.hors > 0
        self.tete &= tag not in ("h1", "h2", "h3")

    def handle_data(self, texte):
        if self.lasttag == "title" and not self.titre:
            self.titre = texte.strip()
        elif self.main and not self.hors:
            self.parties[-1][0 if self.tete else 1] += texte + ("" if self.tete else " ")


def claude_code():
    return pages_md(lignes("https://code.claude.com/docs/llms-full.txt"), "# ", "Source: ")


def paper():
    for url in re.findall(r"<loc>([^<]+)", lire("https://docs.papermc.io/sitemap-0.xml"))[:PAGES_MAX]:
        if not url.startswith("https://docs.papermc.io/"):
            continue
        time.sleep(1)  # une page par seconde
        with contextlib.suppress(OSError, ValueError):  # page retirée ou trop lente ; trop de pages manquantes = ancien index gardé (construire)
            p = _Page()
            p.feed(lire(url))
            yield url, p.titre.split(" | ")[0], [(t.strip("¶# \n"), x) for t, x in p.parties if t or x.strip()]


# site : (lecture, pages au moins). Moins de pages = le site a changé de forme : l'ancien index reste
SITES = {"code.claude.com": (claude_code, 80), "docs.papermc.io": (paper, 80)}


COURANTS = set("claude anthropic paper papermc code les des une est dans pour avec sur par que qui pas plus sans peut être son ses aux ou et la le un de du en au ce cette ces il elle on se sa ne lors comme afin "
               "permet permettre utiliser utilise faut deux trois fichier commande option mode".split())


def fichier(dossier, site):
    return Path(dossier).resolve() / "index_docs" / f"{site}.db"


def construire(chemin, site, pages, mini):
    neuf = chemin.with_suffix(".neuf")
    neuf.unlink(missing_ok=True)
    with contextlib.closing(sqlite3.connect(neuf)) as db:
        db.executescript("CREATE TABLE pages(id INTEGER PRIMARY KEY, url TEXT UNIQUE, titre TEXT); CREATE TABLE parties(id INTEGER PRIMARY KEY, page INTEGER);"
                         "CREATE VIRTUAL TABLE mots USING fts5(titre, texte, content='', tokenize='porter unicode61 remove_diacritics 2');")
        for url, titre, parties in pages:
            if not url.startswith(f"https://{site}/") or not (r := db.execute("INSERT OR IGNORE INTO pages(url, titre) VALUES(?,?)", (url, titre[:200]))).rowcount:
                continue
            page = r.lastrowid
            for t, x in parties:
                db.execute("INSERT INTO mots(rowid, titre, texte) VALUES(?,?,?)", (db.execute("INSERT INTO parties(page) VALUES(?)", (page,)).lastrowid, f"{titre} {t}", x))
        n = db.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
        if chemin.is_file() and time.time() - chemin.stat().st_mtime < 7 * 86400:  # le site a perdu un tiers de ses pages : sûrement une lecture ratée ; cru au bout d'une semaine
            with contextlib.suppress(sqlite3.Error), contextlib.closing(sqlite3.connect(f"{chemin.as_uri()}?mode=ro", uri=True)) as avant:
                mini = max(mini, avant.execute("SELECT COUNT(*) FROM pages").fetchone()[0] * 2 // 3)
        if n < mini:
            raise ValueError(f"{n} pages lues, {mini} attendues au moins")
        db.execute("INSERT INTO mots(mots) VALUES('optimize')")
        db.commit()
    os.replace(neuf, chemin)
    return n


def relire(dossier):
    """Relit les sites trop anciens. Rend [« site : résultat »]."""
    dit = []
    for site, (pages, mini) in SITES.items():
        f = fichier(dossier, site)
        if f.is_file() and time.time() - f.stat().st_mtime < AGE_S:
            continue
        f.parent.mkdir(exist_ok=True)
        try:
            dit.append(f"{site} : {construire(f, site, pages(), mini)} pages")
        except Exception as e:  # noqa: BLE001 — un site en panne ou changé n'arrête pas les autres
            dit.append(f"{site} : ancien index gardé, {type(e).__name__} {e}"[:200])
    return dit


def site_du_fait(fait, texte):
    """La seule documentation qui peut parler de ce fait ; None si son logiciel n'est pas nommé."""
    nomme = lambda noms: re.search(rf"(?<![^\W_])(?:{noms})(?![^\W_])", texte)  # noqa: E731 — « wallpaper » n'est pas Paper
    if nomme("papermc|bukkit|spigot") or nomme("paper|folia|velocity") and "minecraft" in f"{fait.get('theme', '')} {texte}":  # sans Minecraft : de l'anglais ordinaire
        return "docs.papermc.io"
    if nomme("claude|anthropic"):
        return None if nomme("api|sdk|tokens?") and "claude code" not in texte else "code.claude.com"  # l'API a une autre documentation, essayée puis retirée : ses pages étaient souvent à côté
    return None


def pour_fait(dossier, fait, maxi=2):
    """Adresses des pages qui parlent vraiment de ce fait, [] sinon : rien vaut mieux qu'une page à côté.
    Il faut que le fait nomme le logiciel, et que les deux tiers de ses mots rares (deux au moins) soient dans la même partie de la page.
    Mesuré le 26/12/2026 sur 611 faits prouvés par code.claude.com : 144 reçoivent des adresses, 126 fois avec la page qui les a prouvés."""
    texte = f"{fait.get('sujet', '')} {fait.get('texte', '')}".lower()
    site = site_du_fait(fait, texte)
    f = fichier(dossier, site) if site else None
    mots = [m for m in dict.fromkeys(re.findall(r"[^\W_]{2,}", texte)) if m not in COURANTS][:24]
    if not mots or not f or not f.is_file():
        return []
    try:
        with contextlib.closing(sqlite3.connect(f"{f.as_uri()}?mode=ro", uri=True)) as db:
            total, vus, rares = db.execute("SELECT COUNT(*) FROM parties").fetchone()[0], {}, 0
            for m in mots:
                lignes = db.execute("SELECT rowid FROM mots WHERE mots MATCH ?", (f'"{m}"',)).fetchall()
                if 0 < len(lignes) <= max(1, total * RARE):
                    rares += 1
                    for (r,) in lignes:
                        vus[r] = vus.get(r, 0) + 1
            bonnes = {r for r, n in vus.items() if n >= max(2, rares * 2 / 3)}
            if not bonnes:
                return []
            lignes = db.execute("SELECT mots.rowid, p.url FROM mots JOIN parties l ON l.id=mots.rowid JOIN pages p ON p.id=l.page WHERE mots MATCH ? ORDER BY rank LIMIT 40",
                                (" OR ".join(f'"{m}"' for m in mots),)).fetchall()
            return list(dict.fromkeys(u for r, u in lignes if r in bonnes))[:maxi]
    except sqlite3.Error:  # index abîmé : le PC cherche sur le web, comme avant
        return []


def test():
    import tempfile
    assert [t for t, _ in parties_md("a\n## B\n```\n# pas un titre\n```")] == ["", "B"]
    assert list(pages_md(["# Tout\n", "# A\n", "Source: https://x/a\n", "un\n", "# B\n", "Source: https://x/b\n", "Source: https://x/c\n"], "# ", "Source: ")) == [
        ("https://x/a", "A", [("", "un"), ("B", "")]), ("https://x/b", "B", [("", "Source: https://x/c\n")])]
    p = _Page()
    p.feed("<title>T | S</title><nav>n</nav><main><nav>x</nav><h2>H</h2><p>y</p></main>z")
    assert (p.titre, p.parties) == ("T | S", [["", ""], ["H", "y "]]), p.parties
    vrais = dict(SITES)
    with tempfile.TemporaryDirectory() as d:
        try:
            SITES.clear()
            SITES["docs.papermc.io"] = (lambda: [("https://docs.papermc.io/chat", "Chat", [("", "miaule"), ("Repas", "croquettes")]), ("https://docs.papermc.io/chien", "Chien", [("", "aboie fort")]),
                                                 ("https://ailleurs.invalid/x", "Chien", [("", "aboie")])], 2)
            chat = {"theme": "minecraft-x", "sujet": "Paper", "texte": "Le chat miaule avant ses croquettes"}
            assert pour_fait(d, chat) == [] and relire(d) == ["docs.papermc.io : 2 pages"] and relire(d) == []
            assert pour_fait(d, chat) == []  # un seul mot rare par partie : page peut-être à côté
            assert pour_fait(d, {"sujet": "PaperMC", "texte": 'aboie" fort OR NEAR('}) == ["https://docs.papermc.io/chien"]
            assert not any(pour_fait(d, {"texte": t + " aboie fort"}) for t in ("wallpaper minecraft", "velocity roblox", "paper"))
            assert pour_fait(d, {"texte": "aboie fort"}) == [] == pour_fait(d, {"texte": "\"* paper"}) == pour_fait(d, {})  # logiciel pas nommé, ou aucun mot
            f = fichier(d, "docs.papermc.io")
            os.utime(f, (time.time() - AGE_S - 9,) * 2)
            SITES["docs.papermc.io"] = (lambda: [("https://docs.papermc.io/seul", "Seul", [])], 0)  # une partie des pages manque : l'ancien index sert toujours
            with contextlib.closing(sqlite3.connect(f)) as db:
                db.executemany("INSERT INTO pages(url) VALUES(?)", [("a",), ("b",)])
                db.commit()
            os.utime(f, (time.time() - AGE_S - 9,) * 2)
            assert "ancien index gardé" in relire(d)[0] and pour_fait(d, {"texte": "papermc aboie fort"})
            os.utime(f, (1, 1))
            assert relire(d) == ["docs.papermc.io : 1 pages"]
            f.write_bytes(b"abime" * 999)
            assert pour_fait(d, {"texte": "papermc aboie fort"}) == []
        finally:
            SITES.clear()
            SITES.update(vrais)
    print("ok")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["test"]:
        test()
    elif len(a) == 1:
        print(*relire(a[0]), sep="\n")
    elif len(a) == 3:
        print(*pour_fait(a[0], {"sujet": a[1], "texte": a[2]}), sep="\n")
    else:
        sys.exit(__doc__)
