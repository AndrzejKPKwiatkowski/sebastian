"""2.39: Kampanie — skrzynka (Wysłane → kampanie, Odebrane → odpowiedzi), etykiety, nic nie umyka, kalendarz, WhatsApp, panel."""
import contextlib, email.utils, sqlite3, tempfile, time, unittest
from email.message import EmailMessage
from pathlib import Path

import dodatki.kampanie as M
from dodatki.kampanie import kalendarz as KAL, poczta as PO, rdzen as R, silnik as S, wa as WAX

NOW = time.time()


def mail(frm, to, subj, body="", when=None, mid=None, reply_to=None, headers=None):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = frm, to, subj
    m["Date"] = email.utils.formatdate(when or NOW - 86400 * 3, localtime=True)
    m["Message-ID"] = mid or email.utils.make_msgid()
    if reply_to:
        m["In-Reply-To"] = reply_to
    for k, v in (headers or {}).items():
        m[k] = v
    m.set_content(body or "Treść")
    return m


class FakeIMAP:
    """Minimalny serwer IMAP: foldery INBOX i „Wys&AUI-ane” (Wysłane), UID-y od 1."""
    def __init__(self, sent, inbox):
        self.box = {"Wys&AUI-ane": list(sent), "INBOX": list(inbox)}
        self.cur = None

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\HasNoChildren \\Sent) "/" "Wys&AUI-ane"']

    def select(self, name, readonly=True):
        self.cur = name.strip('"')
        return ("OK", [b"1"]) if self.cur in self.box else ("NO", [b""])

    def response(self, code):
        return code, [b"777"]

    def uid(self, cmd, *args):
        msgs = self.box[self.cur]
        if cmd == "search":
            q = args[-1]
            if q.startswith("UID"):
                lo = int(q.split()[1].split(":")[0])
                return "OK", [" ".join(str(i + 1) for i in range(lo - 1, len(msgs))).encode()]
            return "OK", [" ".join(str(i + 1) for i in range(len(msgs))).encode()]
        ids = [int(x) for x in args[0].split(",")]
        out = []
        for i in ids:
            raw = msgs[i - 1].as_bytes()
            if "HEADER.FIELDS" in args[1]:
                head = raw.split(b"\n\n", 1)[0] + b"\n\n"
                out.append((f"{i} (UID {i} RFC822.SIZE {len(raw)} BODY[HEADER.FIELDS] {{{len(head)}}}".encode(), head))
            else:
                out.append((f"{i} (UID {i} BODY[] {{{len(raw)}}}".encode(), raw))
            out.append(b")")
        return "OK", out

    def logout(self):
        pass


class Ctx:
    def __init__(self, root):
        self.root, self.sent = Path(root), []

    def folder(self):
        self.root.mkdir(parents=True, exist_ok=True)
        return self.root

    def settings(self):
        return {"min_maili_w_kampanii": 15}

    def ask(self, prompt, **kw):
        if "Oceń ją" in prompt:
            t = prompt.split("ODPOWIEDŹ:")[-1]
            if "chętnie" in t.lower():
                return {"etykieta": "zainteresowany", "streszczenie": "Chce porozmawiać.", "telefon": "601 234 567"}
            if "ile" in t.lower():
                return {"etykieta": "pytanie", "streszczenie": "Pyta o warunki."}
            return {"etykieta": "inne", "streszczenie": "Inne."}
        if "Napisz krótką" in prompt:
            return {"temat": "Re: Współpraca", "tresc": "Dzień dobry, dziękuję… Andrzej Kwiatkowski"}
        return {}

    def send_text(self, text, purpose=""):
        self.sent.append(text)


def campaign_mailbox(n=20):
    sent, mids = [], {}
    for i in range(n):
        name, addr = f"Jan{i} Kowalski{i}", f"jan{i}.kowalski{i}@firma{i}.pl"
        mid = f"<kamp{i}@inpartners.pl>"
        mids[addr] = mid
        sent.append(mail("Andrzej <andrzej.kwiatkowski@inpartners.pl>", f"{name} <{addr}>", f"Jan{i}, współpraca w inPartners — zaproszenie", when=NOW - 7 * 86400, mid=mid))
    sent.append(mail("andrzej.kwiatkowski@inpartners.pl", "ktos@prywatny.pl", "Faktura za listopad"))
    inbox = [
        mail("Jan0 Kowalski0 <jan0.kowalski0@firma0.pl>", "andrzej.kwiatkowski@inpartners.pl", "Re: współpraca",
             "Dzień dobry, chętnie porozmawiam. Tel. 601 234 567\n\nW dniu 1.12 Andrzej napisał:\n> zaproszenie", NOW - 3 * 86400, reply_to=mids["jan0.kowalski0@firma0.pl"]),
        mail("Jan1 <jan1.kowalski1@firma1.pl>", "andrzej.kwiatkowski@inpartners.pl", "Re: współpraca", "Proszę mnie wypisać z listy i nie wysyłać więcej.", NOW - 2 * 86400),
        mail("Jan2 <jan2.kowalski2@firma2.pl>", "andrzej.kwiatkowski@inpartners.pl", "Automatic reply: współpraca", "Jestem na urlopie do 10.12.", NOW - 86400,
             headers={"Auto-Submitted": "auto-replied"}),
        mail("MAILER-DAEMON@inpartners.pl", "andrzej.kwiatkowski@inpartners.pl", "Undelivered Mail Returned to Sender",
             "Final-Recipient: rfc822; jan3.kowalski3@firma3.pl\nUser unknown", NOW - 86400),
        mail("Jan4 <jan4.prywatny@gmail.com>", "andrzej.kwiatkowski@inpartners.pl", "Re: Jan4, współpraca w inPartners — zaproszenie",
             "Ile wynosi prowizja?", NOW - 3600),
        mail("Newsletter <news@sklep.pl>", "andrzej.kwiatkowski@inpartners.pl", "Promocja", "Kup teraz", NOW - 3600),
        mail("ktos@prywatny.pl", "andrzej.kwiatkowski@inpartners.pl", "Re: Faktura za listopad", "Dziękuję, otrzymałem.", NOW - 3600),
    ]
    return sent, inbox


class Mailbox(unittest.TestCase):
    def setUp(self):
        self.ctx = Ctx(Path(tempfile.mkdtemp()) / "kampanie")
        self.c = M.con(self.ctx)
        sent, inbox = campaign_mailbox()
        self.imap = FakeIMAP(sent, inbox)
        PO.scan(self.c, lambda a: self.imap, {"user": "andrzej.kwiatkowski@inpartners.pl"})

    def tearDown(self):
        self.c.close()

    def test_campaign_grouped_people_and_every_reply_caught(self):
        camps = self.c.execute("SELECT * FROM kampanie").fetchall()
        self.assertEqual(len(camps), 1)                                       # personalizowany temat → jedna kampania
        self.assertEqual(camps[0]["status"], "propozycja")
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM osoby").fetchone()[0], 21)   # +1 odpisał z prywatnego adresu
        self.assertIsNone(self.c.execute("SELECT 1 FROM osoby WHERE email='ktos@prywatny.pl'").fetchone())
        got = {r["email"] for r in self.c.execute("SELECT email FROM odpowiedzi")}
        self.assertEqual(got, {"jan0.kowalski0@firma0.pl", "jan1.kowalski1@firma1.pl", "jan2.kowalski2@firma2.pl",
                               "jan3.kowalski3@firma3.pl", "jan4.prywatny@gmail.com"})   # newsletter pominięty
        S.label_pending(self.c, lambda p: self.ctx.ask(p))
        labels = {r["email"]: r["etykieta"] for r in self.c.execute("SELECT email, etykieta FROM odpowiedzi")}
        self.assertEqual(labels, {"jan0.kowalski0@firma0.pl": "zainteresowany", "jan1.kowalski1@firma1.pl": "wypisz",
                                  "jan2.kowalski2@firma2.pl": "autoodpowiedz", "jan3.kowalski3@firma3.pl": "zly_adres",
                                  "jan4.prywatny@gmail.com": "pytanie"})
        o = dict(self.c.execute("SELECT * FROM osoby WHERE email='jan0.kowalski0@firma0.pl'").fetchone())
        self.assertEqual((o["etap"], o["telefon"]), ("odpowiedz", "48601234567"))
        blocked = {r[0] for r in self.c.execute("SELECT email FROM nie_wysylac")}
        self.assertEqual(blocked, {"jan1.kowalski1@firma1.pl", "jan3.kowalski3@firma3.pl"})
        reply = self.c.execute("SELECT tresc FROM odpowiedzi WHERE email='jan0.kowalski0@firma0.pl'").fetchone()[0]
        self.assertNotIn("zaproszenie", reply)                                # bez cytatu
        # nic nie umyka: wszystkie odpowiedzi czekają, dopóki nie zdecydujesz
        rows, counts = S.inbox(self.c)
        self.assertEqual({r["email"] for r in rows}, {"jan0.kowalski0@firma0.pl", "jan1.kowalski1@firma1.pl", "jan4.prywatny@gmail.com"})
        autos, _ = S.inbox(self.c, "automaty")
        self.assertEqual(len(autos), 2)
        self.assertTrue(S.decide(self.c, rows[0]["msgid"], "spotkanie"))
        self.assertEqual(len(S.inbox(self.c)[0]), 2)
        # drugi przebieg nie dubluje
        PO.scan(self.c, lambda a: self.imap, {"user": "andrzej.kwiatkowski@inpartners.pl"})
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM odpowiedzi").fetchone()[0], 5)

    def test_todo_auto_handled_stats_goal_and_draft(self):
        S.label_pending(self.c, lambda p: self.ctx.ask(p))
        self.assertEqual(S.todo(self.c, NOW), [])                             # propozycja (jeszcze nie śledzona) nie zaśmieca „do zrobienia”
        self.c.execute("UPDATE kampanie SET status='aktywna'")
        todo = S.todo(self.c, NOW)
        kinds = {t["osoba"]["email"]: t["rodzaj"] for t in todo}
        self.assertEqual(kinds.get("jan0.kowalski0@firma0.pl"), "odpisz")
        self.assertNotIn("jan1.kowalski1@firma1.pl", kinds)                   # wypisany — nie przypominamy
        # odpisałeś ze skrzynki → odpowiedź obsłużona sama
        self.imap.box["Wys&AUI-ane"].append(mail("andrzej.kwiatkowski@inpartners.pl", "jan0.kowalski0@firma0.pl", "Re: współpraca", "Zapraszam", NOW - 60))
        PO.scan(self.c, lambda a: self.imap, {"user": "andrzej.kwiatkowski@inpartners.pl"})
        self.assertEqual(S.auto_handled(self.c), 1)
        self.assertNotIn("jan0.kowalski0@firma0.pl", {r["email"] for r in S.inbox(self.c)[0]})
        cid = self.c.execute("SELECT id FROM kampanie").fetchone()[0]
        self.c.execute("UPDATE kampanie SET status='aktywna', typ='rekrutacja', cel_liczba=2, cel_etap='spotkanie' WHERE id=?", (cid,))
        R.advance(self.c, "jan0.kowalski0@firma0.pl", "spotkanie")
        st = S.stats(self.c, cid)
        self.assertEqual([f["n"] for f in st["lejek"][:3]], [21, 3, 1])       # wysłano · odpowiedzi (z odmową) · spotkanie
        self.assertEqual((st["osiagniete"], st["proc_celu"]), (1, 50))
        d = S.draft(self.c, "jan4.prywatny@gmail.com", lambda p: self.ctx.ask(p))
        self.assertIn("Andrzej Kwiatkowski", d["tresc"])
        line = M.morning_line(self.c, NOW)
        self.assertIn("odpowiedzi czeka na decyzję", line)
        self.assertIn("1/2", line)


class CalendarAndWhatsApp(unittest.TestCase):
    def setUp(self):
        self.c = R.db(Path(tempfile.mkdtemp()) / "k.sqlite3")
        for e, n in (("anna.nowak@firma.pl", "Anna Nowak"), ("piotr@x.pl", "")):
            self.c.execute("INSERT INTO osoby(email,nazwa,etap) VALUES(?,?,'odpowiedz')", (e, n))

    def test_calendar_caldav_discovery_and_matching(self):
        ics = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:e1\nDTSTART:20261203T100000Z\nSUMMARY:Spotkanie Anna Nowak — współpraca\nEND:VEVENT\n"
               "BEGIN:VEVENT\nUID:e2\nDTSTART:20261204T100000Z\nSUMMARY:Rozmowa\nATTENDEE:mailto:piotr@x.pl\nEND:VEVENT\nEND:VCALENDAR")
        calls = []

        class Resp:
            def __init__(self, text, code=207):
                self.text, self.status_code = text, code

        def http(method, url, **kw):
            calls.append((method, url))
            body = kw.get("data", b"").decode()
            if "current-user-principal" in body:
                return Resp('<d:multistatus xmlns:d="DAV:"><d:response><d:propstat><d:prop><d:current-user-principal><d:href>/remote.php/dav/principals/users/andrzej/</d:href></d:current-user-principal></d:prop></d:propstat></d:response></d:multistatus>')
            if "calendar-home-set" in body:
                return Resp('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response><d:propstat><d:prop><c:calendar-home-set><d:href>/remote.php/dav/calendars/andrzej/</d:href></c:calendar-home-set></d:prop></d:propstat></d:response></d:multistatus>')
            if method == "PROPFIND":
                return Resp('<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response><d:href>/remote.php/dav/calendars/andrzej/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/></d:resourcetype></d:prop></d:propstat></d:response>'
                            '<d:response><d:href>/remote.php/dav/calendars/andrzej/personal/</d:href><d:propstat><d:prop><d:resourcetype><d:collection/><c:calendar/></d:resourcetype></d:prop></d:propstat></d:response></d:multistatus>')
            return Resp(f'<d:multistatus xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav"><d:response><d:propstat><d:prop><c:calendar-data>{ics}</c:calendar-data></d:prop></d:propstat></d:response></d:multistatus>')
        n_ev, n = KAL.sync(self.c, "andrzej", "x", "https://ecloud.global/remote.php/dav/", http=http, now=NOW)
        self.assertEqual((n_ev, n), (2, 2))
        self.assertIn(("REPORT", "https://ecloud.global/remote.php/dav/calendars/andrzej/personal/"), calls)
        self.assertEqual({r[0] for r in self.c.execute("SELECT etap FROM osoby")}, {"spotkanie"})
        with self.assertRaises(RuntimeError):
            KAL.sync(self.c, "a", "zle", http=lambda *a, **k: Resp("", 401))

    def test_whatsapp_by_phone_and_name_goes_to_replies(self):
        self.c.execute("UPDATE osoby SET telefon='48601234567' WHERE email='piotr@x.pl'")
        p = Path(tempfile.mkdtemp()) / "obserwacja.sqlite3"
        w = sqlite3.connect(p)
        w.execute("CREATE TABLE wmsg(id TEXT PRIMARY KEY, chat TEXT, chat_name TEXT, sender TEXT, sender_name TEXT, from_me INTEGER, is_group INTEGER, ts INTEGER, kind TEXT, text TEXT, audio TEXT)")
        w.executemany("INSERT INTO wmsg VALUES(?,?,?,?,?,?,?,?,?,?,?)", [
            ("1", "48601234567@s.whatsapp.net", "Piotr", "", "", 0, 0, int(NOW) - 100, "text", "Dzień dobry, w sprawie maila — kiedy możemy pogadać?", ""),
            ("2", "123@lid", "Anna Nowak", "", "", 1, 0, int(NOW) - 50, "text", "Dzień dobry Pani Anno", ""),
            ("3", "999@g.us", "Grupa", "", "", 0, 1, int(NOW) - 40, "text", "x", ""),
            ("4", "48999888777@s.whatsapp.net", "Obcy", "", "", 0, 0, int(NOW) - 30, "text", "hej", "")])
        w.commit()
        w.close()
        self.assertEqual(WAX.sync(self.c, p), 2)
        r = self.c.execute("SELECT kanal, email FROM odpowiedzi").fetchall()
        self.assertEqual([(x[0], x[1]) for x in r], [("whatsapp", "piotr@x.pl")])     # przychodzące → skrzynka odpowiedzi
        o = self.c.execute("SELECT ostatni_od, ostatni_do FROM osoby WHERE email='anna.nowak@firma.pl'").fetchone()
        self.assertGreater(o["ostatni_do"], 0)
        self.assertEqual(WAX.sync(self.c, p), 0)                                       # bez dubli

    def test_phone_and_stage_rules(self):
        self.assertEqual(R.phone("Pozdrawiam, Jan\ntel. 12 345 67 89"), "")            # stacjonarny w innym formacie — pomija
        self.assertEqual(R.phone("kom. 601-234-567"), "48601234567")
        self.assertEqual(R.phone("NIP 677 123 45 67"), "")
        R.advance(self.c, "piotr@x.pl", "odmowa")
        self.assertEqual(self.c.execute("SELECT etap FROM osoby WHERE email='piotr@x.pl'").fetchone()[0], "odmowa")
        R.advance(self.c, "piotr@x.pl", "spotkanie")                                     # spotkanie mimo wcześniejszego „nie”
        self.assertEqual(self.c.execute("SELECT etap FROM osoby WHERE email='piotr@x.pl'").fetchone()[0], "spotkanie")
        R.advance(self.c, "piotr@x.pl", "odpowiedz")                                     # nie cofa
        self.assertEqual(self.c.execute("SELECT etap FROM osoby WHERE email='piotr@x.pl'").fetchone()[0], "spotkanie")


class Panel(unittest.TestCase):
    def test_pages_decisions_and_only_in_andrzej_panel(self):
        from flask import Flask
        from dodatki.kampanie import web
        ctx = Ctx(Path(tempfile.mkdtemp()) / "kampanie")
        ctx.ask = Ctx.ask.__get__(ctx)
        with contextlib.closing(M.con(ctx)) as c:
            sent, inbox = campaign_mailbox()
            PO.scan(c, lambda a: FakeIMAP(sent, inbox), {"user": "andrzej.kwiatkowski@inpartners.pl"})
            S.label_pending(c, lambda p: ctx.ask(p))
            cid = c.execute("SELECT id FROM kampanie").fetchone()[0]
        from unittest.mock import patch
        self.enterContext(patch.object(M, "asker", lambda ctx_, tokens=500: (lambda p: ctx.ask(p))))
        app = Flask(__name__)
        app.secret_key = "x"
        web.register(app, ctx)
        cl = app.test_client()
        with cl.session_transaction() as s:
            s["csrf"] = "t"
        home = cl.get("/kampanie").get_data(as_text=True)
        self.assertIn("Nowe paczki maili", home)
        self.assertIn('<div class="big">3</div>', home)
        cl.post(f"/kampanie/kampania/{cid}/ustaw", data={"csrf": "t", "nazwa": "Rekrutacja pośredników XI", "typ": "rekrutacja", "cel_liczba": "3",
                                                      "cel_etap": "umowa", "status": "aktywna"})
        home = cl.get("/kampanie").get_data(as_text=True)
        self.assertIn("Rekrutacja pośredników XI", home)
        self.assertIn("Cel: 3", home)
        page = cl.get("/kampanie/odpowiedzi").get_data(as_text=True)
        self.assertIn("Proszę mnie wypisać", page)
        self.assertIn("Ile wynosi prowizja?", page)
        with contextlib.closing(M.con(ctx)) as c:
            mid = c.execute("SELECT msgid FROM odpowiedzi WHERE email='jan4.prywatny@gmail.com'").fetchone()[0]
        cl.post("/kampanie/odpowiedzi/decyzja", data={"csrf": "t", "msgid": mid, "decyzja": "odpisalem"})
        self.assertNotIn("Ile wynosi prowizja?", cl.get("/kampanie/odpowiedzi").get_data(as_text=True))
        self.assertIn("odpisałem / zajmę się tym", cl.get("/kampanie/osoba?e=jan4.prywatny%40gmail.com").get_data(as_text=True))
        cl.post("/kampanie/osoba/szkic", data={"csrf": "t", "e": "jan0.kowalski0@firma0.pl"})
        self.assertIn("Szkic odpowiedzi", cl.get("/kampanie/osoba?e=jan0.kowalski0%40firma0.pl").get_data(as_text=True))
        cl.post("/kampanie/osoba/zapisz", data={"csrf": "t", "e": "jan0.kowalski0@firma0.pl", "etap": "umowa", "nazwa": "Jan Kowalski",
                                               "nastepny_krok": "wysłać umowę", "notatka": ""})
        self.assertIn("1/3", cl.get("/kampanie").get_data(as_text=True))
        self.assertIn("Rekrutacja pośredników XI", cl.get(f"/kampanie/kampania/{cid}").get_data(as_text=True))
        self.assertIn("jan1.kowalski1@firma1.pl", cl.get("/kampanie/nie-wysylac.csv").get_data(as_text=True))
        cl.post("/kampanie/nie-wysylac", data={"csrf": "t"}, content_type="multipart/form-data")
        self.assertIn("jan0.kowalski0@firma0.pl;Jan Kowalski", cl.get(f"/kampanie/kampania/{cid}/eksport.csv").get_data(as_text=True))
        self.assertEqual(cl.get("/kampanie/osoba?e=nikt%40x.pl").status_code, 404)
        aga = (Path(M.__file__).parents[1] / "rekrutacja" / "panel.py").read_text(encoding="utf-8")
        self.assertNotIn("kampanie", aga)


if __name__ == "__main__":
    unittest.main()


class Plan240(unittest.TestCase):
    """2.40: kampanie główne z pliku wysyłki, warianty jako podkampanie (także małe paczki), liczone razem."""
    BAT = '''@echo off & python -x "%~f0"
KAMPANIE = json.loads(r"""[{"id": "posrednicy", "nazwa": "Rekrutacja – pośrednicy finansowi", "warianty": {"zaproszenie": ["Współpraca w pośrednictwie finansowym – Kraków", "treść"]}, "csv": "email\\nx@y.pl\\n"},
{"id": "l4", "nazwa": "Prywatne L4 – szkolenia dla firm", "warianty": {"zespol": ["Prywatne L4 dla osób na B2B – bezpłatne szkolenie dla Waszego zespołu", "t"], "klienci": ["Prywatne L4 dla Waszych klientów na JDG – propozycja współpracy", "t"]}, "csv": ""}]""")
'''

    def test_import_groups_variants_under_main_campaigns(self):
        plan = PO.plan_from_file(self.BAT)
        self.assertEqual([p["id"] for p in plan], ["posrednicy", "l4"])
        self.assertNotIn("csv", plan[0])                                        # bez list odbiorców
        sent = [mail("a@inpartners.pl", f"p{i}@biuro{i}.pl", "Współpraca w pośrednictwie finansowym – Kraków", when=NOW - 5 * 86400) for i in range(16)]
        sent += [mail("a@inpartners.pl", f"z{i}@it{i}.pl", "Prywatne L4 dla osób na B2B – bezpłatne szkolenie dla Waszego zespołu", when=NOW - 3 * 86400) for i in range(20)]
        sent += [mail("a@inpartners.pl", f"k{i}@ksiegowa{i}.pl", "Prywatne L4 dla Waszych klientów na JDG – propozycja współpracy", when=NOW - 2 * 86400) for i in range(5)]
        inbox = [mail("k1@ksiegowa1.pl", "a@inpartners.pl", "Re: Prywatne L4 dla Waszych klientów na JDG – propozycja współpracy", "Ile to kosztuje?", NOW - 3600)]
        c = R.db(Path(tempfile.mkdtemp()) / "k.sqlite3")
        PO.scan(c, lambda a: FakeIMAP(sent, inbox), {"user": "a@inpartners.pl"})
        self.assertEqual(c.execute("SELECT COUNT(*) FROM kampanie").fetchone()[0], 2)      # przed importem: 2 propozycje (5 maili — za mało)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM odpowiedzi").fetchone()[0], 0)     # odpowiedź spoza kampanii jeszcze nie łapana
        mains, subs = PO.import_plan(c, plan)
        self.assertEqual((mains, subs), (2, 1))                                 # 2 główne; 1 nowa podkampania, 2 przejęte z propozycji
        tops = {r["nazwa"]: r["typ"] for r in c.execute("SELECT * FROM kampanie WHERE rodzic=0")}
        self.assertEqual(tops, {"Rekrutacja – pośrednicy finansowi": "rekrutacja", "Prywatne L4 – szkolenia dla firm": "szkolenia"})
        l4 = c.execute("SELECT id FROM kampanie WHERE klucz='plan:l4'").fetchone()[0]
        st = S.stats(c, l4)
        self.assertEqual(st["wyslanych"], 25)
        self.assertEqual(sorted((p["wariant"], p["wyslanych"]) for p in st["podkampanie"]), [("klienci", 5), ("zespol", 20)])
        PO.scan(c, lambda a: FakeIMAP(sent, inbox + [mail("k2@ksiegowa2.pl", "a@inpartners.pl", "Re: x", "Chętnie", NOW - 60)]), {"user": "a@inpartners.pl"})
        self.assertIn("k2@ksiegowa2.pl", {r[0] for r in c.execute("SELECT email FROM odpowiedzi")})   # mała podkampania już śledzona
        self.assertEqual(PO.import_plan(c, plan), (0, 0))                       # ponowny import nic nie dubluje
        self.assertEqual(c.execute("SELECT COUNT(*) FROM kampanie").fetchone()[0], 5)

    def test_panel_shows_sub_campaigns_and_attach(self):
        from flask import Flask
        from dodatki.kampanie import web
        ctx = Ctx(Path(tempfile.mkdtemp()) / "kampanie")
        with contextlib.closing(M.con(ctx)) as c:
            sent = [mail("a@inpartners.pl", f"z{i}@it{i}.pl", "Prywatne L4 dla osób na B2B – bezpłatne szkolenie dla Waszego zespołu") for i in range(20)]
            sent += [mail("a@inpartners.pl", f"q{i}@q{i}.pl", "Inny mailing do firm w Krakowie") for i in range(16)]
            PO.scan(c, lambda a: FakeIMAP(sent, []), {"user": "a@inpartners.pl"})
            PO.import_plan(c, PO.plan_from_file(self.BAT))
            other = c.execute("SELECT id FROM kampanie WHERE status='propozycja'").fetchone()[0]
            l4 = c.execute("SELECT id FROM kampanie WHERE klucz='plan:l4'").fetchone()[0]
        app = Flask(__name__)
        app.secret_key = "x"
        web.register(app, ctx)
        cl = app.test_client()
        with cl.session_transaction() as s:
            s["csrf"] = "t"
        home = cl.get("/kampanie").get_data(as_text=True)
        self.assertIn("Prywatne L4 – szkolenia dla firm", home)
        self.assertIn("podkampanii", home)
        self.assertIn("albo to podkampania", home)
        cl.post(f"/kampanie/kampania/{other}/ustaw", data={"csrf": "t", "nazwa": "Inny", "typ": "klienci", "status": "aktywna", "rodzic": str(l4)})
        with contextlib.closing(M.con(ctx)) as c:
            self.assertEqual(c.execute("SELECT rodzic, typ FROM kampanie WHERE id=?", (other,)).fetchone()[:], (l4, "szkolenia"))
            self.assertEqual(S.stats(c, l4)["wyslanych"], 36)
        page = cl.get(f"/kampanie/kampania/{l4}").get_data(as_text=True)
        self.assertIn("Podkampanie", page)
        self.assertIn("Podkampania kampanii", cl.get(f"/kampanie/kampania/{other}").get_data(as_text=True))

    def test_old_database_gets_new_columns(self):
        p = Path(tempfile.mkdtemp()) / "k.sqlite3"
        old = sqlite3.connect(p)
        old.execute("CREATE TABLE kampanie(id INTEGER PRIMARY KEY, klucz TEXT UNIQUE, nazwa TEXT, typ TEXT DEFAULT 'rekrutacja', status TEXT DEFAULT 'propozycja', "
                    "cel_etap TEXT DEFAULT '', cel_liczba INTEGER DEFAULT 0, termin TEXT DEFAULT '', temat TEXT DEFAULT '', pierwsza REAL DEFAULT 0, ostatnia REAL DEFAULT 0, utworzono TEXT)")
        old.commit()
        old.close()
        c = R.db(p)
        self.assertTrue({"rodzic", "wariant"} <= {r[1] for r in c.execute("PRAGMA table_info(kampanie)")})


class CentrumTile(unittest.TestCase):
    def test_one_kampanie_tile_in_centrum(self):
        from unittest.mock import patch
        import centrum
        with patch.object(centrum, "cfg", lambda: {"sebastian": "https://mac-studio-ai.tail.ts.net:8765/", "rekrutacja": "http://x:8790"}):
            tiles = centrum.kafelki()
        k = [t for t in tiles if t["id"] == "kampanie"]
        self.assertEqual(len(k), 1)
        self.assertEqual(k[0]["url"], "https://mac-studio-ai.tail.ts.net:8765/kampanie")
        self.assertEqual([t["id"] for t in tiles][:3], ["rekrutacja", "sebastian", "kampanie"])
        self.assertNotIn("porownania", [t["id"] for t in tiles])


class OddHeaders2402(unittest.TestCase):
    """2.40.2: surowe 8-bitowe nagłówki (obiekt Header) i jeden zepsuty mail nie zatrzymują czytania skrzynki."""
    class Raw:
        def __init__(self, b):
            self.b = b

        def as_bytes(self):
            return self.b

    def test_raw_8bit_headers_and_broken_mail(self):
        sent = [mail("a@inpartners.pl", f"p{i}@biuro{i}.pl", "Współpraca w pośrednictwie finansowym – Kraków") for i in range(16)]
        sent.append(self.Raw("From: a@inpartners.pl\r\nTo: Józef Żółć <jozef@firma.pl>\r\nSubject: Współpraca w pośrednictwie finansowym – Kraków\r\n"
                             "Date: Mon, 30 Nov 2026 10:00:00 +0100\r\nMessage-ID: <raw1@x>\r\n\r\nTreść".encode("utf-8")))
        inbox = [self.Raw("From: Józef Żółć <jozef@firma.pl>\r\nTo: a@inpartners.pl\r\nSubject: Re: Współpraca – chętnie porozmawiam\r\n"
                          "Auto-Submitted: no\r\nDate: Tue, 1 Dec 2026 10:00:00 +0100\r\nMessage-ID: <raw2@x>\r\n\r\nChętnie, zadzwonię.".encode("utf-8")),
                 self.Raw(b"From: p1@biuro1.pl\r\nDate: zepsuta data\r\nSubject: Re: x\r\n\r\nOK")]
        c = R.db(Path(tempfile.mkdtemp()) / "k.sqlite3")
        a, b = PO.scan(c, lambda acc: FakeIMAP(sent, inbox), {"user": "a@inpartners.pl"})
        self.assertEqual(a, 17)
        self.assertIn("jozef@firma.pl", {r[0] for r in c.execute("SELECT email FROM osoby")})
        self.assertEqual({r[0] for r in c.execute("SELECT email FROM odpowiedzi")}, {"jozef@firma.pl", "p1@biuro1.pl"})
        self.assertEqual(R.meta_get(c, "poczta_blad", ""), "")
