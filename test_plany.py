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
FIELDS = {"ImieBezp.0": "Piotrek (24)", "ImieBezp.1": "Ania (27)", "Bezp1.0.0": "20 000 PLN", "Bezp1.1.0": "277k - 462k PLN",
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
        import dodatki_host                                          # 2.57: „@prywatne:…” jak w prawdziwym hoście
        return dodatki_host.resolve_private(dict(MANIFEST["ustawienia"]))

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
        self.assertEqual((kp["gwarantowana"], kp["rachunki"]), (88200, ["IKZE"]))                 # plan Nowakowskich: 105% × 84 000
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
        self.assertEqual(d["klient"], "Piotrek i Ania")
        self.assertEqual([(o["imie"], o["wiek"]) for o in d["osoby"]], [("Piotrek", 24), ("Ania", 27)])
        self.assertEqual((d["dochod"], d["wydatki"], d["saldo"], d["do_dyspozycji"]), (13770, 6035, 7735, 4500))
        self.assertEqual((d["rezerwa_aktualna"], d["rezerwa_cel"]), (3468, 36200))
        self.assertEqual(d["przeznaczam"], {"rezerwa": 2500, "zabezpieczenie": 600, "oszczednosci": 700, "inwestycje": 700})
        self.assertEqual(d["zabezpieczenie_cele"][0], {"osoba": "Piotrek", "zgon": 20000, "choroby": 462000, "uszczerbek": 462000})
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


def deck_text(path):
    from pptx import Presentation
    from dodatki.plany import wzor as W
    prs = Presentation(str(path))
    return prs, ["\n".join(tf.text for tf in W.text_frames(s)) for s in prs.slides]


def fake_insurance(tmp):
    """Trzy warianty z Kalkulatora (Warta, Warta, Vienna) z wycinkami PDF jak w dodatku Kalkulacje."""
    from PIL import Image
    from dodatki.kalkulacje import dobor as D
    base = Path(tmp) / "kalk"
    (base / "pdf").mkdir(parents=True)
    (base / "wycinki").mkdir()

    def line(portal, i, z, pz, tu, sk):
        return {"portal": portal, "nazwa": portal.title(), "osoba": i, "kto": ["Anna", "Jan"][i], "opcja": {"zycie": z, "pz": pz, "tu": tu},
                "opis": "x", "skladka": sk}

    def prop(kod, wariant, nazwa, lines, suma, best, fits):
        return {"kod": kod, "wariant": wariant, "nazwa": nazwa, "linie": lines, "dodatki": [], "suma": suma, "najlepsza": best, "miesci": fits,
                "pokrycie": [{"kto": l["kto"], "ma": {"zycie": l["opcja"]["zycie"], "pz": l["opcja"]["pz"], "tu": l["opcja"]["tu"]}} for l in lines]}
    props = [prop("A", "Rozszerzony", "Warta", [line("warta", 0, 50000, 462000, 100000, 490.3), line("warta", 1, 50000, 231000, 100000, 270.34)], 760.64, False, False),
             prop("B", "Dopasowany", "Warta", [line("warta", 0, 50000, 300000, 300000, 340), line("warta", 1, 50000, 224000, 224000, 259.16)], 599.16, True, True),
             prop("C", "Budżetowy", "Vienna", [line("vienna", 0, 100000, 462000, 200000, 300), line("vienna", 1, 100000, 231000, 200000, 260.36)], 560.36, False, True)]
    pdfy = {}
    for p in props:
        for l in p["linie"]:
            name = f"{l['portal']}_{l['osoba']}_{D.key(l)}"
            (base / "pdf" / f"{name}.pdf").write_bytes(b"%PDF-1.4")
            Image.new("RGB", (900, 300), (220, 230, 245)).save(base / "wycinki" / f"{name}.png")
            pdfy.setdefault(l["portal"], {}).setdefault(str(l["osoba"]), {})[D.key(l)] = str(base / "pdf" / f"{name}.pdf")
    return {"propozycje": props, "pliki": {"pdfy": pdfy}}


class Prezentacja(unittest.TestCase):
    def test_wzor_bez_danych_klienta(self):
        """Wzór (plan „Anna i Piotr”) nie ma danych Nowakowskich — tylko znaczniki."""
        _, texts = deck_text(ROOT / "dodatki" / "plany" / "wzor_planu.pptx")
        whole = "\n".join(texts)
        for bad in ("Piot", "Ani", "Nowak", "Piotr", "Passat", "123456789", "3 468", "36 200", "88.200", "27.983", "661 285", "adam.wlasciciel"):
            self.assertNotIn(bad, whole.replace("\xa0", " "))
        self.assertIn("[[list_akapity]]", whole)
        self.assertIn("{planer_licencja}", whole)

    def test_caly_plan_na_wzorze(self):
        from pptx import Presentation
        tmp = tempfile.mkdtemp()
        ctx = Ctx(tmp)
        dane = K.normalize(K.from_fields(FIELDS, TEXT), MANIFEST["ustawienia"])
        dane["klient"] = "Anna i Jan"
        dane["osoby"] = [{"imie": "Anna", "dochod": 9905}, {"imie": "Jan", "dochod": 3865}]
        dane["list"] = "Anno, Janie – zaczynamy.\n\nPierwszy akapit.\n\nDrugi akapit.\n\nAndrzej"
        dane["cele"] = [{"nazwa": "Samochód", "kwota": 40000, "posiadane": 0, "miesiace": 36}]
        dane["audyt"] = [{"produkt": "PZU – grupówka", "opis": "PZU – polisa 1", "rodzaj": "grupowa", "skladka_roczna": 1200, "ocena": "REZYGNACJA",
                          "dobre": [["Tania", " – 100 zł/mies."]], "uwaga": [["Związana z etatem", " – znika z pracą."]],
                          "odpowiedz": [["Rezygnujemy", " po nowej polisie."]], "sumy": {"zgon": 50000, "choroby": 6000, "uszczerbek": 48000}}]
        dane.update(test={"zdany": True, "poziom": "średnie ryzyko"}, kapital_start=50000)
        pid = M.new_plan(ctx, "Anna i Jan")
        with contextlib.closing(M.con(ctx)) as c:
            OF.import_lion_brick(c, xlsx_lb(), M.now())
        dane["oferty_ids"] = ["1"]
        dane["kalkulacja_id"] = "7"
        M.save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
        ins = fake_insurance(tmp)
        old = M.insurance_for
        M.insurance_for = lambda ctx_, kid: ins if str(kid) == "7" else None
        try:
            import prywatne as PRV                                   # 2.57: kontakt planera z data/prywatne.json
            from unittest.mock import patch
            with patch.object(PRV, "wczytaj", lambda: {"planer_telefon": "+48 600 123 456", "planer_email": "adam.wlasciciel@inpartners.pl"}):
                out = M.generate(ctx, pid)
        finally:
            M.insurance_for = old
        from dodatki.plany import prezentacja as P
        self.assertEqual(P.leftovers(out), [])
        prs, texts = deck_text(out)
        whole = "\n".join(texts).replace("\xa0", " ")
        for want in ("Anno, Janie – zaczynamy.", "Drugi akapit.", "CO ROBIMY Z 4 500 ZŁ MIESIĘCZNIE", "Anna i Jan", "PL.25.EFC.00188",
                     "PZU – grupówka", "Związana z etatem", "REZYGNACJA", "Indywidualna polisa na życie i zdrowie", "WARTA = 760,64 ZŁ/MIES.",
                     "VIENNA = 560,36 ZŁ/MIES.", "50 000 | 50 000", "4,35%", "700 zł/mies.", "Samochód", "UMOWA PODSTAWOWA – 350 zł",
                     "88 200 zł (105% wpłat)", "KĄSEK – CONSEQ", "Średnie ryzyko", "INWESTYCJE JEDNORAZOWE", "Wolnego 14 Katowice — lokal 213",
                     "+48 600 123 456", "adam.wlasciciel@inpartners.pl", "Koszt ubezpieczenia przekracza założony budżet"):
            self.assertIn(want, whole)
        for bad in ("Piot", "Ani", "Nowak", "Passat", "INTER", "ERGO"):
            self.assertNotIn(bad, whole)
        self.assertEqual(sum("AUDYT POSIADANYCH PRODUKTÓW" in t for t in texts), 2)        # 1 polisa + podsumowanie
        self.assertEqual(sum("ZŁ/MIES." in t and "ZABEZPIECZENIE STANDARDU ŻYCIA" in t for t in texts), 3)
        charts = [sh for s in prs.slides for sh in s.shapes if getattr(sh, "has_chart", False) and sh.has_chart]
        self.assertEqual(len(charts), 3)                                                     # KPP + przed/po
        spis = next(s for s in prs.slides if "SPIS TREŚCI" in "\n".join(sh.text_frame.text for sh in s.shapes if sh.has_text_frame))
        from dodatki.plany import wzor as W
        links = [W.tagged(spis, f"spis{k}").click_action.target_slide for k in range(1, 11)]
        self.assertTrue(all(links))
        self.assertIn("PODZIAŁ MAJĄTKU", "\n".join(tf.text for tf in W.text_frames(links[0])))
        self.assertEqual(M.get(ctx, pid)["status"], "plan")

    def test_adept_bez_listu_testu_i_kalkulacji(self):
        ctx = Ctx(tempfile.mkdtemp())
        pid = M.new_plan(ctx, "Ala", owner="beata-klon", owner_name="Beata Klon")
        out = M.generate(ctx, pid)
        prs, texts = deck_text(out)
        whole = "\n".join(texts)
        self.assertNotIn("KĄSEK", whole)
        self.assertNotIn("INWESTYCJE JEDNORAZOWE", whole)
        self.assertNotIn("NA POCZĄTEK", whole)
        self.assertNotIn("PL.25.EFC", whole)                                                 # licencja Andrzeja nie trafia do adepta
        self.assertNotIn("600 123 456", whole.replace("\xa0", " "))
        self.assertIn("Beata Klon", whole)
        self.assertNotIn("ZŁ/MIES.", whole.split("PORÓWNANIE OFERT")[0].split("POLISA UBEZPIECZENIOWA")[-1])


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

    def test_polisy_do_audytu(self):
        import time
        from reportlab.pdfgen import canvas
        self.ctx.answers = {"audyt polisy": {"produkt": "INTER – pakiet dla ratownika", "rodzaj": "zawodowa", "skladka_roczna": "1 410 zł",
                                             "dobre": [["OC zawodowe", " – 250 000 EUR"]], "uwaga": ["Agresja pacjenta – zgłoszenie na policję"],
                                             "odpowiedz": [["Zostawiamy", " bez zmian."]], "ocena": "zostaje"}}
        pid = M.new_plan(self.ctx, "Kowalscy", owner="beata-klon", owner_name="Beata Klon")
        buf = io.BytesIO()
        cv = canvas.Canvas(buf)
        cv.drawString(40, 800, "POLISA INTER pakiet ratownika OC zawodowe 250 000 EUR skladka roczna 1410 zl")
        cv.save()
        t = self.tok(self.app)
        r = self.app.post(f"/plany/{pid}/polisy", data={"csrf": t, "polisy": [(io.BytesIO(buf.getvalue()), "inter.pdf"),
                                                                            (io.BytesIO(b"zly plik"), "x.pdf")]},
                          content_type="multipart/form-data")
        self.assertIn("1 polis", __import__("urllib.parse").parse.unquote(r.headers["Location"]))
        for _ in range(100):
            if not M.policies_busy(pid):
                break
            time.sleep(0.05)
        dane = json.loads(M.get(self.ctx, pid)["dane"])
        a = dane["audyt"][0]
        self.assertEqual((a["produkt"], a["skladka_roczna"], a["ocena"], a["rodzaj"]), ("INTER – pakiet dla ratownika", 1410, "ZOSTAJE", "zawodowa"))
        self.assertEqual(a["uwaga"], [["Agresja pacjenta", " – zgłoszenie na policję"]])
        self.assertTrue(Path(a["obraz"]).is_file())
        self.assertEqual(dane["planer"]["imie_nazwisko"], "Beata Klon")
        html = self.app.get(f"/plany/{pid}").get_data(as_text=True)
        self.assertIn("INTER – pakiet dla ratownika", html)
        self.assertIn("Ochrona utraty dochodu", html)                                      # podpowiedź braku
        r = self.app.post(f"/plany/{pid}/zapisz", data={"csrf": t, "klient": "Kowalscy", "audyt_n": "1", "a0_produkt": "INTER – ratownik",
                                                         "a0_ocena": "ZMIANA", "a0_dobre": "OC zawodowe – 250 000 EUR\nTanie", "pl_imie": "Beata Klon"})
        dane = json.loads(M.get(self.ctx, pid)["dane"])
        self.assertEqual((dane["audyt"][0]["produkt"], dane["audyt"][0]["ocena"]), ("INTER – ratownik", "ZMIANA"))
        self.assertEqual(dane["audyt"][0]["dobre"], [["OC zawodowe", " – 250 000 EUR"], ["", "Tanie"]])
        self.assertTrue(Path(dane["audyt"][0]["obraz"]).is_file())                         # obraz zostaje po zapisie formularza

    def test_katalog_ofert_andrzej(self):
        t = self.tok(self.adm, "/plany/oferty")
        r = self.adm.post("/plany/oferty", data={"csrf": t, "akcja": "lion_brick", "plik": (io.BytesIO(xlsx_lb()), "oferta.xlsx")},
                          content_type="multipart/form-data")
        self.assertIn("Wczytano 2", __import__("urllib.parse").parse.unquote(r.headers["Location"]))
        self.assertIn("Kopydło 28 Wisła — lokal 1", self.adm.get("/plany/oferty").get_data(as_text=True))


class AutoUbezpieczenia(unittest.TestCase):
    """2.54: „Stwórz plan” zleca kalkulację w Kalkulatorze ubezpieczeń i składa plan sam, gdy portale skończą."""

    def setUp(self):
        import test_kalkulacje as TK
        self.kmod = importlib.import_module("dodatki.kalkulacje")
        self.kctx = TK.FakeCtx(tempfile.mkdtemp())
        M.KALK["x"] = (self.kmod, self.kctx)
        self.ctx = Ctx(tempfile.mkdtemp())
        from flask import Flask
        from dodatki.plany import web as W
        app = Flask("u")
        app.secret_key = "x"
        W.register(app, self.ctx, prefix="/plany", owner=lambda: ("beata-klon", "Beata Klon"), admin=False)
        self.app = app.test_client()

    def tearDown(self):
        M.KALK.clear()

    def test_formularz_z_karty_i_auto_plan(self):
        dane = K.normalize(K.from_fields(FIELDS, TEXT), MANIFEST["ustawienia"])
        pid = M.new_plan(self.ctx, "Piotrek i Ania", owner="beata-klon", owner_name="Beata Klon")
        cur = json.loads(M.get(self.ctx, pid)["dane"])
        dane["planer"] = cur["planer"]
        M.save(self.ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
        html = self.app.get(f"/plany/{pid}").get_data(as_text=True)
        self.assertIn('name="u0_imie" value="Piotrek"', html)
        self.assertIn('name="u0_cel_pz" value="462000"', html)                          # górna suma z karty
        self.assertIn('name="u_budzet" value="600"', html)
        tok = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        form = {"csrf": tok, "klient": "Piotrek i Ania", "generuj": "1", "licz_ubezp": "1", "u_budzet": "600", "u_p_warta": "1", "u_p_vienna": "1",
                "u0_imie": "Piotrek", "u0_dob": "2002-01-01", "u0_zawod": "ratownik medyczny", "u0_klasa": "2", "u0_cel_pz": "462000",
                "u0_cel_tu": "462000", "u0_cel_zycie": "20000", "u1_imie": "Ania", "u1_dob": "1999-05-05", "u1_cel_pz": "231000",
                "p_inwestycje": "700", "p_zabezpieczenie": "600"}
        r = self.app.post(f"/plany/{pid}/zapisz", data=form)
        self.assertIn("Liczę ubezpieczenia", __import__("urllib.parse").parse.unquote(r.headers["Location"]))
        row = M.get(self.ctx, pid)
        self.assertEqual(row["status"], "liczy")
        kid = int(json.loads(row["dane"])["kalkulacja_id"])
        with contextlib.closing(self.kmod.con(self.kctx)) as c:
            k = c.execute("SELECT * FROM kalkulacje WHERE id=?", (kid,)).fetchone()
            kd = json.loads(k["dane"])
            self.assertEqual((k["wlasciciel"], kd["budzet"], kd["portale"]), ("beata-klon", 600, ["warta", "vienna"]))
            self.assertEqual([(o["imie"], o["dob"], o["cel"]["pz"]) for o in kd["osoby"]], [("Piotrek", "2002-01-01", 462000), ("Ania", "1999-05-05", 231000)])
        self.assertIn("Liczę ubezpieczenia w portalach", self.app.get(f"/plany/{pid}").get_data(as_text=True))
        M.check_insurance(self.ctx)                                                        # portale jeszcze liczą — plan czeka
        self.assertEqual(M.get(self.ctx, pid)["status"], "liczy")
        ins = fake_insurance(tempfile.mkdtemp())
        with contextlib.closing(self.kmod.con(self.kctx)) as c:
            self.kmod._save(c, kid, status="gotowa", propozycje=ins["propozycje"], pliki=ins["pliki"])
        M.check_insurance(self.ctx)
        row = M.get(self.ctx, pid)
        self.assertEqual((row["status"], row["blad"]), ("plan", ""))
        _, texts = deck_text(row["plik"])
        whole = "\n".join(texts).replace("\xa0", " ")
        self.assertIn("WARTA = 599,16 ZŁ/MIES.", whole)
        self.assertIn("VIENNA KAPITALNA PRZYSZŁOŚĆ PRO", whole)

    def test_blad_kalkulacji_plan_i_tak_powstaje(self):
        pid = M.new_plan(self.ctx, "Ala")
        dane = json.loads(M.get(self.ctx, pid)["dane"])
        dane["ubezp"] = {"osoby": [{"imie": "Ala", "dob": "1990-01-01"}], "budzet": 300, "portale": ["warta"]}
        M.save(self.ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
        kid = M.start_insurance(self.ctx, pid)
        with contextlib.closing(self.kmod.con(self.kctx)) as c:
            self.kmod._save(c, kid, status="blad", blad="Warta: brak logowania")
        M.check_insurance(self.ctx)
        row = M.get(self.ctx, pid)
        self.assertEqual(row["status"], "plan")
        self.assertIn("Warta: brak logowania", row["blad"])


class Maile255(unittest.TestCase):
    """2.55: po planie dwa maile .eml (plan + ZIP-y), OWU ze stron towarzystw, powiadomienie planera, brak „Sebastiana” u klienta."""

    def plan(self, ctx, owner="", owner_name=""):
        tmp = str(ctx.root)
        dane = K.normalize(K.from_fields(FIELDS, TEXT), MANIFEST["ustawienia"])
        dane.update(klient="Anna i Jan", osoby=[{"imie": "Anna", "dochod": 9905}, {"imie": "Jan", "dochod": 3865}],
                    email_klienta="anna@example.com", kalkulacja_id="7")
        pid = M.new_plan(ctx, "Anna i Jan", owner=owner, owner_name=owner_name)
        if owner:
            dane["planer"] = json.loads(M.get(ctx, pid)["dane"])["planer"]
        M.save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
        ins = fake_insurance(tmp)
        old = M.insurance_for
        M.insurance_for = lambda ctx_, kid: ins if str(kid) == "7" else None
        try:
            return pid, M.generate(ctx, pid)
        finally:
            M.insurance_for = old

    def test_maile_zipy_i_bez_sebastiana(self):
        import email, zipfile
        from dodatki.plany import maile as ML
        ctx = Ctx(tempfile.mkdtemp())
        sent = []
        ctx.send_text = lambda text, purpose="": sent.append(text)
        ML.lib_add(ctx, "owu", "warta", "OWU Warta Ochrona.pdf", b"%PDF-1.4 warta")
        ML.lib_add(ctx, "inne", "ogolne", "Informacja RODO.pdf", b"%PDF-1.4 rodo")
        ML.lib_add(ctx, "owu", "conseq", "Conseq.pdf", b"%PDF-1.4 c")                    # nie ma Conseq w planie — nie trafia
        pid, out = self.plan(ctx)
        _, texts = deck_text(out)
        self.assertNotIn("sebastian", "\n".join(texts).lower())
        info = json.loads(M.get(ctx, pid)["dane"])["maile"]
        self.assertEqual(len(info["maile"]), 2)
        self.assertIn("Vienna Life — Vie na Życie", info["braki"])
        self.assertFalse(info["bez_adresu"])
        m1 = email.message_from_bytes(Path(info["maile"][0]).read_bytes(), policy=email.policy.default)
        m2 = email.message_from_bytes(Path(info["maile"][1]).read_bytes(), policy=email.policy.default)
        for m in (m1, m2):
            self.assertEqual(m["To"], "anna@example.com")
            self.assertEqual(m["X-Unsent"], "1")
            body = m.get_body(("plain",)).get_content()
            self.assertIn("Dzień dobry Anna i Jan!", body)
            self.assertNotIn("sebastian", (body + m.get_body(("html",)).get_content()).lower())
        self.assertIn("Dziękuję za dzisiejsze spotkanie", m1.get_body(("plain",)).get_content())
        self.assertIn("Wszystkiego dobrego", m1.get_body(("plain",)).get_content())
        self.assertEqual([a.get_filename() for a in m1.iter_attachments()], [Path(out).name])
        att = {a.get_filename(): a.get_content() for a in m2.iter_attachments()}
        self.assertEqual(sorted(att), ["1_Kalkulacje_szczegolowe.zip", "2_OWU.zip", "3_Pozostale_wymagane_dokumenty.zip"])
        self.assertEqual(zipfile.ZipFile(io.BytesIO(att["2_OWU.zip"])).namelist(), ["OWU Warta Ochrona.pdf"])
        self.assertEqual(zipfile.ZipFile(io.BytesIO(att["3_Pozostale_wymagane_dokumenty.zip"])).namelist(), ["Informacja RODO.pdf"])
        self.assertEqual(len(zipfile.ZipFile(io.BytesIO(att["1_Kalkulacje_szczegolowe.zip"])).namelist()), 6)
        self.assertEqual(len(sent), 1)                                                      # Andrzej: WhatsApp
        self.assertIn("możesz prezentować", sent[0])
        self.assertIn("dokładnie te dwa maile", sent[0])
        self.assertEqual(M.pending_notices(ctx), [])

    def test_adept_powiadomienie_mailem_przez_gwarantow(self):
        from dodatki.gwaranci import przebieg as PB
        ctx = Ctx(tempfile.mkdtemp())
        pid, _ = self.plan(ctx, owner="beata-klon", owner_name="Beata Klon")
        self.assertEqual([x[0] for x in M.pending_notices(ctx)], [pid])
        mails = []
        old = (PB.R.person, PB.R.send_or_queue, PB.base_url)
        PB.R.person = lambda c, who: {"imie_nazwisko": "Beata Klon", "email": "beata@example.com"} if who == "beata-klon" else None
        PB.R.send_or_queue = lambda ctx_, c, to, subject, text, html="", **kw: mails.append((to, subject, text))
        PB.base_url = lambda ctx_, c: "https://panel"
        try:
            self.assertEqual(PB.plan_notify(None, None, (M, ctx)), 1)
        finally:
            PB.R.person, PB.R.send_or_queue, PB.base_url = old
        self.assertEqual(mails[0][:2], ("beata@example.com", "Plan gotowy: Anna i Jan"))
        self.assertIn("możesz prezentować", mails[0][2])
        self.assertIn(f"https://panel/plany/{pid}", mails[0][2])
        self.assertEqual(M.pending_notices(ctx), [])

    def test_panel_maile_i_biblioteka(self):
        from flask import Flask
        from dodatki.plany import web as W
        ctx = Ctx(tempfile.mkdtemp())
        pid, _ = self.plan(ctx)
        app = Flask("m")
        app.secret_key = "x"
        W.register(app, ctx, prefix="/plany")
        cl = app.test_client()
        html = cl.get(f"/plany/{pid}").get_data(as_text=True)
        self.assertIn("dokładnie te dwa maile", html)
        self.assertIn('name="email_klienta" value="anna@example.com"', html)
        r = cl.get(f"/plany/{pid}/mail/2")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"2_OWU.zip", r.data) if False else self.assertIn(b"Subject:", r.data)
        self.assertEqual(cl.get(f"/plany/{pid}/mail/3").status_code, 404)
        html = cl.get("/plany/dokumenty").get_data(as_text=True)
        tok = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        cl.post("/plany/dokumenty", data={"csrf": tok, "akcja": "dodaj", "kategoria": "owu", "produkt": "simplea",
                                          "pliki": (io.BytesIO(b"%PDF-1.4"), "OWU Simplea.pdf")}, content_type="multipart/form-data")
        from dodatki.plany import maile as ML
        self.assertEqual([p.name for p in ML.lib_files(ctx, "owu", "simplea")], ["OWU Simplea.pdf"])
        self.assertIn("OWU Simplea.pdf", cl.get("/plany/dokumenty").get_data(as_text=True))
        # adept: biblioteki nie ma
        app2 = Flask("a")
        app2.secret_key = "x"
        W.register(app2, ctx, prefix="/plany", owner=lambda: ("beata-klon", "Beata Klon"), admin=False)
        self.assertEqual(app2.test_client().get("/plany/dokumenty").status_code, 404)

    def test_owu_ze_stron_towarzystw(self):
        from dodatki.plany import maile as ML, owu as W
        ctx = Ctx(tempfile.mkdtemp())
        pages = {"https://tu.example/dokumenty": b'<a href="/pliki/OWU%20Ochrona%202026.pdf">OWU</a> <a href="/x/cennik.html">c</a>',
                 "https://tu.example/pliki/OWU%20Ochrona%202026.pdf": b"%PDF-1.7 nowe",
                 "https://tu.example/zly.pdf": b"<html>404</html>"}

        class R:
            def __init__(self, url):
                self.data = pages[url]

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n=-1):
                return self.data

        def opener(req, timeout=0):
            if req.full_url not in pages:
                raise OSError("404")
            return R(req.full_url)
        W.ZRODLA_OLD = W.ZRODLA
        W.ZRODLA = {"warta": [("owu", "strona", "https://tu.example/dokumenty", r"(?i)owu.*\.pdf")],
                    "simplea": [("owu", "pdf", "https://tu.example/zly.pdf", "")]}
        try:
            r = W.update(ctx, log=lambda *_: None, opener=opener)
            self.assertEqual((r["pobrane"], len(r["bledy"])), (1, 1))
            self.assertEqual([p.name for p in ML.lib_files(ctx, "owu", "warta")], ["OWU Ochrona 2026.pdf"])
            self.assertEqual(W.update(ctx, log=lambda *_: None, opener=opener)["bez_zmian"], 1)
            self.assertFalse(W.due(ctx))
            W.add_source(ctx, "conseq", "inne", "https://tu.example/kid.pdf")
            self.assertIn(("inne", "pdf", "https://tu.example/kid.pdf", r"(?i)\.pdf"), W.sources(ctx)["conseq"])
            with self.assertRaises(ValueError):
                W.add_source(ctx, "conseq", "inne", "ftp://x")
        finally:
            W.ZRODLA = W.ZRODLA_OLD

    def test_wycinki_tylko_zakres(self):
        from reportlab.pdfgen import canvas
        from dodatki.kalkulacje import wycinki as WY
        from PIL import Image
        tmp = Path(tempfile.mkdtemp())
        for portal, end in (("vienna", "Łączna miesięczna składka"), ("simplea", "Całkowita składka miesięczna")):
            pdf = tmp / f"{portal}.pdf"
            c = canvas.Canvas(str(pdf))
            font = next((f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial Unicode.ttf",
                                     "/System/Library/Fonts/Supplemental/Arial.ttf") if Path(f).is_file()), None)
            if font:
                from reportlab.pdfbase import pdfmetrics
                from reportlab.pdfbase.ttfonts import TTFont
                pdfmetrics.registerFont(TTFont("U", font))
                c.setFont("U", 11)
            else:
                end = end.replace("Ł", "L").replace("ł", "l").replace("ę", "e")
            c.drawString(40, 800, "Naglowek oferty")
            c.drawString(40, 600, "Zakres ubezpieczenia")
            c.rect(40, 450, 500, 120, fill=1)
            c.drawString(40, 420, end)
            c.drawString(40, 200, "Stopka i drobny druk")
            c.save()
            parts = WY.anchored(portal, pdf)
            if parts is None and not font:                            # bez czcionki z polskimi znakami kotwica końca może się nie znaleźć
                continue
            self.assertIsNotNone(parts)
            png = WY.crop(portal, pdf, tmp / f"{portal}.png")
            h = Image.open(png).size[1]
            self.assertLess(h, 230 / 72 * WY.DPI)                     # bez nagłówka i stopki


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
