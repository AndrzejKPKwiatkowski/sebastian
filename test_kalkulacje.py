"""2.41/2.42: Kalkulacje ubezpieczeń — formularz z sumami z analizy → portale (atrapa) → 3 warianty (Rozszerzony, Dopasowany, Budżetowy) → PDF-y, wycinki, slajdy."""
import base64, contextlib, datetime as dt, io, json, tempfile, unittest, zipfile
from pathlib import Path

import dodatki.kalkulacje as M
from dodatki.kalkulacje import dobor as D, liczenie as L, przegladarka as PB, rdzen as R, wycinki as WY

MANIFEST = json.loads((Path(__file__).parent / "dodatki" / "kalkulacje" / "dodatek.json").read_text(encoding="utf-8"))
DZIS = dt.date(2026, 12, 3)


def pdf(pages=2, label="Kalkulacja"):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    for n in range(pages):
        c.drawString(72, 700, f"{label} — strona {n + 1}")
        c.rect(60, 200, 470, 400)
        c.showPage()
    c.save()
    return buf.getvalue()


def as_res(b):
    return {"ok": True, "status": 200, "b64": base64.b64encode(b).decode(), "typ": "application/pdf"}


class FakeCtx:
    def __init__(self, root, extra=None):
        self.root, self.sent, self.extra = Path(root), [], extra or {}
        self.manifest, self.id = MANIFEST, "kalkulacje"

    def folder(self):
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def settings(self):
        st = dict(MANIFEST["ustawienia"], warta_url="https://eagent.warta.pl/kalk", simplea_szablon="szablon-1")
        st.update(self.extra)
        return st

    def set_setting(self, k, v):
        self.extra[k] = v

    def send_text(self, text, purpose=""):
        self.sent.append(text)


VIENNA_KATALOG = [                                                               # 2.59: zmyślony katalog umów z rider-setup
    {"kod": "PZ", "nazwa": "Poważne zachorowanie", "limity": {"minSumAssured": 10000, "maxSumAssured": 500000},
     "warianty": [{"kod": "PZ_1", "nazwa": "Wariant A"}, {"kod": "PZ_2", "nazwa": "Wariant B"}, {"kod": "PZ_3", "nazwa": "TotalMed"}]},
    {"kod": "NZ", "nazwa": "Zdiagnozowanie nowotworu", "limity": {"maxSumAssured": 300000}, "warianty": [{"kod": "NZ_1", "nazwa": ""}]},
    {"kod": "TUNW", "nazwa": "Trwały uszczerbek NW", "warianty": [{"kod": "TUNW_1"}]},
    {"kod": "SZP", "nazwa": "Pobyt w szpitalu", "warianty": [{"kod": "SZP_1"}]},
]

class FakeDriver:
    """Udaje portale: składka rośnie z sumą życia i PZ; Warta wymaga przeładowania po zmianie osoby."""

    def __init__(self, fail=()):
        self.fail, self.calls, self.pid, self.vars, self.person = set(fail), [], None, {}, None
        self.captured = {"warta": {"calc": "111", "pageid": "222", "aid": "333"}}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def open(self, pid):
        if pid in self.fail:
            from dodatki.kalkulacje.przegladarka import PortalError
            raise PortalError(f"{pid}: portal nie odpowiada")
        self.pid = pid

    def reload(self, pid=None):
        self.calls.append(("reload", self.pid))

    def setvar(self, n, v, pid=None):
        self.vars[n] = v

    def screenshot(self, *a):
        pass

    def call(self, fn, *a, pid=None):
        self.calls.append((fn, a))
        age = lambda dob: 2026 - int(dob[-4:] if "-" in dob[:3] else dob[:4])  # noqa: E731
        if fn == "wzawod":
            return '[{"code":"P143","name":"monter","professionRiskClass":"2"}]' if "monter" in a[0] else "[]"
        if fn == "wperson":
            self.person = a
            return [200, 200]
        if fn == "wconf":
            c = a[0]
            price = round(c["life"] / 1000 * 0.4 + c["pz"] / 1000 * 1.1 + c["tu"] / 1000 * 0.3 + age(self.person[2]) * 0.5, 2)
            return {"razem": f"Wariant 1 99,00 zł Wariant 2 {str(price).replace('.', ',')}0 zł",
                    "wiersze": [{"nazwa": "Śmierć ubezpieczonego", "wl": True, "wartosc": str(c["life"]), "cena": "1,00 zł"}]}
        if fn == "wpdf":
            return as_res(pdf(2, "Warta"))
        if fn == "vkatalog":                                                     # 2.59: rider-setup (zmyślone nazwy)
            return {"katalog": VIENNA_KATALOG}
        if fn == "vcalc":
            p = a[0]
            pz = next(r["sum"] for r in p["riders"] if r["code"] == "PZ")
            tu = next((r["sum"] for r in p["riders"] if r["code"] == "TUNW"), 0)
            szp = next((r["sum"] for r in p["riders"] if r["code"] == "SZP"), 0)
            nz = next((r["sum"] for r in p["riders"] if r["code"] == "NZ"), 0)
            tot = round(p["life"] / 1000 * 0.35 + pz / 1000 * 0.6 + tu / 1000 * 0.35 + szp * 0.2 + age(p["dob"]) * 0.4, 2)
            nzp = round(nz / 1000 * 0.15, 2)
            dod = [{"kod": r["code"], "wariant": r.get("v") or "", "suma": r["sum"], "skladka": nzp if r["code"] == "NZ" else 1.0}
                   for r in p["riders"] if r["sum"]]
            return {"docId": "doc-1" if a[1] else None, "podstawowa": tot - 20, "dodatki": dod, "razem": round(tot + nzp, 2)}
        if fn == "vpdf":
            return as_res(pdf(2, "Vienna"))
        if fn == "scalc":
            return {"wiek": a[2], "razem": 30.0 if a[2] < 45 else 61.5, "wiersze": [{"kod": "FAM_1ACC", "skladka": 30, "suma": 60000}]}
        if fn == "srename":
            self.renamed = a
            return {"zmienione": [".Name"], "inne_teksty": []}
        if fn == "spdf":
            return as_res(pdf(1, "Simplea"))
        if fn == "lhjobs":
            return json.dumps({"JOB_LIST": [{"key": "PRACOWNIK_BIUROWY", "label": {"pl": "Pracownik biurowy"}},
                                            {"key": "MONTER_MECHANIK", "label": {"pl": "Monter mechanik"}}]})
        if fn == "lhlife":                                                        # jak w nagraniu Andrzeja (SquareLife)
            assert a[0]["dob"][4] == "-", "SquareLife: data rrrr-mm-dd"
            sums = [50000, 100000, 150000, 200000, 250000, 300000, 400000, 500000]
            if a[0]["sum"] < 50000:                                               # jak na żywo (09.12): poniżej minimum — pusta lista
                raise RuntimeError("Error: Leadenhall (życie): pusta odpowiedź (init 200, status 200) — odpowiedź: []")
            mies = round(a[0]["sum"] / 1000 * 0.1078, 2)
            err = ["MINIMUM_PREMIUM_REQUIREMENT"] if mies < 15 else []
            return {"mies": 0 if err else mies, "skladka": 0 if err else round(mies / 1.1, 2), "limit": a[0]["sum"], "okres": a[0]["years"],
                    "bledy": err, "sumy": sums, "okresy": list(range(1, 48))}
        raise AssertionError(fn)


FORM = {"klient": "Testowi", "budzet": "1000", "stale": "Warta Dom Komfort; 95",
        "o0_cel_pz": "100 000", "o0_cel_tu": "50000", "o0_cel_zycie": "200000", "o0_dodatkowe": "szpital 150/dzień; operacje 5000",
        "o1_cel_pz": "100000", "o1_cel_tu": "50000", "o1_cel_zycie": "150000",
        "o0_imie": "Paweł", "o0_nazwisko": "Testowy", "o0_dob": "01.01.1975", "o0_zawod": "monter mechanik", "o0_klasa": "3", "o0_lata": "15",
        "o0_dochod": "on", "o1_imie": "Maria", "o1_nazwisko": "Testowa", "o1_dob": "1987-01-01", "o1_zawod": "pracownik biurowy",
        "o1_klasa": "1", "o1_lata": "20", "o1_dochod": "on"}


class Form(unittest.TestCase):
    def test_form_people_dates_codes(self):
        d = M.parse_form(FORM, DZIS)
        a, b = d["osoby"]
        self.assertEqual((a["dob"], a["wiek"], a["lh_job"], a["lh_klasa"], a["warta_zawod"]), ("1975-01-01", 51, "FITTER", "KLASA_3", "P143"))
        self.assertEqual((b["wiek"], b["lh_job"], b["warta_zawod"], b["warta_klasa"]), (39, "ADMINISTRATIVE_EMPLOYEE", "P33", "1"))
        self.assertEqual(d["stale"], [{"nazwa": "Warta Dom Komfort", "kwota": 95.0}])
        self.assertEqual((d["budzet"], d["portale"]), (1000.0, list(R.PORTALE)))
        self.assertEqual(a["cel"], {"zycie": 200000, "pz": 100000, "tu": 50000})
        self.assertEqual(a["dodatkowe"][0], {"nazwa": "szpital", "kwota": 150, "jedn": "/dzień"})
        self.assertEqual(R.szpital(a, {}), 150)
        self.assertEqual(R.cele(dict(b, cel={}, kredyt=310000), MANIFEST["ustawienia"])["zycie"], 310000)   # bez celu: kredyt
        self.assertNotIn("l4", R.cele(b, MANIFEST["ustawienia"]))                  # 2.45: bez L4 — Leadenhall dokłada życie
        self.assertEqual(R.dmy(R.data_ur(a["dob"])), "01-01-1975")
        with self.assertRaises(ValueError):
            M.parse_form({"o0_imie": "X", "o0_dob": "jutro"})
        with self.assertRaises(ValueError):
            M.parse_form({"klient": "pusto"})

    def test_life_sums_from_loan(self):
        st = MANIFEST["ustawienia"]
        self.assertEqual(R.sumy_zycia({"kredyt": 400000}, st), [400000, 300000, 200000])
        self.assertEqual(R.sumy_zycia({"kredyt": 0}, st), [200000, 150000, 100000])
        self.assertEqual(R.pozycje("ERGO Hestia — Paweł; 180\nbez kwoty\nDom 95 zł"), [{"nazwa": "ERGO Hestia — Paweł", "kwota": 180.0},
                                                                                       {"nazwa": "Dom", "kwota": 95.0}])

    def test_warta_price_and_code(self):
        self.assertEqual(L.warta_price({"razem": "Wariant 1 99,00 zł Wariant 2 1 234,50 zł", "wiersze": []})[0], 1234.5)
        self.assertEqual(L.warta_price({"razem": "Wariant 1 99,00 zł Wariant 2 160,50 zł", "wiersze": []})[0], 160.5)
        self.assertEqual(L.warta_price({"razem": "", "wiersze": [{"cena": "40,00 zł"}, {"cena": "12,30 zł"}]})[0], 52.3)
        roczna = {"razem": "Wariant 1 99,00 zł Wariant 2 2 134,52 zł", "czestotliwosc": "roczna ANNUAL",
                  "wiersze": [{"nazwa": "Częstotliwość płatności składki", "wartosc": "string:ROCZNA", "cena": ""}]}
        self.assertEqual(L.warta_price(roczna)[0], 177.88)                       # 2.45: składka roczna z szablonu → miesięczna
        self.assertEqual(L.warta_price(roczna)[2], 12)
        self.assertEqual(L.warta_divider({"czestotliwosc": "kwartalna"}), 3)
        prawdziwa = {"razem": " - Ubezpieczony 1 78,26 zł 2 148,82 zł +DODAJ duplikuj 1 78,26 zł mies",   # z eAgenta (04.12.2026)
                     "czestotliwosc": "", "wiersze": [{"nazwa": "Śmierć ubezpieczonego", "cena": "54,71 zł"}]}
        self.assertEqual(L.warta_price(prawdziwa)[:3:2], (148.82, 1))           # 2.45.1: „2 148,82” to wariant 2 = 148,82 zł/mies.
        self.assertEqual(R.guid("https://agent.mojasimplea.pl/cover-adjust?id=0774c219-ed9c-4803-bc69-2ea7e52669b9"),
                         "0774c219-ed9c-4803-bc69-2ea7e52669b9")
        self.assertEqual(L.warta_divider({"czestotliwosc": "miesięczna MONTHLY"}), 1)
        self.assertEqual(L.warta_code('[{"code":"P77","riskClass":"3"}]', ("P33", "1")), ("P77", "3", True))
        self.assertEqual(L.warta_code("[]", ("P33", "1")), ("P33", "1", False))
        self.assertEqual(L.options_grid([100000, 200000], [30000, 50000], [50000])[:3],
                         [(200000, 50000, 50000), (200000, 30000, 50000), (100000, 50000, 50000)])
        p = R.osoba({"imie": "A", "dob": "1980-01-01", "cel_pz": "100000", "cel_tu": "50000", "cel_zycie": "200000"})
        g = L.grid_for(p, MANIFEST["ustawienia"])
        self.assertEqual(len(g), 18)                                                             # 2 × 3 × 3 poziomy
        self.assertEqual(g[0], (200000, 130000, 70000))                                           # 130 % dla Rozszerzonego


def wyniki_fixed():
    """Jan (0): Vienna tańsza; Anna (1): Warta tańsza. Cele: choroby 100k, uszczerbek 50k, życie 200k. Leadenhall: dokładka na życie."""
    def grid(base, k):
        return [{"zycie": l, "pz": z, "tu": u, "lata": 15, "skladka": round(base + l / 1000 * 0.3 * k + z / 1000 * 0.9 * k + u / 1000 * 0.5 * k, 2)}
                for l in (200000, 120000) for z in (130000, 100000, 60000) for u in (70000, 50000, 30000)]
    lh = lambda m: {"opcje": [{"zycie": 200000, "lata": 20, "skladka": 22 * m},  # noqa: E731
                              {"zycie": 100000, "lata": 20, "skladka": 15 * m}]}
    return {"warta": {"status": "ok", "osoby": {"0": {"opcje": grid(30, 1.2)}, "1": {"opcje": grid(20, 0.8)}}},
            "vienna": {"status": "ok", "osoby": {"0": {"opcje": grid(25, 0.9)}, "1": {"opcje": grid(25, 1.1)}}},
            "simplea": {"status": "ok", "osoby": {"0": {"opcje": [{"skladka": 43}]}, "1": {"opcje": [{"skladka": 43}]}}},
            "leadenhall": {"status": "ok", "osoby": {"0": lh(1), "1": lh(0.8)}}}


CEL = {"zycie": 200000, "pz": 100000, "tu": 50000}
ST = dict(MANIFEST["ustawienia"], simplea_tu=50000, simplea_zycie=20000)


class Selection(unittest.TestCase):
    dane = {"klient": "X", "budzet": 600, "stale": [{"nazwa": "Dom", "kwota": 50}],
            "osoby": [{"imie": "Jan", "nazwisko": "T", "wiek": 40, "dochod": True, "cel": CEL},
                      {"imie": "Anna", "nazwisko": "T", "wiek": 38, "dochod": True, "cel": CEL}]}

    def test_three_variants_rozszerzony_dopasowany_budzetowy(self):
        p1, p2, p3 = D.build(dict(self.dane, budzet=350), wyniki_fixed(), ST)
        self.assertEqual([p["wariant"] for p in (p1, p2, p3)], ["Rozszerzony", "Dopasowany", "Budżetowy"])
        self.assertTrue(p2["najlepsza"] and not p1["najlepsza"] and not p3["najlepsza"])
        self.assertTrue(p2["miesci"] and p2["suma"] <= 350)
        self.assertTrue(350 < p1["suma"] <= 50 + 300 * 1.2 + 0.01)               # nieco ponad budżet, ale lepszy
        self.assertGreater(p1["procent"], p2["procent"])
        self.assertLess(p3["suma"], p2["suma"])
        self.assertGreaterEqual(p2["procent"], p3["procent"])

    def test_mixes_insurers_per_person(self):
        dane = dict(self.dane, budzet=5000)
        p2 = D.build(dane, wyniki_fixed(), ST)[1]
        base = {l["osoba"]: l["portal"] for l in p2["linie"] if l["portal"] in ("warta", "vienna")}
        self.assertEqual(base, {0: "vienna", 1: "warta"})                         # każdej osobie to, co u niej tańsze
        self.assertEqual(p2["nazwa"], "Warta + Vie na Życie + Leadenhall")
        self.assertTrue(p2["pelne"] and p2["procent"] == 100)
        p1 = D.build(dane, wyniki_fixed(), ST)[0]
        self.assertGreater(p1["suma"], p2["suma"])                                  # Rozszerzony: sumy ponad analizę
        self.assertIn("nadal w budżecie", p1["sens"])
        self.assertTrue(any(l["opcja"].get("pz", 0) > 100000 for l in p1["linie"]))
        for l in p2["linie"]:
            self.assertIn(l["portal"], ("warta", "vienna", "simplea", "leadenhall"))
        self.assertTrue(all(len(D.key(l).split("_")) == 3 for l in p2["linie"] if l["portal"] in ("warta", "vienna")))

    def test_simplea_used_when_it_covers_uszczerbek_cheaper(self):
        w = wyniki_fixed()
        p = D.build(dict(self.dane, budzet=300), w, ST)[1]
        cov = {c["osoba"]: c for c in p["pokrycie"]}
        self.assertTrue(all(c["ma"]["pz"] > 0 for c in cov.values()))              # choroby u każdego
        self.assertEqual(L.simplea_cover_rows([{"kod": "FAM_1DTH", "suma": 20000}, {"kod": "FAM_1ACC", "suma": 60000}, {"kod": "FAM_1ASSIST"}]),
                         {"zycie": 20000, "pz": 0, "tu": 60000})
        self.assertEqual(D.simplea_cover(ST, {"pokrycie": {"tu": 70000}})["tu"], 70000)    # z portalu ma pierwszeństwo
        cheap = wyniki_fixed()
        for k in ("0", "1"):
            cheap["simplea"]["osoby"][k]["opcje"] = [{"skladka": 5, "pokrycie": {"tu": 50000, "zycie": 0, "pz": 0}}]
        props = D.build(dict(self.dane, budzet=250), cheap, ST)
        self.assertTrue(any(l["portal"] == "simplea" for q in props for l in q["linie"]))   # tani uszczerbek z Simplei wchodzi
        st0 = dict(ST, simplea_tu=0, simplea_zycie=0)
        self.assertFalse(any(l["portal"] == "simplea" for q in D.build(self.dane, w, st0) for l in q["linie"]))  # nic nie daje → nie dokładamy

    def test_missing_portal_marked(self):
        w = wyniki_fixed()
        w["warta"] = {"status": "blad", "osoby": {}, "komunikat": "x"}
        props = D.build(dict(self.dane, osoby=[self.dane["osoby"][0]]), w, ST)
        self.assertIn("Warta Ochrona", props[1]["brak"])
        self.assertFalse(any(l["portal"] == "warta" for p in props for l in p["linie"]))

    def test_leadenhall_life_topup_when_cheaper(self):
        """2.45: Leadenhall SquareLife dokłada życie — gdy tańsze niż wyższa suma życia w Warcie/Vienna, wchodzi do wariantu."""
        w = wyniki_fixed()
        for k in ("0", "1"):
            w["leadenhall"]["osoby"][k]["opcje"] = [{"zycie": 100000, "lata": 20, "skladka": 4.0}]
        p2 = D.build(dict(self.dane, budzet=5000), w, ST)[1]
        lh = [l for l in p2["linie"] if l["portal"] == "leadenhall"]
        self.assertTrue(lh)
        self.assertIn("życie", lh[0]["opis"])
        for c in p2["pokrycie"]:
            self.assertGreaterEqual(c["ma"]["zycie"], 200000)


def KR(x):
    return D.KROTKO[x]


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.ctx = FakeCtx(tempfile.mkdtemp())
        self.kid = M.new_job(self.ctx, M.parse_form(FORM, DZIS))

    def test_rynek_konkurencja(self):
        """2.45.10 — rekomendacja wobec drugiego towarzystwa: w propozycji, na slajdzie i w panelu; Simplea z nazwą klienta."""
        import glob
        from pptx import Presentation
        drv = FakeDriver()
        props = M.run(self.ctx, self.kid, driver=lambda: drv)
        best = props[1]
        self.assertTrue(best["rynek"])
        for r in best["rynek"]:
            self.assertTrue(r["inne"])
            base = [x for x in ("warta", "vienna") if KR(x) in r["wybrane"]["nazwa"]]
            for x in r["inne"]:
                self.assertTrue(x["uwaga"])
                self.assertNotIn(x["portal"], base)
        prs = Presentation(glob.glob(str(self.ctx.root) + "/**/Slajdy_*.pptx", recursive=True)[0])
        text = " ".join(sh.text_frame.text for sl in prs.slides for sh in sl.shapes if sh.has_text_frame)
        self.assertIn("PORÓWNANIE RYNKU", text)
        self.assertIn(drv.renamed[1], drv.renamed[0])                       # Simplea: nazwa kalkulacji z imieniem bieżącej osoby

    def test_slides_combine_policies_on_one_slide(self):
        """2.45.6 — kilka polis jednej osoby w wariancie: wycinki na jednym slajdzie obok siebie."""
        import glob
        from pptx import Presentation
        M.run(self.ctx, self.kid, driver=lambda: FakeDriver())
        prs = Presentation(glob.glob(str(self.ctx.root) + "/**/Slajdy_*.pptx", recursive=True)[0])
        titles = [" ".join(sh.text_frame.text for sh in sl.shapes if sh.has_text_frame) for sl in prs.slides]
        combo = [t for t in titles if "WARIANT ROZSZERZONY - VIE NA ŻYCIE + SIMPLEA" in t and "łącznie" in t]
        self.assertTrue(combo)
        sl = prs.slides[titles.index(combo[0])]
        self.assertGreaterEqual(sum(1 for sh in sl.shapes if sh.shape_type == 13), 2)          # dwa wycinki (obrazy) na slajdzie

    def test_full_run_makes_proposals_pdfs_crops_slides(self):
        drv = FakeDriver()
        props = M.run(self.ctx, self.kid, driver=lambda: drv)
        self.assertEqual(len(props), 3)
        best = [p for p in props if p["najlepsza"]]
        self.assertEqual(len(best), 1)
        self.assertTrue(all(p["suma"] <= 1000.01 for p in props if p["miesci"]))
        self.assertEqual([p["wariant"] for p in props], ["Rozszerzony", "Dopasowany", "Budżetowy"])
        self.assertTrue(props[1]["najlepsza"])
        vc = [c[1][0] for c in drv.calls if c[0] == "vcalc"]
        self.assertTrue(any(r["code"] == "SZP" and r["sum"] == 150 for r in vc[0]["riders"]))   # szpital z dodatkowych ryzyk Pawła
        self.assertEqual(sorted({r["sum"] for v in vc for r in v["riders"] if r["code"] == "PZ"}), [60000, 100000, 130000])
        names = [c[0] for c in drv.calls]
        self.assertIn("reload", names)                                          # Warta: przeładowanie po zmianie osoby
        self.assertEqual(drv.vars["__wcfg"]["page"], "/life/api/rest/polon/page/111/222/action/variants/VIEW?aid=333")
        self.assertTrue(any(c[0] == "wzawod" for c in drv.calls))
        wp = [c[1] for c in drv.calls if c[0] == "wperson"]
        self.assertEqual(wp[0][2:], ("01-01-1975", "P143", "2"))                  # kod ze słownika Warty, data dd-mm-rrrr
        with contextlib.closing(M.con(self.ctx)) as c:
            row = c.execute("SELECT * FROM kalkulacje WHERE id=?", (self.kid,)).fetchone()
        self.assertEqual(row["status"], "gotowa")
        files = json.loads(row["pliki"])
        self.assertTrue(Path(files["pptx"]).exists() and Path(files["zip"]).exists())
        self.assertTrue(files["wycinki"])
        pdfs = [p for per in files["pdfy"].values() for f in per.values() for p in f.values()]
        self.assertTrue(any("_Testowy_Pawel_51" in p for p in pdfs))
        self.assertTrue(any(c[0] == "scalc" for c in drv.calls))
        if any(l["portal"] == "simplea" for p in props for l in p["linie"]):
            self.assertTrue(any("Simplea_" in p for p in pdfs))
        with zipfile.ZipFile(files["zip"]) as z:
            n = z.namelist()
        self.assertTrue(any(x.startswith("PDF/") for x in n) and any(x.startswith("wycinki/") for x in n) and any(x.endswith(".pptx") for x in n))
        from pptx import Presentation
        prs = Presentation(files["pptx"])
        texts = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
        self.assertIn("REKOMENDACJA", texts)
        self.assertIn("WARIANT DOPASOWANY", texts)
        self.assertIn("z analizy", texts.replace("\n", " ") + " ".join(c.text for s in prs.slides for sh in s.shapes if sh.has_table
                                                                      for r in sh.table.rows for c in r.cells))
        self.assertIn("operacje 5000", texts)
        self.assertRegex(texts, r"(WARTA OCHRONA|VIE NA ŻYCIE) - KALKULACJA")
        self.assertIn("Montserrat", {r.font.name for s in prs.slides for sh in s.shapes if sh.has_text_frame for pp in sh.text_frame.paragraphs for r in pp.runs})
        self.assertEqual(prs.slide_width, 9144000)                              # 16:9 jak „Audyt Ubezpieczeń”
        self.assertGreaterEqual(len(prs.slides), 6)
        self.assertTrue(self.ctx.sent and "rekomenduję" in self.ctx.sent[0])

    def test_one_portal_down_others_still_counted(self):
        M.run(self.ctx, self.kid, driver=lambda: FakeDriver(fail={"vienna"}))
        with contextlib.closing(M.con(self.ctx)) as c:
            row = c.execute("SELECT * FROM kalkulacje WHERE id=?", (self.kid,)).fetchone()
        self.assertEqual(row["status"], "czesciowo")
        self.assertIn("Vienna", row["blad"])
        w = json.loads(row["wyniki"])
        self.assertEqual((w["warta"]["status"], w["vienna"]["status"]), ("ok", "blad"))

    def test_budget_change_recomputes_without_portals(self):
        M.run(self.ctx, self.kid, driver=lambda: FakeDriver())
        with contextlib.closing(M.con(self.ctx)) as c:
            dane = json.loads(c.execute("SELECT dane FROM kalkulacje WHERE id=?", (self.kid,)).fetchone()[0])
            dane["budzet"] = 1500
            M._save(c, self.kid, dane=dane)
        props = M.recompute(self.ctx, self.kid)
        self.assertTrue(all(p["budzet"] == 1500 for p in props))
        self.assertGreaterEqual(props[1]["procent"], 90)


class Crops(unittest.TestCase):
    def test_crop_boxes_from_pdf(self):
        d = Path(tempfile.mkdtemp())
        for portal, pages in (("warta", 2), ("vienna", 2), ("simplea", 1)):
            (d / f"{portal}.pdf").write_bytes(pdf(pages))
            out = WY.crop(portal, d / f"{portal}.pdf", d / f"{portal}.png")
            from PIL import Image
            with Image.open(out) as im:
                w, h = im.size
            s = WY.DPI / 110
            if portal == "warta":
                self.assertEqual((w, h), (int(512 * s) - int(74 * s) + int(882 * s) - int(694 * s), int(895 * s) - int(538 * s)))
            elif portal == "simplea":
                self.assertEqual(w, int(860 * s) - int(50 * s))
        (d / "short.pdf").write_bytes(pdf(1))
        self.assertIsNotNone(WY.crop("vienna", d / "short.pdf", d / "v1.png"))   # brak 2. strony → sama 1. część
        self.assertIsNone(WY.crop("leadenhall", d / "short.pdf", d / "x.png"))


class Panel(unittest.TestCase):
    def setUp(self):
        from flask import Flask
        import dodatki.kalkulacje.web as WEB
        self.ctx = FakeCtx(tempfile.mkdtemp())
        app = Flask(__name__)
        app.secret_key = "t"
        import sys
        sys.modules.setdefault("dodatki.kalkulacje", M)
        WEB.register(app, self.ctx)
        self.c = app.test_client()

    def test_form_detail_files_settings(self):
        r = self.c.get("/kalkulacje")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Licz we wszystkich portalach", r.get_data(as_text=True))
        r = self.c.post("/kalkulacje/nowa", data=FORM)
        self.assertEqual(r.status_code, 302)
        kid = int(r.headers["Location"].split("/kalkulacje/")[1].split("?")[0])
        M.run(self.ctx, kid, driver=lambda: FakeDriver())
        page = self.c.get(f"/kalkulacje/{kid}").get_data(as_text=True)
        self.assertIn("REKOMENDACJA", page)
        self.assertIn("Slajdy PPTX", page)
        self.assertEqual(self.c.get(f"/kalkulacje/{kid}/plik/wynik/Slajdy_Testowi.pptx").status_code, 200)
        self.assertEqual(self.c.get(f"/kalkulacje/{kid}/plik/pdf/../../../kalkulacje.sqlite3").status_code, 404)
        r = self.c.post(f"/kalkulacje/{kid}/budzet", data={"budzet": "800", "stale": "Dom; 95"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.c.get("/kalkulacje?z=%d" % kid).status_code, 200)
        self.assertEqual(self.c.get("/kalkulacje/ustawienia").status_code, 200)
        self.c.post("/kalkulacje/ustawienia", data={"simplea_szablon": "abc", "cel_pz": "120 000", "okno_przegladarki": ""})
        self.assertEqual((self.ctx.extra["simplea_szablon"], self.ctx.extra["cel_pz"], self.ctx.extra["okno_przegladarki"]), ("abc", "120000", "nie"))
        self.assertIn("Importuj slajdy", page)


class Wiring(unittest.TestCase):
    def test_one_kalkulacje_tile_and_only_andrzej_panel(self):
        from unittest.mock import patch
        import centrum
        with patch.object(centrum, "cfg", lambda: {"sebastian": "https://mac.ts.net:8765/", "rekrutacja": "http://x:8790"}):
            tiles = centrum.kafelki()
        k = [t for t in tiles if t["id"] == "kalkulacje"]
        self.assertEqual(len(k), 1)
        self.assertEqual(k[0]["url"], "https://mac.ts.net:8765/kalkulacje")
        src = (Path(__file__).parent / "sebastian.py").read_text(encoding="utf-8")
        self.assertIn("register_web(app,'kalkulacje'", src)
        for js in ("warta", "vienna", "simplea", "leadenhall"):
            body = (Path(__file__).parent / "dodatki" / "kalkulacje" / "skrypty" / f"{js}.js").read_text(encoding="utf-8")
            self.assertNotRegex(body, r"(?i)wniosek['\"]|/submit|/sign|podpis")


if __name__ == "__main__":
    unittest.main()


class ViennaSalsaBrowser(unittest.TestCase):
    """2.43.3/2.43.4: Salsa przez pulpit vLife: kafelek „Salsa” (nowa karta) → ekran wyboru → drugi przycisk (logowanie
    standardowe) → login i hasło Vienny → kalkulator."""

    def test_goes_from_vlife_dashboard_to_salsa(self):
        try:
            import playwright.sync_api  # noqa: F401
        except ImportError:
            self.skipTest("brak Playwright")
        state = {"salsa": False}

        def route(r):
            u = r.request.url
            if "vlife.viennalife.pl" in u:
                body = ("<html><body><h2>Mój pulpit</h2><input placeholder='wyszukaj klienta lub umowę'>"
                        "<a href='https://salsa.viennalife.pl/salsa/sso?t=1' target='_blank'>Salsa</a></body></html>")
            elif "/salsa/sso" in u:                                               # ekran wyboru: dwa różowe przyciski
                body = ("<html><body><h1>Salsa</h1><a href='https://salsa.viennalife.pl/salsa/vlife'>Zaloguj przez vLife</a>"
                        "<a href='https://salsa.viennalife.pl/salsa/std'>Zaloguj się</a></body></html>")
            elif "/salsa/vlife" in u:
                body = "<html><body>Błąd SSO — spróbuj ponownie</body></html>"
            elif "/salsa/std" in u:
                body = ("<html><body><form method='post' action='https://salsa.viennalife.pl/salsa/wejdz'><input type='text' name='u'>"
                        "<input type='password' name='p'><button type='submit'>Zaloguj</button></form></body></html>")
            elif "/salsa/wejdz" in u:
                state["salsa"] = r.request.post_data == "u=agent7&p=Tajne%211"
                return r.fulfill(status=302, headers={"Location": "https://salsa.viennalife.pl/salsa/home"})
            elif "salsa.viennalife.pl" in u:
                body = ("<html><body>Salsa — kalkulator · Wyloguj</body></html>" if state["salsa"] else
                        "<html><body><a href='https://salsa.viennalife.pl/salsa/sso'>Zaloguj</a></body></html>")
            else:
                body = "<html><body></body></html>"
            r.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)

        with tempfile.TemporaryDirectory() as d:
            ctx = FakeCtx(Path(d))
            try:
                drv = PB.Driver(ctx, {"vienna": "https://salsa.viennalife.pl/salsa/calculation"}, visible=False, log=lambda m: None)
                drv.__enter__()
            except Exception as e:
                self.skipTest(f"brak przeglądarki ({type(e).__name__})")
            try:
                orig = drv._browser

                def browser(pid):
                    b = orig(pid)
                    b.route("**/*", route)
                    return b
                drv._browser = browser
                drv._creds = lambda pid: ("agent7", "Tajne!1")                       # bez Pęku kluczy w testach
                drv.inject = lambda pid=None: None
                page = drv.open("vienna")
                self.assertIn("salsa.viennalife.pl/salsa/calculation", page.url)
                self.assertTrue(state["salsa"])
                self.assertIs(drv.pages["vienna"], page)
            finally:
                drv.__exit__(None, None, None)


class SimpleaScript(unittest.TestCase):
    """2.45: skrypt Simplei w prawdziwej przeglądarce — token pojawia się chwilę po zalogowaniu (wcześniej: „reading '0'”)."""

    def test_waits_for_token_and_reads_template(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("brak Playwright")
        model = {"Participants": [{"Identification": {"BirthDt": "1975-01-01", "CurrentAge": 51}}],
                 "InsuredPersons": [{"SuggestedInsurance": {"ProtectionGroups": [
                     {"RiderCategoryCode": "FAM_1DTH", "PremiumChosenTotal": {"Frequency": 53.3, "Monthly": 53.3},
                      "SuggestedProtections": [{"SumInsuredDetail": {"SumInsured": 100000}}]},
                     {"RiderCategoryCode": "FAM_1ACC", "PremiumChosenTotal": {"Frequency": 0}}]}}]}
        seen = []

        def route(r):
            u, tok = r.request.url, r.request.headers.get("x-simplea-auth-token")
            seen.append((u.rsplit("/", 1)[-1], tok))
            if "model-data/load" in u:
                body = json.dumps(model) if tok and tok != "null" else json.dumps({"Message": "Unauthorized"})
            elif "recalculate" in u:
                m = json.loads(json.loads(r.request.post_data)["jsonOnlineModel"])
                body = json.dumps(m)
            else:
                body = ("<html><body><script>setTimeout(() => localStorage.setItem('token', 'T1'), 1200)</script></body></html>")
                return r.fulfill(status=200, content_type="text/html", body=body)
            r.fulfill(status=200, content_type="application/json", body=body)

        try:
            pw = sync_playwright().start()
            try:
                br = pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                br = pw.chromium.launch(headless=True)
        except Exception as e:
            self.skipTest(f"brak przeglądarki ({type(e).__name__})")
        try:
            page = br.new_page()
            page.route("https://agent.mojasimplea.pl/**", route)
            page.goto("https://agent.mojasimplea.pl/dashboard")
            page.evaluate("() => localStorage.removeItem('token')")
            page.add_script_tag(content=PB.script("simplea"))
            res = page.evaluate("async () => await window.scalc('szablon-1', '1990-05-05', 36)")
            self.assertEqual(res["razem"], 53.3)
            self.assertEqual(res["wiersze"][0]["suma"], 100000)
            self.assertEqual(res["wiek"], 36)
            page.evaluate("() => { window.__last.Name = 'Zymelka Pawel - zycie 150k'; window.__last.ProductName = 'mojaSimplea 1.0';"
                          " window.__last.Consents = [{Name: 'Zgoda marketingowa', Description: 'opis'}];"
                          " window.__last.Participants[0].Identification.FirstName = 'Pawel'; window.__last.Participants[0].Identification.LastName = 'Zymelka'; }")
            rn = page.evaluate("() => window.srename('Nowak Jan - życie 100k', 'Jan', 'Nowak')")
            last = page.evaluate("() => window.__last")
            self.assertEqual(last["Name"], "Nowak Jan - życie 100k")                 # RODO: nazwa z szablonu podmieniona
            self.assertEqual(last["ProductName"], "mojaSimplea 1.0")                 # produktu nie ruszamy
            self.assertEqual(last["Consents"][0]["Name"], "Zgoda marketingowa")      # listy (zgody, ryzyka) bez zmian
            self.assertEqual((last["Participants"][0]["Identification"]["FirstName"], last["Participants"][0]["Identification"]["LastName"]), ("Jan", "Nowak"))
            self.assertNotIn("Zymelka", json.dumps(last))
            self.assertTrue(rn["zmienione"])
            self.assertTrue(all(t == "T1" for name, t in seen if name in ("load", "recalculate")))
            with self.assertRaisesRegex(Exception, "nie wczytałem kalkulacji-szablonu"):
                model.clear()
                page.evaluate("async () => await window.sload('zly-id')")
        finally:
            br.close()
            pw.stop()


class LeadenhallJob(unittest.TestCase):
    """2.45.4 — zawód „pracownik biurowy” → obsługa biurowa (nie biuro podróży); stary domyślny kod też trafia."""
    CODES = {"PRACOWNIK_BIURA_PODROZY": "Pracownik biura podróży", "PRACOWNIK_OBSLUGI_BIUROWEJ": "Pracownik obsługi biurowej",
             "PRACOWNIK_ZOO": "Pracownik zoo", "KIEROWNIK_BUDOWY": "Kierownik budowy"}

    def test_odmiana(self):
        from dodatki.kalkulacje import liczenie as L
        self.assertEqual(L.lh_job("pracownik biurowy", self.CODES), ("PRACOWNIK_OBSLUGI_BIUROWEJ", True))
        self.assertEqual(L.lh_job("kierownik budowy", self.CODES), ("KIEROWNIK_BUDOWY", True))

    def test_domyslny_po_nazwie(self):
        from dodatki.kalkulacje import liczenie as L
        self.assertEqual(L.lh_job("astronauta", self.CODES, "PRACOWNIK_BIUROWY"), ("PRACOWNIK_OBSLUGI_BIUROWEJ", False))


class JobModel(unittest.TestCase):
    """2.45.4 — zawód dopasowuje lokalny model z aktualnej listy towarzystwa; odpowiedź spoza listy → reguły; pamięć."""
    CODES = {"PRACOWNIK_BIURA_PODROZY": "Pracownik biura podróży", "PRACOWNIK_OBSLUGI_BIUROWEJ": "Pracownik obsługi biurowej",
             "DORADCA_EURES": "Doradca EURES", "DORADCA_FINANSOWY": "Doradca finansowy", "KIEROWNIK_BUDOWY": "Kierownik budowy"}

    def ctx(self, answer):
        c = FakeCtx(tempfile.mkdtemp())
        c.prompts = []

        def ask(prompt, as_json=False, max_tokens=0, temperature=0):
            c.prompts.append(prompt)
            return answer
        c.ask = ask
        return c

    def test_model_wybiera_z_listy(self):
        from dodatki.kalkulacje import zawody as Z
        c = self.ctx({"kod": "DORADCA_FINANSOWY", "pewnosc": "wysoka"})
        self.assertEqual(Z.dopasuj(c, "Leadenhall", "doradca kredytowy w banku", self.CODES, L.lh_job)[0], "DORADCA_FINANSOWY")
        self.assertIn("Doradca finansowy", c.prompts[0])
        self.assertNotIn("Jan", c.prompts[0])                                     # tylko zawód i lista — bez danych klienta
        c.ask = None                                                              # drugi raz — z pamięci, bez modelu
        self.assertEqual(Z.dopasuj(c, "Leadenhall", "Doradca kredytowy w banku", self.CODES, L.lh_job), ("DORADCA_FINANSOWY", "pamięć"))

    def test_zla_odpowiedz_modelu_reguly(self):
        from dodatki.kalkulacje import zawody as Z
        c = self.ctx({"kod": "ASTRONAUTA"})
        self.assertEqual(Z.dopasuj(c, "Leadenhall", "pracownik biurowy", self.CODES, L.lh_job), ("PRACOWNIK_OBSLUGI_BIUROWEJ", "reguły"))

    def test_ta_sama_nazwa_bez_modelu(self):
        from dodatki.kalkulacje import zawody as Z
        c = self.ctx({"kod": "DORADCA_EURES"})
        self.assertEqual(Z.dopasuj(c, "Leadenhall", "kierownik budowy", self.CODES, L.lh_job), ("KIEROWNIK_BUDOWY", "lista"))
        self.assertEqual(c.prompts, [])

    def test_warta_kody_nie_tylko_P(self):
        from dodatki.kalkulacje import zawody as Z
        raw = '[{"code":"D22","name":"doradca finansowy"},{"code":"D7","name":"doradca podatkowy"}]'   # z dziennika Andrzeja 05.12
        self.assertEqual(Z.warta_lista(["[]", raw, "[]"])[0], {"D22": "doradca finansowy", "D7": "doradca podatkowy"})
        c = self.ctx({"kod": "D22", "pewnosc": "srednia"})
        self.assertEqual(Z.dopasuj(c, "Warta", "Doradca klienta", Z.warta_lista([raw])[0])[0], "D22")
        self.assertEqual(L.warta_code(raw, ("P33", "1"))[:2], ("D22", "1"))

    def test_strona_kalkulatora(self):
        class P:
            def __init__(s, u): s.url = u
        u = "https://eagent.warta.pl/life/#/calculation/1/variants"
        self.assertFalse(PB.Driver._at(P("https://eagent.warta.pl/life/"), u))                # start po logowaniu — trzeba wrócić
        self.assertTrue(PB.Driver._at(P(u + "?x=1"), u))

    def test_warta_lista(self):
        from dodatki.kalkulacje import zawody as Z
        codes, kl = Z.warta_lista(['[{"code":"P33","name":"pracownik biurowy","professionRiskClass":"1"}]',
                                   '{"entries":[{"code":"P143","name":"monter","professionRiskClass":"2"}]}'])
        self.assertEqual(codes, {"P33": "pracownik biurowy", "P143": "monter"})
        self.assertEqual(kl, {"P33": "1", "P143": "2"})
        self.assertEqual(Z.warta_szukaj("Pracownik biurowy"), ["Pracownik biurowy", "praco", "biuro"])


class LeadenhallMinimum(unittest.TestCase):
    """2.45.5 — za niska składka przy sumie z analizy → najniższa suma, którą Leadenhall przyjmie (maks. 200 % analizy), oznaczona."""

    def people(self, zycie):
        f = dict(FORM, o0_cel_zycie=str(zycie), o0_zawod="pracownik biurowy")
        return [R.osoba({k[3:]: v for k, v in f.items() if k.startswith("o0_")}, dt.date(2026, 12, 5))]

    def test_podnosi_sume(self):
        st = dict(MANIFEST["ustawienia"])
        out = L.leadenhall(FakeDriver(), st, self.people(100000), lambda m: None)["0"]
        self.assertEqual([(o["zycie"], o.get("ponad_analize")) for o in out["opcje"]], [(150000, True)])
        self.assertIn("ponad analizę", out["info"])
        self.assertIn("ponad analizę", D.describe("leadenhall", out["opcje"][0]))

    def test_limit_procent(self):
        st = dict(MANIFEST["ustawienia"], lh_maks_proc=120)                      # 120 % z 100 000 — 150 000 już za dużo
        self.assertEqual(L.leadenhall(FakeDriver(), st, self.people(100000), lambda m: None)["0"]["opcje"], [])


class LeadenhallPonizejMinimum(unittest.TestCase):
    """2.45.16 — suma z analizy poniżej najniższej sumy Leadenhalla (20 000 < 50 000): zamiast błędu — najniższa dozwolona, oznaczona."""

    def test_mala_suma(self):
        f = dict(FORM, o0_cel_zycie="20000", o0_zawod="pracownik biurowy", o0_dob="2004-05-01")
        people = [R.osoba({k[3:]: v for k, v in f.items() if k.startswith("o0_")}, dt.date(2026, 12, 9))]
        st = dict(MANIFEST["ustawienia"], lh_maks_proc=1000)
        logs = []
        out = L.leadenhall(FakeDriver(), st, people, logs.append)["0"]
        self.assertTrue(any("poza zakresem Leadenhalla" in x for x in logs))
        self.assertTrue(out["opcje"])
        self.assertTrue(all(o["zycie"] >= 50000 and o.get("ponad_analize") for o in out["opcje"]))


class Sprzatanie24517(unittest.TestCase):
    """2.45.17 — kalkulacje asystentów usuwane po 90 dniach (z plikami); kalkulacje Andrzeja zostają."""

    def test_cleanup(self):
        ctx = FakeCtx(tempfile.mkdtemp())
        old = M.new_job(ctx, {"klient": "Stary", "osoby": []}, "szymon", "Szymon Testowy")
        new = M.new_job(ctx, {"klient": "Nowy", "osoby": []}, "szymon", "Szymon Testowy")
        mine = M.new_job(ctx, {"klient": "Andrzeja", "osoby": []})
        f = M.folder(ctx, old, "Stary")
        (f / "x.pdf").write_text("x")
        with contextlib.closing(M.con(ctx)) as c:
            c.execute("UPDATE kalkulacje SET utworzono='2026-01-01 10:00' WHERE id IN (?,?)", (old, mine))
            c.commit()
        self.assertEqual(M.cleanup(ctx, 90), 1)
        with contextlib.closing(M.con(ctx)) as c:
            self.assertEqual(sorted(r[0] for r in c.execute("SELECT id FROM kalkulacje")), sorted([new, mine]))
        self.assertFalse(f.exists())


class LeadenhallScript(unittest.TestCase):
    """2.45: skrypt SquareLife w prawdziwej przeglądarce — atrapa jak w nagraniu Andrzeja (init, format pól, minimalna składka)."""

    def test_init_quote_and_minimum_premium(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("brak Playwright")
        state, calls, bodies = {"init": False}, [], []

        def route(r):
            u = r.request.url
            calls.append(u.split("?")[0].rsplit("/", 1)[-1])
            if "/init" in u:
                state["init"] = True
                return r.fulfill(status=200, content_type="application/json", body=json.dumps({"idQs": "585f-qs", "isQuickIndication": True}))
            if "/quote/LH-LI-SQUARELIFE-Q/quote" in u:
                if not state["init"]:
                    return r.fulfill(status=200, content_type="application/json",
                                     body=json.dumps({"errorCode": "ERR1025", "message": "No 'quotationState' is set", "data": None}))
                if r.request.headers.get("x-eis-id-qs") != "585f-qs":                       # bez nagłówka — pusta lista (jak na żywo)
                    return r.fulfill(status=200, content_type="application/json", body="[]")
                b = json.loads(r.request.post_data)
                bodies.append(b)
                limit = int(json.loads(b["POLICY_LIMIT"])["value"])
                ok = limit >= 400000
                o = {"productLabel": "Squarelife", "quotationErrors": None if ok else [{"type": "PRECONDITION", "message": "MINIMUM_PREMIUM_REQUIREMENT"}],
                     "totalPremium": "16170.00" if ok else None, "duration": int(b["INSURANCE_PERIOD"]), "limit": str(limit) if ok else None,
                     "monthlyPremium": "49.00" if ok else "0.00", "monthlyPolicyFees": "4.90" if ok else "0", "monthlyTotalPremium": "53.90" if ok else "0.00",
                     "installmentsCount": 300, "limitOptions": [50000, 100000, 300000, 500000], "durationOptions": list(range(1, 48))}
                return r.fulfill(status=200, content_type="application/json", body=json.dumps([o]))
            r.fulfill(status=200, content_type="text/html", body="<html><body>LIS</body></html>")

        try:
            pw = sync_playwright().start()
            try:
                br = pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                br = pw.chromium.launch(headless=True)
        except Exception as e:
            self.skipTest(f"brak przeglądarki ({type(e).__name__})")
        try:
            page = br.new_page()
            page.route("https://lis.leadenhall.com/**", route)
            page.goto("https://lis.leadenhall.com/iau_live/bts/broker/dashboard")
            page.add_script_tag(content=PB.script("leadenhall"))
            res = page.evaluate("async () => await window.lhlife({dob: '1985-06-15', job: 'PRACOWNIK_BIUROWY', sum: 500000, years: 25})")
            self.assertEqual((res["mies"], res["skladka"], res["oplata"], res["okres"], res["bledy"]), (53.9, 49.0, 4.9, 25, []))
            self.assertEqual(bodies[0]["JOB_TITLE"], '"PRACOWNIK_BIUROWY"')               # napisy jako tekst JSON
            self.assertEqual(bodies[0]["INSURED_DOB"], '"1985-06-15"')                     # rrrr-mm-dd w cudzysłowach
            self.assertEqual(bodies[0]["POLICY_LIMIT"], '{"value":500000,"currencyType":"PLN"}')
            self.assertEqual((bodies[0]["INSURANCE_PERIOD"], bodies[0]["INSURED_PERSONAL_NUMBER_NONE"]), ("25", "true"))
            self.assertEqual(bodies[0]["ADB_RIDER"], '"NOT_SELECTED"')
            self.assertIn("init", calls)                                                   # ERR1025 → init → ponownie
            low = page.evaluate("async () => await window.lhlife({dob: '1985-06-15', job: 'PRACOWNIK_BIUROWY', sum: 100000, years: 25})")
            self.assertEqual(low["bledy"], ["MINIMUM_PREMIUM_REQUIREMENT"])
            self.assertNotIn("quote-and-create-offer", calls)                            # nigdy nie zakłada oferty
        finally:
            br.close()
            pw.stop()


class WartaScript(unittest.TestCase):
    """2.45.2: wconf na atrapie tabeli wariantów eAgenta — wyłącza leczenie specjalistyczne i szpital, uszczerbek maks. 100 000,
    powyżej „poważne uszczerbki” na nadwyżkę ponad 100 000."""

    PZR = "Poważne zachorowanie ubezpieczonego - wariant rozszerzony - katalog A"
    TU = "Powstanie trwałego uszczerbku na zdrowiu ubezpieczonego w wyniku wypadku"
    POW = "Powstanie znacznego trwałego uszczerbku na zdrowiu ubezpieczonego w wyniku wypadku"   # nazwa z eAgenta (06.12)
    SZP_CH = "Pobyt ubezpieczonego w szpitalu w wyniku choroby"          # 2.45.4: znika po wyłączeniu „Pobytu w szpitalu” (jak w eAgencie)
    HIDE = "[...document.querySelectorAll('tr')].filter(r => r.cells[0].innerText.startsWith('Pobyt ubezpieczonego w szpitalu w wyniku')).forEach(r => r.remove())"

    def page_html(self):
        tog = "this.previousElementSibling.checked=!this.previousElementSibling.checked"

        def row(label, on2, val="", extra=""):
            cb = lambda on: f'<checkbox><input type="checkbox" {"checked" if on else ""}><label class="checkradio-label" onclick="{tog};{extra}"></label></checkbox>'  # noqa: E731
            return f'<tr><td>{label}</td><td>{cb(True)}</td><td>{cb(on2)}<input type="text" value="{val}"></td></tr>'
        return ("<html><body><div>Porównywarka Wariantów - Ubezpieczony 1 78,26 zł 2 148,82 zł mies</div><table>"
                '<tr><td>Okres ubezpieczenia umowy podstawowej</td><td></td><td><select><option value="number:15">15</option>'
                '<option value="number:20">20</option></select></td></tr>'
                '<tr><td>Śmierć ubezpieczonego</td><td></td><td><input type="text" value="100 000"></td></tr>'
                + row("Śmierć ubezpieczonego w wyniku wypadku", True) + row(self.PZR, False) + row(self.TU, False)
                + row("Leczenie specjalistyczne ubezpieczonego", True, "10 000") + row("Pobyt ubezpieczonego w szpitalu", True, "100", self.HIDE)
                + row(self.SZP_CH, True, "50") + row(self.POW, False)
                + row("Powstanie trwałego uszczerbku na zdrowiu ubezpieczonego w wyniku wypadku dla aktywnych", True) + "</table></body></html>")

    def test_wconf_switches_off_extras_and_caps_tu(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("brak Playwright")
        try:
            pw = sync_playwright().start()
            try:
                br = pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                br = pw.chromium.launch(headless=True)
        except Exception as e:
            self.skipTest(f"brak przeglądarki ({type(e).__name__})")
        try:
            page = br.new_page()
            page.set_content(self.page_html())
            page.add_script_tag(content=PB.script("warta"))
            page.evaluate("() => { window.__wcfg.wait = 5; }")
            res = page.evaluate("async () => await window.wconf({years: 20, life: 200000, pz: 100000, tu: 150000, szpital: false})")
            on = {r["nazwa"]: r["wartosc"] for r in res["wiersze"] if r["wl"]}
            self.assertNotIn("Leczenie specjalistyczne ubezpieczonego", on)
            self.assertNotIn("Pobyt ubezpieczonego w szpitalu", on)
            self.assertNotIn("Śmierć ubezpieczonego w wyniku wypadku", on)
            self.assertNotIn("Powstanie trwałego uszczerbku na zdrowiu ubezpieczonego w wyniku wypadku dla aktywnych"[:80], on)   # dodatek wyłączony
            self.assertEqual((on[self.PZR], on[self.TU], on[self.POW[:80]]), ("100000", "100000", "50000"))
            self.assertEqual(L.warta_price(res)[0], 148.82)
            page.set_content(self.page_html())                                       # szpital w dodatkowych ryzykach — zostaje
            page.add_script_tag(content=PB.script("warta"))
            page.evaluate("() => { window.__wcfg.wait = 5; }")
            res = page.evaluate("async () => await window.wconf({years: 20, life: 200000, pz: 100000, tu: 50000, szpital: true})")
            on = {r["nazwa"] for r in res["wiersze"] if r["wl"]}
            self.assertIn("Pobyt ubezpieczonego w szpitalu", on)
            self.assertNotIn(self.POW, on)
        finally:
            br.close()
            pw.stop()

    def _page(self, html):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("brak Playwright")
        try:
            pw = sync_playwright().start()
            try:
                br = pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                br = pw.chromium.launch(headless=True)
        except Exception as e:
            self.skipTest(f"brak przeglądarki ({type(e).__name__})")
        page = br.new_page()
        page.set_content(html)
        page.add_script_tag(content=PB.script("warta"))
        page.evaluate("() => { window.__wcfg.wait = 5; }")
        return pw, br, page

    def test_listy_rozwijane_z_number(self):
        """2.46.2: Śmierć i choroby jako listy z wartościami „number:…” — suma musi się ustawić (wcześniej zostawał szablon)."""
        sel = lambda vals, cur: "<select>" + "".join(f'<option value="number:{v}" {"selected" if v == cur else ""}>{v:,} zł</option>'.replace(",", " ")
                                                     for v in vals) + "</select>"
        html = self.page_html().replace('<td><input type="text" value="100 000"></td>', "<td>" + sel([10000, 20000, 50000], 10000) + "</td>")
        html = html.replace(f'<tr><td>{self.PZR}</td>', f'<tr><td>{self.PZR}</td>', 1)
        pw, br, page = self._page(html)
        try:
            page.evaluate("""() => { const r = window.rowOf('%s'); const i = r.cells[2].querySelector('input[type=text]');
                i.outerHTML = '%s'; }""" % (self.PZR, sel([60000, 180000, 300000], 60000)))
            res = page.evaluate("async () => await window.wconf({years: 20, life: 20000, pz: 300000, tu: 50000, szpital: false})")
            on = {r["nazwa"]: r["wartosc"] for r in res["wiersze"] if r["wl"] or r["nazwa"] == "Śmierć ubezpieczonego"}
            self.assertEqual(on["Śmierć ubezpieczonego"], "number:20000")
            self.assertEqual(on[self.PZR], "number:300000")
            self.assertTrue(res["sprawdzone"])
            with self.assertRaises(Exception) as e:                               # suma spoza listy — jasny błąd
                page.evaluate("async () => await window.wconf({years: 20, life: 30000, pz: 300000, tu: 50000, szpital: false})")
            self.assertIn("nie ma do wyboru 30000", str(e.exception))
        finally:
            br.close()
            pw.stop()

    def test_warta_nie_przyjela_sum_blad_zamiast_skladki(self):
        """2.46.2: gdy pole wraca do wartości z szablonu (Warta nie przyjęła zmiany) — błąd, nie składka szablonu."""
        pw, br, page = self._page(self.page_html())
        try:
            page.evaluate("""() => { const i = window.rowOf('Śmierć ubezpieczonego').cells[2].querySelector('input[type=text]');
                i.addEventListener('blur', () => setTimeout(() => { i.value = '10 000'; }, 0)); }""")
            with self.assertRaises(Exception) as e:
                page.evaluate("async () => await window.wconf({years: 20, life: 20000, pz: 100000, tu: 50000, szpital: false})")
            self.assertIn("Warta nie przyjęła sum", str(e.exception))
            self.assertIn("Nie podaję składki", str(e.exception))
        finally:
            br.close()
            pw.stop()


class WartaNiePrzyjela(unittest.TestCase):
    """2.46.2 — Warta nie przyjęła sum: układ pominięty (bez składki szablonu); gdy żaden — błąd portalu, nie zła kwota."""

    def people(self):
        f = dict(FORM, o0_cel_zycie="20000", o0_zawod="pracownik biurowy")
        return [R.osoba({k[3:]: v for k, v in f.items() if k.startswith("o0_")}, dt.date(2026, 12, 17))]

    def drv(self, bad):
        d = FakeDriver()
        d.captured = {"warta": {"calc": "1", "pageid": "2", "aid": "3"}}
        orig = d.call

        def call(fn, *a, pid=None):
            if fn == "wconf" and bad(a[0]):
                raise RuntimeError("Error: Warta nie przyjęła sum (życie …): Śmierć ubezpieczonego: jest „10 000”, miało być 20000. Nie podaję składki")
            return orig(fn, *a, pid=pid)
        d.call = call
        return d

    def test_pomija_zle_uklady(self):
        st = dict(MANIFEST["ustawienia"])
        logs = []
        n = {"i": 0}

        def pierwszy(c):                                       # 2.47.3: życie < 50 000 → 50 000, więc zły jest pierwszy układ
            n["i"] += 1
            return n["i"] == 1
        out = L.warta(self.drv(pierwszy), st, self.people(), logs.append)["0"]
        self.assertTrue(out["opcje"])
        self.assertTrue(all(o["zycie"] == 50000 for o in out["opcje"]))
        self.assertIn("pominięte układy", out["info"])
        self.assertTrue(any("nie przyjęła sum" in x for x in logs))

    def test_zaden_uklad_blad(self):
        st = dict(MANIFEST["ustawienia"])
        with self.assertRaises(PB.PortalError) as e:
            L.warta(self.drv(lambda c: True), st, self.people(), lambda m: None)
        self.assertIn("żaden układ sum się nie ustawił", str(e.exception))


class WartaStan(unittest.TestCase):
    """2.47.0 — konfiguracja Warty przez stan serwera (atrapa JSON stanu i akcji widżetu, jak na żywym eAgencie 17.12)."""

    VW = "variantsComparisonWidget-1-INSURED"

    def _w(self, two=True, chosen_first=True, okres=15, hospital=True, pza=True, freq="miesięczna"):
        def var(vid, label, idx, chosen):
            risks = {"ZU": {"chosen": True, "obligatory": True, "insuranceSum": 10000},
                     "ZNW": {"chosen": True, "obligatory": False, "insuranceSum": 10000},
                     "PZR_A_UNI": {"chosen": pza, "obligatory": False, "insuranceSum": 60000},
                     "PZ_A_UNI": {"chosen": False, "obligatory": False, "insuranceSum": 0},
                     "PZR_PLUS_UNI": {"chosen": False, "obligatory": False, "insuranceSum": 0},
                     "NW1": {"chosen": True, "obligatory": False, "insuranceSum": 50000},
                     "NW": {"chosen": True, "obligatory": False, "insuranceSum": 20000},
                     "LSP_UNI": {"chosen": True, "obligatory": False, "insuranceSum": 10000},
                     "DSS_1": {"chosen": hospital, "obligatory": False, "insuranceSum": 100}}
            return {"id": {"id": vid, "label": label, "index": idx}, "chosen": chosen, "insurancePeriodLength": okres,
                    "availableInsuranceDuration": {"periods": [{"code": y} for y in (10, 15, 20, 25)]}, "variantCode": "STANDARD",
                    "aggregatedPremium": 185.02, "variantRisks": risks}
        vs = [var(101, "1", 1, chosen_first)] + ([var(102, "2", 2, not chosen_first)] if two else [])
        rng = lambda a, b: {"min": a, "max": b}  # noqa: E731
        return {"variants": vs, "paymentFrequencyCode": freq, "availableVariants": [{"code": "STANDARD", "name": "Standard"}],
                "riskGroups": [{"code": "BASE", "riskGroupType": None, "variantRiskGroups": [],
                                "risks": [{"code": "ZU", "insuranceSumRange": rng(500, 2000000)},
                                          {"code": "PZR_PLUS_UNI", "insuranceSumRange": rng(10000, 1000000)},
                                          {"code": "PZR_A_UNI", "insuranceSumRange": rng(10000, 1000000)},
                                          {"code": "NW1", "insuranceSumRange": rng(10000, 100000)},
                                          {"code": "NW", "insuranceSumRange": rng(10000, 500000)},
                                          {"code": "ZNW", "insuranceSumRange": rng(10000, 500000)},
                                          {"code": "LSP_UNI", "insuranceSumRange": rng(5000, 50000)}]},
                               {"code": "HOSPITAL_STAY", "riskGroupType": "DAILY_PAYMENT",
                                "variantRiskGroups": [{"variantId": v["id"]["id"], "chosen": hospital, "value": 100} for v in vs],
                                "risks": [{"code": "DSS_1", "insuranceSumRange": rng(50, 300)}]}]}

    def _run(self, w, c):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("brak Playwright")
        try:
            pw = sync_playwright().start()
            try:
                br = pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                br = pw.chromium.launch(headless=True)
        except Exception as e:
            self.skipTest(f"brak przeglądarki ({type(e).__name__})")
        acts = []

        def premium(v):
            r = v["variantRisks"]
            return round(sum(x["insuranceSum"] / 1000 * 0.5 for x in r.values() if x["chosen"]) + v["insurancePeriodLength"], 2)

        def handle(route):
            req = route.request
            if "/state/variants/VIEW" in req.url:
                return route.fulfill(status=200, content_type="application/json", body=json.dumps({"state": {self.VW: w}}))
            body = json.loads(req.post_data)["widgetAction"]
            a, d = body["action"], json.loads(body["data"])
            acts.append((a, d))
            msgs = []
            if a == "removeVariant":
                bad_idx = d["index"] != next(i + 1 for i, v in enumerate(w["variants"]) if v["id"]["id"] == d["id"])
                if getattr(self, "_fail_remove", False) or bad_idx:
                    return route.fulfill(status=200, content_type="application/json",
                                         body=json.dumps({"state": {self.VW: w}, "messages": [{"type": "ERROR", "message": "Niepoprawna wartość"}]}))
                w["variants"] = [v for v in w["variants"] if v["id"]["id"] != d["id"]]
            elif a == "saveVariantHeader":
                next(v for v in w["variants"] if v["id"]["id"] == d["id"])["insurancePeriodLength"] = d["insurancePeriodLength"]
            elif a == "saveRiskGroup":
                g = next(g for g in w["riskGroups"] if g["code"] == d["riskGroupCode"])
                for vg in g["variantRiskGroups"]:
                    if vg["variantId"] == d["variantId"]:
                        vg["chosen"] = d["riskGroupChosen"]
                for r in g["risks"]:
                    next(v for v in w["variants"] if v["id"]["id"] == d["variantId"])["variantRisks"][r["code"]]["chosen"] = d["riskGroupChosen"]
            elif a == "saveRisk":
                if d["riskCode"] == "DSS_1":
                    return route.fulfill(status=500, body="Błąd wewnętrzny aplikacji")
                v = next(v for v in w["variants"] if v["id"]["id"] == d["variantId"])
                r = v["variantRisks"][d["riskCode"]]
                r["chosen"] = d["chosen"]
                if d["chosen"]:
                    r["insuranceSum"] = int(d["insuranceSum"])
                msgs = [{"type": "WARN", "message": "podpowiedź"}] + ([{"type": "ERROR", "message": "Niepoprawna wartość", "field": "X"}]
                                                                       if getattr(self, "_err_all", False) else [])
            for v in w["variants"]:
                v["aggregatedPremium"] = premium(v)
            route.fulfill(status=200, content_type="application/json", body=json.dumps({"state": {self.VW: w}, "messages": msgs}))
        try:
            page = br.new_page()
            page.route("**/life/api/rest/polon/page/**", handle)
            page.route("https://eagent.warta.pl/life/", lambda r: r.fulfill(status=200, content_type="text/html", body="<html></html>"))
            page.goto("https://eagent.warta.pl/life/")
            page.add_script_tag(content=PB.script("warta"))
            page.evaluate("cfg => { window.__wcfg = cfg; }", {"calc": "1", "obj": "2", "aid": "3", "page": "/life/api/rest/polon/page/1/2/action/variants/VIEW?aid=3"})

            class Drv:
                type_text = True

                def call(self, fn, *a):
                    return page.evaluate(f"async (a) => await window.{fn}(...a)", list(a))
            log = []
            try:
                res = L.warta_conf(Drv(), c, 5, log.append)
            except Exception as e:
                res = e
            return res, acts, log
        finally:
            br.close()
            pw.stop()

    C = {"years": 10, "life": 300000, "pz": 150000, "tu": 150000, "szpital": False}

    def test_error_w_kazdej_odpowiedzi_nie_zatrzymuje(self):
        self._err_all = True                                   # stary szablon: ERROR doklejany do każdej odpowiedzi (17.12)
        try:
            res, acts, log = self._run(self._w(two=False, okres=10), dict(self.C))
        finally:
            self._err_all = False
        self.assertTrue(res["sprawdzone"], res)
        self.assertTrue(any("⚠ ERROR po saveRisk" in x and '"field": "X"' in x.replace('":"', '": "') for x in log), log)

    def test_index_rowny_id_i_nieudane_usuwanie(self):
        w = self._w(chosen_first=False)                       # wybrany wariant 2, do usunięcia 1 z index = id (stary szablon)
        w["variants"][0]["id"]["index"] = 101
        res, acts, log = self._run(w, dict(self.C))
        self.assertEqual(acts[0], ("removeVariant", {"id": 101, "label": "1", "index": 1}))
        self.assertTrue(res["sprawdzone"])
        self.assertEqual(res["wariant"], 102)
        w = self._w(chosen_first=False)
        self._fail_remove = True
        res, acts, log = self._run(w, dict(self.C))
        self._fail_remove = False
        self.assertTrue(res["sprawdzone"], res)              # usunięcie się nie udało — liczę na wybranym
        self.assertEqual(res["wariant"], 102)
        self.assertTrue(any("nie usunąłem wariantu" in x for x in log))

    def test_dwie_kolumny_wybrana_pierwsza_szpital_okres_katalog_otwarty(self):
        w = self._w()
        res, acts, log = self._run(w, dict(self.C))
        self.assertTrue(res["sprawdzone"], res)
        self.assertEqual(acts[0], ("removeVariant", {"id": 102, "label": "2", "index": 2}))     # niewybrana kolumna 2, id ze stanu
        self.assertIn(("saveVariantHeader", {"id": 101, "variantCode": "STANDARD", "variantName": "Standard", "insurancePeriodLength": 10}), acts)
        self.assertIn(("saveRiskGroup", {"variantId": 101, "riskGroupCode": "HOSPITAL_STAY", "riskGroupChosen": False,
                                         "riskGroupValue": 100, "riskGroupType": "DAILY_PAYMENT"}), acts)
        self.assertFalse([d for a, d in acts if a == "saveRisk" and d["riskCode"] == "DSS_1"])  # grupa nie przez saveRisk
        off = {d["riskCode"] for a, d in acts if a == "saveRisk" and not d["chosen"]}
        self.assertEqual(off, {"ZNW", "PZR_A_UNI", "LSP_UNI"})
        on = {r["nazwa"]: r["wartosc"] for r in res["wiersze"]}
        self.assertEqual(on, {"ZU": "300000", "PZR_PLUS_UNI": "150000", "NW1": "100000", "NW": "50000"})
        self.assertTrue(any("PZR_A_UNI" in x and '"chosen":false' in x for x in log))
        self.assertEqual(len(w["variants"]), 1)
        self.assertEqual(res["mies"], round(w["variants"][0]["aggregatedPremium"], 2))

    def test_szablon_z_pzr_a_tylko_katalog_otwarty(self):
        res, acts, log = self._run(self._w(two=False, okres=10, hospital=False), {**self.C, "tu": 50000})
        on = {r["nazwa"]: r["wartosc"] for r in res["wiersze"]}
        self.assertNotIn("PZR_A_UNI", on)
        self.assertEqual(on.get("PZR_PLUS_UNI"), "150000")
        self.assertNotIn("NW", on)                                     # tu ≤ 100 000 → NW wyłączone
        self.assertFalse([a for a, d in acts if a in ("removeVariant", "saveVariantHeader", "saveRiskGroup")])

    def test_szpital_w_analizie_zostaje(self):
        res, acts, log = self._run(self._w(two=False, okres=10), {**self.C, "szpital": True})
        self.assertFalse([a for a, d in acts if a == "saveRiskGroup"])
        self.assertTrue(res["sprawdzone"])

    def test_suma_poza_zakresem_blad(self):
        res, acts, log = self._run(self._w(two=False, okres=10), {**self.C, "pz": 2000000})
        self.assertIsInstance(res, Exception)
        self.assertIn("poza zakresem", str(res))

    def test_skladka_kwartalna_dzielnik(self):
        w = self._w(two=False, okres=10, freq="kwartalna")
        res, acts, log = self._run(w, dict(self.C))
        self.assertEqual(res["dzielnik"], 3)
        self.assertEqual(res["mies"], round(w["variants"][0]["aggregatedPremium"] / 3, 2))

    def test_zycie_500_albo_od_50000(self):
        self.assertEqual([L.warta_life(x, {}) for x in (500, 300, 10000, 20000, 49999, 50000, 120000)],
                         [500, 500, 50000, 50000, 50000, 50000, 120000])
        self.assertEqual(L.warta_life(20000, {"warta_zycie_ponizej_min": "500"}), 500)

    def test_plan_i_czestotliwosc(self):
        log = []
        self.assertEqual(L.warta_plan({"years": 20, "life": 20000, "pz": 0, "tu": 105000}, log.append)["risks"],
                         {"ZU": 20000, "NW1": 100000, "NW": 10000})
        self.assertTrue(log)
        self.assertEqual([L.freq_div(x) for x in ("miesięczna", "kwartalna", "półroczna", "roczna")], [1, 3, 6, 12])
        self.assertEqual(L.warta_variants("Ubezpieczony 2 1 261,06 zł mies"), [1261.06])


# ───────────── 2.56: L4 w Leadenhallu (Ochrona przychodu, MF-PA-NG-Q) + strony z dymkami ─────────────
def l4_offer(key, total, fee, risks):
    return {"productOfferKey": key, "productLabel": "PA-Q", "premium": str(total - fee), "policyFees": str(fee), "totalPremium": str(total),
            "limit": "432000", "hasReferral": False, "hasDecline": False, "quotationErrors": None, "installmentsCount": 1,
            "riskInfo": {k: {"name": k, "premium": str(p), "limit": str(s)} for k, (p, s) in risks.items()},
            "additionalMessages": {"COMPARE_COMPENSATION_PERIOD": "24 miesiące", "COMPARE_WAITING_PERIOD_TTD": "14 dni",
                                   "COMPARE_WAITING_PERIOD_TTD_S": "21 dni"}}


L4_OFERTY = [l4_offer("A", 3124, 284, {"PTD": (544.63, 240000), "AD": (370.5, 240000), "D": (129.67, 240000), "TTD": (443.12, 8000),
                                       "PTD_S": (224.08, 240000), "TTD_S": (1128, 8000), "GDPR_LW300": (0, 0)}),
             l4_offer("B", 2981, 271, {"PTD": (862.34, 340000), "TTD": (443.12, 8000), "PTD_S": (275.95, 340000), "TTD_S": (1128.59, 8000)}),
             l4_offer("C", 2739, 249, {"PTD": (700.24, 240000), "TTD": (443.12, 8000), "PTD_S": (224.08, 240000), "TTD_S": (1122.56, 8000)})]
L4_ZAWODY = {"JOB_LIST": [{"key": "ELECTRICIAN", "label": {"pl": "Elektryk"}, "minimumAccidentWaitingPeriod": "_14_DAYS",
                           "minimumSicknessWaitingPeriod": "_21_DAYS"},
                          {"key": "PUBLIC_ADMINISTRATION_OFFICER", "label": {"pl": "Urzędnik administracji publicznej"}}],
             "JOB_DUTIES_CLASS": [{"key": "KLASA_1", "label": {"pl": "biurowa"}}, {"key": "KLASA_2", "label": {"pl": "manualna"}}]}
L4_OSOBA = {"imie": "Jan", "nazwisko": "Testowy", "dob": "1990-01-15", "zawod": "elektryk", "klasa": 2, "kwota": 8000,
            "forma": "jdg", "okres": "_24_MONTHS", "trwala": 240000}


class L4Script(unittest.TestCase):
    """Skrypt L4 w prawdziwej przeglądarce — atrapa portalu jak w nagraniu z 24.12.2026."""

    def test_init_values_quote_and_never_create_offers(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("brak Playwright")
        calls, bodies = [], []

        def route(r):
            u = r.request.url
            calls.append(u.split("?")[0])
            if "/quote/MF-PA-NG-Q/init" in u:
                return r.fulfill(status=200, content_type="application/json", body=json.dumps({"idQs": "l4-qs"}))
            if "/resource/MF-PA-NG-Q/js/types.json" in u:
                return r.fulfill(status=200, content_type="application/json", body=json.dumps(L4_ZAWODY))
            if "/quote/" in u and r.request.headers.get("x-eis-id-qs") != "l4-qs":
                return r.fulfill(status=200, content_type="application/json", body="")
            if "/remote-value/ttdSicknessAvailableWaitingPeriods" in u:
                return r.fulfill(status=200, content_type="application/json", body=json.dumps({"result": ["_21_DAYS", "_30_DAYS"]}))
            if "/quote/MF-PA-NG-Q/quoteWithoutClearing" in u:
                bodies.append(json.loads(r.request.post_data))
                return r.fulfill(status=200, content_type="application/json", body=json.dumps(L4_OFERTY))
            r.fulfill(status=200, content_type="text/html", body="<html><body>LIS</body></html>")

        try:
            pw = sync_playwright().start()
            try:
                br = pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                br = pw.chromium.launch(headless=True)
        except Exception as e:
            self.skipTest(f"brak przeglądarki ({type(e).__name__})")
        try:
            page = br.new_page()
            page.route("https://lis.leadenhall.com/**", route)
            page.goto("https://lis.leadenhall.com/iau_live/bts/broker/dashboard")
            page.add_script_tag(content=PB.script("leadenhall"))
            jobs = page.evaluate("async () => await window.l4jobs()")
            self.assertEqual(jobs["zawody"][0], {"key": "ELECTRICIAN", "pl": "Elektryk", "minA": "_14_DAYS", "minS": "_21_DAYS"})
            from dodatki.kalkulacje import l4 as L4
            p = dict(L4_OSOBA, zawod_kod="ELECTRICIAN", wyczekiwanie_wypadek="_14_DAYS", wyczekiwanie_choroba="_21_DAYS")
            a = L4.answers(p)
            ok = page.evaluate("async (a) => await window.l4value('ttdSicknessAvailableWaitingPeriods', a)", a)
            self.assertEqual(ok, ["_21_DAYS", "_30_DAYS"])
            res = page.evaluate("async (a) => await window.l4quote(a)", a)
            self.assertEqual([w["razem"] for w in res], [3124, 2981, 2739])
            self.assertEqual(res[2]["ryzyka"]["TTD_S"], {"skladka": 1122.56, "suma": 8000})
            b = bodies[0]
            self.assertEqual((b["INSURED_DOB"], b["JOB_TITLE"], b["JOB_DUTIES_CLASS"]), ("15-01-1990", "ELECTRICIAN", "KLASA_2"))
            self.assertEqual((b["CLAUSE_INABILITY_TEMP_SUM"], b["CLAUSE_INABILITY_PERM_SUM"], b["INSTALLMENTS_COUNT"]), (8000, 240000, "_1"))
            self.assertIs(b["CLAUSE_INABILITY_TEMP"], True)
            self.assertFalse(any("create-offers" in c or "create-offer" in c for c in calls))   # nigdy nie zakłada oferty
        finally:
            br.close()
            pw.stop()


class L4Driver:
    def __init__(self):
        self.calls, self.quotes = [], []

    def open(self, pid):
        self.calls.append(("open", pid))

    def call(self, fn, *a):
        self.calls.append((fn,) + tuple(x if isinstance(x, str) else "…" for x in a))
        if fn == "l4jobs":
            return {"zawody": [{"key": j["key"], "pl": j["label"]["pl"], "minA": j.get("minimumAccidentWaitingPeriod", ""),
                                "minS": j.get("minimumSicknessWaitingPeriod", "")} for j in L4_ZAWODY["JOB_LIST"]], "klasy": []}
        if fn == "l4value":
            return {"ttdSicknessAvailableWaitingPeriods": ["_21_DAYS", "_30_DAYS", "_180_DAYS"],
                    "ttdAccidentAvailableWaitingPeriods": ["_14_DAYS", "_21_DAYS", "_180_DAYS"],
                    "compensationPeriodsRemoteValue": ["_24_MONTHS", "_36_MONTHS"]}[a[0]]
        if fn == "l4quote":
            self.quotes.append(dict(a[0]))
            mult = 1.06 if a[0]["INSTALLMENTS_COUNT"] == "_12" else 1
            out = []
            for o in L4_OFERTY:
                w = json.loads(json.dumps(o))
                out.append({"klucz": w["productOfferKey"], "skladka": float(w["premium"]), "oplata": float(w["policyFees"]),
                            "razem": round(float(w["totalPremium"]) * mult, 2), "raty": 1, "limit": 432000, "odmowa": False, "ocena": False,
                            "bledy": [], "ryzyka": {k: {"skladka": float(v["premium"]), "suma": float(v["limit"])} for k, v in w["riskInfo"].items()},
                            "info": w["additionalMessages"]})
            return out
        raise AssertionError(fn)


class L4Licz(unittest.TestCase):
    def test_licz_wariants_and_pdf(self):
        from dodatki.kalkulacje import l4 as L4
        drv = L4Driver()
        wyn = L4.licz(drv, dict(L4_OSOBA), log=lambda *_: None)
        self.assertEqual([w["nazwa"] for w in wyn["warianty"]][0], "podstawowy")
        pol = wyn["warianty"][0]
        self.assertTrue(pol.get("polecany"))
        self.assertEqual((pol["razem"], pol["mies_12"]), (2739.0, round(2739 * 1.06 / 12, 2)))
        self.assertEqual({q["INSTALLMENTS_COUNT"] for q in drv.quotes}, {"_1", "_12"})
        self.assertEqual(drv.quotes[0]["CLAUSE_INABILITY_WAITING_PERIOD_DISEASE"], "_21_DAYS")
        self.assertIn("+ śmierć i inwalidztwo po wypadku", [w["nazwa"] for w in wyn["warianty"]])
        kom = L4.komentarze(wyn)
        self.assertIn("8 000 zł miesięcznie", kom["kwota"])
        self.assertIn("rocznie więcej", kom["nnw"])
        with tempfile.TemporaryDirectory() as d:
            out = L4.pdf(wyn, Path(d) / "l4.pdf")
            import pymupdf as fitz
            t = "".join(p.get_text() for p in fitz.open(str(out)))
            self.assertIn("prywatne L4", t)
            self.assertIn("8 000 zł miesięcznie", t)
            self.assertNotIn("Sebastian", t)

    def test_uop_waits_180_days(self):
        from dodatki.kalkulacje import l4 as L4
        drv = L4Driver()
        wyn = L4.licz(drv, dict(L4_OSOBA, forma="uop"), log=lambda *_: None)
        q = drv.quotes[0]
        self.assertEqual((q["CLAUSE_INABILITY_WAITING_PERIOD_ACCIDENT"], q["CLAUSE_INABILITY_WAITING_PERIOD_DISEASE"]), ("_180_DAYS", "_180_DAYS"))
        self.assertEqual(q["INSURED_INCOME"], "CONTRACT_OF_EMPLOYMENT")
        self.assertIn("180 dni", L4.komentarze(wyn)["wyczekiwanie"])

    def test_unknown_job_lists_similar(self):
        from dodatki.kalkulacje import l4 as L4
        with self.assertRaises(RuntimeError) as e:
            L4.licz(L4Driver(), dict(L4_OSOBA, zawod="astronauta"), log=lambda *_: None)
        self.assertIn("nie znalazłem zawodu", str(e.exception))
        self.assertEqual(L4.match_job("Elektryk", [{"key": "ELECTRICIAN", "pl": "Elektryk"}])["key"], "ELECTRICIAN")

    def test_command_registered(self):
        self.assertIn("l4", M.COMMANDS)


class DymkiPasy(unittest.TestCase):
    """Wycinki do PDF-u klienta: tylko pasy z ważnymi wierszami; trafienie w tekście reklamowym (bez kwoty) jest pomijane."""

    def test_bands_skip_marketing_text(self):
        from dodatki.kalkulacje import dymki as DY
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        DY.fonts()
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "k.pdf"
            c = canvas.Canvas(str(src), pagesize=A4)
            c.setFont("F", 10)
            c.drawString(60, 800, "Logo towarzystwa")
            c.drawString(60, 600, "Pomoc w razie uszczerbku — opis korzyści dla rodziny")
            c.showPage()
            c.setFont("F", 10)
            c.drawString(60, 700, "Składka miesięczna 193,39 zł")
            c.drawString(60, 500, "Powstanie trwałego uszczerbku 100 000 zł 106,31 zł")
            c.showPage()
            c.save()
            png, marks, missing = DY.pasy(src, [("tu", ["uszczerbku"], "Uszczerbek"), ("sk", ["Składka miesięczna"], "Składka"),
                                                ("brak", ["Nie ma takiego"], "x")], Path(d) / "p.png")
            self.assertEqual(missing, ["brak"])
            self.assertEqual(sorted(m[4] for m in marks), ["Składka", "Uszczerbek"])
            from PIL import Image
            h = Image.open(png).height
            self.assertLess(h, 2 * 1754 * 0.6)                                   # nie całe strony, tylko pasy
            out = Path(d) / "o.pdf"
            c = canvas.Canvas(str(out), pagesize=A4)
            DY.page(c, "Warta", png, marks, "test")
            c.save()
            import pymupdf as fitz
            self.assertEqual(len(fitz.open(str(out))), 1)


# ───────────── 2.59: Vie na Życie — nowotwór (NZ) osobną umową, wyraźne błędy, nazwa wariantu PZ ─────────────
def salsa_setup():
    def rw(code, names, variants, lim=None):
        return {"riderWithVariants": {"productCode": code, "productName": names, **(lim or {}),
                                      "variants": [{"rider": {"productCode": code, "variantCode": v, "variantName": n}} for v, n in variants]}}
    return {"participantsConfigMap": {"1": [
        rw("PZ", "Poważne zachorowanie", [("PZ_1", "Wariant A"), ("PZ_2", "Wariant B")], {"maxSumAssured": 500000}),
        rw("NZ", "Zdiagnozowanie nowotworu", [("NZ_1", "Nowotwór")], {"minSumAssured": 10000, "maxSumAssured": 300000}),
        rw("TUNW", "Trwały uszczerbek", [("TUNW_1", "")])]}}


class ViennaNZScript(unittest.TestCase):
    """Skrypt Salsy w prawdziwej przeglądarce na atrapie API: NZ liczony osobno, brak umowy / zły wariant / odrzucona umowa = błąd."""

    def run_page(self, fn, *args, drop=None):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest("brak Playwright")
        sent = []

        def route(r):
            u = r.request.url
            if u.endswith("calculator/rider-setup"):
                return r.fulfill(status=200, content_type="application/json", body=json.dumps(salsa_setup()))
            if u.endswith("VNZ/calculator/calculate"):
                b = json.loads(r.request.post_data)
                sent.append(b)
                c = b["insuredContractForVnzDto"]
                c["vnzDetailsDto"]["premiumAmount"] = 37.5
                if b["calculatedPart"] == "RIDER":
                    c["vnzRiders"] = [dict(x, premium={"PZ": 9.2, "NZ": 6.4, "TUNW": 15.1}[x["productCode"]])
                                      for x in c["vnzRiders"] if x["productCode"] != drop]
                return r.fulfill(status=200, content_type="application/json", body=json.dumps(b))
            r.fulfill(status=200, content_type="text/html", body="<html><body>Salsa</body></html>")
        try:
            pw = sync_playwright().start()
            try:
                br = pw.chromium.launch(channel="chrome", headless=True)
            except Exception:
                br = pw.chromium.launch(headless=True)
        except Exception as e:
            self.skipTest(f"brak przeglądarki ({type(e).__name__})")
        try:
            page = br.new_page()
            page.route("https://salsa.viennalife.pl/**", route)
            page.goto("https://salsa.viennalife.pl/salsa/calculation")
            page.add_script_tag(content=PB.script("vienna"))
            return page.evaluate(f"async (a) => await window.{fn}(...a)", list(args)), sent
        finally:
            br.close()
            pw.stop()

    @staticmethod
    def params(riders):
        return {"dob": "1990-01-01", "prof": "P1", "fn": "Jan", "ln": "Testowy", "life": 250000, "years": 25, "riders": riders}

    def test_nz_separate_rider_with_premium(self):
        res, sent = self.run_page("vcalc", self.params([{"code": "PZ", "v": "PZ_2", "sum": 200000}, {"code": "NZ", "v": "NZ_1", "sum": 200000},
                                                         {"code": "TUNW", "sum": 150000}]), None)
        rid = sent[-1]["insuredContractForVnzDto"]["vnzRiders"]
        self.assertEqual([(r["productCode"], r["variantCode"], r["sumAssured"]) for r in rid],
                         [("PZ", "PZ_2", 200000), ("NZ", "NZ_1", 200000), ("TUNW", "TUNW_1", 150000)])
        self.assertEqual(res["razem"], round(37.5 + 9.2 + 6.4 + 15.1, 2))
        nz = next(d for d in res["dodatki"] if d["kod"] == "NZ")
        self.assertEqual((nz["wariant"], nz["suma"], nz["skladka"]), ("NZ_1", 200000, 6.4))
        self.assertEqual([k["kod"] for k in res["katalog"]], ["PZ", "NZ", "TUNW"])
        self.assertEqual(res["katalog"][1]["limity"], {"minSumAssured": 10000, "maxSumAssured": 300000})
        self.assertIn("Wariant B", [w["nazwa"] for w in res["katalog"][0]["warianty"]])

    def test_missing_rider_is_error_not_silent(self):
        res, _ = self.run_page("vcalc", self.params([{"code": "PZ", "v": "PZ_2", "sum": 100000}, {"code": "XNZ", "v": "X", "sum": 100000}]), None)
        self.assertEqual(res["err"], "brak-umowy")
        self.assertIn("PZ, NZ, TUNW", res["info"])

    def test_unknown_variant_is_error_not_first(self):
        res, _ = self.run_page("vcalc", self.params([{"code": "PZ", "v": "PZ_9", "sum": 100000}]), None)
        self.assertEqual(res["err"], "wariant")
        self.assertIn("PZ_1, PZ_2", res["info"])

    def test_rejected_nz_gives_no_premium(self):
        res, _ = self.run_page("vcalc", self.params([{"code": "PZ", "v": "PZ_2", "sum": 100000}, {"code": "NZ", "v": "NZ_1", "sum": 100000}]),
                               None, drop="NZ")
        self.assertEqual(res["err"], "odrzucona")
        self.assertNotIn("razem", res)

    def test_catalog(self):
        res, _ = self.run_page("vkatalog", "1990-01-01")
        self.assertEqual(res["katalog"][1]["kod"], "NZ")
        self.assertIn("Zdiagnozowanie nowotworu", res["katalog"][1]["nazwa"])


class ViennaNZLogic(unittest.TestCase):
    def setUp(self):
        self.st = json.loads((Path(__file__).resolve().parent / "dodatki" / "kalkulacje" / "dodatek.json").read_text(encoding="utf-8"))["ustawienia"]

    def test_resolve_from_catalog_only(self):
        nz = L.nz_resolve(VIENNA_KATALOG, self.st)
        self.assertEqual((nz["kod"], nz["wariant"]), ("NZ", "NZ_1"))
        pz = L.pz_resolve(VIENNA_KATALOG, self.st)                       # domyślnie TotalMed
        self.assertEqual((pz["kod"], pz["nazwa"]), ("PZ_3", "TotalMed"))
        bez = [dict(VIENNA_KATALOG[0], warianty=[{"kod": "PZ_1", "nazwa": "Cardio"}, {"kod": "PZ_2", "nazwa": "Vital"}])]
        with self.assertRaises(PB.PortalError) as e:                     # bez TotalMed — błąd, nie słabszy wariant po cichu
            L.pz_resolve(bez, self.st)
        self.assertIn("PZ_2 Vital", str(e.exception))
        self.assertEqual(L.pz_variant_name(VIENNA_KATALOG, dict(self.st, vienna_pz_wariant="PZ_2")), "Wariant B")
        with self.assertRaises(PB.PortalError) as e:
            L.nz_resolve([k for k in VIENNA_KATALOG if k["kod"] != "NZ"], self.st)
        self.assertIn("nie znalazłem umowy", str(e.exception))
        with self.assertRaises(PB.PortalError):
            L.nz_resolve(VIENNA_KATALOG, dict(self.st, vienna_nz_kod="NZX"))
        two = [dict(VIENNA_KATALOG[1], warianty=[{"kod": "NZ_1"}, {"kod": "NZ_2"}])]
        self.assertEqual(L.nz_resolve(two, self.st)["wariant"], "NZ_2")                    # 2.59.1: domyślnie najwyższy
        self.assertEqual(L.nz_resolve(two, dict(self.st, vienna_nz_wariant="NZ_1"))["wariant"], "NZ_1")
        with self.assertRaises(PB.PortalError) as e:
            L.nz_resolve(two, dict(self.st, vienna_nz_wariant="NZ_7"))
        self.assertIn("NZ_1; NZ_2", str(e.exception))
        with self.assertRaises(PB.PortalError):
            L.pz_variant_name(VIENNA_KATALOG, dict(self.st, vienna_pz_wariant="PZ_7"))

    def run_vienna(self, st):
        drv, log = FakeDriver(), []
        p = R.osoba({"imie": "Jan", "nazwisko": "Testowy", "dob": "1990-01-01", "zawod": "biurowy", "klasa": "1", "lata": "25",
                     "cel_zycie": "250000", "cel_pz": "200000", "cel_tu": "150000"})
        p["zawod"] = "P1"
        out = L.vienna(drv, st, [p], log.append, only={0: [(250000, 200000, 200000), (250000, 200000, 150000)]})
        return out["0"], drv, log

    def test_nz_in_options_price_and_log(self):
        o, drv, log = self.run_vienna(self.st)
        a = o["opcje"][0]
        self.assertEqual((a["nz"], a["skladka_nz"], a["pz_wariant"], a["pz_wariant_nazwa"]), (200000, 30.0, "PZ_3", "TotalMed"))
        self.assertAlmostEqual(a["skladka"], a["skladka_bez_nz"] + a["skladka_nz"], places=2)
        vc = [c[1][0] for c in drv.calls if c[0] == "vcalc"]
        self.assertTrue(all({"code": "NZ", "v": "NZ_1", "sum": 200000} in v["riders"] for v in vc))
        self.assertTrue(any("NZ" in line and "Zdiagnozowanie nowotworu" in line for line in log))
        self.assertIn("nowotwór 200 000", D.describe("vienna", a).replace("\xa0", " "))
        self.assertIn("(TotalMed)", D.describe("vienna", a))
        self.assertTrue(all({"code": "PZ", "v": "PZ_3", "sum": 200000} in v["riders"] for v in vc))

    def test_totalmed_by_name(self):
        kat = [{"kod": "PZ", "warianty": [{"kod": "PZ_1", "nazwa": "Cardio"}, {"kod": "PZ_2", "nazwa": "Total Med"}, {"kod": "PZ_3", "nazwa": "Vital"}]}]
        v = L.pz_resolve(kat, self.st)
        self.assertEqual((v["kod"], v["powod"]), ("PZ_2", "TotalMed — najwyższy wariant"))

    def test_switch_off(self):
        o, drv, log = self.run_vienna(dict(self.st, vienna_nowotwor="nie"))
        self.assertEqual(o["opcje"][0]["nz"], 0)
        self.assertIn("bez umowy nowotworowej", o["info"])
        self.assertFalse(any(r["code"] == "NZ" for c in drv.calls if c[0] == "vcalc" for r in c[1][0]["riders"]))
        self.assertIn("bez nowotworu", D.describe("vienna", o["opcje"][0]))
        self.assertIn("nowotwór WYŁĄCZONY", " ".join(log))

    def test_warta_untouched(self):
        self.assertNotIn("nowotw", D.describe("warta", {"zycie": 1, "pz": 1, "tu": 1, "lata": 10}))
