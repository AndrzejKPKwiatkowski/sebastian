"""Testy 2.46.0: Rekrutacja dla klientów Andrzeja — osobne dane, panel pod /k/<id>, start, formy męskie, koniec szukania."""
import contextlib, importlib, io, json, os
os.environ["SEBASTIAN_TESTY"] = "1"
from pathlib import Path

from test_rekrutacja import RekrutacjaBase


CV_TEXT = ("Jan Kowalski\nKraków · jan.kowalski@gmail.com\n\nDOŚWIADCZENIE\nSpecjalista ds. logistyki — Trans Sp. z o.o. (03.2020 – obecnie)\n"
           "- planowanie dostaw\n- obsługa zamówień w systemie SAP\n\nWYKSZTAŁCENIE\nPolitechnika Krakowska — Transport, inżynier (2015–2019)\n"
           "UMIEJĘTNOŚCI: organizacja pracy, Excel, prawo jazdy kat. B\n") * 2


class Klienci(RekrutacjaBase):
    def setUp(self):
        super().setUp()
        pkg = self.mod.__name__
        self.K = importlib.import_module(pkg + ".klienci")
        self.CVI = importlib.import_module(pkg + ".cv_import")
        with self.R.db(self.ctx) as c:                                   # skrzynka Sebastiana z panelu Agi
            self.R.meta_set(c, "poczta_sebastian", "sebastian.test@gmail.com")
        self.R.set_secret(self.ctx, "sebastian", "s" * 16)
        self.wa = []
        self.ctx_send = self.ctx.send_text
        self.ctx.send_text = lambda text, purpose="info": self.wa.append(text)
        self.orig_model = self.model.__class__.__call__

    def tearDown(self):
        self.ctx.send_text = self.ctx_send
        super().tearDown()

    def app(self, cid):
        d = self.K.Dispatcher(self.ctx, self.P.make_app)
        a = d.app_for(cid)
        a.config.update(TESTING=True, SEND=self.fake_send, CV_SYNC=True, SESSION_COOKIE_PATH="/",
                        TEST_LOGIN=lambda a_, p: (True, "") if len(p.replace(" ", "")) == 16 else (False, "złe hasło"))
        return d, a

    def wsgi_get(self, d, path):
        from werkzeug.test import Client
        return Client(d).get(path)

    # ------------------------------------------------------------------
    def test_dodanie_klienta_osobne_dane_i_mail_powitalny(self):
        before = json.loads(self.R.facts_path(self.ctx).read_text(encoding="utf-8"))
        cl, link = self.K.add(self.ctx, "Jan  Kowalski", "Jan.Kowalski@gmail.com", "600100200")
        self.assertEqual(cl["id"], "jan-kowalski")
        self.assertEqual(cl["plec"], "m")                                  # zgadnięte z imienia
        self.assertIn("/k/jan-kowalski/start/", link)
        k = self.K.ctx_for(self.ctx, "jan-kowalski")
        self.assertNotEqual(k.folder(), self.ctx.folder())
        f = self.R.load_facts(k)
        self.assertEqual((f["osoba"]["imie"], f["osoba"]["email"], f["osoba"]["plec"]), ("Jan", "jan.kowalski@gmail.com", "m"))
        self.assertEqual(json.loads(self.R.facts_path(self.ctx).read_text(encoding="utf-8")), before)   # dane Agi nietknięte
        cl2, _ = self.K.add(self.ctx, "Jan Kowalski", "inny@gmail.com")
        self.assertEqual(cl2["id"], "jan-kowalski-2")
        self.assertEqual(self.K.find(self.ctx, "kowalski jan")["id"], "jan-kowalski")
        self.assertEqual(self.K.invite_mail(self.ctx, cl, link), "")
        self.assertEqual(self.sent[-1]["to"], "jan.kowalski@gmail.com")
        self.assertIn(link, self.sent[-1]["body"])
        with self.assertRaises(ValueError):
            self.K.add(self.ctx, "Madonna")
        self.assertEqual(self.K.guess_gender("Anna Nowak"), "k")
        self.assertEqual(self.K.guess_gender("Kuba Nowak"), "m")

    def test_sekrety_klienta_osobno_wspolne_wspolne(self):
        self.K.add(self.ctx, "Ewa Lis", "ewa.lis@gmail.com")
        k = self.K.ctx_for(self.ctx, "ewa-lis")
        self.assertEqual(k._key("aga"), "klient-ewa-lis-aga")
        self.assertEqual(k._key("gemini"), "gemini")
        self.R.set_secret(k, "aga", "e" * 16)
        self.assertEqual(self.R.secret(k, "aga"), "e" * 16)
        self.assertNotEqual(self.R.secret(self.ctx, "aga"), "e" * 16)      # hasło Agi osobno
        self.assertEqual(k.secret("sebastian"), "s" * 16)                  # skrzynka Sebastiana wspólna
        self.assertEqual(k.settings()["limit_dzienny"], 10)                # pierwszy tydzień spokojnie
        self.assertFalse(k.settings()["autopilot"])
        k.set_setting("limit_dzienny", 25)
        self.assertEqual(k.settings()["limit_dzienny"], 25)
        self.assertNotEqual(self.ctx.settings()["limit_dzienny"], 25)

    def test_panel_pod_adresem_klienta_i_osobne_sesje(self):
        _, link_a = self.K.add(self.ctx, "Ewa Lis", "ewa.lis@gmail.com")
        self.K.add(self.ctx, "Ola Kot", "ola.kot@gmail.com")
        d, _ = self.app("ewa-lis")
        from werkzeug.test import Client
        c = Client(d)
        self.assertEqual(c.get("/").status_code, 200)
        self.assertEqual(c.get("/k/nikt/").status_code, 404)
        r = c.get("/k/ewa-lis/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/k/ewa-lis/login", r.headers["Location"])
        path = link_a.split("127.0.0.1:8793")[-1]
        r = c.post(path, data={"haslo": "dobrehaslo1", "haslo2": "dobrehaslo1"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.K.client(self.ctx, "ewa-lis")["status"], "onboarding")
        self.assertIn("/k/ewa-lis/witaj/1", c.get("/k/ewa-lis/").headers["Location"])
        self.assertIn("/k/ola-kot/login", c.get("/k/ola-kot/").headers["Location"])     # sesja Ewy nie otwiera panelu Oli

    def test_start_klienta_zgody_skrzynka_cv_i_blokady(self):
        cl, link = self.K.add(self.ctx, "Jan Kowalski", "jan.kowalski@gmail.com")
        d, a = self.app("jan-kowalski")
        c = a.test_client()
        tok = link.rsplit("/", 1)[-1]
        c.post(f"/start/{tok}", data={"haslo": "dobrehaslo1", "haslo2": "dobrehaslo1"})
        with c.session_transaction() as sess:
            t = sess.setdefault("csrf", "tok")
        html = c.get("/witaj/1").get_data(as_text=True)
        self.assertIn("Cześć, Jan", html)
        self.assertNotIn("Ago", html)
        self.assertIn("Zgody", html)
        self.assertIn("Żeby zacząć, zaznacz obie zgody", c.post("/witaj/1", data={"csrf": t, "plec": "m"}).get_data(as_text=True))
        r = c.post("/witaj/1", data={"csrf": t, "plec": "m", "zgoda_dane": "1", "zgoda_wysylka": "1"})
        self.assertIn("/witaj/2", r.headers["Location"])
        k = self.K.ctx_for(self.ctx, "jan-kowalski")
        self.assertTrue(self.R.is_male(self.R.load_facts(k)))
        with self.R.db(k) as db:
            self.assertTrue(json.loads(self.R.meta_get(db, "zgody"))["wysylka"])
        r = c.post("/witaj/2", data={"csrf": t, "adres": "jan.kowalski@gmail.com", "haslo": "abcd efgh ijkl mnop"})
        self.assertIn("/witaj/3", r.headers["Location"])
        self.assertIn("/witaj/4", c.get("/witaj/3").headers["Location"])   # skrzynka Sebastiana — pomijana
        self.assertEqual(self.R.secret(k, "aga"), "abcdefghijklmnop")
        self.assertIsNone(self.R.secret(self.ctx, "aga") if self.R.secret(self.ctx, "aga") == "abcdefghijklmnop" else None)
        self.assertIn("Wgraj i przepisz", c.get("/witaj/4").get_data(as_text=True))
        got = {"osoba": {"imie": "Jan", "nazwisko": "Kowalski", "email": "jan.kowalski@gmail.com", "miasto": "Kraków"},
               "profil": ["Planuję dostawy i obsługuję zamówienia.", "Pracuję w SAP."],
               "doswiadczenie": [{"stanowisko": "Specjalista ds. logistyki", "firma": "Trans Sp. z o.o.", "od": "03.2020", "do": "obecnie",
                                  "punkty": ["planowanie dostaw", "obsługa zamówień w systemie SAP"]}],
               "wyksztalcenie": [{"uczelnia": "Politechnika Krakowska", "kierunek": "Transport", "tytul": "inżynier", "okres": "2015–2019"}],
               "umiejetnosci": ["organizacja pracy"], "narzedzia": ["Excel", "SAP"], "prawo_jazdy": True}
        seen = []
        model = self.model

        def ask(prompt, as_json=False, max_tokens=1200, temperature=0.4):
            if "Rozpisz to CV" in prompt:
                seen.append(prompt)
                return json.dumps(got)
            return model(prompt, as_json, max_tokens, temperature)
        import whatsapp as W
        from unittest.mock import patch
        with patch.object(W, "ask", ask):
            r = c.post("/witaj/cv", data={"csrf": t, "cv": (io.BytesIO(CV_TEXT.encode()), "cv.txt")}, content_type="multipart/form-data")
        self.assertIn("/witaj/4", r.headers["Location"])
        self.assertIn("Trans Sp. z o.o.", seen[0])
        f = self.R.load_facts(k)
        self.assertEqual(f["doswiadczenie"][0]["stanowisko"], "Specjalista ds. logistyki")
        self.assertEqual([t_["nazwa"] for t_ in f["narzedzia"]], ["Excel", "SAP"])
        self.assertTrue(f["prawo_jazdy"])
        self.assertIn("Przepisałem Twoje CV", c.get("/witaj/4").get_data(as_text=True))
        for path in ("/centrum", "/rozmowa", "/import-wiedzy", "/paczka-dla-claude.txt"):
            self.assertEqual(c.get(path).status_code, 404, path)
        with self.R.db(k) as db:
            self.R.meta_set(db, "onboarding", "gotowe")
        html = c.get("/ustawienia").get_data(as_text=True)
        self.assertNotIn("Klucze do wyszukiwarek", html)
        self.assertNotIn("Skrzynka Sebastiana", html)
        self.assertNotIn("/pamiec", c.get("/").get_data(as_text=True))
        self.assertEqual(c.post("/ustawienia", data={"csrf": t, "co": "klucze", "gemini": "x"}).status_code, 403)
        self.assertEqual(c.post("/ustawienia", data={"csrf": t, "co": "sebastian", "adres": "a@gmail.com", "haslo": "b" * 16}).status_code, 403)

    def test_cv_ze_skanu_i_pusty_model(self):
        self.K.add(self.ctx, "Ewa Lis", "ewa.lis@gmail.com")
        k = self.K.ctx_for(self.ctx, "ewa-lis")
        self.assertEqual(self.CVI.start(k, b"", "cv.pdf", background=False), "Wybierz plik z CV.")
        self.CVI.start(k, b"krotko", "cv.txt", background=False)
        with self.R.db(k) as c:
            self.assertEqual(self.CVI.state(c)["stan"], "blad")
        self.CVI.start(k, CV_TEXT.encode(), "cv.txt", background=False)     # model nic nie zwraca
        with self.R.db(k) as c:
            self.assertIn("Nie udało się", self.CVI.state(c)["opis"])

    def test_formy_meskie_w_promptach_i_kontroli_listu(self):
        R, D = self.R, self.D
        p = R.adapt_prompt("Jesteś kandydatką do pracy, w formach żeńskich: „pracowałam”, „przygotowywałam”, „jestem gotowa”, „chciałabym”. "
                           "List do Agi.", client=True, male=True)
        self.assertIn("Jesteś kandydatem", p)
        self.assertIn("„pracowałem”", p)
        self.assertIn("kandydata", p)
        self.assertNotIn("Agi", p)
        fem = ("Szanowni Państwo,\n\nprzez trzy lata pracowałam w logistyce i chciałabym rozwijać się dalej. Jestem gotowa do pracy. "
               "Planowałam dostawy i prowadziłam zamówienia.")
        masc = ("Szanowni Państwo,\n\nprzez trzy lata pracowałem w logistyce i chciałbym rozwijać się dalej. Jestem gotowy do pracy. "
                "Planowałem dostawy i prowadziłem zamówienia w zespole.")
        self.assertTrue(any("żeńska" in x for x in D.language_issues(fem, male=True)))
        self.assertFalse([x for x in D.language_issues(masc, male=True) if "osobie" in x or "żeńska" in x])
        self.assertTrue(any("męska" in x for x in D.language_issues(masc)))
        f = self.R.load_facts(self.ctx)
        f["osoba"]["plec"] = "m"
        O = importlib.import_module(self.mod.__name__ + ".odpowiedzi")
        self.assertIn("przesłałem", O.reminder_text(f, {"stanowisko": "Logistyk"}))
        self.assertIn("zainteresowany", O.reminder_text(f, {"stanowisko": "Logistyk"}))
        self.assertIn("mogłem", O.thanks_text(f, {"stanowisko": ""}))

    def test_list_klienta_bez_przykladow_agi(self):
        self.K.add(self.ctx, "Jan Kowalski", "jan.kowalski@gmail.com")
        k = self.K.ctx_for(self.ctx, "jan-kowalski")
        f = self.R.load_facts(k)
        f["osoba"]["plec"] = "m"
        self.assertNotIn("historii choroby", self.D.style_examples(k, f))
        self.assertIn("prowadziłem", self.D.style_examples(k, f))
        self.assertIn("historii choroby", self.D.style_examples(self.ctx, self.facts))       # Aga — bez zmian
        prompts = []
        import whatsapp as W
        from unittest.mock import patch
        with patch.object(W, "ask", lambda prompt, *a, **kw: prompts.append(prompt) or None):
            k.ask("Napisz list kandydatki w formach żeńskich do Agi.")
        self.assertIn("kandydata w formach męskich", prompts[0])

    def test_praca_w_tle_po_kolei_i_start(self):
        self.K.add(self.ctx, "Ewa Lis", "ewa.lis@gmail.com")
        self.K.add(self.ctx, "Ola Kot", "ola.kot@gmail.com")
        self.K.set_status(self.ctx, "ewa-lis", "onboarding")
        self.K.set_status(self.ctx, "ola-kot", "onboarding")
        k = self.K.ctx_for(self.ctx, "ewa-lis")
        with self.R.db(k) as c:
            self.R.meta_set(c, "onboarding", "gotowe")
        seen = []
        done = self.K.work_round(self.ctx, lambda kk: seen.append(kk.cid))
        self.assertEqual(done, ["ewa-lis", "ola-kot"])
        self.assertEqual(self.K.client(self.ctx, "ewa-lis")["status"], "aktywny")
        self.assertEqual(self.K.client(self.ctx, "ola-kot")["status"], "onboarding")
        self.assertTrue(any("Ewa Lis" in x for x in self.wa))
        self.K.set_status(self.ctx, "ola-kot", "wstrzymany")
        seen.clear()

        def boom(kk):
            raise RuntimeError("x")
        self.assertEqual(self.K.work_round(self.ctx, boom), [])                  # błąd jednego klienta nie zatrzymuje pętli
        self.assertEqual(self.K.work_round(self.ctx, lambda kk: seen.append(kk.cid)), ["ewa-lis"])

    def test_mam_prace_i_usuniecie(self):
        _, link = self.K.add(self.ctx, "Ewa Lis", "ewa.lis@gmail.com")
        k = self.K.ctx_for(self.ctx, "ewa-lis")
        with self.R.db(k) as c:
            self.R.meta_set(c, "onboarding", "gotowe")
            self.R.meta_set(c, "poczta_aga", "ewa.lis@gmail.com")
        d, a = self.app("ewa-lis")
        c = a.test_client()
        c.post(f"/start/{link.rsplit('/', 1)[-1]}", data={"haslo": "dobrehaslo1", "haslo2": "dobrehaslo1"})
        with c.session_transaction() as sess:
            t = sess.setdefault("csrf", "tok")
        self.assertIn("Mam pracę", c.get("/").get_data(as_text=True))
        self.assertIn("Tak, mam pracę", c.get("/mam-prace").get_data(as_text=True))
        html = c.post("/mam-prace", data={"csrf": t}).get_data(as_text=True)
        self.assertIn("Gratulacje", html)
        self.assertIn("Dałaś radę", html)
        st = k.settings()
        self.assertTrue(st["wstrzymane"])
        self.assertFalse(st["owca"])
        self.assertEqual(self.K.client(self.ctx, "ewa-lis")["status"], "praca")
        self.assertEqual(self.sent[-1]["to"], "ewa.lis@gmail.com")
        self.assertTrue(any("znalazł(a) pracę" in x for x in self.wa))
        folder = k.folder()
        self.K.remove(self.ctx, "ewa-lis")
        self.assertFalse(folder.exists())
        self.assertIsNone(self.K.client(self.ctx, "ewa-lis"))

    def test_polecenia(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.mod.cmd_klient(self.ctx, ["dodaj", "Anna Nowak", "anna.nowak@gmail.com"]), 0)
            self.assertEqual(self.mod.cmd_klient(self.ctx, ["lista"]), 0)
            self.assertEqual(self.mod.cmd_klient(self.ctx, ["wstrzymaj", "Nowak"]), 0)
            self.assertEqual(self.mod.cmd_klient(self.ctx, ["usun", "Anna Nowak"]), 1)        # bez --tak nic
            self.assertEqual(self.mod.cmd_klient(self.ctx, ["link", "Nikt Taki"]), 1)
        text = out.getvalue()
        self.assertIn("Link pierwszego wejścia", text)
        self.assertIn("Mail powitalny: wysłany na anna.nowak@gmail.com", text)
        self.assertIn("Anna Nowak [anna-nowak]", text)
        self.assertTrue(self.K.ctx_for(self.ctx, "anna-nowak").settings()["wstrzymane"])
        self.assertIsNotNone(self.K.client(self.ctx, "anna-nowak"))

    def test_kryteria_klienta_frazy_i_trafnosc(self):
        _, link = self.K.add(self.ctx, "Jan Kowalski", "jan.kowalski@gmail.com")
        k = self.K.ctx_for(self.ctx, "jan-kowalski")
        with self.R.db(k) as db:
            self.R.meta_set(db, "onboarding", "6")
        d, a = self.app("jan-kowalski")
        c = a.test_client()
        c.post(f"/start/{link.rsplit('/', 1)[-1]}", data={"haslo": "dobrehaslo1", "haslo2": "dobrehaslo1"})
        with c.session_transaction() as sess:
            t = sess.setdefault("csrf", "tok")
        html = c.get("/witaj/6").get_data(as_text=True)
        self.assertIn("Jakich stanowisk szukasz?", html)
        self.assertNotIn('checked', html.split("Pasuje mi też")[1].split("Nie chcę")[0])          # nic z listy Agi z góry
        self.assertIn("Wpisz przynajmniej jedno stanowisko", c.post("/witaj/6", data={"csrf": t, "w_dojazd_km": "30"}).get_data(as_text=True))
        r = c.post("/witaj/6", data={"csrf": t, "frazy": "specjalista ds. logistyki, kierowca kat. C", "w_dojazd_km": "30"})
        self.assertIn("/witaj/7", r.headers["Location"])
        self.assertEqual(k.settings()["frazy"], "specjalista ds. logistyki, kierowca kat. C")
        f = self.R.load_facts(k)
        Z = importlib.import_module(self.mod.__name__ + ".zrodla")
        self.assertTrue(Z.looks_relevant(f, "Kierowca kat. C — trasy krajowe"))            # u Agi odrzucane, u klienta szukane
        self.assertFalse(Z.looks_relevant(self.facts, "Kierowca kat. C — trasy krajowe"))
        self.assertEqual(self.ctx.settings()["frazy"], self.ctx.manifest["ustawienia"]["frazy"])

    def test_nie_nadpisuje_centrum_w_tailscale(self):
        busy = json.dumps({"Web": {"mac.tail.ts.net:8443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8800"}}}}})
        self.assertIn("8800", self.mod.port_taken(busy, 8443, 8793))
        self.assertEqual(self.mod.port_taken(busy, 10000, 8793), "")
        ours = json.dumps({"Web": {"mac.tail.ts.net:10000": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8793"}}}}})
        self.assertEqual(self.mod.port_taken(ours, 10000, 8793), "")
        self.assertEqual(self.mod.port_taken("", 10000, 8793), "")
        self.assertEqual(self.K.FUNNEL_PORT, 10000)
