"""Fabrique Argoveil-<version>.exe : les fichiers que git publierait + un Python à part, réunis par Inno Setup.

  python -I -X utf8 installateur/fabriquer.py PYTHON_EXTRAIT ISCC_EXE SORTIE

PYTHON_EXTRAIT : dossier du « Windows embeddable package » de python.org, décompressé. ISCC_EXE : compilateur d'Inno Setup.
La fouille passe d'abord : un seul mot privé trouvé et rien n'est fabriqué."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ICI = Path(__file__).resolve().parent
RACINE = ICI.parent
sys.path.insert(0, str(RACINE / "outils"))
import fouille  # noqa: E402

SANS = ("chef/", "installateur/", "site/", "outils/", ".git", "docs/images/")  # « chef » et « site » = nos serveurs, pas pour les gens


def main(python, iscc, sortie):
    if fouille.main():
        raise SystemExit("Arrêt : la fouille a trouvé quelque chose.")
    version = json.loads((RACINE / "app" / "version.json").read_text(encoding="utf-8"))["version"]
    with tempfile.TemporaryDirectory() as tmp:
        for p in fouille.fichiers():
            nom = p.relative_to(RACINE).as_posix()
            if not nom.startswith(SANS):
                (Path(tmp) / nom).parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, Path(tmp) / nom)
        shutil.copytree(python, Path(tmp) / "python", ignore=shutil.ignore_patterns("__pycache__"))
        # 18/12 : un mauvais dossier Python a donné deux installateurs dont le raccourci ne lançait rien
        if not (Path(tmp) / "python" / "pythonw.exe").is_file():
            raise SystemExit(f"Arrêt : pythonw.exe n'est pas directement dans {python} (le raccourci ne lancerait rien).")
        subprocess.run([str(Path(tmp) / "python" / "python.exe"), "-B", "-X", "utf8", "-c", "import sys; sys.path.insert(0, 'app'); import serveur"], cwd=tmp, check=True)
        subprocess.run([iscc, "/Qp", f"/DVersion={version}", f"/DSource={tmp}", f"/DSortie={Path(sortie).resolve()}", str(ICI / "argoveil.iss")], check=True)
    print(Path(sortie).resolve() / f"Argoveil-{version}.exe")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
