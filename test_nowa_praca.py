"""Testy „Nowej pracy” (2.48.0): nagrania szkoleń → transkrypcja → wiki, nauka, czat. Bez Ollamy, Whispera i sieci — udawane.
Najważniejsze: nic nie idzie poza Maca (blokada modeli chmurowych, brak zewnętrznych adresów w kodzie)."""
import contextlib, io, importlib, json, os, re, unittest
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


CHAPTER_CALLS = []


ODSIEW_CALLS, EXTRACT_CALLS, EXPLAIN_CALLS = [], [], []


def fake_llm(ctx, prompt, as_json=False, max_tokens=0, temperature=0, system="", num_ctx=None):
    if "Wyjaśnij Adze, DLACZEGO" in prompt:
        EXPLAIN_CALLS.append(prompt)
        return {"wyjasnienie": f"Bo tak działa bankowość firmowa (wersja {len(EXPLAIN_CALLS)}).", "zapamietaj": "Firmy logują się do BankowośćFirmowa24."}
    if "ZADANIE 1 — ZBĘDNE" in prompt:
        ODSIEW_CALLS.append(prompt)
        lines = dict(re.findall(r"^(\d+): \[[^\]]*\] (.*)$", prompt, re.M))
        cut = [int(n) for n, t in lines.items() if re.search(r"słychać|kawa|weekend|WSZYSTKO", t)]
        dark = [{"nr": int(n), "fragment": "mobilny autoryzować", "dlaczego": "przekręcona nazwa"} for n, t in lines.items() if "autoryzować" in t]
        return {"zbedne": [{"od": n, "do": n, "powod": "powitanie i pogaduszki"} for n in cut], "niejasne": dark}
    if "Aga je sprawdziła i wyjaśniła" in prompt:
        return {"tekst": "Potwierdzasz przelew w aplikacji Autoryzator.", "termin": "Autoryzator"}
    if "Wypisz TEMATY" in prompt:
        EXTRACT_CALLS.append(prompt)
        marks = re.findall(r"\[\?\d+\]", prompt.split("FRAGMENT:")[-1])
        if marks:
            return {"tematy": [{"tytul": "Autoryzacja przelewów", "od": "0:20", "prosto": "Przelew trzeba potwierdzić.",
                                "punkty": [f"Potwierdzasz w aplikacji {m}" for m in marks]}]}
        return {"tematy": [
            {"tytul": "Blokada dostępu do BankowośćFirmowa24", "od": "0:05", "prosto": "Gdy klient 3 razy pomyli hasło, dostęp się blokuje.",
             "punkty": ["blokada po 3 próbach"], "procedury": [{"nazwa": "Odblokowanie", "kroki": ["Sprawdź tożsamość", "Kliknij Odblokuj dostęp"]}],
             "pojecia": [{"termin": "BankowośćFirmowa24", "wyjasnienie": "bankowość internetowa dla firm"}], "klient": ["Nie mogę się zalogować"]},
            {"tytul": "Pełnomocnik w firmie", "od": "1:10", "prosto": "Osoba, która może działać w imieniu firmy.",
             "pojecia": [{"termin": "Pełnomocnik", "wyjasnienie": "osoba upoważniona przez firmę"}]}]}
    if "Masz listę haseł" in prompt:
        return {"dopasowania": {}}
    if "Napisz hasło do prywatnej wiki" in prompt:
        marks = re.findall(r"\[\?\d+\]", prompt.split("NOTATKI:")[-1])
        return ART_MD + "".join(f"\n- Przelew potwierdzasz w aplikacji {m}" for m in dict.fromkeys(marks))
    if "przygotuj materiały do nauki" in prompt:
        return {"pytania": [{"pytanie": "Klient mówi, że nie może się zalogować. Co robisz najpierw?",
                             "odpowiedzi": ["Sprawdzam tożsamość", "Rozłączam się", "Każę czekać", "Zakładam nowe konto"], "dobra": 0,
                             "wyjasnienie": "Najpierw bezpieczeństwo."},
                            {"pytanie": "Po ilu próbach blokuje się dostęp?", "odpowiedzi": ["1", "3", "10", "nigdy"], "dobra": 1, "wyjasnienie": "3."}],
                "scenki": [{"tytul": "Zablokowany dostęp", "klient": "właścicielka JDG", "sytuacja": "nie może zapłacić faktury",
                            "pierwsze_zdanie": "Dzień dobry, nie mogę się zalogować, a muszę zapłacić ZUS!", "dobre_kroki": ["Uspokój", "Sprawdź tożsamość"]}],
                "fiszki": [{"przod": "Co to BankowośćFirmowa24?", "tyl": "Bankowość internetowa dla firm."}]}
    if "Układasz JEDNĄ spójną książkę" in prompt:
        slugs = re.findall(r"^- ([a-z0-9-]+):", prompt, re.M)
        half = max(1, len(slugs) // 2)
        return {"czesci": [{"tytul": "Pierwsze kroki", "rozdzialy": [{"tytul": "Kiedy klient nie może się zalogować", "cel": "Pomożesz się zalogować.",
                                                                    "hasla": slugs[:half]}]},
                           {"tytul": "Firma i ludzie", "rozdzialy": [{"tytul": "Kto może działać w imieniu firmy", "cel": "Rozpoznasz pełnomocnika.",
                                                                     "hasla": slugs[half:]}]}] if slugs[half:] else
                [{"tytul": "Nowe tematy", "rozdzialy": [{"tytul": "Nowy rozdział", "cel": "", "hasla": slugs}]}]}
    if "Piszesz rozdział" in prompt:
        CHAPTER_CALLS.append(prompt)
        return """# Tytuł, który i tak usuwam
Ten rozdział pomoże Ci w rozmowie z klientem. 😊
## Jak to działa
Klient loguje się do **BankowośćFirmowa24**.
> ZAPAMIĘTAJ: blokada po trzech próbach.
> Odblokowanie robisz po sprawdzeniu tożsamości.
1. Sprawdź tożsamość.
2. Kliknij Odblokuj dostęp.
Klient: Nie mogę się zalogować!
Aga: Spokojnie, sprawdzimy to razem.
> UWAGA: nigdy nie pytaj o pełne hasło.
## Podsumowanie
- blokada po 3 próbach"""
    if "Napisz wstęp do książki" in prompt:
        return "## Witaj w nowej pracy\nTo Twoja książka.\n## Jak korzystać z tej książki\nCzytaj po kolei."
    if "Streść rozdział" in prompt:
        return {"streszczenie": "Rozdział o logowaniu i uprawnieniach.", "najwazniejsze": ["login + hasło"], "w_rozmowie": ["klient zapomniał hasła"]}
    if "wrzuciła materiał" in prompt:
        return "To podręcznik do BankowośćFirmowa24."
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
        self.real_prefetch = self.NP.prefetch_explanation
        for p in (patch.object(self.NP, "llm", side_effect=fake_llm), patch.object(self.NP, "model_name", lambda ctx: "qwen2.5:14b"),
                  patch.object(self.NP, "prefetch_explanation", lambda ctx, cid: None)):   # bez wątków w tle w testach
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
        self.assertEqual(f["etap"], "odsiew")                            # 2.50: po dokładnej — odsiew, potem opracowanie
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
        """2.57: firma, stanowisko i słownik tylko z data/prywatne.json — w kodzie żadnych nazw pracodawcy."""
        import prywatne as PRV
        for name in ("nowa_praca.py", "praca_panel.py", "ksiega.py", "szablony/praca_start.html"):
            src = (HERE / "dodatki" / "rekrutacja" / name).read_text(encoding="utf-8")
            self.assertNotRegex(src, r"\bBank [A-Z]|S\.A\.|contact center")
        self.assertEqual((self.NP.BANK, self.NP.STANOWISKO, self.NP.SLOWNIK_PROMPT),
                         (PRV.get("praca_firma"), PRV.get("praca_stanowisko"), PRV.get("praca_slownik")))
        self.assertIn(self.NP.BANK, self.NP.KOREKTA_PROMPT)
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


class Ksiazki(NowaPraca):
    """2.48.2 — gotowe PDF-y, prezentacje i dokumenty: strony, spis treści → rozdziały, OCR skanów, streszczenia, źródła ze stroną."""

    def make_pdf(self, path):
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        from PIL import Image
        img = Path(self.ctx.folder()) / "skan.png"
        Image.new("RGB", (200, 120), "white").save(img)
        c = canvas.Canvas(str(path), pagesize=A4)
        texts = ["Logowanie do BankowośćFirmowa24. Klient loguje się loginem i hasłem. " * 6,
                 "Blokada po trzech błędnych próbach. Odblokowanie w systemie. " * 6,
                 "Uprawnienia użytkowników w firmie. Pełnomocnik dostaje dostęp. " * 6, None]
        for i, t in enumerate(texts, 1):
            if i == 1:
                c.bookmarkPage("r1"); c.addOutlineEntry("Logowanie do BankowośćFirmowa24", "r1", level=0)
            if i == 3:
                c.bookmarkPage("r2"); c.addOutlineEntry("Uprawnienia użytkowników", "r2", level=0)
            if t:
                y = 780
                for k in range(0, len(t), 90):
                    c.drawString(60, y, t[k:k + 90]); y -= 16
            else:
                c.drawImage(str(img), 60, 500, 200, 120)          # strona ze skanu — sam obrazek
            c.showPage()
        c.save()

    def test_pdf_strony_rozdzialy_ocr_i_panel(self):
        K = importlib.import_module(self.mod.__name__ + ".ksiazki")
        fid = self.NP.add_file(self.ctx, "Podręcznik BankowośćFirmowa24.pdf", self.make_pdf)
        with patch.object(K, "ocr_png", lambda png: "Tekst ze skanu: limity przelewów dla firm."):
            self.NP.process(self.ctx, fid)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
            ch = c.execute("SELECT * FROM rozdzialy WHERE plik=? ORDER BY nr", (fid,)).fetchall()
            pages = sorted({r["od"] for r in c.execute("SELECT od FROM segmenty WHERE plik=?", (fid,))})
        self.assertEqual(f["status"], "gotowe", f["info"])
        self.assertEqual((f["rodzaj"], f["strony"]), ("dokument", 4))
        self.assertIn("OCR (Tesseract) na 1", f["jakosc"])
        self.assertIn("podręcznik", f["zajawka"])
        self.assertEqual([(r["tytul"], r["od"], r["do_"]) for r in ch], [("Logowanie do BankowośćFirmowa24", 1, 2), ("Uprawnienia użytkowników", 3, 4)])
        self.assertTrue(all("logowaniu" in r["streszczenie"] for r in ch))
        self.assertEqual(pages, [1.0, 2.0, 3.0, 4.0])
        self.assertEqual(self.NP.mmss(3, "dokument"), "s. 3")
        arts, segs = self.NP.search(self.ctx, "limity przelewów")
        self.assertTrue(segs and segs[0]["od"] == 4.0)                       # tekst z OCR w wyszukiwarce, ze stroną
        cl = self.client()
        book = cl.get(f"/praca/ksiazka/{fid}").get_data(as_text=True)
        self.assertIn("Uprawnienia użytkowników", book)
        self.assertIn("Rozdział o logowaniu", book)
        self.assertIn("Prowadź mnie przez ten materiał", book)
        self.assertIn("Podręcznik BankowośćFirmowa24.pdf", cl.get("/praca/ksiazki").get_data(as_text=True))
        view = cl.get(f"/praca/plik/{fid}?t=3").get_data(as_text=True)
        self.assertIn(f"/praca/plik/{fid}/oryginal#page=3", view)
        self.assertIn('id="p3"', view)
        self.assertTrue(cl.get(f"/praca/plik/{fid}/oryginal").data.startswith(b"%PDF"))
        r = cl.get(f"/praca/kurs?plik={fid}")
        self.assertIn(f"ks={fid}", r.headers["Location"])
        self.assertIn("s. 1", cl.get("/praca/wiki/blokada-dostepu-do-bankowoscfirmowa24").get_data(as_text=True))   # źródło ze stroną
        self.assertTrue(cl.get(f"/praca/podrecznik.pdf?plik={fid}").data.startswith(b"%PDF"))

    def test_prezentacja_slajdy_i_word_z_naglowkami(self):
        from pptx import Presentation
        import docx
        K = importlib.import_module(self.mod.__name__ + ".ksiazki")

        def pptx(path):
            pr = Presentation()
            for t in ("Logowanie", "Uprawnienia"):
                sl = pr.slides.add_slide(pr.slide_layouts[1])
                sl.shapes.title.text = t
                sl.placeholders[1].text = f"{t}: szczegóły dla klientów firmowych w BankowośćFirmowa24."
            pr.save(str(path))
        fid = self.NP.add_file(self.ctx, "Szkolenie.pptx", pptx)
        self.NP.process(self.ctx, fid)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
        self.assertEqual((f["status"], f["rodzaj"], f["strony"]), ("gotowe", "prezentacja", 2))
        self.assertEqual(self.NP.mmss(2, "prezentacja"), "slajd 2")

        def word(path):
            d = docx.Document()
            for h in ("Rozdział A", "Rozdział B"):
                d.add_heading(h, level=1)
                for _ in range(3):
                    d.add_paragraph(f"{h}: treść o obsłudze klienta firmowego. " * 20)
            d.save(str(path))
        p = Path(self.ctx.folder()) / "w.docx"
        word(p)
        pages, toc, _ = K.read_document(p)
        self.assertEqual([t for _, t, _ in toc], ["Rozdział A", "Rozdział B"])
        chaps = K.chapters(toc, pages, "tekst")
        self.assertEqual([c[0] for c in chaps], ["Rozdział A", "Rozdział B"])
        self.assertEqual(chaps[0][1], 1)
        self.assertEqual(K.chapters([], [(i, "x") for i in range(1, 26)], "dokument")[-1], ("S. 21–25", 21, 25))


class Porzadki(NowaPraca):
    """2.50.0 — odsiew zbędnego gadania i niejasne miejsca do sprawdzenia (klik w wiki/PDF → odsłuch → poprawka)."""

    def setUp(self):
        super().setUp()
        self.PZ = importlib.import_module(self.mod.__name__ + ".porzadki")
        self.KS = importlib.import_module(self.mod.__name__ + ".ksiega")
        ODSIEW_CALLS.clear()
        EXTRACT_CALLS.clear()

    def recording(self, segs):
        fid = self.NP.add_file(self.ctx, "szkolenie dzień 2.m4a", lambda p: Path(p).write_bytes(b"audio"))

        def tr(ctx, f, src, on_progress=None, heavy=False):
            w = Path(ctx.folder()) / f"w{heavy}.wav"
            w.write_bytes(b"x")
            return [dict(x) for x in segs], 120.0, [], w
        with patch.object(self.NP, "transcribe", tr), patch.object(self.NP, "diarize", lambda ctx, wav: ([], "brak")):
            self.NP.process(self.ctx, fid)
        return fid

    SEGS = [{"od": 0.0, "do": 5.0, "tekst": "Dzień dobry wszystkim, czy mnie słychać? Jak minął weekend?"},
            {"od": 5.0, "do": 9.0, "tekst": "Zanim zaczniemy — kawa jest w kuchni."},
            {"od": 20.0, "do": 26.0, "tekst": "Przelew potwierdzasz w aplikacji mobilny autoryzować i gotowe."},
            {"od": 30.0, "do": 36.0, "tekst": "Blokada dostępu następuje po trzech nieudanych próbach logowania.", "pewnosc": -1.4},
            {"od": 40.0, "do": 46.0, "tekst": "Pełnomocnik może działać w imieniu firmy."}]

    def test_odsiew_watpliwosci_wiki_i_poprawka(self):
        fid = self.recording(self.SEGS)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            f = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
            segs = c.execute("SELECT * FROM segmenty WHERE plik=? ORDER BY nr", (fid,)).fetchall()
            ws = c.execute("SELECT * FROM watpliwosci ORDER BY nr").fetchall()
        self.assertEqual(f["status"], "gotowe", f["info"])
        self.assertEqual([s["zbedne"] for s in segs], [1, 1, 0, 0, 0])              # powitanie i kawa wycięte
        self.assertEqual(segs[0]["zbedne_powod"], "powitanie i pogaduszki")
        self.assertIn("wycięte zbędne gadanie: 2", f["jakosc"])
        self.assertEqual([(w["nr"], bool(w["fragment"])) for w in ws], [(2, True), (3, False)])   # model + niska pewność Whispera
        fragment = "\n".join(EXTRACT_CALLS)
        self.assertNotIn("słychać", fragment)                                       # gadanie nie idzie do wiedzy
        self.assertNotIn("kawa", fragment)
        self.assertIn(f"[?{ws[0]['id']}]", fragment)
        (self.NP.folder(self.ctx) / "pliki" / f"{fid:04d}_odsluch.m4a").write_bytes(b"m4a")
        cl = self.client()
        page = cl.get("/praca/wiki/autoryzacja-przelewow").get_data(as_text=True)
        self.assertIn(f'href="/praca/watpliwosc/{ws[0]["id"]}"', page)
        self.assertIn("Do sprawdzenia (2)", page)
        w = cl.get(f"/praca/watpliwosc/{ws[0]['id']}").get_data(as_text=True)
        self.assertIn("mobilny autoryzować", w)
        self.assertIn(f"/praca/plik/{fid}/odsluch", w)
        self.assertIn("Autoryzacja przelewów", w)                                  # które hasła to dotyczy
        r = cl.post(f"/praca/watpliwosc/{ws[0]['id']}", data={"csrf": "t", "akcja": "popraw", "tekst": "to jest Autoryzator",
                                                              "dalej": "1"})
        self.assertIn(f"/praca/watpliwosc/{ws[1]['id']}", r.headers["Location"])     # od razu następne miejsce
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            seg = c.execute("SELECT * FROM segmenty WHERE plik=? AND nr=2", (fid,)).fetchone()
            self.assertEqual(seg["tekst"], "Potwierdzasz przelew w aplikacji Autoryzator.")
            self.assertIn("autoryzować", seg["surowy"])
            self.assertEqual([r[0] for r in c.execute("SELECT termin FROM slownik")], ["Autoryzator"])
            self.assertNotEqual(c.execute("SELECT odswiez FROM pliki WHERE id=?", (fid,)).fetchone()[0], "")
        self.assertIn("Autoryzator", self.NP.own_terms(self.ctx))
        page = cl.get("/praca/wiki/autoryzacja-przelewow").get_data(as_text=True)
        self.assertNotIn(f'/praca/watpliwosc/{ws[0]["id"]}"', page)                  # wyjaśnione — znacznik znika
        cl.post(f"/praca/watpliwosc/{ws[1]['id']}", data={"csrf": "t", "akcja": "pomin"})
        self.assertEqual(self.PZ.count_open(self.ctx), 0)
        self.assertEqual(self.PZ.apply_due(self.ctx), 0)                             # czeka kwadrans na kolejne poprawki
        self.assertEqual(self.PZ.apply_due(self.ctx, force=True), 1)
        self.assertEqual(self.NP.next_job(self.ctx), fid)
        self.NP.process(self.ctx, fid)                                                # przebudowa bez ponownego odsiewu
        self.assertEqual(len(ODSIEW_CALLS), 1)
        self.assertIn("Autoryzator", EXTRACT_CALLS[-1])
        self.assertIn("Do sprawdzenia", cl.get("/praca/watpliwosci").get_data(as_text=True))

    def test_wyciete_lista_przywroc_i_wytnij(self):
        fid = self.recording(self.SEGS)
        cl = self.client()
        page = cl.get("/praca/wyciete").get_data(as_text=True)
        self.assertIn("powitanie i pogaduszki", page)
        self.assertIn("czy mnie słychać", page)
        self.assertEqual(len(self.PZ.cut_ranges(self.ctx)), 1)                       # dwa sąsiednie kawałki = jeden odcinek
        plik = cl.get(f"/praca/plik/{fid}").get_data(as_text=True)
        self.assertIn('class="seg cut"', plik)
        self.assertIn("⚠ do sprawdzenia", plik)
        cl.post("/praca/wyciete/przywroc", data={"csrf": "t", "plik": fid, "od": 0, "do": 1})
        cl.post(f"/praca/plik/{fid}/wytnij", data={"csrf": "t", "od": 4})
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            self.assertEqual([r[0] for r in c.execute("SELECT zbedne FROM segmenty WHERE plik=? ORDER BY nr", (fid,))], [0, 0, 0, 0, 1])
        self.assertEqual(self.PZ.apply_due(self.ctx, force=True), 1)
        self.NP.process(self.ctx, fid)
        self.assertIn("słychać", EXTRACT_CALLS[-1])                                  # przywrócone wraca do wiedzy
        self.assertNotIn("Pełnomocnik może", EXTRACT_CALLS[-1])

    def test_bezpiecznik_nie_wycina_wszystkiego(self):
        fid = self.recording([{"od": float(i), "do": i + 1.0, "tekst": f"WSZYSTKO zbędne {i}"} for i in range(5)])
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            self.assertEqual(c.execute("SELECT SUM(zbedne) FROM segmenty WHERE plik=?", (fid,)).fetchone()[0], 0)
            self.assertIn("odsiew wstrzymany", c.execute("SELECT jakosc FROM pliki WHERE id=?", (fid,)).fetchone()[0])

    def test_od_nowa_z_odsiewem(self):
        self.recording(self.SEGS)
        self.NP.redo_all(self.ctx, sift=True)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            self.assertEqual(c.execute("SELECT etap FROM pliki").fetchone()[0], "dokladna")
            self.assertEqual(c.execute("SELECT SUM(zbedne) FROM segmenty").fetchone()[0], 0)
        self.NP.process(self.ctx, self.NP.next_job(self.ctx))
        self.assertEqual(len(ODSIEW_CALLS), 2)

    def test_odnosnik_w_podreczniku_pdf_i_epub(self):
        import zipfile
        from pypdf import PdfReader
        self.recording(self.SEGS)
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            wid = c.execute("SELECT id FROM watpliwosci WHERE fragment<>''").fetchone()[0]
        panel = importlib.import_module(self.mod.__name__ + ".panel")
        with patch.object(panel, "panel_url", lambda ctx: "http://mac.tailnet:8790"):
            with patch.dict(globals(), {}):
                book = self.KS.load_book(self.ctx)
                book["rozdzialy"] = [{"nr": 1, "czesc": "A", "tytul": "R", "cel": "", "quiz": [], "scenki": [], "zrodla": [],
                                      "tresc": f"Potwierdzasz w aplikacji [?{wid}].\nInne zdanie [?999999]."}]
                for ch in book["rozdzialy"]:
                    ch["tresc"] = self.PZ.live_markers(self.ctx, ch["tresc"])
                self.KS.render_pdf(self.ctx, book, Path(self.ctx.folder()) / "k.pdf")
                self.KS.render_epub(self.ctx, book, Path(self.ctx.folder()) / "k.epub")
        rd = PdfReader(str(Path(self.ctx.folder()) / "k.pdf"))
        uris = [a.get_object()["/A"].get("/URI") for p in rd.pages for a in p.get("/Annots", []) or [] if "/A" in a.get_object()]
        self.assertIn(f"http://mac.tailnet:8790/praca/watpliwosc/{wid}", uris)
        self.assertNotIn("http://mac.tailnet:8790/praca/watpliwosc/999999", uris)  # nieznane / wyjaśnione — bez odnośnika
        ch = zipfile.ZipFile(Path(self.ctx.folder()) / "k.epub").read("OEBPS/rozdzial-01.xhtml").decode()
        self.assertIn(f'href="http://mac.tailnet:8790/praca/watpliwosc/{wid}"', ch)

    def test_dyktowanie_lokalnie(self):
        with patch.object(self.PZ.subprocess, "run", lambda cmd, **kw: Path(cmd[-1]).write_bytes(b"wav")), \
                patch.object(self.NP, "duration", lambda p: 3.0), \
                patch.object(self.NP, "run_whisper", lambda wav, model, total, on_progress=None, extra_terms="": [{"tekst": "Autoryzator"}]):
            r = self.client().post("/praca/dyktuj", data={"csrf": "t", "nagranie": (io.BytesIO(b"webm"), "d.webm")},
                                   content_type="multipart/form-data")
        self.assertEqual(r.get_json(), {"ok": True, "tekst": "Autoryzator"})


class Fiszki(NowaPraca):
    """2.51.0 — „jeszcze nie” nie powtarza tej samej fiszki od razu; wyjaśnienie odpowiedzi."""
    locals().update({k: None for k in dir(NowaPraca) if k.startswith("test_")})   # bez powtarzania testów klasy bazowej

    def cards(self):
        EXPLAIN_CALLS.clear()
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            c.execute("INSERT INTO artykuly(slug, tytul, tresc, streszczenie, kolejnosc, gotowy) VALUES('logowanie', 'Logowanie', "
                      "'## W skrócie\nFirmy logują się do BankowośćFirmowa24 [?7].', 'x', 1, 1)")
            for i in range(8):
                c.execute("INSERT INTO fiszki(artykul, przod, tyl) VALUES('logowanie', ?, ?)", (f"Pytanie {i}", f"Odpowiedź {i}"))
            c.commit()

    def test_nie_wiem_wraca_po_kilku_innych(self):
        self.cards()
        first = self.NP.cards_due(self.ctx, 1)[0]
        self.NP.card_answer(self.ctx, first["id"], False)
        seen = []
        for _ in range(5):                                       # odstęp domyślnie 5 — przez 5 odpowiedzi jej nie ma
            card = self.NP.cards_due(self.ctx, 1)[0]
            self.assertNotEqual(card["id"], first["id"])
            seen.append(card["id"])
            self.NP.card_answer(self.ctx, card["id"], True)
        self.assertIn(first["id"], [c["id"] for c in self.NP.cards_due(self.ctx, 10)][:3])    # potem wraca
        self.assertEqual(self.NP.cards_left(self.ctx), 3)        # 8 − 5 opanowanych dziś

    def test_ostatnia_fiszka_wraca_mimo_odstepu(self):
        self.cards()
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            c.execute("DELETE FROM fiszki WHERE przod<>'Pytanie 0'")
            c.commit()
        only = self.NP.cards_due(self.ctx, 1)[0]
        self.NP.card_answer(self.ctx, only["id"], False)
        self.assertEqual(self.NP.cards_due(self.ctx, 1)[0]["id"], only["id"])   # nie ma innych — nauka się nie zacina

    def test_losowa_kolejnosc(self):
        self.cards()
        orders = {tuple(c["id"] for c in self.NP.cards_due(self.ctx, 8)) for _ in range(12)}
        self.assertGreater(len(orders), 1)

    def test_wyjasnienie(self):
        self.cards()
        with patch.object(self.NP, "prefetch_explanation") as pre:
            cl = self.client()
            page = cl.get("/praca/fiszki").get_data(as_text=True)
            self.assertIn("Wyświetl wyjaśnienie", page)
            self.assertIn("wróci za kilka innych fiszek", page)
            pre.assert_called_once()
            cid = pre.call_args[0][1]
            r = cl.post(f"/praca/fiszki/{cid}/wyjasnienie", data={"csrf": "t"}).get_json()
            self.assertTrue(r["ok"])
            self.assertIn("Bo tak działa bankowość firmowa (wersja 1)", r["html"])
            self.assertIn("<strong>Zapamiętaj:</strong>", r["html"])
            self.assertNotIn("[?7]", EXPLAIN_CALLS[0])           # znaczniki wątpliwości nie idą do modelu
            cl.post(f"/praca/fiszki/{cid}/wyjasnienie", data={"csrf": "t"})
            self.assertEqual(len(EXPLAIN_CALLS), 1)              # drugi raz z zapisu, bez modelu
            r = cl.post(f"/praca/fiszki/{cid}/wyjasnienie", data={"csrf": "t", "od_nowa": "1"}).get_json()
            self.assertIn("wersja 2", r["html"])                 # „wyjaśnij inaczej”
            self.assertEqual(cl.post("/praca/fiszki/999999/wyjasnienie", data={"csrf": "t"}).status_code, 404)

    def test_wyjasnienie_w_tle(self):
        self.cards()
        cid = self.NP.cards_due(self.ctx, 1)[0]["id"]
        started = []
        with patch.object(self.NP.threading, "Thread", lambda target, **kw: started.append(target) or type("T", (), {"start": lambda s: None})()):
            self.real_prefetch(self.ctx, cid)
            self.real_prefetch(self.ctx, cid)                    # już w toku — drugi raz nie startuje
        self.assertEqual(len(started), 1)
        started[0]()
        with contextlib.closing(self.NP.db(self.ctx)) as c:
            self.assertIn("bankowość firmowa", c.execute("SELECT wyjasnienie FROM fiszki WHERE id=?", (cid,)).fetchone()[0])


class Ksiega(NowaPraca):
    """2.49.0 — jedna wspólna książka (PDF + EPUB) ze wszystkich materiałów; nowa wiedza = nowe rozdziały."""

    def setUp(self):
        super().setUp()
        self.KS = importlib.import_module(self.mod.__name__ + ".ksiega")
        CHAPTER_CALLS.clear()

    def test_ksiazka_pdf_epub(self):
        import zipfile
        import xml.etree.ElementTree as ET
        from pypdf import PdfReader
        self.NP.process(self.ctx, self.add_doc())
        self.assertEqual(self.KS.meta_get(self.ctx, "ksiega_nieaktualna"), "1")       # po opracowaniu pliku — do złożenia
        self.assertTrue(self.KS.build_if_needed(self.ctx))
        st = self.KS.status(self.ctx)
        self.assertEqual((st["etap"], st["rozdzialy"], st["czesci"]), ("gotowe", 2, 2))
        rd = PdfReader(str(self.KS.pdf_path(self.ctx)))
        flat = []

        def walk(o):
            for x in o:
                walk(x) if isinstance(x, list) else flat.append(x.title)
        walk(rd.outline)
        for t in ("Spis treści", "Wstęp", "Pierwsze kroki", "1. Kiedy klient nie może się zalogować", "Jak to działa", "Słowniczek"):
            self.assertIn(t, flat)
        text = " ".join(p.extract_text() for p in rd.pages)
        self.assertIn("Zapamiętaj", text)
        self.assertIn("Sprawdź się", text)
        self.assertNotIn("Tytuł, który i tak usuwam", text)
        z = zipfile.ZipFile(self.KS.epub_path(self.ctx))
        self.assertEqual(z.infolist()[0].filename, "mimetype")
        self.assertEqual(z.infolist()[0].compress_type, zipfile.ZIP_STORED)
        self.assertEqual(z.read("mimetype"), b"application/epub+zip")
        for n in z.namelist():
            if n.endswith((".xhtml", ".opf", ".ncx", ".xml")):
                data = z.read(n).decode()
                ET.fromstring(data.split("<!DOCTYPE html>")[-1] if "<!DOCTYPE" in data else data.split("?>", 1)[-1])   # poprawny XML
                self.assertNotRegex(data, "[\U0001F000-\U0001FAFF]")                    # bez emoji (synteza mowy)
        opf = z.read("OEBPS/content.opf").decode()
        self.assertIn("<dc:language>pl</dc:language>", opf)
        self.assertIn('properties="nav"', opf)
        self.assertIn("schema:accessibilityFeature", opf)
        nav = z.read("OEBPS/nav.xhtml").decode()
        self.assertIn("Kiedy klient nie może się zalogować", nav)
        ch1 = z.read("OEBPS/rozdzial-01.xhtml").decode()
        self.assertIn('class="ramka zapamietaj', ch1)
        self.assertIn('<p class="rozmowa"><strong>Klient:</strong>', ch1)
        self.assertIn('xml:lang="pl"', ch1)
        self.assertIn("OEBPS/okladka.png", z.namelist())

    def test_nowa_wiedza_to_nowe_rozdzialy(self):
        self.NP.process(self.ctx, self.add_doc())
        self.KS.build(self.ctx)
        with contextlib.closing(self.KS.db(self.ctx)) as c:
            before = [(r["nr"], r["tytul"], r["hasla"]) for r in c.execute("SELECT * FROM ksiega ORDER BY nr")]
            c.execute("INSERT INTO artykuly(slug, tytul, tresc, streszczenie, kolejnosc, gotowy) VALUES('karty-firmowe', 'Karty firmowe', "
                      "'## W skrócie\nKarty dla firm.', 'Karty', 999999, 1)")
            c.commit()
        CHAPTER_CALLS.clear()
        self.KS.mark_dirty(self.ctx)
        self.assertTrue(self.KS.build_if_needed(self.ctx))
        with contextlib.closing(self.KS.db(self.ctx)) as c:
            after = [(r["nr"], r["tytul"], r["hasla"]) for r in c.execute("SELECT * FROM ksiega ORDER BY nr")]
        self.assertEqual(after[:len(before)], before)                         # stary układ bez zmian
        self.assertEqual(json.loads(after[-1][2]), ["karty-firmowe"])          # nowa wiedza — nowy rozdział na końcu
        self.assertEqual(len(CHAPTER_CALLS), 1)                                # pisany tylko nowy rozdział
        CHAPTER_CALLS.clear()
        self.KS.mark_dirty(self.ctx, full=True)
        self.KS.build(self.ctx)
        with contextlib.closing(self.KS.db(self.ctx)) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM ksiega").fetchone()[0], 2)    # ułożona od nowa: 2 rozdziały na 3 hasła

    def test_nowe_pliki_maja_pierwszenstwo(self):
        self.NP.process(self.ctx, self.add_doc())
        self.add_doc("Nowy plik w kolejce.")
        self.assertFalse(self.KS.build(self.ctx))
        self.assertEqual(self.KS.status(self.ctx)["etap"], "przerwa")
        self.assertEqual(self.KS.meta_get(self.ctx, "ksiega_nieaktualna"), "1")

    def test_panel_podrecznik(self):
        self.NP.process(self.ctx, self.add_doc())
        self.KS.build(self.ctx)
        cl = self.client()
        page = cl.get("/praca/ksiega").get_data(as_text=True)
        self.assertIn("Książka gotowa", page)
        self.assertIn("Rozdział 2. Kto może działać w imieniu firmy", page)
        ch = cl.get("/praca/ksiega/1").get_data(as_text=True)
        self.assertIn('class="ramka zapamietaj', ch)
        self.assertIn("Spokojnie, sprawdzimy to razem.", ch)
        self.assertIn("To Twoja książka.", cl.get("/praca/ksiega/wstep").get_data(as_text=True))
        self.assertTrue(cl.get("/praca/ksiega/pobierz/pdf").data.startswith(b"%PDF"))
        e = cl.get("/praca/ksiega/pobierz/epub")
        self.assertEqual(e.mimetype, "application/epub+zip")
        cl.post("/praca/ksiega/zloz", data={"csrf": "t", "tryb": "od_nowa"})
        self.assertEqual(self.KS.meta_get(self.ctx, "ksiega_od_nowa"), "1")


if __name__ == "__main__":
    unittest.main()
