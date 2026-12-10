"""Kalkulacje — dane, baza i drobne narzędzia (Sebastian 2.42)."""
import contextlib, datetime as dt, json, re, sqlite3, unicodedata

PORTALE = {
    "warta": "Warta Ochrona",
    "vienna": "Vienna Life — Vie na Życie",
    "simplea": "Simplea",
    "leadenhall": "Leadenhall — ubezpieczenie na życie",
}
KOLEJNOSC = ["vienna", "warta", "simplea", "leadenhall"]

# Kody zawodów sprawdzone w portalach; dla innych zawodów Sebastian szuka kodu Warty w słowniku portalu.
WARTA_ZAWOD = {1: ("P33", "1"), 2: ("P143", "2"), 3: ("P143", "2")}
LH_ZAWOD = {1: ("ADMINISTRATIVE_EMPLOYEE", "KLASA_1"), 2: ("FITTER", "KLASA_3"), 3: ("FITTER", "KLASA_3")}

SCHEMA = """
CREATE TABLE IF NOT EXISTS kalkulacje(id INTEGER PRIMARY KEY, klient TEXT, dane TEXT, status TEXT DEFAULT 'czeka',
    pliki TEXT DEFAULT '{}', wyniki TEXT DEFAULT '{}', propozycje TEXT DEFAULT '{}', dziennik TEXT DEFAULT '',
    blad TEXT DEFAULT '', utworzono TEXT, zmieniono TEXT);
"""


def db(path):
    c = sqlite3.connect(str(path), timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    have = {r[1] for r in c.execute("PRAGMA table_info(kalkulacje)")}
    for col, decl in (("wlasciciel", "TEXT DEFAULT ''"), ("wlasciciel_nazwa", "TEXT DEFAULT ''"), ("powiadomiono", "INTEGER DEFAULT 0")):
        if col not in have:                                   # 2.45.17: kalkulacje asystentów z panelu Gwarantów
            c.execute(f"ALTER TABLE kalkulacje ADD COLUMN {col} {decl}")
    c.commit()
    return c


def stamp():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def jload(s, default):
    with contextlib.suppress(Exception):
        v = json.loads(s or "")
        if isinstance(v, type(default)):
            return v
    return default


def guid(s):
    """Id kalkulacji Simplei: z samego id albo z wklejonego adresu (…cover-adjust?id=0774c219-…) — 2.45.1."""
    m = re.search(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", str(s or ""))
    return m.group(0) if m else str(s or "").strip()


def plain(s):
    s = unicodedata.normalize("NFKD", str(s or "").replace("ł", "l").replace("Ł", "L"))
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()


def slug(s):
    return re.sub(r"[^A-Za-z0-9]+", "_", plain(s).title()).strip("_")[:40] or "Klient"


def money(x, unit="zł"):
    x = float(x or 0)
    s = f"{x:,.2f}".replace(",", " ").replace(".", ",")
    s = s[:-3] if s.endswith(",00") else s
    return f"{s} {unit}".strip()


def kwota(s):
    """„150 000 zł”, „1.250,50”, „200 tys.” → liczba."""
    if isinstance(s, (int, float)):
        return float(s)
    t = str(s or "").lower().replace("\xa0", " ")
    mult = 1000 if re.search(r"\btys", t) else 1
    t = re.sub(r"[^\d,.\s]", "", t).strip().replace(" ", "")
    if not t:
        return 0.0
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    with contextlib.suppress(ValueError):
        return float(t) * mult
    return 0.0


def liczby(s):
    return [int(kwota(x)) for x in re.split(r"[;,|/]\s*|\s{2,}", str(s or "")) if kwota(x) > 0]


def data_ur(s):
    """Data urodzenia z „1975-01-01”, „01.01.1975”, „1-1-1975” → date."""
    s = str(s or "").strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d-%m-%Y", "%d/%m/%Y", "%Y.%m.%d"):
        with contextlib.suppress(ValueError):
            return dt.datetime.strptime(s, fmt).date()
    raise ValueError(f"Nie rozumiem daty urodzenia „{s}” — wpisz np. 1975-01-01 albo 01.01.1975.")


def wiek(d, dzis=None):
    dzis = dzis or dt.date.today()
    return dzis.year - d.year - ((dzis.month, dzis.day) < (d.month, d.day))


def iso(d):
    return d.strftime("%Y-%m-%d")


def dmy(d):
    return d.strftime("%d-%m-%Y")


def pozycje(text):
    """„Warta Dom Komfort; 95” (po jednej w linii) → [{nazwa, kwota}]."""
    out = []
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"(.+?)[;:=\t]\s*([\d\s.,]+)\s*(zł|pln)?\s*$", line, re.I) or re.match(r"(.+?)\s+([\d.,]+)\s*(zł|pln)?\s*$", line, re.I)
        if m and kwota(m.group(2)) > 0:
            out.append({"nazwa": m.group(1).strip(" -–")[:80], "kwota": round(kwota(m.group(2)), 2)})
    return out


def osoba(form_row, dzis=None):
    """Wiersz z formularza → osoba z kompletem pól dla portali. Brakujące kody uzupełnia klasą ryzyka."""
    imie = (form_row.get("imie") or "").strip()
    if not imie:
        return None
    d = data_ur(form_row.get("dob"))
    klasa = int(form_row.get("klasa") or 1)
    klasa = min(max(klasa, 1), 3)
    w = wiek(d, dzis)
    lata = int(kwota(form_row.get("lata")) or 0) or max(10, min(25, 67 - w))
    wz, wk = WARTA_ZAWOD[klasa]
    lj, lk = LH_ZAWOD[klasa]
    p = {
        "imie": imie[:40], "nazwisko": (form_row.get("nazwisko") or "").strip()[:60], "dob": iso(d), "wiek": w,
        "zawod": (form_row.get("zawod") or ("pracownik biurowy" if klasa == 1 else "pracownik fizyczny")).strip()[:80],
        "klasa": klasa, "lata_ochrony": lata, "kredyt": int(kwota(form_row.get("kredyt"))),
        "warta_zawod": (form_row.get("warta_zawod") or "").strip().upper(), "warta_klasa": (form_row.get("warta_klasa") or "").strip(),
        "lh_job": (form_row.get("lh_job") or "").strip().upper(), "lh_klasa": (form_row.get("lh_klasa") or "").strip().upper(),
        "simplea_id": (form_row.get("simplea_id") or "").strip(),
        "dochod": str(form_row.get("dochod", "tak")).lower() not in ("", "0", "nie", "false", "off"),
        "cel": {k: int(kwota(form_row.get(f"cel_{k}"))) for k in ("zycie", "pz", "tu")},
        "lh_job_zycie": re.sub(r"[^A-Z0-9_]", "", (form_row.get("lh_job") or "").strip().upper().replace(" ", "_")),
        "dodatkowe": ryzyka_dod(form_row.get("dodatkowe")),
    }
    p["warta_kod_z_klasy"] = not p["warta_zawod"]
    p["warta_zawod"] = p["warta_zawod"] or wz
    p["warta_klasa"] = p["warta_klasa"] or wk
    p["lh_job"] = p["lh_job"] or lj
    p["lh_klasa"] = p["lh_klasa"] or lk
    return p


RYZYKA = [("pz", "Choroby (poważne zachorowanie)"), ("tu", "Uszczerbek (NW)"), ("zycie", "Życie")]


def ryzyka_dod(text):
    """„szpital 150; operacje 5000” (albo po jednym w linii) → [{nazwa, kwota}] — dodatkowe ryzyka z analizy."""
    out = []
    for part in re.split(r"[;\n]+", str(text or "")):
        part = part.strip(" ,")
        if not part:
            continue
        m = re.match(r"(.+?)[\s:=-]+([\d\s.,]+(?:\s*tys\.?)?)\s*(zł|pln)?(\s*/\s*\w+)?\s*$", part, re.I)
        if m and kwota(m.group(2)) > 0:
            out.append({"nazwa": m.group(1).strip(" -–:")[:60], "kwota": int(kwota(m.group(2))), "jedn": (m.group(4) or "").strip()})
        else:
            out.append({"nazwa": part[:60], "kwota": 0, "jedn": ""})
    return out[:8]


def cele(p, st):
    """Sumy z analizy (wpisuje planer): choroby, uszczerbek, życie; puste → kredyt / ustawienia."""
    c = dict(p.get("cel") or {})
    zycie = c.get("zycie") or (max(50000, int(round(p["kredyt"] / 10000.0)) * 10000) if p.get("kredyt") else 0) \
        or int(kwota(st.get("cel_zycie", 200000)))
    return {"zycie": zycie, "pz": c.get("pz") or int(kwota(st.get("cel_pz", 100000))),
            "tu": c.get("tu") or int(kwota(st.get("cel_tu", 50000)))}


def poziomy(cel, procenty, krok=10000, minimum=None):
    """Cel × „100,70,50” % → poziomy sum zaokrąglone do kroku, od najwyższego."""
    minimum = minimum or krok
    vals = {max(minimum, int(cel * x / 100.0 / krok + 0.5) * krok) for x in liczby(procenty) or [100]} if cel else {0}
    return sorted(vals, reverse=True)


def szpital(p, st):
    """Pobyt w szpitalu (Vienna SZP, zł za dzień) z dodatkowych ryzyk osoby; inaczej z ustawień (0 = bez)."""
    for r in p.get("dodatkowe") or []:
        if "szpital" in plain(r["nazwa"]) and r["kwota"]:
            return int(r["kwota"])
    return int(kwota(st.get("vienna_szpital", 0)))


def sumy_zycia(p, ustawienia):
    """Warianty sumy na życie: z kredytu (100/75/50 %), inaczej z ustawień."""
    if p.get("kredyt"):
        k = p["kredyt"]
        vals = [max(50000, int(round(k * f / 10000.0)) * 10000) for f in (1.0, 0.75, 0.5)]
    else:
        vals = liczby(ustawienia.get("zycie_sumy", "200000,150000,100000"))
    return sorted(set(vals), reverse=True)[:3] or [100000]


def nazwa(p):
    return (p["imie"] + " " + p.get("nazwisko", "")).strip()
