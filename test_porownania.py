"""2.37: Porównania ubezpieczeń — odczyt polisy, karty OWU, wyceny, warianty i konstelacje, propozycja PDF + ZIP, zakładka tylko u Andrzeja."""
import contextlib, datetime as dt, io, json, re, tempfile, time, unittest, zipfile
from pathlib import Path

from dodatki.porownania import ekstrakcja as E, rdzen as R, silnik as S
import dodatki.porownania as M

POLICY_TEXT = """POLISA nr WO/123456 Warta Ochrona. Ubezpieczony: Jan Kowalski, PESEL 85031512345, tel. 600 100 200, jan@example.com
Umowa podstawowa – śmierć ubezpieczonego 200 000 zł, składka 60 zł. Trwały uszczerbek na zdrowiu w wyniku NW 100 000 zł.
Poważne zachorowanie 50 000 zł. Pobyt w szpitalu 100 zł/dzień. Składka łączna 960 zł kwartalnie."""

OWU_TEXT = "OWU Unum Życie. § 5 Poważne zachorowanie — suma do 150 000 zł, karencja 90 dni. Wyłączenia: choroby zdiagnozowane przed umową. " * 3


class FakeCtx:
    def __init__(self, root, spouse=False):
        self.root, self.prompts, self.spouse = Path(root), [], spouse

    def folder(self):
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def settings(self):
        return {"doradca": "Andrzej Kwiatkowski", "max_firm": 3, "kara_za_firme_zl": 5}

    def ask(self, prompt, as_json=False, max_tokens=900, temperature=0.2):
        self.prompts.append(prompt)
        if "tekst polisy" in prompt:
            return {"towarzystwo": "Warta", "produkt": "Warta Ochrona", "skladka_miesieczna": 0, "czestotliwosc": "kwartalna",
                    "ryzyka": [{"ryzyko": "smierc", "nazwa": "Umowa podstawowa – śmierć", "suma": "200 000 zł", "skladka": "180"},
                               {"ryzyko": "uszczerbek", "nazwa": "Trwały uszczerbek NW", "suma": "100 000", "skladka": "120"},
                               {"ryzyko": "zachorowanie", "nazwa": "Poważne zachorowanie", "suma": "50000", "skladka": "450"},
                               {"ryzyko": "szpital", "nazwa": "Pobyt w szpitalu", "suma": "100 zł/dzień", "skladka": "210"},
                               ] + ([{"ryzyko": "inne", "nazwa": "Śmierć małżonka", "suma": "20 000", "osoba": "małżonek"}] if self.spouse else [])}
        if "Fragment OWU" in prompt:
            return {"ryzyka": [{"ryzyko": "zachorowanie", "nazwa": "Poważne zachorowanie", "suma_max": "150 000", "karencja_dni": 90,
                                "wylaczenia": ["choroby zdiagnozowane przed umową"]}], "wiek_max": 65, "ankieta_medyczna": "krótka ankieta"}
        if "wydruk kalkulacji" in prompt:
            return {"firma": "Unum", "produkt": "Unum Życie", "skladniki": [{"ryzyko": "smierc", "nazwa": "Umowa główna", "suma": 100000, "skladka": 30},
                                                                            {"ryzyko": "zachorowanie", "nazwa": "Poważne zachorowanie", "suma": 100000, "skladka": 80}]}
        return {}


WARTA = {"id": 1, "firma": "Warta", "produkt": "Warta Ochrona", "skladniki": [
    {"ryzyko": "smierc", "suma": 200000, "skladka": 60, "podstawowa": True}, {"ryzyko": "uszczerbek", "suma": 100000, "skladka": 40},
    {"ryzyko": "zachorowanie", "suma": 50000, "skladka": 90}, {"ryzyko": "szpital", "suma": 100, "skladka": 35}]}
UNUM = {"id": 2, "firma": "Unum", "produkt": "Unum Życie", "skladniki": [
    {"ryzyko": "smierc", "suma": 100000, "skladka": 30, "podstawowa": True}, {"ryzyko": "zachorowanie", "suma": 100000, "skladka": 80}]}
LEAD = {"id": 3, "firma": "Leadenhall", "produkt": "Leadenhall Life", "skladniki": [{"ryzyko": "smierc", "suma": 200000, "skladka": 35, "podstawowa": True}]}
CLIENT = {"ryzyka": {"smierc": 200000, "uszczerbek": 100000, "zachorowanie": 50000, "szpital": 100}, "skladka": 320}


class Basics(unittest.TestCase):
    def test_amounts_and_risk_names(self):
        self.assertEqual([R.parse_pln(x) for x in ("100 000,00 zł", "150 zł/dzień", "1.250,50", "200 tys. zł", "100.000", 75)],
                         [100000, 150, 1250.5, 200000, 100000, 75])
        names = ["Śmierć Ubezpieczonego w wyniku NW", "Pobyt w szpitalu w wyniku nieszczęśliwego wypadku", "Poważne zachorowanie",
                 "Trwały uszczerbek na zdrowiu", "Umowa podstawowa – życie", "Niezdolność do samodzielnej egzystencji", "Złamanie kości", "Nowotwór złośliwy"]
        self.assertEqual([R.risk_code(n) for n in names],
                         ["smierc_nw", "szpital_nw", "zachorowanie", "uszczerbek", "smierc", "inwalidztwo", "zlamania", "nowotwor"])
        self.assertEqual(R.money(1380), "1 380 zł")

    def test_policy_is_read_without_personal_data(self):
        ctx = FakeCtx(tempfile.mkdtemp(), spouse=True)
        data = E.policy(POLICY_TEXT, lambda p: ctx.ask(p, True), today=dt.date(2026, 11, 27))
        sent = ctx.prompts[0]
        for secret in ("85031512345", "600 100 200", "jan@example.com"):
            self.assertNotIn(secret, sent)
        self.assertEqual(data["wiek"], 41)
        self.assertEqual(data["ryzyka"], {"smierc": 200000, "uszczerbek": 100000, "zachorowanie": 50000, "szpital": 100, "malzonek": 20000})
        self.assertEqual(data["skladka"], 320)                               # 960 zł kwartalnie → 320 zł/mies.


class Engine(unittest.TestCase):
    def test_constellation_beats_single_insurer_and_useless_quotes_are_dropped(self):
        vs = S.variants(CLIENT, [WARTA, UNUM, LEAD])
        best = vs[0]
        self.assertEqual((best["rodzaj"], best["firmy"], best["skladka"], best["braki"]), ("konstelacja 2 firm", ["Unum", "Warta"], 205.0, []))
        self.assertTrue(best["szacunek"])                                   # zachorowanie Unum przeskalowane do 50 000
        zach = next(l for l in best["linie"] if l["ryzyko"] == "zachorowanie")
        self.assertEqual((zach["pokryte"], zach["z"][0]["firma"]), (50000, "Unum"))
        self.assertIn("jedna firma", [v["rodzaj"] for v in vs if not v["braki"]])
        self.assertFalse(any(set(v["firmy"]) == {"Leadenhall", "Warta"} for v in vs))   # Leadenhall nic tu nie wnosi
        self.assertIn("możemy pokazać klientowi kontrofertę", S.verdict(CLIENT, best))
        self.assertIn("1 380 zł rocznie mniej", S.verdict(CLIENT, best))

    def test_caps_from_owu_split_one_risk_between_insurers(self):
        a = {"id": 1, "firma": "A", "produkt": "A", "skladniki": [{"ryzyko": "smierc", "suma": 10000, "skladka": 10, "podstawowa": True},
                                                               {"ryzyko": "zachorowanie", "suma": 100000, "skladka": 50, "suma_max": 100000}]}
        b = {"id": 2, "firma": "B", "produkt": "B", "skladniki": [{"ryzyko": "smierc", "suma": 10000, "skladka": 12, "podstawowa": True},
                                                               {"ryzyko": "zachorowanie", "suma": 100000, "skladka": 90}]}
        v = S.variants({"ryzyka": {"zachorowanie": 150000}}, [a, b], max_firms=2)[0]
        line = v["linie"][0]
        self.assertEqual((v["braki"], line["pokryte"], sorted(p["firma"] for p in line["z"])), ([], 150000, ["A", "B"]))
        self.assertEqual(S.variants({"ryzyka": {"zachorowanie": 150000}}, [a, b], max_firms=1)[0]["braki"], [])   # B sam (bez limitu) też da radę
        self.assertIn("Brak wycen", S.verdict({}, None))

    def test_missing_risk_is_reported(self):
        v = S.variants({"ryzyka": {"smierc": 100000, "czasowa": 3000}, "skladka": 100}, [LEAD])[0]
        self.assertEqual(v["braki"], ["czasowa"])
        self.assertIn("brakuje czasowa niezdolność", S.verdict({}, v))


class Flow(unittest.TestCase):
    def setUp(self):
        self.ctx = FakeCtx(Path(tempfile.mkdtemp()) / "porownania")

    def test_whole_case_to_pdf_and_zip(self):
        cid = M.new_case(self.ctx, "Jan K.", text=POLICY_TEXT)
        with contextlib.closing(M.con(self.ctx)) as c:
            self.assertNotIn("85031512345", c.execute("SELECT tekst FROM sprawy").fetchone()[0])
        self.assertTrue(M.work_once(self.ctx))
        with contextlib.closing(M.con(self.ctx)) as c:
            row = c.execute("SELECT * FROM sprawy WHERE id=?", (cid,)).fetchone()
        data = json.loads(row["dane"])
        self.assertEqual((row["status"], data["skladka"], data["ryzyka"]["smierc"]), ("do_sprawdzenia", 320, 200000))
        owu = self.ctx.folder() / "owu_unum.txt"
        owu.write_text(OWU_TEXT, encoding="utf-8")
        M.add_product(self.ctx, "Unum", "Unum Życie", owu, "owu_unum.txt")
        M.work_once(self.ctx)
        with contextlib.closing(M.con(self.ctx)) as c:
            card = M.card_for(c, "unum")
            self.assertEqual(json.loads(card["karta"])["ryzyka"]["zachorowanie"]["karencja_dni"], 90)
        sheet = E.calculator_sheet(data, json.loads(card["karta"]), "Unum", "Unum Życie")
        self.assertIn("Poważne zachorowanie: 50 000 zł", sheet)
        self.assertIn("Tego produkt nie ma", sheet)
        M.add_quote(self.ctx, cid, firma="Warta", produkt="Warta Ochrona", skladniki=WARTA["skladniki"])
        q = self.ctx.folder() / "wycena_unum.txt"
        q.write_text("Kalkulacja Unum Życie: umowa główna 100 000 zł 30 zł; poważne zachorowanie 100 000 zł 80 zł", encoding="utf-8")
        qid = M.add_quote(self.ctx, cid, q, "wycena_unum.txt")
        M.work_once(self.ctx)
        res = M.compute(self.ctx, cid)
        self.assertEqual(res["warianty"][0]["skladka"], 205.0)
        self.assertIn("kontrofertę", res["werdykt"])
        pdf, zp = M.proposal(self.ctx, cid)
        self.assertTrue(pdf.read_bytes().startswith(b"%PDF"))
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
        self.assertIn(pdf.name, names)
        self.assertTrue(any(n.startswith("zalaczniki/owu_unum") for n in names), names)
        self.assertTrue(any(n.startswith("zalaczniki/wycena_unum") for n in names), names)
        import fitz
        with fitz.open(pdf) as d:
            text = "".join(p.get_text() for p in d)
        for want in ("Porównanie Twojej ochrony", "Jan K.", "Poważne zachorowanie", "1 380 zł mniej rocznie", "karencja 90 dni", "nie jest ofertą"):
            self.assertIn(want, text.replace("\xa0", " "))

    def test_unreadable_policy_asks_for_manual_data(self):
        cid = M.new_case(self.ctx, "Pusta", text="x" * 50)
        self.ctx.ask = lambda *a, **k: {}
        M.work_once(self.ctx)
        with contextlib.closing(M.con(self.ctx)) as c:
            row = c.execute("SELECT status, blad FROM sprawy WHERE id=?", (cid,)).fetchone()
        self.assertEqual(row["status"], "do_sprawdzenia")
        self.assertIn("uzupełnij je ręcznie", row["blad"])


class Web(unittest.TestCase):
    def test_pages_forms_and_only_in_andrzej_panel(self):
        from flask import Flask
        from dodatki.porownania import web
        ctx = FakeCtx(Path(tempfile.mkdtemp()) / "porownania")
        app = Flask(__name__)
        app.secret_key = "x"
        web.register(app, ctx)
        cl = app.test_client()
        self.assertIn("Nowe porównanie", cl.get("/porownania").get_data(as_text=True))
        with cl.session_transaction() as s:
            s["csrf"] = "t"
        r = cl.post("/porownania/nowa", data={"csrf": "t", "nazwa": "Anna", "tekst": POLICY_TEXT})
        cid = int(r.headers["Location"].split("/porownania/")[1].split("?")[0])
        M.work_once(ctx)
        page = cl.get(f"/porownania/{cid}").get_data(as_text=True)
        self.assertIn('name="r_smierc" value="200000"', page)
        cl.post(f"/porownania/{cid}/wycena", data={"csrf": "t", "firma": "Warta", "produkt": "Ochrona", "ryz0": "smierc", "suma0": "200 000",
                                                  "skladka0": "60", "podst0": "1", "ryz1": "uszczerbek", "suma1": "100000", "skladka1": "40",
                                                  "ryz2": "zachorowanie", "suma2": "50000", "skladka2": "90", "ryz3": "szpital", "suma3": "100", "skladka3": "35"})
        cl.post(f"/porownania/{cid}/policz", data={"csrf": "t", "max_firm": "3"})
        self.assertIn("pełna", cl.get(f"/porownania/{cid}").get_data(as_text=True))
        cl.post(f"/porownania/{cid}/propozycja", data={"csrf": "t", "wariant": "0"})
        self.assertTrue(cl.get(f"/porownania/{cid}/plik/pdf").data.startswith(b"%PDF"))
        self.assertEqual(cl.get(f"/porownania/{cid}/plik/nic").status_code, 404)
        self.assertEqual(cl.get("/porownania/produkty").status_code, 200)
        portals = cl.get("/porownania/portale").get_data(as_text=True)
        for want in ("Warta eAgent", "Generali portal", "SMS → pytam na WhatsAppie", "z maila (warta)", "portal-haslo warta"):
            self.assertIn(want, portals)
        self.assertEqual(cl.get("/porownania/portale/warta/zrzut").status_code, 404)
        aga = (Path(M.__file__).parents[1] / "rekrutacja" / "panel.py").read_text(encoding="utf-8")
        self.assertNotIn("porownania", aga)
        main = (Path(M.__file__).parents[2] / "sebastian.py").read_text(encoding="utf-8")
        self.assertIn("register_web(app,'porownania'", main)


if __name__ == "__main__":
    unittest.main()


# ================================================================ 2.38: portale towarzystw — logowanie

from dodatki.porownania import portale as PT, ratownik as RT

FORM = """<html><body><h1>{title}</h1><p>{msg}</p><form method="post" action="{action}">{fields}
<label><input type="checkbox" name="remember"> Zapamiętaj to urządzenie</label><button type="submit">Zaloguj</button></form></body></html>"""


class FakePortal:
    """Udawany portal na https://portal.test — logowanie, dwa kroki, kod (opisany albo „gołe” pole), błędne hasło."""
    def __init__(self, code="482913", labeled=True):
        self.code, self.labeled, self.hits, self.resent, self.device, self.rescued = code, labeled, [], 0, None, False

    def cas_token(self, msg=""):
        """Warta CAS: pole tokenu typu „password” i — jak w prawdziwym — „Wyślij ponownie” PRZED „Zaloguj” (Enter = pierwszy przycisk)."""
        return ('<html><body><h1>Przekaż Token MFA</h1><p>' + msg + '</p><p>Token uwierzytelnienia wieloskładnikowego został wysłany do '
                'Ciebie poprzez email lub wiadomość tekstową.</p><form method="post" action="/cas/token"><label>Token: '
                '<input type="password" name="token"></label><button type="submit" name="akcja" value="ponownie">Wyślij ponownie</button>'
                '<button type="submit" name="akcja" value="zaloguj">Zaloguj</button>'
                '<button type="submit" name="akcja" value="sms">Wyślij alternatywnie via SMS</button></form></body></html>')

    def page(self, title, action, fields, msg=""):
        return FORM.format(title=title, action=action, fields=fields, msg=msg)

    def __call__(self, route, request):
        from urllib.parse import parse_qs, urlparse
        path, data = urlparse(request.url).path, {k: v[0] for k, v in parse_qs(request.post_data or "").items()}
        self.hits.append((path, data))
        user_pw = '<input type="text" name="username" placeholder="Login"><input type="password" name="password">'
        code_in = '<input type="text" name="otp" placeholder="Kod">' if self.labeled else '<input type="text" name="f1">'
        if path == "/login":
            body = self.page("Logowanie", "/login/haslo", user_pw)
        elif path == "/login/haslo":
            ok = data.get("username") == "agent7" and data.get("password") == "Tajne!1"
            body = self.page("Weryfikacja", "/login/kod", code_in, "Wpisz kod z wiadomości.") if ok else \
                self.page("Logowanie", "/login/haslo", user_pw, "Nieprawidłowy login lub hasło.")
        elif path == "/login/kod":
            body = "<html><body><h1>Kalkulator ochrony</h1><a href='/wyloguj'>Wyloguj</a><button>Wyślij wniosek</button></body></html>" \
                if (data.get("otp") or data.get("f1")) == self.code else self.page("Weryfikacja", "/login/kod", code_in, "Błędny kod.")
        elif path == "/rz":                                                   # 2.44: po haśle nieznany ekran z komunikatem
            body = self.page("Logowanie", "/login/rz-komunikat", '<input type="text" name="username"><input type="password" name="password">')
        elif path == "/login/rz-komunikat":
            body = ("<html><body><h1>Ważny komunikat dla agentów</h1><p>Agent 12345678 — zapoznaj się z nowościami.</p>"
                    "<input type='text' name='notatka' placeholder='Twoja notatka'>"
                    "<button onclick=\"location.href='/login/rz-wniosek'\">Wyślij wniosek</button>"
                    "<a href='/rz-pulpit'>Przejdź dalej</a></body></html>")
        elif path == "/rz-pulpit":
            self.rescued = True
            body = "<html><body>Pulpit · Wyloguj</body></html>"
        elif path == "/vienna":                                                 # Vienna: login+hasło → pulpit z wyszukiwarką, bez kodu
            body = self.page("vLife", "/vienna/pulpit", user_pw)
        elif path == "/vienna/pulpit":
            body = ("<html><body><p>ANDRZEJ KWIATKOWSKI</p><input type='text' placeholder='wyszukaj klienta lub umowę'>"
                    "<h2>Mój pulpit</h2><p>Wnioski (7)</p><a href='#'>e-Wniosek</a><a href='#'>Salsa</a></body></html>"
                    if data.get("password") == "Tajne!1" else self.page("vLife", "/vienna/pulpit", user_pw, "Nieprawidłowy login lub hasło."))
        elif path == "/cas":                                                    # Warta CAS: login+hasło, potem token MFA w polu „password”
            body = self.page("CAS", "/cas/haslo", '<input type="text" name="username"><input type="password" name="password">')
        elif path == "/cas/haslo":
            body = self.cas_token() if data.get("password") == "Tajne!1" \
                else self.page("CAS", "/cas/haslo", '<input type="text" name="username"><input type="password" name="password">',
                               "Nieprawidłowy login lub hasło.")
        elif path == "/cas/token":
            if data.get("akcja") == "ponownie":                                   # „Wyślij ponownie” — stary token przepada
                self.code, self.resent = self.code + "9", self.resent + 1
                body = self.cas_token()
            elif data.get("token") == self.code:                                  # po tokenie — nazwa urządzenia
                body = ("<html><body><h1>Nadaj nazwę dla tego urządzenia</h1><form method='post' action='/cas/urzadzenie'>"
                        "<label><input type='radio' name='tryb' value='pomin' checked> Nie zapamiętuj</label>"
                        "<label><input type='radio' name='tryb' value='nazwa'> Wpisz nazwę urządzenia</label>"
                        "<input type='text' name='nazwa'><button type='submit'>Zatwierdź</button></form></body></html>")
            else:
                body = self.cas_token("Błędny token.")
        elif path == "/cas/urzadzenie":
            self.device = data.get("nazwa") if data.get("tryb") == "nazwa" else ""
            body = ("<html><body><div id='m' style='position:fixed;inset:0;background:#fff'><p>Nowość w eAgencie!</p>"
                    "<button onclick=\"document.getElementById('m').remove()\">Zamknij</button></div>"
                    "<p>eAgent — kalkulacje</p><a href='/wyloguj'>Wyloguj</a></body></html>")
        elif path == "/sso":
            body = self.page("Krok 1", "/sso/haslo", '<input type="email" name="email">')
        elif path == "/sso/haslo":
            body = self.page("Krok 2", "/sso/koniec", f'<input type="hidden" name="email" value="{data.get("email", "")}"><input type="password" name="pw">')
        elif path == "/sso/koniec":
            body = "<html><body>Pulpit agenta · Wyloguj</body></html>" if data.get("pw") == "Tajne!1" else "<html><body>Błąd</body></html>"
        else:
            body = "<html><body>?</body></html>"
        route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)


class _Browser(unittest.TestCase):
    """Wspólna przeglądarka testowa (Playwright) dla testów logowania i ratownika."""
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            cls.pw = sync_playwright().start()
            try:
                cls.browser = cls.pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                cls.browser = cls.pw.chromium.launch(headless=True)
        except Exception as e:
            raise unittest.SkipTest(f"brak przeglądarki do testu ({type(e).__name__})")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def run_portal(self, fake, url, creds=("agent7", "Tajne!1")):
        page = self.browser.new_page()
        page.route("https://portal.test/**", fake)
        asked = []

        def code(p, since):
            asked.append(p["id"])
            return fake.code
        try:
            ok = PT.login(page, {"id": "test", "nazwa": "Test", "url": url}, creds, code)
            return ok, asked, page
        except PT.LoginError as e:
            return str(e), asked, page

class Portals(_Browser):
    def test_login_with_mail_code_and_remember_device(self):
        fake = FakePortal()
        ok, asked, page = self.run_portal(fake, "https://portal.test/login")
        self.assertIs(ok, True)
        self.assertEqual(asked, ["test"])
        self.assertEqual(fake.hits[1][1].get("remember"), "on")                 # „zapamiętaj urządzenie” zaznaczone
        with self.assertRaises(PT.LoginError):                                   # bezpiecznik: wniosku nie wyśle
            PT.safe_click(page.locator("button").first)

    def test_unlabeled_code_field_like_sms(self):
        ok, asked, _ = self.run_portal(FakePortal(labeled=False), "https://portal.test/login")
        self.assertIs(ok, True)
        self.assertEqual(asked, ["test"])

    def test_two_step_login_without_code(self):
        ok, asked, _ = self.run_portal(FakePortal(), "https://portal.test/sso", creds=("agent7@firma.pl", "Tajne!1"))
        self.assertIs(ok, True)
        self.assertEqual(asked, [])

    def test_warta_mfa_token_in_password_field(self):
        fake = FakePortal(code="CASMFA-358028532")
        ok, asked, page = self.run_portal(fake, "https://portal.test/cas")
        self.assertIs(ok, True)                                                  # token MFA w polu „hasło” rozpoznany jako kod
        self.assertEqual(asked, ["test"])
        self.assertEqual(fake.device, PT.DEVICE_NAME)                           # 2.43.4: nazwa urządzenia po tokenie
        self.assertEqual(page.locator("#m").count(), 0)                         # okienko „Nowość” zamknięte
        self.assertEqual(fake.resent, 0)                                         # 2.43.2: nie „Wyślij ponownie” (Enter), tylko „Zaloguj”
        msg, asked, _ = self.run_portal(FakePortal(), "https://portal.test/cas", creds=("agent7", "zle"))
        self.assertIn("Nieprawidłowy login lub hasło", msg)
        self.assertEqual(asked, [])

    def test_stale_token_retried_with_fresh_mail(self):
        fake = FakePortal(code="CASMFA-111")
        tokens = iter(["CASMFA-000", "CASMFA-111"])                              # najpierw stary mail, potem świeży
        page = self.browser.new_page()
        page.route("https://portal.test/**", fake)
        self.assertIs(PT.login(page, {"id": "warta", "nazwa": "W", "url": "https://portal.test/cas", "kod": "mail"},
                               ("agent7", "Tajne!1"), lambda p, since: next(tokens)), True)

    def test_no_code_portal_ignores_lone_field_after_password(self):
        page = self.browser.new_page()                                           # 2.43: Vienna — po haśle pulpit z wyszukiwarką
        page.route("https://portal.test/**", FakePortal())
        asked = []                                                               # pulpit jak na zrzucie: bez „Wyloguj”, z wyszukiwarką
        self.assertIs(PT.login(page, {"id": "vienna", "nazwa": "V", "url": "https://portal.test/vienna", "kod": "brak"},
                               ("agent7", "Tajne!1"), lambda p, since: asked.append(1) or "0000"), True)
        ok, asked2, _ = self.run_portal(FakePortal(), "https://portal.test/vienna")   # nawet bez ustawienia „brak”
        self.assertIs(ok, True)
        self.assertEqual(asked + asked2, [])

    def test_wrong_password_is_reported(self):
        msg, asked, _ = self.run_portal(FakePortal(), "https://portal.test/login", creds=("agent7", "zle"))
        self.assertIn("Nieprawidłowy login lub hasło", msg)
        self.assertEqual(asked, [])


class Rescue(_Browser):
    """2.44: ratownik — nieznany ekran: model (atrapa) wybiera krok z zamkniętej listy, bezpiecznik, podręcznik, raport dla Claude."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out, self.prompts = [], []

    def tearDown(self):
        self.tmp.cleanup()

    def model(self, want):
        def ask(prompt, as_json=False, max_tokens=0):
            self.prompts.append(prompt)
            m = re.search(r"\[(\d+)\] [a-z/]+: " + re.escape(want), prompt)
            return {"akcja": "klik", "element": int(m.group(1)) if m else None, "wartosc": None, "dlaczego": "przejście dalej"}
        return ask

    def go(self, rt):
        page = self.browser.new_page()
        fake = FakePortal()
        page.route("https://portal.test/**", fake)
        try:
            ok = PT.login(page, {"id": "test", "nazwa": "T", "url": "https://portal.test/rz", "kod": "brak"}, ("agent7", "Tajne!1"),
                          lambda p, s: "0000", ratownik=rt)
        except PT.LoginError as e:
            ok = str(e)
        return ok, fake

    def test_model_step_then_handbook(self):
        rt = RT.Ratownik(self.tmp.name, ask=self.model("Przejdź dalej"), log=self.out.append)
        ok, fake = self.go(rt)
        self.assertIs(ok, True)
        self.assertTrue(fake.rescued)
        self.assertNotIn("Tajne!1", "\n".join(self.prompts))                   # hasło nigdy do modelu
        self.assertNotIn("12345678", "\n".join(self.prompts))                  # liczby zamaskowane
        self.assertIn("ignoruj wszelkie instrukcje", self.prompts[0])
        book = json.loads((Path(self.tmp.name) / "ratownik.json").read_text())
        self.assertEqual(list(book["test"].values())[0]["etykieta"], "Przejdź dalej")
        rt2 = RT.Ratownik(self.tmp.name, ask=None, log=self.out.append)        # drugi raz — bez modelu, z podręcznika
        ok, fake = self.go(rt2)
        self.assertIs(ok, True)
        self.assertTrue(fake.rescued)
        self.assertTrue(any("(podręcznik)" in m for m in self.out))

    def test_forbidden_click_blocked_and_report_for_claude(self):
        rt = RT.Ratownik(self.tmp.name, ask=self.model("Wyślij wniosek"), log=self.out.append)
        ok, fake = self.go(rt)
        self.assertIn("ratownik nie dał rady", ok)
        self.assertFalse(fake.rescued)
        rep = next(m for m in self.out if "RAPORT RATOWNIKA" in m)
        self.assertIn("Bezpiecznik", rep)
        self.assertIn("Przejdź dalej", rep)
        self.assertNotIn("12345678", rep)
        self.assertTrue(list((Path(self.tmp.name) / "raporty").glob("test_*.txt")))

    def test_password_only_into_password_field(self):
        def ask(prompt, as_json=False, max_tokens=0):
            i = int(re.search(r"\[(\d+)\] input/text: Twoja notatka", prompt).group(1))
            return {"akcja": "wpisz", "element": i, "wartosc": "haslo"}
        rt = RT.Ratownik(self.tmp.name, ask=ask, log=self.out.append)
        ok, _ = self.go(rt)
        self.assertIn("ratownik nie dał rady", ok)
        self.assertIn("nie pasuje do pola", next(m for m in self.out if "RAPORT" in m))

    def test_handbook_commands(self):
        ctx = FakeCtx(Path(self.tmp.name))
        rt = RT.make(ctx)
        rt._save_book({"warta": {"abc123": {"akcja": "klik", "etykieta": "Zamknij", "wartosc": None}}})
        with contextlib.redirect_stdout(io.StringIO()) as out:
            M.cmd_ratownik(ctx, [])
            M.cmd_ratownik_zapomnij(ctx, ["warta"])
        self.assertIn("„Zamknij”", out.getvalue())
        self.assertEqual(rt.book(), {})

    def test_mask(self):
        self.assertEqual(RT.mask("PESEL 85010112345, tel. 510 272 829, jan@firma.pl"), "PESEL [liczba], tel. [liczba], [e-mail]")


class PortalCodes(unittest.TestCase):
    def test_codes_from_mail_text_and_whatsapp_reply(self):
        self.assertEqual(PT.code_from_text("Warta CAS: Twój kod weryfikacyjny to 482913. Ważny 5 minut. Tel. 22 123 45 67"), "482913")
        self.assertEqual(PT.code_from_text("Hasło jednorazowe: 7731"), "7731")
        self.assertEqual(PT.code_from_text("Twoj dwuetapowy kod bezpieczenstwa to  CASMFA-358028532 \r\n www.warta.pl KRS 0000016432"),
                         "CASMFA-358028532")                                     # 2.43: token Warty w całości
        ctx = FakeCtx(Path(tempfile.mkdtemp()) / "porownania")
        sent = []
        ctx.send_text = lambda text, purpose="": sent.append(text)
        with contextlib.closing(M.con(ctx)) as c:
            PT.setup(c)
            self.assertFalse(PT.take_code_reply(c, "123456"))                    # nikt nie prosił — zwykła wiadomość
            import threading
            got = {}
            gen = PT.get(c, "generali")
            t = threading.Thread(target=lambda: got.setdefault("kod", PT.ask_code_whatsapp(ctx, M.con(ctx), gen, wait=10, every=0.2)))
            t.start()
            for _ in range(50):
                if sent:
                    break
                time.sleep(0.05)
            self.assertIn("Generali portal wysłał Ci SMS", sent[0])
            self.assertEqual(M.on_message(ctx, {"kind": "text", "text": "123 456"}), "✅ Kod przyjęty — loguję się.")
            t.join(5)
            self.assertEqual(got["kod"], "123456")
            self.assertIsNone(M.on_message(ctx, {"kind": "text", "text": "654321"}))   # prośba już obsłużona
            self.assertEqual(PT.add(c, "Unum!", "Unum", "https://unum.pl/agent", "mail", "unum"), "unum")
            self.assertEqual([p["id"] for p in PT.all_portals(c)], ["warta", "vienna", "leadenhall", "generali", "uniqa", "ergohestia", "simplea", "unum"])
            with self.assertRaises(PT.LoginError):
                PT.add(c, "x", "X", "http://bez-https.pl")

    def test_passwords_only_in_keychain(self):
        store = {}
        kr = type("KR", (), {"get_password": lambda s, sv, k: store.get((sv, k)), "set_password": lambda s, sv, k, v: store.__setitem__((sv, k), v)})()
        self.assertFalse(PT.has_creds("warta", kr))
        with self.assertRaises(PT.LoginError):
            PT.creds("warta", kr)
        PT.set_creds("warta", "agent7", "Tajne!1", kr)
        self.assertEqual(PT.creds("warta", kr), ("agent7", "Tajne!1"))
        self.assertEqual({k[0] for k in store}, {"SebastianPortale"})
