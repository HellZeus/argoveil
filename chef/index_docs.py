"""Index des documentations officielles, sur le serveur commun : quelles pages parlent de quoi. Les adresses et les titres sont gardés, jamais le texte.
Un PC lui demande d'abord quand il cherche dans un seul de ces sites ; le moteur de recherche web ne sert plus que pour le reste.

  python index_docs.py DOSSIER            relit les sites dont l'index a plus d'un jour (un site en panne garde son ancien index)
  python index_docs.py DOSSIER SITE MOTS  les meilleures pages
  python index_docs.py test"""
import contextlib
import gzip
import os
import re
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

UA = {"User-Agent": "argoveil-index/1.0", "Accept-Encoding": "gzip"}
AGE_S = 20 * 3600          # un site est relu une fois par jour
PAGE_MAX = 200_000         # caractères indexés par page : les référentiels d'API de plusieurs Mo répètent les mêmes champs
FICHIER_MAX = 200_000_000  # octets lus par adresse
PAGES_MAX = 1000           # pages lues une par une, par site
MEMES = {"docs.claude.com": "platform.claude.com", "docs.anthropic.com": "platform.claude.com"}  # anciennes adresses, qui renvoient vers la nouvelle


def lignes(url):
    """Lignes d'une adresse, au fur et à mesure : un fichier de 76 Mo ne tient jamais entier en mémoire."""
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        lus = 0
        for ligne in gzip.GzipFile(fileobj=r) if r.headers.get("Content-Encoding") == "gzip" else r:
            lus += len(ligne)
            if lus > FICHIER_MAX:
                raise ValueError("réponse trop grosse")
            yield ligne.decode("utf-8", "replace")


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


def claude_plateforme():
    return pages_md(lignes("https://platform.claude.com/llms-full.txt"), "title: ", "url: ")


def paper():
    for url in re.findall(r"<loc>([^<]+)", lire("https://docs.papermc.io/sitemap-0.xml"))[:PAGES_MAX]:
        if not url.startswith("https://docs.papermc.io/"):
            continue
        time.sleep(1)  # une page par seconde
        with contextlib.suppress(urllib.error.HTTPError):  # page annoncée mais retirée ; un site en panne lève autre chose et garde son ancien index
            p = _Page()
            p.feed(lire(url))
            yield url, p.titre.split(" | ")[0], [(t.strip("¶# \n"), x) for t, x in p.parties if t or x.strip()]


# site : (lecture, pages au moins). Moins de pages = le site a changé de forme : l'ancien index reste
SITES = {"code.claude.com": (claude_code, 80), "platform.claude.com": (claude_plateforme, 500), "docs.papermc.io": (paper, 80)}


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


def chercher(dossier, site, requete, maxi=5):
    """[{url, title}], la meilleure page d'abord ; None si ce site n'est pas dans l'index."""
    f = fichier(dossier, MEMES.get(site, site)) if MEMES.get(site, site) in SITES else None
    if not f or not f.is_file():
        return None
    mots = list(dict.fromkeys(re.findall(r"[^\W_]{2,}", requete.lower())))[:24]
    if not mots:
        return []
    with contextlib.closing(sqlite3.connect(f"{f.as_uri()}?mode=ro", uri=True)) as db:
        lignes = db.execute("SELECT p.url, p.titre FROM mots JOIN parties l ON l.id=mots.rowid JOIN pages p ON p.id=l.page WHERE mots MATCH ? ORDER BY rank LIMIT ?",
                            (" OR ".join(f'"{m}"' for m in mots), maxi * 20)).fetchall()
    return [{"url": u, "title": t} for u, t in dict.fromkeys(lignes)][:maxi]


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
            SITES["docs.papermc.io"] = (lambda: [("https://docs.papermc.io/chat", "Chat", [("", "miaule"), ("Repas", "croquettes")]), ("https://docs.papermc.io/chien", "Chien", [("", "aboie")]),
                                                 ("https://ailleurs.invalid/x", "Chien", [("", "aboie")])], 2)
            assert chercher(d, "docs.papermc.io", "aboie") is None and relire(d) == ["docs.papermc.io : 2 pages"] and relire(d) == []
            assert chercher(d, "docs.papermc.io", 'Aboie" OR NEAR(') == [{"url": "https://docs.papermc.io/chien", "title": "Chien"}]
            assert chercher(d, "docs.papermc.io", "\"* ") == [] and chercher(d, "../secret", "x") is None and chercher(d, "docs.claude.com", "x") is None
            f = fichier(d, "docs.papermc.io")
            os.utime(f, (1, 1))
            SITES["docs.papermc.io"] = (lambda: [], 2)  # le site a changé de forme : l'ancien index sert toujours
            assert "ancien index gardé" in relire(d)[0] and chercher(d, "docs.papermc.io", "croquettes")[0]["title"] == "Chat"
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
    elif len(a) >= 3:
        for r in chercher(a[0], a[1], " ".join(a[2:]), 10) or []:
            print(r["url"], "|", r["title"])
    else:
        sys.exit(__doc__)
