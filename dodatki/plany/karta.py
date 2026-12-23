"""Karta „Analiza finansowa” (PDF) → dane planu. Tekst i pola formularza z PDF, potem lokalny model układa je w JSON;
liczby sprawdzam i dopełniam regułami (saldo, rezerwa 6×, podział salda). Wszystko do poprawienia w formularzu planera."""
import contextlib, json, math, re
from pathlib import Path

PROMPT = """Jesteś asystentem planera finansowego inPartners. Poniżej tekst wypełnionej karty „Analiza finansowa” klienta
(PDF; kolejność tekstu bywa pomieszana, pola formularza podane jako „nazwa: wartość”). Wyciągnij dane DOKŁADNIE z karty —
niczego nie wymyślaj; czego nie ma, zostaw puste (0, "" lub []). Kwoty w zł jako liczby (bez spacji i „zł”).

Zwróć JSON:
{{"klient": "imiona do tytułu planu, np. Katarzyna i Wojciech",
 "osoby": [{{"imie": "", "nazwisko": "", "wiek": 0, "zawod": "", "dochod": 0}}],
 "dochod": 0, "wydatki": 0, "saldo": 0,
 "wydatki_lista": [{{"nazwa": "", "kwota": 0}}],
 "zobowiazania": [{{"rodzaj": "", "rata": 0, "pozostalo": 0}}],
 "rezerwa_aktualna": 0, "rezerwa_cel": 0,
 "do_dyspozycji": 0,
 "przeznaczam": {{"rezerwa": 0, "zabezpieczenie": 0, "oszczednosci": 0, "inwestycje": 0}},
 "majatek": [{{"nazwa": "", "kwota": 0}}],
 "cele": [{{"nazwa": "", "kwota": 0, "posiadane": 0, "miesiace": 0, "rodzaj": "krótkoterminowy|długoterminowy"}}],
 "zabezpieczenie_cele": [{{"osoba": "", "zgon": 0, "choroby": 0, "uszczerbek": 0}}],
 "polisy_posiadane": "co klient ma (polisy, grupówki, OC) — krótko",
 "dzieci": [{{"imie": "", "rok_urodzenia": 0}}],
 "uwagi": ["najważniejsze wnioski i rzeczy do zwrócenia uwagi z karty — do 6 punktów"]}}

Wskazówki: „PODZIAŁ SALDA DO PLANU FINANSOWEGO” → do_dyspozycji i przeznaczam (rezerwa / zabezpieczenie zdrowotne /
oszczędności na… / kapitał inwestycyjny); „Stan aktualny” rezerwy → rezerwa_aktualna, „Stan docelowy” → rezerwa_cel.
Przy zakresach sum (np. „277k – 462k”) w zabezpieczenie_cele wpisz górną wartość. Cel bez kwoty — kwota 0.

KARTA:
{tekst}
"""

LIST_PROMPT = """Napisz list „Na początek” od planera finansowego do klientów — pierwszy slajd ich planu finansowego.
Styl jak w tym przykładzie (osobisty, na „Ty”/„Wy”, szczery, ciepły, bez emoji, bez obietnic zysków):
„Wojtek, stary, wchodzimy w coś nowego.” / „Na początek: nie bój się. Jestem tu z Tobą, żeby te zmiany wprowadzić w życie – krok
po kroku, nie wszystko naraz.” / „Powiem szczerze, jak to widzę. Zarabiacie z Kasią dobrze, ale Wasza rezerwa to dziś 3 468 zł…”
/ „Ślub, samochód, z czasem Norwegia… Żeby na to wszystko było miejsce, najpierw budujemy fundament.” / „Nie musisz dziś wiedzieć
wszystkiego… Decyzje należą do Was, a ja pilnuję, żeby plan działał.”
Użyj prawdziwych liczb i celów z danych. Nagłówek: krótki (do 60 znaków), z imieniem. Cztery akapity po 1–3 zdania.
Bez podpisu (podpis „{planer_imie}” dodaje szablon).
Zwróć JSON: {{"naglowek": "…", "akapity": ["…", "…", "…", "…"]}}

DANE: {dane}
"""


def num(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").lower().replace("\xa0", " ")
    m = re.search(r"-?\d[\d\s.,]*", s)
    if not m:
        return 0.0
    t = m.group(0).strip().replace(" ", "").rstrip(".,")
    if "," in t and "." in t:                          # oba separatory: ostatni to część dziesiętna
        dec = "," if t.rfind(",") > t.rfind(".") else "."
        t = t.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in t:
        t = t.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
    elif "." in t and re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    with contextlib.suppress(ValueError):
        val = float(t)
        if re.search(r"\d\s*k\b", s) and val < 10000:
            val *= 1000
        return val
    return 0.0


def pdf_fields(path):
    """Pola formularza karty (AcroForm) → {nazwa: wartość}."""
    out = {}
    with contextlib.suppress(Exception):
        import pymupdf as fitz
        for page in fitz.open(str(path)):
            for w in page.widgets() or []:
                v = str(w.field_value or "").strip()
                if v and v.lower() not in ("off", "false") and w.field_name not in out:
                    out[w.field_name] = v
    return out


def pdf_text(path):
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8", errors="ignore")
    parts, fields = [], []
    try:
        import pymupdf as fitz
        doc = fitz.open(str(path))
        for page in doc:
            parts.append(page.get_text())
            for w in page.widgets() or []:
                v = str(w.field_value or "").strip()
                if v and v.lower() not in ("off", "false"):
                    fields.append(f"{w.field_name}: {v}")
    except ImportError:
        from pypdf import PdfReader
        rd = PdfReader(str(path))
        parts = [p.extract_text() or "" for p in rd.pages]
        with contextlib.suppress(Exception):
            for k, f in (rd.get_fields() or {}).items():
                v = str(f.get("/V") or "").strip()
                if v and v not in ("/Off",):
                    fields.append(f"{k}: {v}")
    text = "\n".join(parts)
    if fields:
        text += "\n\nPOLA FORMULARZA:\n" + "\n".join(fields)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def defaults(st, klient=""):
    return {"klient": klient, "osoby": [{"imie": "", "nazwisko": "", "wiek": 0, "zawod": "", "dochod": 0}], "dochod": 0,
            "wydatki": 0, "saldo": 0, "wydatki_lista": [], "zobowiazania": [], "rezerwa_aktualna": 0, "rezerwa_cel": 0,
            "do_dyspozycji": 0, "przeznaczam": {"rezerwa": 0, "zabezpieczenie": 0, "oszczednosci": 0, "inwestycje": 0},
            "majatek": [], "cele": [], "zabezpieczenie_cele": [], "polisy_posiadane": "", "dzieci": [], "uwagi": [], "list": "",
            "test": {"zdany": False, "poziom": ""}, "kapital_start": 0, "kredyt": False, "kredyt_rata": 0, "ike_ma": False,
            "ikze_ma": False, "kpp": {"lata": int(st.get("kpp_lata", 20) or 20), "zysk": 0, "kwota": 0},
            "kalkulacja_id": "", "oferty_ids": [], "emerytura": True}


def normalize(d, st):
    """Liczby, sumy kontrolne i domyślne wartości — model bywa niedokładny, plan ma się zgadzać."""
    out = defaults(st, str(d.get("klient") or ""))
    for k in ("dochod", "wydatki", "saldo", "rezerwa_aktualna", "rezerwa_cel", "do_dyspozycji", "kapital_start", "kredyt_rata"):
        out[k] = round(num(d.get(k)))
    out["osoby"] = [{"imie": str(o.get("imie") or "").strip(), "nazwisko": str(o.get("nazwisko") or "").strip(),
                     "wiek": int(num(o.get("wiek"))), "zawod": str(o.get("zawod") or "").strip(), "dochod": round(num(o.get("dochod")))}
                    for o in d.get("osoby") or [] if isinstance(o, dict) and (o.get("imie") or o.get("dochod"))] or out["osoby"]
    out["wydatki_lista"] = [{"nazwa": str(x.get("nazwa") or "").strip(), "kwota": round(num(x.get("kwota")))}
                            for x in d.get("wydatki_lista") or [] if isinstance(x, dict) and x.get("nazwa")]
    out["zobowiazania"] = [{"rodzaj": str(x.get("rodzaj") or "").strip(), "rata": round(num(x.get("rata"))),
                            "pozostalo": round(num(x.get("pozostalo")))} for x in d.get("zobowiazania") or []
                           if isinstance(x, dict) and (x.get("rodzaj") or x.get("rata"))]
    out["majatek"] = [{"nazwa": str(x.get("nazwa") or "").strip(), "kwota": round(num(x.get("kwota")))}
                      for x in d.get("majatek") or [] if isinstance(x, dict) and x.get("nazwa")]
    out["cele"] = [{"nazwa": str(x.get("nazwa") or "").strip(), "kwota": round(num(x.get("kwota"))), "posiadane": round(num(x.get("posiadane"))),
                    "miesiace": int(num(x.get("miesiace"))), "rodzaj": str(x.get("rodzaj") or "")}
                   for x in d.get("cele") or [] if isinstance(x, dict) and x.get("nazwa")]
    out["zabezpieczenie_cele"] = [{"osoba": str(x.get("osoba") or "").strip(), "zgon": round(num(x.get("zgon"))),
                                   "choroby": round(num(x.get("choroby"))), "uszczerbek": round(num(x.get("uszczerbek")))}
                                  for x in d.get("zabezpieczenie_cele") or [] if isinstance(x, dict)]
    p = d.get("przeznaczam") or {}
    out["przeznaczam"] = {k: round(num(p.get(k))) for k in ("rezerwa", "zabezpieczenie", "oszczednosci", "inwestycje")}
    out["polisy_posiadane"] = str(d.get("polisy_posiadane") or "")[:800]
    out["dzieci"] = [x for x in d.get("dzieci") or [] if isinstance(x, dict) and x.get("imie")]
    out["uwagi"] = [str(x).strip()[:300] for x in d.get("uwagi") or [] if str(x).strip()][:8]
    out["list"] = str(d.get("list") or "")
    if not out["dochod"]:
        out["dochod"] = sum(o["dochod"] for o in out["osoby"])
    if not out["wydatki"] and out["wydatki_lista"]:
        out["wydatki"] = sum(x["kwota"] for x in out["wydatki_lista"]) + sum(x["rata"] for x in out["zobowiazania"])
    if not out["saldo"] and out["dochod"]:
        out["saldo"] = out["dochod"] - out["wydatki"]
    if not out["rezerwa_cel"] and out["wydatki"]:
        k = float(st.get("rezerwa_krotnosc", 6) or 6)
        out["rezerwa_cel"] = int(math.floor(out["wydatki"] * k / 100) * 100)
    if not out["do_dyspozycji"]:
        out["do_dyspozycji"] = sum(out["przeznaczam"].values())
    out["kpp"]["kwota"] = out["przeznaczam"]["inwestycje"]
    if not out["klient"]:
        out["klient"] = " i ".join(o["imie"] for o in out["osoby"] if o["imie"])
    return out


def upper(v):
    """„277k - 462k PLN” → 462000 (górna wartość zakresu); „20 000 PLN” → 20000."""
    parts = re.split(r"\s[-–]\s", str(v or ""))
    return max((num(p) for p in parts), default=0)


CELE_PROMPT = """Cele klientów z karty analizy finansowej. Dla każdego celu odczytaj z jego opisu kwotę w zł (np. „40k PLN” → 40000,
„30k” → 30000; brak kwoty → 0) i za ile miesięcy od {dzis} (np. „3 lipca '27” → liczba miesięcy do tej daty; „2/3 msc” → 3;
„1 rok” → 12; brak terminu → 0). Krótki, czysty opis celu (bez kwot i terminów) w „nazwa”. Nie wymyślaj.
Zwróć JSON: {{"cele": [{{"nazwa": "", "kwota": 0, "miesiace": 0, "rodzaj": "krótkoterminowy|długoterminowy"}}]}}

CELE:
{cele}
"""


def from_fields(f, text):
    """Karta z „Kreatora karty analizy” (nazwane pola) → dane bez modelu."""
    d = {"osoby": [], "wydatki_lista": [], "zobowiazania": [], "majatek": [], "zabezpieczenie_cele": []}
    for i in range(6):
        im = f.get(f"ImieBezp.{i}")
        if not im or im.strip("- ") == "":
            continue
        m = re.match(r"\s*([^(]+?)\s*(?:\((\d+)\))?\s*$", im)
        d["osoby"].append({"imie": (m.group(1) if m else im).strip(), "wiek": int(m.group(2)) if m and m.group(2) else 0, "dochod": 0})
        z = {"osoba": (m.group(1) if m else im).strip(), "zgon": upper(f.get(f"Bezp1.0.{i}")), "choroby": upper(f.get(f"Bezp1.1.{i}")),
             "uszczerbek": upper(f.get(f"Bezp1.2.{i}"))}
        if any(z[k] for k in ("zgon", "choroby", "uszczerbek")):
            d["zabezpieczenie_cele"].append(z)
    for i in range(30):
        if f.get(f"Wydatki.{i}"):
            d["wydatki_lista"].append({"nazwa": f[f"Wydatki.{i}"], "kwota": num(f.get(f"KwotaWydatki.{i}"))})
        if f.get(f"RodzajZobowiązania.{i}") or num(f.get(f"Rata.{i}")):
            d["zobowiazania"].append({"rodzaj": f.get(f"RodzajZobowiązania.{i}", ""), "rata": num(f.get(f"Rata.{i}")),
                                      "pozostalo": num(f.get(f"Pozostało Do Spłaty.{i}"))})
    d["dochod"] = num(f.get("SumaDochodów"))
    d["wydatki"] = num(f.get("SumaWydatkówZobowiązań")) or num(f.get("Suma Wydatków"))
    d["saldo"] = num(f.get("Saldo"))
    d["rezerwa_aktualna"] = num(f.get("Stan aktualny"))
    d["rezerwa_cel"] = num(f.get("Stan docelowy"))
    d["przeznaczam"] = {"rezerwa": num(f.get("Żelazna Przeznaczam")), "zabezpieczenie": num(f.get("Zabezpieczenie zdrowotne kwota")),
                        "oszczednosci": num(f.get("Oszczędności przeznaczam")), "inwestycje": num(f.get("Kapitał Przeznaczam"))}
    d["do_dyspozycji"] = num(f.get("Saldo rzeczywiste")) or sum(d["przeznaczam"].values())
    for m in re.finditer(r"(?:\([A-ZŁ]\)\s*)?([A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż .]{2,40}?):\s*([\d][\d\s]*)\s*zł", f.get("Majątek Inwestycyjny", "")):
        name = m.group(1).strip()
        if not name.lower().startswith(("razem", "wkład", "suma")):
            d["majatek"].append({"nazwa": name, "kwota": num(m.group(2))})
    d["polisy_posiadane"] = re.sub(r"\s*\n\s*", "\n", f.get("Audyt umów", "").replace("\r", "\n")).strip()
    cele = []
    found = [(int(m.group(2)), int(m.group(1)), v) for k, v in f.items() if (m := re.fullmatch(r"Cel\.0\.(\d+)\.(\d)", k))]
    for col, _, v in sorted(found):
        if v.strip("- "):
            cele.append({"nazwa": " ".join(v.split()), "rodzaj": "krótkoterminowy" if col == 0 else "długoterminowy"})
    d["cele_tekst"] = cele
    uw = []
    for block in re.findall(r"NA CO ZWRÓCIĆ UWAGĘ\s*\n(.+?)(?=NA CO ZWRÓCIĆ UWAGĘ|\Z)", text, re.S):
        cur = None
        for ln in block.splitlines():
            ln = ln.strip()
            if ln.startswith("•"):
                cur = [ln.lstrip("• ").strip()]
                uw.append(cur)
            elif cur is not None and ln and (not re.search(r"[.?!)]$", cur[-1]) or re.search(r"\b(ok|tys|np|ok\.)\.$|\(ok\.$", cur[-1])) and len(" ".join(cur)) < 260:
                cur.append(ln)
            else:
                cur = None
    uw = list(dict.fromkeys(" ".join(x) for x in uw if len(" ".join(x)) > 15))
    d["uwagi"] = uw[:6]
    names = [o["imie"] for o in d["osoby"]]
    d["klient"] = " i ".join(names)
    return d


def extract(ctx, path, klient=""):
    import datetime as dt
    st = dict(ctx.settings())
    text = pdf_text(path)
    if len(text) < 40:
        raise ValueError("w PDF nie ma tekstu (skan?) — wpisz dane ręcznie")
    fields = pdf_fields(path) if Path(path).suffix.lower() == ".pdf" else {}
    if fields.get("SumaDochodów") or fields.get("Saldo rzeczywiste"):      # karta z Kreatora — liczby wprost z pól
        raw = from_fields(fields, text)
        cele_t = raw.pop("cele_tekst")
        raw["cele"] = [{"nazwa": c["nazwa"], "kwota": 0, "miesiace": 0, "rodzaj": c["rodzaj"]} for c in cele_t]
        if cele_t:
            with contextlib.suppress(Exception):
                got = (ctx.ask(CELE_PROMPT.format(dzis=dt.date.today().strftime("%d.%m.%Y"),
                                                  cele="\n".join(f"- [{c['rodzaj']}] {c['nazwa']}" for c in cele_t)),
                               as_json=True, max_tokens=1500, temperature=0) or {}).get("cele") or []
                if isinstance(got, list) and len(got) == len(cele_t):
                    raw["cele"] = got
    else:
        raw = ctx.ask(PROMPT.format(tekst=text[:14000]), as_json=True, max_tokens=3000, temperature=0.1) or {}
        if not isinstance(raw, dict) or not raw:
            raise ValueError("model nie zwrócił danych")
    dane = normalize(raw, st)
    if klient:
        dane["klient"] = klient
    with contextlib.suppress(Exception):
        brief = {k: dane[k] for k in ("klient", "osoby", "polisy_posiadane", "dochod", "wydatki", "saldo", "rezerwa_aktualna", "rezerwa_cel", "przeznaczam", "cele", "uwagi")}
        lst = ctx.ask(LIST_PROMPT.format(planer_imie=(st.get("planer") or "").split()[0] if st.get("planer") else "",
                                         dane=json.dumps(brief, ensure_ascii=False)[:4000]), as_json=True, max_tokens=900, temperature=0.4) or {}
        akapity = [str(x).strip() for x in lst.get("akapity") or [] if str(x).strip()]
        dane["list"] = "\n\n".join(([str(lst.get("naglowek") or "").strip()] if lst.get("naglowek") else []) + akapity) or str(lst.get("list") or "").strip()
    return dane
