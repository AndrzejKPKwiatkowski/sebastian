"""Prezentacja planu finansowego na WZORZE inPartners (wzor_planu.pptx = plan „Anna i Piotr” bez danych klienta).
Slajdy stałe przechodzą 1:1; na zmiennych Sebastian podmienia dane klienta: list, tytuł, rezerwa, zrzut karty analizy, audyt
polis, oferty ubezpieczeń z Kalkulatora (wycinki, zalety/wady), porównanie, oszczędności, cele, Vienna KPP (oferta z Salsy +
wykres z częścią inwestycyjną), kąsek i OKI po teście, inwestycje jednorazowe, podsumowanie (wykresy przed/po), kontakt planera.
Spis treści prowadzi do sekcji."""
import contextlib, datetime as dt, re
from pathlib import Path

from . import audyt as A
from . import obliczenia as O
from . import wzor as W

WZOR = Path(__file__).with_name("wzor_planu.pptx")
NB = "\xa0"
ZALETY = {
    "warta": ["Uszczerbki wypłacane od 1% sumy ubezpieczenia", "Poważne zachorowania wypłacane 3 razy", "Katalog otwarty poważnych zachorowań",
              "Ubezpieczenie wysokiej jakości"],
    "vienna": ["Tanie ubezpieczenie poważnych zachorowań (nowotwór — osobna umowa NZ)", "Uszczerbki wypłacane od 1% sumy ubezpieczenia"],
    "simplea": ["Prosty wniosek, ochrona od razu", "Dokładka sum bez zmiany głównej polisy"],
    "leadenhall": ["Wysoka suma na życie za niską składkę", "Składka stała przez cały okres"],
}
WADY = {"warta": ["Minimalne ubezpieczenie śmierci 500 zł lub 50 000 zł"], "vienna": ["Uszczerbek najwyżej 2× suma na życie"],
        "simplea": [], "leadenhall": ["Ochrona tylko na wypadek śmierci"]}
POZIOM_FUNDUSZE = {"najniższe ryzyko": "fundusze dłużne i pieniężne", "niskie ryzyko": "fundusze dłużne i ostrożne mieszane",
                   "średnie ryzyko": "fundusze mieszane (zrównoważone)", "wysokie ryzyko": "fundusze mieszane i akcyjne",
                   "najwyższe ryzyko": "fundusze akcyjne, także rynków zagranicznych"}


def zl(v, dec=False):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "—"
    if dec:
        s = f"{v:,.2f}".replace(",", NB).replace(".", ",")
    else:
        s = f"{round(v):,}".replace(",", NB)
    return s + NB + "zł"


def pct(v):
    return f"{v:.2f}".replace(".", ",") + "%"


def build(ctx, out, dane, insurance=None, offers=None, dzis=None, karta=None):
    from dodatki.kalkulacje import slajdy as KS
    KS.ensure_pptx()
    from pptx import Presentation

    st = dict(ctx.settings())
    prs = Presentation(str(WZOR))
    dzis = dzis or dt.date.today()
    pl = planer(dane, st)
    prz = dane.get("przeznaczam") or {}
    dysp = float(dane.get("do_dyspozycji") or sum(float(v or 0) for v in prz.values()))
    rz = O.rezerwa(dane)
    rows_all, _ = O.cele(dane, st)
    rows_cele = pick_goals(rows_all)
    tot = O.totals(rows_cele)
    kp = O.kpp(dane, st)
    osoby = [o for o in dane.get("osoby") or [] if o.get("imie")]
    test = dane.get("test") or {}
    need = sum(max(0.0, float(r["kwota"]) - float(r.get("posiadane") or 0)) for r in rows_cele)

    values = {
        "klienci": dane.get("klient") or " i ".join(o["imie"] for o in osoby) or "Klient",
        "planer": pl["imie_nazwisko"], "planer_imie": (pl["imie_nazwisko"].split() or [""])[0], "planer_licencja": pl["licencja"],
        "planer_telefon": pl["telefon"], "planer_email": pl["email"],
        "dysp_caps": zl(dysp).upper(), "rezerwa_aktualna": zl(rz["ma"]), "rezerwa_cel": zl(rz["cel"]), "rezerwa_mies": zl(rz["mies"]),
        "oszczednosci_mies": zl(prz.get("oszczednosci")) + "/mies.", "inwestycje_mies": zl(prz.get("inwestycje")) + "/mies.",
        "zabezp_mies": "ok. " + zl(prz.get("zabezpieczenie")) + "/mies.",
        "t_oszcz": zl(tot["oszczedzac"]), "t_inw": zl(tot["inwestowac"]), "t_roznica": zl(tot["roznica"]),
        "t_kwota": zl(need), "t_zainw": zl(tot["zainwestowac"]), "t_optym": zl(need - tot["zainwestowac"]),
    }
    lists = {"co_robimy": co_robimy(prz, rz, len(osoby)), "majatek_bytowy": majatek_bytowy(dane)}
    naglowek, akapity = letter(dane, pl)
    values["list_naglowek"] = naglowek
    lists["list_akapity"] = akapity

    # --- slajdy do podmiany / kopiowania
    s_list = W.find_slide(prs, needle="[[list_akapity]]")
    s_tytul = W.find_slide(prs, needle="{planer_licencja}")
    s_karta = W.find_slide(prs, tag="karta")
    s_audyt = W.find_slide(prs, needle="{a_produkt}")
    s_audyt_sum = W.find_slide(prs, needle="{r1_produkt}")
    proto_oferta = [s for s in prs.slides if W.tagged(s, "zalety") is not None]
    s_por = W.find_slide(prs, needle="{k1_nazwa}")
    s_cele = W.find_slide(prs, tag="cele")
    s_kpp = W.find_slide(prs, tag="kpp_lewy")
    s_kpp2 = W.find_slide(prs, needle="{kpp_podst}")
    s_tekst = W.find_slide(prs, tag="t_tytul")
    s_przed = W.find_slide(prs, tag="przed")
    drop = []

    # 1. list — tylko gdy planer go chce
    if not dane.get("list_wlacz", True) or not (dane.get("list") or "").strip():
        drop.append(s_list)
    # 2. tytuł — logo EFFP tylko z certyfikatem
    if not pl["effp"]:
        W.remove_shape(W.tagged(s_tytul, "effp"))
    # 5. zrzut karty analizy
    W.place_image(s_karta, W.tagged(s_karta, "karta"), karta, border="173358")
    # audyt
    audit = dane.get("audyt") or []
    last = s_audyt
    for item in audit:
        sl = W.clone_slide(prs, s_audyt, after=last)
        last = sl
        W.fill_lists(sl, {"a_dobre": item.get("dobre"), "a_uwaga": item.get("uwaga"), "a_odpowiedz": item.get("odpowiedz")})
        W.fill_tokens(sl, {"a_produkt": item.get("produkt", ""), "a_opis": item.get("opis", ""),
                           "a_skladka": (zl(item["skladka_roczna"]) + "/rok") if item.get("skladka_roczna") else "do potwierdzenia"})
        W.place_image(sl, W.tagged(sl, "audyt"), item.get("obraz"), border="C9D6E3")
    drop.append(s_audyt)
    rows = A.summary_rows(dane, insurance)
    if rows:
        fill_audit_summary(s_audyt_sum, rows, audit, dane)
    else:
        drop.append(s_audyt_sum)
    # oferty ubezpieczeń z Kalkulatora + porównanie
    props = (insurance or {}).get("propozycje") or []
    pliki = (insurance or {}).get("pliki") or {}
    last = proto_oferta[-1] if proto_oferta else None
    for p in props:
        portal = (p.get("linie") or [{}])[0].get("portal", "warta")
        proto = proto_oferta[1] if portal == "vienna" and len(proto_oferta) > 1 else proto_oferta[0]
        sl = W.clone_slide(prs, proto, after=last)
        last = sl
        fill_offer(sl, p, pliki, dane)
    drop += proto_oferta
    if len(props) >= 2:
        fill_comparison(s_por, props, dane)
    else:
        drop.append(s_por)
    # cele
    fill_goals(s_cele, rows_cele)
    # KPP
    if kp:
        values.update({"kpp_tytul": zl(kp["kwota"]).upper() + "/MIES.", "kpp_podst": zl(kp["podstawowa"]), "kpp_inw": zl(kp["inwestycyjna"]),
                       "kpp_wplaty": zl(kp["wplaty"]), "kpp_wplaty_inw": zl(kp["wplaty_inw"])})
        lists["kpp_podst_lista"] = [("", f"→ gwarantowana kwota wypłaty: {zl(kp['gwarantowana'])} ({kp['gwarancja_proc']}% wpłat)"),
                                    ("", f"→ udział w zysku (scenariusz umiarkowany): {zl(kp['zysk'])}"
                                     + (" – szacunek" if kp["zysk_szacunek"] else ""))]
        inw = []
        if "IKE" in kp["podzial"] and kp["podzial"]["IKE"]:
            inw.append(("", f"→ brak podatku 19% – rachunek IKE ({zl(kp['podzial']['IKE'])}/mies.)"))
        if "IKZE" in kp["podzial"] and kp["podzial"]["IKZE"]:
            inw.append(("", f"→ możliwość odliczeń podatkowych – rachunek IKZE ({zl(kp['podzial']['IKZE'])}/mies.)"))
        if kp["podzial"].get("Subkonto"):
            inw.append(("", f"→ elastyczność wypłat – subkonto ({zl(kp['podzial']['Subkonto'])}/mies.)"))
        mid = next((s for s in kp["scenariusze"] if s["stopa"] == sorted(x["stopa"] for x in kp["scenariusze"])[len(kp["scenariusze"]) // 2]), None)
        inw.append(("", "→ zysk uzależniony od wyniku funduszy" + (f" – przy {mid['stopa']:g}% rocznie ok. {zl(mid['wartosc'])}" if mid else "")))
        lists["kpp_inw_lista"] = inw
        fill_kpp(s_kpp, kp, dane)
    else:
        drop += [s_kpp, s_kpp2]
    # kąsek, OKI, inwestycje jednorazowe — po slajdzie „Fundusze inwestycyjne”
    anchor = s_tekst
    if test.get("zdany"):
        anchor = text_slide(prs, s_tekst, anchor, "KĄSEK – CONSEQ", (test.get("poziom") or "test zdany").capitalize(), kasek(test, st))
    if offers or float(dane.get("kapital_start") or 0) or dane.get("kredyt"):
        anchor = offers_slide(prs, s_cele, anchor, offers or [], dane)
    # podsumowanie — wykresy przed / po
    donuts(s_przed, dane, prz, dysp)

    for s in drop:
        if s is not None:
            W.delete_slide(prs, s)
    for s in prs.slides:
        W.fill_lists(s, lists)
        W.fill_tokens(s, values)
    spis_links(prs)
    for s in prs.slides:
        W.scrub(s)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return out


# ------------------------------------------------------------------ dane do slajdów

def planer(dane, st):
    p = dict(dane.get("planer") or {})
    p.setdefault("imie_nazwisko", st.get("planer") or "")
    p.setdefault("licencja", st.get("planer_licencja") or "")
    import prywatne as PRV                                         # 2.57: dane kontaktowe z data/prywatne.json
    p.setdefault("telefon", st.get("planer_telefon") or PRV.get("planer_telefon") or "")
    p.setdefault("email", st.get("planer_email") or PRV.get("planer_email") or "")
    p.setdefault("effp", bool(p.get("licencja")))
    for k in ("imie_nazwisko", "licencja", "telefon", "email"):
        p[k] = str(p.get(k) or "")
    return p


def letter(dane, pl):
    lines = [x.strip() for x in (dane.get("list") or "").replace("\r", "").split("\n")]
    paras, cur = [], []
    for x in lines + [""]:
        if x:
            cur.append(x)
        elif cur:
            paras.append(" ".join(cur))
            cur = []
    if len(paras) == 1 and "\n" in (dane.get("list") or ""):
        paras = [x for x in lines if x]
    first = (pl["imie_nazwisko"].split() or [""])[0]
    if paras and paras[-1].strip(" ,.") == first:
        paras = paras[:-1]
    if not paras:
        return "", []
    head = paras[0] if len(paras[0]) <= 70 else ""
    body = paras[1:] if head else paras
    return head, body


def co_robimy(prz, rz, n_osob):
    out = []
    if prz.get("rezerwa"):
        out.append((zl(prz["rezerwa"]), f" – żelazna rezerwa, aż dojdziemy do {zl(rz['cel'])}." if rz["cel"] else " – żelazna rezerwa."))
    if prz.get("zabezpieczenie"):
        out.append(("ok. " + zl(prz["zabezpieczenie"]), " – polisa na życie i zdrowie" + (" dla Was obojga." if n_osob > 1 else ".")))
    if prz.get("oszczednosci"):
        out.append((zl(prz["oszczednosci"]), " – oszczędności na wydatki nieregularne."))
    if prz.get("inwestycje"):
        out.append((zl(prz["inwestycje"]), " – inwestycje z myślą o przyszłości."))
    return out


def majatek_bytowy(dane):
    names = [i.get("produkt", "") for i in dane.get("audyt") or []
             if str(i.get("rodzaj", "")).lower() in ("komunikacyjna", "nieruchomość", "oc", "zawodowa")]
    return names or ["Ubezpieczenie nieruchomości", "OC w życiu prywatnym"]


# ------------------------------------------------------------------ slajdy zmienne

def fill_audit_summary(slide, rows, audit, dane):
    from pptx.dml.color import RGBColor
    vals = {}
    for k in range(1, 6):
        if k <= len(rows):
            r = rows[k - 1]
            vals.update({f"r{k}_produkt": r["produkt"], f"r{k}_skladka": zl(r["skladka_roczna"]) if r.get("skladka_roczna") else "–",
                         f"r{k}_ocena": r["ocena"], f"r{k}_odp": r.get("odp_krotko", "")})
            pill = W.tagged(slide, f"r{k}_ocena")
            pill.fill.solid()
            pill.fill.fore_color.rgb = RGBColor.from_string(A.KOLORY.get(r["ocena"], "8A94A6"))
        else:
            for part in ("tlo", "produkt", "skladka", "ocena", "odp"):
                sh = W.tagged(slide, f"r{k}_{part}")
                if sh is not None:
                    W.remove_shape(sh)
    suma = sum(float(i.get("skladka_roczna") or 0) for i in audit)
    names = [i.get("produkt", "").split(" – ")[0] for i in audit if i.get("skladka_roczna")]
    vals["audyt_suma"] = zl(suma) if suma else "—"
    vals["audyt_suma_opis"] = ("rocznie za " + ", ".join(names[:3])) if names else "składki do potwierdzenia"
    W.fill_tokens(slide, vals)
    W.fill_lists(slide, {"audyt_uzupelnic": dane.get("audyt_uzupelnic") or []})


def crop_for(line, pliki):
    with contextlib.suppress(Exception):
        from dodatki.kalkulacje import dobor as D
        pdf = (((pliki.get("pdfy") or {}).get(line["portal"]) or {}).get(str(line["osoba"])) or {}).get(D.key(line))
        if pdf:
            png = Path(pdf).parent.parent / "wycinki" / (Path(pdf).stem + ".png")
            if png.is_file():
                return str(png)
    return None


def fill_offer(slide, p, pliki, dane):
    from pptx.util import Inches
    W.fill_tokens(slide, {"o_tytul": f"{(p.get('nazwa') or '').upper()} = {zl(p.get('suma'), dec=True).upper()}/MIES."})
    portals = []
    for ln in p.get("linie") or []:
        if ln.get("portal") not in portals:
            portals.append(ln.get("portal"))
    plus = [z for pt in portals for z in ZALETY.get(pt, [])]
    minus = [z for pt in portals for z in WADY.get(pt, [])]
    if p.get("miesci", True):
        plus.append("Koszt w założonym budżecie")
    else:
        minus.append("Koszt ubezpieczenia przekracza założony budżet")
    zal, wad = W.tagged(slide, "zalety"), W.tagged(slide, "wady")
    W.table_list(zal.table, list(dict.fromkeys(plus))[:6])
    if minus:
        W.table_list(wad.table, list(dict.fromkeys(minus))[:3])
    else:
        W.remove_shape(wad)
    pngs = [x for x in (crop_for(ln, pliki) for ln in p.get("linie") or []) if x]
    x0, y0 = Inches(0.15), Inches(0.9)
    right = min(zal.left, wad.left if minus else zal.left) - Inches(0.12)
    W.place_grid(slide, pngs, x0, y0, right - x0, Inches(5.05) - y0, border="11468C")


def fill_comparison(slide, props, dane):
    budz = next((p for p in props if (p.get("wariant") or "").lower().startswith("bud")), props[-1])
    opt = next((p for p in props if p.get("najlepsza")), props[0])
    if opt is budz:
        opt = next((p for p in props if p is not budz), opt)
    dochod = float(dane.get("dochod") or 0)

    def col(p, key):
        return " | ".join(f"{round(float(c['ma'].get(key) or 0)):,}".replace(",", " ") for c in p.get("pokrycie") or []) or "—"

    audit = dane.get("audyt") or []
    akt = {"zgon": 0, "uszczerbek": 0, "choroby": 0}
    for i in audit:
        if str(i.get("rodzaj", "")).lower() in ("życie", "zycie", "grupowa", "zdrowie", "nnw"):
            for k in akt:
                akt[k] += float((i.get("sumy") or {}).get(k) or 0)
    akt_skl = sum(float(i.get("skladka_roczna") or 0) for i in audit if str(i.get("rodzaj", "")).lower() in ("życie", "zycie", "grupowa", "zdrowie"))
    vals = {"akt_kto": " | ".join(o["imie"].upper() for o in dane.get("osoby") or [] if o.get("imie")) or "KLIENT",
            "akt_zgon": zl(akt["zgon"]) if akt["zgon"] else "—", "akt_uszcz": zl(akt["uszczerbek"]) if akt["uszczerbek"] else "—",
            "akt_pz": zl(akt["choroby"]) if akt["choroby"] else "—",
            "akt_skl": f"{akt_skl / 12:,.2f}".replace(",", " ").replace(".", ",") if akt_skl else "b.d.",
            "akt_proc": pct(100 * akt_skl / 12 / dochod) if akt_skl and dochod else "–"}
    for k, p in (("k1", budz), ("k2", opt)):
        vals.update({f"{k}_nazwa": (p.get("nazwa") or "").upper(), f"{k}_zgon": col(p, "zycie"), f"{k}_uszcz": col(p, "tu"),
                     f"{k}_pz": col(p, "pz"), f"{k}_skl": f"{float(p.get('suma') or 0):,.2f}".replace(",", " ").replace(".", ","),
                     f"{k}_proc": pct(100 * float(p.get("suma") or 0) / dochod) if dochod else "–"})
    W.fill_tokens(slide, vals)


def pick_goals(rows_cele, limit=4):
    """Na slajd mieszczą się 4 wiersze (jak we wzorze): rezerwa, najbliższe cele z kwotą, zabezpieczenie przyszłości."""
    first = [r for r in rows_cele if r["nazwa"].startswith("Budowa")]
    last = [r for r in rows_cele if r["nazwa"].startswith("Zabezpieczenie przyszłości")]
    mid = sorted([r for r in rows_cele if r not in first and r not in last], key=lambda r: int(r["miesiace"]))
    return first + mid[:max(0, limit - len(first) - len(last))] + last


def fill_goals(slide, rows_cele):
    t = W.tagged(slide, "cele").table
    W.table_rows(t, 2, [[c["nazwa"], zl(c["kwota"]), zl(c.get("posiadane") or 0), str(c["miesiace"]), zl(c["oszczedzac"]),
                         zl(c["inwestowac"]), f"{c['stopa']:g}%"] for c in rows_cele])


def fill_kpp(slide, kp, dane):
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
    from pptx.util import Pt
    left, right = W.tagged(slide, "kpp_lewy"), W.tagged(slide, "kpp_prawy")
    strony = [s for s in (dane.get("kpp") or {}).get("strony_oferty") or [] if Path(s).is_file()]
    if strony:
        W.place_image(slide, left, strony[0], border="C9D6E3")
    else:
        x, y, w, h = left.left, left.top, left.width, left.height
        W.remove_shape(left)
        rows = [("Kapitalna Przyszłość Pro", ""), ("Częstotliwość płatności", "miesięczna"), ("Okres ubezpieczenia", f"{kp['lata']} lat"),
                ("Strategia oszczędzania", ", ".join(["Subkonto składek inwestycyjnych"] + [n for n in ("IKE", "IKZE") if kp["podzial"].get(n)])),
                ("Część gwarantowana", zl(kp["podstawowa"]) + " / mc"), ("Część inwestycyjna", zl(kp["inwestycyjna"]) + " / mc"),
                ("Opłata obsługowa + za ryzyko", zl(kp["oplaty"])),
                ("Świadczenie z tytułu dożycia", f"{zl(kp['gwarantowana'])} ({kp['gwarancja_proc']}% wpłaconych składek)"),
                ("Składka łączna", zl(kp["kwota"]) + " / mc")]
        tb = slide.shapes.add_table(len(rows), 2, x, y, w, min(h, int(h)))
        for i, (a, b) in enumerate(rows):
            for j, v in enumerate((a, b)):
                c = tb.table.cell(i, j)
                c.text = v
                para = c.text_frame.paragraphs[0]
                para.font.size = Pt(9)
                para.font.bold = (i == 0 or j == 1)
                para.font.color.rgb = RGBColor.from_string("E5006D" if i == len(rows) - 1 and j == 1 else "222222")
                c.fill.solid()
                c.fill.fore_color.rgb = RGBColor.from_string("FFFFFF")
    x, y, w, h = right.left, right.top, right.width, right.height
    W.remove_shape(right)
    scen = sorted(kp["scenariusze"], key=lambda s: s["stopa"])
    korzystny = round(kp["zysk"] * 1.57) if kp["zysk"] else 0
    cats = ["Wariant negatywny", "Wariant umiarkowany", "Wariant korzystny"][:max(1, len(scen))]
    zyski = [0, kp["zysk"], korzystny][:len(cats)]
    data = CategoryChartData()
    data.categories = cats
    data.add_series("Gwarantowana kwota wypłaty", [kp["gwarantowana"]] * len(cats))
    data.add_series("Udział w zysku", zyski)
    data.add_series("Część inwestycyjna (symulacja)", [s["wartosc"] for s in scen[:len(cats)]])
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_STACKED, x, y, w, h, data)
    ch = gf.chart
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.BOTTOM
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(8)
    ch.has_title = True
    ch.chart_title.text_frame.text = (f"Wartość na koniec {kp['lata']}. roku polisy (wpłaty: {zl(kp['kwota'] * 12 * kp['lata'])})")
    ch.chart_title.text_frame.paragraphs[0].font.size = Pt(10)
    ch.chart_title.text_frame.paragraphs[0].font.bold = True
    for s, colr in zip(ch.series, ("E5006D", "F7941D", "35A8E0")):
        s.format.fill.solid()
        s.format.fill.fore_color.rgb = RGBColor.from_string(colr)
        s.data_labels.show_value = True
        s.data_labels.number_format = '# ##0" zł"'
        s.data_labels.number_format_is_linked = False
        s.data_labels.font.size = Pt(7)
        s.data_labels.font.color.rgb = RGBColor.from_string("FFFFFF")
        s.data_labels.position = XL_LABEL_POSITION.CENTER
    ch.category_axis.tick_labels.font.size = Pt(8)
    ch.value_axis.tick_labels.font.size = Pt(7)
    ch.value_axis.has_major_gridlines = False
    note = slide.shapes.add_textbox(x, y + h, w, Pt(26))
    note.text_frame.word_wrap = True
    note.text_frame.text = ("Część inwestycyjna: symulacja przy " + " / ".join(f"{s['stopa']:g}%" for s in scen[:3])
                            + " rocznie na podstawie historycznych wyników funduszy – nie jest gwarancją ani prognozą."
                            + (" Udział w zysku: wartość szacunkowa." if kp["zysk_szacunek"] else ""))
    para = note.text_frame.paragraphs[0]
    para.font.size = Pt(7)
    para.font.italic = True
    para.font.color.rgb = RGBColor.from_string("6B7785")


def text_slide(prs, proto, after, title, subtitle, items):
    sl = W.clone_slide(prs, proto, after=after)
    W.set_paragraphs(W.tagged(sl, "t_tytul"), [title])
    W.set_paragraphs(W.tagged(sl, "t_podtytul"), [subtitle])
    W.set_paragraphs(W.tagged(sl, "t_tresc"), items)
    for n in ("t_tytul", "t_podtytul", "t_tresc"):
        W.tagged(sl, n).name = "plan:" + n
    return sl


def kasek(test, st):
    poziom = test.get("poziom") or ""
    fund = POZIOM_FUNDUSZE.get(poziom, "fundusze z Waszej grupy docelowej")
    return [("Kąsek (Conseq)", " – rachunek inwestycyjny w funduszach, dobrany do wyniku testu adekwatności" + (f" ({poziom})." if poziom else ".")),
            ("Dla Was: ", fund + " – zgodnie z grupą docelową z testu."),
            ("Wpłaty", " regularne lub jednorazowe, dostęp do środków w każdej chwili – dopełnienie Vienna KPP."),
            ("Skarbiec OKI", f" – Osobiste Konto Inwestycyjne, w ofercie od {st.get('oki_od') or '2027'}; przedstawimy je osobno."),
            ("", "Wartość jednostek funduszy może spadać i rosnąć; wyniki historyczne nie gwarantują przyszłych.")]


def offers_slide(prs, proto, after, offers, dane):
    sl = W.clone_slide(prs, proto, after=after)
    for t in ("cele_mies", "cele_suma"):
        sh = W.tagged(sl, t)
        if sh is not None:
            W.remove_shape(sh)
    title = next((sh for sh in sl.shapes if sh.has_text_frame and "CELE FINANSOWE" in sh.text_frame.text), None)
    if title is not None:
        W.set_paragraphs(title, ["INWESTYCJE JEDNORAZOWE"])
    t = W.tagged(sl, "cele").table
    W.tagged(sl, "cele").name = "plan:oferty"
    kap = float(dane.get("kapital_start") or 0)
    head = "PROPOZYCJE INWESTYCJI" + (f" – KAPITAŁ NA START {zl(kap).upper()}" if kap else "") + (" + FINANSOWANIE KREDYTEM" if dane.get("kredyt") else "")
    W.set_cell(t.cell(0, 0), head)
    hdr = ["Oferta", "Cena", "Najem / mies.", "Stopa zwrotu", "Kredyt", "Opis", "Termin"]
    for j, v in enumerate(hdr[:len(t.columns)]):
        W.set_cell(t.cell(1, j), v)

    def short(o):
        parts = [x.strip() for x in (o.get("opis") or "").split(",") if x.strip()]
        odd = next((x for x in parts if "oddanie" in x.lower()), "")
        rest = [x for x in parts if x != odd]
        return ", ".join(rest[:2])[:40], odd.replace("planowane oddanie", "oddanie").strip()

    rows = []
    for o in offers[:6]:
        opis, odd = short(o)
        rows.append([o["nazwa"], zl(o["cena"]), zl(o["wynajem"]) if o.get("wynajem") else "—", f"{o['zysk_proc']:g}%".replace(".", ",") if o.get("zysk_proc") else "—",
                     "tak" if o.get("kredyt") else "—", opis, odd])
    rows = rows or [["Propozycje przedstawimy na spotkaniu", "", "", "", "", "", ""]]
    W.table_rows(t, 2, [r[:len(t.columns)] for r in rows])
    return sl


def donuts(slide, dane, prz, dysp):
    """Przed / po planie: wykres pierścieniowy z procentami na wycinkach + pod spodem tabela „kwota · %” dla każdej pozycji."""
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Inches, Pt
    wyd, saldo = float(dane.get("wydatki") or 0), float(dane.get("saldo") or 0)
    reszta = max(0.0, saldo - dysp)
    przed = [("Wydatki", wyd), ("Potencjalne nadwyżki", dysp), ("Rozchodzi się", reszta)]
    po = [("Wydatki", wyd), ("Żelazna rezerwa", prz.get("rezerwa")), ("Zabezpieczenie zdrowotne", prz.get("zabezpieczenie")),
          ("Oszczędności na…", prz.get("oszczednosci")), ("Majątek inwestycyjny", prz.get("inwestycje")), ("Pozostaje do dyspozycji", reszta)]
    colors = {"Wydatki": "1F4E79", "Potencjalne nadwyżki": "2E75B6", "Rozchodzi się": "E9746A", "Żelazna rezerwa": "4FC3E8",
              "Zabezpieczenie zdrowotne": "8DC63F", "Oszczędności na…": "F7941D", "Majątek inwestycyjny": "0070C0",
              "Pozostaje do dyspozycji": "9AA5B1"}
    for tag, items in (("przed", przed), ("po", po)):
        fr = W.tagged(slide, tag)
        x, y, w, h = fr.left, fr.top, fr.width, fr.height
        W.remove_shape(fr)
        items = [(n, float(v or 0)) for n, v in items if float(v or 0) > 0]
        if not items:
            continue
        total = sum(v for _, v in items)
        ch_h = int(h * 0.52)
        data = CategoryChartData()
        data.categories = [n for n, _ in items]
        data.add_series("Budżet", [v for _, v in items])
        ch = slide.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, x, y, w, ch_h, data).chart
        ch.has_title = False
        ch.has_legend = False
        plot = ch.plots[0]
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.show_value = False
        dl.show_category_name = False
        dl.show_percentage = True
        dl.number_format = "0%"
        dl.number_format_is_linked = False
        dl.font.size = Pt(9)
        dl.font.bold = True
        dl.font.color.rgb = RGBColor.from_string("FFFFFF")
        for k, (n, _) in enumerate(items):
            pt = plot.series[0].points[k]
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = RGBColor.from_string(colors.get(n, "35A8E0"))
        rows = len(items) + 1
        ty = y + ch_h + Inches(0.05)
        th = min(h - ch_h - Inches(0.05), Inches(0.22) * rows)
        tb = slide.shapes.add_table(rows, 3, x, ty, w, th).table
        tb.columns[0].width = int(w * 0.55)
        tb.columns[1].width = int(w * 0.27)
        tb.columns[2].width = w - int(w * 0.55) - int(w * 0.27)
        for i, (n, v) in enumerate(items + [("Razem", total)]):
            last = i == len(items)
            cells = [("■ " if not last else "") + n, zl(v), f"{100 * v / total:.0f}%" if total else "—"]
            for j, txt in enumerate(cells):
                c = tb.cell(i, j)
                c.margin_top = c.margin_bottom = Emu(0)
                c.margin_left = c.margin_right = Inches(0.04)
                c.fill.solid()
                c.fill.fore_color.rgb = RGBColor.from_string("E8F1FA" if last else ("FFFFFF" if i % 2 else "F5F9FD"))
                tf = c.text_frame
                tf.text = ""
                para = tf.paragraphs[0]
                para.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT
                if j == 0 and not last:
                    r0 = para.add_run()
                    r0.text = "■ "
                    r0.font.size = Pt(11)
                    r0.font.color.rgb = RGBColor.from_string(colors.get(n, "35A8E0"))
                    r1 = para.add_run()
                    r1.text = n
                else:
                    r1 = para.add_run()
                    r1.text = txt
                r1.font.size = Pt(9 if j == 0 else 10)
                r1.font.bold = j > 0 or last
                r1.font.color.rgb = RGBColor.from_string("173358" if j < 2 or last else colors.get(n, "173358"))
            tb.rows[i].height = int(th / rows)


def spis_links(prs):
    targets = {}
    for s in prs.slides:
        for k in range(1, 11):
            if W.tagged(s, f"sekcja{k}") is not None and k not in targets:
                targets[k] = s
    spis = W.find_slide(prs, tag="spis1")
    if spis is None:
        return
    for k, target in targets.items():
        sh = W.tagged(spis, f"spis{k}")
        if sh is not None:
            with contextlib.suppress(Exception):
                sh.click_action.target_slide = target


def leftovers(path):
    """Kontrola: znaczniki, które zostały w gotowym pliku (powinno być pusto)."""
    from pptx import Presentation
    prs = Presentation(str(path))
    out = []
    for i, s in enumerate(prs.slides, 1):
        for t in W.leftover(s):
            out.append((i, t))
    return out
