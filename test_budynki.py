"""2.57: Budynki — maile po TAK, pisma, naklejki, przypomnienia. Zmyślone firmy, udawana wysyłka; nic nie wychodzi naprawdę."""
import contextlib, datetime as dt, io, json, os, sys, tempfile, types, unittest
from email.message import EmailMessage
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

os.environ["SEBASTIAN_TESTY"] = "1"
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import dodatki.budynki as B

TZ = ZoneInfo("Europe/Warsaw")
DANE = {"podwykonawcy": [["Czysto Test", "biuro@czysto.test", "klatki", "piszę, bo sprzątają Państwo klatki."],
                         ["Zieleń Test", "biuro@zielen.test", "teren", "piszę, bo koszą Państwo trawniki."]],
        "ogloszenia": [["SM Próbna", "sm@probna.test", "ogl", "Zapytanie o przetarg", "Piszę w sprawie ogłoszenia."]],
        "spoldzielnie": [["Próbna", "ul. Testowa 1|30-001 Kraków", "Zdanie o spółdzielni."], ["im. Jana Testowego", "ul. Testowa 2|30-002 Kraków", ""]],
        "zarzadcy": [["Zarządca o bardzo długiej nazwie, która musi się złamać na naklejce Sp. z o.o.", "ul. Testowa 3|30-003 Kraków", ""]],
        "wspolnoty": [[f"ul. Łąkowa {i}", "30-004"] for i in range(1, 25)],
        "przypomnienia": [{"id": "a", "kiedy": "2026-12-28 07:05", "tekst": "Zadzwoń!\nNumer: 1"}, {"id": "stare", "kiedy": "2026-12-01 07:00", "tekst": "Po terminie"}]}


class Ctx:
    def __init__(self, folder, dane=DANE):
        self._f = Path(folder)
        self.manifest = json.loads((ROOT / "dodatki/budynki/dodatek.json").read_text(encoding="utf-8"))
        self.over = {"adres": "ul. Próbna 1, Kraków"}
        self.when = dt.datetime(2026, 12, 27, 12, 0, tzinfo=TZ)
        self.queue = {}
        self.W = types.SimpleNamespace(db=io.StringIO, enqueue=self._enqueue)
        if dane is not None:
            (self._f / "dane.json").write_text(json.dumps(dane), encoding="utf-8")

    def _enqueue(self, con, kind, body, purpose="", not_before=None, dedupe=None, to=None):
        if dedupe in self.queue:
            return None
        self.queue[dedupe] = (body, not_before, to)
        return len(self.queue)

    def folder(self):
        return self._f

    def db(self):
        import sqlite3
        c = sqlite3.connect(self._f / "stan.sqlite3")
        c.row_factory = sqlite3.Row
        return c

    def settings(self):
        return {**self.manifest["ustawienia"], **self.over}

    def now(self):
        return self.when

    def need(self, perm):
        assert perm in self.manifest["uprawnienia"]


def run(fn, *a, answer="TAK", **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), patch("builtins.input", lambda *_: answer):
        code = fn(*a, **kw)
    return code, out.getvalue()


class Budynki257(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ctx = Ctx(self.tmp.name)
        self.sent = []

    def test_repozytorium_bez_danych(self):
        """Adres nadawcy i listy firm nie mogą trafić na GitHuba."""
        self.assertEqual(self.ctx.manifest["ustawienia"]["adres"], "")
        self.assertEqual(sorted(p.name for p in (ROOT / "dodatki/budynki").iterdir() if p.is_file()), ["__init__.py", "dane.py", "dodatek.json"])
        with tempfile.TemporaryDirectory() as t:
            ctx = Ctx(t, dane=None)
            code, out = run(B.cmd_dzis, ctx, [], sender=self.sent.append, pause=0)
            self.assertEqual((code, self.sent), (1, []))
            self.assertIn("Brak listy adresatów", out)
            self.assertEqual(run(B.cmd_pisma, ctx, ["wszystko"])[0], 1)

    def test_bez_tak_i_bez_adresu_nic_nie_wychodzi(self):
        run(B.cmd_dzis, self.ctx, [], answer="nie", sender=self.sent.append, pause=0)
        self.assertEqual([m["To"] for m in self.sent], [B.MAIL])                  # tylko próbny na własną skrzynkę
        self.ctx.over["adres"] = ""
        self.assertEqual(run(B.cmd_dzis, self.ctx, [], sender=self.sent.append, pause=0)[0], 1)
        self.assertEqual(len(self.sent), 1)

    def test_wysylka_kazdy_raz_i_ponowienie_brakujacych(self):
        def flaky(m, bad=[1]):
            if m["To"] == "biuro@czysto.test" and bad:
                bad.pop()
                raise B.NotSent("brak sieci")
            self.sent.append(m)
        self.assertEqual(run(B.cmd_dzis, self.ctx, [], sender=flaky, pause=0)[0], 1)
        self.assertEqual(run(B.cmd_dzis, self.ctx, [], sender=flaky, pause=0)[0], 0)
        self.assertEqual(run(B.cmd_dzis, self.ctx, [], sender=flaky, pause=0)[0], 0)
        real = [m["To"] for m in self.sent if not m["Subject"].startswith("[TEST]")]
        self.assertEqual(real, ["sm@probna.test", "biuro@zielen.test", "biuro@czysto.test"])
        body = self.sent[1].get_content()
        self.assertIn("ul. Próbna 1, Kraków", body)
        self.assertNotIn("Sebastian", body)

    def test_w_tle_nic_bez_zatwierdzenia(self):
        with contextlib.closing(B.db(self.ctx)) as c:
            self.assertIsNone(B.send_next(self.ctx, c, self.ctx.when + dt.timedelta(days=1), self.sent.append))
        self.assertEqual(self.sent, [])

    def test_rozpoznaje_odpowiedzi(self):
        def head(frm, subj="", ref=""):
            m = EmailMessage()
            m["From"], m["Subject"], m["References"] = frm, subj, ref
            return m
        self.assertTrue(B.ours(head("A <biuro@czysto.test>"), {"biuro@czysto.test"}, set()))
        self.assertTrue(B.ours(head("inny@czysto.test", ref="<1@x>"), set(), {"<1@x>"}))
        self.assertTrue(B.ours(head("sm@x.test", "Obsługa budynku"), set(), set()))
        self.assertFalse(B.ours(head("reklama@x.test", "Promocja"), {"biuro@czysto.test"}, {"<1@x>"}))

    def test_przypomnienie_raz_i_na_czas(self):
        for word in ("ustawione", "było już ustawione"):
            code, out = run(B.cmd_przypomnij, self.ctx, [])
            self.assertEqual(code, 0)
            self.assertIn(f"„Zadzwoń!”: {word}.", out)
            self.assertIn("termin już minął", out)
        self.assertEqual(self.ctx.queue, {"budynki:a": ("Zadzwoń!\nNumer: 1", dt.datetime(2026, 12, 28, 7, 5, tzinfo=TZ), "")})

    def test_pisma_i_naklejki(self):
        from pypdf import PdfReader
        B.D.wczytaj(self.ctx.folder())
        kinds = ["spoldzielnie", "zarzadcy", "wspolnoty"]
        pdf, lab = Path(self.tmp.name) / "p.pdf", Path(self.tmp.name) / "n.pdf"
        self.assertEqual((B.make_pdf(kinds, self.ctx.settings(), pdf, "styczeń 2027 r."), B.make_labels(kinds, lab)), (27, 27))
        pages = PdfReader(pdf).pages
        self.assertEqual((len(pages), len(PdfReader(lab).pages)), (27, 2))
        text = [" ".join(p.extract_text().split()) for p in pages]
        self.assertIn("Spółdzielnia Mieszkaniowa „Próbna”", text[0])
        self.assertIn("Spółdzielnia Mieszkaniowa im. Jana", text[1])
        self.assertIn("30-004 Kraków", pages[-1].extract_text())


if __name__ == "__main__":
    unittest.main()
