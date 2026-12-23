"""2.52.0 — Plany finansowe: karta analizy → dane, obliczenia (rezerwa, cele, Vienna KPP jak w Salsie), oferty Lion & Brick,
prezentacja PPTX, panel Andrzeja i adepci w panelu Gwarantów (tylko swoje plany), limit uszczerbku Vienny 2× życie."""
import contextlib, importlib, io, json, os, re, sys, tempfile, unittest
from pathlib import Path

os.environ["SEBASTIAN_TESTY"] = "1"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
M = importlib.import_module("dodatki.plany")
from dodatki.plany import karta as K, obliczenia as O, oferty as OF  # noqa: E402

MANIFEST = json.loads((ROOT / "dodatki" / "plany" / "dodatek.json").read_text(encoding="utf-8"))
FIELDS = {"ImieBezp.0": "Wojtek (24)", "ImieBezp.1": "Kasia (27)", "Bezp1.0.0": "20 000 PLN", "Bezp1.1.0": "277k - 462k PLN",
          "Bezp1.2.0": "277k - 462k PLN", "Bezp1.1.1": "139k - 231k PLN", "SumaDochodów": "13770", "SumaWydatkówZobowiązań": "6035",
          "Saldo": "7735", "Saldo rzeczywiste": "4500", "Stan aktualny": "3 468 zł", "Stan docelowy": "ok. 36 200 zł (6×)",
          "Żelazna Przeznaczam": "2500 PLN/msc", "Zabezpieczenie zdrowotne kwota": "600 PLN/msc", "Oszczędności przeznaczam": "700 PLN/msc",
          "Kapitał Przeznaczam": "700 PLN/msc", "Wydatki.0": "Żywność, chemia", "KwotaWydatki.0": "1013", "RodzajZobowiązania.0": "Kredyt",
          "Rata.0": "314", "Majątek Inwestycyjny": "(W) PPK: 8 737 zł (wkład własny 4 453 zł)(K) Obligacje skarbowe: 500 złRazem wg karty: 9 356 zł",
          "Audyt umów": "Posiada: PZU grupowe\r \rBrak: ubezp. nieruchomości", "Cel.0.0.0": "Poduszka finansowa", "Cel.0.1.0": "Samochód 40k PLN",
          "Cel.0.0.1": "Norwegia"}
TEXT = "NA CO ZWRÓCIĆ UWAGĘ\n• Dochód 13 770 zł, saldo +7 735 zł/msc (ok.\n92,8 tys. zł rocznie).\n• Rata 314 zł – jaki kredyt?\nPOSIADANY MAJĄTEK\n"


class Ctx:
    def __init__(self, root, answers=None):
        self.root, self.manifest, self.id, self.asked = Path(root), MANIFEST, "plany", []
        self.answers = answers or {}

    def folder(self):
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def settings(self):
        return dict(MANIFEST["ustawienia"])

    def ask(self, prompt, as_json=False, **kw):
        self.asked.append(prompt)
        for key, val in self.answers.items():
            if key in prompt:
                return val
        return {}


def xlsx_lb():
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Wolnego 14 Katowice"
    ws.append(["Wolnego 14 Katowice", None, "PLANOWANE ODDANIE 1.2.2027"])
    ws.append(["NUMER LOKALU", "KONDYGNACJA", "MKW.", "ORIENTACJA", "ILOŚĆ POKOI", "CENA Z MEBLAMI", "SZACOWANY WYNAJEM", "ZYSK %",
               "JB za 100.000 zł", "Planner"])
    ws.append([101, "1.piętro", 16.02, "południe", 1, 228355, 1500, 7.88, 150, "T. Złoty"])
    ws.append([106, "1.piętro", 21.65, "północ", 1, 283884, 1500, 6.34, 150, "REZERWACJA"])
    ws.append([213, "2.piętro", 16.45, "północ", 1, 232596, 1500, 7.74, 150, None])
    ws2 = wb.create_sheet("Kopydło 28 Wisła")
    ws2.append(["Kopydło 28 Wisła"])
    ws2.append(["NUMER LOKALU", "MKW.", "KONDYGNACJA", "ORIENTACJA", "CENA SPRZEDAŻY", "CENA ZA M2", "OPIS", "STATUS", "PARKING",
                "SZACOWANY WYNAJEM", "STOPA ZWROTU %", "JB za 100.000 zł"])
    ws2.append([1, 35.46, "przyziemie", "wschód", 217250, 5873, None, None, None, 1350, 5.950413223, 150])
    ws2.append([8, 19.22, "parter", "wschód", "160 650,00 zł", 8358, None, "SPRZEDANE", "TAK", None, None, 150])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class Liczby(unittest.TestCase):
    def test_kwoty(self):
        for s, v in (("13 770 zł", 13770), ("277k", 277000), ("1 500,50", 1500.5), ("228,355.00 zł", 228355), ("160 650,00 zł", 160650),
                     ("88.200 zł", 88200), ("2,5", 2.5), ("7.88", 7.88), ("?", 0)):
            self.assertAlmostEqual(K.num(s), v, msg=s)
        self.assertEqual(K.upper("277k - 462k PLN"), 462000)

    def test_kpp_jak_w_salsie(self):
        """Nagranie Andrzeja (23.12.2026): 800 zł/mies., 30 lat, IKE+IKZE → 400 gwarantowana, 400 inwestycyjna, po opłatach 7+1
        po 196 zł na IKE i IKZE, dożycie 180 000 zł (125% wpłat części gwarantowanej)."""
        kp = O.kpp({"kpp": {"kwota": 800, "lata": 30}}, MANIFEST["ustawienia"])
        self.assertEqual((kp["podstawowa"], kp["inwestycyjna"], kp["oplaty"]), (400, 400, 8))
        self.assertEqual((kp["podzial"]["IKE"], kp["podzial"]["IKZE"], kp["podzial"]["Subkonto"]), (196, 196, 0))
        self.assertEqual((kp["gwarancja_proc"], kp["gwarantowana"]), (125, 180000))
        self.assertTrue(kp["zysk_szacunek"])
        self.assertEqual([s["stopa"] for s in kp["scenariusze"]], [2, 5, 8])
        self.assertLess(kp["scenariusze"][0]["wartosc"], kp["scenariusze"][2]["wartosc"])

    def test_kpp_ike_juz_jest_i_limity(self):
        st = MANIFEST["ustawienia"]
        kp = O.kpp({"kpp": {"kwota": 700, "lata": 20}, "ike_ma": True}, st)
        self.assertEqual((kp["gwarantowana"], kp["rachunki"]), (88200, ["IKZE"]))                 # plan Wolińskich: 105% × 84 000
        self.assertEqual((kp["podzial"]["IKZE"], kp["podzial"]["Subkonto"]), (342, 0))
        big = O.kpp({"kpp": {"kwota": 4000, "lata": 15}, "ike_ma": True}, st)
        self.assertEqual(big["podzial"]["IKZE"], 942)                                             # 11 304 zł / 12
        self.assertEqual(big["podzial"]["Subkonto"], round(2000 - 8 - 942, 2))
        both = O.kpp({"kpp": {"kwota": 600, "lata": 10, "zysk": 5000}, "ike_ma": True, "ikze_ma": True}, st)
        self.assertEqual((both["rachunki"], both["zysk_szacunek"], both["zysk"]), (["subkonto składek inwestycyjnych"], False, 5000))
        self.assertIsNone(O.kpp({"kpp": {}}, st))

    def test_rezerwa_i_cele(self):
        st = MANIFEST["ustawienia"]
        d = {"rezerwa_cel": 36200, "rezerwa_aktualna": 3468, "wydatki": 6035, "przeznaczam": {"rezerwa": 2500},
             "cele": [{"nazwa": "Auto", "kwota": 40000, "posiadane": 0, "miesiace": 36}], "majatek": [{"nazwa": "PPK", "kwota": 8737}]}
        rz = O.rezerwa(d)
        self.assertEqual((rz["brak"], rz["miesiecy"], rz["krotnosc"]), (32732, 14, 0.6))
        rows, tot = O.cele(d, st)
        self.assertEqual([r["nazwa"][:7] for r in rows], ["Budowa ", "Auto", "Zabezpi"])
        auto = rows[1]
        self.assertEqual((auto["oszczedzac"], auto["stopa"]), (1111, 3))
        self.assertLess(auto["inwestowac"], auto["oszczedzac"])
        self.assertEqual(rows[2]["posiadane"], 8737)                                              # PPK liczone do emerytury
        self.assertEqual(tot["roznica"], tot["oszczedzac"] - tot["inwestowac"])


class Karta(unittest.TestCase):
    def test_pola_kreatora(self):
        d = K.from_fields(FIELDS, TEXT)
        self.assertEqual(d["klient"], "Wojtek i Kasia")
        self.assertEqual([(o["imie"], o["wiek"]) for o in d["osoby"]], [("Wojtek", 24), ("Kasia", 27)])
        self.assertEqual((d["dochod"], d["wydatki"], d["saldo"], d["do_dyspozycji"]), (13770, 6035, 7735, 4500))
        self.assertEqual((d["rezerwa_aktualna"], d["rezerwa_cel"]), (3468, 36200))
        self.assertEqual(d["przeznaczam"], {"rezerwa": 2500, "zabezpieczenie": 600, "oszczednosci": 700, "inwestycje": 700})
        self.assertEqual(d["zabezpieczenie_cele"][0], {"osoba": "Wojtek", "zgon": 20000, "choroby": 462000, "uszczerbek": 462000})
        self.assertEqual(d["majatek"], [{"nazwa": "PPK", "kwota": 8737}, {"nazwa": "Obligacje skarbowe", "kwota": 500}])
        self.assertEqual([c["rodzaj"][:5] for c in d["cele_tekst"]], ["krótk", "krótk", "długo"])
        self.assertEqual(d["uwagi"], ["Dochód 13 770 zł, saldo +7 735 zł/msc (ok. 92,8 tys. zł rocznie).", "Rata 314 zł – jaki kredyt?"])
        self.assertNotIn("\r", d["polisy_posiadane"])

    def test_normalize_i_domyslne(self):
        st = MANIFEST["ustawienia"]
        d = K.normalize({"osoby": [{"imie": "Ala", "dochod": "5 000 zł"}], "wydatki_lista": [{"nazwa": "Dom", "kwota": "2000"}],
                         "przeznaczam": {"rezerwa": "500", "inwestycje": "300"}}, st)
        self.assertEqual((d["dochod"], d["wydatki"], d["saldo"], d["rezerwa_cel"], d["do_dyspozycji"]), (5000, 2000, 3000, 12000, 800))
        self.assertEqual((d["klient"], d["kpp"]["kwota"], d["kpp"]["lata"]), ("Ala", 300, 20))

    def test_karta_pdf_model_lokalny(self):
        """PDF bez pól Kreatora → cały tekst do lokalnego modelu (ctx.ask), wynik znormalizowany."""
        from reportlab.pdfgen import canvas
        tmp = Path(tempfile.mkdtemp())
        pdf = tmp / "karta.pdf"
        cv = canvas.Canvas(str(pdf))
        cv.drawString(50, 800, "ANALIZA FINANSOWA Jan Nowak dochody 8000 wydatki 5000 saldo 3000")
        cv.save()
        ctx = Ctx(tmp, {"Wyciągnij dane": {"osoby": [{"imie": "Jan", "nazwisko": "Nowak", "dochod": 8000}], "wydatki": 5000,
                                           "przeznaczam": {"rezerwa": 1000, "inwestycje": 500}}, "Na początek": {"list": "Janie, …"}})
        d = K.extract(ctx, pdf)
        self.assertEqual((d["klient"], d["saldo"], d["rezerwa_cel"], d["list"]), ("Jan", 3000, 30000, "Janie, …"))


class Oferty(unittest.TestCase):
    def test_lion_brick(self):
        items = OF.parse_lion_brick(xlsx_lb())
        self.assertEqual([i["nazwa"] for i in items], ["Wolnego 14 Katowice — lokal 213", "Kopydło 28 Wisła — lokal 1"])
        self.assertEqual((items[0]["cena"], items[0]["wynajem"], items[0]["zysk_proc"]), (232596, 1500, 7.74))
        self.assertIn("planowane oddanie 1.2.2027", items[0]["opis"])
        self.assertAlmostEqual(items[1]["zysk_proc"], 5.95)
        self.assertFalse(any("jb" in k.lower() or 150 in i.values() for i in items for k in i))  # JB (prowizja) nie trafia do katalogu

    def test_import_i_dopasowanie(self):
        ctx = Ctx(tempfile.mkdtemp())
        with contextlib.closing(M.con(ctx)) as c:
            self.assertEqual(OF.import_lion_brick(c, xlsx_lb(), M.now()), 2)
            self.assertEqual(OF.import_lion_brick(c, xlsx_lb(), M.now()), 2)                      # import zastępuje poprzedni
            self.assertEqual(c.execute("SELECT COUNT(*) FROM oferty WHERE aktywna=1").fetchone()[0], 2)
            OF.add_manual(c, {"nazwa": "Działka Harsz", "zrodlo": "rodzinne_inwestycje", "cena": "89 000", "rodzaj": "działka"}, M.now())
            self.assertEqual(OF.suggest(c, {"kapital_start": 0}), [])
            self.assertEqual([o["nazwa"] for o in OF.suggest(c, {"kapital_start": 100000})], ["Działka Harsz"])
            self.assertEqual(len(OF.suggest(c, {"kapital_start": 50000, "kredyt": True})), 3)
            with self.assertRaises(ValueError):
                OF.add_manual(c, {"nazwa": " "}, M.now())


class Prezentacja(unittest.TestCase):
    def test_caly_plan(self):
        from pptx import Presentation
        ctx = Ctx(tempfile.mkdtemp())
        dane = K.normalize(K.from_fields(FIELDS, TEXT), MANIFEST["ustawienia"])
        dane["cele"] = [{"nazwa": "Samochód", "kwota": 40000, "posiadane": 0, "miesiace": 36}]
        dane.update(test={"zdany": True, "poziom": "średnie ryzyko"}, kapital_start=50000)
        pid = M.new_plan(ctx, "Katarzyna i Wojciech")
        with contextlib.closing(M.con(ctx)) as c:
            OF.import_lion_brick(c, xlsx_lb(), M.now())
        dane["oferty_ids"] = ["1"]
        M.save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
        out = M.generate(ctx, pid)
        txt = "\n".join(sh.text_frame.text for s in Presentation(str(out)).slides for sh in s.shapes if sh.has_text_frame)
        tabs = "\n".join(c.text for s in Presentation(str(out)).slides for sh in s.shapes if sh.has_table
                         for r in sh.table.rows for c in r.cells)
        for want in ("PLAN FINANSOWY", "CO ROBIMY Z 4 500 ZŁ MIESIĘCZNIE", "36 200 zł", "VIENNA KAPITALNA PRZYSZŁOŚĆ PRO 700 ZŁ/MIES.",
                     "KĄSEK — CONSEQ", "średnie ryzyko", "PL.25.EFC.00188", "nie są gwarancją"):
            self.assertIn(want, txt)
        for want in ("Wolnego 14 Katowice — lokal 213", "88 200 zł", "IKZE", "Samochód"):
            self.assertIn(want, tabs)
        self.assertNotIn("SPIS TREŚCI\nSPIS", txt)
        self.assertEqual(M.get(ctx, pid)["status"], "plan")

    def test_bez_testu_bez_kaska(self):
        from pptx import Presentation
        ctx = Ctx(tempfile.mkdtemp())
        pid = M.new_plan(ctx, "Ala")
        out = M.generate(ctx, pid)
        txt = "\n".join(sh.text_frame.text for s in Presentation(str(out)).slides for sh in s.shapes if sh.has_text_frame)
        self.assertNotIn("KĄSEK", txt)
        self.assertNotIn("INWESTYCJE JEDNORAZOWE", txt)
        self.assertIn("PROPOZYCJA OCHRONY", txt)


class OfertaVienny(unittest.TestCase):
    def test_pdf_z_salsy(self):
        from reportlab.pdfgen import canvas
        from dodatki.plany import oferta_kpp as OK
        tmp = Path(tempfile.mkdtemp())
        pdf = tmp / "OFR-KALK-M1X.pdf"
        cv = canvas.Canvas(str(pdf))
        for n, line in enumerate(["Kapitalna Przyszłość Pro", "część gwarantowana 180 000,00 zł 400,00 zł / mc",
                                  "Świadczenie z tytułu dożycia 180 000,00 zł", "wariant M1X na okres 30 lat",
                                  "Składka łączna 800,00 zł miesięcznie", "Tabela z wysokością udziału w zysku"]):
            cv.drawString(40, 800 - 18 * n, line)
        cv.save()
        ctx = Ctx(tmp, {"Tabeli z wysokością": {"zysk_umiarkowany": "41 250"}})
        o = OK.read(ctx, pdf, tmp / "strony")
        self.assertEqual((o["skladka"], o["lata"], o["dozycie"], o["zysk_umiarkowany"]), (800, 30, 180000, 41250))
        self.assertTrue(o["strony"] and Path(o["strony"][0]).is_file())
        dane = OK.apply({}, o)
        kp = O.kpp(dane, MANIFEST["ustawienia"])
        self.assertEqual((kp["kwota"], kp["lata"], kp["zysk"], kp["zysk_szacunek"]), (800, 30, 41250, False))


class Panel(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        from dodatki.plany import web as W
        self.ctx = Ctx(tempfile.mkdtemp())
        self.who = {"id": "beata-klon", "name": "Beata Klon"}
        app = Flask("t")
        app.secret_key = "x"
        W.register(app, self.ctx, prefix="/plany", owner=lambda: (self.who["id"], self.who["name"]), admin=False)
        adm = Flask("a")
        adm.secret_key = "x"
        W.register(adm, self.ctx, prefix="/plany")
        self.app, self.adm = app.test_client(), adm.test_client()

    def tok(self, client, path="/plany"):
        return re.search(r'name="csrf" value="([^"]+)"', client.get(path).get_data(as_text=True)).group(1)

    def test_adept_tylko_swoje_i_bez_katalogu(self):
        t = self.tok(self.app)
        r = self.app.post("/plany/nowy", data={"csrf": t, "klient": "Kowalscy"})
        pid = int(r.headers["Location"].split("/plany/")[1].split("?")[0])
        row = M.get(self.ctx, pid)
        self.assertEqual((row["wlasciciel"], row["wlasciciel_nazwa"], row["status"]), ("beata-klon", "Beata Klon", "gotowy"))
        other = M.new_plan(self.ctx, "Andrzeja klient")
        self.assertEqual(self.app.get(f"/plany/{pid}").status_code, 200)
        self.assertEqual(self.app.get(f"/plany/{other}").status_code, 404)
        self.assertNotIn("Andrzeja klient", self.app.get("/plany").get_data(as_text=True))
        self.assertEqual(self.app.get("/plany/oferty").status_code, 404)
        self.assertIn("Andrzeja klient", self.adm.get("/plany").get_data(as_text=True))
        self.assertEqual(self.app.post(f"/plany/{pid}/zapisz", data={"klient": "x"}).status_code, 400)   # bez CSRF

    def test_formularz_i_generowanie(self):
        t = self.tok(self.app)
        pid = M.new_plan(self.ctx, "Kowalscy", owner="beata-klon", owner_name="Beata Klon")
        form = {"csrf": t, "klient": "Anna i Jan", "dochod": "10 000", "wydatki": "6 000", "rezerwa_aktualna": "1000",
                "rezerwa_cel": "36 000", "p_rezerwa": "1500", "p_zabezpieczenie": "400", "p_oszczednosci": "300", "p_inwestycje": "800",
                "osoby": "Anna; Kowalska; 30; nauczycielka; 4000\nJan; Kowalski; 32; kierowca; 6000",
                "cele": "Wesele; 30 000; 5 000; 18", "test_zdany": "1", "test_poziom": "wysokie ryzyko", "kpp_lata": "30",
                "ike_ma": "1", "generuj": "1"}
        r = self.app.post(f"/plany/{pid}/zapisz", data=form)
        self.assertIn("Prezentacja gotowa", r.headers["Location"].replace("%20", " ") if "%" not in r.headers["Location"] else
                      __import__("urllib.parse").parse.unquote(r.headers["Location"]))
        dane = json.loads(M.get(self.ctx, pid)["dane"])
        self.assertEqual((dane["do_dyspozycji"], dane["kpp"]["kwota"], dane["kpp"]["lata"]), (3000, 800, 30))
        self.assertEqual(dane["cele"][0], {"nazwa": "Wesele", "kwota": 30000, "posiadane": 5000, "miesiace": 18})
        self.assertEqual(dane["osoby"][1]["wiek"], 32)
        self.assertEqual(dane["test"], {"zdany": True, "poziom": "wysokie ryzyko"})
        html = self.app.get(f"/plany/{pid}").get_data(as_text=True)
        self.assertIn("IKZE", html)
        self.assertIn("Pobierz PPTX", html)
        r = self.app.get(f"/plany/{pid}/pobierz")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data.startswith(b"PK"))
        r.close()

    def test_karta_w_tle(self):
        from reportlab.pdfgen import canvas
        buf = io.BytesIO()
        cv = canvas.Canvas(buf)
        cv.drawString(50, 800, "ANALIZA FINANSOWA Jan Nowak dochody 8000 wydatki 5000")
        cv.save()
        t = self.tok(self.app)
        self.assertIn("PDF", __import__("urllib.parse").parse.unquote(self.app.post("/plany/nowy", data={
            "csrf": t, "karta": (io.BytesIO(b"not a pdf"), "x.pdf")}, content_type="multipart/form-data").headers["Location"]))
        r = self.app.post("/plany/nowy", data={"csrf": t, "karta": (io.BytesIO(buf.getvalue()), "karta.pdf")},
                          content_type="multipart/form-data")
        pid = int(r.headers["Location"].split("/plany/")[1].split("?")[0])
        self.assertEqual(M.get(self.ctx, pid)["status"], "czytam")
        self.assertIn("Czytam kartę", self.app.get(f"/plany/{pid}").get_data(as_text=True))
        M.read_card(self.ctx, pid)                                       # model nic nie zwrócił → formularz do uzupełnienia, z opisem
        row = M.get(self.ctx, pid)
        self.assertEqual(row["status"], "gotowy")
        self.assertIn("uzupełnij pola ręcznie", row["blad"])

    def test_katalog_ofert_andrzej(self):
        t = self.tok(self.adm, "/plany/oferty")
        r = self.adm.post("/plany/oferty", data={"csrf": t, "akcja": "lion_brick", "plik": (io.BytesIO(xlsx_lb()), "oferta.xlsx")},
                          content_type="multipart/form-data")
        self.assertIn("Wczytano 2", __import__("urllib.parse").parse.unquote(r.headers["Location"]))
        self.assertIn("Kopydło 28 Wisła — lokal 1", self.adm.get("/plany/oferty").get_data(as_text=True))


class ViennaLimit(unittest.TestCase):
    def test_uszczerbek_max_2x_zycie(self):
        from dodatki.kalkulacje import liczenie as L
        grid = [(100000, 200000, 300000), (100000, 200000, 250000), (200000, 100000, 100000), (50000, 0, 0)]
        self.assertEqual(L.vienna_limit(grid, {"vienna_tu_mnoznik": 2}),
                         [(100000, 200000, 200000), (200000, 100000, 100000), (50000, 0, 0)])
        self.assertEqual(L.vienna_limit(grid, {"vienna_tu_mnoznik": 0}), grid)


class Gwaranci(unittest.TestCase):
    def test_uprawnienie_plany(self):
        sys.path.insert(0, str(ROOT))
        from dodatki.gwaranci import rdzen as R
        self.assertTrue(R.can_plan({"uprawnienia": "kalkulator,plany"}))
        self.assertFalse(R.can_plan({"uprawnienia": "kalkulator"}))
        self.assertFalse(R.can_calc({"uprawnienia": "plany"}))


if __name__ == "__main__":
    unittest.main()
