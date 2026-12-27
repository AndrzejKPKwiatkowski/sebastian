"""Rekrutacja dla klientów Andrzeja (2.46.0).

To samo narzędzie, którym szukała pracy Aga, ale dla wielu osób naraz:
  * każdy klient ma osobny folder data/dodatki/rekrutacja/klienci/<id>/ (fakty, baza, dokumenty, ustawienia),
    osobne hasło skrzynki w pęku kluczy i osobne konto w panelu — klienci nie widzą siebie nawzajem;
  * panel klientów działa w internecie przez Tailscale Funnel (port 10000), pod adresem /k/<id>/…;
  * praca w tle obsługuje klientów po kolei (szukanie, przygotowanie, wysyłka, skrzynka, raport);
  * Andrzej zarządza klientami poleceniami: python sebastian.py dodatek rekrutacja klient …

Dane Agi (główny folder dodatku) zostają nietknięte.
"""
import prywatne as PRV                                           # 2.57: dane właściciela z data/prywatne.json
import contextlib, datetime as dt, json, os, re, secrets, sqlite3, threading, time, unicodedata
from pathlib import Path

from . import rdzen as R

PORT = 8793
FUNNEL_PORT = 10000                                  # 2.46.1: 8443 zajmuje Centrum dowodzenia (tailscale serve)
LABEL = "pl.sebastian.rekrutacja-klienci"
STATUSES = {"zaproszony": "zaproszony — jeszcze nie wszedł", "onboarding": "onboarding", "aktywny": "szuka pracy",
            "wstrzymany": "wstrzymany", "praca": "znalazł(a) pracę"}
# Ustawienia klienta na start (pierwszy tydzień spokojnie, wszystko do zatwierdzenia; potem klient zmienia w Ustawieniach).
CLIENT_DEFAULTS = {"autopilot": False, "limit_dzienny": 10, "spontaniczne": False, "rozmowa": False, "alerty": False,
                   "whatsapp": False, "gemini_limit_dzienny": 80, "cbop_partner": "", "owca_cel": 10, "frazy": ""}
SHARED_SECRETS = {"sebastian", "gemini", "adzuna_id", "adzuna_key", "jooble"}                 # skrzynka Sebastiana i klucz Gemini — wspólne z panelem Agi


# ================================================================ rejestr klientów

def registry(base):
    con = sqlite3.connect(base.folder() / "klienci.sqlite3", timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
    CREATE TABLE IF NOT EXISTS klienci(id TEXT PRIMARY KEY, imie_nazwisko TEXT NOT NULL, email TEXT DEFAULT '', telefon TEXT DEFAULT '',
        plec TEXT DEFAULT '', status TEXT DEFAULT 'zaproszony', utworzono TEXT, aktywny_od TEXT DEFAULT '', praca_od TEXT DEFAULT '',
        uwagi TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    """)
    return contextlib.closing(con)


def slug(name):
    s = unicodedata.normalize("NFKD", name.replace("ł", "l").replace("Ł", "L")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "klient"


def clients(base, statuses=None):
    with registry(base) as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM klienci ORDER BY utworzono")]
    return [r for r in rows if not statuses or r["status"] in statuses]


def client(base, cid):
    with registry(base) as c:
        r = c.execute("SELECT * FROM klienci WHERE id=?", (cid,)).fetchone()
    return dict(r) if r else None


def find(base, text):
    """Klient po id albo imieniu i nazwisku (bez polskich znaków, w dowolnej kolejności), albo po samym nazwisku, gdy jednoznaczne."""
    words = slug(text).split("-")
    rows = clients(base)
    for r in rows:
        if r["id"] == slug(text) or sorted(slug(r["imie_nazwisko"]).split("-")) == sorted(words):
            return r
    hits = [r for r in rows if all(w in slug(r["imie_nazwisko"]).split("-") for w in words)]
    return hits[0] if len(hits) == 1 else None


def set_status(base, cid, status, **extra):
    with registry(base) as c:
        c.execute("UPDATE klienci SET status=? WHERE id=?", (status, cid))
        for k, v in extra.items():
            c.execute(f"UPDATE klienci SET {k}=? WHERE id=?", (v, cid))
        c.commit()


def meta(base, k, v=None):
    with registry(base) as c:
        if v is None:
            r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
            return r[0] if r else ""
        c.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
        c.commit()
        return v


def public_url(base):
    return meta(base, "adres_publiczny").rstrip("/")


def client_url(base, cid):
    u = public_url(base) or f"http://127.0.0.1:{PORT}"
    return f"{u}/k/{cid}"


# ================================================================ kontekst klienta

class ClientContext:
    """ctx dodatku widziany oczami jednego klienta: własny folder, baza, ustawienia i hasło skrzynki.
    Wszystko inne (model, log, czas, WhatsApp do Andrzeja) — jak w zwykłym ctx."""
    klient = True

    def __init__(self, base, cid):
        self._base, self.cid = base, cid

    def __getattr__(self, name):
        return getattr(self._base, name)

    def folder(self):
        p = self._base.folder() / "klienci" / self.cid
        p.mkdir(parents=True, exist_ok=True)
        return p

    def db(self):
        con = sqlite3.connect(self.folder() / "stan.sqlite3", timeout=30)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        return con

    def settings(self):
        merged = dict(self._base.manifest.get("ustawienia", {}))
        merged.update(CLIENT_DEFAULTS)
        with contextlib.suppress(Exception):
            merged.update(json.loads((self.folder() / "ustawienia.json").read_text(encoding="utf-8")))
        return merged

    def set_setting(self, key, value):
        return type(self._base).set_setting(self, key, value)

    def _key(self, name):
        return name if name in SHARED_SECRETS else f"klient-{self.cid}-{name}"

    def secret(self, name):
        if name in SHARED_SECRETS:
            return R.secret(self._base, name)                    # wspólne: pęk kluczy (albo plik prób w folderze Agi)
        return self._base.secret(self._key(name))

    def set_secret(self, name, value):
        return self._base.set_secret(self._key(name), value)

    @property
    def meski(self):
        with contextlib.suppress(Exception):
            return R.is_male(R.load_facts(self))
        return False

    def ask(self, prompt, **kw):
        return self._base.ask(R.adapt_prompt(prompt, client=True, male=self.meski), **kw)

    def info_line(self):
        c = client(self._base, self.cid) or {}
        return c.get("imie_nazwisko") or self.cid


def ctx_for(base, cid):
    return ClientContext(base, cid)


# ================================================================ zakładanie, wejście, koniec

def add(base, name, email="", phone="", gender=""):
    """Nowy klient: folder, pusta baza, link pierwszego wejścia (ważny do ustawienia hasła). Zwraca (klient, link)."""
    name = " ".join(name.split())
    if len(name.split()) < 2:
        raise ValueError("Podaj imię i nazwisko klienta.")
    email = (email or "").strip().lower()
    if email and not R.EMAIL_OK.match(email):
        raise ValueError(f"To nie wygląda na adres e-mail: {email}")
    cid, n = slug(name), 2
    while client(base, cid):
        cid, n = f"{slug(name)}-{n}", n + 1
    gender = gender if gender in ("k", "m") else guess_gender(name)
    with registry(base) as c:
        c.execute("INSERT INTO klienci(id,imie_nazwisko,email,telefon,plec,status,utworzono) VALUES(?,?,?,?,?,'zaproszony',?)",
                  (cid, name, email, phone, gender, base.now().isoformat(timespec="seconds")))
        c.commit()
    k = ctx_for(base, cid)
    f = R.load_facts(k)
    first, _, last = name.partition(" ")
    f["osoba"].update({"imie": first, "nazwisko": last, "email": email, "telefon": phone, "plec": gender})
    f["profil"] = []
    f["kryteria"] = {"chce": [], "nie_chce": [], "szukam": []}
    R.save_facts(k, f)
    with R.db(k) as c:
        tok = secrets.token_urlsafe(18)
        R.meta_set(c, "token_startowy", tok)
        R.meta_set(c, "adres_panelu", client_url(base, cid))           # linki w mailach owcy prowadzą do panelu klienta
        with contextlib.suppress(Exception), R.db(base) as cb:           # raporty i przypomnienia przyjdą ze skrzynki Sebastiana
            R.meta_set(c, "poczta_sebastian", R.meta_get(cb, "poczta_sebastian"))
    return client(base, cid), f"{client_url(base, cid)}/start/{tok}"


def new_link(base, cid):
    k = ctx_for(base, cid)
    with R.db(k) as c:
        tok = secrets.token_urlsafe(18)
        R.meta_set(c, "token_startowy", tok)
    return f"{client_url(base, cid)}/start/{tok}"


FEMALE_EXCEPTIONS = {"kuba", "barnaba", "bonawentura", "kosma", "jarema", "zawisza"}


def guess_gender(name):
    first = slug(name.split()[0]) if name.split() else ""
    return "k" if first.endswith("a") and first not in FEMALE_EXCEPTIONS else "m"


def invite_mail(base, cl, link):
    """Mail powitalny ze skrzynki Sebastiana z linkiem pierwszego wejścia. Zwraca '' albo opis błędu."""
    from . import poczta as P
    try:
        import mail_szablon as MS
    except ImportError:                                                       # pragma: no cover
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        import mail_szablon as MS
    if not cl.get("email"):
        return "klient nie ma adresu e-mail"
    with R.db(base) as c:
        seb = R.meta_get(c, "poczta_sebastian")
    pwd = R.secret(base, "sebastian")
    if not seb or not pwd:
        return "brak skrzynki Sebastiana"
    first = cl["imie_nazwisko"].split()[0]
    fem = cl.get("plec") != "m"
    intro = (f"Cześć, {first}! Tu Sebastian — asystent {PRV.get('wlasciciel_dopelniacz')}. Od dziś pomogę Ci szukać pracy: sam znajdę "
             "pasujące oferty, do każdej przygotuję dopasowane CV i list motywacyjny, a gdy je zatwierdzisz, wyślę je z Twojej "
             "skrzynki i dopilnuję odpowiedzi.")
    rows = [("Jak zacząć", "kliknij przycisk poniżej, ustaw hasło i przejdź przez krótki start (ok. 15 minut)"),
            ("Co będzie potrzebne", "CV (PDF albo Word) i dostęp do swojej skrzynki Gmail"),
            ("Pierwszy tydzień", "spokojnie: kilka ofert dziennie, każdą aplikację zatwierdzasz jednym kliknięciem"),
            ("Prywatność", "dane leżą na komputerze Andrzeja, widzisz je tylko Ty; możesz je usunąć w każdej chwili")]
    text = (f"Cześć, {first}!\n\nTu Sebastian — asystent {PRV.get('wlasciciel_dopelniacz')}. Od dziś pomogę w szukaniu pracy.\n\n"
            f"Start: {link}\n\n" + "\n".join(f"• {a}: {b}" for a, b in rows) + "\n\nSebastian")
    html = MS.render("Zaczynamy szukać pracy", intro, rows, [("Zaczynam", link)],
                     "Link działa do ustawienia hasła. Gdyby wygasł — napisz do Andrzeja, wyśle nowy.")
    try:
        P.send(seb, pwd, cl["email"], "Sebastian: zaczynamy szukać dla Ciebie pracy", text, name="Sebastian", html=html)
    except Exception as e:
        return f"{type(e).__name__}: {str(e)[:160]}"
    return ""


def remove(base, cid):
    """Usuwa klienta całkowicie: folder z danymi, hasło skrzynki i wpis w rejestrze."""
    import shutil
    k = ctx_for(base, cid)
    with contextlib.suppress(Exception):
        if os.environ.get("SEBASTIAN_TESTY") != "1" and os.uname().sysname == "Darwin":
            import subprocess
            subprocess.run(["security", "delete-generic-password", "-s", f"sebastian-{base.id}", "-a", k._key("aga")], capture_output=True)
    shutil.rmtree(base.folder() / "klienci" / cid, ignore_errors=True)
    with registry(base) as c:
        c.execute("DELETE FROM klienci WHERE id=?", (cid,))
        c.commit()


STOP_SETTINGS = {"wstrzymane": True, "owca": False, "szukanie": False, "spontaniczne": False, "alerty": False,
                 "rozmowa": False, "przypomnienia": False, "podziekowania": False, "whatsapp": False}


def found_job(base, cid, send=None):
    """Klient znalazł pracę: koniec szukania, gratulacje mailem, wiadomość do Andrzeja. Zwraca tekst gratulacji."""
    k = ctx_for(base, cid)
    for key, v in STOP_SETTINGS.items():
        with contextlib.suppress(Exception):
            k.set_setting(key, v)
    set_status(base, cid, "praca", praca_od=base.now().date().isoformat())
    f = R.load_facts(k)
    fem = not R.is_male(f)
    first = f["osoba"].get("imie") or (client(base, cid) or {}).get("imie_nazwisko", "").split(" ")[0]
    text = (f"Gratulacje, {first}! 🎉 Świetna robota — cieszę się razem z Tobą.\n\n"
            "Kończymy szukanie: wstrzymałem wysyłkę aplikacji, codzienne cele i raporty, więc nie będę się już przypominał. "
            "Odpowiedzi od pracodawców mogą jeszcze przychodzić na Twoją skrzynkę, ale nie musisz się nimi przejmować.\n\n"
            f"Jeśli kiedyś zechcesz wrócić do szukania, jestem dla Ciebie — daj znać Andrzejowi. A na razie: ciesz się nową pracą. "
            f"{'Dałaś' if fem else 'Dałeś'} radę!")
    with contextlib.suppress(Exception):
        from . import poczta as P
        import mail_szablon as MS
        send = send or P.send
        with R.db(k) as c:
            me, seb = R.mailboxes(c)
        if me and seb and R.secret(base, "sebastian"):
            send(seb, R.secret(base, "sebastian"), me, "🎉 Gratulacje — kończymy szukanie pracy", text + "\n\n— Sebastian",
                 name="Sebastian", html=MS.letter(text, "Sebastian", tagline="asystent szukania pracy"))
    with contextlib.suppress(Exception):
        base.send_text(f"🎉 {(client(base, cid) or {}).get('imie_nazwisko', cid)} znalazł(a) pracę! Szukanie zakończone, gratulacje poszły mailem.",
                       "klient-praca")
    return text


# ================================================================ panel klientów (jeden serwer, każdy klient pod /k/<id>)

class Dispatcher:
    """WSGI: /k/<id>/… → panel tego klienta (osobna aplikacja Flask, osobna sesja). Reszta → strona startowa."""

    def __init__(self, base, make):
        self.base, self.make, self.apps, self.lock = base, make, {}, threading.Lock()

    def app_for(self, cid):
        with self.lock:
            if cid not in self.apps:
                k = ctx_for(self.base, cid)
                a = self.make(k, hosts=None, client=True)
                a.config.update(SESSION_COOKIE_NAME=f"sebastian_{cid}", SESSION_COOKIE_PATH=f"/k/{cid}",
                                SESSION_COOKIE_SECURE=bool(public_url(self.base).startswith("https")))
                self.apps[cid] = a
            return self.apps[cid]

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "") or "/"
        m = re.match(r"^/k/([a-z0-9-]{1,48})(/.*)?$", path)
        if m and client(self.base, m.group(1)):
            environ["SCRIPT_NAME"] = environ.get("SCRIPT_NAME", "") + f"/k/{m.group(1)}"
            environ["PATH_INFO"] = m.group(2) or "/"
            if not m.group(2):
                start_response("302 Found", [("Location", f"/k/{m.group(1)}/")])
                return [b""]
            return self.app_for(m.group(1))(environ, start_response)
        if path == "/healthz":
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"ok"]
        body = ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                "<title>Sebastian — szukanie pracy</title><body style='font-family:system-ui;max-width:520px;margin:12vh auto;"
                "padding:0 20px;color:#262220'><h1 style='color:#6b2337'>Sebastian</h1><p>Asystent szukania pracy " + PRV.get("wlasciciel_dopelniacz") + ". "
                "Do swojego panelu wchodzisz przez link z maila powitalnego.</p></body>").encode()
        start_response("404 Not Found" if path != "/" else "200 OK", [("Content-Type", "text/html; charset=utf-8")])
        return [body]


# ================================================================ praca w tle

def work_round(base, work_once, only=None):
    """Jeden obrót dla wszystkich aktywnych klientów po kolei. Błąd jednego nie zatrzymuje innych. Zwraca listę id."""
    done = []
    for cl in clients(base, ("onboarding", "aktywny")):
        if only and cl["id"] not in only:
            continue
        k = ctx_for(base, cl["id"])
        try:
            with R.db(k) as c:
                if cl["status"] == "onboarding" and R.meta_get(c, "onboarding") == "gotowe":
                    set_status(base, cl["id"], "aktywny", aktywny_od=base.now().isoformat(timespec="seconds"))
                    with contextlib.suppress(Exception):
                        base.send_text(f"🚀 {cl['imie_nazwisko']} skończył(a) start w panelu szukania pracy — Sebastian zaczyna szukać ofert.",
                                       "klient-start")
                url = client_url(base, cl["id"])
                if public_url(base) and R.meta_get(c, "adres_panelu") != url:
                    R.meta_set(c, "adres_panelu", url)
            work_once(k)
            done.append(cl["id"])
        except Exception:
            base.log.exception(f"Rekrutacja klienci: praca dla {cl['id']}")
    return done


def worker(base, work_once, stop):
    import fcntl
    lock = open(base.folder() / ".praca-klienci.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        base.log.warning("Rekrutacja klienci: praca w tle działa już w innym procesie.")
        return
    while not stop.is_set():
        with contextlib.suppress(Exception):
            work_round(base, work_once)
        stop.wait(10)


def serve(base):
    from werkzeug.serving import make_server
    from . import panel as PN
    app = Dispatcher(base, PN.make_app)
    stop = threading.Event()
    threading.Thread(target=worker, args=(base, PN.work_once, stop), daemon=True, name="rekrutacja-klienci").start()
    srv = make_server("127.0.0.1", PORT, app, threaded=True)
    base.log.info(f"Rekrutacja klienci: panel na 127.0.0.1:{PORT} ({public_url(base) or 'bez Funnel'})")
    print(f"Panel klientów: http://127.0.0.1:{PORT}  ·  w internecie: {public_url(base) or '— włącz: klienci internet wlacz'}", flush=True)
    try:
        srv.serve_forever()
    finally:
        stop.set()


def mark_onboarding(base, cid):
    """Pierwsze wejście (ustawione hasło) — klient przechodzi start."""
    cl = client(base, cid)
    if cl and cl["status"] == "zaproszony":
        set_status(base, cid, "onboarding")


def summary(base, cid):
    """Krótki stan klienta dla Andrzeja: wysłane, czeka na zatwierdzenie, zaproszenia."""
    k = ctx_for(base, cid)
    out = {"wyslane": 0, "do_zatwierdzenia": 0, "zaproszenia": 0, "skrzynka": ""}
    with contextlib.suppress(Exception), R.db(k) as c:
        q = lambda st: c.execute(f"SELECT COUNT(*) FROM aplikacje WHERE status IN ({','.join('?' * len(st))})", st).fetchone()[0]
        out.update(wyslane=q(tuple(R.SENT)), do_zatwierdzenia=q(tuple(R.TODO)), zaproszenia=q(("zaproszenie", "rozmowa", "oferta")),
                   skrzynka=R.mailboxes(c)[0])
    return out
