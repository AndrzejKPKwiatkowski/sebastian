"""Kampanie mailowe — baza, etapy, słowniki (Sebastian 2.39)."""
import contextlib, datetime as dt, json, re, sqlite3, time, unicodedata

TYPY = {
    "rekrutacja": ("Rekrutacja", ["wyslano", "odpowiedz", "spotkanie", "decyzja", "umowa"]),
    "klienci": ("Pozyskanie klientów", ["wyslano", "odpowiedz", "spotkanie", "analiza", "sprzedaz"]),
    "szkolenia": ("Szkolenia / benefit (np. prywatne L4)", ["wyslano", "odpowiedz", "spotkanie", "szkolenie", "sprzedaz"]),
}
ETAP = {"wyslano": "wysłano", "odpowiedz": "odpowiedział(a)", "spotkanie": "spotkanie / rozmowa", "decyzja": "decyzja",
        "umowa": "podpisana umowa agencyjna", "analiza": "analiza", "sprzedaz": "sprzedaż", "szkolenie": "szkolenie / prezentacja",
        "odmowa": "odmowa", "zly_adres": "zły adres"}
ZAMKNIETE = ("odmowa", "zly_adres")
DECYZJE = {"odpisalem": "odpisałem / zajmę się tym", "spotkanie": "umawiamy spotkanie", "pozniej": "wrócić za 30 dni",
           "wypisz": "wypisać — nie wysyłać więcej", "zamknij": "zamknąć bez działań", "przejrzane": "przejrzane (automat / zwrotka)",
           "auto": "odpisałem (Sebastian widział Twój mail / WhatsApp)"}
ETYKIETY = {"zainteresowany": "zainteresowany", "pytanie": "pytanie", "pozniej": "później", "nie": "nie, dziękuję",
            "wypisz": "wypisz mnie", "autoodpowiedz": "autoodpowiedź / urlop", "zly_adres": "zły adres", "inne": "inne"}
CIEPLE = ("zainteresowany", "pytanie", "inne", "pozniej")

SCHEMA = """
CREATE TABLE IF NOT EXISTS kampanie(id INTEGER PRIMARY KEY, klucz TEXT UNIQUE, nazwa TEXT, typ TEXT DEFAULT 'rekrutacja',
    status TEXT DEFAULT 'propozycja', cel_etap TEXT DEFAULT '', cel_liczba INTEGER DEFAULT 0, termin TEXT DEFAULT '',
    temat TEXT DEFAULT '', pierwsza REAL DEFAULT 0, ostatnia REAL DEFAULT 0, utworzono TEXT, rodzic INTEGER DEFAULT 0, wariant TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS wyslane(msgid TEXT PRIMARY KEY, kiedy REAL, email TEXT, nazwa TEXT DEFAULT '', temat TEXT DEFAULT '',
    klucz TEXT DEFAULT '', kampania INTEGER DEFAULT 0, rodzaj TEXT DEFAULT 'osobisty');
CREATE INDEX IF NOT EXISTS ix_wysl_email ON wyslane(email);
CREATE INDEX IF NOT EXISTS ix_wysl_klucz ON wyslane(klucz);
CREATE INDEX IF NOT EXISTS ix_wysl_kamp ON wyslane(kampania);
CREATE TABLE IF NOT EXISTS osoby(email TEXT PRIMARY KEY, nazwa TEXT DEFAULT '', telefon TEXT DEFAULT '', etap TEXT DEFAULT 'wyslano',
    etykieta TEXT DEFAULT '', kampania INTEGER DEFAULT 0, ostatni_od REAL DEFAULT 0, ostatni_do REAL DEFAULT 0,
    ostatnie_spotkanie REAL DEFAULT 0, notatka TEXT DEFAULT '', nastepny_krok TEXT DEFAULT '', odlozone_do REAL DEFAULT 0,
    etap_recznie INTEGER DEFAULT 0, zmieniono TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_osoby_kamp ON osoby(kampania);
CREATE TABLE IF NOT EXISTS zdarzenia(id INTEGER PRIMARY KEY, zrodlo TEXT UNIQUE, email TEXT, kiedy REAL, rodzaj TEXT,
    kampania INTEGER DEFAULT 0, tytul TEXT DEFAULT '', tresc TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_zd_email ON zdarzenia(email, kiedy);
CREATE TABLE IF NOT EXISTS odpowiedzi(msgid TEXT PRIMARY KEY, email TEXT, kiedy REAL, temat TEXT DEFAULT '', tresc TEXT DEFAULT '',
    auto INTEGER DEFAULT 0, etykieta TEXT DEFAULT '', streszczenie TEXT DEFAULT '', status TEXT DEFAULT 'czeka', kampania INTEGER DEFAULT 0,
    kanal TEXT DEFAULT 'mail', obsluzona INTEGER DEFAULT 0, decyzja TEXT DEFAULT '', kiedy_decyzja TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_odp_obsl ON odpowiedzi(obsluzona, kiedy);
CREATE TABLE IF NOT EXISTS nie_wysylac(email TEXT PRIMARY KEY, powod TEXT, kiedy TEXT);
CREATE TABLE IF NOT EXISTS klienci(email TEXT PRIMARY KEY, kiedy TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def db(path):
    c = sqlite3.connect(str(path), timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    cols = {r[1] for r in c.execute("PRAGMA table_info(kampanie)")}
    for col, d in (("rodzic", "INTEGER DEFAULT 0"), ("wariant", "TEXT DEFAULT ''")):      # 2.40: podkampanie
        if col not in cols:
            c.execute(f"ALTER TABLE kampanie ADD COLUMN {col} {d}")
    c.commit()
    return c


def family(c, cid):
    """Kampania główna + jej podkampanie (warianty) — do liczenia razem."""
    return [cid] + [r[0] for r in c.execute("SELECT id FROM kampanie WHERE rodzic=? AND status<>'ukryta'", (cid,))]


def guess_type(text):
    t = plain(text)
    return "rekrutacja" if re.search(r"rekrut|posredn|wspolprac\w* w posrednictw|zesp", t) else \
        "szkolenia" if re.search(r"\bl4\b|szkol|benefit", t) else "klienci"


def meta_get(c, k, default=""):
    r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else default


def meta_set(c, k, v):
    c.execute("INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)", (k, str(v)))


def plain(s):
    s = unicodedata.normalize("NFKD", str(s or "").replace("ł", "l").replace("Ł", "L"))
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()


def stamp(ts=None):
    return dt.datetime.fromtimestamp(ts or time.time()).strftime("%Y-%m-%d %H:%M")


def day(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%d.%m.%Y") if ts else "—"


def ago(ts, now=None):
    if not ts:
        return "—"
    d = int(((now or time.time()) - ts) // 86400)
    return "dziś" if d <= 0 else "wczoraj" if d == 1 else f"{d} dni temu"


EMAIL = re.compile(r"[\w.+'-]+@[\w-]+(?:\.[\w-]+)+")


def norm_email(e):
    m = EMAIL.search(str(e or ""))
    return m.group(0).lower().strip(".") if m else ""


def phone(text):
    """Polski numer komórkowy/stacjonarny z podpisu → 48XXXXXXXXX (bez numerów kont i NIP-ów)."""
    for m in re.finditer(r"(?<![\d/])(?:\+?48[\s.-]?)?(\d{3})[\s.-]?(\d{3})[\s.-]?(\d{3})(?![\d/])", text or ""):
        before = plain((text or "")[max(0, m.start() - 25):m.start()])
        if re.search(r"nip|regon|krs|konto|rachun|pesel|nr\s*polisy", before):
            continue
        digits = "".join(m.groups())
        if digits[0] in "45678" or re.search(r"tel|kom|mob|phone|\+48|\b48", before):
            return "48" + digits
    return ""


def stages(typ):
    return TYPY.get(typ, TYPY["rekrutacja"])[1]


def stage_index(typ, etap):
    st = stages(typ)
    return st.index(etap) if etap in st else (1 if etap == "odmowa" else 0)


def advance(c, email, etap, typ="rekrutacja"):
    """Etap tylko do przodu (ręcznie ustawionego Sebastian nie cofa ani nie nadpisuje); odmowa/zły adres zamykają."""
    r = c.execute("SELECT etap, etap_recznie FROM osoby WHERE email=?", (email,)).fetchone()
    if not r:
        return
    if r["etap_recznie"] and etap not in ZAMKNIETE:
        return
    cur = r["etap"]
    if etap in ZAMKNIETE:
        if cur in ("wyslano", "odpowiedz") or etap == "zly_adres":
            c.execute("UPDATE osoby SET etap=?, zmieniono=? WHERE email=?", (etap, stamp(), email))
        return
    if cur in ZAMKNIETE and etap != "spotkanie":
        return
    if cur in ZAMKNIETE or stage_index(typ, etap) > stage_index(typ, cur):
        c.execute("UPDATE osoby SET etap=?, zmieniono=? WHERE email=?", (etap, stamp(), email))


def event(c, src, email, when, kind, campaign=0, title="", text=""):
    """Zdarzenie na osi czasu osoby (idempotentne po źródle)."""
    with contextlib.suppress(sqlite3.IntegrityError):
        c.execute("INSERT INTO zdarzenia(zrodlo,email,kiedy,rodzaj,kampania,tytul,tresc) VALUES(?,?,?,?,?,?,?)",
                  (src, email, when, kind, campaign, title[:200], text[:600]))
        col = {"odpowiedz": "ostatni_od", "whatsapp_od": "ostatni_od", "moj_mail": "ostatni_do", "whatsapp_do": "ostatni_do",
               "spotkanie": "ostatnie_spotkanie"}.get(kind)
        if col:
            c.execute(f"UPDATE osoby SET {col}=MAX({col}, ?) WHERE email=?", (when, email))
        return True
    return False


def dont_send(c, email, why):
    c.execute("INSERT OR IGNORE INTO nie_wysylac(email,powod,kiedy) VALUES(?,?,?)", (email, why, stamp()))


def jdump(v):
    return json.dumps(v, ensure_ascii=False)
