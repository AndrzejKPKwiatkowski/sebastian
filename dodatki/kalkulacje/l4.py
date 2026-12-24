"""L4 — prywatne L4 w Leadenhallu (Sebastian 2.56.0): ubezpieczenie od utraty dochodu „Ochrona przychodu” (MF-PA-NG-Q).

    python sebastian.py dodatek kalkulacje l4                 – pyta o osobę i kwotę, liczy w portalu, robi PDF z dymkami
    python sebastian.py dodatek kalkulacje l4 pdf <plik.json> – sam PDF z zapisanego wyniku

Liczy świadczenie miesięczne przy całkowitej okresowej niezdolności do pracy (choroba i wypadek) + trwałą niezdolność
(jednorazowo). Portal sam dokłada warianty (np. ze śmiercią i inwalidztwem po wypadku) — Sebastian pokazuje wszystkie.
Przy umowie o pracę Leadenhall przyjmuje tylko 180 dni wyczekiwania (wcześniej płaci ZUS).
Bezpiecznik: tylko „quoteWithoutClearing” — nigdy „create-offers” (oferta w systemie), wniosek ani polisa.
"""
import datetime as dt, json, re, shutil, time
from pathlib import Path

from . import dymki as DY
from . import rdzen as R

OKRESY = ["_12_MONTHS", "_24_MONTHS", "_36_MONTHS", "_48_MONTHS", "_60_MONTHS"]
WYCZEKIWANIE = ["_14_DAYS", "_21_DAYS", "_30_DAYS", "_45_DAYS", "_60_DAYS", "_180_DAYS"]
NAZWY_RYZYK = {"TTD": "okresowa niezdolność — wypadek", "TTD_S": "okresowa niezdolność — choroba",
               "PTD": "trwała niezdolność — wypadek", "PTD_S": "trwała niezdolność — choroba",
               "D": "śmierć w wyniku wypadku", "AD": "inwalidztwo w wyniku wypadku"}


def dni(k):
    m = re.search(r"\d+", str(k or ""))
    return int(m.group()) if m else 0


def answers(p, raty="_1"):
    """Odpowiedzi formularza dokładnie jak w nagraniu z 24.12.2026."""
    a = {"CLAUSE_PERMANENT_INJURIES_PATH": "RESIGN", "CLAUSE_DEATH_AND_DISMEMBERMENT": False, "INSTALLMENTS_COUNT": raty,
         "CITIZENSHIP": "POLAND", "CLAUSE_INABILITY_PERM": bool(p.get("trwala")), "CLAUSE_BROKEN_BONES_PATH": "RESIGN",
         "CLAUSE_BURNS_PATH": "RESIGN", "CLAUSE_INABILITY_TEMP": True,
         "INSURED_DOB": R.data_ur(p["dob"]).strftime("%d-%m-%Y"),
         "CLAUSE_INABILITY_TEMP_SUM": int(p["kwota"]),
         "JOB_TITLE": p["zawod_kod"], "JOB_DUTIES_CLASS": f"KLASA_{int(p.get('klasa') or 1)}",
         "CLAUSE_INABILITY_TEMP_SICKNESS": True, "CLAUSE_INABILITY_CONDITIONAL_WAITING_PERIOD": False,
         "CLAUSE_INABILITY_WAITING_PERIOD_ACCIDENT": p["wyczekiwanie_wypadek"],
         "CLAUSE_INABILITY_WAITING_PERIOD_DISEASE": p["wyczekiwanie_choroba"],
         "CLAUSE_INABILITY_COMPENSATION_PERIOD": p.get("okres") or "_24_MONTHS"}
    if p.get("trwala"):
        a["CLAUSE_INABILITY_PERM_SUM"] = int(p["trwala"])
        a["CLAUSE_INABILITY_PERM_SICKNESS"] = True
    if p.get("forma") == "uop":
        a["INSURED_INCOME"] = "CONTRACT_OF_EMPLOYMENT"
    return a


def match_job(zawod, zawody):
    """Zawód (po polsku albo kod) → pozycja z listy Leadenhalla. Kolejno: kod; ta sama nazwa; nazwa zawierająca wszystkie słowa."""
    z = R.plain(zawod).strip()
    if not z:
        return None
    for j in zawody:
        if j["key"].lower() == z.replace(" ", "_") or R.plain(j["pl"]) == z:
            return j
    words = [w for w in re.split(r"\W+", z) if len(w) > 2]
    hits = [j for j in zawody if words and all(w in R.plain(j["pl"]) for w in words)]
    hits = hits or [j for j in zawody if words and any(w[:6] in R.plain(j["pl"]) for w in words)]
    return min(hits, key=lambda j: len(j["pl"])) if hits else None


def podobne(zawod, zawody, n=6):
    import difflib
    names = {R.plain(j["pl"]): j for j in zawody}
    return [names[x] for x in difflib.get_close_matches(R.plain(zawod), list(names), n=n, cutoff=0.4)]


def nazwa_wariantu(w, p):
    r = w["ryzyka"]
    if "D" in r or "AD" in r:
        return "+ śmierć i inwalidztwo po wypadku"
    ptd = max((r.get(k, {}).get("suma", 0) for k in ("PTD", "PTD_S")), default=0)
    if p.get("trwala") and ptd > int(p["trwala"]):
        return f"wyższa trwała niezdolność ({R.money(ptd)})"
    return "podstawowy"


def podpis(w):
    return tuple(sorted((k, int(v.get("suma") or 0)) for k, v in w["ryzyka"].items() if v.get("skladka")))


def licz(drv, p, log=print):
    """p = {imie, nazwisko, dob, zawod, klasa, kwota, forma (jdg|uop|inne), okres, trwala, wyczekiwanie_*?} → wynik (dict)."""
    drv.open("leadenhall")
    lista = drv.call("l4jobs") or {}
    zawody = lista.get("zawody") or []
    job = match_job(p.get("zawod_kod") or p.get("zawod") or "", zawody)
    if not job:
        alt = "; ".join(f"{j['pl']} ({j['key']})" for j in podobne(p.get("zawod") or "", zawody))
        raise RuntimeError(f"Leadenhall L4: nie znalazłem zawodu „{p.get('zawod')}”. Podobne: {alt or 'brak'} — wpisz kod zawodu.")
    p = dict(p, zawod_kod=job["key"], zawod_pl=job["pl"])
    if p.get("forma") == "uop":
        p["wyczekiwanie_wypadek"] = p["wyczekiwanie_choroba"] = "_180_DAYS"
    else:
        p.setdefault("wyczekiwanie_wypadek", job.get("minA") or "_14_DAYS")
        p.setdefault("wyczekiwanie_choroba", job.get("minS") or "_21_DAYS")
    log(f"leadenhall L4: zawód „{p.get('zawod')}” → {job['pl']} ({job['key']}), klasa {p.get('klasa')}, "
        f"wyczekiwanie: wypadek {dni(p['wyczekiwanie_wypadek'])} dni, choroba {dni(p['wyczekiwanie_choroba'])} dni")
    a = answers(p)
    try:
        ok_s = drv.call("l4value", "ttdSicknessAvailableWaitingPeriods", a) or []
        ok_a = drv.call("l4value", "ttdAccidentAvailableWaitingPeriods", a) or []
        ok_o = drv.call("l4value", "compensationPeriodsRemoteValue", a) or []
    except Exception as e:
        ok_s = ok_a = ok_o = []
        log(f"leadenhall L4: nie sprawdziłem dozwolonych okresów ({str(e)[:120]}) — liczę z wybranymi")
    snap = lambda v, ok: v if not ok or v in ok else min(ok, key=lambda x: abs(dni(x) - dni(v)))   # noqa: E731
    p["wyczekiwanie_choroba"], p["wyczekiwanie_wypadek"] = snap(p["wyczekiwanie_choroba"], ok_s), snap(p["wyczekiwanie_wypadek"], ok_a)
    p["okres"] = snap(p.get("okres") or "_24_MONTHS", ok_o)
    warianty, raty12 = [], {}
    for raty in ("_1", "_12"):
        a = answers(p, raty)
        try:
            res = drv.call("l4quote", a) or []
        except Exception as e:
            if raty == "_1" and "INSURED_INCOME" in a:            # pole formy zatrudnienia — gdyby portal go nie przyjął
                a.pop("INSURED_INCOME")
                res = drv.call("l4quote", a) or []
            elif raty == "_12":
                log(f"leadenhall L4: raty miesięczne niedostępne ({str(e)[:120]})")
                continue
            else:
                raise
        res = [w for w in res if not w.get("odmowa")]
        if raty == "_1":
            warianty = res
        else:
            raty12 = {podpis(w): w for w in res}
        log(f"leadenhall L4: {'rocznie' if raty == '_1' else 'w 12 ratach'} — " +
            ", ".join(f"{R.money(w['razem'])}" for w in res) if res else f"leadenhall L4: brak wariantów ({raty})")
    if not warianty:
        raise RuntimeError("Leadenhall L4: portal nie zwrócił żadnej oferty dla tych danych (odmowa albo do oceny).")
    for w in warianty:
        w["nazwa"] = nazwa_wariantu(w, p)
        m = raty12.get(podpis(w))
        w["mies_12"] = round(m["razem"] / 12, 2) if m and m.get("razem") else None
        w["mies"] = round(w["razem"] / 12, 2)
    warianty.sort(key=lambda w: (w["nazwa"] != "podstawowy", w["razem"]))
    warianty[0]["polecany"] = True
    return {"osoba": {k: p.get(k) for k in ("imie", "nazwisko", "dob", "zawod", "zawod_pl", "zawod_kod", "klasa", "forma")},
            "parametry": {k: p.get(k) for k in ("kwota", "trwala", "okres", "wyczekiwanie_wypadek", "wyczekiwanie_choroba")},
            "warianty": warianty, "kiedy": dt.datetime.now().isoformat(timespec="seconds")}


# ─────────────────────────── PDF: tabela wariantów + dymki ───────────────────────────
def _rows(wyn):
    par, ws = wyn["parametry"], wyn["warianty"]
    okres = (ws[0]["info"] or {}).get("COMPARE_COMPENSATION_PERIOD") or f"{dni(par.get('okres'))} mies."

    def ptd(w):
        r = w["ryzyka"]
        s = max((r.get(k, {}).get("suma", 0) for k in ("PTD", "PTD_S")), default=0)
        return R.money(s) if s else "—"

    def dad(w):
        r = w["ryzyka"]
        s = max((r.get(k, {}).get("suma", 0) for k in ("D", "AD")), default=0)
        return R.money(s) if s else "—"
    return [("kwota", "Świadczenie miesięczne — choroba i wypadek", [R.money(par["kwota"]) for _ in ws]),
            ("wyczekiwanie", "Od kiedy płaci (okres wyczekiwania)",
             [f"wypadek {dni(par['wyczekiwanie_wypadek'])} dni<br/>choroba {dni(par['wyczekiwanie_choroba'])} dni" for _ in ws]),
            ("okres", "Jak długo płaci (okres odszkodowawczy)", [okres for _ in ws]),
            ("trwala", "Trwała niezdolność do pracy — jednorazowo", [ptd(w) for w in ws]),
            ("nnw", "Śmierć i inwalidztwo po wypadku", [dad(w) for w in ws]),
            ("rok", "Składka roczna (z opłatą)", [R.money(w["razem"]) for w in ws]),
            ("mies", "Miesięcznie", [R.money(w["mies_12"]) + " w 12 ratach" if w.get("mies_12") else "≈ " + R.money(w["mies"]) for w in ws])]


def tabela_png(wyn, out_png, dpi=170):
    """Tabela wariantów jako obraz (szer. 122 mm) → (png, {klucz_wiersza: (y0, y1) w px}, kolumna polecanego (x0, x1) w px)."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas
    DY.fonts()
    ws, rows = wyn["warianty"], _rows(wyn)
    o = wyn["osoba"]
    W = 122 * mm
    LAB = 44 * mm
    CW = (W - LAB) / len(ws)
    RH, HH, TOP = 12.5 * mm, 13 * mm, 22 * mm
    H = TOP + HH + RH * len(rows) + 14 * mm
    tmp = DY.tmpdir() / "tabela.pdf"
    c = canvas.Canvas(str(tmp), pagesize=(W, H))
    c.setFillColor(colors.white)
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setFillColor(colors.HexColor(DY.GRANAT))
    c.setFont("F-B", 11)
    c.drawString(3 * mm, H - 7 * mm, "Leadenhall · Ochrona przychodu (prywatne L4)")
    c.setFont("F", 8)
    c.setFillColor(colors.HexColor("#3A4656"))
    who = f"{o.get('imie', '')} {o.get('nazwisko', '')}".strip()
    c.drawString(3 * mm, H - 12 * mm, f"{who}, ur. {R.data_ur(o['dob']).strftime('%d.%m.%Y')} · {o.get('zawod_pl') or o.get('zawod')} "
                                      f"(klasa {o.get('klasa')})")
    forma = {"uop": "umowa o pracę", "jdg": "działalność gospodarcza (JDG)"}.get(o.get("forma") or "", "")
    if forma:
        c.drawString(3 * mm, H - 16.5 * mm, f"Ubezpieczany przychód: {forma}")
    y = H - TOP
    pol = next((i for i, w in enumerate(ws) if w.get("polecany")), 0)
    px = lambda v: v * dpi / 72.0                                                       # noqa: E731
    c.setFillColor(colors.HexColor("#FFF3B8"))
    c.rect(LAB + CW * pol, y - HH - RH * len(rows), CW, HH + RH * len(rows), fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#E8EEF5"))
    c.rect(0, y - HH, LAB + CW * pol, HH, fill=1, stroke=0)
    c.rect(LAB + CW * (pol + 1), y - HH, W, HH, fill=1, stroke=0)
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph
    sh = ParagraphStyle("h", fontName="F-B", fontSize=7.6, leading=9, alignment=1, textColor=colors.HexColor(DY.GRANAT))
    sl = ParagraphStyle("l", fontName="F", fontSize=7.6, leading=9, textColor=colors.HexColor("#222B36"))
    sv = ParagraphStyle("v", fontName="F", fontSize=8, leading=9.6, alignment=1, textColor=colors.HexColor("#222B36"))
    svb = ParagraphStyle("vb", parent=sv, fontName="F-B")
    for i, w in enumerate(ws):
        t = ("★ " if w.get("polecany") else "") + f"Wariant {i + 1}<br/>{w['nazwa']}"
        p = Paragraph(t, sh)
        _, ph = p.wrap(CW - 4, HH)
        p.drawOn(c, LAB + CW * i + 2, y - HH / 2 - ph / 2)
    marks = {}
    yy = y - HH
    for n, (key, lab, vals) in enumerate(rows):
        c.setStrokeColor(colors.HexColor("#D5E2EE"))
        c.setLineWidth(0.6)
        c.line(0, yy, W, yy)
        p = Paragraph(lab, sl)
        _, ph = p.wrap(LAB - 5 * mm, RH)
        p.drawOn(c, 3 * mm, yy - RH / 2 - ph / 2)
        for i, v in enumerate(vals):
            q = Paragraph(v, svb if key in ("kwota", "rok") else sv)
            _, qh = q.wrap(CW - 4, RH)
            q.drawOn(c, LAB + CW * i + 2, yy - RH / 2 - qh / 2)
        marks[key] = (px(H - yy), px(H - yy + RH))
        yy -= RH
    c.line(0, yy, W, yy)
    c.setFont("F", 6.6)
    c.setFillColor(colors.HexColor("#5B6573"))
    c.drawString(3 * mm, yy - 5 * mm, f"Kalkulacja z portalu Leadenhall z {dt.date.today():%d.%m.%Y}.")
    c.drawString(3 * mm, yy - 8.5 * mm, "Wysokość świadczenia musi odpowiadać udokumentowanemu przychodowi.")
    c.save()
    fitz = DY._fitz()
    doc = fitz.open(str(tmp))
    doc[0].get_pixmap(dpi=dpi).save(str(out_png))
    doc.close()
    return out_png, marks, [(px(LAB + CW * i), px(LAB + CW * (i + 1))) for i in range(len(ws))], px(W)


def komentarze(wyn):
    par, ws = wyn["parametry"], wyn["warianty"]
    w = next((x for x in ws if x.get("polecany")), ws[0])
    forma = wyn["osoba"].get("forma")
    c = {"kwota": f"<b>{R.money(par['kwota'])} miesięcznie</b>, gdy choroba albo wypadek całkowicie wyłączy Cię z pracy — "
                  "jak prywatne L4, niezależnie od ZUS.",
         "wyczekiwanie": (f"<b>Od kiedy płaci:</b> gdy niezdolność trwa dłużej niż {dni(par['wyczekiwanie_wypadek'])} dni po wypadku "
                          f"albo {dni(par['wyczekiwanie_choroba'])} dni przy chorobie.")
         + (" Przy umowie o pracę Leadenhall przyjmuje tylko 180 dni — wcześniej płaci ZUS." if forma == "uop" else
            "" if forma == "jdg" else " Tak liczymy dla JDG; przy umowie o pracę byłoby to 180 dni (wcześniej płaci ZUS)."),
         "okres": "<b>Jak długo:</b> świadczenie co miesiąc przez cały okres odszkodowawczy, dopóki trwa niezdolność.",
         "rok": f"<b>Składka: {R.money(w['razem'])} rocznie</b>"
                + (f", w 12 ratach {R.money(w['mies_12'])} miesięcznie." if w.get("mies_12") else
                   f" (≈ {R.money(w['mies'])} miesięcznie; w ratach miesięcznych może być nieco więcej).")}
    s = max((w["ryzyka"].get(k, {}).get("suma", 0) for k in ("PTD", "PTD_S")), default=0)
    if s:
        c["trwala"] = f"<b>Trwała niezdolność: {R.money(s)} jednorazowo</b> — gdyby powrót do zawodu nie był już możliwy."
    extra = next((x for x in ws if "D" in x["ryzyka"] or "AD" in x["ryzyka"]), None)
    if extra and extra is not w:
        c["nnw"] = (f"Za {R.money(extra['razem'] - w['razem'])} rocznie więcej można dołożyć śmierć i inwalidztwo po wypadku "
                    f"({R.money(max(extra['ryzyka'].get(k, {}).get('suma', 0) for k in ('D', 'AD')))}).")
    return c


def strona(c, wyn, tytul="Leadenhall — ubezpieczenie od utraty dochodu (prywatne L4)", sub=""):
    """Dorysowuje stronę L4 do otwartego canvasa (tabela + dymki)."""
    png = DY.tmpdir() / "l4.png"
    png, rows, cols, full = tabela_png(wyn, png)
    kom = komentarze(wyn)
    ws = wyn["warianty"]
    pol = next((i for i, w in enumerate(ws) if w.get("polecany")), 0)
    nnw = next((i for i, w in enumerate(ws) if "D" in w["ryzyka"] or "AD" in w["ryzyka"]), pol)
    marks = []
    for k, (y0, y1) in rows.items():
        if k in kom:
            x0, x1 = cols[nnw if k == "nnw" else pol]
            marks.append((x0 + 3, y0 + 3, x1 - 3, y1 - 3, kom[k]))
    DY.page(c, tytul, png, marks, sub or f"{wyn['osoba'].get('imie', '')}".strip())


def pdf(wyn, out):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    DY.fonts()
    c = canvas.Canvas(str(out), pagesize=A4)
    c.setTitle("Ubezpieczenie od utraty dochodu — kalkulacja")
    strona(c, wyn)
    c.save()
    return out


# ─────────────────────────── polecenie ───────────────────────────
def _ask(q, d=""):
    v = input(f"{q}{f' [{d}]' if d != '' else ''}: ").strip()
    return v or str(d)


def cmd(ctx, args, settings, urls, PB):
    if args[:1] == ["pdf"] and len(args) > 1:
        wyn = json.loads(Path(args[1]).read_text(encoding="utf-8"))
        out = Path(args[1]).with_suffix(".pdf")
        pdf(wyn, out)
        print(f"PDF: {out}")
        return 0
    print("Leadenhall — prywatne L4 (ubezpieczenie od utraty dochodu). Tylko kalkulacja: bez oferty, wniosku i polisy.\n")
    p = {"imie": _ask("Imię"), "nazwisko": _ask("Nazwisko"), "dob": _ask("Data urodzenia (RRRR-MM-DD)"),
         "zawod": _ask("Zawód (po polsku, np. Elektryk)"), "klasa": _ask("Klasa ryzyka zawodu 1–5", 1),
         "kwota": int(R.kwota(_ask("Świadczenie miesięczne (zł)", 8000)))}
    f = _ask("Forma zatrudnienia: jdg / uop / inne", "jdg").lower()
    p["forma"] = "uop" if f.startswith("u") else ("jdg" if f.startswith("j") else "inne")
    p["okres"] = f"_{int(R.kwota(_ask('Okres wypłaty w miesiącach (12/24/36/48/60)', 24)))}_MONTHS"
    tr = int(R.kwota(_ask("Trwała niezdolność — suma jednorazowa (0 = bez)", p["kwota"] * 30)))
    p["trwala"] = tr or None
    st = settings(ctx)
    folder = ctx.folder() / "l4"
    folder.mkdir(parents=True, exist_ok=True)
    with PB.Driver(ctx, urls(st), visible=True) as drv:
        wyn = licz(drv, p, log=print)
    base = folder / f"{R.slug(p['imie'] + ' ' + p['nazwisko'])}_{time.strftime('%Y%m%d_%H%M')}"
    base.with_suffix(".json").write_text(json.dumps(wyn, ensure_ascii=False, indent=1), encoding="utf-8")
    out = pdf(wyn, base.with_suffix(".pdf"))
    print()
    for i, w in enumerate(wyn["warianty"], 1):
        print(f"{'★' if w.get('polecany') else ' '} Wariant {i} ({w['nazwa']}): {R.money(w['razem'])} rocznie"
              + (f", {R.money(w['mies_12'])}/mies. w 12 ratach" if w.get("mies_12") else ""))
    desk = Path.home() / "Desktop"
    if desk.exists():
        shutil.copy2(out, desk / out.name)
        print(f"\nPDF na Biurku: {desk / out.name}")
    print(f"Wynik: {base.with_suffix('.json')}")
    return 0
