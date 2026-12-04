"""Wycinki z PDF-ów kalkulacji do slajdów — te same pola co crop_warta.py / crop_vienna.py / crop_simplea.py Andrzeja.

Współrzędne w jednostkach 1/110 cala (tak liczyły skrypty: piksel przy 110 dpi). Zawsze z PDF-ów, nigdy z ekranu.
Renderuje PyMuPDF (jest w Sebastianie od 2.0), a gdy go brak — pdftoppm.
"""
import contextlib, glob, os, shutil, subprocess, tempfile
from pathlib import Path

DPI = 220
# portal: lista (strona, x0, y0, x1, y1) i sposób łączenia
UKLAD = {
    "warta": {"czesci": [(2, 74, 538, 512, 895), (2, 694, 538, 882, 895)], "laczenie": "poziomo"},
    "vienna": {"czesci": [(1, 118, 575, 790, 1030), (2, 118, 75, 790, 380)], "laczenie": "pionowo"},
    "simplea": {"czesci": [(1, 50, 153, 860, 508)], "laczenie": "pionowo"},
}


def _render(pdf, page, dpi=DPI):
    from PIL import Image
    with contextlib.suppress(ImportError):
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(str(pdf))
        try:
            if page - 1 >= doc.page_count:
                return None
            pix = doc[page - 1].get_pixmap(dpi=dpi)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
        finally:
            doc.close()
    if not shutil.which("pdftoppm"):
        raise RuntimeError("Brak PyMuPDF i pdftoppm — nie wytnę fragmentów.")
    tmp = tempfile.mkdtemp()
    try:
        subprocess.run(["pdftoppm", "-r", str(dpi), "-png", "-f", str(page), "-l", str(page), str(pdf), os.path.join(tmp, "s")], check=True)
        files = sorted(glob.glob(os.path.join(tmp, "s*.png")))
        return Image.open(files[-1]).convert("RGB") if files else None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def crop(portal, pdf, out, warta_dol=895):
    """Wycinek z PDF-u portalu → PNG. Zwraca ścieżkę albo None (gdy układ nieznany / strona nie istnieje)."""
    from PIL import Image
    spec = UKLAD.get(portal)
    if not spec:
        return None
    s = DPI / 110.0
    parts, cache = [], {}
    for page, x0, y0, x1, y1 in spec["czesci"]:
        if portal == "warta":
            y1 = warta_dol
        if page not in cache:
            cache[page] = _render(pdf, page)
        im = cache[page]
        if im is None:
            continue
        box = (int(x0 * s), int(y0 * s), min(int(x1 * s), im.width), min(int(y1 * s), im.height))
        if box[2] > box[0] and box[3] > box[1]:
            parts.append(im.crop(box))
    if not parts:
        return None
    if spec["laczenie"] == "poziomo":
        o = Image.new("RGB", (sum(p.width for p in parts), max(p.height for p in parts)), "white")
        x = 0
        for p in parts:
            o.paste(p, (x, 0))
            x += p.width
    else:
        o = Image.new("RGB", (max(p.width for p in parts), sum(p.height for p in parts)), "white")
        y = 0
        for p in parts:
            o.paste(p, (0, y))
            y += p.height
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    o.save(out, optimize=True)
    return out
