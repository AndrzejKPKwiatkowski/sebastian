"""Gwaranci — rdzeń: osoby i struktura, zasady, zajętość z kalendarzy, przydział, rezerwacje, poczta z zaproszeniami.

Wszystkie dane (linki do kalendarzy, maile, rezerwacje) leżą w data/dodatki/gwaranci/ — nigdy w repozytorium.
Z kalendarzy gwarantów zapamiętuję wyłącznie godziny zajętości (od–do), bez tytułów i opisów wydarzeń.
"""
import contextlib, datetime as dt, email.policy, imaplib, json, re, secrets, smtplib, sqlite3, ssl, subprocess, sys, unicodedata, urllib.request
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from zoneinfo import ZoneInfo

try:
    import mail_szablon as MS                                   # wspólny wygląd maili Sebastiana (folder główny)
except ImportError:                                             # pragma: no cover
    import sys as _sys
    from pathlib import Path as _P
    _sys.path.insert(0, str(_P(__file__).resolve().parents[2]))
    import mail_szablon as MS

TZ = ZoneInfo("Europe/Warsaw")
EMAIL_OK = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[A-Za-z]{2,}$")

TYPES = {"usluga": ("Usługa", 30), "serwis": ("Serwis", 60), "analiza": ("Analiza", 75), "doradztwo": ("Doradztwo", 75)}
# każdy awans = jedno spotkanie gwaranckie w tygodniu więcej; Trainee i asystenci nie są gwarantami
LADDER = {"trainee": 0, "asystent": 0, "consultant": 1, "consultant ii": 2, "planner": 3, "senior planner": 4,
          "vip planner": 5, "vip planner ii": 6}
MGR_FULL, MGR_PART = 8, 5
STATUS = {"czeka": "czeka na akceptację gwaranta", "potwierdzone": "potwierdzone", "odrzucone": "gwarant nie może",
          "anulowane": "anulowane", "wygaslo": "bez odpowiedzi — wygasło"}
ACTIVE = ("czeka", "potwierdzone")
DAYS = ["poniedziałek", "wtorek", "środa", "czwartek", "piątek", "sobota", "niedziela"]
DAYS_SHORT = ["pon", "wt", "śr", "czw", "pt", "sob", "nd"]
MONTHS = ["stycznia", "lutego", "marca", "kwietnia", "maja", "czerwca", "lipca", "sierpnia", "września", "października",
          "listopada", "grudnia"]

# Struktura zespołu NIE leży w repozytorium (dane osobowe współpracowników): czytam ją z data/dodatki/gwaranci/struktura.json
# {"osoby": [{"imie_nazwisko": "...", "stanowisko": "Planner", "przelozony": "Imię Nazwisko", "pelny_etat": false, "admin": false}, ...]}
STRUCTURE_FILE = "struktura.json"


# ================================================================ drobiazgi

def plain(s):
    s = unicodedata.normalize("NFD", str(s or "").lower()).replace("ł", "l")
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn")


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", plain(name)).strip("-")


def is_manager(position):
    return bool(re.match(r"^\s*(m[1-9]|d[1-9]|director|dyrektor)", plain(position)))


def ladder(position):
    p = plain(position).strip()
    p = re.sub(r"\s+", " ", p)
    return LADDER.get(p, 0)


def max_limit(person):
    """Najwięcej spotkań gwaranckich w tygodniu: menedżer 8 (pełny etat) / 5, reszta wg awansów."""
    if is_manager(person["stanowisko"]):
        return MGR_FULL if person["pelny_etat"] else MGR_PART
    return ladder(person["stanowisko"])


def can_guarantee(person):
    return max_limit(person) > 0


def can_calc(person):
    """2.45.17: dostęp do Kalkulatora ubezpieczeń (asystent) — nadaje Andrzej w panelu Administratora."""
    return "kalkulator" in (person or {}).get("uprawnienia", "").split(",")


def can_plan(person):
    """2.52: dostęp do „Plany finansowe” (adept) — nadaje Andrzej w panelu Administratora."""
    return "plany" in (person or {}).get("uprawnienia", "").split(",")


def set_permission(c, pid, name, on):
    p = person(c, pid)
    if not p:
        raise ValueError("Nie znalazłem tej osoby.")
    cur = {x for x in (p.get("uprawnienia") or "").split(",") if x}
    cur = (cur | {name}) if on else (cur - {name})
    c.execute("UPDATE osoby SET uprawnienia=? WHERE id=?", (",".join(sorted(cur)), pid))
    c.commit()


def hm(m):
    return f"{m // 60}:{m % 60:02d}"


def dur(m):
    h, r = divmod(int(m), 60)
    return f"{h} h {r} min" if h and r else (f"{h} h" if h else f"{r} min")


def fdate(d):
    return f"{DAYS[d.weekday()]}, {d.day} {MONTHS[d.month - 1]}"


def now(ctx=None):
    with contextlib.suppress(Exception):
        if ctx is not None:
            v = ctx.now()
            if isinstance(v, dt.datetime):
                return v.astimezone(TZ)
    return dt.datetime.now(TZ)


def iso(t):
    return t.astimezone(TZ).isoformat(timespec="minutes")


def parse(s):
    return dt.datetime.fromisoformat(s).astimezone(TZ)


def week_start(d):
    d = d.date() if isinstance(d, dt.datetime) else d
    return d - dt.timedelta(days=d.weekday())


# ================================================================ baza

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS osoby (
    id TEXT PRIMARY KEY, imie_nazwisko TEXT NOT NULL, stanowisko TEXT NOT NULL DEFAULT 'Trainee',
    przelozony TEXT NOT NULL DEFAULT '', pelny_etat INTEGER NOT NULL DEFAULT 0, email TEXT NOT NULL DEFAULT '',
    telefon TEXT NOT NULL DEFAULT '', token TEXT NOT NULL, aktywna INTEGER NOT NULL DEFAULT 1, dodano TEXT NOT NULL,
    admin INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS gwaranci (
    osoba TEXT PRIMARY KEY, kalendarze TEXT NOT NULL DEFAULT '[]', dostepnosc TEXT NOT NULL DEFAULT '[]',
    limit_tyg INTEGER NOT NULL DEFAULT 0, gotowe INTEGER NOT NULL DEFAULT 0, wstrzymany INTEGER NOT NULL DEFAULT 0,
    odczyt TEXT NOT NULL DEFAULT '', blad TEXT NOT NULL DEFAULT '', zmieniono TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS zajetosc (osoba TEXT NOT NULL, od TEXT NOT NULL, do TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS zajetosc_osoba ON zajetosc(osoba);
CREATE TABLE IF NOT EXISTS rezerwacje (
    id INTEGER PRIMARY KEY AUTOINCREMENT, adept TEXT NOT NULL, gwarant TEXT NOT NULL, typ TEXT NOT NULL,
    start TEXT NOT NULL, minuty INTEGER NOT NULL, miejsce TEXT NOT NULL DEFAULT 'online', miejsce_opis TEXT NOT NULL DEFAULT '',
    notatka TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'czeka', poziom INTEGER NOT NULL DEFAULT 3,
    kategoria TEXT NOT NULL DEFAULT '', token TEXT NOT NULL, uid TEXT NOT NULL, sekwencja INTEGER NOT NULL DEFAULT 0,
    utworzono TEXT NOT NULL, decyzja TEXT NOT NULL DEFAULT '', przypomniano INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS calcom_wolne (osoba TEXT NOT NULL, minuty INTEGER NOT NULL, start INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS calcom_wolne_osoba ON calcom_wolne(osoba);
CREATE TABLE IF NOT EXISTS poczta_kolejka (
    id INTEGER PRIMARY KEY AUTOINCREMENT, do_kogo TEXT NOT NULL, temat TEXT NOT NULL, tresc TEXT NOT NULL, html TEXT NOT NULL DEFAULT '',
    ics TEXT NOT NULL DEFAULT '', metoda TEXT NOT NULL DEFAULT 'REQUEST', proby INTEGER NOT NULL DEFAULT 0, blad TEXT NOT NULL DEFAULT '',
    utworzono TEXT NOT NULL, nastepna TEXT NOT NULL DEFAULT '', wyslano TEXT NOT NULL DEFAULT '', rezerwacja INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS konto_linki (
    token TEXT PRIMARY KEY, osoba TEXT NOT NULL, utworzono TEXT NOT NULL, wazny_do TEXT NOT NULL, uzyty TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS awaryjne (
    id INTEGER PRIMARY KEY AUTOINCREMENT, adept TEXT NOT NULL, typ TEXT NOT NULL, start TEXT NOT NULL, minuty INTEGER NOT NULL,
    miejsce TEXT NOT NULL DEFAULT 'online', miejsce_opis TEXT NOT NULL DEFAULT '', notatka TEXT NOT NULL DEFAULT '',
    uid TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'otwarta', rezerwacja INTEGER NOT NULL DEFAULT 0, utworzono TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS awaryjne_linki (
    token TEXT PRIMARY KEY, prosba INTEGER NOT NULL, gwarant TEXT NOT NULL, odpowiedz TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS prosby (
    id INTEGER PRIMARY KEY AUTOINCREMENT, imie_nazwisko TEXT NOT NULL, email TEXT NOT NULL, telefon TEXT NOT NULL DEFAULT '',
    przelozony TEXT NOT NULL DEFAULT '', utworzono TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'nowa');
"""


def db(ctx):
    con = sqlite3.connect(ctx.folder() / "gwaranci.sqlite3", timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    _add_column(con, "gwaranci", "calcom", "TEXT NOT NULL DEFAULT ''")      # 2.14.1: gwarant z cal.com zamiast linku iCal
    _add_column(con, "rezerwacje", "calcom_uid", "TEXT NOT NULL DEFAULT ''")
    _add_column(con, "osoby", "haslo", "TEXT NOT NULL DEFAULT ''")           # 2.28: konto z hasłem (wspólny link /witaj)
    _add_column(con, "gwaranci", "dodatkowa", "TEXT NOT NULL DEFAULT '[]'")  # 2.45.11: dodatkowa dostępność dla struktury / osoby
    _add_column(con, "gwaranci", "wylaczone", "TEXT NOT NULL DEFAULT '[]'")
    _add_column(con, "osoby", "uprawnienia", "TEXT NOT NULL DEFAULT ''")
    _add_column(con, "gwaranci", "nie_dla", "TEXT NOT NULL DEFAULT '[]'")    # 2.45.20: adepci, których prośby nie trafiają do tego gwaranta    # 2.45.17: np. „kalkulator” (asystent)  # 2.45.12: terminy wyłączone przez gwaranta
    if not con.execute("SELECT 1 FROM osoby LIMIT 1").fetchone():
        seed(con, ctx.folder() / STRUCTURE_FILE)
    calcom_defaults(con, ctx.folder() / STRUCTURE_FILE)
    return con


def _add_column(c, table, col, decl):
    if col not in {r[1] for r in c.execute(f"PRAGMA table_info({table})")}:
        c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")
        c.commit()


def calcom_defaults(c, path):
    """Osoby, które w struktura.json mają "calcom", dostają go podpięty od razu (raz — potem decyduje sam gwarant)."""
    rows = []
    with contextlib.suppress(Exception):
        rows = json.loads(path.read_text(encoding="utf-8")).get("osoby", [])
    for r in rows:
        ref = parse_calcom(r.get("calcom", ""))
        pid = slug(r.get("imie_nazwisko", ""))
        p = person(c, pid) if ref and pid else None
        if not p or meta_get(c, f"calcom_domyslny:{pid}") or not can_guarantee(p):
            continue
        g = guarantor(c, pid)
        save_guarantor(c, pid, calcom=ref, gotowe=1, limit_tyg=(g or {}).get("limit_tyg") or max_limit(p))
        meta_set(c, f"calcom_domyslny:{pid}", ref)


def meta_get(c, k, default=""):
    r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r["v"] if r else default


def meta_set(c, k, v):
    c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
    c.commit()


def seed(c, path):
    """Pierwsze uruchomienie: osoby ze struktura.json (po kolei — przełożony zawsze przed podwładnym)."""
    with contextlib.suppress(FileNotFoundError):
        rows = json.loads(path.read_text(encoding="utf-8")).get("osoby", [])
        import_people(c, rows)


def import_people(c, rows, update=False):
    """Dopisuje nowe osoby; z update=True poprawia też stanowisko, przełożonego, etat i uprawnienia już istniejących."""
    stamp = dt.datetime.now(TZ).isoformat(timespec="seconds")
    n = 0
    for r in rows:
        name = " ".join(str(r.get("imie_nazwisko", "")).split())
        if not name:
            continue
        boss = slug(r.get("przelozony", "")) if r.get("przelozony") else ""
        if update and person(c, slug(name)):
            c.execute("UPDATE osoby SET stanowisko=?, przelozony=?, pelny_etat=?, admin=?, aktywna=1, email=COALESCE(NULLIF(?,''), email) WHERE id=?",
                      (r.get("stanowisko", "Trainee"), boss, int(bool(r.get("pelny_etat"))), int(bool(r.get("admin"))),
                       norm_mail(r.get("email", "")) if EMAIL_OK.match(norm_mail(r.get("email", ""))) else "", slug(name)))
            n += 1
            continue
        cur = c.execute("INSERT OR IGNORE INTO osoby(id,imie_nazwisko,stanowisko,przelozony,pelny_etat,admin,email,token,dodano) VALUES(?,?,?,?,?,?,?,?,?)",
                        (slug(name), name, r.get("stanowisko", "Trainee"), boss, int(bool(r.get("pelny_etat"))), int(bool(r.get("admin"))),
                         r.get("email", ""), secrets.token_urlsafe(18), stamp))
        n += cur.rowcount
    c.commit()
    return n


def person(c, pid):
    r = c.execute("SELECT * FROM osoby WHERE id=?", (pid,)).fetchone()
    return dict(r) if r else None


def people(c):
    return {r["id"]: dict(r) for r in c.execute("SELECT * FROM osoby WHERE aktywna=1")}


def find_person(c, text):
    """Osoba po imieniu i nazwisku (w dowolnej kolejności, bez polskich znaków), albo po samym nazwisku, gdy jednoznaczne."""
    words = plain(text).split()
    if not words:
        return None
    all_ = list(people(c).values())
    for p in all_:
        n = plain(p["imie_nazwisko"]).split()
        if sorted(n) == sorted(words):
            return p
    hits = [p for p in all_ if all(w in plain(p["imie_nazwisko"]).split() for w in words)]
    return hits[0] if len(hits) == 1 else None


# ================================================================ konta (2.28): jeden wspólny link, mail służbowy, hasło

LINK_HOURS = 48
PASSWORD_MIN = 8


def norm_mail(m):
    return (m or "").strip().lower()


FIRM_DOMAIN = "inpartners.pl"                                   # maile służbowe: imie.nazwisko@inpartners.pl


def _letters(s):
    return re.sub(r"[^a-z0-9]", "", plain(s))


def firm_mail(p, domain=FIRM_DOMAIN):
    """Służbowy adres osoby wg wzoru imie.nazwisko@inpartners.pl (bez polskich znaków)."""
    w = plain(p["imie_nazwisko"]).split()
    return f"{w[0]}.{'-'.join(w[1:])}@{domain}" if len(w) >= 2 else ""


def find_by_email(c, mail, domain=FIRM_DOMAIN):
    """Osoba po mailu: najpierw mail zapisany w bazie, potem wzór imie.nazwisko@inpartners.pl
    (wielkość liter, polskie znaki, kropki i myślniki bez znaczenia). Gdy pasuje więcej niż jedna osoba — nie zgaduję."""
    m = norm_mail(mail)
    if not EMAIL_OK.match(m):
        return None
    r = c.execute("SELECT * FROM osoby WHERE lower(trim(email))=? AND aktywna=1", (m,)).fetchall()
    if r:
        return dict(r[0]) if len(r) == 1 else None
    local, _, dom = m.partition("@")
    if not domain or dom != domain.lower():
        return None
    key = _letters(local)
    hits = []
    for p in people(c).values():
        w = plain(p["imie_nazwisko"]).split()
        if len(w) >= 2 and key in (_letters("".join(w)), _letters(w[-1] + w[0])):
            hits.append(p)
    return hits[0] if len(hits) == 1 else None


def account_link(c, pid, when=None, hours=LINK_HOURS):
    """Jednorazowy link „Ustaw konto” (ważny 48 h). Poprzednie, niewykorzystane linki tej osoby przestają działać."""
    when = when or dt.datetime.now(TZ)
    c.execute("UPDATE konto_linki SET uzyty=? WHERE osoba=? AND uzyty=''", ("zastapiony", pid))
    tok = secrets.token_urlsafe(24)
    c.execute("INSERT INTO konto_linki(token,osoba,utworzono,wazny_do) VALUES(?,?,?,?)",
              (tok, pid, when.isoformat(timespec="seconds"), (when + dt.timedelta(hours=hours)).isoformat(timespec="seconds")))
    c.commit()
    return tok


def account_link_person(c, tok, when=None):
    """Osoba z ważnego, niewykorzystanego linku albo None."""
    when = when or dt.datetime.now(TZ)
    r = c.execute("SELECT * FROM konto_linki WHERE token=?", (tok or "",)).fetchone()
    if not r or r["uzyty"] or parse(r["wazny_do"]) < when:
        return None
    p = person(c, r["osoba"])
    return p if p and p.get("aktywna") else None


def password_problem(pwd, again=None):
    if len(pwd or "") < PASSWORD_MIN:
        return f"Hasło musi mieć co najmniej {PASSWORD_MIN} znaków."
    if again is not None and pwd != again:
        return "Hasła się różnią — wpisz to samo dwa razy."
    return ""


def set_password(c, pid, pwd, tok="", when=None):
    from werkzeug.security import generate_password_hash
    problem = password_problem(pwd)
    if problem:
        raise ValueError(problem)
    c.execute("UPDATE osoby SET haslo=? WHERE id=?", (generate_password_hash(pwd), pid))
    if tok:
        c.execute("UPDATE konto_linki SET uzyty=? WHERE token=?", ((when or dt.datetime.now(TZ)).isoformat(timespec="seconds"), tok))
    c.commit()


LOGIN_FAILS, LOGIN_LOCK_MIN = 8, 15


def login_locked(c, mail, when=None):
    when = when or dt.datetime.now(TZ)
    with contextlib.suppress(Exception):
        n, t = json.loads(meta_get(c, f"logowanie:{norm_mail(mail)}") or "[0, \"\"]")
        return n >= LOGIN_FAILS and t and parse(t) + dt.timedelta(minutes=LOGIN_LOCK_MIN) > when
    return False


def check_login(c, mail, pwd, when=None):
    """Osoba po mailu i haśle albo None. Po 8 błędnych próbach — 15 minut przerwy dla tego maila."""
    from werkzeug.security import check_password_hash
    when = when or dt.datetime.now(TZ)
    key = f"logowanie:{norm_mail(mail)}"
    if login_locked(c, mail, when):
        return None
    p = find_by_email(c, mail)
    if p and p.get("haslo") and check_password_hash(p["haslo"], pwd or ""):
        c.execute("DELETE FROM meta WHERE k=?", (key,))
        c.commit()
        return p
    n = 0
    with contextlib.suppress(Exception):
        n0, t = json.loads(meta_get(c, key) or "[0, \"\"]")
        n = int(n0) if t and parse(t) + dt.timedelta(minutes=LOGIN_LOCK_MIN) > when else 0
    meta_set(c, key, json.dumps([n + 1, when.isoformat(timespec="seconds")]))
    return None


def link_send_allowed(c, mail, when=None):
    """Link na ten sam mail najwyżej raz na 2 minuty i 6 razy na dobę (ochrona skrzynki przed zalewem)."""
    when = when or dt.datetime.now(TZ)
    key = f"wysylka:{norm_mail(mail)}"
    times = []
    with contextlib.suppress(Exception):
        times = [parse(x) for x in json.loads(meta_get(c, key) or "[]")]
    times = [t for t in times if t > when - dt.timedelta(days=1)]
    if (times and times[-1] > when - dt.timedelta(minutes=2)) or len(times) >= 6:
        return False
    meta_set(c, key, json.dumps([t.isoformat(timespec="seconds") for t in times + [when]]))
    return True


def import_emails(c, text):
    """Lista „Imię Nazwisko; mail” (średnik, przecinek, tabulator albo spacja przed mailem) — wpisuje maile służbowe.
    Zwraca (zapisane, [nieznane osoby], [złe linie])."""
    done, unknown, bad = 0, [], []
    for line in (text or "").splitlines():
        line = line.strip().strip("\ufeff")
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^(.*?)[\s;,\t]+<?([^\s<>;,]+@[^\s<>;,]+)>?\s*$", line)
        if not m or not EMAIL_OK.match(m.group(2)):
            bad.append(line)
            continue
        name = " ".join(m.group(1).strip(" ;,\t\"'").split())
        p = find_person(c, name)
        if not p:
            unknown.append(name)
            continue
        c.execute("UPDATE osoby SET email=? WHERE id=?", (norm_mail(m.group(2)), p["id"]))
        done += 1
    c.commit()
    return done, unknown, bad


def by_token(c, token):
    r = c.execute("SELECT * FROM osoby WHERE token=? AND aktywna=1", (token,)).fetchone()
    return dict(r) if r else None


def add_person(c, name, position="Trainee", boss="", email="", full=False):
    pid = slug(name)
    if person(c, pid):
        raise ValueError(f"{name} już jest w strukturze.")
    bossp = find_person(c, boss) if boss else None
    if boss and not bossp:
        raise ValueError(f"Nie znam przełożonego „{boss}”.")
    c.execute("INSERT INTO osoby(id,imie_nazwisko,stanowisko,przelozony,pelny_etat,email,token,dodano) VALUES(?,?,?,?,?,?,?,?)",
              (pid, name.strip(), position.strip(), bossp["id"] if bossp else "", int(full), email.strip(),
               secrets.token_urlsafe(18), dt.datetime.now(TZ).isoformat(timespec="seconds")))
    c.commit()
    return person(c, pid)


def set_position(c, pid, position):
    c.execute("UPDATE osoby SET stanowisko=? WHERE id=?", (position.strip(), pid))
    g = c.execute("SELECT limit_tyg FROM gwaranci WHERE osoba=?", (pid,)).fetchone()
    p = person(c, pid)
    if g and g["limit_tyg"] > max_limit(p):
        c.execute("UPDATE gwaranci SET limit_tyg=? WHERE osoba=?", (max_limit(p), pid))
    c.commit()
    return p


# ================================================================ struktura

def uplines(ppl, pid):
    out, seen = [], set()
    cur = ppl.get(pid, {}).get("przelozony", "")
    while cur and cur in ppl and cur not in seen:
        out.append(cur)
        seen.add(cur)
        cur = ppl[cur]["przelozony"]
    return out


def downline(ppl, pid):
    """2.45.11: „moja struktura” gwaranta — wszyscy, dla których jest w linii przełożonych (cały zespół w dół)."""
    return [p for p in ppl if p != pid and pid in uplines(ppl, p)]


def nearest_manager(ppl, pid):
    return next((u for u in uplines(ppl, pid) if is_manager(ppl[u]["stanowisko"])), "")


def structure_of(ppl, pid):
    """Struktura = najbliższy menedżer (M1 i wyżej) — ten, kto ma międzyprowizję. Menedżer to sam sobie struktura."""
    if pid in ppl and is_manager(ppl[pid]["stanowisko"]):
        return pid
    return nearest_manager(ppl, pid)


def tier(ppl, g, a):
    """0 bezpośredni menedżer, 1 pośredni menedżer, 2 gwarant z tej samej struktury, 3 gwarant z innej struktury."""
    if g == nearest_manager(ppl, a):
        return 0
    if is_manager(ppl[g]["stanowisko"]) and g in uplines(ppl, a):
        return 1
    if structure_of(ppl, g) == structure_of(ppl, a):
        return 2
    return 3


def category(ppl, g, a):
    if is_manager(ppl[g]["stanowisko"]) and g in uplines(ppl, a):
        return "wlasna_linia"
    return "w_strukturze" if structure_of(ppl, g) == structure_of(ppl, a) else "przysluga"


# ================================================================ gwaranci i zajętość

def guarantor(c, pid):
    r = c.execute("SELECT * FROM gwaranci WHERE osoba=?", (pid,)).fetchone()
    if not r:
        return None
    g = dict(r)
    g["kalendarze"] = json.loads(g["kalendarze"] or "[]")
    g["dostepnosc"] = json.loads(g["dostepnosc"] or "[]")
    g["dodatkowa"] = json.loads(g.get("dodatkowa") or "[]")
    g["wylaczone"] = json.loads(g.get("wylaczone") or "[]")
    g["nie_dla"] = json.loads(g.get("nie_dla") or "[]")
    return g


def excluded(gw, a):
    """2.45.20: ten gwarant nie dostaje próśb od adepta `a` (np. ustalenie w zespole)."""
    return a in ((gw or {}).get("nie_dla") or [])


def set_exclusion(c, gid, aid, on=True):
    """Dodaje / usuwa adepta z listy „nie dla” gwaranta. Zwraca nową listę."""
    if not c.execute("SELECT 1 FROM gwaranci WHERE osoba=?", (gid,)).fetchone():
        c.execute("INSERT INTO gwaranci(osoba) VALUES(?)", (gid,))
    cur = json.loads((c.execute("SELECT nie_dla FROM gwaranci WHERE osoba=?", (gid,)).fetchone()[0]) or "[]")
    cur = [x for x in cur if x != aid] + ([aid] if on else [])
    save_guarantor(c, gid, nie_dla=cur)
    return cur


def exclusions(c):
    """[(gwarant, adept)] — wszystkie ustalenia „nie dla” (po id)."""
    out = []
    for r in c.execute("SELECT osoba, nie_dla FROM gwaranci"):
        for a in json.loads(r["nie_dla"] or "[]"):
            out.append((r["osoba"], a))
    return out


def blocked(gw, start, end):
    """2.45.12: czy [start, end) nachodzi na termin, który gwarant wyłączył w swoim grafiku."""
    return any(start < parse(b["do"]) and end > parse(b["od"]) for b in (gw or {}).get("wylaczone") or [])


def toggle_block(c, pid, od, do, when=None):
    """Wyłącza termin [od, do) albo — gdy dokładnie taki już jest wyłączony — przywraca go. Minione wpisy sprzątam."""
    gw = guarantor(c, pid) or {}
    t = when or dt.datetime.now(TZ)
    cur = [b for b in gw.get("wylaczone") or [] if parse(b["do"]) > t]
    key = (iso(od), iso(do))
    if any((b["od"], b["do"]) == key for b in cur):
        cur = [b for b in cur if (b["od"], b["do"]) != key]
        on = False
    else:
        cur.append({"od": key[0], "do": key[1]})
        on = True
    save_guarantor(c, pid, wylaczone=sorted(cur, key=lambda b: b["od"]))
    return on


SLOT_MIN = 30


def schedule(c, pid, week=0, when=None, ppl=None):
    """2.45.12: grafik gwaranta na tydzień (0 = bieżący, 1 = następny…): dni z oknami dostępności —
    zwykłymi, dodatkowymi (dla struktury/osoby) albo z cal.com — oraz co z nich wyłączył, co ma w kalendarzu i jakie spotkania."""
    t = when or dt.datetime.now(TZ)
    gw = guarantor(c, pid) or {}
    ppl = ppl or people(c)
    monday = week_start(t) + dt.timedelta(weeks=week)
    busy = busy_of(c, pid)
    books = bookings_of(c, pid)
    free_cal = calcom_free(c, pid) if gw.get("calcom") else {}
    days = []
    for i in range(7):
        d = monday + dt.timedelta(days=i)
        at = lambda m: dt.datetime.combine(d, dt.time(0), TZ) + dt.timedelta(minutes=m)
        okna = []
        if gw.get("calcom"):
            starts = sorted({dt.datetime.fromtimestamp(ts, TZ) for mins, v in free_cal.items() for ts in v
                             if dt.datetime.fromtimestamp(ts, TZ).date() == d})
            if starts:
                okna.append({"od": starts[0], "do": starts[-1] + dt.timedelta(minutes=min(free_cal)), "opis": "wg cal.com"})
        else:
            for wd, a, b in gw.get("dostepnosc") or []:
                if int(wd) == d.weekday():
                    okna.append({"od": at(int(a)), "do": at(int(b)), "opis": ""})
            for e in gw.get("dodatkowa") or []:
                if int(e.get("dzien", -1)) == d.weekday():
                    kto = "Twoja struktura" if e["dla"] == "struktura" else ppl.get(e["dla"], {}).get("imie_nazwisko", "osoba")
                    okna.append({"od": at(int(e["od"])), "do": at(int(e["do"])), "opis": f"tylko: {kto}"})
        for o in okna:
            o["wylaczone"] = any(b["od"] == iso(o["od"]) and b["do"] == iso(o["do"]) for b in gw.get("wylaczone") or [])
            o["minione"] = o["do"] <= t
            o["zajete"] = [(a, b) for a, b in busy if a < o["do"] and b > o["od"]]
            o["sloty"] = []                                    # 2.45.13: pół godziny po pół godzinie — do wyłączania pojedynczych godzin
            x = o["od"]
            while x < o["do"]:
                y = min(x + dt.timedelta(minutes=SLOT_MIN), o["do"])
                o["sloty"].append({"od": x, "do": y, "minione": y <= t,
                                   "wlasny": any(b["od"] == iso(x) and b["do"] == iso(y) for b in gw.get("wylaczone") or []),
                                   "niedostepny": blocked(gw, x, y),
                                   "zajety": any(a < y and b > x for a, b in busy),
                                   "spotkanie": any(parse(b["start"]) < y and parse(b["start"]) + dt.timedelta(minutes=b["minuty"]) > x for b in books)})
                x = y
        okna.sort(key=lambda o: o["od"])
        dzien = (at(0), at(24 * 60))
        days.append({"data": d, "okna": okna, "dzien_od": dzien[0], "dzien_do": dzien[1],
                     "caly_wylaczony": any(b["od"] == iso(dzien[0]) and b["do"] == iso(dzien[1]) for b in gw.get("wylaczone") or []),
                     "spotkania": [b for b in books if parse(b["start"]).date() == d], "miniony": d < t.date()})
    return {"od": monday, "do": monday + dt.timedelta(days=6), "dni": days}


EXTRA_MAX = 10


def extra_for(ppl, gid, gw, a):
    """2.45.11: wpisy dodatkowej dostępności gwaranta, które dotyczą adepta `a`:
    {"dla": "struktura"} — każdy z zespołu gwaranta w dół; {"dla": "<id osoby>"} — ta jedna osoba."""
    out = []
    for e in (gw or {}).get("dodatkowa") or []:
        who = e.get("dla")
        if (who == "struktura" and gid in uplines(ppl, a)) or (who and who == a):
            out.append(e)
    return out


def save_guarantor(c, pid, **fields):
    if not c.execute("SELECT 1 FROM gwaranci WHERE osoba=?", (pid,)).fetchone():
        c.execute("INSERT INTO gwaranci(osoba) VALUES(?)", (pid,))
    for k, v in fields.items():
        if k in ("kalendarze", "dostepnosc", "dodatkowa", "wylaczone", "nie_dla"):
            v = json.dumps(v, ensure_ascii=False)
        c.execute(f"UPDATE gwaranci SET {k}=? WHERE osoba=?", (v, pid))
    c.execute("UPDATE gwaranci SET zmieniono=? WHERE osoba=?", (dt.datetime.now(TZ).isoformat(timespec="seconds"), pid))
    c.commit()


def ready_guarantors(c):
    ppl = people(c)
    out = {}
    for r in c.execute("SELECT osoba FROM gwaranci WHERE gotowe=1 AND wstrzymany=0"):
        if r["osoba"] in ppl and can_guarantee(ppl[r["osoba"]]):
            out[r["osoba"]] = guarantor(c, r["osoba"])
    return out


ICLOUD_INVITE = re.compile(r"icloud\.com/(calendar/share|share)", re.I)


def calendar_link_problem(url):
    """Podpowiedź, gdy wklejony link to nie adres kalendarza (np. zaproszenie iCloud dla konkretnej osoby)."""
    if ICLOUD_INVITE.search(url or ""):
        return ("To link z zaproszeniem dla konkretnej osoby, a nie adres kalendarza. W kalendarzu Apple włącz „Kalendarz publiczny” "
                "i skopiuj link zaczynający się od webcal://")
    return ""


def clean_calendar_url(url):
    """Akceptuję tajny adres iCal z Google, link do kalendarza publicznego iCloud (Apple) i każdy inny link .ics;
    webcal:// zamieniam na https://."""
    u = (url or "").strip().strip("<>\"' ")
    u = re.sub(r"^webcals?://", "https://", u, flags=re.I)
    if not re.match(r"^https://", u, flags=re.I) or ICLOUD_INVITE.search(u):
        return ""
    return u


def fetch_ics(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": "Sebastian-Gwaranci/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(15 * 1024 * 1024)
    text = data.decode("utf-8", errors="replace")
    if "BEGIN:VCALENDAR" not in text[:2000]:
        raise ValueError("To nie jest link do kalendarza (brak danych iCal). Skopiuj „Tajny adres w formacie iCal” z Google "
                         "albo link „Kalendarza publicznego” z Apple (webcal://…).")
    return text


def busy_blocks(ics_text, start, end):
    """Zajęte godziny [(od, do)] między start i end. Pomijam wydarzenia „Dostępny” (TRANSP:TRANSPARENT) i odwołane."""
    import icalendar
    import recurring_ical_events
    cal = icalendar.Calendar.from_ical(ics_text)
    out = []
    for ev in recurring_ical_events.of(cal).between(start, end):
        if str(ev.get("STATUS", "")).upper() == "CANCELLED" or str(ev.get("TRANSP", "OPAQUE")).upper() == "TRANSPARENT":
            continue
        a = ev.decoded("DTSTART")
        if isinstance(a, dt.datetime):
            a = a.replace(tzinfo=a.tzinfo or TZ).astimezone(TZ)
            b = None
            with contextlib.suppress(Exception):
                if ev.get("DTEND") is not None:
                    b = ev.decoded("DTEND")
                    b = b.replace(tzinfo=b.tzinfo or TZ).astimezone(TZ)
                elif ev.get("DURATION") is not None:
                    b = a + ev.decoded("DURATION")
            b = b or a + dt.timedelta(hours=1)
        else:                                                  # wydarzenie całodniowe oznaczone jako „Zajęty”
            a = dt.datetime.combine(a, dt.time(), TZ)
            b = dt.datetime.combine(ev.decoded("DTEND") if ev.get("DTEND") is not None else a.date() + dt.timedelta(days=1), dt.time(), TZ)
        if b > a:
            out.append((a, b))
    return out


def refresh_busy(c, pid, days=40, fetch=None, when=None):
    """Czyta wszystkie kalendarze gwaranta i zapisuje same godziny zajętości. Zwraca (liczba bloków, błąd).
    Gwarant z cal.com: zamiast zajętości zapisuję wolne terminy jego wydarzenia z cal.com (zwraca (liczba terminów, błąd))."""
    g = guarantor(c, pid)
    if g and g.get("calcom"):
        return refresh_calcom(c, pid, days=min(days, 40), when=when)
    fetch = fetch or fetch_ics
    if not g or not g["kalendarze"]:
        return 0, "brak podłączonego kalendarza"
    t0 = (when or dt.datetime.now(TZ)) - dt.timedelta(days=1)
    t1 = t0 + dt.timedelta(days=days)
    blocks, errors = [], []
    for url in g["kalendarze"]:
        try:
            blocks += busy_blocks(fetch(url), t0, t1)
        except Exception as e:
            errors.append(str(e)[:160] or type(e).__name__)
    if errors and not blocks:
        c.execute("UPDATE gwaranci SET blad=? WHERE osoba=?", ("; ".join(errors), pid))
        c.commit()
        return 0, "; ".join(errors)
    c.execute("DELETE FROM zajetosc WHERE osoba=?", (pid,))
    c.executemany("INSERT INTO zajetosc(osoba,od,do) VALUES(?,?,?)", [(pid, iso(a), iso(b)) for a, b in blocks])
    c.execute("UPDATE gwaranci SET odczyt=?, blad=? WHERE osoba=?",
              (dt.datetime.now(TZ).isoformat(timespec="seconds"), "; ".join(errors), pid))
    c.commit()
    return len(blocks), "; ".join(errors)


# ================================================================ cal.com (gwarant ma własne wydarzenie w cal.com)

CALCOM_API = "https://api.cal.com/v2"


def parse_calcom(text):
    """„https://cal.com/adam-wlasciciel/spotkanie-gwaranckie” (albo bez https) → „adam-wlasciciel/spotkanie-gwaranckie”."""
    t = (text or "").strip().strip("<>\"' ")
    t = re.sub(r"^(https?://)?(www\.)?cal\.com/", "", t, flags=re.I).split("?")[0].split("#")[0].strip("/")
    parts = t.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", x) for x in parts):
        return ""
    return "/".join(parts)


def calcom_http(method, path, params=None, body=None, version="2024-08-13", key=""):
    """Jedno zapytanie do API cal.com v2. Zwraca (kod HTTP, JSON). Podmieniane w testach."""
    import urllib.error, urllib.parse
    url = CALCOM_API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    head = {"cal-api-version": version, "Accept": "application/json", "User-Agent": "Sebastian-Gwaranci/1.1"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        head["Content-Type"] = "application/json"
    if key:
        head["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, data=data, headers=head, method=method)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return r.status, json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        with contextlib.suppress(Exception):
            return e.code, json.loads(e.read().decode("utf-8") or "{}")
        return e.code, {}


def _calcom_err(code, js):
    e = js.get("error") if isinstance(js, dict) else None
    msg = (e.get("message") if isinstance(e, dict) else e) or (js.get("message") if isinstance(js, dict) else "") or ""
    return f"cal.com {code}: {str(msg)[:140]}".strip()


def calcom_slots(ref, d0, d1, minutes, http=None):
    """Wolne starty (datetime w Europe/Warsaw) wydarzenia cal.com między dniami d0 i d1 dla spotkania o długości `minutes`."""
    http = http or calcom_http
    user, ev = ref.split("/", 1)
    params = {"eventTypeSlug": ev, "username": user, "start": d0.isoformat(), "end": d1.isoformat(), "timeZone": "Europe/Warsaw",
              "duration": minutes}
    code, js = http("GET", "/slots", params=params, version="2024-09-04")
    if code == 400:                                            # wydarzenie bez wyboru długości — pytam o jego domyślną
        params.pop("duration")
        code, js = http("GET", "/slots", params=params, version="2024-09-04")
    if code != 200:
        raise ValueError(_calcom_err(code, js) if code != 404 else "cal.com nie zna takiego wydarzenia — sprawdź link.")
    out = []
    for day in (js.get("data") or {}).values():
        for x in day:
            s = x.get("start") if isinstance(x, dict) else x
            with contextlib.suppress(Exception):
                out.append(dt.datetime.fromisoformat(str(s).replace("Z", "+00:00")).astimezone(TZ))
    return out


def refresh_calcom(c, pid, days=40, when=None, http=None):
    g = guarantor(c, pid)
    if not g or not g.get("calcom"):
        return 0, "brak cal.com"
    d0 = (when or dt.datetime.now(TZ)).date()
    rows, err = [], ""
    try:
        for minutes in sorted({m for _, m in TYPES.values()}):
            rows += [(pid, minutes, int(s.timestamp())) for s in calcom_slots(g["calcom"], d0, d0 + dt.timedelta(days=days), minutes, http)]
    except Exception as e:
        err = str(e)[:200] or type(e).__name__
    if err:
        c.execute("UPDATE gwaranci SET blad=? WHERE osoba=?", (err, pid))
        c.commit()
        return 0, err
    c.execute("DELETE FROM calcom_wolne WHERE osoba=?", (pid,))
    c.executemany("INSERT INTO calcom_wolne(osoba,minuty,start) VALUES(?,?,?)", rows)
    c.execute("UPDATE gwaranci SET odczyt=?, blad='' WHERE osoba=?", (dt.datetime.now(TZ).isoformat(timespec="seconds"), pid))
    c.commit()
    return len(rows), ""


TAKEN = re.compile(r"already has booking|not available|no available|unavailable|busy|slot|already booked|booking limit|conflict", re.I)


CALCOM_LAST = {}                                             # ostatnia odpowiedź cal.com na rezerwację (do „calcom test”)


class CalcomError(ValueError):
    def __init__(self, msg, taken=False):
        super().__init__(msg)
        self.taken = taken


def calcom_book(ref, start, minutes, name, email, notes, http=None):
    """Rezerwacja w cal.com gwaranta (publiczne API, jak zwykły formularz rezerwacji). Zwraca (uid, status) albo rzuca ValueError."""
    http = http or calcom_http
    user, ev = ref.split("/", 1)
    body = {"start": start.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "eventTypeSlug": ev, "username": user,
            "attendee": {"name": name, "email": email, "timeZone": "Europe/Warsaw", "language": "pl"},
            "lengthInMinutes": minutes, "bookingFieldsResponses": {"notes": notes[:900]}, "metadata": {"zrodlo": "sebastian-gwaranci"}}
    code, js = http("POST", "/bookings", body=body)
    if code == 400 and "length" in json.dumps(js).lower():     # wydarzenie o stałej długości
        body.pop("lengthInMinutes")
        code, js = http("POST", "/bookings", body=body)
    if code == 400 and not TAKEN.search(json.dumps(js, ensure_ascii=False)):   # inne pola formularza — najprostsza rezerwacja
        body.pop("lengthInMinutes", None)
        body.pop("metadata", None)
        body.pop("bookingFieldsResponses", None)
        body["attendee"].pop("language", None)
        code, js = http("POST", "/bookings", body=body)
    CALCOM_LAST.update(at=dt.datetime.now(TZ).strftime("%d.%m %H:%M"), code=code, body={k: v for k, v in body.items() if k != "attendee"},
                       odp=json.dumps(js, ensure_ascii=False)[:1500])
    if code not in (200, 201):
        raise CalcomError(_calcom_err(code, js), taken=bool(TAKEN.search(json.dumps(js, ensure_ascii=False))))
    d = js.get("data") or {}
    d = d[0] if isinstance(d, list) and d else d
    return str(d.get("uid", "")), str(d.get("status", "pending"))


def calcom_booking_status(uid, key="", http=None):
    """'pending' / 'accepted' / 'rejected' / 'cancelled' — albo None, gdy cal.com nie pozwala odczytać (np. brak klucza API)."""
    http = http or calcom_http
    code, js = http("GET", f"/bookings/{uid}", key=key)
    if code != 200:
        return None
    d = js.get("data") or {}
    d = d[0] if isinstance(d, list) and d else d
    return str(d.get("status", "")).lower() or None


def calcom_cancel(uid, reason, key="", http=None):
    http = http or calcom_http
    code, js = http("POST", f"/bookings/{uid}/cancel", body={"cancellationReason": reason}, key=key)
    if code not in (200, 201):
        raise ValueError(_calcom_err(code, js))


def calcom_free(c, pid):
    out = {}
    for r in c.execute("SELECT minuty, start FROM calcom_wolne WHERE osoba=?", (pid,)):
        out.setdefault(r["minuty"], set()).add(r["start"])
    return out


def busy_of(c, pid):
    return [(parse(r["od"]), parse(r["do"])) for r in c.execute("SELECT od, do FROM zajetosc WHERE osoba=?", (pid,))]


# ================================================================ terminy i przydział

def bookings_of(c, pid, statuses=ACTIVE):
    q = "SELECT * FROM rezerwacje WHERE gwarant=? AND status IN (%s)" % ",".join("?" * len(statuses))
    return [dict(r) for r in c.execute(q, (pid, *statuses))]


def week_load(c, pid, day):
    """(liczba spotkań, minuty) gwaranta w tygodniu dnia `day` — liczę czekające i potwierdzone."""
    ws = week_start(day)
    n = mins = 0
    for b in bookings_of(c, pid):
        if week_start(parse(b["start"])) == ws:
            n += 1
            mins += b["minuty"]
    return n, mins


class Snapshot:
    """Jedno spojrzenie na bazę na potrzeby liczenia wolnych terminów (żeby nie pytać bazy setki razy)."""

    def __init__(self, c, settings):
        self.ppl = people(c)
        self.g = ready_guarantors(c)
        self.busy = {p: busy_of(c, p) for p in self.g}
        self.cal = {p: calcom_free(c, p) for p in self.g if self.g[p].get("calcom")}
        self.book = {p: bookings_of(c, p) for p in self.g}
        self.total = {p: sum(b["minuty"] for b in c.execute("SELECT minuty FROM rezerwacje WHERE gwarant=? AND status='potwierdzone'", (p,)))
                      for p in self.g}
        self.buffer = int(settings.get("bufor_min", 15))

    def load(self, p, day):
        ws = week_start(day)
        bs = [b for b in self.book[p] if week_start(parse(b["start"])) == ws]
        return len(bs), sum(b["minuty"] for b in bs)

    def free(self, p, a, start, minutes):
        if p == a or p not in self.g:
            return False
        g = self.g[p]
        if excluded(g, a):                                     # 2.45.20: prośby tego adepta nie trafiają do tego gwaranta
            return False
        end = start + dt.timedelta(minutes=minutes)
        pad = dt.timedelta(minutes=self.buffer)
        extra = extra_for(self.ppl, p, g, a)                   # 2.45.11: dodatkowe godziny/limit dla struktury albo osoby
        if blocked(g, start, end):                             # 2.45.12: gwarant wyłączył ten termin w swoim grafiku
            return False
        if g.get("calcom"):                                    # dostępność, kalendarze i bufory liczy cal.com gwaranta
            if int(start.timestamp()) not in self.cal.get(p, {}).get(minutes, set()):
                return False
        else:
            wd, m0 = start.weekday(), start.hour * 60 + start.minute
            windows = list(g["dostepnosc"]) + [[e["dzien"], e["od"], e["do"]] for e in extra if e.get("dzien", -1) >= 0]
            if not any(int(d) == wd and int(x) <= m0 and m0 + minutes <= int(y) for d, x, y in windows):
                return False
            if any(start < b + pad and end + pad > a_ for a_, b in self.busy[p]):
                return False
        for b in self.book[p]:
            bs = parse(b["start"])
            if start < bs + dt.timedelta(minutes=b["minuty"]) + pad and end + pad > bs:
                return False
        n, _ = self.load(p, start)
        return n < int(g["limit_tyg"] or 0) + sum(int(e.get("limit") or 0) for e in extra)

    def candidates(self, a, start, minutes):
        out = []
        for p in self.g:
            if self.free(p, a, start, minutes):
                n, mins = self.load(p, start)
                out.append({"gwarant": p, "poziom": tier(self.ppl, p, a), "minuty_tyg": mins, "minuty_razem": self.total.get(p, 0)})
        out.sort(key=lambda x: (x["poziom"], x["minuty_tyg"], x["minuty_razem"], self.ppl[x["gwarant"]]["imie_nazwisko"]))
        return out


def slots(c, settings, a, typ, day, when=None, snap=None):
    """Wolne godziny dnia: [(start, kandydaci)] — co 30 min, od wyprzedzenia do końca okna."""
    when = when or dt.datetime.now(TZ)
    snap = snap or Snapshot(c, settings)
    minutes = TYPES[typ][1]
    first = when + dt.timedelta(hours=int(settings.get("wyprzedzenie_h", 24)))
    last_day = when.date() + dt.timedelta(days=int(settings.get("okno_dni", 35)))
    if day > last_day:
        return []
    out = []
    starts = {dt.datetime.combine(day, dt.time(m // 60, m % 60), TZ)
              for m in range(int(settings.get("od_godz", 7)) * 60, int(settings.get("do_godz", 21)) * 60 - minutes + 1, 30)}
    for free in snap.cal.values():                             # godziny z cal.com gwarantów (np. co 75 min) też proponuję
        for ts in free.get(minutes, ()):
            s = dt.datetime.fromtimestamp(ts, TZ)
            if s.date() == day:
                starts.add(s)
    for start in sorted(starts):
        if start < first:
            continue
        cand = snap.candidates(a, start, minutes)
        if cand:
            out.append((start, cand))
    return out


def manager_in_pool(c, mid):
    """Menedżer dał swoje spotkania do wspólnej puli: przeszedł onboarding i ma limit > 0 (urlop/wstrzymanie się liczy)."""
    g = guarantor(c, mid) if mid else None
    return bool(g and g.get("gotowe") and int(g.get("limit_tyg") or 0) > 0)


def pool_status(c, settings, a):
    """(odblokowane, menedżer) — 2.16.1: adept rezerwuje gwarantów dopiero wtedy, gdy jego bezpośredni menedżer
    udostępnił swoje spotkania gwaranckie (motywacja dla obu). Bez menedżera albo z wyłączonym ustawieniem — bez blokady."""
    ppl = people(c)
    boss = nearest_manager(ppl, a)
    if not boss or not settings.get("pula_menedzera", True):
        return True, ppl.get(boss) if boss else None
    return manager_in_pool(c, boss), ppl.get(boss)


def days_with_slots(c, settings, a, typ, when=None):
    when = when or dt.datetime.now(TZ)
    snap = Snapshot(c, settings)
    out = {}
    for i in range(int(settings.get("okno_dni", 35)) + 1):
        d = when.date() + dt.timedelta(days=i)
        s = slots(c, settings, a, typ, d, when, snap)
        if s:
            out[d] = {"n": len(s), "menedzer": any(x[1][0]["poziom"] == 0 for x in s)}
    return out


def book(c, settings, a, typ, start, place="online", place_text="", note="", when=None, http=None):
    """Rezerwuje: jeszcze raz sprawdza wolny termin (świeża zajętość) i przydziela gwaranta. Zwraca rezerwację.
    Gwarant z cal.com: rezerwacja powstaje od razu w jego cal.com; gdy cal.com odmówi, biorę następnego kandydata."""
    minutes = TYPES[typ][1]
    snap = Snapshot(c, settings)
    cand = snap.candidates(a, start, minutes)
    if start < (when or dt.datetime.now(TZ)) + dt.timedelta(hours=int(settings.get("wyprzedzenie_h", 24))) or not cand:
        raise ValueError("Ten termin właśnie przestał być wolny. Wybierz proszę inny.")
    ppl = people(c)
    me = ppl[a]
    for k in cand:
        g = k["gwarant"]
        cal_uid, fallback = "", ""
        ref = snap.g[g].get("calcom")
        if ref:
            where = f"Na miejscu: {place_text.strip()}" if place == "miejsce" else "Online"
            text = (f"Spotkanie gwaranckie: {TYPES[typ][0]} ({dur(minutes)}). {where}. Adept: {me['imie_nazwisko']}, {me['stanowisko']}."
                    + (f" Od adepta: {note.strip()}" if note.strip() else "") + " — zarezerwowane przez Sebastiana (system gwarantów Feniksów).")
            try:
                if not EMAIL_OK.match(me.get("email", "") or ""):
                    raise CalcomError("adept nie ma adresu e-mail, a cal.com go wymaga")
                cal_uid, _ = calcom_book(ref, start, minutes, me["imie_nazwisko"], me.get("email", ""), text, http)
            except Exception as e:
                taken = getattr(e, "taken", False)
                calcom_err = str(e)[:300] or type(e).__name__
                meta_set(c, "calcom_ostatni_blad", f"{dt.datetime.now(TZ):%d.%m %H:%M} · {snap.g[g].get('calcom')} · {calcom_err}")
                if CALCOM_LAST:
                    meta_set(c, "calcom_ostatnia_odpowiedz", json.dumps(CALCOM_LAST, ensure_ascii=False))
                if taken or not EMAIL_OK.match(ppl[g].get("email", "") or ""):
                    with contextlib.suppress(Exception):
                        refresh_calcom(c, g, when=when, http=http)
                    continue
                ref = ""                                   # cal.com odmówił z innego powodu — prośba idzie zwykłą drogą (mail + zaproszenie)
                fallback = calcom_err
        tok = secrets.token_urlsafe(18)
        uid = f"gwaranci-{secrets.token_hex(8)}@sebastian"
        cur = c.execute("INSERT INTO rezerwacje(adept,gwarant,typ,start,minuty,miejsce,miejsce_opis,notatka,status,poziom,kategoria,token,uid,"
                        "utworzono,calcom_uid) VALUES(?,?,?,?,?,?,?,?,'czeka',?,?,?,?,?,?)",
                        (a, g, typ, iso(start), minutes, place, place_text.strip()[:200], note.strip()[:500], k["poziom"],
                         category(ppl, g, a), tok, uid, (when or dt.datetime.now(TZ)).isoformat(timespec="seconds"), cal_uid))
        if ref or fallback:                                    # ten termin w cal.com jest już zajęty (albo obiecany mailem)
            c.execute("DELETE FROM calcom_wolne WHERE osoba=? AND start=?", (g, int(start.timestamp())))
        c.commit()
        out = booking(c, cur.lastrowid)
        if fallback:
            out["calcom_blad"] = fallback
        return out
    raise ValueError("Ten termin właśnie przestał być wolny. Wybierz proszę inny.")


# ================================================================ awaryjne umówienie (2.45.14)

def emergency_candidates(c, settings, a, start, minutes, n=0):
    """Gwaranci najlepiej dopasowani wg struktury (jak przy zwykłym przydziale), choć w tym terminie formalnie nie mają czasu:
    pomijam tylko tych na urlopie, z już umówionym spotkaniem w tym czasie albo z terminem świadomie wyłączonym w grafiku."""
    ppl = people(c)
    end = start + dt.timedelta(minutes=minutes)
    out = []
    for p, gw in ready_guarantors(c).items():
        if p == a or blocked(gw, start, end) or excluded(gw, a):
            continue
        if any(parse(b["start"]) < end and parse(b["start"]) + dt.timedelta(minutes=b["minuty"]) > start for b in bookings_of(c, p)):
            continue
        n_tyg, mins = week_load(c, p, start)
        out.append({"gwarant": p, "poziom": tier(ppl, p, a), "minuty_tyg": mins})
    out.sort(key=lambda x: (x["poziom"], x["minuty_tyg"], ppl[x["gwarant"]]["imie_nazwisko"]))
    return out[:n] if n else out                               # n=0 — cała kolejka (do dopraszania po „Nie”)


def emergency(c, eid):
    r = c.execute("SELECT * FROM awaryjne WHERE id=?", (eid,)).fetchone()
    return dict(r) if r else None


def emergency_link(c, tok):
    r = c.execute("SELECT * FROM awaryjne_linki WHERE token=?", (tok,)).fetchone()
    return dict(r) if r else None


def emergency_as_booking(e, gid):
    """Prośba awaryjna w kształcie rezerwacji — do opisu, wierszy maila i pliku .ics dla danego gwaranta."""
    return {"id": 0, "adept": e["adept"], "gwarant": gid, "typ": e["typ"], "start": e["start"], "minuty": e["minuty"],
            "miejsce": e["miejsce"], "miejsce_opis": e["miejsce_opis"], "notatka": e["notatka"], "uid": e["uid"], "sekwencja": 0,
            "token": "", "status": "czeka", "calcom_uid": ""}


# ================================================================ „Dodaj do kalendarza” (2.45.14)

def gcal_url(ctx, c, b):
    """Link „Dodaj do Kalendarza Google” — jedno kliknięcie, wpis z opisem i miejscem."""
    from urllib.parse import urlencode
    ppl = people(c)
    start = parse(b["start"])
    end = start + dt.timedelta(minutes=b["minuty"])
    z = lambda t: t.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    title = f"Spotkanie gwaranckie · {TYPES[b['typ']][0]} · {ppl[b['adept']]['imie_nazwisko']}"
    return "https://calendar.google.com/calendar/render?" + urlencode(
        {"action": "TEMPLATE", "text": title, "dates": f"{z(start)}/{z(end)}", "details": description(ctx, c, b)[:1500],
         "location": place_label(b)})


def calendar_buttons(ctx, c, b, url, tok):
    """Przyciski do maila gwaranta: Kalendarz Google + plik .ics (Apple, Outlook, telefon)."""
    return [("Dodaj do Kalendarza Google", gcal_url(ctx, c, b)), ("Plik do kalendarza (Apple / Outlook)", f"{url}/ics/{tok}.ics")]


def booking(c, bid):
    r = c.execute("SELECT * FROM rezerwacje WHERE id=?", (bid,)).fetchone()
    return dict(r) if r else None


def booking_by_token(c, tok):
    r = c.execute("SELECT * FROM rezerwacje WHERE token=?", (tok,)).fetchone()
    return dict(r) if r else None


def set_status(c, bid, status):
    c.execute("UPDATE rezerwacje SET status=?, decyzja=?, sekwencja=sekwencja+1 WHERE id=?",
              (status, dt.datetime.now(TZ).isoformat(timespec="seconds"), bid))
    c.commit()
    return booking(c, bid)


# ================================================================ poczta (skrzynka Sebastiana, Gmail z hasłem aplikacji)

SEB_MAIL = __import__("prywatne").get("sebastian_gmail") or "twoj.sebastian@gmail.com"   # 2.57: z data/prywatne.json


def mailbox(ctx, c):
    """(adres, hasło aplikacji) skrzynki Sebastiana (domyślnie „sebastian_gmail” z data/prywatne.json): własne ustawienie dodatku
    albo — w parze, adres razem z hasłem — skrzynka Sebastiana z dodatku Rekrutacja."""
    addr = meta_get(c, "poczta") or ""
    addr = addr if EMAIL_OK.match(addr) else ""                # np. wklejone polecenie zamiast adresu
    pwd = None
    with contextlib.suppress(Exception):
        pwd = ctx.secret("poczta")
    if addr and pwd:
        return addr, pwd
    raddr, rpwd = "", None
    for name in ("stan.sqlite3", "rekrutacja.sqlite3"):
        with contextlib.suppress(Exception):
            f = ctx.folder().parent / "rekrutacja" / name
            if f.exists() and not raddr:
                rc = sqlite3.connect(f, timeout=10)
                r = rc.execute("SELECT v FROM meta WHERE k='poczta_sebastian'").fetchone()
                rc.close()
                raddr = (r[0] if r else "") or ""
    if sys.platform == "darwin":
        with contextlib.suppress(Exception):
            r = subprocess.run(["security", "find-generic-password", "-s", "sebastian-rekrutacja", "-a", "sebastian", "-w"],
                               capture_output=True, text=True, timeout=10)
            rpwd = r.stdout.strip() if r.returncode == 0 else None
    if rpwd:
        return (raddr or addr or SEB_MAIL), rpwd
    return (addr or raddr or SEB_MAIL), (pwd or "")


def _event_ics(ctx, c, b, method="REQUEST", with_adept=False, accepted=False):
    ppl = people(c)
    g, a = ppl[b["gwarant"]], ppl[b["adept"]]
    addr, _ = mailbox(ctx, c)
    sender = ctx.settings().get("nadawca", "Sebastian · Asystent Krakowa inPartners")
    start = parse(b["start"])
    end = start + dt.timedelta(minutes=b["minuty"])
    z = lambda t: t.astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    esc = lambda s: str(s).replace("\\", "\\\\").replace(";", r"\;").replace(",", r"\,").replace("\n", r"\n")
    title = f"Spotkanie gwaranckie · {TYPES[b['typ']][0]} · {a['imie_nazwisko']} + {g['imie_nazwisko']}"
    lines = ["BEGIN:VCALENDAR", "PRODID:-//Sebastian//Gwaranci//PL", "VERSION:2.0", "CALSCALE:GREGORIAN", f"METHOD:{method}",
             "BEGIN:VEVENT", f"UID:{b['uid']}", f"SEQUENCE:{b['sekwencja']}", f"DTSTAMP:{z(dt.datetime.now(TZ))}",
             f"DTSTART:{z(start)}", f"DTEND:{z(end)}", f"SUMMARY:{esc(title)}",
             f"DESCRIPTION:{esc(description(ctx, c, b))}", f"LOCATION:{esc(place_label(b))}",
             f"STATUS:{'CANCELLED' if method == 'CANCEL' else 'CONFIRMED'}", "TRANSP:OPAQUE",
             f"ORGANIZER;CN={esc(sender)}:mailto:{addr}",
             f"ATTENDEE;CN={esc(g['imie_nazwisko'])};ROLE=REQ-PARTICIPANT;PARTSTAT={'ACCEPTED' if accepted else 'NEEDS-ACTION'};RSVP=TRUE:mailto:{g['email']}"]
    if with_adept and a.get("email"):
        lines.append(f"ATTENDEE;CN={esc(a['imie_nazwisko'])};ROLE=REQ-PARTICIPANT;PARTSTAT=ACCEPTED;RSVP=FALSE:mailto:{a['email']}")
    lines += ["BEGIN:VALARM", "TRIGGER:-PT60M", "ACTION:DISPLAY", "DESCRIPTION:Spotkanie gwaranckie za godzinę", "END:VALARM",
              "END:VEVENT", "END:VCALENDAR"]
    out = []
    for ln in lines:                                           # zawijanie linii co 73 bajty (RFC 5545)
        raw = ln.encode("utf-8")
        while len(raw) > 73:
            cut = 73
            while (raw[cut] & 0xC0) == 0x80:
                cut -= 1
            out.append(raw[:cut].decode("utf-8"))
            raw = b" " + raw[cut:]
        out.append(raw.decode("utf-8"))
    return "\r\n".join(out) + "\r\n"


def place_label(b):
    return f"Na miejscu: {b['miejsce_opis'] or 'do ustalenia'}" if b["miejsce"] == "miejsce" else "Online (link prześle gwarant)"


def description(ctx, c, b):
    ppl = people(c)
    g, a = ppl[b["gwarant"]], ppl[b["adept"]]
    start = parse(b["start"])
    lines = [f"Typ spotkania: {TYPES[b['typ']][0]} ({dur(b['minuty'])})",
             f"Kiedy: {fdate(start)}, {hm(start.hour * 60 + start.minute)}–{hm(start.hour * 60 + start.minute + b['minuty'])}",
             f"Gdzie: {place_label(b)}", "",
             f"Adept: {a['imie_nazwisko']}, {a['stanowisko']}" + (f", tel. {a['telefon']}" if a.get("telefon") else "") + (f", {a['email']}" if a.get("email") else ""),
             f"Gwarant: {g['imie_nazwisko']}, {g['stanowisko']}"]
    if b.get("notatka"):
        lines += ["", f"Od adepta: {b['notatka']}"]
    lines += ["", "Dla gwaranta: zaakceptuj lub odrzuć w ciągu 24 h. Przy spotkaniu na miejscu akceptacja oznacza, że możesz tam być.",
              "Dla adepta: przygotuj dane klienta i materiały. Po spotkaniu wypełnij feedback po usłudze i wyślij gwarantowi kilka zdań: "
              "czego się nauczyłeś/nauczyłaś i za co jesteś wdzięczny/wdzięczna.", "",
              "Zarezerwowano przez Sebastiana — asystenta Krakowa inPartners."]
    return "\n".join(lines)


def html_mail(title, intro, rows=(), buttons=(), outro=""):
    """Mail w jednym, eleganckim stylu Sebastiana (mail_szablon)."""
    return MS.render(re.sub(r"\s*[\U0001F300-\U0001FAFF\u2600-\u27BF]+\s*$", "", title), intro, rows, buttons, outro,
                     preheader=re.sub(r"<[^>]+>", "", intro)[:120])


def send_mail(ctx, c, to, subject, text, html="", ics="", method="REQUEST"):
    addr, pwd = mailbox(ctx, c)
    if not addr or not pwd:
        raise RuntimeError("Brak skrzynki Sebastiana — podłącz: python sebastian.py dodatek gwaranci poczta")
    if not EMAIL_OK.match(to or ""):
        raise RuntimeError(f"Brak poprawnego maila odbiorcy ({to or 'pusty'}).")
    msg = EmailMessage(policy=email.policy.SMTP)
    msg["From"] = formataddr((ctx.settings().get("nadawca", "Sebastian · Asystent Krakowa inPartners"), addr))
    msg["To"] = to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid(domain="sebastian.local")
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    if ics:
        msg.add_alternative(ics.encode("utf-8"), maintype="text", subtype="calendar", params={"method": method, "charset": "utf-8"})
        msg.add_attachment(ics.encode("utf-8"), maintype="application", subtype="ics", filename="zaproszenie.ics")
    msg["Date"] = formatdate(localtime=True)
    smtp_send(addr, pwd, msg)


class MailError(RuntimeError):
    pass


def smtp_send(addr, pwd, msg, tries=None, pause=3.0):
    """Gmail: najpierw port 587 (STARTTLS), przy zerwanym połączeniu jeszcze raz, potem port 465 (SSL).
    Zły login → od razu jasny błąd (powtarzanie nic nie da)."""
    import time
    pwd = "".join(pwd.split())
    ways = tries or [("587", 587), ("587", 587), ("465", 465)]
    last = None
    for n, (label, port) in enumerate(ways):
        if n:
            time.sleep(pause)
        s = None
        try:
            if port == 465:
                s = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60, context=ssl.create_default_context())
                s.ehlo()
            else:
                s = smtplib.SMTP("smtp.gmail.com", 587, timeout=60)
                s.ehlo()
                s.starttls(context=ssl.create_default_context())
                s.ehlo()
            s.login(addr, pwd)
            refused = s.send_message(msg)
            if refused:
                raise MailError(f"Gmail odrzucił adres odbiorcy: {', '.join(refused)}")
            return
        except smtplib.SMTPAuthenticationError as e:
            raise MailError("Gmail odrzucił hasło aplikacji skrzynki Sebastiana — ustaw je na nowo: "
                            "python sebastian.py dodatek gwaranci poczta --zmien") from e
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused) as e:
            raise MailError(f"Gmail odrzucił adres: {e}") from e
        except MailError:
            raise
        except Exception as e:                                   # zerwane połączenie, limit Gmaila, sieć — próbuję dalej
            last = f"{type(e).__name__}: {e}"[:200]
        finally:
            with contextlib.suppress(Exception):
                if s:
                    s.quit()
    raise MailError(f"Gmail zerwał połączenie ({last}) — ponowię wysyłkę za kilka minut")


def send_or_queue(ctx, c, to, subject, text, html="", ics="", method="REQUEST", booking_id=0):
    """Wysyła od razu; gdy Gmail zawiedzie (nie z powodu hasła/adresu), mail czeka w kolejce i wychodzi przy kolejnym obrocie.
    Zwraca '' gdy wyszło, inaczej opis problemu."""
    try:
        send_mail(ctx, c, to, subject, text, html, ics, method)
        return ""
    except Exception as e:
        err = str(e)[:300]
        if EMAIL_OK.match(to or "") and "hasło" not in err and "odrzucił adres" not in err:
            when = dt.datetime.now(TZ)
            c.execute("INSERT INTO poczta_kolejka(do_kogo,temat,tresc,html,ics,metoda,proby,blad,utworzono,nastepna,rezerwacja) "
                      "VALUES(?,?,?,?,?,?,1,?,?,?,?)", (to, subject, text, html, ics, method, err, when.isoformat(timespec="seconds"),
                                                        (when + dt.timedelta(minutes=3)).isoformat(timespec="seconds"), booking_id))
            c.commit()
            return err + " (w kolejce — ponowię sam)"
        return err


def flush_queue(ctx, c, when=None, max_tries=12):
    """Ponawia maile z kolejki. Zwraca [(wiersz, błąd albo '')] dla tych, które właśnie wyszły albo ostatecznie przepadły."""
    when = when or dt.datetime.now(TZ)
    out = []
    rows = c.execute("SELECT * FROM poczta_kolejka WHERE wyslano='' AND proby<? AND nastepna<=? ORDER BY id LIMIT 10",
                     (max_tries, when.isoformat(timespec="seconds"))).fetchall()
    for r in rows:
        r = dict(r)
        try:
            send_mail(ctx, c, r["do_kogo"], r["temat"], r["tresc"], r["html"], r["ics"], r["metoda"])
            c.execute("UPDATE poczta_kolejka SET wyslano=? WHERE id=?", (when.isoformat(timespec="seconds"), r["id"]))
            out.append((r, ""))
        except Exception as e:
            n = r["proby"] + 1
            c.execute("UPDATE poczta_kolejka SET proby=?, blad=?, nastepna=? WHERE id=?",
                      (n, str(e)[:300], (when + dt.timedelta(minutes=min(60, 3 * 2 ** n))).isoformat(timespec="seconds"), r["id"]))
            if n >= max_tries or "hasło" in str(e):
                c.execute("UPDATE poczta_kolejka SET proby=? WHERE id=?", (max_tries, r["id"]))
                out.append((r, str(e)[:300]))
        c.commit()
    return out


def check_replies(ctx, c, since_days=14):
    """Czyta odpowiedzi na zaproszenia (Tak / Nie z Gmaila) w skrzynce Sebastiana — tylko podgląd, niczego nie oznacza
    jako przeczytane. Zwraca [(rezerwacja, 'tak'|'nie')]."""
    import icalendar
    addr, pwd = mailbox(ctx, c)
    if not addr or not pwd:
        return []
    last = int(meta_get(c, "imap_uid", "0") or 0)
    out = []
    box = imaplib.IMAP4_SSL("imap.gmail.com", timeout=40)
    try:
        box.login(addr, "".join(pwd.split()))
        box.select("INBOX", readonly=True)
        since = (dt.date.today() - dt.timedelta(days=since_days)).strftime("%d-%b-%Y")
        typ, data = box.uid("SEARCH", None, f'(SINCE {since})')
        uids = [int(x) for x in (data[0] or b"").split() if int(x) > last]
        for uid in uids[-200:]:
            typ, msgdata = box.uid("FETCH", str(uid), "(BODY.PEEK[])")
            last = max(last, uid)
            raw = next((p[1] for p in msgdata if isinstance(p, tuple)), b"")
            if b"text/calendar" not in raw and b".ics" not in raw:
                continue
            import email as _email
            msg = _email.message_from_bytes(raw)
            for part in msg.walk():
                if part.get_content_type() not in ("text/calendar", "application/ics"):
                    continue
                with contextlib.suppress(Exception):
                    cal = icalendar.Calendar.from_ical(part.get_payload(decode=True))
                    if str(cal.get("METHOD", "")).upper() != "REPLY":
                        continue
                    for ev in cal.walk("VEVENT"):
                        b = c.execute("SELECT * FROM rezerwacje WHERE uid=?", (str(ev.get("UID", "")),)).fetchone()
                        if not b:
                            continue
                        att = ev.get("ATTENDEE")
                        att = att[0] if isinstance(att, list) else att
                        stat = str(att.params.get("PARTSTAT", "")).upper() if att is not None else ""
                        if stat == "ACCEPTED":
                            out.append((dict(b), "tak"))
                        elif stat == "DECLINED":
                            out.append((dict(b), "nie"))
    finally:
        with contextlib.suppress(Exception):
            box.logout()
        meta_set(c, "imap_uid", last)
    return out
