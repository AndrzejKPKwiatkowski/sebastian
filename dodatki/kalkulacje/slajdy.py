"""Slajdy-gotowce (PPTX 16:9) do wklejenia w prezentację: zestawienie 3 propozycji, każda propozycja osobno,
wycinki z PDF-ów kalkulacji (Warta, Vienna, Simplea) i tabela Leadenhall. Styl inPartners z prezentacji „Audyt Ubezpieczeń”."""
import datetime as dt
from pathlib import Path

from . import dobor as D
from . import rdzen as R

def ensure_pptx(log=print):
    try:
        import pptx  # noqa: F401
    except ImportError:
        import importlib, subprocess, sys
        log("Doinstalowuję python-pptx (slajdy)…")
        subprocess.run([sys.executable, "-m", "pip", "install", "python-pptx>=1.0,<2"], capture_output=True)
        importlib.invalidate_caches()
        import pptx  # noqa: F401


SZABLON = Path(__file__).with_name("szablon_partners.pptx")
NAVY, BLUE, LIGHT, ALT, TEKST, SZARY = "11468C", "0070C0", "E0F6FC", "F3F9FD", "222222", "6B7785"
TYTUL, TRESC = "Montserrat", "Open Sans"


def build(path, dane, propozycje, wyniki, wycinki, doradca="", dzis=None):
    """Styl inPartners jak w prezentacji „Audyt Ubezpieczeń": tło i logo z szablonu, strzałki przy tytule,
    tytuł wersalikami Montserrat (granat), treść Open Sans; na slajdach kalkulacji opis po lewej, wycinek z PDF po prawej."""
    ensure_pptx()
    import copy
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.util import Emu, Inches, Pt

    col = lambda h: RGBColor.from_string(h)  # noqa: E731
    if SZABLON.exists():
        prs = Presentation(str(SZABLON))
        wzor = prs.slides[0]
        blank = wzor.slide_layout
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(10), Inches(5.625)
        wzor, blank = None, prs.slide_layouts[6]
    W, H = prs.slide_width, prs.slide_height
    dzis = dzis or dt.date.today()
    people = dane["osoby"]
    stopka = (f"{dane.get('klient', '')} · {dzis.strftime('%d.%m.%Y')} · kalkulacje mają charakter informacyjny, "
              "wiążące są OWU i wniosek")

    def ozdoby(sl):
        if wzor is None:
            return
        for sh in wzor.shapes:
            el = copy.deepcopy(sh._element)
            for blip in el.xpath(".//a:blip"):
                rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
                blip.set("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed",
                         sl.part.relate_to(wzor.part.related_part(rid), RT.IMAGE))
            sl.shapes._spTree.append(el)

    def box(sl, x, y, w, h, fill=None, line=None):
        s = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, x, y, w, h)
        if fill:
            s.fill.solid()
            s.fill.fore_color.rgb = col(fill)
        else:
            s.fill.background()
        if line:
            s.line.color.rgb = col(line)
            s.line.width = Pt(1)
        else:
            s.line.fill.background()
        s.shadow.inherit = False
        return s

    def text(sl, x, y, w, h, s, size=11, bold=False, color=TEKST, align=PP_ALIGN.LEFT, font=TRESC):
        tb = sl.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        for n, part in enumerate(str(s).split("\n")):
            p = tf.paragraphs[0] if n == 0 else tf.add_paragraph()
            p.alignment = align
            r = p.add_run()
            r.text = part
            r.font.size, r.font.bold, r.font.color.rgb, r.font.name = Pt(size), bold, col(color), font
        return tb

    def slide(title, sub=""):
        sl = prs.slides.add_slide(blank)
        ozdoby(sl)
        text(sl, Emu(1067500), Emu(255000), Inches(8.6), Inches(0.3), title.upper(), 15, True, NAVY, font=TYTUL)
        if sub:
            text(sl, Inches(0.25), Inches(0.68), Inches(9.4), Inches(0.3), sub, 10, False, SZARY)
        text(sl, Inches(1.6), H - Inches(0.42), Inches(8.1), Inches(0.25), stopka, 7, False, SZARY)
        return sl

    def table(sl, rows, x, y, w, widths, size=9, head=True, total=False):
        t = sl.shapes.add_table(len(rows), len(rows[0]), x, y, w, Inches(0.27) * len(rows)).table
        for j, frac in enumerate(widths):
            t.columns[j].width = int(w * frac)
        for i, row in enumerate(rows):
            t.rows[i].height = Inches(0.27)
            for j, v in enumerate(row):
                c = t.cell(i, j)
                c.text = str(v)
                c.margin_top = c.margin_bottom = Inches(0.03)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = c.text_frame.paragraphs[0]
                p.font.size = Pt(size)
                p.font.name = TRESC
                p.alignment = PP_ALIGN.RIGHT if j == len(row) - 1 else PP_ALIGN.LEFT
                c.fill.solid()
                if head and i == 0:
                    c.fill.fore_color.rgb = col(NAVY)
                    p.font.color.rgb, p.font.bold = col("FFFFFF"), True
                elif total and i == len(rows) - 1:
                    c.fill.fore_color.rgb = col(LIGHT)
                    p.font.bold, p.font.color.rgb = True, col(NAVY)
                else:
                    c.fill.fore_color.rgb = col("FFFFFF" if i % 2 else ALT)
                    p.font.color.rgb = col(TEKST)
        return t

    # 1. tytuł
    sl = prs.slides.add_slide(blank)
    ozdoby(sl)
    text(sl, Inches(0.8), Inches(1.55), Inches(8), Inches(0.7), "PROPOZYCJE OCHRONY", 30, True, NAVY, font=TYTUL)
    box(sl, Inches(0.82), Inches(2.3), Inches(1.6), Emu(38100), BLUE)
    text(sl, Inches(0.8), Inches(2.45), Inches(8), Inches(1.0),
         f"{dane.get('klient', '')}\n" + ", ".join(f"{R.nazwa(p)} ({p['wiek']} l.)" for p in people), 14, False, TEKST)
    text(sl, Inches(0.8), Inches(3.55), Inches(8), Inches(0.4), f"{doradca} · {dzis.strftime('%d.%m.%Y')}", 11, False, SZARY)

    # 2. zestawienie
    budzet = float(dane.get("budzet") or 0)
    sl = slide("Trzy propozycje w budżecie", f"Budżet miesięczny: {R.money(budzet)}" if budzet else "")
    cw, gap, top, ch = Inches(3.0), Inches(0.2), Inches(1.05), Inches(3.3)
    for n, p in enumerate(propozycje):
        x = Inches(0.4) + n * (cw + gap)
        box(sl, x, top, cw, ch, "FFFFFF", BLUE if p["najlepsza"] else "C9D6E3")
        if p["najlepsza"]:
            box(sl, x, top, cw, Inches(0.3), BLUE)
            text(sl, x, top + Inches(0.03), cw, Inches(0.28), "★ REKOMENDACJA", 9, True, "FFFFFF", PP_ALIGN.CENTER, TYTUL)
        text(sl, x + Inches(0.15), top + Inches(0.38), cw - Inches(0.3), Inches(0.5), f"{p['kod']}  {p['nazwa']}", 10, True, NAVY, font=TYTUL)
        text(sl, x + Inches(0.15), top + Inches(0.9), cw - Inches(0.3), Inches(0.4), R.money(p["suma"]) + " / mies.", 17, True, TEKST, font=TYTUL)
        lines = [f"• {l['nazwa']} — {l['kto'].split(' ')[0]}: {R.money(l['skladka'])}" for l in p["linie"]]
        lines += [f"• {e['nazwa']} ({e['rodzaj']}): {R.money(e['kwota'])}" for e in p["dodatki"]]
        if p["kpp"]:
            lines.append(f"• KPP — kapitał dla dziecka: {R.money(p['kpp'])}")
        text(sl, x + Inches(0.15), top + Inches(1.35), cw - Inches(0.3), Inches(1.6), "\n".join(lines[:9]), 8, False, TEKST)
        if budzet:
            ok = p["miesci"]
            text(sl, x + Inches(0.15), top + ch - Inches(0.35), cw - Inches(0.3), Inches(0.3),
                 ("✓ w budżecie" + (f", zostaje {R.money(p['roznica'])}" if p["roznica"] > 0.5 else "")) if ok else f"ponad budżet o {R.money(-p['roznica'])}",
                 9, True, "2F7A4F" if ok else "A23B3B")

    # 3. każda propozycja
    for p in propozycje:
        sl = slide(f"Propozycja {p['kod'][1:]} - {p['nazwa']}", ("★ Rekomendacja — " + p.get("dlaczego", "")) if p["najlepsza"] else "")
        rows = [["Osoba", "Ubezpieczenie", "Zakres", "Składka / mies."]]
        for l in p["linie"]:
            rows.append([l["kto"], l["nazwa"], l["opis"], R.money(l["skladka"])])
        for e in p["dodatki"]:
            rows.append(["—", e["nazwa"], e["rodzaj"], R.money(e["kwota"])])
        if p["kpp"]:
            rows.append(["dziecko", "Vienna Kapitalna Przyszłość Pro (KPP)", "kapitał dla dziecka — reszta budżetu", R.money(p["kpp"])])
        rows.append(["Razem", "", (f"budżet {R.money(budzet)}" if budzet else ""), R.money(p["suma"])])
        table(sl, rows, Inches(0.25), Inches(1.05), Inches(9.4), [0.17, 0.25, 0.43, 0.15], 9 if len(rows) < 11 else 7.5, total=True)

    # 4. wycinki z kalkulacji — jak slajdy audytu: opis z lewej, wycinek z PDF z prawej
    for (portal, i, key), png in wycinki:
        p = people[int(i)]
        opts = ((wyniki.get(portal) or {}).get("osoby") or {}).get(str(i), {}).get("opcje") or []
        o = next((o for o in opts if key == f"{o.get('zycie')}_{o.get('pz')}"), opts[0] if opts else {})
        sl = slide(f"{D.NAZWY[portal]} - kalkulacja")
        opis = [f"{R.nazwa(p)}, {p['wiek']} lat", "", f"Składka: {R.money(o.get('skladka', 0))} / mies.", ""]
        if portal in ("warta", "vienna") and o:
            opis += [f"● Śmierć: {R.money(o['zycie'])}", f"● Poważne zachorowanie: {R.money(o['pz'])}"]
            if o.get("tu"):
                opis.append(f"● Uszczerbek NW: {R.money(o['tu'])}")
            if o.get("lata"):
                opis.append(f"● Okres ochrony: {o['lata']} lat")
        elif portal == "simplea":
            opis.append("● Zakres wg kalkulacji-szablonu Simplea")
        opis += ["", "Szczegóły na wycinku z kalkulacji ubezpieczyciela obok."]
        text(sl, Inches(0.25), Inches(0.75), Inches(3.4), Inches(3.5), "\n".join(opis), 11, False, TEKST)
        from PIL import Image
        with Image.open(png) as im:
            iw, ih = im.size
        x0, y0, maxw, maxh = Inches(3.85), Inches(0.75), Inches(5.95), Inches(4.25)
        scale = min(maxw / iw, maxh / ih)
        w, h = int(iw * scale), int(ih * scale)
        pic = sl.shapes.add_picture(str(png), int(x0 + (maxw - w) / 2), int(y0 + (maxh - h) / 2), w, h)
        pic.line.color.rgb = col(NAVY)
        pic.line.width = Pt(0.75)

    lh = wyniki.get("leadenhall") or {}
    if lh.get("status") == "ok" and lh.get("osoby"):
        sl = slide("Leadenhall - utrata dochodu", "Świadczenie miesięczne do 24 miesięcy (choroba i wypadek), karencja 30 dni")
        rows = [["Osoba", "Świadczenie / mies.", "Trwała niezdolność", "Składka roczna", "Składka / mies."]]
        for i, v in sorted(lh["osoby"].items(), key=lambda x: int(x[0])):
            for o in v.get("opcje", []):
                rows.append([R.nazwa(people[int(i)]), R.money(o["ttd"]), R.money(o["ptd"]), R.money(o["rocznie"]), R.money(o["skladka"])])
        table(sl, rows, Inches(0.25), Inches(1.05), Inches(9.4), [0.26, 0.19, 0.19, 0.18, 0.18], 10)

    if wzor is not None:  # slajd-wzór z ozdobami nie trafia do wyniku
        ids = prs.slides._sldIdLst
        first = list(ids)[0]
        prs.part.drop_rel(first.rId)
        ids.remove(first)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(path))
    return path
