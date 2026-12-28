"""Slajdy-gotowce (PPTX 16:9, do importu w Google Prezentacjach): zestawienie 3 wariantów, każdy wariant osobno (sumy vs analiza),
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

    # 2. zestawienie trzech wariantów
    budzet = float(dane.get("budzet") or 0)
    sl = slide("Trzy warianty ochrony", f"Budżet klienta: {R.money(budzet)} / mies." if budzet else "")
    cw, gap, top, ch = Inches(3.0), Inches(0.2), Inches(1.05), Inches(3.3)
    for n, p in enumerate(propozycje):
        x = Inches(0.4) + n * (cw + gap)
        box(sl, x, top, cw, ch, "FFFFFF", BLUE if p["najlepsza"] else "C9D6E3")
        box(sl, x, top, cw, Inches(0.32), BLUE if p["najlepsza"] else NAVY)
        text(sl, x, top + Inches(0.04), cw, Inches(0.28), (p.get("wariant") or p["kod"]).upper() + ("  ★ REKOMENDACJA" if p["najlepsza"] else ""),
             9, True, "FFFFFF", PP_ALIGN.CENTER, TYTUL)
        text(sl, x + Inches(0.15), top + Inches(0.4), cw - Inches(0.3), Inches(0.3), p["nazwa"], 9, True, NAVY, font=TYTUL)
        text(sl, x + Inches(0.15), top + Inches(0.7), cw - Inches(0.3), Inches(0.4), R.money(p["suma"]) + " / mies.", 17, True, TEKST, font=TYTUL)
        lines = []
        for c in p.get("pokrycie") or []:
            lines.append(c["kto"])
            lines += [f"   {n_.split(' ')[0]}: {R.money(c['ma'][k])}" for k, n_ in R.RYZYKA if c["cel"].get(k)]
        text(sl, x + Inches(0.15), top + Inches(1.15), cw - Inches(0.3), Inches(1.7), "\n".join(lines[:12]), 8, False, TEKST)
        foot = f"ochrona {p.get('procent', 0)}% sum z analizy" + (" + więcej" if p.get("ponad_analize") else "")
        if budzet:
            foot += ("\n✓ w budżecie" + (f", zostaje {R.money(p['roznica'])}" if p["roznica"] > 0.5 else "")) if p["miesci"] \
                else f"\n+{R.money(-p['roznica'])} ponad budżet"
        text(sl, x + Inches(0.15), top + ch - Inches(0.5), cw - Inches(0.3), Inches(0.45), foot, 8.5, True,
             "2F7A4F" if p["miesci"] else ("B06A00" if p.get("wariant") == "Rozszerzony" else "A23B3B"))

    # 3. każdy wariant: sumy wobec analizy + składki
    for p in propozycje:
        sl = slide(f"Wariant {p.get('wariant') or p['kod']} - {p['nazwa']}",
                   ("★ Rekomendacja — " + p.get("dlaczego", "")) if p["najlepsza"] else p.get("sens", ""))
        rows = [["Osoba / ubezpieczenie", "Choroby", "Uszczerbek", "Życie", "Składka / mies."]]
        for c in p.get("pokrycie") or []:
            rows.append([f"{c['kto']} — z analizy", *(R.money(c["cel"][k]) if c["cel"].get(k) else "—" for k in ("pz", "tu", "zycie")), ""])
            for l in [l for l in p["linie"] if l["osoba"] == c["osoba"]]:
                o = l["opcja"]
                if l["portal"] in ("warta", "vienna"):
                    vals = [R.money(o["pz"]), R.money(o.get("tu") or 0), R.money(o["zycie"])]
                elif l["portal"] == "leadenhall":
                    vals = ["", "", R.money(o["zycie"])]
                else:
                    sc = D.simplea_cover({}, o)
                    vals = [R.money(sc["pz"]) if sc["pz"] else "", R.money(sc["tu"]) if sc["tu"] else "wg szablonu",
                            R.money(sc["zycie"]) if sc["zycie"] else ""]
                rows.append(["   " + l["nazwa"], *vals, R.money(l["skladka"])])
        for e in p["dodatki"]:
            rows.append([f"{e['nazwa']} ({e['rodzaj']})", "", "", "", R.money(e["kwota"])])
        rows.append(["Razem" + (f" (budżet {R.money(budzet)})" if budzet else ""), "", "", "", R.money(p["suma"])])
        t = table(sl, rows, Inches(0.25), Inches(1.0), Inches(9.4), [0.36, 0.15, 0.15, 0.15, 0.19],
                  9 if len(rows) < 12 else 7.5, total=True)
        for i, r in enumerate(rows):
            if r[0].endswith("— z analizy"):
                for j in range(len(r)):
                    c = t.cell(i, j)
                    c.fill.fore_color.rgb = col(LIGHT)
                    c.text_frame.paragraphs[0].font.bold = True
                    c.text_frame.paragraphs[0].font.color.rgb = col(NAVY)
        dod = [f"{c['kto'].split(' ')[0]}: " + ", ".join(r["nazwa"] + (f" {r['kwota']}{r['jedn']}" if r["kwota"] else "") for r in c["dodatkowe"])
               for c in p.get("pokrycie") or [] if c["dodatkowe"]]
        if dod:
            y = Inches(1.0) + Inches(0.27) * len(rows) + Inches(0.12)
            text(sl, Inches(0.25), y, Inches(9.4), Inches(0.5), "Dodatkowe ryzyka z analizy (do dopisania w kalkulacji, szpital liczony w Vie na Życie): "
                 + " · ".join(dod), 8.5, False, SZARY)

    # 3b. co na to konkurencja (2.45.10): rekomendacja wobec drugiego towarzystwa — ta sama ochrona albo najwięcej, co się da
    best = next((p for p in propozycje if p.get("najlepsza") and p.get("rynek")), None)
    if best and any(r["inne"] for r in best["rynek"]):
        sprawdzone = ", ".join(D.KROTKO[x] for x in ("warta", "vienna", "simplea", "leadenhall")
                               if (wyniki.get(x) or {}).get("status") == "ok")
        sl = slide("Porównanie rynku - dlaczego " + best["nazwa"],
                   f"Policzyliśmy tę samą ochronę w: {sprawdzone}. Poniżej rekomendacja i najlepsze, co dało się zrobić gdzie indziej.")
        rows = [["Osoba / towarzystwo", "Choroby", "Uszczerbek", "Życie", "Ochrona", "Składka / mies.", "Wobec rekomendacji"]]
        marks = []
        for r in best["rynek"]:
            rows.append([f"{r['kto']} — z analizy", *(R.money(r["cel"][k]) if r["cel"].get(k) else "—" for k in ("pz", "tu", "zycie")),
                         "100%", "", ""])
            marks.append(len(rows) - 1)
            w = r["wybrane"]
            rows.append(["   ★ " + w["nazwa"], *(R.money(w["ma"][k]) for k in ("pz", "tu", "zycie")), f"{w['procent']}%",
                         R.money(w["skladka"]), "rekomendacja"])
            for x in r["inne"]:
                if "skladka" not in x:
                    rows.append(["   " + x["nazwa"], "", "", "", "", "", x["uwaga"]])
                    continue
                rows.append(["   " + x["nazwa"], *(R.money(x["ma"][k]) for k in ("pz", "tu", "zycie")), f"{x['procent']}%",
                             R.money(x["skladka"]), x["uwaga"]])
        t = table(sl, rows, Inches(0.25), Inches(1.05), Inches(9.4), [0.25, 0.11, 0.11, 0.11, 0.08, 0.12, 0.22],
                  8.5 if len(rows) < 12 else 7.5)
        for i in marks:
            for j in range(len(rows[0])):
                c = t.cell(i, j)
                c.fill.fore_color.rgb = col(LIGHT)
                c.text_frame.paragraphs[0].font.bold = True
                c.text_frame.paragraphs[0].font.color.rgb = col(NAVY)

    # 4. wycinki z kalkulacji (2.45.6): jedna polisa — opis z lewej, wycinek z prawej; kilka polis w wariancie (2–4) — wszystkie
    #    wycinki danej osoby na JEDNYM slajdzie obok siebie (Leadenhall bez PDF — ramka z sumą, okresem i składką).
    from PIL import Image
    pngs = {(portal, str(i), key): png for (portal, i, key), png in wycinki}

    def opis_opcji(portal, o):
        out = []
        if portal in ("warta", "vienna") and o:
            out += [f"● Choroby (poważne zachorowanie{', ' + o['pz_wariant_nazwa'] if portal == 'vienna' and o.get('pz_wariant_nazwa') else ''}): {R.money(o['pz'])}"]
            if portal == "vienna":                              # 2.59: nowotwór to osobna umowa NZ — nie część PZ
                out.append(f"● Nowotwór (osobna umowa): {R.money(o['nz'])}" + (f" — {R.money(o['skladka_nz'])}/mies." if o.get("skladka_nz") else "")
                           if o.get("nz") else "● Nowotwór: nie obejmuje")
            if o.get("tu"):
                out.append(f"● Uszczerbek NW: {R.money(o['tu'])}")
            out.append(f"● Życie: {R.money(o['zycie'])}")
            if o.get("szpital"):
                out.append(f"● Pobyt w szpitalu: {R.money(o['szpital'])} / dzień")
            if o.get("lata"):
                out.append(f"● Okres ochrony: {o['lata']} lat")
        elif portal in ("simplea", "leadenhall"):
            out.append("● " + D.describe(portal, o))
        return out

    def obraz(sl, png, x0, y0, maxw, maxh):
        with Image.open(png) as im:
            iw, ih = im.size
        scale = min(maxw / iw, maxh / ih)
        w, h = int(iw * scale), int(ih * scale)
        pic = sl.shapes.add_picture(str(png), int(x0 + (maxw - w) / 2), int(y0 + (maxh - h) / 2), w, h)
        pic.line.color.rgb = col(NAVY)
        pic.line.width = Pt(0.75)

    shown = set()
    for prop in propozycje:
        for i in sorted({str(l["osoba"]) for l in prop["linie"]}, key=int):
            per = people[int(i)]
            items = []
            for l in [l for l in prop["linie"] if str(l["osoba"]) == i]:
                png = pngs.get((l["portal"], i, D.key(l)))
                if png or l["portal"] == "leadenhall":
                    items.append((l["portal"], l["opcja"], png, l["skladka"]))
            sig = (i, tuple((pt, str(pn), round(sk, 2)) for pt, _, pn, sk in items))
            if not items or sig in shown:
                continue
            shown.add(sig)
            wariant = prop.get("wariant") or prop["kod"]
            if len(items) == 1 and items[0][2]:
                portal, o, png, sk = items[0]
                sl = slide(f"{D.NAZWY[portal]} - kalkulacja", f"Wariant {wariant}")
                opis = [f"{R.nazwa(per)}, {per['wiek']} lat", "", f"Składka: {R.money(sk)} / mies.", ""] + opis_opcji(portal, o)
                opis += ["", "Szczegóły na wycinku z kalkulacji ubezpieczyciela obok."]
                text(sl, Inches(0.25), Inches(1.05), Inches(3.4), Inches(3.5), "\n".join(opis), 11, False, TEKST)
                obraz(sl, png, Inches(3.85), Inches(1.05), Inches(5.9), Inches(4.05))
                continue
            razem = sum(x[3] for x in items)
            sl = slide(f"Wariant {wariant} - " + " + ".join(D.KROTKO[x[0]] for x in items),
                       f"{R.nazwa(per)}, {per['wiek']} lat — łącznie {R.money(razem)} / mies.")
            n = len(items)
            cols, rows_ = (n, 1) if n <= 3 else (2, (n + 1) // 2)
            X0, Y0, W, H, gap = Inches(0.25), Inches(1.02), Inches(9.5), Inches(4.13), Inches(0.12)
            cw, chh = (W - gap * (cols - 1)) / cols, (H - gap * (rows_ - 1)) / rows_
            for k, (portal, o, png, sk) in enumerate(items):
                x, y = int(X0 + (k % cols) * (cw + gap)), int(Y0 + (k // cols) * (chh + gap))
                text(sl, x, y, int(cw), Inches(0.28), f"{D.KROTKO[portal]} — {R.money(sk)} / mies.", 9.5, True, NAVY)
                if png:
                    obraz(sl, png, x, y + Inches(0.3), int(cw), int(chh - Inches(0.3)))
                else:
                    box(sl, x, y + Inches(0.3), int(cw), int(min(chh - Inches(0.3), Inches(1.6))), fill=LIGHT, line=NAVY)
                    text(sl, x + Inches(0.12), y + Inches(0.4), int(cw - Inches(0.24)), Inches(1.4),
                         "\n".join(opis_opcji(portal, o) + [f"● Składka: {R.money(sk)} / mies."]), 9.5, False, TEKST)

    lh = wyniki.get("leadenhall") or {}
    if lh.get("status") == "ok" and any((v.get("opcje") or []) for v in (lh.get("osoby") or {}).values()):
        sl = slide("Leadenhall SquareLife - ubezpieczenie na życie", "Dokładka na wypadek śmierci; składka miesięczna z opłatą, stała przez cały okres")
        rows = [["Osoba", "Suma na życie", "Okres", "Składka / mies."]]
        for i, v in sorted(lh["osoby"].items(), key=lambda x: int(x[0])):
            for o in v.get("opcje", []):
                rows.append([R.nazwa(people[int(i)]), R.money(o["zycie"]), f"{o.get('lata', '')} lat", R.money(o["skladka"])])
        table(sl, rows, Inches(0.25), Inches(1.05), Inches(9.4), [0.34, 0.24, 0.16, 0.26], 10)

    if wzor is not None:  # slajd-wzór z ozdobami nie trafia do wyniku
        ids = prs.slides._sldIdLst
        first = list(ids)[0]
        prs.part.drop_rel(first.rId)
        ids.remove(first)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(path))
    return path
