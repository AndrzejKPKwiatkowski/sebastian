"""Przeglądarka dla kalkulacji: profil i logowanie z dodatku Porównania (te same sesje i hasła w Pęku kluczy).

Sebastian otwiera stronę kalkulatora; gdy portal chce logowania — loguje się sam (hasło z Pęku kluczy, kod z maila albo
z WhatsAppa), a jeśli hasła nie ma albo się nie da — czeka, aż zalogujesz się w otwartym oknie (pisze o tym na WhatsAppie).
Potem wstrzykuje skrypt kalkulatora (skrypty/*.js) i woła jego funkcje. Nic nie klika — tylko liczy i pobiera PDF-y.
"""
import base64, contextlib, importlib, re, sys, time
from pathlib import Path

SKRYPTY = Path(__file__).parent / "skrypty"
WARTA_API = re.compile(r"/life/api/rest/polon/page/(\d+)/(\d+)[^?]*\?(?:[^#]*&)?aid=(\d+)")


class PortalError(RuntimeError):
    pass


def porownania():
    """(moduł portale, ctx Porównań) — logowanie i profile przeglądarki są wspólne z dodatkiem Porównania."""
    with contextlib.suppress(Exception):
        import dodatki_host
        info = dodatki_host.discover().get("porownania")
        if info:
            mod, pctx = dodatki_host.load(info)
            return importlib.import_module(mod.__name__ + ".portale"), pctx, mod
    from dodatki.porownania import portale  # testy
    return portale, None, None


def script(pid):
    return (SKRYPTY / "wspolne.js").read_text(encoding="utf-8") + "\n" + (SKRYPTY / f"{pid}.js").read_text(encoding="utf-8")


def ensure_playwright(log=print):
    try:
        import playwright.sync_api  # noqa: F401
        return
    except ImportError:
        pass
    import subprocess, sys
    log("Doinstalowuję Playwright (sterowanie przeglądarką)…")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "playwright>=1.45,<2"], capture_output=True, text=True)
    if r.returncode:
        raise PortalError("Nie udało się zainstalować Playwright: " + (r.stderr or "")[-300:])
    importlib.invalidate_caches()


class Driver:
    """Jedna sesja Playwright; po jednym oknie (profilu) na portal."""

    def __init__(self, ctx, urls, visible=True, log=print, wait_login=600):
        self.ctx, self.urls, self.visible, self.log, self.wait_login = ctx, urls, visible, log, wait_login
        self.PT, self.pctx, self.pmod = porownania()
        self._pw = self._cm = None
        self.contexts, self.pages, self.pid = {}, {}, None
        self.captured = {}

    # ------------------------------------------------------------ cykl życia
    def __enter__(self):
        ensure_playwright(self.log)
        from playwright.sync_api import sync_playwright
        self._cm = sync_playwright()
        self._pw = self._cm.__enter__()
        return self

    def __exit__(self, *exc):
        for b in self.contexts.values():
            with contextlib.suppress(Exception):
                b.close()
        with contextlib.suppress(Exception):
            self._cm.__exit__(*exc)

    def _profile_root(self):
        if self.pctx:
            return self.pctx.folder() / "przegladarka"
        return self.ctx.folder() / "przegladarka"

    def _browser(self, pid):
        if pid in self.contexts:
            return self.contexts[pid]
        prof = self._profile_root() / pid
        prof.mkdir(parents=True, exist_ok=True)
        opts = dict(user_data_dir=str(prof), headless=not self.visible, locale="pl-PL", timezone_id="Europe/Warsaw",
                    viewport={"width": 1440, "height": 950}, accept_downloads=True, bypass_csp=True)
        try:
            b = self._pw.chromium.launch_persistent_context(channel="chrome", **opts)
        except Exception:
            b = self._pw.chromium.launch_persistent_context(**opts)
        self.contexts[pid] = b
        return b

    # ------------------------------------------------------------ logowanie
    def _portal_row(self, pid):
        if not self.pmod:
            return None
        with contextlib.suppress(Exception), contextlib.closing(self.pmod.con(self.pctx)) as c:
            return self.PT.get(c, pid)
        return None

    def _login(self, pid, page, url):
        PT = self.PT
        if PT.logged_in(page) and not PT.LOGIN_URL.search(page.url):
            return
        row = self._portal_row(pid)
        if row and PT.has_creds(pid):
            self.log(f"{pid}: loguję się (hasło z Pęku kluczy)")
            portal = dict(row, url=url)
            with contextlib.closing(self.pmod.con(self.pctx)) as c:
                def code(p, since):
                    if p["kod"] == "mail":
                        return PT.code_from_mail(p["nadawca"] or p["id"], since)
                    if p["kod"] == "sms":
                        return PT.ask_code_whatsapp(self.pctx, c, p)
                    raise PT.LoginError("portal prosi o kod")
                try:
                    PT.login(page, portal, PT.creds(pid), code, lambda m: self.log(f"{pid}: {m}"), ratownik=self.ratownik())
                    PT.remember_result(c, pid, "ok", f"Zalogowany (kalkulacje) {page.url[:100]}")
                    return
                except Exception as e:
                    self.log(f"{pid}: automat nie zalogował ({str(e)[:160]})")
        if not self.visible:
            raise PortalError(f"{pid}: potrzebne logowanie, a okno przeglądarki jest ukryte. Ustaw „okno_przegladarki” na tak albo zapisz hasło: "
                              f"python sebastian.py dodatek porownania portal-haslo {pid}")
        self.log(f"{pid}: czekam, aż zalogujesz się w otwartym oknie (do {self.wait_login // 60} min)")
        with contextlib.suppress(Exception):
            self.ctx.send_text(f"🔐 Kalkulacje: zaloguj się proszę w oknie „{pid}” na Macu — potem liczę dalej sam.", "kalkulacje")
        end = time.time() + self.wait_login
        while time.time() < end:
            page.wait_for_timeout(3000)
            with contextlib.suppress(Exception):
                if PT.logged_in(page) and not PT.LOGIN_URL.search(page.url):
                    return
        raise PortalError(f"{pid}: nie doczekałem się logowania.")

    # ------------------------------------------------------------ strona kalkulatora
    def open(self, pid):
        """Otwiera stronę kalkulatora portalu (zalogowaną) i wstrzykuje skrypt."""
        url = self.urls[pid]
        if not url:
            raise PortalError(f"{pid}: brak adresu strony kalkulatora — uzupełnij w Kalkulacje → Ustawienia portali.")
        b = self._browser(pid)
        page = b.pages[0] if b.pages else b.new_page()
        self.pages[pid], self.pid = page, pid
        if pid == "warta":
            page.on("request", lambda r: self._capture(r.url))
        page.goto(url, wait_until="domcontentloaded", timeout=90000)
        self._settle(page)
        if pid == "vienna" and not self._on_salsa(page):
            page = self._vienna_salsa(b, page, url)
        else:
            self._login(pid, page, url)
        if pid == "warta" and "%3F" in (page.url or "").split("#", 1)[-1].upper():   # 2.47.0: CAS zwraca „…/VIEW%3Faid=…” → stan HTTP 500
            self.log("warta: adres po logowaniu z „%3F” — wchodzę ponownie na czysty adres kalkulacji")
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            self._settle(page)
        if not self._at(page, url, strict=(pid == "warta")):   # 2.45.6: po logowaniu Warta ląduje na /life/ (start) — adres z „#…” też się liczy
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            self._settle(page)
        self.inject(pid)
        return page

    @staticmethod
    def _at(page, url, strict=True):
        """Czy strona jest pod adresem kalkulatora — razem z częścią po „#” (Warta to aplikacja z trasami po #)."""
        cur, want = (page.url or "").rstrip("/"), url.rstrip("/")
        if "#" in want:
            return cur.split("#")[0].rstrip("/") == want.split("#")[0].rstrip("/") and cur.split("#", 1)[-1].startswith(want.split("#", 1)[1]) \
                if "#" in cur else False
        return want in cur if strict else want.split("?")[0] in cur

    def _on_salsa(self, page):
        """W Salsie = adres Salsy, bez pola hasła i bez przycisków „Zaloguj” (ekran wyboru logowania ma zwykły adres Salsy)."""
        with contextlib.suppress(Exception):
            if "salsa" not in page.url or self.PT.LOGIN_URL.search(page.url) or self.PT._visible(page.locator('input[type="password"]')):
                return False
            return not [b for b in self.PT._visible(page.locator('button, a, input[type="submit"], [role="button"]'), 40)
                        if re.search(r"^\s*(zaloguj|log ?in|sign ?in)", self.PT._label(b) or "", re.I)]
        return False

    def _vienna_salsa(self, b, page, salsa_url):
        """Vienna: Salsa nie ma własnego logowania — loguje się na pulpit vLife i klika kafelek „Salsa” (jak człowiek)."""
        row = self._portal_row("vienna") or {}
        vlife = row.get("url") or "https://vlife.viennalife.pl/"
        if "vlife" not in page.url:
            page.goto(vlife, wait_until="domcontentloaded", timeout=90000)
            self._settle(page)
        self._login("vienna", page, vlife)
        self.log("vienna: pulpit vLife — przechodzę do Salsy")
        tile = page.get_by_text(re.compile(r"^\s*Salsa\s*$", re.I)).first
        try:
            with b.expect_page(timeout=15000) as new:
                tile.click()
            page = new.value
        except Exception:
            if "salsa" not in page.url:            # kafelek otworzył Salsę w tej samej karcie albo nie zadziałał
                with contextlib.suppress(Exception):
                    tile.click()
        self._settle(page, 4000)
        if not self._on_salsa(page):
            self._salsa_login(page)
        if "salsa" in page.url and salsa_url.split("#")[0] not in page.url:
            page.goto(salsa_url, wait_until="domcontentloaded", timeout=90000)
            self._settle(page)
        if not self._on_salsa(page):
            raise PortalError("vienna: zalogowany w vLife, ale nie udało się przejść do Salsy — kliknij kafelek „Salsa” ręcznie i wyślij mi zrzut.")
        self.pages["vienna"] = page
        return page

    def ratownik(self):
        """Ratownik z Porównań (podręcznik i model lokalny wspólne); bez Porównań — tylko podręcznik w folderze Kalkulacji."""
        if getattr(self, "_rt", None) is None:
            RT = importlib.import_module(self.PT.__name__.rsplit(".", 1)[0] + ".ratownik")
            self._rt = RT.make(self.pctx, self.log) if self.pctx is not None else RT.Ratownik(self.ctx.folder() / "ratownik", log=self.log)
        return self._rt

    def _creds(self, pid):
        return self.PT.creds(pid) if self.PT.has_creds(pid) else None

    def _salsa_login(self, page):
        """Ekran logowania po kafelku „Salsa”: drugi (dolny, różowy) przycisk = logowanie standardowe, potem — jeśli trzeba —
        login i hasło Vienny. Czasem Salsa otwiera się od razu; wtedy nic nie robi."""
        PT = self.PT
        for _ in range(4):
            if self._on_salsa(page):
                return
            pw = PT._visible(page.locator('input[type="password"]'))
            if pw:
                cr = self._creds("vienna")
                if not cr:
                    break
                users = PT._user_fields(page)
                if users:
                    users[0].fill(cr[0])
                pw[0].fill(cr[1])
                self.log("vienna: Salsa — wpisane login i hasło")
                PT._submit(page, pw[0])
                continue
            btns = [b for b in PT._visible(page.locator('button, a, input[type="submit"], [role="button"]'), 40)
                    if re.search(r"zaloguj|login|log in|sign in|logowanie", PT._label(b) or "", re.I)]
            if not btns:
                break
            choice = btns[1] if len(btns) > 1 else btns[0]
            self.log(f"vienna: Salsa — klikam „{(PT._label(choice) or '')[:40]}”")
            PT.safe_click(choice)
            self._settle(page, 3000)
        if not self._on_salsa(page):
            cr = self._creds("vienna") or ("", "")
            self.ratownik().rescue(page, PT, "vienna-salsa", "wejść do kalkulatora Salsa (Vienna Life) zwykłym logowaniem",
                                   lambda: self._on_salsa(page), {"login": cr[0], "haslo": cr[1], "nazwa_urzadzenia": PT.DEVICE_NAME})
        if not self._on_salsa(page) and self.visible:
            self.log("vienna: czekam, aż zalogujesz się do Salsy w otwartym oknie")
            with contextlib.suppress(Exception):
                self.ctx.send_text("🔐 Kalkulacje: zaloguj się proszę do Salsy w oknie Vienny na Macu — potem liczę dalej sam.", "kalkulacje")
            end = time.time() + self.wait_login
            while time.time() < end and not self._on_salsa(page):
                page.wait_for_timeout(3000)

    def _capture(self, u):
        m = WARTA_API.search(u)
        if m:
            self.captured["warta"] = {"calc": m.group(1), "pageid": m.group(2), "aid": m.group(3)}

    @staticmethod
    def _settle(page, ms=2500):
        with contextlib.suppress(Exception):
            page.wait_for_load_state("networkidle", timeout=20000)
        page.wait_for_timeout(ms)

    def inject(self, pid=None):
        pid = pid or self.pid
        self.pages[pid].evaluate("() => {\n" + script(pid) + "\nreturn true;\n}")

    def reload(self, pid=None):
        pid = pid or self.pid
        page = self.pages[pid]
        page.reload(wait_until="domcontentloaded", timeout=90000)
        self._settle(page, 4000)
        url = (self.urls or {}).get(pid)
        if pid == "warta" and url and ("%3F" in (page.url or "").upper() or not self._at(page, url)):   # przeładowanie wyrzuciło na start — wracam do kalkulacji
            self.log(f"warta: po przeładowaniu strona {page.url[:80]} — wracam do kalkulacji")
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            self._settle(page, 4000)
        self.inject(pid)

    def setvar(self, name, value, pid=None):
        self.pages[pid or self.pid].evaluate("([n, v]) => { window[n] = v; }", [name, value])

    def call(self, fn, *args, pid=None, timeout=300000):
        page = self.pages[pid or self.pid]
        page.set_default_timeout(timeout)
        return page.evaluate(f"async (a) => await window.{fn}(...a)", list(args))

    def type_text(self, selector, text, wait_ms=3500, pid=None):
        """2.46.3: wpisanie jak człowiek — fokus w polu, wyczyszczenie, prawdziwe naciśnięcia klawiszy i Tab (Warta ignoruje
        wartości podstawiane skryptem). Zwraca, co stoi w polu po wyjściu z niego."""
        page = self.pages[self.pid if pid is None else pid]
        loc = page.locator(selector).first
        loc.scroll_into_view_if_needed(timeout=10000)
        loc.focus(timeout=10000)                       # 2.46.4: bez klikania myszą — okienko eAgenta nie zablokuje wpisywania
        loc.press("Meta+A" if sys.platform == "darwin" else "Control+A")
        loc.press("Backspace")
        loc.press_sequentially(str(text), delay=60)
        loc.press("Tab")
        page.wait_for_timeout(wait_ms)
        with contextlib.suppress(Exception):
            return loc.input_value(timeout=3000)
        return ""

    def screenshot(self, path, pid=None):
        with contextlib.suppress(Exception):
            self.pages[pid or self.pid].screenshot(path=str(path))

    def close(self, pid):
        b = self.contexts.pop(pid, None)
        if b:
            with contextlib.suppress(Exception):
                b.close()


def pdf_bytes(res):
    """Wynik __pdf() → bajty PDF albo wyjątek z opisem."""
    if not isinstance(res, dict) or not res.get("ok") or not res.get("b64"):
        raise PortalError(f"PDF nie przyszedł (status {res.get('status') if isinstance(res, dict) else '?'}): "
                          f"{(res or {}).get('tekst', '')[:160] if isinstance(res, dict) else str(res)[:160]}")
    data = base64.b64decode(res["b64"])
    if not data.startswith(b"%PDF"):
        raise PortalError("Portal zwrócił coś innego niż PDF.")
    return data
