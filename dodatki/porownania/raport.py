"""Propozycja dla klienta: PDF przewodni (obecna ochrona → proponowana, warianty, na co uważać, co dalej) + ZIP z załącznikami."""
import contextlib, datetime as dt, html, zipfile
from pathlib import Path

from . import rdzen as R

BORDO, GOLD, INK, MUT, LINE, SOFT = "#6b2337", "#b8924a", "#262220", "#7a7368", "#e6e0d6", "#f7f2ea"
NOTE = ("Dokument ma charakter informacyjny i nie jest ofertą w rozumieniu Kodeksu cywilnego. Przygotował go agent ubezpieczeniowy działający "
        "w imieniu i na rzecz zakładów ubezpieczeń, których produkty oferuje. Wiążące są ogólne warunki ubezpieczenia (OWU) i dokumenty "
        "zawarcia umowy. Składki oznaczone gwiazdką (*) są szacunkiem do potwierdzenia w kalkulatorze towarzystwa. Przed zawarciem umowy "
        "przeprowadzamy analizę Twoich potrzeb, a obecnej polisy nie wypowiadaj, dopóki nowa ochrona nie zostanie potwierdzona.")


def _fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    sets = [[Path("/System/Library/Fonts/Supplemental") / n for n in ("Arial.ttf", "Arial Bold.ttf")],
            [Path("/usr/share/fonts/truetype/dejavu") / n for n in ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")]]
    for paths in sets:
        if all(p.exists() for p in paths):
            with contextlib.suppress(Exception):
                for name, p in zip(("PorUbR", "PorUbB"), paths):
                    pdfmetrics.registerFont(TTFont(name, str(p)))
                return "PorUbR", "PorUbB"
    return "Helvetica", "Helvetica-Bold"


def _money(x, unit="zł"):
    """Kwota w PDF bez łamania linii w środku („1 380 zł” zawsze w jednym kawałku) — 2.45.20."""
    return R.money(x, unit).replace(" ", "\xa0")


def _amount(code, x):
    if R.KIND.get(code) == "flaga":
        return "tak" if x else "—"
    return _money(x, R.UNIT[R.KIND.get(code, "suma")]) if x else "—"


def build(case, variant, others, cards, out_dir, client="", advisor="", attachments=()):
    """→ (pdf, zip). case: dane polisy; variant: wybrany wariant; others: inne warianty; cards: {(firma,produkt): karta OWU}."""
    from reportlab.lib.colors import HexColor
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    reg, bold = _fonts()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    day = dt.date.today()
    slug = R.safe_name(client or "klient")
    pdf = out_dir / f"Porownanie_ochrony_{slug}_{day:%Y%m%d}.pdf"
    P = lambda t, s: Paragraph(t, s)
    st = {"t": ParagraphStyle("t", fontName=bold, fontSize=21, leading=26, textColor=HexColor(BORDO)),
          "s": ParagraphStyle("s", fontName=reg, fontSize=9.5, leading=13, textColor=HexColor(MUT), spaceAfter=10),
          "h": ParagraphStyle("h", fontName=bold, fontSize=13.5, leading=18, textColor=HexColor(BORDO), spaceBefore=12, spaceAfter=6),
          "p": ParagraphStyle("p", fontName=reg, fontSize=10, leading=14, textColor=HexColor(INK), spaceAfter=5),
          "c": ParagraphStyle("c", fontName=reg, fontSize=9, leading=12, textColor=HexColor(INK)),
          "cb": ParagraphStyle("cb", fontName=bold, fontSize=9, leading=12, textColor=HexColor(INK)),
          "box": ParagraphStyle("box", fontName=bold, fontSize=11.5, leading=16, textColor=HexColor(INK)),
          "n": ParagraphStyle("n", fontName=reg, fontSize=7.8, leading=10.5, textColor=HexColor(MUT), spaceBefore=10)}
    e = html.escape

    def table(rows, widths, head=True):
        t = Table(rows, colWidths=widths, repeatRows=1 if head else 0)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, HexColor(LINE)),
                               ("BACKGROUND", (0, 0), (-1, 0), HexColor(SOFT) if head else None), ("TOPPADDING", (0, 0), (-1, -1), 4),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 4)]))
        return t

    cur = float(case.get("skladka") or 0)
    story = [P("Porównanie Twojej ochrony", st["t"]),
             P(e(" · ".join(x for x in (f"Dla: {client}" if client else "", f"Przygotował(a): {advisor}" if advisor else "", f"{day:%d.%m.%Y}") if x)), st["s"])]
    head = (f"Obecnie płacisz <b>{_money(cur)}</b> miesięcznie. " if cur else "") + \
           f"Proponowany zestaw: <b>{_money(variant['skladka'])}{'*' if variant['szacunek'] else ''}</b> miesięcznie"
    if cur and variant["skladka"] < cur:
        head += f" — <b>{_money((cur - variant['skladka']) * 12)} mniej rocznie</b>, przy co najmniej takich samych sumach."
    elif cur:
        head += "."
    box = Table([[P(head, st["box"])]], colWidths=[174 * mm])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), HexColor(SOFT)), ("BOX", (0, 0), (-1, -1), 0.8, HexColor(GOLD)),
                             ("TOPPADDING", (0, 0), (-1, -1), 9), ("BOTTOMPADDING", (0, 0), (-1, -1), 9), ("LEFTPADDING", (0, 0), (-1, -1), 10)]))
    story += [box, Spacer(1, 6)]

    story.append(P("1. Twoja obecna polisa", st["h"]))
    what = " — ".join(x for x in (case.get("towarzystwo"), case.get("produkt")) if x)
    if what:
        story.append(P(e(what), st["p"]))
    rows = [[P("Ryzyko", st["cb"]), P("Suma", st["cb"])]]
    for code, suma in (case.get("ryzyka") or {}).items():
        rows.append([P(e(R.LABEL.get(code, code)), st["c"]), P(_amount(code, suma), st["c"])])
    story.append(table(rows, [120 * mm, 54 * mm]))

    story.append(P("2. Proponowana ochrona", st["h"]))
    kind = "Jedno towarzystwo" if len(variant["firmy"]) == 1 else f"Zestaw z {len(variant['firmy'])} towarzystw"
    story.append(P(e(f"{kind}: " + ", ".join(variant["produkty"])), st["p"]))
    rows = [[P(x, st["cb"]) for x in ("Ryzyko", "Masz teraz", "W propozycji", "Skąd")]]
    for ln in variant["linie"]:
        src = "; ".join(f"{p['firma']} {_money(p['suma'], R.UNIT[R.KIND.get(ln['ryzyko'], 'suma')]) if R.KIND.get(ln['ryzyko']) != 'flaga' else ''}".strip()
                        for p in ln["z"]) or ("—" if ln["brak"] else "")
        rows.append([P(e(R.LABEL.get(ln["ryzyko"], ln["ryzyko"])), st["c"]), P(_amount(ln["ryzyko"], ln["cel"] or 1 if R.KIND.get(ln["ryzyko"]) == "flaga" else ln["cel"]), st["c"]),
                     P(("<font color='#a23b3b'>brak</font>" if ln["brak"] else _amount(ln["ryzyko"], ln["pokryte"])), st["c"]), P(e(src), st["c"])])
    for code in variant.get("dodatkowo") or []:
        rows.append([P(e(R.LABEL.get(code, code)), st["c"]), P("—", st["c"]), P("w pakiecie", st["c"]), P("", st["c"])])
    story.append(table(rows, [62 * mm, 32 * mm, 32 * mm, 48 * mm]))
    rows = [[P(x, st["cb"]) for x in ("Produkt", "Składnik", "Suma", "Składka / mies.")]]
    for u in variant["skladniki"]:
        rows.append([P(e(f"{u['firma']} — {u['produkt']}".strip(" —")), st["c"]), P(e(u["nazwa"]) + (" (umowa podstawowa)" if u["podstawowa"] else ""), st["c"]),
                     P(_amount(u["ryzyko"], u["suma"]), st["c"]), P(_money(u["skladka"]) + ("*" if u["szacunek"] else ""), st["c"])])
    rows.append([P("", st["c"]), P("<b>Razem</b>", st["c"]), P("", st["c"]), P(f"<b>{_money(variant['skladka'])}{'*' if variant['szacunek'] else ''}</b>", st["c"])])
    story += [Spacer(1, 6), table(rows, [52 * mm, 62 * mm, 30 * mm, 30 * mm])]

    others = [v for v in others if not v["braki"]]                       # klientowi pokazuję tylko warianty z pełną ochroną
    if others:
        rows = [[P(x, st["cb"]) for x in ("Wariant", "Składka / mies.", "Uwagi")]]
        for v in others[:4]:
            note = "brakuje: " + ", ".join(R.LABEL[g].lower() for g in v["braki"]) if v["braki"] else "pełna ochrona"
            rows.append([P(e(", ".join(v["produkty"])), st["c"]), P(_money(v["skladka"]) + ("*" if v["szacunek"] else ""), st["c"]), P(e(note), st["c"])])
        story.append(KeepTogether([P("3. Inne możliwe warianty", st["h"]), table(rows, [92 * mm, 30 * mm, 52 * mm])]))

    warn = []
    for key in {(u["firma"], u["produkt"]) for u in variant["skladniki"]}:
        card = cards.get(key) or {}
        for code, info in (card.get("ryzyka") or {}).items():
            if not any(u["ryzyko"] == code for u in variant["skladniki"]):
                continue
            bits = []
            if info.get("karencja_dni"):
                bits.append(f"karencja {info['karencja_dni']} dni")
            bits += info.get("wylaczenia", [])[:3]
            if bits:
                warn.append(f"<b>{e(key[0])}</b> — {e(info.get('nazwa') or R.LABEL.get(code, code))}: {e('; '.join(bits))}")
        if card.get("ankieta_medyczna"):
            warn.append(f"<b>{e(key[0])}</b> — ankieta medyczna: {e(card['ankieta_medyczna'])}")
    if warn:
        story.append(P(f"{4 if others else 3}. Na co zwrócić uwagę", st["h"]))
        story += [P("• " + w, st["p"]) for w in warn[:14]]
    steps = ["Rozmowa o potrzebach (analiza potrzeb klienta) i potwierdzenie sum.", "Wypełnienie wniosków i ankiet medycznych w wybranych towarzystwach.",
             "Akceptacja wniosków przez towarzystwa — dopiero wtedy decyzja o obecnej polisie.", "Ustawienie płatności składek."]
    story.append(P(f"{(5 if others else 4) if warn else (4 if others else 3)}. Co dalej", st["h"]))
    story += [P(f"{i}. {e(s)}", st["p"]) for i, s in enumerate(steps, 1)]
    story.append(P(e(NOTE), st["n"]))

    def deco(cv, doc):
        cv.saveState()
        cv.setFillColor(HexColor(BORDO))
        cv.rect(0, A4[1] - 7 * mm, A4[0], 7 * mm, fill=1, stroke=0)
        cv.setFillColor(HexColor(GOLD))
        cv.rect(0, A4[1] - 8 * mm, A4[0], 1 * mm, fill=1, stroke=0)
        cv.setFont(reg, 7.5)
        cv.setFillColor(HexColor(MUT))
        cv.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Strona {doc.page}")
        cv.restoreState()

    SimpleDocTemplate(str(pdf), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm,
                      title="Porównanie ochrony", author=advisor or "Sebastian").build(story, onFirstPage=deco, onLaterPages=deco)
    zpath = pdf.with_suffix(".zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(pdf, pdf.name)
        seen = set()
        for label, path in attachments:
            p = Path(path)
            if p.is_file():
                name = f"zalaczniki/{R.safe_name(label)}{p.suffix.lower()}"
                if name not in seen:
                    seen.add(name)
                    z.write(p, name)
    return pdf, zpath
