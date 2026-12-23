"""Prezentacja planu finansowego (PPTX 16:9, do importu w Google Prezentacjach) — układ planów inPartners (wzór: plan
„Katarzyna i Wojciech”): list na początek, tytuł, spis treści, priorytety, budżet, żelazna rezerwa, polisa, oszczędności,
cele finansowe, majątek inwestycyjny i Vienna Kapitalna Przyszłość Pro, kąsek i OKI (po teście adekwatności), inwestycje
jednorazowe z ofert, podsumowanie, harmonogram, serwis i decyzja. Styl i ozdoby z szablonu Kalkulatora (szablon_partners.pptx)."""
import copy, datetime as dt
from pathlib import Path

from . import obliczenia as O

zl = O.zl
SZABLON = Path(__file__).resolve().parents[1] / "kalkulacje" / "szablon_partners.pptx"
NAVY, BLUE, LIGHT, ALT, TEKST, SZARY, GOLD = "11468C", "0070C0", "E0F6FC", "F3F9FD", "222222", "6B7785", "B8924A"
TYTUL, TRESC = "Montserrat", "Open Sans"

SPIS = ["Priorytety i budżet", "Żelazna rezerwa", "Zabezpieczenie zdrowia i życia", "Oszczędności", "Cele finansowe",
        "Majątek inwestycyjny", "Podsumowanie planu", "Harmonogram wdrożenia", "Serwis i opieka", "Decyzja"]
PRIORYTETY = [("1. Żelazna rezerwa", "Pieniądze na nieprzewidziane sytuacje — 6 miesięcy wydatków, zawsze dostępne."),
              ("2. Zabezpieczenie", "Ochrona dochodu i rodziny na wypadek choroby, wypadku lub śmierci."),
              ("3. Oszczędności", "Odkładanie na bliskie wydatki, żeby nie sięgać po rezerwę ani kredyt."),
              ("4. Inwestycje", "Systematyczne budowanie majątku na cele długoterminowe i emeryturę.")]
POLISA_ZALOZENIA = [("Ryzyko", "Założenie w planie"), ("Śmierć", "Spłata zobowiązań + kilka lat dochodu dla rodziny"),
                    ("Poważne zachorowanie", "Rok–dwa dochodu na leczenie i rekonwalescencję"),
                    ("Uszczerbek / NNW", "Pokrycie kosztów leczenia i rehabilitacji po wypadku"),
                    ("Niezdolność do pracy", "Zastąpienie dochodu, gdy nie można pracować"),
                    ("Szpital / operacje", "Dodatkowa gotówka w czasie leczenia"),
                    ("Składka", "Do ok. 5–8% dochodu, bez uszczuplania rezerwy")]


def build(ctx, out, dane, insurance=None, offers=None, dzis=None):
    from dodatki.kalkulacje import slajdy as KS
    KS.ensure_pptx()
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    from pptx.util import Emu, Inches, Pt

    st = dict(ctx.settings())
    col = lambda h: RGBColor.from_string(h)  # noqa: E731
    if SZABLON.exists():
        prs = Presentation(str(SZABLON))
        wzor = prs.slides[0]
        blank = wzor.slide_layout
    else:
        prs = Presentation()
        prs.slide_width, prs.slide_height = Inches(10), Inches(5.625)
        wzor, blank = None, prs.slide_layouts[6]
    H = prs.slide_height
    dzis = dzis or dt.date.today()
    klient = dane.get("klient") or "Klient"
    planer = st.get("planer") or ""
    stopka = f"Plan finansowy · {klient} · {dzis.strftime('%d.%m.%Y')} · {planer}"

    def ozdoby(sl):
        if wzor is None:
            return
        for sh in wzor.shapes:
            el = copy.deepcopy(sh._element)
            for blip in el.xpath(".//a:blip"):
                ns = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
                blip.set(ns, sl.part.relate_to(wzor.part.related_part(blip.get(ns)), RT.IMAGE))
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

    def section(title, sub=""):
        sl = prs.slides.add_slide(blank)
        ozdoby(sl)
        text(sl, Inches(0.8), Inches(2.0), Inches(8.4), Inches(0.7), title.upper(), 28, True, NAVY, font=TYTUL)
        box(sl, Inches(0.82), Inches(2.75), Inches(1.6), Emu(38100), BLUE)
        if sub:
            text(sl, Inches(0.8), Inches(2.9), Inches(8.4), Inches(0.8), sub, 13, False, SZARY)
        return sl

    def table(sl, rows, x, y, w, widths, size=9, head=True, total=False, rh=0.27):
        t = sl.shapes.add_table(len(rows), len(rows[0]), x, y, w, Inches(rh) * len(rows)).table
        for j, frac in enumerate(widths):
            t.columns[j].width = int(w * frac)
        for i, row in enumerate(rows):
            t.rows[i].height = Inches(rh)
            for j, v in enumerate(row):
                c = t.cell(i, j)
                c.text = str(v)
                c.margin_top = c.margin_bottom = Inches(0.02)
                c.vertical_anchor = MSO_ANCHOR.MIDDLE
                p = c.text_frame.paragraphs[0]
                p.font.size, p.font.name = Pt(size), TRESC
                p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT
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

    def tile(sl, x, y, w, h, head, value, note="", fill=LIGHT):
        box(sl, x, y, w, h, fill)
        text(sl, x + Inches(0.12), y + Inches(0.08), w - Inches(0.24), Inches(0.3), head.upper(), 9, True, NAVY, font=TYTUL)
        text(sl, x + Inches(0.12), y + Inches(0.38), w - Inches(0.24), Inches(0.45), value, 18, True, BLUE, font=TYTUL)
        if note:
            text(sl, x + Inches(0.12), y + Inches(0.85), w - Inches(0.24), h - Inches(0.9), note, 9, False, TEKST)

    def bullets(sl, x, y, w, h, items, size=11):
        return text(sl, x, y, w, h, "\n".join(f"•  {i}" for i in items if i), size)

    prz = dane.get("przeznaczam") or {}
    dysp = float(dane.get("do_dyspozycji") or sum(float(v or 0) for v in prz.values()))
    rz = O.rezerwa(dane)
    rows_cele, tot = O.cele(dane, st)
    kp = O.kpp(dane, st)
    test = dane.get("test") or {}

    # 1. list „Na początek”
    sl = slide("Na początek")
    lst = (dane.get("list") or "").strip() or (
        f"Ten plan powstał na podstawie naszej rozmowy i Waszej analizy finansowej. Pokazuje, jak krok po kroku zbudować "
        f"spokój finansowy: najpierw fundament — żelazną rezerwę i zabezpieczenie — a potem cele, na których Wam zależy.\n"
        f"Decyzje należą do Was. Moją rolą jest pilnować, żeby plan działał i był aktualny.\n{planer.split()[0] if planer else ''}")
    text(sl, Inches(0.5), Inches(0.75), Inches(5.3), Inches(3.9), lst, 11)
    box(sl, Inches(6.1), Inches(0.8), Inches(3.5), Inches(3.8), LIGHT)
    text(sl, Inches(6.25), Inches(0.9), Inches(3.2), Inches(0.5), f"CO ROBIMY Z {zl(dysp).upper()} MIESIĘCZNIE", 11, True, NAVY, font=TYTUL)
    lines = [(f"{zl(prz.get('rezerwa'))}", f"rezerwa — do {zl(rz['cel'])}" if rz["cel"] else "rezerwa"),
             (f"{zl(prz.get('zabezpieczenie'))}", "zabezpieczenie (polisa)"),
             (f"{zl(prz.get('oszczednosci'))}", "oszczędności"), (f"{zl(prz.get('inwestycje'))}", "inwestycje")]
    for n, (a, b) in enumerate(lines):
        y = Inches(1.5 + n * 0.75)
        text(sl, Inches(6.25), y, Inches(1.4), Inches(0.4), a, 16, True, BLUE, font=TYTUL)
        text(sl, Inches(7.65), y + Inches(0.05), Inches(1.9), Inches(0.6), b, 10)

    # 2. tytuł
    sl = prs.slides.add_slide(blank)
    ozdoby(sl)
    text(sl, Inches(0.8), Inches(1.45), Inches(8.4), Inches(0.7), "PLAN FINANSOWY", 32, True, NAVY, font=TYTUL)
    box(sl, Inches(0.82), Inches(2.2), Inches(1.6), Emu(38100), BLUE)
    text(sl, Inches(0.8), Inches(2.35), Inches(8.4), Inches(0.6), klient, 20, False, TEKST, font=TYTUL)
    text(sl, Inches(0.8), Inches(3.3), Inches(8.4), Inches(0.9),
         f"PLANER FINANSOWY\n{planer}\n{st.get('planer_licencja') or ''}", 11, False, SZARY)
    text(sl, Inches(0.8), Inches(4.35), Inches(4), Inches(0.3), dzis.strftime("%d.%m.%Y"), 10, False, SZARY)

    # 3. spis treści
    sl = slide("Spis treści")
    for n, s in enumerate(SPIS):
        x, y = Inches(0.6 + (n // 5) * 4.6), Inches(0.95 + (n % 5) * 0.72)
        text(sl, x, y, Inches(0.6), Inches(0.5), f"{n + 1:02d}", 20, True, BLUE, font=TYTUL)
        text(sl, x + Inches(0.75), y + Inches(0.1), Inches(3.6), Inches(0.5), s, 13, False, TEKST)

    # 4. priorytety + sytuacja
    sl = slide("Priorytety", "Kolejność ma znaczenie — każdy kolejny krok stoi na poprzednim.")
    for n, (h, d) in enumerate(PRIORYTETY):
        tile(sl, Inches(0.4 + n * 2.33), Inches(1.1), Inches(2.18), Inches(1.6), h, "", d)
    sit = [("Dochody", zl(dane.get("dochod"))), ("Wydatki", zl(dane.get("wydatki"))), ("Saldo", zl(dane.get("saldo"))),
           ("Do dyspozycji w planie", zl(dysp))]
    table(sl, [("Sytuacja miesięczna", "Kwota")] + sit, Inches(0.4), Inches(3.0), Inches(4.4), [0.6, 0.4], 10)
    if dane.get("uwagi"):
        text(sl, Inches(5.1), Inches(2.95), Inches(4.5), Inches(0.3), "NA CO ZWRACAMY UWAGĘ", 10, True, NAVY, font=TYTUL)
        bullets(sl, Inches(5.1), Inches(3.25), Inches(4.5), Inches(1.6), dane["uwagi"][:4], 9)

    # 5. zarządzanie budżetem
    sl = slide("Zarządzanie budżetem", "Model bazowy podziału dochodu — punkt odniesienia, nie sztywna reguła.")
    model = [("Rezerwa i oszczędności", "10%"), ("Zabezpieczenie i inwestycje", "20%"), ("Przyjemności i rozwój", "30%"),
             ("Wydatki stałe i życie", "40–60%")]
    for n, (h, p) in enumerate(model):
        tile(sl, Inches(0.4 + n * 2.33), Inches(1.1), Inches(2.18), Inches(1.15), h, p)
    if dane.get("wydatki_lista"):
        wl = sorted(dane["wydatki_lista"], key=lambda x: -float(x.get("kwota") or 0))[:9]
        table(sl, [("Wydatki z analizy", "Kwota / mies.")] + [(w["nazwa"], zl(w["kwota"])) for w in wl]
              + [("Razem", zl(dane.get("wydatki")))], Inches(0.4), Inches(2.45), Inches(5.2), [0.65, 0.35], 8, total=True, rh=0.21)
    text(sl, Inches(5.9), Inches(2.5), Inches(3.7), Inches(2.2),
         "Zasada planu: najpierw płacimy sobie — kwoty planu przelewamy zaraz po wypłacie, na osobne rachunki. "
         "Żyjemy za to, co zostaje.", 11)

    # 6. żelazna rezerwa
    section("Żelazna rezerwa", "Fundament planu — spokój na wypadek utraty dochodu, awarii czy nagłego wydatku.")
    sl = slide("Żelazna rezerwa", f"Rezerwa = {int(float(st.get('rezerwa_krotnosc', 6) or 6))} × miesięczne wydatki")
    tile(sl, Inches(0.4), Inches(1.1), Inches(2.9), Inches(1.5), "Poziom aktualny", zl(rz["ma"]),
         f"to ok. {rz['krotnosc']} mies. wydatków" if rz["krotnosc"] else "")
    tile(sl, Inches(3.5), Inches(1.1), Inches(2.9), Inches(1.5), "Poziom optymalny", zl(rz["cel"]), "6 miesięcy wydatków")
    tile(sl, Inches(6.6), Inches(1.1), Inches(2.9), Inches(1.5), "Odkładamy miesięcznie", zl(rz["mies"]),
         f"cel osiągniemy w ok. {rz['miesiecy']} mies." if rz["miesiecy"] else "")
    bullets(sl, Inches(0.5), Inches(2.9), Inches(9), Inches(1.8), [
        "Rezerwa leży na osobnym, oprocentowanym rachunku oszczędnościowym lub lokacie — dostępna w 1–2 dni.",
        "Nie inwestujemy jej i nie traktujemy jako oszczędności na zakupy.",
        "Gdy rezerwa się uzupełni, kwota z planu przechodzi na oszczędności i inwestycje.",
        "Jeśli z niej skorzystamy — najpierw ją odbudowujemy."], 11)

    # 7. zabezpieczenie
    section("Zabezpieczenie zdrowia i życia", "Polisa chroni dochód — najcenniejsze, co macie.")
    sl = slide("Polisa — zestawienie założeń")
    table(sl, POLISA_ZALOZENIA, Inches(0.4), Inches(0.95), Inches(5.6), [0.35, 0.65], 9, rh=0.36)
    zc = dane.get("zabezpieczenie_cele") or []
    if zc:
        table(sl, [("Osoba", "Śmierć", "Choroby", "Uszczerbek")] +
              [(z["osoba"] or "—", zl(z["zgon"]), zl(z["choroby"]), zl(z["uszczerbek"])) for z in zc[:4]],
              Inches(6.2), Inches(0.95), Inches(3.4), [0.31, 0.23, 0.23, 0.23], 8)
        text(sl, Inches(6.2), Inches(0.95) + Inches(0.27) * (len(zc[:4]) + 1) + Inches(0.05), Inches(3.4), Inches(0.4),
             "Sumy docelowe z analizy", 8, False, SZARY)
    if dane.get("polisy_posiadane"):
        text(sl, Inches(6.2), Inches(2.8), Inches(3.4), Inches(0.3), "CO JUŻ MACIE", 10, True, NAVY, font=TYTUL)
        text(sl, Inches(6.2), Inches(3.1), Inches(3.4), Inches(1.6), dane["polisy_posiadane"][:400], 9)
    props = (insurance or {}).get("propozycje") or []
    for p in props:
        wariant = (p.get("wariant") or p.get("kod") or "Wariant")
        sl = slide(f"{wariant}: {p.get('nazwa', '')} = {zl(p.get('suma'))}/mies.", ("★ Rekomendacja — " + p.get("dlaczego", ""))
                   if p.get("najlepsza") else p.get("sens", ""))
        rows = [("Osoba", "Towarzystwo", "Zakres", "Składka / mies.")]
        for ln in (p.get("linie") or [])[:10]:
            rows.append((str(ln.get("kto") or "")[:28], str(ln.get("nazwa") or ""), str(ln.get("opis") or "")[:80], zl(ln.get("skladka"))))
        for e in (p.get("dodatki") or [])[:3]:
            rows.append(("", str(e.get("nazwa") or ""), str(e.get("rodzaj") or ""), zl(e.get("kwota"))))
        rows.append(("Razem", "", "", zl(p.get("suma"))))
        table(sl, rows, Inches(0.3), Inches(1.05), Inches(9.4), [0.18, 0.17, 0.5, 0.15], 8, total=True, rh=0.3)
        if p.get("procent"):
            text(sl, Inches(0.3), H - Inches(0.85), Inches(9.4), Inches(0.3), f"Pokrycie potrzeb z analizy: {p['procent']}%", 9, False, SZARY)
    if not props:
        sl = slide("Propozycja ochrony", "Do uzupełnienia: wybierz kalkulację z Kalkulatora ubezpieczeń przy planie.")
        text(sl, Inches(0.5), Inches(1.2), Inches(9), Inches(1),
             f"Budżet na zabezpieczenie w planie: {zl(prz.get('zabezpieczenie'))} miesięcznie.", 14, True, BLUE, font=TYTUL)

    # 8. oszczędności
    section("Oszczędności", "Na bliskie wydatki — żeby nie sięgać po rezerwę ani kredyt.")
    sl = slide(f"Oszczędności na… {zl(prz.get('oszczednosci'))}/mies.")
    krotkie = [c for c in dane.get("cele") or [] if int(c.get("miesiace") or 0) and int(c.get("miesiace")) <= 36]
    bullets(sl, Inches(0.5), Inches(1.1), Inches(5.2), Inches(3.4), [f"{c['nazwa']} — {zl(c['kwota'])}" + (
        f" za {c['miesiace']} mies." if c.get("miesiace") else "") for c in krotkie] or [
        "Wakacje, prezenty, ubezpieczenie auta, remonty — wydatki, które wiemy, że przyjdą."], 12)
    tile(sl, Inches(6.1), Inches(1.1), Inches(3.4), Inches(1.6), "Miesięcznie", zl(prz.get("oszczednosci")),
         "Osobny rachunek oszczędnościowy, przelew stały po wypłacie.")
    tile(sl, Inches(6.1), Inches(2.9), Inches(3.4), Inches(1.6), "Po roku", zl(float(prz.get("oszczednosci") or 0) * 12),
         "bez odsetek — z oprocentowaniem więcej")

    # 9. cele finansowe
    section("Cele finansowe", "Każde marzenie ma cenę i termin — wtedy staje się planem.")
    sl = slide("Cele finansowe", "Ile miesięcznie odkładać bez inwestowania, a ile przy przykładowej stopie zwrotu")
    rows = [("Cel", "Wymagana", "Posiadana", "Termin", "Oszczędzać", "Inwestować", "Stopa")]
    for c in rows_cele[:9]:
        rows.append((c["nazwa"][:48], zl(c["kwota"]), zl(c.get("posiadane") or 0), f"{c['miesiace']} mies.",
                     zl(c["oszczedzac"]), zl(c["inwestowac"]), f"{c['stopa']:g}%"))
    rows.append(("Razem miesięcznie", zl(tot["kwota"]), "", "", zl(tot["oszczedzac"]), zl(tot["inwestowac"]), ""))
    table(sl, rows, Inches(0.3), Inches(1.0), Inches(9.4), [0.32, 0.12, 0.11, 0.1, 0.12, 0.12, 0.11], 8, total=True, rh=0.25)
    text(sl, Inches(0.3), H - Inches(0.85), Inches(9.4), Inches(0.35),
         f"Dzięki inwestowaniu miesięcznie potrzeba o {zl(tot['roznica'])} mniej. Stopy zwrotu są przykładowe, nie gwarantowane.",
         9, False, SZARY)

    # 10. majątek inwestycyjny + KPP
    section("Majątek inwestycyjny", "Czas i systematyczność pracują za Was.")
    sl = slide("Dywersyfikacja", "Nie wkładamy wszystkich jajek do jednego koszyka")
    for n, (h, d) in enumerate([("Część gwarantowana", "Ochrona kapitału i pewny wynik na koniec umowy."),
                                ("Fundusze", "Wzrost w długim terminie — akcje, obligacje, rynki świata."),
                                ("Nieruchomości", "Majątek realny i dochód z najmu."),
                                ("Ulgi podatkowe", "IKE i IKZE — zysk bez podatku Belki, ulga w PIT.")]):
        tile(sl, Inches(0.4 + n * 2.33), Inches(1.1), Inches(2.18), Inches(1.9), h, "", d)
    if dane.get("majatek"):
        table(sl, [("Majątek dziś", "Wartość")] + [(m["nazwa"], zl(m["kwota"])) for m in dane["majatek"][:5]],
              Inches(0.4), Inches(3.2), Inches(4.4), [0.6, 0.4], 9)
    if kp:
        sl = slide(f"Vienna Kapitalna Przyszłość Pro {zl(kp['kwota'])}/mies.", "Regularne budowanie kapitału z gwarancją części wpłat")
        bullets(sl, Inches(0.5), Inches(1.1), Inches(5.0), Inches(3.4), [
            "Umowa na " + f"{kp['lata']} lat — składka dzielona na dwie umowy.",
            "Umowa podstawowa: gwarancja zwrotu wpłaconych składek na koniec umowy + udział w zysku.",
            "Umowa dodatkowa: fundusze inwestycyjne do wyboru — wyższy potencjał zysku.",
            "Część inwestycyjna na " + " i ".join(kp["rachunki"]) + (" — z ulgą podatkową." if "IKE" in kp["rachunki"] or "IKZE" in kp["rachunki"] else "."),
            "Ochrona na życie w umowie — kapitał trafia do bliskich."], 11)
        tile(sl, Inches(6.0), Inches(1.1), Inches(3.5), Inches(1.5), "Składka miesięcznie", zl(kp["kwota"]), f"przez {kp['lata']} lat")
        tile(sl, Inches(6.0), Inches(2.8), Inches(3.5), Inches(1.5), "Wpłacone łącznie", zl(kp["kwota"] * 12 * kp["lata"]))
        sl = slide("Składka dzielona na dwie umowy")
        tile(sl, Inches(0.4), Inches(1.0), Inches(4.4), Inches(1.2), "Umowa podstawowa", f"{zl(kp['podstawowa'])}/mies.", "gwarancja + udział w zysku")
        tile(sl, Inches(5.1), Inches(1.0), Inches(4.4), Inches(1.2), "Umowa inwestycyjna", f"{zl(kp['inwestycyjna'])}/mies.", "fundusze inwestycyjne")
        rows = [("Umowa podstawowa", "Kwota"), ("Wpłacone składki", zl(kp["wplaty"])),
                (f"Gwarantowana ({kp['gwarancja_proc']}% wpłat po {kp['lata']} latach)", zl(kp["gwarantowana"])),
                ("Udział w zysku (scenariusz umiarkowany)" + (" — szacunek Sebastiana; dokładnie: wgraj ofertę z Salsy" if kp["zysk_szacunek"] else " — z oferty Vienny"),
                 zl(kp["zysk"])), ("Razem na koniec umowy podstawowej", zl(kp["gwarantowana"] + kp["zysk"]))]
        table(sl, rows, Inches(0.4), Inches(2.4), Inches(5.6), [0.72, 0.28], 9, total=True, rh=0.3)
        table(sl, [("Okres", "Gwarancja")] + [(f"{y} lat", f"{p}%") for y, p in O.KPP_GWARANCJA],
              Inches(6.3), Inches(2.4), Inches(3.2), [0.5, 0.5], 9, rh=0.3)
        sl = slide("Część inwestycyjna — IKE, IKZE i fundusze", f"{zl(kp['inwestycyjna'])}/mies. — po opłatach {zl(kp['netto'])} na rachunki")
        rows = [("Rachunek", "Miesięcznie")] + [(n, zl(v)) for n, v in kp["podzial"].items() if v or n != "Subkonto"]
        rows.append(("Opłata obsługowa + za ryzyko", zl(kp["oplaty"])))
        table(sl, rows, Inches(0.4), Inches(1.05), Inches(4.2), [0.6, 0.4], 10, rh=0.32)
        if kp["scenariusze"]:
            rows = [("Scenariusz (stopa roczna)", f"Po {kp['lata']} latach")]
            names = ["ostrożny", "umiarkowany", "dynamiczny", "bardzo dynamiczny"]
            for n, sc in enumerate(kp["scenariusze"][:4]):
                rows.append((f"{names[n] if n < len(names) else ''} — {sc['stopa']:g}%", zl(sc["wartosc"])))
            rows.append(("Wpłacone na rachunki", zl(kp["netto"] * 12 * kp["lata"])))
            table(sl, rows, Inches(4.9), Inches(1.05), Inches(4.7), [0.62, 0.38], 10, rh=0.32)
        text(sl, Inches(0.4), H - Inches(1.05), Inches(9.2), Inches(0.6),
             "Scenariusze to symulacja Sebastiana na przykładowych stopach zwrotu odpowiadających historycznym wynikom funduszy "
             "o różnym poziomie ryzyka — nie są gwarancją ani prognozą. Wynik części inwestycyjnej zależy od rynków; "
             "opłaty według Karty Produktu i OWU Vienna Life.", 8, False, SZARY)
        for png in (dane.get("kpp") or {}).get("strony_oferty") or []:
            if Path(png).is_file():
                sl = slide("Kalkulacja Vienna Life — Kapitalna Przyszłość Pro")
                from PIL import Image
                with Image.open(png) as im:
                    w, h = im.size
                maxw, maxh = Inches(9.2), H - Inches(1.45)
                sc = min(maxw / w, maxh / h)
                sl.shapes.add_picture(png, int((prs.slide_width - w * sc) / 2), Inches(0.75), int(w * sc), int(h * sc))

    # 11. kąsek / OKI — tylko po teście adekwatności
    if test.get("zdany"):
        sl = slide("Kąsek — Conseq", f"Test adekwatności zdany" + (f": {test.get('poziom')}" if test.get("poziom") else ""))
        bullets(sl, Inches(0.5), Inches(1.1), Inches(9), Inches(3.2), [
            "Rachunek inwestycyjny Conseq — fundusze dobrane do Waszego poziomu wiedzy i doświadczenia.",
            "Wpłaty regularne lub jednorazowe, dostęp do środków w każdej chwili.",
            "Dopełnienie KPP: większa elastyczność i potencjał wzrostu.",
            f"Skarbiec OKI (Osobiste Konto Inwestycyjne) — w ofercie od {st.get('oki_od') or '2027'}, przedstawimy osobno."], 12)

    # 12. inwestycje jednorazowe i kredyt
    kap = float(dane.get("kapital_start") or 0)
    if kap or dane.get("kredyt") or offers:
        sl = slide("Inwestycje jednorazowe", (f"Kapitał na start: {zl(kap)}" if kap else "") +
                   (" · gotowość na finansowanie kredytem" + (f" do {zl(dane.get('kredyt_rata'))} raty/mies." if dane.get("kredyt_rata") else "")
                    if dane.get("kredyt") else ""))
        if offers:
            rows = [("Oferta", "Cena", "Najem / mies.", "Stopa zwrotu")]
            for o in offers[:9]:
                rows.append((f"{o['nazwa']}{(' · ' + o['lokalizacja']) if o.get('lokalizacja') and o['lokalizacja'] not in o['nazwa'] else ''}"[:70], zl(o["cena"]),
                             zl(o["wynajem"]) if o.get("wynajem") else "—", f"{o['zysk_proc']:g}%" if o.get("zysk_proc") else "—"))
            table(sl, rows, Inches(0.4), Inches(1.05), Inches(9.2), [0.5, 0.17, 0.17, 0.16], 9)
        else:
            text(sl, Inches(0.5), Inches(1.2), Inches(9), Inches(1), "Propozycje konkretnych inwestycji przedstawimy na spotkaniu.", 13)

    # 13. podsumowanie
    section("Podsumowanie planu")
    sl = slide("Indywidualny plan finansowy — podsumowanie")
    rows = [("Element planu", "Miesięcznie", "Cel")]
    rows += [("Żelazna rezerwa", zl(prz.get("rezerwa")), zl(rz["cel"])), ("Zabezpieczenie", zl(prz.get("zabezpieczenie")), "ochrona dochodu"),
             ("Oszczędności", zl(prz.get("oszczednosci")), "bliskie wydatki"),
             ("Inwestycje" + (" — Vienna KPP" if kp else ""), zl(prz.get("inwestycje")), "cele długoterminowe"),
             ("Razem", zl(dysp), "")]
    table(sl, rows, Inches(0.4), Inches(1.05), Inches(6.0), [0.45, 0.25, 0.3], 10, total=True, rh=0.33)
    if dysp:
        for n, (k, lab) in enumerate((("rezerwa", "Rezerwa"), ("zabezpieczenie", "Zabezp."), ("oszczednosci", "Oszcz."), ("inwestycje", "Inwest."))):
            pct = float(prz.get(k) or 0) / dysp
            x = Inches(6.8 + n * 0.72)
            hh = Inches(2.6 * pct)
            box(sl, x, Inches(4.0) - hh, Inches(0.5), hh or Emu(1), [NAVY, BLUE, GOLD, "5B9BD5"][n])
            text(sl, x - Inches(0.1), Inches(4.05), Inches(0.75), Inches(0.5), f"{lab}\n{pct:.0%}", 8, False, TEKST, PP_ALIGN.CENTER)

    # 14. harmonogram
    sl = slide("Harmonogram wdrożenia")
    steps = [("Tydzień 1", "Osobne rachunki: rezerwa i oszczędności, przelewy stałe po wypłacie."),
             ("Tydzień 2", "Wnioski o ubezpieczenie — badania/ankiety medyczne, start ochrony."),
             ("Miesiąc 1", "Umowa Vienna KPP" + (" i rachunki " + " / ".join(kp["rachunki"]) if kp else "") + "."),
             ("Co 6 miesięcy", "Przegląd planu z planerem — aktualizacja celów i kwot."),
             ("Co roku", "Rozliczenie ulg (IKZE), przegląd sum ubezpieczenia i inwestycji.")]
    for n, (h, d) in enumerate(steps):
        y = Inches(1.0 + n * 0.72)
        box(sl, Inches(0.5), y, Inches(1.8), Inches(0.55), NAVY)
        text(sl, Inches(0.55), y + Inches(0.12), Inches(1.7), Inches(0.35), h, 11, True, "FFFFFF", PP_ALIGN.CENTER, TYTUL)
        text(sl, Inches(2.5), y + Inches(0.1), Inches(7), Inches(0.45), d, 11)

    # 15. IKE / IKZE
    if kp and ("IKE" in kp["rachunki"] or "IKZE" in kp["rachunki"]):
        sl = slide("Emerytura — IKE i IKZE", "Państwowe ulgi, z których warto korzystać")
        table(sl, [("Rachunek", "Limit wpłat 2026", "Korzyść"),
                   ("IKE", st.get("ike_limit") or "", "brak podatku od zysków przy wypłacie po 60. r.ż."),
                   ("IKZE", st.get("ikze_limit") or "", "wpłaty odliczane od dochodu w PIT, 10% ryczałt przy wypłacie")],
              Inches(0.4), Inches(1.1), Inches(9.2), [0.15, 0.3, 0.55], 10, rh=0.42)

    # 16. serwis i opieka
    section("Serwis i opieka")
    sl = slide("Serwis i opieka")
    tile(sl, Inches(0.4), Inches(1.05), Inches(4.4), Inches(1.5), "Wasz planer", planer,
         f"tel. {st.get('planer_telefon') or ''}\n{st.get('planer_email') or ''}")
    tile(sl, Inches(5.1), Inches(1.05), Inches(4.4), Inches(1.5), "Opieka majątkowa", "oferta@inpartners.pl",
         "ubezpieczenia domu, auta, podróży")
    tile(sl, Inches(0.4), Inches(2.8), Inches(4.4), Inches(1.5), "Opieka kredytowa", "kredyty@inpartners.pl",
         "kredyty hipoteczne, refinansowanie, konsolidacja")
    tile(sl, Inches(5.1), Inches(2.8), Inches(4.4), Inches(1.5), "Przegląd planu", "co 6 miesięcy", "i zawsze, gdy zmienia się Wasze życie")

    # 17. decyzja
    sl = slide("Decyzja")
    text(sl, Inches(0.8), Inches(1.4), Inches(8.4), Inches(1.6),
         "Czy ten plan odpowiada Waszym potrzebom i możliwościom?\nCo chcecie zmienić, zanim zaczniemy?", 18, True, NAVY, font=TYTUL)
    text(sl, Inches(0.8), Inches(3.2), Inches(8.4), Inches(1.2),
         "Plan ma charakter informacyjny. Wiążące są ogólne warunki ubezpieczeń, karty produktów i umowy. "
         "Przykładowe stopy zwrotu nie są gwarancją przyszłych wyników.", 9, False, SZARY)

    if wzor is not None:                                      # slajd-wzór z ozdobami nie trafia do wyniku
        ids = prs.slides._sldIdLst
        first = ids[0]
        prs.part.drop_rel(first.rId)
        ids.remove(first)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return out
