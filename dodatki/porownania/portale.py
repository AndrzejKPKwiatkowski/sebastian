"""Portale towarzystw — Sebastian sam się loguje (2.38).

Każdy portal ma własny profil przeglądarki (data/dodatki/porownania/przegladarka/<id>), więc logowanie i „zapamiętane
urządzenie” zostają między uruchomieniami. Hasła są tylko w Pęku kluczy macOS (usługa „SebastianPortale”).
Kod jednorazowy:
  • mail — Sebastian czyta skrzynki (te same, co do nauki z poczty) i bierze świeży kod od nadawcy portalu,
  • sms  — Sebastian pisze Ci na WhatsAppie „podaj kod”, Ty odpisujesz sam kod,
  • brak — portal kodu nie wysyła.
Bezpiecznik: Sebastian nie klika niczego, co wysyła wniosek, zawiera lub podpisuje umowę albo płaci (FORBIDDEN).
Kalkulatory (etap 2b) powstają z nagrań: polecenie „nagraj <portal>” otwiera przeglądarkę z zapisem kliknięć.
"""
import contextlib, email, email.header, email.utils, re, sys, time
from pathlib import Path

from . import rdzen as R

DEFAULTS = [
    ("warta", "Warta eAgent", "https://eagent.warta.pl/", "mail", "warta"),
    ("vienna", "Vienna Life vLife", "https://vlife.viennalife.pl/", "brak", ""),
    ("leadenhall", "Leadenhall LIS", "https://lis.leadenhall.com/iau_live/bts/broker/dashboard", "brak", ""),
    ("generali", "Generali portal", "https://portal.generali.pl", "sms", "generali"),
    ("uniqa", "UNIQA portal agenta", "https://portal.uniqa.pl/portal/agent/home", "sms", "uniqa"),
    ("ergohestia", "ERGO Hestia", "https://login.ergohestia.pl", "sms", "hestia"),
    ("simplea", "Simplea agent", "https://agent.mojasimplea.pl/", "brak", ""),
]
SERVICE = "SebastianPortale"
FORBIDDEN = re.compile(r"wy[sś]lij\s+wniosek|z[łl][oó][zż]\s+wniosek|zawrzyj|zawarcie\s+umowy|podpisz|zatwierd[zź]\s+wniosek|op[łl]a[cć]|"
                       r"wy[sś]lij\s+do\s+(klienta|towarzystwa|underwritingu)|wystaw\s+polis|kup\b|zam[oó]w", re.I)
SUBMIT_TEXT = re.compile(r"zaloguj|log ?in|sign ?in|dalej|next|kontynuuj|potwierd[zź]|weryfikuj|wy[sś]lij kod|ok\b|submit", re.I)
REMEMBER = re.compile(r"zapami[eę]taj|remember|zaufaj|nie pytaj|trust", re.I)
CODE_SEL = ('input[autocomplete="one-time-code"], input[name*="code" i], input[id*="code" i], input[name*="kod" i], input[id*="kod" i], '
            'input[name*="otp" i], input[id*="otp" i], input[name*="token" i], input[placeholder*="kod" i], input[name*="pin" i], input[id*="pin" i]')
USER_SEL = ('input[type="email"], input[autocomplete="username"], input[name*="user" i], input[id*="user" i], input[name*="login" i], '
            'input[id*="login" i], input[name*="mail" i], input[name*="ident" i], input[type="text"]')
LOGIN_URL = re.compile(r"login|signin|sign-in|logowanie|/cas/|/auth|/sso|/oauth|/idp", re.I)
LOGGED = re.compile(r"wyloguj|logout|log out|sign out|wylogowanie|m[oó]j pulpit", re.I)   # Vienna vLife: „Mój pulpit”, wylogowanie to ikonka
SEARCH = re.compile(r"szukaj|search|filtr", re.I)
CODE_RE = re.compile(r"(?<![\d-])(\d{4,8})(?![\d-])")


class LoginError(RuntimeError):
    pass


# ================================================================ baza portali

def setup(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS portale(id TEXT PRIMARY KEY, nazwa TEXT, url TEXT, kod TEXT DEFAULT 'brak', nadawca TEXT DEFAULT '',
        aktywny INTEGER DEFAULT 1, status TEXT DEFAULT '', komunikat TEXT DEFAULT '', kiedy TEXT DEFAULT '', zrzut TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS kody(id INTEGER PRIMARY KEY, portal TEXT, poproszono REAL, kod TEXT DEFAULT '', status TEXT DEFAULT 'czeka');
    """)
    for pid, name, url, code, sender in DEFAULTS:
        c.execute("INSERT OR IGNORE INTO portale(id,nazwa,url,kod,nadawca) VALUES(?,?,?,?,?)", (pid, name, url, code, sender))
    c.commit()


def all_portals(c):
    setup(c)
    return [dict(r) for r in c.execute("SELECT * FROM portale WHERE aktywny=1 ORDER BY rowid")]


def get(c, pid):
    setup(c)
    r = c.execute("SELECT * FROM portale WHERE id=?", (pid,)).fetchone()
    if not r:
        raise LoginError(f"Nie znam portalu „{pid}”. Są: " + ", ".join(p["id"] for p in all_portals(c)))
    return dict(r)


def add(c, pid, name, url, code="brak", sender=""):
    setup(c)
    pid = re.sub(r"[^a-z0-9_]", "", R.plain(pid))[:30]
    if not pid or not re.match(r"^https://", url or ""):
        raise LoginError("Podaj krótki identyfikator i adres zaczynający się od https://")
    if code not in ("mail", "sms", "brak"):
        raise LoginError("Kod: mail, sms albo brak.")
    c.execute("INSERT OR REPLACE INTO portale(id,nazwa,url,kod,nadawca,aktywny) VALUES(?,?,?,?,?,1)", (pid, name or pid, url, code, sender))
    c.commit()
    return pid


def remember_result(c, pid, status, msg, shot=""):
    c.execute("UPDATE portale SET status=?, komunikat=?, kiedy=?, zrzut=? WHERE id=?", (status, msg[:300], R.stamp(), str(shot), pid))
    c.commit()


# ================================================================ hasła (Pęk kluczy)

def _keyring():
    if sys.platform != "darwin":
        raise LoginError("Hasła do portali trzymam tylko w Pęku kluczy na Macu.")
    import keyring
    from keyring.backends.macOS import Keyring
    keyring.set_keyring(Keyring())
    return keyring


def creds(pid, kr=None):
    kr = kr or _keyring()
    login, pw = kr.get_password(SERVICE, f"{pid}:login"), kr.get_password(SERVICE, f"{pid}:haslo")
    if not (login and pw):
        raise LoginError(f"Brak loginu/hasła do „{pid}”. W Terminalu: python sebastian.py dodatek porownania portal-haslo {pid}")
    return login, pw


def set_creds(pid, login, pw, kr=None):
    kr = kr or _keyring()
    kr.set_password(SERVICE, f"{pid}:login", login)
    kr.set_password(SERVICE, f"{pid}:haslo", pw)


def has_creds(pid, kr=None):
    with contextlib.suppress(Exception):
        return bool(creds(pid, kr))
    return False


# ================================================================ kody jednorazowe

def code_from_text(text):
    """Kod z treści maila: token z prefiksem (Warta: „CASMFA-358028532” — cały), potem liczba przy słowie kod/code/hasło,
    inaczej pierwsza 4–8-cyfrowa."""
    t = re.sub(r"\s+", " ", text or "")
    m = re.search(r"(?<![\w-])([A-Z]{2,12}-\d{4,12})(?![\w-])", t)
    if m:
        return m.group(1)
    m = re.search(r"(?:kod\w*|code|hasł\w* jednorazow\w*|token|pin)\D{0,40}?(\d{4,8})(?!\d)", t, re.I)
    if m:
        return m.group(1)
    m = CODE_RE.search(t)
    return m.group(1) if m else ""


def _plain_body(msg):
    parts = []
    for p in (msg.walk() if msg.is_multipart() else [msg]):
        if p.get_content_type() in ("text/plain", "text/html"):
            with contextlib.suppress(Exception):
                raw = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace")
                parts.append(re.sub(r"<[^>]+>", " ", raw) if p.get_content_type() == "text/html" else raw)
    return "\n".join(parts)


def code_from_mail(sender, since, S=None, wait=150, every=8):
    """Świeży kod z poczty: wiadomości od `sender` (fragment adresu/nazwy) nadane po `since` (epoch)."""
    import sebastian as SB
    S = S or SB
    end = time.time() + wait
    while time.time() < end:
        for a in S.config().get("accounts", []):
            with contextlib.suppress(Exception):
                m = S.connect(a)
                try:
                    m.select("INBOX", readonly=True)
                    day = time.strftime("%d-%b-%Y", time.gmtime(since - 86400))
                    typ, data = m.search(None, f'(SINCE "{day}")')
                    for num in reversed((data[0] or b"").split()[-25:]):
                        typ, got = m.fetch(num, "(BODY.PEEK[])")
                        msg = email.message_from_bytes(got[0][1])
                        frm = str(email.header.make_header(email.header.decode_header(msg.get("From", ""))))
                        when = email.utils.parsedate_to_datetime(msg.get("Date")).timestamp() if msg.get("Date") else 0
                        if sender.lower() in frm.lower() and when >= since - 60:
                            subj = str(email.header.make_header(email.header.decode_header(msg.get("Subject", ""))))
                            code = code_from_text(subj + "\n" + _plain_body(msg))
                            if code:
                                return code
                finally:
                    with contextlib.suppress(Exception):
                        m.logout()
        time.sleep(every)
    raise LoginError(f"Nie przyszedł mail z kodem od „{sender}” (czekałem {wait // 60} min).")


def ask_code_whatsapp(ctx, c, portal, wait=300, every=4):
    """Kod z SMS-a: Sebastian pyta na WhatsAppie, odpowiedź łapie on_message (pending_code)."""
    c.execute("UPDATE kody SET status='przeterminowany' WHERE status='czeka'")
    rid = c.execute("INSERT INTO kody(portal,poproszono) VALUES(?,?)", (portal["id"], time.time())).lastrowid
    c.commit()
    ctx.send_text(f"🔐 {portal['nazwa']} wysłał Ci SMS z kodem logowania. Odpisz mi sam kod (np. 123456) — czekam 5 minut.", "kod")
    end = time.time() + wait
    while time.time() < end:
        r = c.execute("SELECT kod, status FROM kody WHERE id=?", (rid,)).fetchone()
        if r and r["kod"]:
            c.execute("UPDATE kody SET status='uzyty' WHERE id=?", (rid,))
            c.commit()
            return r["kod"]
        time.sleep(every)
    c.execute("UPDATE kody SET status='przeterminowany' WHERE id=?", (rid,))
    c.commit()
    raise LoginError("Nie dostałem kodu z SMS-a w 5 minut.")


def take_code_reply(c, text, now=None):
    """Odpowiedź na WhatsAppie z kodem → zapis. True, gdy była prośba o kod (wiadomość „zjedzona”)."""
    setup(c)
    t = re.sub(r"[\s-]", "", text or "")
    if not re.fullmatch(r"\d{4,8}", t):
        return False
    r = c.execute("SELECT id FROM kody WHERE status='czeka' AND poproszono>? ORDER BY id DESC LIMIT 1", ((now or time.time()) - 330,)).fetchone()
    if not r:
        return False
    c.execute("UPDATE kody SET kod=?, status='odebrany' WHERE id=?", (t, r["id"]))
    c.commit()
    return True


# ================================================================ logowanie (Playwright)

def _visible(loc, limit=12):
    out = []
    for i in range(min(loc.count(), limit)):
        el = loc.nth(i)
        with contextlib.suppress(Exception):
            if el.is_visible() and el.is_enabled():
                out.append(el)
    return out


def _label(el):
    with contextlib.suppress(Exception):
        return (el.inner_text(timeout=500) or el.get_attribute("value") or el.get_attribute("aria-label") or "").strip()
    return ""


def safe_click(el):
    text = _label(el)
    if FORBIDDEN.search(text):
        raise LoginError(f"Bezpiecznik: nie klikam „{text[:60]}”.")
    el.click(timeout=5000)


def _settle(page, ms=2500):
    with contextlib.suppress(Exception):
        page.wait_for_load_state("networkidle", timeout=ms * 4)
    page.wait_for_timeout(ms)


def _is_search(el):
    """Pole wyszukiwania (np. Vienna „wyszukaj klienta lub umowę”) — nigdy nie jest polem kodu."""
    with contextlib.suppress(Exception):
        return el.get_attribute("type") == "search" or bool(SEARCH.search(" ".join(filter(None, (
            el.get_attribute(a) for a in ("name", "id", "placeholder", "aria-label", "title"))))))
    return False


def _code_fields(page, after_password=False):
    """Pole na kod: po nazwie/autocomplete; po wpisaniu hasła — także jedyne widoczne pole tekstowe/liczbowe."""
    found = [el for el in _visible(page.locator(CODE_SEL)) if (el.get_attribute("type") or "text") not in ("password", "hidden", "checkbox")
             and not _is_search(el)]
    if not found and after_password and not _visible(page.locator('input[type="password"]')):
        plain = [el for el in _visible(page.locator('input[type="text"], input[type="tel"], input[type="number"], input:not([type])'))
                 if not _is_search(el)]
        if len(plain) == 1:
            found = plain
    return found


MFA_TEXT = re.compile(r"token|\bmfa\b|uwierzyteln|kod (weryfikacyjny|jednorazowy|sms|z wiadomo)|jednorazow|one[- ]time|verification code|\botp\b", re.I)


def _secret_code_fields(page):
    """Pole kodu, które udaje hasło (np. Warta CAS „Przekaż Token MFA” — znaki ukryte, ikonka oka).
    Tylko po wpisaniu hasła, gdy nie ma pola loginu ani komunikatu o błędnym haśle, a strona mówi o tokenie/kodzie."""
    pws = _visible(page.locator('input[type="password"]'))
    if len(pws) != 1 or _user_fields(page):
        return []
    attrs = R.plain(" ".join(filter(None, (pws[0].get_attribute(a) for a in ("name", "id", "placeholder", "autocomplete", "aria-label")))))
    if re.search(r"token|otp|code|kod|mfa|one-time", attrs):
        return pws
    with contextlib.suppress(Exception):
        text = page.inner_text("body", timeout=3000)
        if MFA_TEXT.search(text) and not re.search(r"nieprawidłow|błędn[ey] (login|hasło)|incorrect|invalid (user|password)", text, re.I):
            return pws
    return []


def _user_fields(page):
    out = []
    for el in _visible(page.locator(USER_SEL)):
        name = R.plain(" ".join(filter(None, (el.get_attribute("name"), el.get_attribute("id"), el.get_attribute("placeholder"),
                                              el.get_attribute("autocomplete")))))
        if re.search(r"szukaj|search|kod|code|otp|token|\bpin|one-time", name):
            continue
        out.append(el)
    return out


def _tick_remember(page):
    for box in _visible(page.locator('input[type="checkbox"]')):
        with contextlib.suppress(Exception):
            lab = box.evaluate("e => (e.labels && e.labels[0] ? e.labels[0].innerText : '') + ' ' + (e.name||'') + ' ' + (e.id||'')")
            if REMEMBER.search(lab or "") and not box.is_checked():
                box.check(timeout=2000)


def _submit(page, field):
    before = page.url
    field.press("Enter")
    _settle(page, 1500)
    if page.url != before or not field.is_visible():
        return
    for b in _visible(page.locator('button, input[type="submit"], [role="button"]'), 30):
        if SUBMIT_TEXT.search(_label(b)) or (b.get_attribute("type") == "submit"):
            safe_click(b)
            _settle(page)
            return


RESEND = re.compile(r"ponownie|resend|again|alternatywn|\bsms\b|nowy kod|nowy token|wygeneruj", re.I)


def _submit_code(page, field):
    """Zatwierdza kod przyciskiem „Zaloguj/Zatwierdź”, nie Enterem — Enter w Warcie CAS „klika” pierwszy przycisk formularza,
    czyli „Wyślij ponownie”, co unieważnia wpisany token (2.43.2)."""
    buttons = [b for b in _visible(page.locator('button, input[type="submit"], [role="button"]'), 30) if not RESEND.search(_label(b))]
    best = [b for b in buttons if SUBMIT_TEXT.search(_label(b))] or [b for b in buttons if b.get_attribute("type") == "submit"]
    if best:
        safe_click(best[0])
    else:
        field.press("Enter")
    _settle(page)


def logged_in(page, after_password=False):
    with contextlib.suppress(Exception):
        if LOGGED.search(page.locator("body").inner_text(timeout=3000)[:20000]) and not _visible(page.locator('input[type="password"]')):
            return True
    if _visible(page.locator('input[type="password"]')) or _code_fields(page, after_password):
        return False
    return not LOGIN_URL.search(page.url)


def _error_hint(page):
    with contextlib.suppress(Exception):
        txt = re.sub(r"\s+", " ", page.locator("body").inner_text(timeout=2000))
        return next((s for s in re.split(r"(?<=[.!?])\s", txt) if re.search(r"błęd|niepraw|invalid|incorrect|zablok|wygas", s, re.I)), "")[:160]
    return ""


DEVICE_NAME = "Sebastian Mac Studio"
DEVICE_TEXT = re.compile(r"nazw\w*\W+(\w+\W+){0,3}urządze|nazw\w* (dla )?(tego )?urządzenia|device name|name (this|your) device", re.I)
CONFIRM = re.compile(r"zatwierd|zapisz|potwierd|dalej|kontynuuj|zaloguj|\bok\b|save|confirm|continue", re.I)
CLOSE = re.compile(r"^\s*(zamknij|ok|rozumiem|zapozna\w+( się)?|później|pomiń|nie teraz|×|✕|x|close|dismiss|got it)\s*$", re.I)


def _device_name_page(page):
    with contextlib.suppress(Exception):
        return bool(DEVICE_TEXT.search(page.inner_text("body", timeout=3000)))
    return False


def _name_device(page, log):
    """Warta: po tokenie MFA „nadaj nazwę urządzenia” — zaznacza wpisanie nazwy, wpisuje „Sebastian Mac Studio”, zatwierdza."""
    for el in _visible(page.locator('input[type="radio"], input[type="checkbox"]')):
        with contextlib.suppress(Exception):
            lab = R.plain(" ".join(filter(None, (el.get_attribute("value"), el.get_attribute("id"), el.get_attribute("aria-label"),
                                                 el.evaluate("e => (e.labels && e.labels[0] && e.labels[0].innerText) || ''")))))
            if re.search(r"nazw|wpisz|nowe|zapami|remember", lab) and not el.is_checked():
                el.check(timeout=3000)
    _settle(page, 800)
    fields = [el for el in _visible(page.locator('input[type="text"], input:not([type])')) if not _is_search(el)]
    if fields:
        fields[0].fill(DEVICE_NAME)
    buttons = [b for b in _visible(page.locator('button, input[type="submit"], [role="button"]'), 30) if not RESEND.search(_label(b))]
    best = [b for b in buttons if CONFIRM.search(_label(b))] or [b for b in buttons if b.get_attribute("type") == "submit"]
    if best:
        safe_click(best[0])
    elif fields:
        fields[0].press("Enter")
    log(f"nadana nazwa urządzenia: {DEVICE_NAME}")
    _settle(page)


def dismiss_popups(page, log=lambda m: None, rounds=6):
    """Zamyka okienka „nowości / komunikaty” po zalogowaniu (Warta). Klika tylko „Zamknij / OK / Rozumiem / ×”."""
    closed = 0
    for _ in range(rounds):
        hit = None
        for b in _visible(page.locator('button, [role="button"], a.close, .close, [aria-label*="zamknij" i], [aria-label*="close" i]'), 40):
            with contextlib.suppress(Exception):
                lab = _label(b) or b.get_attribute("aria-label") or ""
                if CLOSE.search(lab) or re.search(r"zamknij|close", b.get_attribute("aria-label") or "", re.I):
                    hit = b
                    break
        if not hit:
            break
        with contextlib.suppress(Exception):
            safe_click(hit)
            closed += 1
        page.wait_for_timeout(1200)
    if closed:
        log(f"zamknięte komunikaty: {closed}")
    return closed


def login(page, portal, credentials, get_code, log=lambda m: None, navigate=True, ratownik=None):
    """Logowanie na otwartej stronie. → True/rzuca LoginError. Działa dla formularzy jedno- i dwuetapowych oraz z kodem.
    Na nieznanym ekranie — ratownik (podręcznik + lokalny model, 2.44). Po zalogowaniu zamyka okienka z komunikatami."""
    ok = _login_flow(page, portal, credentials, get_code, log, navigate, ratownik)
    if ok:
        dismiss_popups(page, log)
    return ok


def _login_flow(page, portal, credentials, get_code, log, navigate, ratownik=None):
    if navigate:
        page.goto(portal["url"], wait_until="domcontentloaded", timeout=60000)
        _settle(page)
    if logged_in(page):
        log("już zalogowany (zapamiętana sesja)")
        return True
    user, pw = credentials
    filled_user = asked_code = pw_done = False
    retry_code, last_code, sent_at = True, "", time.time()
    named = False
    for step in range(10):
        if asked_code and not named and _device_name_page(page):         # Warta: po tokenie — nazwa urządzenia
            named = True
            _name_device(page, log)
            if logged_in(page, pw_done):
                return True
            continue
        codes = _code_fields(page, pw_done)
        if portal.get("kod") == "brak":                  # portal bez kodów (np. Vienna) — pojedyncze pole po haśle to nie kod
            codes = []
        pws = _visible(page.locator('input[type="password"]'))
        if pw_done and pws and not codes and portal.get("kod") != "brak":
            codes = _secret_code_fields(page)          # Warta: token MFA w polu typu „hasło”
            if codes:
                pws = []
        if pws:
            if pw_done:                                                  # znowu formularz hasła — portal odrzucił dane
                raise LoginError("Portal nie przyjął loginu albo hasła." + (f" Odpowiada: {_error_hint(page)}" if _error_hint(page) else ""))
            if not filled_user:
                users = _user_fields(page)
                if users:
                    users[0].fill(user)
                    filled_user = True
            pws[0].fill(pw)
            _tick_remember(page)
            log("wpisane login i hasło")
            pw_done = True
            _submit(page, pws[0])
        elif codes:
            if asked_code:
                if retry_code and portal.get("kod") == "mail":          # pierwszy token nie przeszedł — świeży z nowego maila
                    retry_code = False
                    log("portal nie przyjął kodu — czekam na nowy mail z kodem")
                    code = get_code(portal, sent_at)
                    if code and code != last_code:
                        codes[0].fill(code)
                        last_code = code
                        _submit_code(page, codes[0])
                        if logged_in(page, pw_done):
                            return True
                        continue
                raise LoginError("Portal nie przyjął kodu." + (f" Odpowiada: {_error_hint(page)}" if _error_hint(page) else ""))
            since = time.time() - 90
            log("portal prosi o kod jednorazowy")
            code = get_code(portal, since)
            log(f"kod z {'maila' if portal.get('kod') == 'mail' else 'odpowiedzi'}: {code[:3]}… ({len(code)} znaków)")
            codes[0].fill(code)
            last_code, sent_at = code, time.time()
            _tick_remember(page)
            asked_code = True
            _submit_code(page, codes[0])
        elif not filled_user and _user_fields(page):
            el = _user_fields(page)[0]
            el.fill(user)
            filled_user = True
            log("wpisany login (logowanie dwuetapowe)")
            _submit(page, el)
        else:
            break
        if logged_in(page, pw_done):
            return True
    if logged_in(page, pw_done):
        return True
    if _error_hint(page):
        raise LoginError(f"Portal odpowiada: {_error_hint(page)}")
    if ratownik is not None:
        import sys
        values = {"login": user, "haslo": pw, "kod": lambda: get_code(portal, time.time() - 90), "nazwa_urzadzenia": DEVICE_NAME}
        if ratownik.rescue(page, sys.modules[__name__], portal.get("id") or "portal", "zalogować się i dojść do pulpitu agenta",
                           lambda: logged_in(page, True), values):
            return True
        raise LoginError("Nieznany ekran — ratownik nie dał rady. Raport dla Claude jest wyżej (i w data/…/ratownik/raporty).")
    raise LoginError("Nie udało się zalogować — strona wygląda inaczej, niż się spodziewałem. Zobacz zrzut ekranu.")


def browser(pw_api, profile, headless=True):
    profile.mkdir(parents=True, exist_ok=True)
    opts = dict(user_data_dir=str(profile), headless=headless, locale="pl-PL", timezone_id="Europe/Warsaw", viewport={"width": 1366, "height": 900})
    with contextlib.suppress(Exception):
        return pw_api.chromium.launch_persistent_context(channel="chrome", **opts)
    return pw_api.chromium.launch_persistent_context(**opts)


def ensure_playwright(log=print):
    """Doinstalowuje Playwright do .venv, jeśli go brak (2.43: wcześniej „No module named 'playwright'” przy zaloguj)."""
    import importlib
    try:
        import playwright.sync_api  # noqa: F401
        return
    except ImportError:
        pass
    import subprocess
    import sys
    log("Doinstalowuję Playwright (sterowanie przeglądarką)…")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "playwright>=1.45,<2"], capture_output=True, text=True)
    if r.returncode:
        raise LoginError("Nie udało się zainstalować Playwright: " + (r.stderr or "")[-300:])
    importlib.invalidate_caches()


def run_login(ctx, c, pid, headless=True, credentials=None, get_code=None, log=print, keep=None):
    """Pełne logowanie do portalu: profil przeglądarki, hasło z Pęku kluczy, kod z maila/WhatsAppa, zrzut ekranu.
    keep(page) — opcjonalnie: co zrobić po zalogowaniu (np. zapis sesji do nagrywania)."""
    ensure_playwright(log)
    from playwright.sync_api import sync_playwright
    portal = get(c, pid)
    credentials = credentials or creds(pid)

    def default_code(p, since):
        if p["kod"] == "mail":
            return code_from_mail(p["nadawca"] or p["id"], since)
        if p["kod"] == "sms":
            return ask_code_whatsapp(ctx, c, p)
        raise LoginError(f"{p['nazwa']} prosi o kod, a w ustawieniach portalu jest „bez kodu” — popraw: portal-dodaj.")
    get_code = get_code or default_code
    base = ctx.folder() / "przegladarka"
    shot = base / f"{pid}_ostatnie.png"
    with sync_playwright() as pw_api:
        bctx = browser(pw_api, base / pid, headless=headless)
        try:
            page = bctx.pages[0] if bctx.pages else bctx.new_page()
            try:
                from . import ratownik as RT
                login(page, portal, credentials, get_code, log, ratownik=RT.make(ctx, log))
                with contextlib.suppress(Exception):
                    page.screenshot(path=str(shot))
                with contextlib.suppress(Exception):
                    bctx.storage_state(path=str(base / f"{pid}_sesja.json"))
                if keep:
                    keep(page)
                remember_result(c, pid, "ok", f"Zalogowany ({page.url[:120]})", shot)
                return {"status": "ok", "komunikat": "Zalogowany.", "url": page.url, "zrzut": str(shot)}
            except Exception as e:
                with contextlib.suppress(Exception):
                    page.screenshot(path=str(shot))
                msg = str(e) if isinstance(e, LoginError) else f"{type(e).__name__}: {str(e)[:200]}"
                remember_result(c, pid, "blad", msg, shot)
                return {"status": "blad", "komunikat": msg, "url": page.url, "zrzut": str(shot)}
        finally:
            bctx.close()
