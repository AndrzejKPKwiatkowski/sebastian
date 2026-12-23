"""Katalog ofert inwestycyjnych do planów: import arkusza Lion & Brick („OFERTA BPC W INPARTNERS - tabela.xlsx”) i oferty
wpisane ręcznie (np. działki Rodzinnych Inwestycji, GTI). Import pomija lokale sprzedane, zarezerwowane i przypisane
plannerowi. Prowizja (JB) nie trafia do katalogu ani na slajdy klienta."""
import contextlib, io, re

from . import karta as K

ZAJETE = re.compile(r"sprzedan|rezerw|\brez\b", re.I)
KOL = {"numer": ("NUMER LOKALU",), "kondygnacja": ("KONDYGNACJA",), "mkw": ("MKW",), "orientacja": ("ORIENTACJA",),
       "cena": ("CENA Z MEBLAMI", "CENA SPRZEDAŻY", "CENA"), "wynajem": ("SZACOWANY WYNAJEM",),
       "zysk": ("ZYSK", "STOPA ZWROTU"), "status": ("STATUS", "KTO REZERWUJE", "PLANNER"), "opis": ("OPIS",),
       "pokoje": ("ILOŚĆ POKOI",)}


def _cols(header):
    out = {}
    for i, h in enumerate(header):
        hs = str(h or "").strip().upper()
        for key, names in KOL.items():
            if key not in out and any(hs.startswith(n) for n in names):
                out[key] = i
    return out


def parse_lion_brick(data):
    """Bajty XLSX → lista wolnych lokali {nazwa, lokalizacja, cena, wynajem, zysk_proc, opis}."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    out = []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        inwestycja = str(next((v for v in rows[0] if v), ws.title)).strip()
        oddanie = next((m.group(0) for r in rows for v in r if v and (m := re.search(r"PLANOWANE ODDANIE [\d.]+", str(v)))), "")
        hi = next((i for i, r in enumerate(rows) if any(str(v or "").strip().upper().startswith("NUMER LOKALU") for v in r)), None)
        if hi is None:
            continue
        c = _cols(rows[hi])
        for r in rows[hi + 1:]:
            get = lambda k: r[c[k]] if k in c and c[k] < len(r) else None  # noqa: E731
            num = get("numer")
            if not isinstance(num, (int, float)):
                continue
            if any(v and ZAJETE.search(str(v)) for v in r) or (get("status") and str(get("status")).strip()):
                continue
            cena = K.num(get("cena"))
            if cena <= 0:
                continue
            zysk = K.num(get("zysk"))
            if 0 < zysk < 1:
                zysk *= 100
            opis = ", ".join(str(x) for x in (f"{K.num(get('mkw')):g} m²" if get("mkw") else "", get("kondygnacja"),
                                              get("orientacja"), f"{int(K.num(get('pokoje')))} pok." if get("pokoje") else "",
                                              get("opis"), oddanie.lower()) if x)
            out.append({"nazwa": f"{inwestycja} — lokal {int(num)}", "lokalizacja": inwestycja, "cena": round(cena),
                        "wynajem": round(K.num(get("wynajem"))), "zysk_proc": round(zysk, 2), "opis": opis})
    return out


def import_lion_brick(con, data, when):
    items = parse_lion_brick(data)
    con.execute("UPDATE oferty SET aktywna=0 WHERE zrodlo='lion_brick'")
    for o in items:
        con.execute("INSERT INTO oferty(zrodlo, rodzaj, nazwa, lokalizacja, cena, wynajem, zysk_proc, opis, kredyt, aktywna, dodano) "
                    "VALUES('lion_brick','nieruchomość',?,?,?,?,?,?,1,1,?)",
                    (o["nazwa"], o["lokalizacja"], o["cena"], o["wynajem"], o["zysk_proc"], o["opis"], when))
    con.commit()
    return len(items)


def add_manual(con, form, when):
    nazwa = (form.get("nazwa") or "").strip()
    if not nazwa:
        raise ValueError("podaj nazwę oferty")
    con.execute("INSERT INTO oferty(zrodlo, rodzaj, nazwa, lokalizacja, cena, wynajem, zysk_proc, opis, link, kredyt, aktywna, dodano) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,1,?)",
                ((form.get("zrodlo") or "reczna").strip()[:40], (form.get("rodzaj") or "nieruchomość").strip()[:40], nazwa[:160],
                 (form.get("lokalizacja") or "").strip()[:120], K.num(form.get("cena")), K.num(form.get("wynajem")),
                 K.num(form.get("zysk_proc")), (form.get("opis") or "").strip()[:600], (form.get("link") or "").strip()[:300],
                 1 if form.get("kredyt") else 0, when))
    con.commit()


def suggest(con, dane, limit=6):
    """Dopasowanie do planu: kapitał na start (+ ewentualny kredyt). Bez kapitału i kredytu — nic."""
    kap = float(dane.get("kapital_start") or 0)
    kredyt = bool(dane.get("kredyt"))
    if kap <= 0 and not kredyt:
        return []
    rows = [dict(r) for r in con.execute("SELECT * FROM oferty WHERE aktywna=1 ORDER BY zysk_proc DESC, cena")]
    ok = []
    for o in rows:
        if o["cena"] <= kap or (kredyt and o["kredyt"]) or (kap and o["cena"] <= kap * 5 and kredyt):
            ok.append(o)
    with contextlib.suppress(Exception):
        ok.sort(key=lambda o: (o["cena"] > kap, -o["zysk_proc"], o["cena"]))
    return ok[:limit]
