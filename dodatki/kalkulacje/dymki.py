"""Strony PDF dla klienta: obraz kalkulacji po lewej, żółte zaznaczenia i komentarze w dymkach po prawej (Sebastian 2.56).

Używają tego: L4 (tabela Leadenhalla) i skrypty klientów (np. data/klienci/przykladowy_kalkulacje.py).
- fonts()                         — Arial na Macu (polskie znaki), DejaVu na Linuksie
- page(c, tytul, png, marks, sub) — jedna strona A4 (albo kilka, gdy obraz jest długi); marks = [(x0, y0, x1, y1, komentarz)] w pikselach obrazu
- pasy(pdf, reguly)               — z PDF-u kalkulacji wycina tylko pasy z ważnymi wierszami (+ nagłówek z logo) i skleja w jeden obraz
"""
import contextlib, re, tempfile
from pathlib import Path

GRANAT, ZOLTY, ZOLTY_JASNY, ZOLTY_RAMKA = "#173358", "#FFE14D", "#FFF7CC", "#E0A800"
STOPKA = "Kalkulacja orientacyjna — ostateczna składka zależy od oceny ryzyka przy wniosku."
_F = {"ok": False}
KWOTA = re.compile(r"\d[\d \u00a0.]{2,}(,\d{2})?\s*(zł|PLN)|\d{1,3}([ \u00a0.]\d{3})+")


def fonts():
    """Rejestruje „F” i „F-B” — fonty z polskimi znakami."""
    if _F["ok"]:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    pary = [("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
            ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf")]
    for reg, bold in pary:
        if Path(reg).exists() and Path(bold).exists():
            pdfmetrics.registerFont(TTFont("F", reg))
            pdfmetrics.registerFont(TTFont("F-B", bold))
            from reportlab.lib.fonts import addMapping
            addMapping("F", 0, 0, "F")
            addMapping("F", 1, 0, "F-B")
            addMapping("F", 0, 1, "F")
            addMapping("F", 1, 1, "F-B")
            _F["ok"] = True
            return
    raise RuntimeError("Nie znalazłem fontu z polskimi znakami (Arial / DejaVu).")


def _fitz():
    try:
        import pymupdf as fitz
    except ImportError:
        import fitz
    return fitz


def page(c, title, png, marks, sub="", stopka=STOPKA, img_w_mm=122):
    """Rysuje obraz (png) z zaznaczeniami i dymkami. Długi obraz dzieli na kolejne strony, nie tnąc w środku zaznaczenia."""
    from PIL import Image as PI
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Paragraph
    fonts()
    W, H = A4
    M = 12 * mm
    IMG_W, GAP = img_w_mm * mm, 6 * mm
    BX = M + IMG_W + GAP
    BW = W - M - BX
    top, bottom = H - 24 * mm, 16 * mm
    st = ParagraphStyle("d", fontName="F", fontSize=8.6, leading=11, textColor=colors.HexColor("#3A2E00"))
    im = PI.open(png).convert("RGB")
    # białe marginesy po bokach precz — tekst kalkulacji wychodzi większy
    g = im.convert("L").point(lambda v: 255 if v < 238 else 0)
    bb = g.getbbox()
    if bb:
        x0 = max(0, bb[0] - 16)
        x1 = min(im.width, bb[2] + 16)
        x0 = min([x0] + [max(0, int(m[0]) - 6) for m in marks])
        x1 = max([x1] + [min(im.width, int(m[2]) + 6) for m in marks])
        if x1 - x0 < im.width:
            im = im.crop((x0, 0, x1, im.height))
            marks = [(m[0] - x0, m[1], m[2] - x0, m[3], m[4]) for m in marks]
    iw, ih = im.size
    full = (W - 2 * M) / iw
    if ih * full < (top - bottom) * 0.5:                # niski, szeroki wycinek — obraz na całą szerokość, dymki pod spodem
        return _page_below(c, title, im, marks, sub, stopka, full)
    sc = IMG_W / iw
    chunk = int((top - bottom) / sc)
    y0, part = 0, 0
    while y0 < ih:
        y1 = min(ih, y0 + chunk)
        for (_, my0, _, my1, _) in marks:
            if my0 < y1 < my1 and y1 < ih and my0 - 4 > y0:
                y1 = int(my0) - 4
        h_pt = (y1 - y0) * sc
        c.setFillColor(colors.HexColor(GRANAT))
        c.rect(0, H - 15 * mm, W, 15 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white)
        c.setFont("F-B", 12)
        c.drawString(M, H - 9.5 * mm, title + (" (cd.)" if part else ""))
        if sub:
            c.setFont("F", 8.5)
            c.drawRightString(W - M, H - 9.5 * mm, sub)
        c.drawImage(ImageReader(im.crop((0, y0, iw, y1))), M, top - h_pt, IMG_W, h_pt)
        c.setStrokeColor(colors.HexColor("#D5E2EE"))
        c.setLineWidth(0.6)
        c.rect(M, top - h_pt, IMG_W, h_pt, fill=0, stroke=1)
        here = sorted([m for m in marks if y0 <= m[1] < y1], key=lambda m: m[1])
        # dymki: najpierw wysokości, potem rozkład bez nakładania (w dół, a gdy brakuje miejsca — przesunięcie w górę)
        items = []
        for (mx0, my0, mx1, my1, txt) in here:
            p = Paragraph(txt, st)
            numer = True                                    # numerek w zaznaczeniu i w dymku — bez krzyżujących się linii
            _, ph = p.wrap(BW - (18 if numer else 8), 400)
            rx0, rx1 = M + max(0, mx0) * sc, M + min(mx1, iw) * sc
            ry_top, ry_bot = top - (my0 - y0) * sc, top - (min(my1, y1) - y0) * sc
            items.append([p, ph + 8, rx0, rx1, ry_top, ry_bot, (ry_top + ry_bot) / 2, numer])
        tops, nt = [], top
        for it in items:
            t = min(nt, it[6] + it[1] / 2)
            tops.append(t)
            nt = t - it[1] - 4
        over = bottom - (tops[-1] - items[-1][1]) if items else 0
        if over > 0:
            nb = bottom
            for i in range(len(items) - 1, -1, -1):
                if tops[i] - items[i][1] < nb:
                    tops[i] = nb + items[i][1]
                nb = tops[i] + 4
        for n_, (it, btop) in enumerate(zip(items, tops), 1):
            p, bh, rx0, rx1, ry_top, ry_bot, cy, numer = it
            c.saveState()
            c.setFillColor(colors.HexColor(ZOLTY))
            c.setFillAlpha(0.33)
            c.setStrokeColor(colors.HexColor(ZOLTY_RAMKA))
            c.setLineWidth(0.9)
            c.rect(rx0, ry_bot, rx1 - rx0, ry_top - ry_bot, fill=1, stroke=1)
            c.restoreState()
            c.saveState()
            c.setFillColor(colors.HexColor(ZOLTY_JASNY))
            c.setStrokeColor(colors.HexColor(ZOLTY_RAMKA))
            c.setLineWidth(0.9)
            c.roundRect(BX, btop - bh, BW, bh, 4, fill=1, stroke=1)
            ty = max(btop - bh + 5, min(btop - 5, cy))
            c.setFillColor(colors.HexColor(ZOLTY_RAMKA))
            if not numer:                                   # zaznaczenie do prawej krawędzi — strzałka do dymka
                c.line(rx1, cy, BX - 3, ty)
                path = c.beginPath()
                path.moveTo(BX + 0.5, ty + 3.5)
                path.lineTo(BX - 3.5, ty)
                path.lineTo(BX + 0.5, ty - 3.5)
                c.drawPath(path, fill=1, stroke=0)
                c.circle(rx1, cy, 1.7, fill=1, stroke=0)
                c.restoreState()
                p.drawOn(c, BX + 4, btop - bh + 4)
            else:                                           # zaznaczenie w środku tabeli — numerek zamiast linii
                for (x, y) in ((rx1 - 1, ry_top - 1), (BX + 6.5, btop - 6.5)):
                    c.circle(x, y, 5.2, fill=1, stroke=0)
                c.setFillColor(colors.white)
                c.setFont("F-B", 7)
                c.drawCentredString(rx1 - 1, ry_top - 3.4, str(n_))
                c.drawCentredString(BX + 6.5, btop - 8.9, str(n_))
                c.restoreState()
                p.drawOn(c, BX + 14, btop - bh + 4)
        if stopka:
            c.setFont("F", 7)
            c.setFillColor(colors.HexColor("#5B6573"))
            c.drawString(M, 9 * mm, stopka)
        c.showPage()
        y0, part = y1, part + 1


def _header(c, title, sub):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    W, H = A4
    c.setFillColor(colors.HexColor(GRANAT))
    c.rect(0, H - 15 * mm, W, 15 * mm, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("F-B", 12)
    c.drawString(12 * mm, H - 9.5 * mm, title)
    if sub:
        c.setFont("F", 8.5)
        c.drawRightString(W - 12 * mm, H - 9.5 * mm, sub)


def _badge(c, x, y, n):
    from reportlab.lib import colors
    c.setFillColor(colors.HexColor(ZOLTY_RAMKA))
    c.circle(x, y, 5.2, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("F-B", 7)
    c.drawCentredString(x, y - 2.4, str(n))


def _page_below(c, title, im, marks, sub, stopka, sc):
    """Obraz na całą szerokość strony, zaznaczenia z numerkami, dymki w dwóch kolumnach pod obrazem."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Paragraph
    W, H = A4
    M = 12 * mm
    top = H - 24 * mm
    iw, ih = im.size
    h_pt = ih * sc
    _header(c, title, sub)
    c.drawImage(ImageReader(im), M, top - h_pt, iw * sc, h_pt)
    c.setStrokeColor(colors.HexColor("#D5E2EE"))
    c.setLineWidth(0.6)
    c.rect(M, top - h_pt, iw * sc, h_pt, fill=0, stroke=1)
    st = ParagraphStyle("d", fontName="F", fontSize=9, leading=11.6, textColor=colors.HexColor("#3A2E00"))
    ms = sorted(marks, key=lambda m: m[1])
    for n, (x0, y0, x1, y1, _) in enumerate(ms, 1):
        rx0, rx1, ry_top, ry_bot = M + x0 * sc, M + x1 * sc, top - y0 * sc, top - y1 * sc
        c.saveState()
        c.setFillColor(colors.HexColor(ZOLTY))
        c.setFillAlpha(0.33)
        c.setStrokeColor(colors.HexColor(ZOLTY_RAMKA))
        c.setLineWidth(0.9)
        c.rect(rx0, ry_bot, rx1 - rx0, ry_top - ry_bot, fill=1, stroke=1)
        c.restoreState()
        _badge(c, rx1 - 1, ry_top - 1, n)
    colw = (W - 2 * M - 6 * mm) / 2
    paras = []
    for m in ms:
        p = Paragraph(m[4], st)
        _, ph = p.wrap(colw - 22, 400)
        paras.append((p, ph + 10))
    yrow = top - h_pt - 8 * mm
    for n, (p, bh0) in enumerate(paras, 1):                 # wierszami: 1 2 / 3 4 / …
        k = (n - 1) % 2
        bh = max(b for _, b in paras[(n - 1) - k:(n - 1) - k + 2])
        x, yt = M + k * (colw + 6 * mm), yrow
        c.saveState()
        c.setFillColor(colors.HexColor(ZOLTY_JASNY))
        c.setStrokeColor(colors.HexColor(ZOLTY_RAMKA))
        c.setLineWidth(0.9)
        c.roundRect(x, yt - bh, colw, bh, 4, fill=1, stroke=1)
        c.restoreState()
        _badge(c, x + 8, yt - 8, n)
        p.drawOn(c, x + 17, yt - bh0 + 5)
        if k == 1 or n == len(paras):
            yrow = yt - bh - 4 * mm
    if stopka:
        c.setFont("F", 7)
        c.setFillColor(colors.HexColor("#5B6573"))
        c.drawString(M, 9 * mm, stopka)
    c.showPage()


def _line_has_amount(page, r):
    fitz = _fitz()
    band = fitz.Rect(page.rect.x0, r.y0 - 1, page.rect.x1, r.y1 + 1)
    return bool(KWOTA.search(page.get_textbox(band) or ""))


def find_marks(pdf, rules):
    """rules = [(klucz, [frazy], komentarz)] → {klucz: (nr_strony, Rect wiersza, komentarz)}.
    Bierze pierwsze trafienie, w którego wierszu stoi kwota (żeby nie łapać tekstów reklamowych)."""
    fitz = _fitz()
    out = {}
    with contextlib.closing(fitz.open(str(pdf))) as doc:
        for key, needles, comment in rules:
            found = None
            for strict in (True, False):
                for pno, pg in enumerate(doc):
                    for nd in needles:
                        for r in pg.search_for(nd):
                            if not strict or _line_has_amount(pg, r):
                                found = (pno, fitz.Rect(pg.rect.x0 + 12, r.y0 - 3, pg.rect.x1 - 12, r.y1 + 3), comment)
                                break
                        if found:
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                out[key] = found
    return out


def pasy(pdf, rules, out_png, dpi=150, naglowek=0.17, zapas=34):
    """Z PDF-u kalkulacji robi jeden obraz: górny pas 1. strony (logo, dane) + pasy wokół ważnych wierszy (z zapasem).
    → (out_png, marks w pikselach obrazu, brakujące klucze)"""
    from PIL import Image as PI
    fitz = _fitz()
    hits = find_marks(pdf, rules)
    k = dpi / 72.0
    with contextlib.closing(fitz.open(str(pdf))) as doc:
        bands = []                                   # (strona, y0, y1) w punktach
        p0 = doc[0].rect
        bands.append((0, p0.y0, p0.y0 + p0.height * naglowek))
        by_page = {}
        for key, (pno, r, _) in hits.items():
            by_page.setdefault(pno, []).append((r.y0 - zapas, r.y1 + zapas))
        for pno in sorted(by_page):
            seg = sorted(by_page[pno])
            merged = [list(seg[0])]
            for a, b in seg[1:]:
                if a <= merged[-1][1] + 10:
                    merged[-1][1] = max(merged[-1][1], b)
                else:
                    merged.append([a, b])
            for a, b in merged:
                h = doc[pno].rect.height
                bands.append((pno, max(0, a), min(h, b)))
        # pas nagłówka nie może dublować pierwszego pasu z 1. strony
        if len(bands) > 1 and bands[1][0] == 0 and bands[1][1] <= bands[0][2]:
            bands[0] = (0, bands[0][1], bands[1][2])
            del bands[1]
        pix = {}
        imgs, offs, y = [], [], 0
        for pno, a, b in bands:
            if pno not in pix:
                pm = doc[pno].get_pixmap(dpi=dpi)
                pix[pno] = PI.frombytes("RGB", (pm.width, pm.height), pm.samples)
            im = pix[pno].crop((0, int(a * k), pix[pno].width, int(b * k)))
            imgs.append(im)
            offs.append((pno, a, y))
            y += im.height + 18
        W = max(i.width for i in imgs)
        out = PI.new("RGB", (W, y - 18), "white")
        yy = 0
        from PIL import ImageDraw
        dr = ImageDraw.Draw(out)
        for n, im in enumerate(imgs):
            out.paste(im, (0, yy))
            yy += im.height
            if n < len(imgs) - 1:                        # przerwa „nożyczek” między pasami
                for x in range(20, W - 20, 16):
                    dr.line((x, yy + 9, x + 8, yy + 9), fill=(190, 198, 210), width=2)
                yy += 18
        out.save(out_png)
        marks = []
        for key, (pno, r, comment) in hits.items():
            for (bp, a, oy), im in zip(offs, imgs):
                if bp == pno and a <= r.y0 and r.y1 <= a + im.height / k + 0.5:
                    marks.append((r.x0 * k, oy + (r.y0 - a) * k, r.x1 * k, oy + (r.y1 - a) * k, comment))
                    break
    order = [k_ for k_, *_ in rules]
    marks.sort(key=lambda m: m[1])
    return out_png, marks, [k_ for k_ in order if k_ not in hits]


def tmpdir():
    return Path(tempfile.mkdtemp(prefix="sebastian_dymki_"))
