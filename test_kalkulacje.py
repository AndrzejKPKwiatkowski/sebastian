"""2.41: Kalkulacje ubezpieczeń — formularz → portale (atrapa przeglądarki) → 3 propozycje w budżecie → PDF-y, wycinki, slajdy PPTX."""
import base64, contextlib, datetime as dt, io, json, tempfile, unittest, zipfile
from pathlib import Path

import dodatki.kalkulacje as M
from dodatki.kalkulacje import dobor as D, liczenie as L, rdzen as R, wycinki as WY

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
            price = round(c["life"] / 1000 * 0.4 + c["pz"] / 1000 * 1.1 + age(self.person[2]) * 0.5, 2)
            return {"razem": f"Wariant 1 99,00 zł Wariant 2 {str(price).replace('.', ',')}0 zł",
                    "wiersze": [{"nazwa": "Śmierć ubezpieczonego", "wl": True, "wartosc": str(c["life"]), "cena": "1,00 zł"}]}
        if fn == "wpdf":
            return as_res(pdf(2, "Warta"))
        if fn == "vcalc":
            p = a[0]
            pz = next(r["sum"] for r in p["riders"] if r["code"] == "PZ")
            tot = round(p["life"] / 1000 * 0.35 + pz / 1000 * 0.6 + age(p["dob"]) * 0.4, 2)
            return {"docId": "doc-1" if a[1] else None, "podstawowa": tot - 20, "dodatki": [], "razem": tot}
        if fn == "vpdf":
            return as_res(pdf(2, "Vienna"))
        if fn == "scalc":
            return {"wiek": a[2], "razem": 30.0 if a[2] < 45 else 61.5, "wiersze": [{"kod": "FAM_1DTH", "skladka": 30}]}
        if fn == "spdf":
            return as_res(pdf(1, "Simplea"))
        if fn == "lhq":
            assert "-" in a[0]["dob"][:3], "Leadenhall: data musi być dd-mm-rrrr"
            m = a[0]["ttd"] / 1000 * 22 + (10 if a[0]["cls"] == "KLASA_3" else 0)
            return [{"wariant": "BAZA", "rocznie": m * 12, "miesiecznie": m}, {"wariant": "NNW", "rocznie": m * 13, "miesiecznie": m * 13 / 12}]
        raise AssertionError(fn)


FORM = {"klient": "Testowi", "budzet": "1000", "kpp": "on", "stale": "Warta Dom Komfort; 95",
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
        self.assertEqual((d["budzet"], d["kpp"], d["portale"]), (1000.0, True, list(R.PORTALE)))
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
        self.assertEqual(L.warta_code('[{"code":"P77","riskClass":"3"}]', ("P33", "1")), ("P77", "3", True))
        self.assertEqual(L.warta_code("[]", ("P33", "1")), ("P33", "1", False))
        self.assertEqual(L.options_grid([100000, 200000], [30000, 50000])[:3], [(200000, 50000), (200000, 30000), (100000, 50000)])


def wyniki_fixed():
    o = lambda l, z, s: {"zycie": l, "pz": z, "tu": 50000, "lata": 15, "skladka": s}  # noqa: E731
    return {"warta": {"status": "ok", "osoby": {"0": {"opcje": [o(200000, 50000, 300), o(200000, 30000, 250), o(100000, 50000, 220), o(100000, 30000, 170)]}}},
            "vienna": {"status": "ok", "osoby": {"0": {"opcje": [o(200000, 100000, 260), o(200000, 50000, 200), o(100000, 100000, 190), o(100000, 50000, 140)]}}},
            "simplea": {"status": "ok", "osoby": {"0": {"opcje": [{"skladka": 43}]}}},
            "leadenhall": {"status": "ok", "osoby": {"0": {"opcje": [{"ttd": 4000, "ptd": 100000, "skladka": 120, "rocznie": 1440},
                                                                     {"ttd": 3000, "ptd": 100000, "skladka": 90, "rocznie": 1080}]}}}}


class Selection(unittest.TestCase):
    dane = {"klient": "X", "budzet": 500, "kpp": True, "stale": [{"nazwa": "Dom", "kwota": 50}], "obecne": [],
            "osoby": [{"imie": "Jan", "nazwisko": "T", "wiek": 40}]}

    def test_reduce_pz_then_life_and_kpp_fills_rest(self):
        props = D.build(self.dane, wyniki_fixed(), {"kpp_min": 100})
        p1, p2, p3 = props
        self.assertEqual([p["kod"] for p in props], ["P1", "P2", "P3"])
        self.assertEqual(p2["nazwa"], "Warta + Leadenhall + KPP")              # bez obecnej polisy
        w = next(l for l in p1["linie"] if l["portal"] == "warta")["opcja"]
        self.assertEqual((w["zycie"], w["pz"]), (200000, 30000))               # najpierw obniżone PZ, życie zostaje
        self.assertTrue(p1["miesci"] and p1["suma"] <= 500)
        self.assertEqual(p1["kpp"], 0)
        v = next(l for l in p3["linie"] if l["portal"] == "vienna")["opcja"]
        self.assertEqual((v["zycie"], v["pz"]), (200000, 50000))
        self.assertEqual(p3["kpp"], 500 - 50 - 200 - 120 - 0)                  # KPP = reszta budżetu (130 zł), zaokrąglona do 10 zł
        self.assertEqual(sum(p["najlepsza"] for p in props), 1)
        self.assertTrue(all(p["suma"] <= 500 for p in props))

    def test_current_policy_template_and_over_budget(self):
        dane = dict(self.dane, obecne=[{"nazwa": "ERGO", "kwota": 180}], budzet=200)
        props = D.build(dane, wyniki_fixed(), {"kpp_min": 100})
        self.assertIn("Obecna polisa", props[1]["nazwa"])
        self.assertTrue(any(e["nazwa"] == "ERGO" for e in props[1]["dodatki"]))
        best = next(p for p in props if p["najlepsza"])
        self.assertFalse(best["miesci"])
        self.assertIn("najbliżej", best["dlaczego"])

    def test_missing_portal_is_marked(self):
        w = wyniki_fixed()
        w["warta"] = {"status": "blad", "osoby": {}, "komunikat": "x"}
        props = D.build(self.dane, w, {"kpp_min": 100})
        self.assertIn("Warta Ochrona", props[0]["brak"])
        self.assertFalse(props[0]["najlepsza"])


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.ctx = FakeCtx(tempfile.mkdtemp())
        self.kid = M.new_job(self.ctx, M.parse_form(FORM, DZIS))

    def test_full_run_makes_proposals_pdfs_crops_slides(self):
        drv = FakeDriver()
        props = M.run(self.ctx, self.kid, driver=lambda: drv)
        self.assertEqual(len(props), 3)
        best = [p for p in props if p["najlepsza"]]
        self.assertEqual(len(best), 1)
        self.assertTrue(all(p["suma"] <= 1000.01 for p in props if p["miesci"]))
        w = next(l for l in props[0]["linie"] if l["portal"] == "warta" and l["osoba"] == 0)["opcja"]
        self.assertEqual((w["zycie"], w["pz"]), (200000, 50000))                # mieści się — najwyższy wariant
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
        self.assertTrue(any("Warta_Testowy_Pawel_51" in p for p in pdfs))
        self.assertTrue(any("Simplea_" in p for p in pdfs))
        with zipfile.ZipFile(files["zip"]) as z:
            n = z.namelist()
        self.assertTrue(any(x.startswith("PDF/") for x in n) and any(x.startswith("wycinki/") for x in n) and any(x.endswith(".pptx") for x in n))
        from pptx import Presentation
        prs = Presentation(files["pptx"])
        texts = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
        self.assertIn("REKOMENDACJA", texts)
        self.assertIn("WARTA OCHRONA - KALKULACJA", texts)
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
        self.assertTrue(any(p["kpp"] > 0 for p in props))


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
        self.c.post("/kalkulacje/ustawienia", data={"simplea_szablon": "abc", "warta_tu": "60 000", "okno_przegladarki": ""})
        self.assertEqual((self.ctx.extra["simplea_szablon"], self.ctx.extra["warta_tu"], self.ctx.extra["okno_przegladarki"]), ("abc", "60000", "nie"))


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
