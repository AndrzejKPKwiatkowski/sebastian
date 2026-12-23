"""Gwaranci — panel (osobny serwer Flask) i praca w tle.

Wejście (2.28): jeden wspólny link /witaj — mail służbowy (imie.nazwisko@inpartners.pl) → Sebastian rozpoznaje osobę
w strukturze → link „Ustaw konto” na ten mail → hasło. Potem logowanie mailem i hasłem. Osobiste linki (/l/<token>) działają dalej. Gwarant za pierwszym razem przechodzi krótki onboarding:
mail → link do kalendarza (tylko zajętość) → kiedy może i ile spotkań w tygodniu. Adept wybiera typ i godzinę, a gwaranta
dobiera system. Panel wystawiam do internetu przez Tailscale Funnel (polecenie: dodatek gwaranci internet wlacz).
"""
import contextlib, datetime as dt, hmac, importlib, json, os, secrets, subprocess, threading, time
from pathlib import Path

from . import przebieg as PB, rdzen as R

HERE = Path(__file__).resolve().parent
OPEN = {"wejscie", "wejscie_mail", "zaloguj", "konto", "link", "dostep", "decyzja", "healthz", "static_css", "awaryjne_odp", "ics_plik"}


def _tailscale(*args):
    for exe in ("tailscale", "/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        with contextlib.suppress(Exception):
            r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=20)
            return r.returncode, (r.stdout + r.stderr).strip()
    return 1, "Nie znalazłem programu tailscale."


def tailscale_ip():
    import re
    code, out = _tailscale("ip", "-4")
    m = re.search(r"\b100\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", out or "")
    return m.group(0) if code == 0 and m else ""


def tailscale_name():
    with contextlib.suppress(Exception):
        code, out = _tailscale("status", "--json")
        return json.loads(out)["Self"]["DNSName"].rstrip(".")
    return ""


_KALK = {}


def kalkulator():
    """(moduł, ctx) dodatku Kalkulacje — do Kalkulatora ubezpieczeń dla asystentów (2.45.17). None, gdy go nie ma."""
    if "x" not in _KALK:
        _KALK["x"] = None
        if os.environ.get("SEBASTIAN_TESTY") == "1":           # testy podają atrapę (make_app(ctx, kalk=…))
            return None
        with contextlib.suppress(Exception):
            import dodatki_host as DH
            info = DH.discover().get("kalkulacje")
            if info:
                _KALK["x"] = DH.load(info)
    return _KALK["x"]


_PLANY = {}


def plany_mod():
    """(moduł, ctx) dodatku Plany finansowe (2.52) — dla adeptów z uprawnieniem „plany”. None, gdy go nie ma."""
    if "x" not in _PLANY:
        _PLANY["x"] = None
        if os.environ.get("SEBASTIAN_TESTY") == "1":
            return None
        with contextlib.suppress(Exception):
            import dodatki_host as DH
            info = DH.discover().get("plany")
            if info:
                _PLANY["x"] = DH.load(info)
    return _PLANY["x"]


def make_app(ctx, kalk=None, plany=None):
    from flask import Flask, abort, g, redirect, render_template, request, session, url_for

    app = Flask(__name__, template_folder=str(HERE / "szablony"), static_folder=None)
    key = ctx.folder() / "sesja.key"
    if not key.exists():
        key.write_text(secrets.token_hex(32), encoding="utf-8")
        with contextlib.suppress(Exception):
            key.chmod(0o600)
    app.secret_key = key.read_text(encoding="utf-8").strip()
    app.config.update(SESSION_COOKIE_NAME="gwaranci", SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      PERMANENT_SESSION_LIFETIME=dt.timedelta(days=120))
    app.jinja_env.globals.update(TYPES=R.TYPES, STATUS=R.STATUS, DAYS_SHORT=R.DAYS_SHORT, DAYS=R.DAYS, hm=R.hm, dur=R.dur, fdate=R.fdate,
                                 parse=R.parse, place_label=R.place_label)

    def csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    app.jinja_env.globals["csrf"] = csrf

    def now():
        return R.now(ctx)

    @app.before_request
    def before():
        g.db = R.db(ctx)
        g.me = R.person(g.db, session.get("pid", "")) if session.get("pid") else None
        if request.method == "POST" and request.endpoint not in ("dostep",):
            if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "-")):
                abort(400)
        if request.endpoint in OPEN:
            return
        if not g.me:
            return redirect(url_for("wejscie"))
        if (request.endpoint or "").startswith("kalkulacje_") and not R.can_calc(g.me):
            abort(403)
        if (request.endpoint or "").startswith("plany_") and not R.can_plan(g.me):
            abort(403)
        if not g.me.get("email") and request.endpoint not in ("dane", "wyloguj"):
            return redirect(url_for("dane"))

    @app.teardown_request
    def close(_):
        if "db" in g:
            g.pop("db").close()

    @app.after_request
    def headers(resp):
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    def page(tpl, **kw):
        ppl = R.people(g.db)
        me = g.me
        is_g = bool(me and R.can_guarantee(me))
        return render_template(tpl, me=me, is_g=is_g, is_admin=bool(me and me.get("admin")), ppl=ppl, is_calc=bool(me and R.can_calc(me) and k),
                               is_plan=bool(me and R.can_plan(me) and pl),
                               struct=lambda pid: R.structure_of(ppl, pid), **kw)

    def msg(title, text, button=None, code=200):
        return page("komunikat.html", title=title, text=text, button=button), code

    @app.route("/healthz")
    def healthz():
        return "ok"

    k = kalk or kalkulator()
    if k:                                                      # 2.45.17: Kalkulator ubezpieczeń dla asystentów (tylko ich kalkulacje)
        importlib.import_module(k[0].__name__ + ".web").register(
            app, k[1], prefix="/kalkulator", back=("/", "← Centrum"), admin=False,
            owner=lambda: (g.me["id"], g.me["imie_nazwisko"]))
    pl = plany or plany_mod()
    if pl:                                                     # 2.52: Plany finansowe dla adeptów (tylko ich plany)
        importlib.import_module(pl[0].__name__ + ".web").register(
            app, pl[1], prefix="/plany", back=("/", "← Centrum"), admin=False,
            owner=lambda: (g.me["id"], g.me["imie_nazwisko"]))

    @app.route("/")
    def home():
        gw = R.guarantor(g.db, g.me["id"])
        if (k and R.can_calc(g.me)) or (pl and R.can_plan(g.me)):   # asystent / adept: centrum z panelami
            return page("centrum.html", onboarding=R.can_guarantee(g.me) and not (gw and gw["gotowe"]))
        if R.can_guarantee(g.me) and not (gw and gw["gotowe"]):
            return redirect(url_for("onboarding"))
        return redirect(url_for("rezerwuj"))

    def domain():
        return (ctx.settings().get("domena_firmowa") or R.FIRM_DOMAIN).strip().lower().lstrip("@")

    @app.route("/witaj")
    def wejscie():
        if g.me:
            return redirect(url_for("home"))
        return page("wejscie.html", domena=domain(), error="", mail="", nieznany="")

    @app.route("/witaj/mail", methods=["POST"])
    def wejscie_mail():
        mail = R.norm_mail(request.form.get("email", ""))[:120]
        if not R.EMAIL_OK.match(mail):
            return page("wejscie.html", domena=domain(), error="To nie wygląda na adres e-mail.", mail=mail, nieznany=""), 400
        p = R.find_by_email(g.db, mail, domain())
        if not p:
            if not mail.endswith("@" + domain()):
                return page("wejscie.html", domena=domain(), mail=mail, nieznany="",
                            error=f"Podaj proszę swój mail służbowy: imie.nazwisko@{domain()}."), 400
            return page("wejscie.html", domena=domain(), error="", mail=mail, nieznany=mail)
        if not R.link_send_allowed(g.db, mail, now()):
            return msg("Link już wysłany", f"Sprawdź skrzynkę {mail} (także folder Oferty/Spam). Kolejny link możesz wysłać za kilka minut.",
                       ("Wróć", url_for("wejscie")))
        if not R.EMAIL_OK.match(p.get("email") or ""):          # pierwszy raz: mail służbowy staje się adresem do zaproszeń
            g.db.execute("UPDATE osoby SET email=? WHERE id=?", (mail, p["id"]))
            g.db.commit()
        err = PB.send_account_link(ctx, g.db, p, mail, now())
        if err:
            return msg("Nie udało się wysłać maila", "Sebastian dał już znać Andrzejowi. Spróbuj proszę za kilka minut.",
                       ("Wróć", url_for("wejscie")), 503)
        return msg("Sprawdź skrzynkę 📬", f"Cześć {p['imie_nazwisko'].split()[0]}! Na adres {mail} wysłaliśmy link "
                   f"„{'Ustaw konto' if not p.get('haslo') else 'Ustaw nowe hasło'}”. Działa {R.LINK_HOURS} h. "
                   "Jeśli go nie widzisz, zajrzyj do folderu Oferty albo Spam.")

    @app.route("/zaloguj", methods=["POST"])
    def zaloguj():
        mail = R.norm_mail(request.form.get("email", ""))[:120]
        if R.login_locked(g.db, mail, now()):
            return page("wejscie.html", domena=domain(), mail=mail, nieznany="",
                        error=f"Za dużo prób. Odczekaj {R.LOGIN_LOCK_MIN} minut albo ustaw nowe hasło niżej."), 429
        p = R.check_login(g.db, mail, request.form.get("haslo", ""), now())
        if not p:
            return page("wejscie.html", domena=domain(), mail=mail, nieznany="",
                        error="Zły mail albo hasło. Nie pamiętasz hasła? Wpisz mail niżej — dostaniesz link do ustawienia nowego."), 401
        session.clear()
        session.permanent = True
        session["pid"] = p["id"]
        return redirect(url_for("home"))

    @app.route("/konto/<tok>", methods=["GET", "POST"])
    def konto(tok):
        p = R.account_link_person(g.db, tok, now())
        if not p:
            return msg("Ten link już nie działa", f"Link jest ważny {R.LINK_HOURS} h i tylko raz. Wpisz swój mail jeszcze raz — dostaniesz nowy.",
                       ("Wyślij nowy link", url_for("wejscie")), 404)
        error = ""
        if request.method == "POST":
            pwd = request.form.get("haslo", "")
            error = R.password_problem(pwd, request.form.get("haslo2", ""))
            if not error:
                R.set_password(g.db, p["id"], pwd, tok, now())
                session.clear()
                session.permanent = True
                session["pid"] = p["id"]
                PB.notify_owner(ctx, f"🔑 Gwaranci: {p['imie_nazwisko']} ustawił(a) konto ({'gwarant' if R.can_guarantee(p) else 'adept'}).", "konto")
                return redirect(url_for("home"))
        return page("konto.html", osoba=p, error=error, rola="gwarant" if R.can_guarantee(p) else "adept",
                    nowe=not p.get("haslo"), minimum=R.PASSWORD_MIN)

    @app.route("/l/<tok>")
    def link(tok):
        p = R.by_token(g.db, tok)
        if not p:
            return msg("Ten link nie działa", "Poproś Andrzeja albo swojego menedżera o nowy osobisty link.", code=404)
        session.clear()
        session.permanent = True
        session["pid"] = p["id"]
        return redirect(url_for("home"))

    @app.route("/wyloguj")
    def wyloguj():
        session.clear()
        return redirect(url_for("wejscie"))

    @app.route("/dostep", methods=["POST"])
    def dostep():
        name = " ".join(request.form.get("imie_nazwisko", "").split())[:80]
        mail = request.form.get("email", "").strip()[:120]
        boss = " ".join(request.form.get("przelozony", "").split())[:80]
        if len(name.split()) < 2 or not R.EMAIL_OK.match(mail):
            return msg("Uzupełnij dane", "Podaj imię i nazwisko oraz poprawny adres e-mail.", ("Wróć", url_for("wejscie")), 400)
        g.db.execute("INSERT INTO prosby(imie_nazwisko,email,telefon,przelozony,utworzono) VALUES(?,?,?,?,?)",
                     (name, mail, request.form.get("telefon", "")[:30], boss, now().isoformat(timespec="seconds")))
        g.db.commit()
        known = R.find_person(g.db, name)
        PB.notify_owner(ctx, f"🙋 Gwaranci: prośba o dostęp — {name} ({mail})" + (f", przełożony: {boss}" if boss else "")
                        + (f". Jest w strukturze — przypisz mail jednym kliknięciem w panelu (Admin → Prośby o dostęp)." if known else
                           f". Nie ma go w strukturze — dodaj: „gwaranci dodaj {name} od {boss or 'Imię Nazwisko przełożonego'}”."), "dostep")
        return msg("Dziękujemy!", "Prośba trafiła do Andrzeja. Gdy przypisze Cię w strukturze, dostaniesz maila z linkiem „Ustaw konto”.")

    @app.route("/dane", methods=["GET", "POST"])
    def dane():
        if request.method == "POST":
            mail = request.form.get("email", "").strip()[:120]
            if not R.EMAIL_OK.match(mail):
                return page("dane.html", error="To nie wygląda na adres e-mail.")
            g.db.execute("UPDATE osoby SET email=?, telefon=? WHERE id=?", (mail, request.form.get("telefon", "").strip()[:30], g.me["id"]))
            g.db.commit()
            return redirect(url_for("home"))
        return page("dane.html", error="")

    # ------------------------------------------------------------ onboarding gwaranta
    @app.route("/gwarant/start", methods=["GET", "POST"])
    def onboarding():
        if not R.can_guarantee(g.me):
            return msg("Panel gwaranta", "Gwarantem zostaje się po pierwszym awansie. Do rezerwacji spotkań przejdź dalej.", ("Rezerwuj", url_for("rezerwuj")))
        gw = R.guarantor(g.db, g.me["id"]) or {"kalendarze": [], "dostepnosc": [], "limit_tyg": 0, "gotowe": 0, "blad": "", "odczyt": ""}
        step = request.args.get("k", "1")
        info = ""
        if request.method == "POST" and step == "1" and request.form.get("zrodlo") == "calcom":
            ref = R.parse_calcom(request.form.get("calcom", ""))
            if not ref:
                return page("onboarding.html", step="1", gw=gw, error="Wklej link do wydarzenia, np. https://cal.com/twoja-nazwa/spotkanie-gwaranckie.", info="")
            R.save_guarantor(g.db, g.me["id"], calcom=ref)
            n, err = R.refresh_calcom(g.db, g.me["id"], when=now())
            if err:
                R.save_guarantor(g.db, g.me["id"], calcom="")
                return page("onboarding.html", step="1", gw=R.guarantor(g.db, g.me["id"]),
                            error=f"Nie udało się odczytać wydarzenia z cal.com ({err}). Sprawdź, czy link otwiera Twoją stronę rezerwacji.", info="")
            return redirect(url_for("onboarding", k="2", n=n))
        if request.method == "POST" and step == "1":
            raw = [u for u in request.form.get("kalendarze", "").splitlines() if u.strip()]
            hint = next((R.calendar_link_problem(u) for u in raw if R.calendar_link_problem(u)), "")
            urls = [u for u in (R.clean_calendar_url(u) for u in raw) if u][:4]
            if hint or not urls:
                return page("onboarding.html", step="1", gw=gw, info="",
                            error=hint or "Wklej link zaczynający się od https:// albo webcal:// (Google: „Tajny adres w formacie iCal”, Apple: link kalendarza publicznego).")
            R.save_guarantor(g.db, g.me["id"], kalendarze=urls, calcom="")
            n, err = R.refresh_busy(g.db, g.me["id"], when=now())
            if err and not n:
                return page("onboarding.html", step="1", gw=R.guarantor(g.db, g.me["id"]),
                            error=f"Nie udało się odczytać kalendarza: {err}. Sprawdź, czy to „Tajny adres w formacie iCal” (Google) "
                                  "albo link kalendarza publicznego (Apple).", info="")
            return redirect(url_for("onboarding", k="2", n=n))
        if request.method == "POST" and step == "2":
            avail = []
            with contextlib.suppress(Exception):
                avail = [[int(d), int(a), int(b)] for d, a, b in json.loads(request.form.get("dostepnosc", "[]"))
                         if 0 <= int(d) <= 6 and 0 <= int(a) < int(b) <= 24 * 60]
            mx = R.max_limit(g.me)
            lim = max(1, min(mx, int(request.form.get("limit", 1) or 1)))
            if gw.get("calcom"):                                # dostępność ustawia się w cal.com
                avail = gw.get("dostepnosc") or []
            elif not avail:
                return page("onboarding.html", step="2", gw=gw, error="Zaznacz przynajmniej jedną godzinę.", info="", mx=mx, lim=lim)
            first = not gw.get("gotowe")
            R.save_guarantor(g.db, g.me["id"], dostepnosc=avail, limit_tyg=lim, gotowe=1)
            if first:
                PB.notify_owner(ctx, f"🧭 Gwaranci: {g.me['imie_nazwisko']} jest gotowy/gotowa — {lim} spotk. w tygodniu, "
                                + (f"cal.com: {gw['calcom']}." if gw.get("calcom") else f"{sum(b - a for _, a, b in avail) // 60} h dostępności."), "gotowy")
            return redirect(url_for("onboarding", k="3"))
        if step == "2":
            info = request.args.get("n", "")
            mx = R.max_limit(g.me)
            return page("onboarding.html", step="2", gw=gw, error="", info=info, mx=mx,
                        lim=gw.get("limit_tyg") or (min(4, mx) if R.is_manager(g.me["stanowisko"]) else mx))
        return page("onboarding.html", step=step if step in ("1", "3") else "1", gw=gw, error="", info="")

    @app.route("/gwarant")
    def gwarant():
        if not R.can_guarantee(g.me):
            return redirect(url_for("rezerwuj"))
        gw = R.guarantor(g.db, g.me["id"])
        if not gw or not gw["gotowe"]:
            return redirect(url_for("onboarding"))
        rows = [dict(r) for r in g.db.execute("SELECT * FROM rezerwacje WHERE gwarant=? ORDER BY start", (g.me["id"],))]
        t = now()
        tab = request.args.get("tab", "czeka")
        pending = [b for b in rows if b["status"] == "czeka"]
        upcoming = [b for b in rows if b["status"] == "potwierdzone" and R.parse(b["start"]) >= t]
        past = [b for b in rows if b["status"] == "potwierdzone" and R.parse(b["start"]) < t][::-1]
        n, mins = R.week_load(g.db, g.me["id"], t)
        ppl = R.people(g.db)
        zespol = R.downline(ppl, g.me["id"])
        inni = sorted((p for p in ppl.values() if p["id"] != g.me["id"]), key=lambda p: p["imie_nazwisko"])
        try:
            tydzien = max(0, min(5, int(request.args.get("tydzien", 1))))
        except ValueError:
            tydzien = 1
        grafik = R.schedule(g.db, g.me["id"], tydzien, t, ppl)
        return page("gwarant.html", gw=gw, tab=tab, pending=pending, upcoming=upcoming, past=past, n=n, mins=mins, mx=R.max_limit(g.me),
                    zespol=zespol, inni=inni, extra_max=R.EXTRA_MAX, err=request.args.get("blad", ""), grafik=grafik, tydzien=tydzien,
                    iso=R.iso)

    @app.route("/gwarant/wylacz", methods=["POST"])
    def wylacz():
        """2.45.12: gwarant wyłącza (albo przywraca) okno albo cały dzień w swoim grafiku na kolejne tygodnie."""
        tydzien = request.form.get("tydzien", "1")
        try:
            od, do = R.parse(request.form["od"]), R.parse(request.form["do"])
        except (KeyError, ValueError):
            return redirect(url_for("gwarant", tydzien=tydzien, blad="Nie rozpoznałem terminu."))
        if R.guarantor(g.db, g.me["id"]) and od < do and do > now() and (do - od) <= dt.timedelta(days=1):
            R.toggle_block(g.db, g.me["id"], od, do, now())
        return redirect(url_for("gwarant", tydzien=tydzien) + "#grafik")

    @app.route("/gwarant/dodatkowa", methods=["POST"])
    def dodatkowa():
        """2.45.11: gwarant dokłada godziny i/lub spotkania w tygodniu tylko dla swojej struktury albo jednej osoby."""
        gw = R.guarantor(g.db, g.me["id"])
        if not gw or not R.can_guarantee(g.me):
            return redirect(url_for("rezerwuj"))
        ppl = R.people(g.db)
        f = request.form
        dla = f.get("dla", "")
        if dla == "struktura":
            if not R.downline(ppl, g.me["id"]):
                return redirect(url_for("gwarant", blad="W strukturze nie masz jeszcze nikogo — wybierz konkretną osobę."))
        elif dla not in ppl or dla == g.me["id"]:
            return redirect(url_for("gwarant", blad="Wybierz, dla kogo jest ta dostępność."))
        try:
            limit = max(0, min(R.EXTRA_MAX, int(f.get("limit", 0) or 0)))
            dzien = int(f.get("dzien", -1))
            od = dzien >= 0 and f.get("od") and sum(int(x) * m for x, m in zip(f["od"].split(":"), (60, 1)))
            do = dzien >= 0 and f.get("do") and sum(int(x) * m for x, m in zip(f["do"].split(":"), (60, 1)))
        except ValueError:
            return redirect(url_for("gwarant", blad="Sprawdź dzień i godziny."))
        if gw.get("calcom"):
            dzien, od, do = -1, 0, 0                          # godziny gwaranta z cal.com ustawia cal.com — tu tylko limit
        if dzien >= 0 and not (0 <= dzien <= 6 and od is not False and do and 0 <= od < do <= 24 * 60):
            return redirect(url_for("gwarant", blad="Podaj godziny „od” i „do” (np. 18:00–20:00)."))
        if dzien < 0 and not limit:
            return redirect(url_for("gwarant", blad="Dodaj godziny albo dodatkowe spotkania w tygodniu (albo jedno i drugie)."))
        wpis = {"id": secrets.token_hex(4), "dla": dla, "dzien": dzien, "od": int(od or 0), "do": int(do or 0), "limit": limit}
        R.save_guarantor(g.db, g.me["id"], dodatkowa=(gw.get("dodatkowa") or []) + [wpis])
        return redirect(url_for("gwarant"))

    @app.route("/gwarant/dodatkowa/usun", methods=["POST"])
    def dodatkowa_usun():
        gw = R.guarantor(g.db, g.me["id"])
        if gw:
            R.save_guarantor(g.db, g.me["id"], dodatkowa=[e for e in gw.get("dodatkowa") or [] if e.get("id") != request.form.get("id")])
        return redirect(url_for("gwarant"))

    @app.route("/gwarant/wstrzymaj", methods=["POST"])
    def wstrzymaj():
        gw = R.guarantor(g.db, g.me["id"])
        if gw:
            R.save_guarantor(g.db, g.me["id"], wstrzymany=0 if gw["wstrzymany"] else 1)
        return redirect(url_for("gwarant"))

    @app.route("/decyzja/<tok>/<odp>", methods=["GET", "POST"])
    def decyzja(tok, odp):
        b = R.booking_by_token(g.db, tok)
        if not b or odp not in ("tak", "nie"):
            return msg("Ten link nie działa", "Nie znalazłem tej prośby.", code=404)
        if request.method == "GET":                            # skanery poczty klikają w linki — decyzja dopiero po przycisku
            return page("decyzja.html", b=b, odp=odp, tok=tok)
        if b["status"] != "czeka":
            return msg("Już zapisane", f"Ta prośba ma status: {R.STATUS.get(b['status'], b['status'])}.")
        b = PB.decide(ctx, g.db, b, odp == "tak")
        return msg("Dziękujemy!" if odp == "tak" else "Zapisane",
                   "Spotkanie potwierdzone — adept dostał wiadomość, a wpis trafił do kalendarzy." if odp == "tak"
                   else "Adept dostał prośbę o wybranie innego terminu.")

    # ------------------------------------------------------------ rezerwacja (adept)
    @app.route("/rezerwuj")
    def rezerwuj():
        typ = request.args.get("typ", "analiza")
        typ = typ if typ in R.TYPES else "analiza"
        st, t = ctx.settings(), now()
        avail = R.days_with_slots(g.db, st, g.me["id"], typ, t)
        keys = sorted(avail)
        sel = request.args.get("d", "")
        sel = dt.date.fromisoformat(sel) if sel else (keys[0] if keys else None)
        if sel and sel not in avail:
            sel = keys[0] if keys else None
        mo = int(request.args.get("m", 0) or 0)
        first = dt.date(t.year, t.month, 1)
        y, m = divmod(first.month - 1 + mo, 12)
        month = dt.date(first.year + y, m + 1, 1)
        nxt = dt.date(month.year + (month.month == 12), month.month % 12 + 1, 1)
        last_day = t.date() + dt.timedelta(days=int(st.get("okno_dni", 35)))
        max_mo = (last_day.year - first.year) * 12 + last_day.month - first.month
        day_slots = R.slots(g.db, st, g.me["id"], typ, sel, t) if sel else []
        ppl = R.people(g.db)
        unlocked, boss = R.pool_status(g.db, st, g.me["id"])
        mine = [dict(r) for r in g.db.execute("SELECT * FROM rezerwacje WHERE adept=? AND status IN ('czeka','potwierdzone') ORDER BY start", (g.me["id"],))]
        return page("rezerwuj.html", typ=typ, avail=avail, sel=sel, month=month, ndays=(nxt - month).days, mo=mo, max_mo=max_mo, day_slots=day_slots,
                    loc=request.args.get("loc", "online"), gdzie=request.args.get("gdzie", ""), boss=boss, today=t.date(),
                    mine=mine, ready=len(R.ready_guarantors(g.db)), locked=not unlocked)

    @app.route("/rezerwuj/popros", methods=["POST"])
    def popros():
        unlocked, boss = R.pool_status(g.db, ctx.settings(), g.me["id"])
        if unlocked or not boss:
            return redirect(url_for("rezerwuj"))
        text = PB.ask_manager(ctx, g.db, g.me, boss, when=now())
        return msg("Prośba do menedżera", text, ("Wróć do kalendarza", url_for("rezerwuj")))

    @app.route("/rezerwuj/potwierdz", methods=["GET", "POST"])
    def potwierdz():
        typ = request.values.get("typ", "")
        if typ not in R.TYPES:
            abort(400)
        start = R.parse(request.values.get("start", ""))
        loc = "miejsce" if request.values.get("loc") == "miejsce" else "online"
        gdzie = request.values.get("gdzie", "").strip()
        st = ctx.settings()
        unlocked, boss = R.pool_status(g.db, st, g.me["id"])
        if not unlocked:
            return msg("Rezerwacja jeszcze zablokowana",
                       f"{boss['imie_nazwisko']} — Twój bezpośredni menedżer — nie udostępnił(a) jeszcze swoich spotkań gwaranckich. "
                       "Poproś go/ją o to, a od razu otrzymasz dostęp do całej puli terminów.", ("Wróć do kalendarza", url_for("rezerwuj")))
        if loc == "miejsce" and not gdzie:
            return redirect(url_for("rezerwuj", typ=typ, d=start.date().isoformat(), loc=loc, brak="1"))
        cand = R.Snapshot(g.db, st).candidates(g.me["id"], start, R.TYPES[typ][1])
        if request.method == "GET":
            if not cand:
                return msg("Termin zajęty", "Ten termin przed chwilą przestał być wolny. Wybierz inny.", ("Wróć", url_for("rezerwuj", typ=typ)))
            return page("potwierdz.html", typ=typ, start=start, loc=loc, gdzie=gdzie, g_=R.person(g.db, cand[0]["gwarant"]),
                        przez_calcom=bool((R.guarantor(g.db, cand[0]["gwarant"]) or {}).get("calcom")))
        pid = cand[0]["gwarant"] if cand else ""
        with contextlib.suppress(Exception):                    # świeży odczyt kalendarza przydzielonego gwaranta tuż przed rezerwacją
            if pid:
                R.refresh_busy(g.db, pid, when=now())
        try:
            b = R.book(g.db, st, g.me["id"], typ, start, loc, gdzie, request.form.get("notatka", ""), when=now())
        except ValueError as e:
            return msg("Termin zajęty", str(e), ("Wybierz inny", url_for("rezerwuj", typ=typ)))
        errors = PB.after_booking(ctx, g.db, b)
        gp = R.person(g.db, b["gwarant"])
        return msg("Prośba wysłana 🎉", f"Twój gwarant: {gp['imie_nazwisko']}. Gdy zaakceptuje (najpóźniej w ciągu 24 h), dostaniesz maila "
                   + ("z potwierdzeniem z cal.com." if b.get("calcom_uid") else "z zaproszeniem do kalendarza.") + (" (Mail do gwaranta wyjdzie za kilka minut — Gmail chwilowo nie odpowiadał.)" if errors and all("kolejce" in e for e in errors)
                      else " (Uwaga: mail nie wyszedł — Sebastian dał znać Andrzejowi.)" if errors else ""),
                   ("Moje spotkania", url_for("moje")))

    # ------------------------------------------------------------ awaryjne umówienie (2.45.14)
    @app.route("/rezerwuj/awaryjne", methods=["GET", "POST"])
    def awaryjne():
        st, t = ctx.settings(), now()
        unlocked, boss = R.pool_status(g.db, st, g.me["id"])
        lead = int(st.get("awaryjne_wyprzedzenie_h", 2))
        last = t.date() + dt.timedelta(days=int(st.get("okno_dni", 35)))
        otwarte = [dict(r) for r in g.db.execute("SELECT * FROM awaryjne WHERE adept=? AND status='otwarta' AND start>? ORDER BY start",
                                                 (g.me["id"], R.iso(t)))]
        f = request.form
        form = {"typ": f.get("typ", request.args.get("typ", "analiza")), "data": f.get("data", ""), "godz": f.get("godz", ""),
                "loc": f.get("loc", "online"), "gdzie": f.get("gdzie", ""), "notatka": f.get("notatka", "")}
        err = ""
        if request.method == "POST":
            if not unlocked:
                err = f"Rezerwacja czeka na Twojego menedżera ({boss['imie_nazwisko']}) — najpierw poproś go o udostępnienie spotkań."
            elif otwarte:
                err = "Masz już otwartą prośbę awaryjną — poczekaj na odpowiedź gwarantów."
            elif form["typ"] not in R.TYPES:
                err = "Wybierz typ spotkania."
            elif form["loc"] == "miejsce" and not form["gdzie"].strip():
                err = "Wpisz, gdzie na miejscu proponujesz spotkanie."
            elif not form["notatka"].strip():
                err = "Napisz krótko, dlaczego to pilne — gwarant łatwiej znajdzie czas."
            else:
                try:
                    start = dt.datetime.combine(dt.date.fromisoformat(form["data"]), dt.time.fromisoformat(form["godz"]), R.TZ)
                except ValueError:
                    start = None
                if not start:
                    err = "Wybierz dzień i godzinę."
                elif start < t + dt.timedelta(hours=lead) or start.date() > last:
                    err = f"Wybierz termin najwcześniej za {lead} h i najpóźniej {last.day}.{last.month:02d}."
                else:
                    try:
                        e, sent = PB.emergency_request(ctx, g.db, g.me, form["typ"], start, form["loc"], form["gdzie"], form["notatka"], t)
                    except ValueError as ex:
                        err = str(ex)
                    else:
                        return msg("Prośba awaryjna wysłana 🆘",
                                   f"Napisałem do najlepiej dopasowanych gwarantów: {', '.join(sent)}. Po każdej odpowiedzi dostaniesz maila — "
                                   "kto może, a kto nie (za każde „Nie” pytam kolejną osobę). Pierwsze „Tak” = spotkanie potwierdzone "
                                   "i wpis do Twojego kalendarza.",
                                   ("Moje spotkania", url_for("moje")))
        return page("awaryjne.html", form=form, err=err, otwarte=otwarte, locked=not unlocked, boss=boss, lead=lead, last=last, today=t.date())

    @app.route("/awaryjne/<tok>/<odp>", methods=["GET", "POST"])
    def awaryjne_odp(tok, odp):
        ln = R.emergency_link(g.db, tok)
        e = R.emergency(g.db, ln["prosba"]) if ln else None
        if not e or odp not in ("tak", "nie"):
            return msg("Ten link nie działa", "Nie znalazłem tej prośby.", code=404)
        if request.method == "GET":                            # skanery poczty klikają w linki — odpowiedź dopiero po przycisku
            return page("awaryjne_odp.html", e=e, b=R.emergency_as_booking(e, ln["gwarant"]), odp=odp, tok=tok)
        title, text = PB.emergency_answer(ctx, g.db, tok, odp == "tak", now())
        return msg(title, text)

    @app.route("/ics/<tok>.ics")
    def ics_plik(tok):
        """Plik do kalendarza (Apple, Outlook, telefon) — z linku w mailu gwaranta."""
        b = R.booking_by_token(g.db, tok)
        if not b:
            ln = R.emergency_link(g.db, tok)
            e = R.emergency(g.db, ln["prosba"]) if ln else None
            b = R.emergency_as_booking(e, ln["gwarant"]) if e else None
        if not b:
            abort(404)
        body = R._event_ics(ctx, g.db, b, method="PUBLISH")
        return app.response_class(body, mimetype="text/calendar",
                                  headers={"Content-Disposition": 'attachment; filename="spotkanie-gwaranckie.ics"'})

    @app.route("/moje")
    def moje():
        rows = [dict(r) for r in g.db.execute("SELECT * FROM rezerwacje WHERE adept=? ORDER BY start DESC LIMIT 60", (g.me["id"],))]
        return page("moje.html", rows=rows, t=now())

    @app.route("/moje/anuluj/<tok>", methods=["POST"])
    def anuluj(tok):
        b = R.booking_by_token(g.db, tok)
        if not b or b["adept"] != g.me["id"]:
            abort(404)
        PB.cancel_by_adept(ctx, g.db, b)
        return redirect(url_for("moje"))

    # ------------------------------------------------------------ administrator
    @app.route("/admin", methods=["GET", "POST"])
    def admin():
        if not g.me.get("admin"):
            abort(403)
        note = ""
        if request.method == "POST":
            act = request.form.get("akcja")
            try:
                if act == "stanowisko":
                    R.set_position(g.db, request.form["osoba"], request.form["stanowisko"])
                    note = "Zapisane."
                elif act == "dodaj":
                    p = R.add_person(g.db, request.form["imie_nazwisko"], request.form.get("stanowisko", "Trainee"),
                                     request.form.get("przelozony", ""), request.form.get("email", ""))
                    g.db.execute("UPDATE prosby SET status='dodana' WHERE imie_nazwisko=?", (p["imie_nazwisko"],))
                    g.db.commit()
                    note = f"Dodano: {p['imie_nazwisko']}."
                    if R.EMAIL_OK.match(p.get("email") or ""):
                        err = PB.send_account_link(ctx, g.db, p, p["email"], now())
                        note += f" Mail nie wyszedł: {err}" if err else " Link „Ustaw konto” wysłany."
                elif act == "przypisz":                             # 2.28: prośba → osoba ze struktury, mail i link „Ustaw konto”
                    a = g.db.execute("SELECT * FROM prosby WHERE id=?", (request.form["id"],)).fetchone()
                    p = R.person(g.db, request.form.get("osoba", ""))
                    if not a or not p:
                        raise ValueError("Nie znalazłem prośby albo osoby.")
                    g.db.execute("UPDATE osoby SET email=? WHERE id=?", (R.norm_mail(a["email"]), p["id"]))
                    g.db.execute("UPDATE prosby SET status='przypisana' WHERE id=?", (a["id"],))
                    g.db.commit()
                    err = PB.send_account_link(ctx, g.db, R.person(g.db, p["id"]), R.norm_mail(a["email"]), now())
                    note = f"Przypisano: {a['email']} → {p['imie_nazwisko']}. " + (f"Mail nie wyszedł: {err}" if err else "Link „Ustaw konto” wysłany.")
                elif act == "kalkulator":                           # 2.45.17: dostęp asystenta do Kalkulatora ubezpieczeń
                    on = request.form.get("wl") == "1"
                    R.set_permission(g.db, request.form["osoba"], "kalkulator", on)
                    p = R.person(g.db, request.form["osoba"])
                    note = f"{p['imie_nazwisko']}: Kalkulator ubezpieczeń {'włączony' if on else 'wyłączony'}."
                elif act == "plany":                                # 2.52: dostęp adepta do Planów finansowych
                    on = request.form.get("wl") == "1"
                    R.set_permission(g.db, request.form["osoba"], "plany", on)
                    p = R.person(g.db, request.form["osoba"])
                    note = f"{p['imie_nazwisko']}: Plany finansowe {'włączone' if on else 'wyłączone'}."
                elif act in ("nie_dla", "nie_dla_usun"):              # 2.45.20: kto nie może zapisywać się do kogo
                    gid, aid = request.form.get("gwarant", ""), request.form.get("adept", "")
                    gp, ap = R.person(g.db, gid), R.person(g.db, aid)
                    if not gp or not ap:
                        raise ValueError("Wybierz gwaranta i osobę.")
                    if gid == aid:
                        raise ValueError("To ta sama osoba.")
                    on = act == "nie_dla"
                    R.set_exclusion(g.db, gid, aid, on)
                    note = (f"{ap['imie_nazwisko']} nie może już zapisywać się do: {gp['imie_nazwisko']} (zwykłe i awaryjne prośby)." if on
                            else f"{ap['imie_nazwisko']} znów może zapisywać się do: {gp['imie_nazwisko']}.")
                elif act == "prosba_ok":
                    g.db.execute("UPDATE prosby SET status='zalatwiona' WHERE id=?", (request.form["id"],))
                    g.db.commit()
            except Exception as e:
                note = str(e)
        ppl = R.people(g.db)
        gws = {r["osoba"]: R.guarantor(g.db, r["osoba"]) for r in g.db.execute("SELECT osoba FROM gwaranci")}
        rows = [dict(r) for r in g.db.execute("SELECT * FROM rezerwacje ORDER BY start DESC LIMIT 80")]
        asks = [dict(r) for r in g.db.execute("SELECT * FROM prosby WHERE status='nowa' ORDER BY id DESC")]
        base = PB.base_url(ctx, g.db) or request.host_url.rstrip("/")
        t = now()
        load = {pid: R.week_load(g.db, pid, t) for pid in gws}
        for a in asks:
            a["znana"] = R.find_person(g.db, a["imie_nazwisko"])
        blocks = [(ppl[a], ppl[b]) for a, b in R.exclusions(g.db) if a in ppl and b in ppl]     # (gwarant, adept)
        guarantors = sorted((ppl[p] for p in gws if p in ppl and R.can_guarantee(ppl[p])), key=lambda p: p["imie_nazwisko"])
        return page("admin.html", gws=gws, rows=rows, asks=asks, base=base, note=note, load=load, wspolny=f"{base}/witaj",
                    blocks=blocks, guarantors=guarantors,
                    order=sorted(ppl.values(), key=lambda p: (R.structure_of(ppl, p["id"]) or "", p["imie_nazwisko"])))

    @app.errorhandler(404)
    def e404(_):
        return msg("Nie ma takiej strony", "Wróć na stronę główną.", ("Strona główna", "/"), 404)

    return app


def worker(ctx, stop):
    """Co minutę: zajętość z kalendarzy, odpowiedzi z Gmaila, przypomnienia."""
    while not stop.is_set():
        try:
            with contextlib.closing(R.db(ctx)) as c:
                PB.periodic(ctx, c, kalk=kalkulator(), plany=plany_mod())
        except Exception as e:
            ctx.log.warning(f"Gwaranci (praca w tle): {type(e).__name__}: {e}")
        stop.wait(60)


def serve(ctx):
    from werkzeug.serving import make_server
    port = int(ctx.settings().get("port", 8791))
    ip = ""
    for _ in range(8):
        ip = tailscale_ip()
        if ip:
            break
        time.sleep(10)
    app = make_app(ctx)
    binds = ["127.0.0.1"] + ([ip] if ip else [])
    stop = threading.Event()
    threading.Thread(target=worker, args=(ctx, stop), daemon=True, name="gwaranci-praca").start()
    servers = [make_server(b, port, app, threaded=True) for b in binds]
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print(f"Panel Gwaranci: http://127.0.0.1:{port}" + (f" oraz http://{ip}:{port} (Tailscale)" if ip else ""), flush=True)
    try:
        servers[0].serve_forever()
    finally:
        stop.set()
