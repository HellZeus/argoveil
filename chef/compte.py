"""Chiffres du site en direct : compte les faits de la base du chef, chaque minute (argoveil-site-compte.timer), sans refaire la liste ni la carte.
  python compte.py DONNEES_DU_CHEF FICHIER   (sans argument : test)
Le site ne peut pas lire la base du chef : il ne reçoit que ces deux nombres. Mêmes faits que Chef.pour_site()."""
import json
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def compter(base):
    with closing(sqlite3.connect(Path(base).resolve().as_uri() + "?mode=ro", uri=True, timeout=10)) as db:
        n, verifies = db.execute("SELECT COUNT(*), COALESCE(SUM(etat='valide' AND json_extract(resultat, '$.statut')='verifie'), 0) FROM taches "
                                 "WHERE etat NOT IN ('refuse','abandon','sans_preuve','expire','a_relire_source')").fetchone()
    return {"n": n, "verifies": verifies}


def ecrire(base, fichier):
    tmp, ecartes = Path(f"{fichier}.tmp"), Path(fichier).with_name("ecartes.json")  # laissés de côté à la dernière mise à jour du site
    moins = json.loads(ecartes.read_text(encoding="utf-8")) if ecartes.exists() else {}
    tmp.write_text(json.dumps({k: v - moins.get(k, 0) for k, v in compter(base).items()}), encoding="utf-8")
    tmp.chmod(0o644)  # lu par le compte du site
    os.replace(tmp, fichier)


def test():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        base, f = Path(d) / "chef.sqlite", Path(d) / "compte.json"
        with closing(sqlite3.connect(base)) as db:
            db.execute("CREATE TABLE taches(etat TEXT, resultat TEXT)")
            db.executemany("INSERT INTO taches VALUES (?, ?)", [("valide", '{"statut": "verifie"}'), ("valide", '{"statut": "probable"}'), ("a_faire", None), ("refuse", None), ("sans_preuve", None)])
            db.commit()
        ecrire(base, f)
        assert json.loads(f.read_text(encoding="utf-8")) == {"n": 3, "verifies": 1}
        (Path(d) / "ecartes.json").write_text('{"n": 1, "verifies": 1}', encoding="utf-8")
        ecrire(base, f)
        assert json.loads(f.read_text(encoding="utf-8")) == {"n": 2, "verifies": 0}
    print("compte.py : test ok")


if __name__ == "__main__":
    ecrire(Path(sys.argv[1]) / "chef.sqlite", sys.argv[2]) if len(sys.argv) == 3 else test()
