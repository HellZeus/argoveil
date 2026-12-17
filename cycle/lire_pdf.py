"""Texte d'un PDF sur la sortie standard, avec pypdfium2 (moteur PDF de Chrome).
Programme à part : un PDF abîmé ou piégé ne peut pas arrêter le cycle.  python -I lire_pdf.py fichier.pdf"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "bibliotheques"))
import pypdfium2  # noqa: E402

limite = int(sys.argv[2]) if len(sys.argv) > 2 else None
pages, taille = [], 0
with pypdfium2.PdfDocument(sys.argv[1]) as pdf:
    for page in pdf:
        morceau = page.get_textpage().get_text_range()
        taille += len(morceau) + bool(pages)
        if limite is not None and taille > limite:
            sys.exit(2)
        pages.append(morceau)
texte = "\n".join(pages)
connus = set(re.findall(r"\w+", texte.lower()))
# U+FFFE : trait en fin de ligne. Mot simplement coupé (il existe entier ailleurs) : recollé ; sinon le trait reste (« option-mémoire »)
texte = re.sub(r"(\w+)\ufffe(\w+)", lambda m: m[1] + ("" if (m[1] + m[2]).lower() in connus else "-") + m[2], texte).replace("\ufffe", "-")
sys.stdout.buffer.write(texte.encode("utf-8", "replace"))
