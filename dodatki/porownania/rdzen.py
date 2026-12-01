"""Porównania ubezpieczeń — słownik ryzyk, kwoty, baza (Sebastian 2.37)."""
import contextlib, datetime as dt, json, re, sqlite3, unicodedata
from pathlib import Path

# kod, nazwa dla klienta, rodzaj sumy: suma (jednorazowo), dzien (zł za dzień), miesiac (zł miesięcznie), flaga (bez kwoty)
RISKS = [
    ("smierc", "Śmierć z dowolnej przyczyny", "suma"),
    ("smierc_nw", "Śmierć w wyniku nieszczęśliwego wypadku", "suma"),
    ("smierc_kom", "Śmierć w wypadku komunikacyjnym", "suma"),
    ("uszczerbek", "Trwały uszczerbek na zdrowiu w wyniku NW (suma za 100%)", "suma"),
    ("zlamania", "Złamania, oparzenia, urazy w wyniku NW", "suma"),
    ("zachorowanie", "Poważne zachorowanie", "suma"),
    ("nowotwor", "Nowotwór", "suma"),
    ("operacje", "Operacje chirurgiczne", "suma"),
    ("szpital", "Pobyt w szpitalu z powodu choroby", "dzien"),
    ("szpital_nw", "Pobyt w szpitalu w wyniku NW", "dzien"),
    ("niezdolnosc", "Trwała niezdolność do pracy", "suma"),
    ("inwalidztwo", "Niezdolność do samodzielnej egzystencji / inwalidztwo", "suma"),
    ("czasowa", "Czasowa niezdolność do pracy / utrata dochodu", "miesiac"),
    ("leczenie", "Leczenie i świadczenia medyczne (leki, rehabilitacja, assistance)", "suma"),
    ("dziecko", "Ryzyka dziecka (urodzenie, zachorowanie, śmierć)", "suma"),
    ("malzonek", "Ryzyka małżonka / partnera", "suma"),
    ("zwolnienie", "Zwolnienie z opłacania składek", "flaga"),
    ("inne", "Inne świadczenie", "suma"),
]
CODES = [r[0] for r in RISKS]
LABEL = {r[0]: r[1] for r in RISKS}
KIND = {r[0]: r[2] for r in RISKS}
UNIT = {"suma": "zł", "dzien": "zł/dzień", "miesiac": "zł/mies.", "flaga": ""}

# kolejność ma znaczenie: najpierw dokładniejsze
_KEYS = [
    ("smierc_kom", r"(smierc|zgon).*(komunikac|drogow)|(komunikac|drogow).*(smierc|zgon)"),
    ("smierc_nw", r"(smierc|zgon).*(wypadk|\bnw\b|nieszczesl)|(wypadk|\bnw\b|nieszczesl).*(smierc|zgon)"),
    ("szpital_nw", r"szpital.*(wypadk|\bnw\b|nieszczesl)|(wypadk|\bnw\b|nieszczesl).*szpital"),
    ("szpital", r"szpital|hospitaliz"),
    ("uszczerbek", r"uszczerb|trwal\w* (uszkodz|uszczerb)"),
    ("zlamania", r"zlaman|oparzen|uraz|zwichni"),
    ("nowotwor", r"nowotw|onkolog|rak\b"),
    ("zachorowanie", r"zachorowan|powazn\w* chor|ciezk\w* chor|choroby powazne|critical"),
    ("operacje", r"operac|zabieg\w* chirurg"),
    ("inwalidztwo", r"samodzieln\w* egzyst|inwalid"),
    ("czasowa", r"czasow|utrat\w* dochod|zwolnien\w* lekarsk|niezdoln\w* do pracy.*(dzien|miesi|czasow)"),
    ("niezdolnosc", r"niezdoln"),
    ("zwolnienie", r"zwolnien\w* z (oplacania |opłacania )?skladek|przejeci\w* oplacania"),
    ("dziecko", r"dzieck|urodzen|osierocen"),
    ("malzonek", r"malzon|partner"),
    ("leczenie", r"leczen|leki|rehabilit|assistance|ambulator|konsultac|wizyt\w* lekarsk|medyczn"),
    ("smierc", r"smierc|zgon|na zycie|ubezpieczenie zycia|umowa podstawowa"),
]


def plain(s):
    s = unicodedata.normalize("NFKD", str(s or "").replace("ł", "l").replace("Ł", "L"))
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()


def risk_code(name):
    """Kod ryzyka z nazwy (z polisy, OWU, wyceny albo od modelu)."""
    n = str(name or "").strip()
    if n in CODES:
        return n
    p = plain(n)
    for code, rx in _KEYS:
        if re.search(rx, p):
            return code
    return "inne"


def parse_pln(v):
    """'100 000,00 zł' → 100000.0; '150 zł/dzień' → 150.0; 1.5 tys. → 1500; brak → 0."""
    if isinstance(v, (int, float)):
        return float(v)
    s = plain(v).replace("\xa0", " ")
    m = re.search(r"\d[\d \.]*(?:,\d+)?", s)
    if not m:
        return 0.0
    num = m.group(0).strip()
    if "," in num:
        num = num.replace(" ", "").replace(".", "").replace(",", ".")
    else:
        parts = num.replace(" ", ".").split(".")
        num = "".join(parts[:-1]) + ("." + parts[-1] if len(parts[-1]) in (1, 2) and len(parts) > 1 else parts[-1]) if len(parts) > 1 else parts[0]
    try:
        x = float(num)
    except ValueError:
        return 0.0
    rest = s[m.end():m.end() + 8]
    if re.match(r"\s*(tys|k\b)", rest):
        x *= 1000
    elif re.match(r"\s*(mln|milion)", rest):
        x *= 1_000_000
    return round(x, 2)


def money(x, unit="zł"):
    x = float(x or 0)
    s = f"{x:,.2f}".replace(",", " ").replace(".", ",")
    s = s[:-3] if s.endswith(",00") else s
    return f"{s} {unit}".strip()


def num(x):
    """Liczba do pola formularza: 200000.0 → '200000', 12.5 → '12.5', pusto → ''."""
    if x in (None, ""):
        return ""
    x = float(x)
    return str(int(x)) if x == int(x) else f"{x:.2f}".rstrip("0")


PESEL = re.compile(r"\b(\d{2})(\d{2})(\d{2})\d{5}\b")


def age_from_pesel(text, today=None):
    today = today or dt.date.today()
    for m in PESEL.finditer(text or ""):
        yy, mm, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
        century = {0: 1900, 20: 2000, 40: 2100, 80: 1800}.get(mm - mm % 20, 1900)
        with contextlib.suppress(ValueError):
            born = dt.date(century + yy, mm % 20, dd)
            return today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    return None


def mask(text):
    """Bez PESEL-u, numerów kont, telefonów i maili — do modelu i do bazy idzie tylko to, co potrzebne do porównania."""
    t = PESEL.sub("[PESEL]", text or "")
    t = re.sub(r"\b(?:PL)?\d{2}(?: ?\d{4}){6}\b", "[KONTO]", t)
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[MAIL]", t)
    t = re.sub(r"(?<!\d)(?:\+?48[ -]?)?\d{3}[ -]?\d{3}[ -]?\d{3}(?!\d)", "[TELEFON]", t)
    return t


# ================================================================ baza

SCHEMA = """
CREATE TABLE IF NOT EXISTS produkty(id INTEGER PRIMARY KEY, firma TEXT, produkt TEXT, owu_plik TEXT DEFAULT '', karta TEXT DEFAULT '{}',
    status TEXT DEFAULT 'czeka', blad TEXT DEFAULT '', dodano TEXT, aktywny INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS sprawy(id INTEGER PRIMARY KEY, utworzono TEXT, zmieniono TEXT, nazwa TEXT, polisa_plik TEXT DEFAULT '',
    tekst TEXT DEFAULT '', dane TEXT DEFAULT '{}', status TEXT DEFAULT 'czeka', blad TEXT DEFAULT '', wynik TEXT DEFAULT '{}',
    wybrany INTEGER DEFAULT -1, pdf TEXT DEFAULT '', zip TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS wyceny(id INTEGER PRIMARY KEY, sprawa INTEGER, firma TEXT DEFAULT '', produkt TEXT DEFAULT '', plik TEXT DEFAULT '',
    skladniki TEXT DEFAULT '[]', skladka REAL DEFAULT 0, status TEXT DEFAULT 'gotowa', blad TEXT DEFAULT '', uwagi TEXT DEFAULT '', dodano TEXT);
"""


def db(path):
    c = sqlite3.connect(str(path), timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def stamp():
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M")


def jload(s, default):
    with contextlib.suppress(Exception):
        v = json.loads(s or "")
        if isinstance(v, type(default)):
            return v
    return default


def jdump(v):
    return json.dumps(v, ensure_ascii=False)


def safe_name(name):
    base = re.sub(r"[^\w.\-]+", "_", plain(Path(str(name or "plik")).name))[-80:].strip("._")
    return base or "plik"
