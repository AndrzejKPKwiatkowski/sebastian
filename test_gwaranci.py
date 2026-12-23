"""Testy 2.14–2.16.1: dodatek Gwaranci (także gwaranci z cal.com). Bez sieci, bez Gmaila, bez WhatsAppa — wszystko udawane."""
import contextlib, datetime as dt, json, os, re, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

os.environ["SEBASTIAN_TESTY"] = "1"

import importlib.util, sys
ROOT = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("gw", ROOT / "dodatki" / "gwaranci" / "__init__.py",
                                              submodule_search_locations=[str(ROOT / "dodatki" / "gwaranci")])
GW = importlib.util.module_from_spec(spec)
sys.modules["gw"] = GW
spec.loader.exec_module(GW)
from gw import rdzen as R, przebieg as PB, panel as PN

TZ = R.TZ
MON = dt.date(2026, 11, 16)                       # poniedziałek
NOW = dt.datetime(2026, 11, 14, 10, 0, tzinfo=TZ)  # sobota


FAKE = [("Marek Dyrektor", "D1 - Director", "", True, True), ("Celina Kloc", "Planner", "Marek Dyrektor", False, False),
        ("Jola Nowa", "Trainee", "Celina Kloc", False, False), ("Przemek Vip", "VIP Planner II", "Marek Dyrektor", False, False),
        ("Bartek Świeży", "Trainee", "Marek Dyrektor", False, False), ("Adam Wierzba", "M2 - Executive Manager", "Marek Dyrektor", True, True),
        ("Olga Ruda", "Consultant", "Adam Wierzba", False, False), ("Witek Lipa", "Planner", "Adam Wierzba", False, False),
        ("Tomasz Solny", "Trainee", "Witek Lipa", False, False), ("Janek Pomocny", "Asystent", "Adam Wierzba", False, False),
        ("Kuba Dąb", "M1 - Team Manager", "Adam Wierzba", True, False), ("Wiktor Buk", "Planner", "Kuba Dąb", False, False),
        ("Tomasz Dekiel", "Trainee", "Kuba Dąb", False, False), ("Piotr Jawor", "Trainee", "Kuba Dąb", False, False),
        ("Mateusz Żar", "Trainee", "Piotr Jawor", False, False), ("Maciej Grab", "Senior Planner", "Kuba Dąb", False, False),
        ("Beata Klon", "Consultant", "Maciej Grab", False, False), ("Magda Brzoza", "Trainee", "Maciej Grab", False, False),
        ("Małgorzata Żółć", "Trainee", "Maciej Grab", False, False), ("Grzegorz Sosna", "M1 - Team Manager", "Marek Dyrektor", False, False),
        ("Łukasz Cis", "Senior Planner", "Grzegorz Sosna", False, False)]


class Ctx:
    def __init__(self, folder):
        self.dir = Path(folder)
        self.manifest = json.loads((ROOT / "dodatki" / "gwaranci" / "dodatek.json").read_text(encoding="utf-8"))
        self.id = "gwaranci"
        self.sent = []
        self.secrets = {}
        self.t = NOW
        import logging
        self.log = logging.getLogger("test.gwaranci")

    def folder(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        f = self.dir / "struktura.json"
        if not f.exists():
            f.write_text(json.dumps({"osoby": [{"imie_nazwisko": n, "stanowisko": s, "przelozony": b, "pelny_etat": e, "admin": a}
                                               for n, s, b, e, a in FAKE]}, ensure_ascii=False), encoding="utf-8")
        return self.dir

    def settings(self):
        return dict(self.manifest["ustawienia"])

    def set_setting(self, k, v):
        return v

    def now(self):
        return self.t

    def send_text(self, text, purpose="info"):
        self.sent.append(text)

    def secret(self, name):
        return self.secrets.get(name)

    def set_secret(self, name, value):
        self.secrets[name] = value


def ics(*events, day=MON):
    body = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//t//t//PL\r\n"
    for i, ev in enumerate(events):
        a, b, title = ev[:3]
        transp = ev[3] if len(ev) > 3 else "OPAQUE"
        body += (f"BEGIN:VEVENT\r\nUID:e{i}@t\r\nDTSTAMP:20260101T000000Z\r\nDTSTART;TZID=Europe/Warsaw:{day:%Y%m%d}T{a.replace(':', '')}00\r\n"
                 f"DTEND;TZID=Europe/Warsaw:{day:%Y%m%d}T{b.replace(':', '')}00\r\nSUMMARY:{title}\r\nTRANSP:{transp}\r\nEND:VEVENT\r\n")
    return body + "END:VCALENDAR\r\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ctx = Ctx(self.tmp.name)
        self.c = R.db(self.ctx)
        self.mails = []
        p = patch.object(R, "send_mail", side_effect=lambda ctx, c, to, subject, text, html="", ics="", method="REQUEST":
                         self.mails.append({"to": to, "subject": subject, "text": text, "ics": ics, "method": method}))
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.c.close)
        self.st = self.ctx.settings()

    def ready(self, name, avail, limit=3, cal=""):
        p = R.find_person(self.c, name)
        self.c.execute("UPDATE osoby SET email=? WHERE id=?", (R.slug(name) + "@example.com", p["id"]))
        self.c.commit()
        R.save_guarantor(self.c, p["id"], kalendarze=["https://example.com/x.ics"], dostepnosc=avail, limit_tyg=limit, gotowe=1)
        R.refresh_busy(self.c, p["id"], fetch=lambda url: cal or ics(), when=NOW)
        return p["id"]


class Struktura(Base):
    def test_kolejnosc_przydzialu(self):
        ppl = R.people(self.c)
        self.assertEqual(R.tier(ppl, "kuba-dab", "beata-klon"), 0)        # bezpośredni menedżer
        self.assertEqual(R.tier(ppl, "adam-wierzba", "beata-klon"), 1)     # pośredni
        self.assertEqual(R.tier(ppl, "marek-dyrektor", "beata-klon"), 1)
        self.assertEqual(R.tier(ppl, "wiktor-buk", "beata-klon"), 2)             # ta sama struktura (Kuby)
        self.assertEqual(R.tier(ppl, "lukasz-cis", "beata-klon"), 3)           # inna struktura
        self.assertEqual(R.structure_of(ppl, "tomasz-solny"), "adam-wierzba")  # Witek nie ma jeszcze M1
        self.assertEqual(R.structure_of(ppl, "jola-nowa"), "marek-dyrektor")
        self.assertEqual(R.category(ppl, "olga-ruda", "tomasz-solny"), "w_strukturze")

    def test_limity(self):
        lim = lambda n: R.max_limit(R.find_person(self.c, n))
        self.assertEqual(lim("Adam Wierzba"), 8)
        self.assertEqual(lim("Grzegorz Sosna"), 5)
        self.assertEqual(lim("Wiktor Buk"), 3)
        self.assertEqual(lim("Maciej Grab"), 4)
        self.assertEqual(lim("Olga Ruda"), 1)
        self.assertEqual(lim("Przemek Vip"), 6)
        self.assertEqual(lim("Bartek Świeży"), 0)
        self.assertEqual(lim("Janek Pomocny"), 0)

    def test_awans_przez_whatsapp(self):
        out = GW.on_message(self.ctx, {"text": "gwaranci awans Olga Ruda na Consultant II"})
        self.assertIn("Consultant II", out)
        self.assertEqual(R.max_limit(R.find_person(self.c, "Olga Ruda")), 2)
        self.assertIsNone(GW.on_message(self.ctx, {"text": "co mam jutro w kalendarzu?"}))
        out = GW.on_message(self.ctx, {"text": "gwaranci dodaj Jan Nowak od Kuba Dąb"})
        self.assertIn("Dodano Jan Nowak", out)
        self.assertEqual(R.find_person(self.c, "Jan Nowak")["przelozony"], "kuba-dab")
        self.assertIn("/l/", GW.on_message(self.ctx, {"text": "gwaranci link Jan Nowak"}))


class Kalendarz(Base):
    def test_zajetosc_bez_wolnych_i_odwolanych(self):
        blocks = R.busy_blocks(ics(("10:00", "11:00", "Klient"), ("12:00", "13:00", "Lunch", "TRANSPARENT")),
                               dt.datetime(2026, 11, 15, tzinfo=TZ), dt.datetime(2026, 11, 18, tzinfo=TZ))
        self.assertEqual(len(blocks), 1)
        self.assertEqual(blocks[0][0].hour, 10)

    def test_przydzial_i_kolizje(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 1080]], 2, ics(("13:00", "14:00", "Klient")))
        wiktor = self.ready("Wiktor Buk", [[0, 960, 1140]], 3)
        snap = R.Snapshot(self.c, self.st)
        at = lambda h, m=0: dt.datetime.combine(MON, dt.time(h, m), TZ)
        self.assertEqual(snap.candidates("beata-klon", at(11), 75)[0]["gwarant"], kuba)
        self.assertEqual(snap.candidates("beata-klon", at(13), 30), [])                       # Kuba ma klienta, Wiktor jeszcze nie
        self.assertEqual(snap.candidates("beata-klon", at(17), 60)[0]["gwarant"], kuba)        # Kuba do 18:00 — mieści się
        self.assertEqual(snap.candidates("beata-klon", at(17, 30), 60)[0]["gwarant"], wiktor)  # po 18:00 już tylko Wiktor
        days = R.days_with_slots(self.c, self.st, "beata-klon", "analiza", NOW)
        self.assertIn(MON, days)
        self.assertTrue(days[MON]["menedzer"])
        # limit: Kuba ma 2 w tygodniu
        R.book(self.c, self.st, "beata-klon", "usluga", at(10), when=NOW)
        R.book(self.c, self.st, "tomasz-dekiel", "usluga", at(11), when=NOW)
        snap = R.Snapshot(self.c, self.st)
        self.assertNotIn(kuba, [x["gwarant"] for x in snap.candidates("beata-klon", at(15), 30)])

    def test_rezerwacja_i_decyzja(self):
        self.ready("Kuba Dąb", [[0, 600, 1080]], 3)
        self.c.execute("UPDATE osoby SET email='beata@example.com' WHERE id='beata-klon'")
        self.c.commit()
        b = R.book(self.c, self.st, "beata-klon", "analiza", dt.datetime.combine(MON, dt.time(11), TZ), "miejsce", "u klienta, Długa 5", when=NOW)
        self.assertEqual(b["kategoria"], "wlasna_linia")
        PB.after_booking(self.ctx, self.c, b)
        self.assertEqual(self.mails[0]["to"], "kuba-dab@example.com")
        self.assertIn("METHOD:REQUEST", self.mails[0]["ics"])
        self.assertIn("/decyzja/", self.mails[0]["text"])
        self.assertTrue(any("czeka na akceptację" in s for s in self.ctx.sent))
        with self.assertRaises(ValueError):                                       # ten sam termin drugi raz — Kuba zajęty
            R.book(self.c, self.st, "magda-brzoza", "analiza", dt.datetime.combine(MON, dt.time(11), TZ), when=NOW)
        b = PB.decide(self.ctx, self.c, b, True)
        self.assertEqual(b["status"], "potwierdzone")
        self.assertTrue(any(m["to"] == "beata@example.com" and "beata@example.com" in m["ics"] for m in self.mails))

    def test_przypomnienie_i_wygasniecie(self):
        self.ready("Kuba Dąb", [[0, 600, 1080]], 3)
        b = R.book(self.c, self.st, "beata-klon", "usluga", dt.datetime.combine(MON, dt.time(11), TZ), when=NOW)
        PB.periodic(self.ctx, self.c, when=NOW + dt.timedelta(hours=21), refresh=False, mail=False)
        self.assertEqual(R.booking(self.c, b["id"])["przypomniano"], 1)
        PB.periodic(self.ctx, self.c, when=dt.datetime.combine(MON, dt.time(10), TZ), refresh=False, mail=False)
        self.assertEqual(R.booking(self.c, b["id"])["status"], "wygaslo")

    def test_ics_zawijanie_i_polskie_znaki(self):
        self.ready("Kuba Dąb", [[0, 600, 1080]], 3)
        b = R.book(self.c, self.st, "malgorzata-zolc", "analiza",
                   dt.datetime.combine(MON, dt.time(11), TZ), when=NOW)
        text = R._event_ics(self.ctx, self.c, b)
        self.assertTrue(all(len(line.encode("utf-8")) <= 75 for line in text.split("\r\n")))
        import icalendar
        cal = icalendar.Calendar.from_ical(text)
        self.assertIn("Małgorzata Żółć", str(next(iter(cal.walk("VEVENT")))["SUMMARY"]))


class Dodatkowa24511(Base):
    """2.45.11 — gwarant dokłada godziny/spotkania tylko dla swojej struktury albo jednej osoby."""

    def test_godziny_dla_struktury_i_osoby(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 2)                          # zwykle: pon 10–12, 2 spotkania
        at = lambda h, m=0: dt.datetime.combine(MON, dt.time(h, m), TZ)
        ids = lambda a, t: [x["gwarant"] for x in R.Snapshot(self.c, self.st).candidates(a, t, 60)]
        self.assertNotIn(kuba, ids("beata-klon", at(18)))                         # 18:00 — nikt
        R.save_guarantor(self.c, kuba, dodatkowa=[{"id": "a", "dla": "struktura", "dzien": 0, "od": 1080, "do": 1200, "limit": 0},
                                                  {"id": "b", "dla": "lukasz-cis", "dzien": 0, "od": 1260, "do": 1320, "limit": 0}])
        self.assertIn(kuba, ids("beata-klon", at(18)))                            # Beata (Maciej → Kuba) jest w strukturze Kuby
        self.assertIn(kuba, ids("mateusz-zar", at(18)))                           # głębiej w dół też
        self.assertNotIn(kuba, ids("lukasz-cis", at(18)))                         # inna struktura — nie widzi 18:00
        self.assertIn(kuba, ids("lukasz-cis", at(21)))                            # …ale ma swoje 21:00
        self.assertNotIn(kuba, ids("beata-klon", at(21)))
        self.assertIn(kuba, ids("lukasz-cis", at(10)))                            # zwykła dostępność dla wszystkich bez zmian

    def test_dodatkowy_limit(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 1080]], 1)
        at = lambda h, m=0: dt.datetime.combine(MON, dt.time(h, m), TZ)
        R.book(self.c, self.st, "lukasz-cis", "usluga", at(10), when=NOW)          # zwykły limit (1) wyczerpany
        ids = lambda a, t: [x["gwarant"] for x in R.Snapshot(self.c, self.st).candidates(a, t, 30)]
        self.assertNotIn(kuba, ids("beata-klon", at(14)))
        R.save_guarantor(self.c, kuba, dodatkowa=[{"id": "a", "dla": "beata-klon", "dzien": -1, "od": 0, "do": 0, "limit": 1}])
        self.assertIn(kuba, ids("beata-klon", at(14)))                            # Beata ma +1 w tygodniu
        self.assertNotIn(kuba, ids("tomasz-dekiel", at(14)))                      # inni — nadal limit
        self.assertEqual(R.downline(R.people(self.c), "kuba-dab").count("beata-klon"), 1)


class NieDla24520(Base):
    """2.45.20 — gwarant nie dostaje próśb od wskazanego adepta (zwykłych i awaryjnych)."""

    def test_wykluczenie_adepta(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 3)
        at = dt.datetime.combine(MON, dt.time(10), TZ)
        ids = lambda a: [x["gwarant"] for x in R.Snapshot(self.c, self.st).candidates(a, at, 30)]
        em = lambda a: [x["gwarant"] for x in R.emergency_candidates(self.c, self.st, a, at, 30)]
        self.assertIn(kuba, ids("beata-klon"))
        R.set_exclusion(self.c, kuba, "beata-klon", True)
        self.assertNotIn(kuba, ids("beata-klon"))                                   # Beata nie trafi do Kuby
        self.assertNotIn(kuba, em("beata-klon"))                                    # także awaryjnie
        self.assertIn(kuba, ids("lukasz-cis"))                                      # inni — bez zmian
        self.assertEqual(R.exclusions(self.c), [(kuba, "beata-klon")])
        R.set_exclusion(self.c, kuba, "beata-klon", True)                           # drugi raz — bez duplikatu
        self.assertEqual(R.guarantor(self.c, kuba)["nie_dla"], ["beata-klon"])
        R.set_exclusion(self.c, kuba, "beata-klon", False)
        self.assertIn(kuba, ids("beata-klon"))


class Grafik24512(Base):
    """2.45.12 — gwarant widzi grafik na kolejne tygodnie i wyłącza w nim okna albo całe dni."""

    def test_wylaczenie_okna_i_dnia(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720], [0, 900, 1020], [1, 600, 720]], 5)
        at = lambda d, h: dt.datetime.combine(d, dt.time(h), TZ)
        ids = lambda t: [x["gwarant"] for x in R.Snapshot(self.c, self.st).candidates("beata-klon", t, 30)]
        tue = MON + dt.timedelta(days=1)
        self.assertIn(kuba, ids(at(MON, 10)))
        g = R.schedule(self.c, kuba, 1, NOW)                                       # NOW = sobota, następny tydzień = MON
        self.assertEqual(g["od"], MON)
        pon = g["dni"][0]
        self.assertEqual([(o["od"].hour, o["do"].hour) for o in pon["okna"]], [(10, 12), (15, 17)])
        self.assertTrue(R.toggle_block(self.c, kuba, pon["okna"][0]["od"], pon["okna"][0]["do"], NOW))
        self.assertNotIn(kuba, ids(at(MON, 10)))                                   # wyłączone okno — adepci go nie widzą
        self.assertIn(kuba, ids(at(MON, 15)))                                      # drugie okno tego dnia zostaje
        self.assertTrue(R.schedule(self.c, kuba, 1, NOW)["dni"][0]["okna"][0]["wylaczone"])
        wt = R.schedule(self.c, kuba, 1, NOW)["dni"][1]
        R.toggle_block(self.c, kuba, wt["dzien_od"], wt["dzien_do"], NOW)          # cały wtorek
        self.assertNotIn(kuba, ids(at(tue, 10)))
        self.assertTrue(R.schedule(self.c, kuba, 1, NOW)["dni"][1]["caly_wylaczony"])
        self.assertFalse(R.toggle_block(self.c, kuba, pon["okna"][0]["od"], pon["okna"][0]["do"], NOW))   # przywrócenie
        self.assertIn(kuba, ids(at(MON, 10)))


class Godziny24513(Base):
    """2.45.13 — rozwinięty dzień: gwarant wyłącza pojedyncze półgodziny."""

    def test_pojedyncza_godzina(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 5)
        at = lambda h, m=0: dt.datetime.combine(MON, dt.time(h, m), TZ)
        ids = lambda t, mins=30: [x["gwarant"] for x in R.Snapshot(self.c, self.st).candidates("beata-klon", t, mins)]
        okno = R.schedule(self.c, kuba, 1, NOW)["dni"][0]["okna"][0]
        self.assertEqual([x["od"].strftime("%H:%M") for x in okno["sloty"]], ["10:00", "10:30", "11:00", "11:30"])
        R.toggle_block(self.c, kuba, okno["sloty"][1]["od"], okno["sloty"][1]["do"], NOW)      # 10:30–11:00 nie mogę
        self.assertNotIn(kuba, ids(at(10, 30)))
        self.assertNotIn(kuba, ids(at(10), 60))                                  # godzina zachodzi na 10:30 — też nie
        self.assertIn(kuba, ids(at(10)))
        self.assertIn(kuba, ids(at(11), 60))
        sl = R.schedule(self.c, kuba, 1, NOW)["dni"][0]["okna"][0]["sloty"]
        self.assertEqual([(x["wlasny"], x["niedostepny"]) for x in sl], [(False, False), (True, True), (False, False), (False, False)])


class Awaryjne24514(Base):
    """2.45.14 — awaryjne umówienie poza dostępnością i przyciski „Dodaj do kalendarza” w mailach do gwaranta."""

    def setUp(self):
        super().setUp()
        for pid in ("beata-klon", "kuba-dab", "wiktor-buk", "lukasz-cis"):
            self.c.execute("UPDATE osoby SET email=? WHERE id=?", (pid + "@example.com", pid))
        self.c.commit()

    def test_prosba_i_pierwszy_wygrywa(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 2)
        wiktor = self.ready("Wiktor Buk", [[0, 600, 720]], 2)
        cis = self.ready("Łukasz Cis", [[0, 600, 720]], 2)
        late = dt.datetime.combine(MON, dt.time(20), TZ)                            # 20:00 — nikt nie ma dostępności
        self.assertEqual(R.Snapshot(self.c, self.st).candidates("beata-klon", late, 75), [])
        a = R.person(self.c, "beata-klon")
        st = dict(self.st, awaryjne_ile=2)
        with patch.object(self.ctx, "settings", return_value=st):
            e, sent = PB.emergency_request(self.ctx, self.c, a, "analiza", late, note="klient wyjeżdża", when=NOW)
        self.assertEqual(sent, ["Kuba Dąb", "Wiktor Buk"])                         # najlepiej dopasowani wg struktury, bez Łukasza
        asks = [m for m in self.mails if m["subject"].startswith("Pilne:")]
        self.assertEqual(sorted(m["to"] for m in asks), ["kuba-dab@example.com", "wiktor-buk@example.com"])
        self.assertIn("DTSTART", asks[0]["ics"])
        toks = {r["gwarant"]: r["token"] for r in self.c.execute("SELECT * FROM awaryjne_linki")}
        t, _ = PB.emergency_answer(self.ctx, self.c, toks[wiktor], True, NOW)
        self.assertIn("Dziękujemy", t)
        b = R.booking(self.c, R.emergency(self.c, e["id"])["rezerwacja"])
        self.assertEqual((b["gwarant"], b["status"], b["start"][11:16]), (wiktor, "potwierdzone", "20:00"))
        self.assertTrue(any(m["to"] == "beata-klon@example.com" and "Potwierdzone" in m["subject"] for m in self.mails))
        self.assertTrue(any(m["to"] == "kuba-dab@example.com" and m["method"] == "CANCEL" for m in self.mails))   # reszta: już załatwione
        t, txt = PB.emergency_answer(self.ctx, self.c, toks[kuba], True, NOW)
        self.assertIn("Wiktor Buk", txt)                                            # spóźniony — nie dubluje spotkania
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM rezerwacje").fetchone()[0], 1)
        self.assertNotIn(cis, toks)

    def test_wszyscy_odmawiaja(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 2)
        late = dt.datetime.combine(MON, dt.time(20), TZ)
        with patch.object(self.ctx, "settings", return_value=dict(self.st, awaryjne_ile=1)):
            e, _ = PB.emergency_request(self.ctx, self.c, R.person(self.c, "beata-klon"), "usluga", late, when=NOW)
        tok = self.c.execute("SELECT token FROM awaryjne_linki").fetchone()[0]
        PB.emergency_answer(self.ctx, self.c, tok, False, NOW)
        self.assertEqual(R.emergency(self.c, e["id"])["status"], "bez_gwaranta")
        last = [m for m in self.mails if m["to"] == "beata-klon@example.com"][-1]
        self.assertIn("zadzwoń do menedżera", last["subject"])
        self.assertIn("Pilnie zadzwoń do", last["text"])

    def test_kaskada_po_nie(self):
        """2.45.15 — każde „Nie”: mail do adepta (kto nie może) i prośba do kolejnego gwaranta z kolejki."""
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 2)
        wiktor = self.ready("Wiktor Buk", [[0, 600, 720]], 2)
        cis = self.ready("Łukasz Cis", [[0, 600, 720]], 2)
        late = dt.datetime.combine(MON, dt.time(20), TZ)
        with patch.object(self.ctx, "settings", return_value=dict(self.st, awaryjne_ile=2)):
            e, sent = PB.emergency_request(self.ctx, self.c, R.person(self.c, "beata-klon"), "usluga", late, when=NOW)
            self.assertEqual(sent, ["Kuba Dąb", "Wiktor Buk"])
            tok = lambda gid: self.c.execute("SELECT token FROM awaryjne_linki WHERE gwarant=?", (gid,)).fetchone()[0]
            PB.emergency_answer(self.ctx, self.c, tok(kuba), False, NOW)
            info = [m for m in self.mails if m["to"] == "beata-klon@example.com"][-1]
            self.assertIn("Kuba Dąb nie może", info["subject"])
            self.assertIn("Pytam kolejną osobę: Łukasz Cis", info["text"])
            self.assertTrue(any(m["to"] == "lukasz-cis@example.com" and m["subject"].startswith("Pilne:") for m in self.mails))
            self.assertEqual(PB.emergency_answer(self.ctx, self.c, tok(kuba), True, NOW)[0], "Już zapisane")   # druga odpowiedź się nie liczy
            PB.emergency_answer(self.ctx, self.c, tok(wiktor), False, NOW)
            self.assertEqual(R.emergency(self.c, e["id"])["status"], "otwarta")    # Łukasz jeszcze nie odpowiedział
            PB.emergency_answer(self.ctx, self.c, tok(cis), True, NOW)
        b = R.booking(self.c, R.emergency(self.c, e["id"])["rezerwacja"])
        self.assertEqual((b["gwarant"], b["status"]), (cis, "potwierdzone"))

    def test_przycisk_kalendarza_w_prosbie(self):
        self.ready("Kuba Dąb", [[0, 600, 720]], 2)
        b = R.book(self.c, self.st, "beata-klon", "usluga", dt.datetime.combine(MON, dt.time(10), TZ), when=NOW)
        with patch.object(R, "html_mail", wraps=R.html_mail) as hm:
            PB.after_booking(self.ctx, self.c, b)
        buttons = [x for call in hm.call_args_list for x in (call.args[3] if len(call.args) > 3 else call.kwargs.get("buttons", ()))]
        labels = [x[0] for x in buttons]
        self.assertIn("Dodaj do Kalendarza Google", labels)
        gurl = dict(buttons)["Dodaj do Kalendarza Google"]
        self.assertIn("calendar.google.com/calendar/render?action=TEMPLATE", gurl)
        self.assertIn(f"/ics/{b['token']}.ics", dict(buttons)["Plik do kalendarza (Apple / Outlook)"])
        self.assertTrue(self.mails[0]["ics"])                                       # i plik .ics w załączniku


class Panel(Base):
    def setUp(self):
        super().setUp()
        self.app = PN.make_app(self.ctx).test_client()

    def login(self, name):
        p = R.find_person(self.c, name)
        r = self.app.get(f"/l/{p['token']}")
        self.assertEqual(r.status_code, 302)
        return p

    def csrf(self, path):
        html = self.app.get(path).get_data(as_text=True)
        m = re.search(r'name="csrf" value="([^"]+)"', html)
        return m.group(1) if m else ""

    def test_kalendarz_apple(self):
        self.login("Wiktor Buk")
        tok = self.csrf("/dane")
        self.app.post("/dane", data={"csrf": tok, "email": "wiktor@example.com"})
        html = self.app.get("/gwarant/start").get_data(as_text=True)
        self.assertIn("Kalendarz Apple (iCloud)", html)
        self.assertNotIn("Kalendarzem Google", self.app.get("/dane").get_data(as_text=True))
        self.assertIn("Kalendarz publiczny", html)
        tok = self.csrf("/gwarant/start")
        r = self.app.post("/gwarant/start?k=1", data={"csrf": tok, "kalendarze": "https://www.icloud.com/calendar/share/#2~abc"})
        self.assertIn("zaproszeniem dla konkretnej osoby", r.get_data(as_text=True))           # zły link — jasna podpowiedź
        apple = "webcal://p42-caldav.icloud.com/published/2/MTIzNDU2Nzg5"
        with patch.object(R, "fetch_ics", return_value=ics(("10:00", "11:00", "Klient"))) as f:
            r = self.app.post("/gwarant/start?k=1", data={"csrf": tok, "kalendarze": "https://calendar.google.com/x/basic.ics\n" + apple})
        self.assertIn("k=2", r.headers["Location"])
        self.assertEqual(R.guarantor(self.c, "wiktor-buk")["kalendarze"],
                         ["https://calendar.google.com/x/basic.ics", "https://p42-caldav.icloud.com/published/2/MTIzNDU2Nzg5"])
        self.assertIn("https://p42-caldav.icloud.com/published/2/MTIzNDU2Nzg5", [c.args[0] for c in f.call_args_list])

    def test_panel_dodatkowa_dostepnosc(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 2)
        self.login("Kuba Dąb")
        html = self.app.get("/gwarant").get_data(as_text=True)
        self.assertIn("Więcej dostępności dla wybranych", html)
        self.assertIn("Moja struktura (", html)
        tok = self.csrf("/gwarant")
        self.app.post("/gwarant/dodatkowa", data={"csrf": tok, "dla": "struktura", "dzien": "0", "od": "18:00", "do": "20:00", "limit": "1"})
        self.app.post("/gwarant/dodatkowa", data={"csrf": tok, "dla": "lukasz-cis", "dzien": "-1", "limit": "2"})
        r = self.app.post("/gwarant/dodatkowa", data={"csrf": tok, "dla": "lukasz-cis", "dzien": "-1", "limit": "0"})
        self.assertIn("blad=", r.headers["Location"])                               # nic do dodania — komunikat
        dod = R.guarantor(self.c, kuba)["dodatkowa"]
        self.assertEqual([(e["dla"], e["dzien"], e["od"], e["do"], e["limit"]) for e in dod],
                         [("struktura", 0, 1080, 1200, 1), ("lukasz-cis", -1, 0, 0, 2)])
        html = self.app.get("/gwarant").get_data(as_text=True)
        self.assertIn("poniedziałek 18:00–20:00", html)
        self.assertIn("Łukasz Cis", html)
        self.app.post("/gwarant/dodatkowa/usun", data={"csrf": tok, "id": dod[0]["id"]})
        self.assertEqual([e["dla"] for e in R.guarantor(self.c, kuba)["dodatkowa"]], ["lukasz-cis"])

    def test_panel_grafik(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 2)
        self.login("Kuba Dąb")
        html = self.app.get("/gwarant?tydzien=1").get_data(as_text=True)
        self.assertIn("Twój grafik", html)
        self.assertIn("10:00–12:00", html)
        self.assertIn("Rozwiń i wybierz godziny", html)
        self.assertIn("10:30–11:00", html)                                       # półgodzinne przyciski po rozwinięciu
        m = re.search(r'name="od" value="([^"]+T10:00[^"]*)"><input type="hidden" name="do" value="([^"]+)"', html)
        self.assertTrue(m)
        tok = self.csrf("/gwarant")
        r = self.app.post("/gwarant/wylacz", data={"csrf": tok, "tydzien": "1", "od": m.group(1), "do": m.group(2)})
        self.assertIn("tydzien=1", r.headers["Location"])
        self.assertEqual(len(R.guarantor(self.c, kuba)["wylaczone"]), 1)
        html = self.app.get("/gwarant?tydzien=1").get_data(as_text=True)
        self.assertIn("niedostępny", html)

    def test_panel_awaryjne_i_ics(self):
        self.ready("Kuba Dąb", [[0, 600, 720]], 2)
        self.c.execute("UPDATE osoby SET email='beata@example.com' WHERE id='beata-klon'")
        self.c.commit()
        self.login("Beata Klon")
        self.assertIn("Awaryjne umówienie", self.app.get("/rezerwuj").get_data(as_text=True))
        tok = self.csrf("/rezerwuj/awaryjne")
        day = (R.now(self.ctx) + dt.timedelta(days=3)).date().isoformat()
        r = self.app.post("/rezerwuj/awaryjne", data={"csrf": tok, "typ": "usluga", "data": day, "godz": "21:00", "loc": "online", "notatka": ""})
        self.assertIn("dlaczego to pilne", r.get_data(as_text=True))
        r = self.app.post("/rezerwuj/awaryjne", data={"csrf": tok, "typ": "usluga", "data": day, "godz": "21:00", "loc": "online", "notatka": "pilne"})
        self.assertIn("Prośba awaryjna wysłana", r.get_data(as_text=True))
        link = self.c.execute("SELECT token FROM awaryjne_linki").fetchone()[0]
        self.app.get("/wyloguj")
        other = self.app.application.test_client()
        self.assertIn("Bierzesz to spotkanie?", other.get(f"/awaryjne/{link}/tak").get_data(as_text=True))
        r = other.get(f"/ics/{link}.ics")
        self.assertEqual((r.status_code, r.mimetype), (200, "text/calendar"))
        self.assertIn("METHOD:PUBLISH", r.get_data(as_text=True))

    def test_onboarding_gwaranta(self):
        self.login("Wiktor Buk")
        self.assertIn("/dane", self.app.get("/").headers["Location"])
        tok = self.csrf("/dane")
        r = self.app.post("/dane", data={"csrf": tok, "email": "wiktor@example.com"})
        self.assertIn("/gwarant/start", self.app.get("/").headers["Location"])
        with patch.object(R, "fetch_ics", return_value=ics(("10:00", "11:00", "Klient"))):
            tok = self.csrf("/gwarant/start")
            r = self.app.post("/gwarant/start?k=1", data={"csrf": tok, "kalendarze": "webcal://calendar.google.com/x/basic.ics"})
        self.assertIn("k=2", r.headers["Location"])
        html = self.app.get(r.headers["Location"]).get_data(as_text=True)
        self.assertIn("Kalendarz podłączony", html)
        tok = self.csrf("/gwarant/start?k=2")
        r = self.app.post("/gwarant/start?k=2", data={"csrf": tok, "dostepnosc": json.dumps([[0, 960, 1140]]), "limit": "9"})
        g = R.guarantor(self.c, "wiktor-buk")
        self.assertEqual(g["limit_tyg"], 3)                 # nie więcej niż pozwala stanowisko
        self.assertEqual(g["kalendarze"], ["https://calendar.google.com/x/basic.ics"])
        self.assertTrue(g["gotowe"])
        self.assertTrue(any("gotowy" in s for s in self.ctx.sent))
        self.assertIn("Panel gwaranta", self.app.get("/gwarant").get_data(as_text=True))

    def test_rezerwacja_przez_panel(self):
        self.ready("Kuba Dąb", [[0, 600, 1080]], 3)
        self.login("Beata Klon")
        self.c.execute("UPDATE osoby SET email='beata@example.com' WHERE id='beata-klon'")
        self.c.commit()
        with patch.object(R, "now", return_value=NOW), patch.object(R, "fetch_ics", return_value=ics()):
            html = self.app.get(f"/rezerwuj?typ=analiza&d={MON.isoformat()}").get_data(as_text=True)
            self.assertIn("Spotkanie gwaranckie", html)
            m = re.search(r'href="(/rezerwuj/potwierdz[^"]+)"', html)
            self.assertTrue(m)
            url = m.group(1).replace("&amp;", "&")
            html = self.app.get(url).get_data(as_text=True)
            self.assertIn("Kuba Dąb", html)
            tok = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
            start = re.search(r'name="start" value="([^"]+)"', html).group(1)
            r = self.app.post("/rezerwuj/potwierdz", data={"csrf": tok, "typ": "analiza", "start": start, "loc": "online", "notatka": "rodzina 2+1"})
            self.assertIn("Prośba wysłana", r.get_data(as_text=True))
        b = dict(self.c.execute("SELECT * FROM rezerwacje").fetchone())
        self.assertEqual(b["gwarant"], "kuba-dab")
        # decyzja z linku w mailu — bez logowania, dopiero po kliknięciu przycisku
        other = PN.make_app(self.ctx).test_client()
        html = other.get(f"/decyzja/{b['token']}/tak").get_data(as_text=True)
        self.assertEqual(R.booking(self.c, b["id"])["status"], "czeka")
        tok = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        other.post(f"/decyzja/{b['token']}/tak", data={"csrf": tok})
        self.assertEqual(R.booking(self.c, b["id"])["status"], "potwierdzone")
        self.assertIn("potwierdzone", self.app.get("/moje").get_data(as_text=True))

    def test_pula_menedzera(self):
        """2.16.1: adept rezerwuje dopiero, gdy jego bezpośredni menedżer udostępni swoje spotkania; widzi, ile terminów czeka."""
        self.ready("Wiktor Buk", [[0, 600, 1080]], 3)
        self.c.execute("UPDATE osoby SET email='beata@example.com' WHERE id='beata-klon'")
        self.c.execute("UPDATE osoby SET email='kuba@example.com' WHERE id='kuba-dab'")
        self.c.commit()
        self.login("Beata Klon")
        with patch.object(R, "now", return_value=NOW), patch.object(R, "fetch_ics", return_value=ics()):
            html = self.app.get(f"/rezerwuj?typ=usluga&d={MON.isoformat()}").get_data(as_text=True)
            self.assertIn("Rezerwacja czeka na Twojego menedżera", html)
            self.assertIn("Kuba Dąb", html)
            self.assertIn("time off", html)                                   # terminy widać …
            self.assertNotIn("/rezerwuj/potwierdz?", html)                    # … ale nie da się ich wybrać
            start = dt.datetime.combine(MON, dt.time(11), TZ).isoformat()
            r = self.app.get("/rezerwuj/potwierdz", query_string={"typ": "usluga", "start": start, "loc": "online"})
            self.assertIn("zablokowana", r.get_data(as_text=True))
            tok = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
            r = self.app.post("/rezerwuj/popros", data={"csrf": tok})
            self.assertIn("Wysłane", r.get_data(as_text=True))
            self.assertEqual(self.mails[-1]["to"], "kuba@example.com")
            self.assertIn("Beata Klon", self.mails[-1]["subject"])
            r = self.app.post("/rezerwuj/popros", data={"csrf": tok})
            self.assertIn("już poszła", r.get_data(as_text=True))           # raz na 24 h
            self.assertEqual(len([m for m in self.mails if m["to"] == "kuba@example.com"]), 1)
            self.ready("Kuba Dąb", [[0, 600, 1080]], 3)                        # Kuba udostępnia spotkania
            PB.notify_unlocked(self.ctx, self.c)
            self.assertEqual(self.mails[-1]["to"], "beata@example.com")
            self.assertIn("Możesz już rezerwować", self.mails[-1]["subject"])
            html = self.app.get(f"/rezerwuj?typ=usluga&d={MON.isoformat()}").get_data(as_text=True)
            self.assertNotIn("Rezerwacja czeka", html)
            self.assertIn("/rezerwuj/potwierdz?", html)

    def test_pula_menedzera_wylaczona(self):
        self.ready("Wiktor Buk", [[0, 600, 1080]], 3)
        self.assertEqual(R.pool_status(self.c, dict(self.st, pula_menedzera=False), "beata-klon")[0], True)
        self.assertEqual(R.pool_status(self.c, self.ctx.settings(), "beata-klon")[0], False)
        self.assertEqual(R.pool_status(self.c, self.ctx.settings(), "marek-dyrektor")[0], True)   # bez menedżera — bez blokady

    def test_admin_i_dostep(self):
        r = self.app.get("/rezerwuj")
        self.assertIn("/witaj", r.headers["Location"])
        r = self.app.post("/dostep", data={"imie_nazwisko": "Jan Nowak", "email": "jan@example.com", "przelozony": "Kuba Dąb"})
        self.assertIn("Dziękujemy", r.get_data(as_text=True))
        self.assertTrue(any("prośba o dostęp" in s for s in self.ctx.sent))
        self.login("Beata Klon")
        self.c.execute("UPDATE osoby SET email='beata@example.com' WHERE id='beata-klon'")
        self.c.commit()
        self.assertEqual(self.app.get("/admin").status_code, 403)
        self.login("Adam Wierzba")
        self.c.execute("UPDATE osoby SET email='andrzej@example.com' WHERE id='adam-wierzba'")
        self.c.commit()
        r = self.app.get("/admin")
        self.assertEqual(r.status_code, 200)
        self.assertIn("Jan Nowak", r.get_data(as_text=True))

    def test_admin_blokada_nie_dla(self):
        kuba = self.ready("Kuba Dąb", [[0, 600, 720]], 3)
        self.c.execute("UPDATE osoby SET email='andrzej@example.com' WHERE id='adam-wierzba'")
        self.c.commit()
        self.login("Adam Wierzba")
        html = self.app.get("/admin").get_data(as_text=True)
        self.assertIn("Kto nie może zapisywać się do kogo", html)
        self.assertIn("Brak blokad", html)
        tok = self.csrf("/admin")
        r = self.app.post("/admin", data={"csrf": tok, "akcja": "nie_dla", "adept": "beata-klon", "gwarant": kuba})
        html = r.get_data(as_text=True)
        self.assertIn("Beata Klon nie może już zapisywać się do: Kuba Dąb", html)
        self.assertIn("Usuń blokadę", html)
        at = dt.datetime.combine(MON, dt.time(10), TZ)
        self.assertNotIn(kuba, [x["gwarant"] for x in R.Snapshot(self.c, self.st).candidates("beata-klon", at, 30)])
        r = self.app.post("/admin", data={"csrf": tok, "akcja": "nie_dla", "adept": kuba, "gwarant": kuba})
        self.assertIn("To ta sama osoba", r.get_data(as_text=True))
        self.app.post("/admin", data={"csrf": tok, "akcja": "nie_dla_usun", "adept": "beata-klon", "gwarant": kuba})
        self.assertEqual(R.exclusions(self.c), [])
        self.assertIn(kuba, [x["gwarant"] for x in R.Snapshot(self.c, self.st).candidates("beata-klon", at, 30)])


class FakeCal:
    """Udawane API cal.com: wolne terminy co 75 min (analiza) i co 30 min (krótsze), rezerwacje, statusy, odwołania."""
    def __init__(self):
        self.calls, self.status, self.refuse, self.invalid = [], "pending", False, False

    def __call__(self, method, path, params=None, body=None, version="2024-08-13", key=""):
        self.calls.append((method, path, params, body, key))
        if path == "/slots":
            if params["username"] == "nie-ma":
                return 404, {"error": {"message": "not found"}}
            step = 75 if int(params.get("duration", 30)) == 75 else 30
            day = MON.isoformat()
            starts = [dt.datetime.combine(MON, dt.time(9), TZ) + dt.timedelta(minutes=step * i) for i in range(4)]
            return 200, {"status": "success", "data": {day: [{"start": x.isoformat()} for x in starts]}}
        if path == "/event-types":
            if params.get("eventSlug"):
                return 200, {"status": "success", "data": []}
            return 200, {"status": "success", "data": [{"slug": "inne", "title": "Inne", "lengthInMinutes": 30}]}
        if method == "POST" and path == "/bookings":
            if self.refuse:
                return 400, {"error": {"message": "User either already has booking at this time or is not available"}}
            if self.invalid:
                return 400, {"error": {"message": "responses - {location}error_required_field"}}
            return 201, {"status": "success", "data": {"uid": "cal-uid-1", "status": "pending"}}
        if method == "GET" and path.startswith("/bookings/"):
            return 200, {"status": "success", "data": {"uid": path.split("/")[-1], "status": self.status}}
        if path.endswith("/cancel"):
            return 200, {"status": "success", "data": {}}
        return 404, {}


class CalCom(Base):
    def setUp(self):
        super().setUp()
        self.cal = FakeCal()
        p = patch.object(R, "calcom_http", self.cal)
        p.start()
        self.addCleanup(p.stop)

    def podepnij(self, name="Adam Wierzba", ref="adam-w/spotkanie-gwaranckie"):
        f = self.ctx.folder() / "struktura.json"
        data = json.loads(f.read_text(encoding="utf-8"))
        for o in data["osoby"]:
            if o["imie_nazwisko"] == name:
                o["calcom"] = "https://cal.com/" + ref
        f.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.c.close()
        self.c = R.db(self.ctx)
        pid = R.slug(name)
        self.c.execute("UPDATE osoby SET email=? WHERE id IN (?, 'tomasz-solny')", (pid + "@example.com", pid))
        self.c.execute("UPDATE osoby SET email='tomasz@example.com' WHERE id='tomasz-solny'")
        self.c.commit()
        R.refresh_busy(self.c, pid, when=NOW)
        return pid

    def test_link_calcom(self):
        self.assertEqual(R.parse_calcom("https://cal.com/andrzej-kwiatkowski/spotkanie-gwaranckie"), "andrzej-kwiatkowski/spotkanie-gwaranckie")
        self.assertEqual(R.parse_calcom("cal.com/andrzej-kwiatkowski/spotkanie-gwaranckie?month=2026-11"), "andrzej-kwiatkowski/spotkanie-gwaranckie")
        self.assertEqual(R.parse_calcom("https://cal.com/andrzej-kwiatkowski"), "")
        self.assertEqual(R.parse_calcom("https://calendar.google.com/x/basic.ics"), "")

    def test_domyslnie_podpiety_z_struktury(self):
        adam = self.podepnij()
        g = R.guarantor(self.c, adam)
        self.assertEqual(g["calcom"], "adam-w/spotkanie-gwaranckie")
        self.assertTrue(g["gotowe"])
        self.assertEqual(g["limit_tyg"], 8)
        R.save_guarantor(self.c, adam, calcom="")                 # sam przełączył się na iCal — nie nadpisuję przy kolejnym starcie
        self.c.close()
        self.c = R.db(self.ctx)
        self.assertEqual(R.guarantor(self.c, adam)["calcom"], "")

    def test_rezerwacja_w_calcom(self):
        adam = self.podepnij()
        day = R.slots(self.c, self.st, "tomasz-solny", "analiza", MON, NOW)
        times = [s.strftime("%H:%M") for s, _ in day]
        self.assertIn("10:15", times)                             # godzina z cal.com spoza siatki co 30 min
        self.assertNotIn("10:00", times)
        start = dt.datetime.combine(MON, dt.time(10, 15), TZ)
        b = R.book(self.c, self.st, "tomasz-solny", "analiza", start, "miejsce", "biuro Zakopiańska", "rodzina 2+1", when=NOW)
        self.assertEqual((b["gwarant"], b["calcom_uid"]), (adam, "cal-uid-1"))
        post = next(x for x in self.cal.calls if x[0] == "POST")
        self.assertEqual(post[3]["start"], "2026-11-16T09:15:00Z")
        self.assertEqual(post[3]["attendee"]["email"], "tomasz@example.com")
        self.assertIn("Na miejscu: biuro Zakopiańska", post[3]["bookingFieldsResponses"]["notes"])
        self.assertNotIn("10:15", [s.strftime("%H:%M") for s, _ in R.slots(self.c, self.st, "tomasz-solny", "analiza", MON, NOW)])
        PB.after_booking(self.ctx, self.c, b)
        self.assertEqual([m["to"] for m in self.mails], ["tomasz@example.com"])  # prośbę do gwaranta wysyła cal.com
        self.assertTrue(any("cal.com" in s for s in self.ctx.sent))
        PB.periodic(self.ctx, self.c, when=NOW + dt.timedelta(hours=30), refresh=False, mail=False)
        self.assertEqual(R.booking(self.c, b["id"])["status"], "czeka")  # bez przypomnień i wygasania — to robi cal.com
        self.cal.status = "accepted"
        PB.sync_calcom(self.ctx, self.c, NOW)
        self.assertEqual(R.booking(self.c, b["id"])["status"], "potwierdzone")
        PB.cancel_by_adept(self.ctx, self.c, R.booking(self.c, b["id"]))
        self.assertTrue(any(x[1] == "/bookings/cal-uid-1/cancel" for x in self.cal.calls))
        self.assertEqual(R.booking(self.c, b["id"])["status"], "anulowane")

    def test_odmowa_calcom_bierze_nastepnego(self):
        self.podepnij()
        wiktor = self.ready("Wiktor Buk", [[0, 540, 1080]], 3)
        self.cal.refuse = True
        start = dt.datetime.combine(MON, dt.time(10, 30), TZ)
        b = R.book(self.c, self.st, "tomasz-solny", "usluga", start, when=NOW)
        self.assertEqual((b["gwarant"], b["calcom_uid"]), (wiktor, ""))

    def test_onboarding_z_calcom_i_whatsapp(self):
        app = PN.make_app(self.ctx).test_client()
        p = R.find_person(self.c, "Wiktor Buk")
        self.c.execute("UPDATE osoby SET email='wiktor@example.com' WHERE id=?", (p["id"],))
        self.c.commit()
        app.get(f"/l/{p['token']}")
        tok = re.search(r'name="csrf" value="([^"]+)"', app.get("/gwarant/start").get_data(as_text=True)).group(1)
        r = app.post("/gwarant/start?k=1", data={"csrf": tok, "zrodlo": "calcom", "calcom": "https://cal.com/nie-ma/x"})
        self.assertIn("Nie udało się odczytać", r.get_data(as_text=True))
        r = app.post("/gwarant/start?k=1", data={"csrf": tok, "zrodlo": "calcom", "calcom": "https://cal.com/wiktor-b/gwarant"})
        self.assertIn("k=2", r.headers["Location"])
        self.assertIn("cal.com podłączony", app.get(r.headers["Location"]).get_data(as_text=True))
        app.post("/gwarant/start?k=2", data={"csrf": tok, "dostepnosc": "[]", "limit": "2"})
        g = R.guarantor(self.c, p["id"])
        self.assertEqual((g["calcom"], g["limit_tyg"], g["gotowe"]), ("wiktor-b/gwarant", 2, 1))
        out = GW.on_message(self.ctx, {"text": "gwaranci calcom Olga Ruda https://cal.com/olga/gw"})
        self.assertIn("cal.com podpięty", out)


class Naprawy2143(CalCom):
    """2.14.3: cal.com odrzuca formularz → prośba idzie mailem; Gmail zrywa połączenie → ponowienie i kolejka."""
    def test_calcom_formularz_odrzucony_idzie_mailem(self):
        adam = self.podepnij()
        self.cal.invalid = True
        start = dt.datetime.combine(MON, dt.time(10, 15), TZ)
        b = R.book(self.c, self.st, "tomasz-solny", "analiza", start, when=NOW)
        self.assertEqual((b["gwarant"], b["calcom_uid"]), (adam, ""))               # ten sam gwarant, bez „Termin zajęty”
        self.assertIn("error_required_field", b["calcom_blad"])
        posts = [x[3] for x in self.cal.calls if x[0] == "POST"]
        self.assertEqual(len(posts), 2)
        self.assertNotIn("bookingFieldsResponses", posts[1])                      # druga, najprostsza próba
        PB.after_booking(self.ctx, self.c, b)
        self.assertEqual([m["to"] for m in self.mails], [adam + "@example.com", "tomasz@example.com"])
        self.assertTrue(self.mails[0]["ics"])
        self.assertTrue(any("prośba poszła mailem" in t for t in self.ctx.sent))
        self.assertIn("error_required_field", R.meta_get(self.c, "calcom_ostatni_blad"))

    def test_adept_bez_maila_idzie_mailem_do_gwaranta(self):
        adam = self.podepnij()
        self.c.execute("UPDATE osoby SET email='' WHERE id='tomasz-solny'")
        self.c.commit()
        b = R.book(self.c, self.st, "tomasz-solny", "analiza", dt.datetime.combine(MON, dt.time(10, 15), TZ), when=NOW)
        self.assertEqual((b["gwarant"], b["calcom_uid"]), (adam, ""))
        self.assertFalse([x for x in self.cal.calls if x[0] == "POST"])

    def test_kolejka_maili(self):
        p = patch.object(R, "send_mail", side_effect=R.MailError("Gmail zerwał połączenie (SMTPServerDisconnected)"))
        p.start()
        err = R.send_or_queue(self.ctx, self.c, "gw@example.com", "Prośba", "treść", ics="X", booking_id=7)
        p.stop()
        self.assertIn("w kolejce", err)
        self.assertEqual(R.flush_queue(self.ctx, self.c, NOW), [])                 # jeszcze nie pora
        PB.periodic(self.ctx, self.c, when=dt.datetime.now(TZ) + dt.timedelta(minutes=5), refresh=False, mail=False)
        self.assertEqual([(m["to"], m["ics"]) for m in self.mails], [("gw@example.com", "X")])
        self.assertTrue(any("wyszedł za 2. razem" in t for t in self.ctx.sent))
        with patch.object(R, "send_mail", side_effect=R.MailError("Gmail odrzucił hasło aplikacji")):
            self.assertNotIn("kolejce", R.send_or_queue(self.ctx, self.c, "gw@example.com", "x", "y"))   # zły login — bez kolejki

    def test_smtp_ponawia_i_przechodzi_na_465(self):
        import smtplib
        tried = []

        class Box:
            def __init__(self, host, port, timeout=60, context=None):
                tried.append(port)
                if len(tried) < 3:
                    raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
            def ehlo(self): pass
            def starttls(self, context=None): pass
            def login(self, a, b): pass
            def send_message(self, m): return {}
            def quit(self): pass
        from email.message import EmailMessage
        with patch.object(R.smtplib, "SMTP", Box), patch.object(R.smtplib, "SMTP_SSL", Box):
            R.smtp_send("seb@gmail.com", "abcd efgh", EmailMessage(), pause=0)
        self.assertEqual(tried, [587, 587, 465])

        class Bad(Box):
            def __init__(self, *a, **k): pass
            def login(self, a, b): raise smtplib.SMTPAuthenticationError(535, b"bad")
        with patch.object(R.smtplib, "SMTP", Bad), self.assertRaises(R.MailError) as e:
            R.smtp_send("seb@gmail.com", "x", EmailMessage(), pause=0)
        self.assertIn("hasło aplikacji", str(e.exception))

    def test_calcom_test_pokazuje_szczegoly(self):
        import importlib, io, contextlib as cl
        adam = self.podepnij()
        self.cal.invalid = True
        R.book(self.c, self.st, "tomasz-solny", "analiza", dt.datetime.combine(MON, dt.time(10, 15), TZ), when=NOW)
        init = importlib.import_module(R.__name__.rsplit(".", 1)[0])
        out = io.StringIO()
        with patch.object(R, "calcom_http", self.cal), cl.redirect_stdout(out):
            init._calcom_test(self.ctx, self.c)
        text = out.getvalue()
        self.assertIn("Wolne terminy na 14 dni", text)
        self.assertIn("error_required_field", text)
        self.assertIn("kod 400", text)
        self.assertIn("ukryte (Hidden)", text)

    def test_maile_w_eleganckim_stylu(self):
        h = R.html_mail("Spotkanie potwierdzone 🎉", "Tekst", [("Kiedy", "jutro")], [("OK", "https://x")])
        self.assertIn(">Spotkanie potwierdzone<", h)
        self.assertNotIn("🎉", h)
        self.assertIn("letter-spacing:.16em;text-transform:uppercase", h)

    def test_domyslna_skrzynka(self):
        self.assertEqual(R.mailbox(self.ctx, self.c)[0], "sebastian.k.kwiatkowski@gmail.com")


class Konto228(Panel):
    """2.28: jeden wspólny link /witaj → mail służbowy imie.nazwisko@inpartners.pl → link „Ustaw konto” → hasło → logowanie."""

    def link_from_mail(self):
        m = re.search(r"/konto/([\w-]+)", self.mails[-1]["text"])
        return m.group(1)

    def test_rozpoznanie_po_wzorze(self):
        self.assertEqual(R.find_by_email(self.c, "Malgorzata.Zolc@InPartners.pl")["imie_nazwisko"], "Małgorzata Żółć")
        self.assertEqual(R.find_by_email(self.c, "lukasz.cis@inpartners.pl")["id"], "lukasz-cis")
        self.assertIsNone(R.find_by_email(self.c, "lukasz.cis@gmail.com"))          # tylko domena firmowa
        self.assertIsNone(R.find_by_email(self.c, "nikt.taki@inpartners.pl"))
        self.assertEqual(R.firm_mail(R.find_person(self.c, "Bartek Świeży")), "bartek.swiezy@inpartners.pl")

    def test_pelna_droga_adepta(self):
        tok = self.csrf("/witaj")
        r = self.app.post("/witaj/mail", data={"csrf": tok, "email": "tomasz.dekiel@inpartners.pl"})
        self.assertIn("Sprawdź skrzynkę", r.get_data(as_text=True))
        self.assertEqual(self.mails[-1]["to"], "tomasz.dekiel@inpartners.pl")
        self.assertEqual(R.find_person(self.c, "Tomasz Dekiel")["email"], "tomasz.dekiel@inpartners.pl")
        k = self.link_from_mail()
        html = self.app.get(f"/konto/{k}").get_data(as_text=True)
        self.assertIn("Tomasz Dekiel", html)
        self.assertIn("adept", html)
        csrf = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
        r = self.app.post(f"/konto/{k}", data={"csrf": csrf, "haslo": "krotkie", "haslo2": "krotkie"})
        self.assertIn("co najmniej", r.get_data(as_text=True))
        r = self.app.post(f"/konto/{k}", data={"csrf": csrf, "haslo": "Feniks2026!", "haslo2": "Feniks2026!"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/"))
        self.assertEqual(self.app.get(f"/konto/{k}").status_code, 404)                 # link jednorazowy
        self.assertTrue(any("ustawił(a) konto" in x for x in self.ctx.sent))
        self.app.get("/wyloguj")
        tok = self.csrf("/witaj")
        r = self.app.post("/zaloguj", data={"csrf": tok, "email": "Tomasz.Dekiel@inpartners.pl", "haslo": "zle-haslo"})
        self.assertEqual(r.status_code, 401)
        r = self.app.post("/zaloguj", data={"csrf": tok, "email": "Tomasz.Dekiel@inpartners.pl", "haslo": "Feniks2026!"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.app.get("/").headers["Location"].split("?")[0][-9:], "/rezerwuj")

    def test_gwarant_idzie_do_onboardingu(self):
        tok = self.csrf("/witaj")
        self.app.post("/witaj/mail", data={"csrf": tok, "email": "wiktor.buk@inpartners.pl"})
        k = self.link_from_mail()
        self.assertIn("gwarant", self.mails[-1]["text"] + self.app.get(f"/konto/{k}").get_data(as_text=True))
        csrf = self.csrf(f"/konto/{k}")
        self.app.post(f"/konto/{k}", data={"csrf": csrf, "haslo": "Gwarant123", "haslo2": "Gwarant123"})
        self.assertIn("/gwarant/start", self.app.get("/").headers["Location"])

    def test_nieznany_mail_i_przypisanie_przez_admina(self):
        tok = self.csrf("/witaj")
        r = self.app.post("/witaj/mail", data={"csrf": tok, "email": "kuba.d@inpartners.pl"})
        self.assertIn("Nie widzę Cię jeszcze", r.get_data(as_text=True))
        self.assertEqual(self.mails, [])
        r = self.app.post("/witaj/mail", data={"csrf": tok, "email": "kuba@gmail.com"})
        self.assertEqual(r.status_code, 400)                                           # tylko mail służbowy
        self.app.post("/dostep", data={"csrf": tok, "email": "kuba.d@inpartners.pl", "imie_nazwisko": "Kuba Dąb", "przelozony": "Adam Wierzba"})
        self.c.execute("UPDATE osoby SET email='marek.dyrektor@inpartners.pl' WHERE id='marek-dyrektor'")
        self.c.commit()
        self.login("Marek Dyrektor")
        html = self.app.get("/admin").get_data(as_text=True)
        self.assertIn("Przypisz do: Kuba Dąb", html)
        self.assertIn("/witaj", html)
        aid = self.c.execute("SELECT id FROM prosby").fetchone()["id"]
        csrf = self.csrf("/admin")
        r = self.app.post("/admin", data={"csrf": csrf, "akcja": "przypisz", "id": aid, "osoba": "kuba-dab"})
        self.assertIn("Link „Ustaw konto” wysłany", r.get_data(as_text=True))
        self.assertEqual(self.mails[-1]["to"], "kuba.d@inpartners.pl")
        self.assertEqual(R.find_by_email(self.c, "kuba.d@inpartners.pl")["id"], "kuba-dab")

    def test_limity_wysylki_i_logowania(self):
        tok = self.csrf("/witaj")
        self.app.post("/witaj/mail", data={"csrf": tok, "email": "olga.ruda@inpartners.pl"})
        r = self.app.post("/witaj/mail", data={"csrf": tok, "email": "olga.ruda@inpartners.pl"})
        self.assertIn("Link już wysłany", r.get_data(as_text=True))
        self.assertEqual(len(self.mails), 1)
        R.set_password(self.c, "olga-ruda", "Dobrehaslo1")
        for _ in range(R.LOGIN_FAILS):
            self.assertIsNone(R.check_login(self.c, "olga.ruda@inpartners.pl", "zle", NOW))
        self.assertIsNone(R.check_login(self.c, "olga.ruda@inpartners.pl", "Dobrehaslo1", NOW))      # blokada 15 min
        self.assertIsNotNone(R.check_login(self.c, "olga.ruda@inpartners.pl", "Dobrehaslo1", NOW + dt.timedelta(minutes=16)))
        self.assertEqual(self.app.post("/zaloguj", data={"csrf": "zly", "email": "x", "haslo": "y"}).status_code, 400)   # CSRF

    def test_nowy_link_uniewaznia_stary_i_wygasa(self):
        a = R.account_link(self.c, "olga-ruda", NOW)
        b = R.account_link(self.c, "olga-ruda", NOW)
        self.assertIsNone(R.account_link_person(self.c, a, NOW))
        self.assertIsNotNone(R.account_link_person(self.c, b, NOW))
        self.assertIsNone(R.account_link_person(self.c, b, NOW + dt.timedelta(hours=R.LINK_HOURS + 1)))

    def test_polecenia_i_whatsapp(self):
        import io, contextlib as cl
        out = io.StringIO()
        with cl.redirect_stdout(out):
            GW.cmd_wspolny(self.ctx, [])
        self.assertIn("/witaj", out.getvalue())
        self.assertIn("imie.nazwisko@inpartners.pl", out.getvalue())
        self.assertIn("/witaj", GW.on_message(self.ctx, {"text": "gwaranci wspólny link"}))
        done, unknown, bad = R.import_emails(self.c, "Olga Ruda; o.ruda@inpartners.pl\nNikt Taki, n@x.pl\nzła linia")
        self.assertEqual((done, unknown, bad), (1, ["Nikt Taki"], ["zła linia"]))
        self.assertEqual(R.find_by_email(self.c, "o.ruda@inpartners.pl")["id"], "olga-ruda")



class Plany252(Panel):
    """2.52.0 — Plany finansowe dla adepta w panelu Gwarantów: uprawnienie „plany”, kafelek w centrum, tylko swoje plany."""

    def setUp(self):
        super().setUp()
        import importlib, sys as _s
        _s.path.insert(0, str(ROOT))
        import test_plany as TP
        self.pmod = importlib.import_module("dodatki.plany")
        self.pctx = TP.Ctx(tempfile.mkdtemp())
        self.app = PN.make_app(self.ctx, plany=(self.pmod, self.pctx)).test_client()
        for pid in ("beata-klon", "lukasz-cis"):
            self.c.execute("UPDATE osoby SET email=? WHERE id=?", (pid + "@example.com", pid))
        self.c.commit()
        R.set_permission(self.c, "beata-klon", "plany", True)

    def test_adept_plany(self):
        self.login("Beata Klon")
        home = self.app.get("/").get_data(as_text=True)
        self.assertIn("Plany finansowe", home)
        self.assertNotIn("Kalkulator ubezpieczeń", home)                                   # bez uprawnienia „kalkulator”
        tok = self.csrf("/plany")
        r = self.app.post("/plany/nowy", data={"csrf": tok, "klient": "Nowakowie"})
        pid = int(r.headers["Location"].split("/plany/")[1].split("?")[0])
        self.assertEqual(self.pmod.get(self.pctx, pid)["wlasciciel"], "beata-klon")
        other = self.pmod.new_plan(self.pctx, "Klient Andrzeja")
        self.assertEqual(self.app.get(f"/plany/{other}").status_code, 404)
        self.assertEqual(self.app.get("/plany/oferty").status_code, 404)

    def test_bez_uprawnienia_i_admin(self):
        self.login("Łukasz Cis")
        self.assertEqual(self.app.get("/plany").status_code, 403)
        self.c.execute("UPDATE osoby SET admin=1, email='wiktor@example.com' WHERE id='wiktor-buk'")
        self.c.commit()
        self.login("Wiktor Buk")
        tok = self.csrf("/admin")
        self.assertIn('value="plany"', self.app.get("/admin").get_data(as_text=True))
        self.app.post("/admin", data={"csrf": tok, "akcja": "plany", "osoba": "lukasz-cis", "wl": "1"})
        self.assertTrue(R.can_plan(R.person(self.c, "lukasz-cis")))
        self.assertFalse(R.can_calc(R.person(self.c, "lukasz-cis")))

if __name__ == "__main__":
    unittest.main()


class Kalkulator24517(Panel):
    """2.45.17 — Kalkulator ubezpieczeń dla asystenta (Szymon) w panelu Gwarantów: tylko swoje kalkulacje, bez ustawień portali."""

    def setUp(self):
        super().setUp()
        import importlib, sys as _s
        _s.path.insert(0, str(ROOT))
        import test_kalkulacje as TK
        self.TK = TK
        self.kmod = importlib.import_module("dodatki.kalkulacje")
        self.kctx = TK.FakeCtx(tempfile.mkdtemp())
        self.app = PN.make_app(self.ctx, kalk=(self.kmod, self.kctx)).test_client()
        for pid in ("beata-klon", "lukasz-cis"):
            self.c.execute("UPDATE osoby SET email=? WHERE id=?", (pid + "@example.com", pid))
        self.c.commit()
        R.set_permission(self.c, "beata-klon", "kalkulator", True)

    def test_asystent_tylko_swoje(self):
        self.login("Beata Klon")
        self.assertIn("Kalkulator ubezpieczeń", self.app.get("/").get_data(as_text=True))      # centrum z dwoma panelami
        html = self.app.get("/kalkulator").get_data(as_text=True)
        self.assertIn("Nowa kalkulacja", html)
        self.assertNotIn("Ustawienia portali", html)
        self.assertEqual(self.app.get("/kalkulator/ustawienia").status_code, 404)
        tok = self.csrf("/kalkulator")
        r = self.app.post("/kalkulator/nowa", data=dict(self.TK.FORM, csrf=tok))
        kid = int(r.headers["Location"].split("/kalkulator/")[1].split("?")[0])
        with contextlib.closing(self.kmod.con(self.kctx)) as kc:
            row = kc.execute("SELECT * FROM kalkulacje WHERE id=?", (kid,)).fetchone()
            self.assertEqual((row["wlasciciel"], row["wlasciciel_nazwa"]), ("beata-klon", "Beata Klon"))
            other = self.kmod.new_job(self.kctx, {"klient": "Andrzeja", "osoby": []})            # kalkulacja Andrzeja z jego panelu
        self.assertEqual(self.app.get(f"/kalkulator/{kid}").status_code, 200)
        self.assertEqual(self.app.get(f"/kalkulator/{other}").status_code, 404)                 # cudzej nie widzi
        self.assertNotIn("Andrzeja", self.app.get("/kalkulator").get_data(as_text=True))

    def test_bez_uprawnienia(self):
        self.login("Łukasz Cis")
        self.assertEqual(self.app.get("/kalkulator").status_code, 403)
        self.assertNotIn("Kalkulator", self.app.get("/rezerwuj").get_data(as_text=True).split("<main")[0])

    def test_mail_po_kalkulacji_i_dostep_w_adminie(self):
        kid = self.kmod.new_job(self.kctx, {"klient": "Kowalski", "osoby": []}, "beata-klon", "Beata Klon")
        with contextlib.closing(self.kmod.con(self.kctx)) as kc:
            self.kmod._save(kc, kid, status="gotowa", propozycje=[{"najlepsza": True, "wariant": "Dopasowany", "nazwa": "Vie na Życie", "suma": 111.16}])
        self.assertEqual(PB.calc_notify(self.ctx, self.c, (self.kmod, self.kctx)), 1)
        m = self.mails[-1]
        self.assertEqual((m["to"], m["subject"]), ("beata-klon@example.com", "Kalkulacja gotowa: Kowalski"))
        self.assertIn(f"/kalkulator/{kid}", m["text"])
        self.assertEqual(PB.calc_notify(self.ctx, self.c, (self.kmod, self.kctx)), 0)            # tylko raz
        self.c.execute("UPDATE osoby SET admin=1 WHERE id='wiktor-buk'")
        self.c.execute("UPDATE osoby SET email='wiktor@example.com' WHERE id='wiktor-buk'")
        self.c.commit()
        self.login("Wiktor Buk")
        tok = self.csrf("/admin")
        self.app.post("/admin", data={"csrf": tok, "akcja": "kalkulator", "osoba": "lukasz-cis", "wl": "1"})
        self.assertTrue(R.can_calc(R.person(self.c, "lukasz-cis")))
