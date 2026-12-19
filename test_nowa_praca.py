"""Testy „Nowej pracy” (2.48.0): nagrania szkoleń → transkrypcja → wiki, nauka, czat. Bez Ollamy, Whispera i sieci — udawane.
Najważniejsze: nic nie idzie poza Maca (blokada modeli chmurowych, brak zewnętrznych adresów w kodzie)."""
import contextlib, importlib, json, os, re, unittest
os.environ["SEBASTIAN_TESTY"] = "1"
from pathlib import Path
from unittest.mock import patch

from test_rekrutacja import RekrutacjaBase

HERE = Path(__file__).resolve().parent

ART_MD = """## W skrócie
Blokada dostępu chroni firmę klienta, gdy ktoś kilka razy wpisze złe hasło.
## Krok po kroku
1. Sprawdź tożsamość klienta.
2. Kliknij **Odblokuj dostęp** w systemie.
## Jak to wygląda w rozmowie z klientem
Klient: Nie mogę się zalogować. Aga: Sprawdźmy to razem.
## Zobacz też
- [[Pełnomocnik w firmie]]
- [[Hasło, którego nie ma]]
⚠ do sprawdzenia w nagraniu"""


def fake_llm(ctx, prompt, as_json=False, max_tokens=0, temperature=0, system=""):
    if "Wypisz TEMATY" in prompt:
        return {"tematy": [
            {"tytul": "Blokada dostępu do BankowośćFirmowa24", "od": "0:05", "prosto": "Gdy klient 3 razy pomyli hasło, dostęp się blokuje.",
             "punkty": ["blokada po 3 próbach"], "procedury": [{"nazwa": "Odblokowanie", "kroki": ["Sprawdź tożsamość", "Kliknij Odblokuj dostęp"]}],
             "pojecia": [{"termin": "BankowośćFirmowa24", "wyjasnienie": "bankowość internetowa dla firm"}], "klient": ["Nie mogę się zalogować"]},
            {"tytul": "Pełnomocnik w firmie", "od": "1:10", "prosto": "Osoba, która może działać w imieniu firmy.",
             "pojecia": [{"termin": "Pełnomocnik", "wyjasnienie": "osoba upoważniona przez firmę"}]}]}
    if "Masz listę haseł" in prompt:
        return {"dopasowania": {}}
    if "Napisz hasło do prywatnej wiki" in prompt:
        return ART_MD
    if "przygotuj materiały do nauki" in prompt:
        return {"pytania": [{"pytanie": "Klient mówi, że nie może się zalogować. Co robisz najpierw?",
                             "odpowiedzi": ["Sprawdzam tożsamość", "Rozłączam się", "Każę czekać", "Zakładam nowe konto"], "dobra": 0,
                             "wyjasnienie": "Najpierw bezpieczeństwo."},
                            {"pytanie": "Po ilu próbach blokuje się dostęp?", "odpowiedzi": ["1", "3", "10", "nigdy"], "dobra": 1, "wyjasnienie": "3."}],
                "scenki": [{"tytul": "Zablokowany dostęp", "klient": "właścicielka JDG", "sytuacja": "nie może zapłacić faktury",
                            "pierwsze_zdanie": "Dzień dobry, nie mogę się zalogować, a muszę zapłacić ZUS!", "dobre_kroki": ["Uspokój", "Sprawdź tożsamość"]}],
                "fiszki": [{"przod": "Co to BankowośćFirmowa24?", "tyl": "Bankowość internetowa dla firm."}]}
    if "krótką zajawkę" in prompt:
        return "To nagranie jest o blokadach dostępu."
    if "Popraw TYLKO" in prompt:
        return {"poprawki": {"0": "Dzień dobry, dziś o BankowośćFirmowa24.", "1": "zupełnie inne zdanie, które nie ma nic wspólnego z oryginałem xyz qq"}}
    if "Oceń, jak Aga" in prompt:
        return {"ocena": 4, "dobrze": ["spokój"], "popraw": ["dopytać o NIP"], "wzorcowa_odpowiedz": "Rozumiem…", "do_powtorki": []}
    if system.startswith("Grasz KLIENTA"):
        return "Dobrze, dziękuję."
    if system.startswith("Jesteś Sebastianem"):
        return "Najpierw sprawdzasz tożsamość klienta [Ź1]."
    return {} if as_json else ""


class NowaPraca(RekrutacjaBase):
    def setUp(self):
        super().setUp()
        self.NP = importlib.import_module(self.mod.__name__ + ".nowa_praca")
        for p in (patch.object(self.NP, "llm", side_effect=fake_llm), patch.object(self.NP, "model_name", lambda ctx: "qwen2.5:14b")):
            p.start()
            self.extra.append(p)

    def add_doc(self, text="Szkolenie: blokada dostępu.\n\nPełnomocnik w firmie."):
        return self.NP.add_file(self.ctx, "szkolenie.txt", lambda p: Path(p).write_text(text, encoding="utf-8"))

    def client(self, client=False):
        from werkzeug.security import generate_password_hash
        with self.R.db(self.ctx) as c:
            self.R.meta_set(c, "haslo", generate_password_hash("poprawne123"))
            self.R.meta_set(c, "onboarding", "gotowe")
        app = self.P.make_app(self.ctx, client=client)
        app.config.update(TESTING=True)
        cl = app.test_client()
        cl.post("/login", data={"haslo": "poprawne123"})
        with cl.session_transaction() as sess:
            sess["csrf"] = "t"
        return cl

    # ---------------------------------------------------------------- przebieg
    def test_dokument_do_wiki_cwiczen_i_wyszukiwania(self):
        fid = self.add_doc()
        self.NP.process(self.ctx, fid)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
            arts = {r["slug"]: r for r in c.execute("SELECT * FROM artykuly")}
            self.assertEqual(f["status"], "gotowe", f["info"])
            self.assertEqual(set(arts), {"blokada-dostepu-do-bankowoscfirmowa24", "pelnomocnik-w-firmie"})
            self.assertIn("Krok po kroku", arts["blokada-dostepu-do-bankowoscfirmowa24"]["tresc"])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pytania WHERE rodzaj='quiz'").fetchone()[0], 4)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pytania WHERE rodzaj='scenka'").fetchone()[0], 2)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM pojecia").fetchone()[0], 2)
        arts, segs = self.NP.search(self.ctx, "blokada")
        self.assertTrue(arts and segs)
        self.assertEqual([a["slug"] for a in self.NP.course(self.ctx)], ["blokada-dostepu-do-bankowoscfirmowa24", "pelnomocnik-w-firmie"])
        html = self.NP.md_html(ART_MD, {"pelnomocnik-w-firmie": "Pełnomocnik w firmie"})
        self.assertIn('href="/praca/wiki/pelnomocnik-w-firmie"', html)
        self.assertIn('class="wl-brak"', html)                         # link do nieistniejącego hasła — bez adresu
        self.assertIn('class="niepewne"', html)
        self.assertIn("<ol>", html)
        self.NP.process(self.ctx, self.add_doc("Drugie szkolenie o blokadzie."))   # ten sam temat → to samo hasło
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM artykuly").fetchone()[0], 2)

    def test_nagranie_podglad_potem_dokladna_z_mowcami_i_korekta(self):
        fid = self.NP.add_file(self.ctx, "szkolenie dzień 1.m4a", lambda p: Path(p).write_bytes(b"audio"))
        calls = []

        def fake_transcribe(ctx, fid_, src, on_progress=None, heavy=False):
            calls.append(heavy)
            on_progress and on_progress(0.5)
            wav = Path(ctx.folder()) / f"t{len(calls)}.wav"
            wav.write_bytes(b"x")
            segs = [{"od": 0.0, "do": 4.0, "tekst": "Dzień dobry, dziś o bankowość firmowa."}, {"od": 4.0, "do": 9.0, "tekst": "Blokada po trzech próbach."},
                    {"od": 70.0, "do": 75.0, "tekst": "Pełnomocnik w firmie."}]
            return segs, 75.0, ["Whisper"], wav
        turns = [{"od": 0, "do": 4.5, "mowca": "SPEAKER_01"}, {"od": 4.5, "do": 80, "mowca": "SPEAKER_00"}]
        with patch.object(self.NP, "transcribe", fake_transcribe), patch.object(self.NP, "diarize", lambda ctx, wav: (turns, "pyannote")):
            self.NP.process(self.ctx, fid)
        self.assertEqual(calls, [False, True])                           # najpierw szybki podgląd, potem ciężki przebieg
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
            segs = c.execute("SELECT * FROM segmenty WHERE plik=? ORDER BY nr", (fid,)).fetchall()
        self.assertEqual(f["status"], "gotowe", f["info"])
        self.assertIn("blokadach", f["zajawka"])
        self.assertEqual(f["etap"], "dokladna")
        self.assertEqual(json.loads(f["mowcy"]), {"Mówca 1": "Mówca 1", "Mówca 2": "Mówca 2"})
        self.assertEqual([s["mowca"] for s in segs], ["Mówca 1", "Mówca 2", "Mówca 2"])
        self.assertEqual(segs[0]["tekst"], "Dzień dobry, dziś o BankowośćFirmowa24.")    # korekta przyjęta, oryginał zachowany
        self.assertEqual(segs[0]["surowy"], "Dzień dobry, dziś o bankowość firmowa.")
        self.assertEqual(segs[1]["tekst"], "Blokada po trzech próbach.")       # „poprawka” zmieniająca sens — odrzucona
        self.assertIn("korekta: 1", f["jakosc"])

    def test_po_restarcie_wraca_do_przerwanego_etapu(self):
        fid = self.NP.add_file(self.ctx, "a.mp3", lambda p: Path(p).write_bytes(b"audio"))
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            c.execute("UPDATE pliki SET etap='podglad', status='dokladna' WHERE id=?", (fid,))
            c.commit()
        self.assertEqual(self.NP.next_job(self.ctx), fid)
        heavy = []

        def tr(ctx, f, src, on_progress=None, heavy_=False, **kw):
            heavy.append(kw.get("heavy", heavy_))
            w = Path(ctx.folder()) / "x.wav"
            w.write_bytes(b"x")
            return [{"od": 0.0, "do": 2.0, "tekst": "Blokada."}], 2.0, [], w
        with patch.object(self.NP, "transcribe", tr), patch.object(self.NP, "diarize", lambda ctx, wav: ([], "brak")):
            self.NP.process(self.ctx, fid)
        self.assertEqual(heavy, [True])                                  # podgląd już był — tylko dokładny przebieg

    # ---------------------------------------------------------------- poufność
    def test_firma_z_ustawien(self):
        for name in ("nowa_praca.py", "praca_panel.py", "szablony/praca_start.html"):
            src = (HERE / "dodatki" / "rekrutacja" / name).read_text(encoding="utf-8")
            self.assertNotRegex(re.sub(r"„X”, „iX”|NIE inna firma", "", src), r"PKO")
        self.assertIn("Firma", self.NP.STANOWISKO)
        self.assertIn("BankowośćFirmowa24", self.NP.SLOWNIK_PROMPT)
        fid = self.add_doc()
        self.NP.process(self.ctx, fid)
        self.assertEqual(self.NP.redo_all(self.ctx), 1)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM artykuly").fetchone()[0], 0)
            self.assertEqual(c.execute("SELECT status FROM pliki").fetchone()[0], "czeka")
            self.assertGreater(c.execute("SELECT COUNT(*) FROM segmenty").fetchone()[0], 0)   # transkrypcja zostaje
        self.NP.process(self.ctx, fid)
        self.assertEqual(len(self.NP.course(self.ctx)), 2)
        self.NP.redo_all(self.ctx, transcription=True)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            self.assertEqual(c.execute("SELECT etap FROM pliki").fetchone()[0], "")

    def test_model_chmurowy_zablokowany(self):
        for m in ("gpt-oss:120b-cloud", "deepseek-v3.1:671b-cloud", "qwen3-coder:480b-cloud", ""):
            with self.assertRaises(self.NP.Poufne):
                self.NP.guard_model(m)
        self.assertEqual(self.NP.guard_model("qwen2.5:14b"), "qwen2.5:14b")
        fid = self.add_doc()
        with patch.object(self.NP, "model_name", lambda ctx: "gpt-oss:120b-cloud"):
            self.NP.process(self.ctx, fid)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
            self.assertEqual(f["status"], "blad")
            self.assertIn("chmurze", f["info"])
            self.assertEqual(c.execute("SELECT COUNT(*) FROM segmenty").fetchone()[0], 0)   # nic nie zostało nawet odczytane

    def test_kod_nie_wychodzi_poza_maca(self):
        for name in ("nowa_praca.py", "praca_panel.py"):
            src = (HERE / "dodatki" / "rekrutacja" / name).read_text(encoding="utf-8")
            code = re.sub(r'(?s)""".*?"""|#[^\n]*', "", src)                  # bez opisów i komentarzy
            self.assertNotRegex(code, r"(?i)gemini|generativelanguage|openai|anthropic|whatsapp\.send|send_text|ctx\.ask\(")
            self.assertEqual(sorted(set(re.findall(r"https?://[^\s\"'/]+", src))), ["http://127.0.0.1:11434"] if name == "nowa_praca.py" else [])

    # ---------------------------------------------------------------- panel
    def test_panel_witaj_wiki_nauka_czat_pdf(self):
        fid = self.add_doc()
        self.NP.process(self.ctx, fid)
        cl = self.client()
        r = cl.get("/praca")
        self.assertIn("Cześć Aga, witaj w nowej pracy", r.get_data(as_text=True))
        self.assertIn("Szkolenie: blokada", cl.get(f"/praca/plik/{fid}").get_data(as_text=True))
        art = cl.get("/praca/wiki/blokada-dostepu-do-bankowoscfirmowa24").get_data(as_text=True)
        self.assertIn("Odblokuj dostęp", art)
        self.assertIn('href="/praca/wiki/pelnomocnik-w-firmie"', art)
        self.assertIn("Zapytaj Sebastiana o to hasło", art)
        self.assertIn("blokada", cl.get("/praca/wiki?q=blokada").get_data(as_text=True).lower())
        q = cl.post("/praca/quiz/blokada-dostepu-do-bankowoscfirmowa24", data={"csrf": "t", "q1": "0", "q2": "2"}).get_data(as_text=True)
        self.assertIn("Wynik: 1/2", q)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            sid = c.execute("SELECT id FROM pytania WHERE rodzaj='scenka' LIMIT 1").fetchone()[0]
        self.assertIn("muszę zapłacić ZUS", cl.get(f"/praca/scenka/{sid}").get_data(as_text=True))
        s2 = cl.post(f"/praca/scenka/{sid}", data={"csrf": "t", "tekst": "Spokojnie, sprawdzę to."}).get_data(as_text=True)
        self.assertIn("Dobrze, dziękuję.", s2)
        self.assertIn("Ocena: 4/5", cl.post(f"/praca/scenka/{sid}", data={"csrf": "t", "akcja": "ocen"}).get_data(as_text=True))
        self.assertIn("Co to BankowośćFirmowa24?", cl.get("/praca/fiszki").get_data(as_text=True))
        self.assertIn("Pełnomocnik", cl.get("/praca/slowniczek").get_data(as_text=True))
        ans = cl.post("/praca/czat", data={"csrf": "t", "pytanie": "Co robię przy blokadzie?", "slug": "blokada-dostepu-do-bankowoscfirmowa24"}).get_json()
        self.assertTrue(ans["ok"])
        self.assertTrue(ans["zrodla"])
        self.assertEqual(cl.post("/praca/czat", data={"pytanie": "x"}).status_code, 400)     # bez CSRF
        pdf = cl.get("/praca/podrecznik.pdf")
        self.assertEqual(pdf.mimetype, "application/pdf")
        self.assertTrue(pdf.data.startswith(b"%PDF"))
        cl.post(f"/praca/plik/{fid}/popraw", data={"csrf": "t", "nr": "0", "tekst": "Szkolenie: blokada dostępu (poprawione)."})
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            s = c.execute("SELECT * FROM segmenty WHERE plik=? AND nr=0", (fid,)).fetchone()
        self.assertEqual((s["tekst"], s["poprawiony"]), ("Szkolenie: blokada dostępu (poprawione).", 1))

    def test_wgrywanie_i_tryb_praca(self):
        cl = self.client()
        from io import BytesIO
        r = cl.post("/praca/wgraj", data={"csrf": "t", "plik": [(BytesIO(b"tekst"), "notatki.txt"), (BytesIO(b"x"), "zly.exe")]},
                    headers={"X-Requested-With": "fetch"}, content_type="multipart/form-data")
        j = r.get_json()
        self.assertEqual(len(j["id"]), 1)
        self.assertTrue(j["bledy"])
        self.assertNotEqual(cl.get("/").headers.get("Location", ""), "/praca")
        self.ctx.set_setting("tryb", "praca")
        self.assertTrue(cl.get("/").headers["Location"].endswith("/praca"))

    def test_bez_logowania_i_w_panelu_klienta_niedostepne(self):
        app = self.P.make_app(self.ctx)
        app.config.update(TESTING=True)
        self.assertIn("/login", app.test_client().get("/praca").headers.get("Location", ""))
        self.assertEqual(self.client(client=True).get("/praca").status_code, 404)

    def test_powitanie_mail(self):
        with self.R.db(self.ctx) as c:
            self.R.meta_set(c, "adres_panelu", "http://mac.tail.ts.net:8790")
            self.R.meta_set(c, "skrzynka_sebastiana", "seb@gmail.com")
        with patch.object(self.R, "mailboxes", lambda c: ("aga@gmail.com", "seb@gmail.com")), \
                patch.object(self.R, "secret", lambda ctx, n: "haslo-aplikacji"):
            rc = self.mod.cmd_praca(self.ctx, ["powitanie", "asystentka@example.com"])
        self.assertEqual(rc, 0)
        m = self.sent[-1]
        self.assertEqual(m["to"], "asystentka@example.com")
        self.assertIn("witaj w nowej pracy", m["subject"])
        self.assertIn("http://mac.tail.ts.net:8790/praca", m["html"])
        self.assertIn("wdrażamy się razem", m["body"])
        self.assertEqual(self.ctx.settings()["tryb"], "praca")


if __name__ == "__main__":
    unittest.main()
