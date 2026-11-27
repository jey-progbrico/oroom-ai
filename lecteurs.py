"""Lecteurs de documents d'Oroom : transforment un fichier en texte lisible par l'IA
(et en aperçu pour l'écran). Utilise les bibliothèques de .venv (voir requirements.txt).

lire_document(chemin) -> {"texte": str, "pages_images": [png...], "info": str}
- texte        : contenu en Markdown (titres, tableaux) pour l'IA et l'aperçu
- pages_images : pour un PDF scanné (sans texte), les premières pages en images → l'IA les « regarde »
- info         : courte description (« 12 pages », « 3 feuilles »…)
"""
import io
from pathlib import Path

DOCUMENTS = {".pdf", ".xlsx", ".xlsm", ".xls", ".docx", ".pptx", ".odt", ".ods", ".odp"}
MAX_LIGNES_FEUILLE = 300
MAX_COLONNES = 30
MAX_PAGES_SCANNEES = 4


def _cellule(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).replace("|", "/").replace("\n", " ").strip()


def _tableau(lignes):
    lignes = [[_cellule(c) for c in l[:MAX_COLONNES]] for l in lignes]
    lignes = [l for l in lignes if any(l)]
    if not lignes:
        return "(feuille vide)"
    n = max(len(l) for l in lignes)
    lignes = [l + [""] * (n - len(l)) for l in lignes]
    sortie = ["| " + " | ".join(lignes[0]) + " |", "|" + " --- |" * n]
    sortie += ["| " + " | ".join(l) + " |" for l in lignes[1:]]
    return "\n".join(sortie)


def lire_pdf(chemin):
    from pypdf import PdfReader
    lecteur = PdfReader(str(chemin))
    pages = [(p.extract_text() or "").strip() for p in lecteur.pages]
    texte = "\n\n".join(f"--- Page {i + 1} ---\n{t}" for i, t in enumerate(pages) if t)
    images = []
    if sum(len(t) for t in pages) < 40 * max(1, len(pages)):  # PDF scanné : presque pas de texte
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(chemin))
        for i in range(min(len(doc), MAX_PAGES_SCANNEES)):
            img = doc[i].render(scale=1.6).to_pil()
            tampon = io.BytesIO()
            img.convert("RGB").save(tampon, "JPEG", quality=85)
            images.append(tampon.getvalue())
        texte = texte or "(PDF scanné : pas de texte, les pages sont envoyées en images)"
    return {"texte": texte, "pages_images": images, "info": f"{len(pages)} page(s)" + (" scannée(s)" if images else "")}


def lire_excel(chemin):
    morceaux = []
    if chemin.suffix.lower() == ".xls":
        import xlrd
        classeur = xlrd.open_workbook(str(chemin))
        for f in classeur.sheets():
            lignes = [f.row_values(i) for i in range(min(f.nrows, MAX_LIGNES_FEUILLE))]
            coupe = f" (300 premières lignes sur {f.nrows})" if f.nrows > MAX_LIGNES_FEUILLE else ""
            morceaux.append(f"## Feuille « {f.name} »{coupe}\n\n{_tableau(lignes)}")
        n = classeur.nsheets
    else:
        from openpyxl import load_workbook
        classeur = load_workbook(str(chemin), read_only=True, data_only=True)
        for f in classeur.worksheets:
            lignes = []
            for i, l in enumerate(f.iter_rows(values_only=True)):
                if i >= MAX_LIGNES_FEUILLE:
                    lignes.append(None)
                    break
                lignes.append(l)
            coupe = " (300 premières lignes)" if lignes and lignes[-1] is None else ""
            morceaux.append(f"## Feuille « {f.title} »{coupe}\n\n{_tableau([l for l in lignes if l is not None])}")
        n = len(classeur.worksheets)
        classeur.close()
    return {"texte": "\n\n".join(morceaux), "pages_images": [], "info": f"{n} feuille(s)"}


def lire_word(chemin):
    import docx
    d = docx.Document(str(chemin))
    sortie = []
    corps = d.element.body
    for bloc in corps.iterchildren():
        balise = bloc.tag.split("}")[-1]
        if balise == "p":
            p = docx.text.paragraph.Paragraph(bloc, d)
            t = p.text.strip()
            if not t:
                continue
            style = (p.style.name or "").lower() if p.style is not None else ""
            if style.startswith(("heading", "titre")):
                niveau = next((c for c in style if c.isdigit()), "1")
                sortie.append("#" * min(int(niveau) + 1, 4) + " " + t)
            elif "list" in style or "liste" in style:
                sortie.append("- " + t)
            else:
                sortie.append(t)
        elif balise == "tbl":
            table = docx.table.Table(bloc, d)
            sortie.append(_tableau([[c.text for c in r.cells] for r in table.rows]))
    return {"texte": "\n\n".join(sortie), "pages_images": [], "info": f"{len(d.paragraphs)} paragraphe(s)"}


def lire_powerpoint(chemin):
    from pptx import Presentation
    pres = Presentation(str(chemin))
    sortie = []
    for i, diapo in enumerate(pres.slides, 1):
        textes = []
        for forme in diapo.shapes:
            if forme.has_text_frame:
                t = forme.text_frame.text.strip()
                if t:
                    textes.append(t)
            if getattr(forme, "has_table", False) and forme.has_table:
                textes.append(_tableau([[c.text for c in r.cells] for r in forme.table.rows]))
        notes = diapo.notes_slide.notes_text_frame.text.strip() if diapo.has_notes_slide else ""
        sortie.append(f"## Diapo {i}\n\n" + "\n\n".join(textes) + (f"\n\n> Notes : {notes}" if notes else ""))
    return {"texte": "\n\n".join(sortie), "pages_images": [], "info": f"{len(pres.slides)} diapo(s)"}


def lire_openoffice(chemin):
    from odf import teletype, text as odftext
    from odf.opendocument import load
    doc = load(str(chemin))
    paragraphes = [teletype.extractText(p).strip() for p in doc.getElementsByType(odftext.P)]
    return {"texte": "\n\n".join(p for p in paragraphes if p), "pages_images": [], "info": "document OpenOffice"}


def lire_document(chemin):
    chemin = Path(chemin)
    ext = chemin.suffix.lower()
    if ext == ".pdf":
        return lire_pdf(chemin)
    if ext in (".xlsx", ".xlsm", ".xls"):
        return lire_excel(chemin)
    if ext == ".docx":
        return lire_word(chemin)
    if ext == ".pptx":
        return lire_powerpoint(chemin)
    if ext in (".odt", ".ods", ".odp"):
        return lire_openoffice(chemin)
    raise ValueError("type de document non géré")


def reduire_image(octets, cote_max=1600):
    """Photo de téléphone (12 Mpx) → image plus légère, suffisante pour que l'IA la regarde."""
    from PIL import Image, ImageOps
    img = ImageOps.exif_transpose(Image.open(io.BytesIO(octets)))
    img.thumbnail((cote_max, cote_max))
    tampon = io.BytesIO()
    img.convert("RGB").save(tampon, "JPEG", quality=85)
    return tampon.getvalue()
