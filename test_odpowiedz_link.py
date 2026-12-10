"""Testy 2.45.17: dodatek „Odpowiedź z linkiem”. Udawana skrzynka IMAP i wysyłka — nic nie wychodzi naprawdę."""
import contextlib, email, email.policy, importlib.util, json, os, sys, tempfile, unittest
from pathlib import Path

os.environ["SEBASTIAN_TESTY"] = "1"
ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / "dodatki" / "odpowiedz_z_linkiem"
spec = importlib.util.spec_from_file_location("odp_link_test", FOLDER / "__init__.py")
OL = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OL)

ME = "andrzej.kwiatkowski@inpartners.pl"
SUBJ = "Incydent bezpieczeństwa w Conseq – Pana/Pani środki są bezpieczne"


def raw(frm, to, subject, mid, body="Treść", **extra):
    m = email.message.EmailMessage()
    m["From"], m["To"], m["Subject"], m["Message-ID"] = frm, to, subject, mid
    for k, v in extra.items():
        m[k.replace("_", "-")] = v
    m.set_content(body)
    return bytes(m)


class FakeIMAP:
    def __init__(self, sent, inbox):
        self.boxes = {"Sent": sent, "INBOX": inbox}
        self.cur, self.appended, self.readonly = None, [], []

    def list(self):
        return "OK", [b'(\\HasNoChildren) "." "INBOX"', b'(\\HasNoChildren \\Sent) "." "Sent"']

    def select(self, name, readonly=False):
        self.readonly.append(readonly)
        self.cur = name.strip('"')
        return "OK", [b"1"]

    def uid(self, cmd, *args):
        box = self.boxes[self.cur]
        if cmd == "SEARCH":
            if "HEADER" in args:
                mid = args[-1]
                hits = [str(i + 1).encode() for i, r in enumerate(box) if mid.encode() in r]
                return "OK", [b" ".join(hits)]
            return "OK", [b" ".join(str(i + 1).encode() for i in range(len(box)))]
        ids = [int(x) for x in args[0].split(",")]
        return "OK", [(f"{i} (UID {i})".encode(), box[i - 1]) for i in ids]

    def append(self, folder, flags, when, data):
        self.appended.append(folder)
        return "OK", []

    def logout(self):
        pass


class Ctx:
    def __init__(self, folder, **over):
        self._folder = Path(folder)
        self.manifest = json.loads((FOLDER / "dodatek.json").read_text(encoding="utf-8"))
        self.over = over
        self.sent = []

    def folder(self):
        return self._folder

    def settings(self):
        st = dict(self.manifest["ustawienia"])
        st.update(self.over)
        return st

    def set_setting(self, k, v):
        self.over[k] = v
        return v

    def send_text(self, text, purpose="info"):
        self.sent.append(text)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.sent = [raw(ME, "Jan Nowak <jan@example.com>, ola@example.com", SUBJ, "<orig1@inpartners.pl>"),
                     raw(ME, "inny@example.com", "Zupełnie inny temat", "<x@inpartners.pl>")]
        OL.account = lambda ctx: {"id": "partners", "user": ME, "host": "webmail.inpartners.pl"}
        OL.keep_copy = lambda ctx, a, msg: None

    def tearDown(self):
        self.tmp.cleanup()

    def run_once(self, inbox, link="https://youtu.be/abc123", **over):
        ctx = Ctx(self.tmp.name, link=link, **over)
        imap = FakeIMAP(self.sent, inbox)
        out = []
        with contextlib.closing(OL.db(ctx)) as c:
            OL.scan(ctx, c, connect=lambda a: imap)
            done = OL.send_pending(ctx, c, sender=lambda m: out.append(m) or {})
            OL.report(ctx, c)
            rows = {r["email"]: dict(r) for r in c.execute("SELECT * FROM odpowiedzi ORDER BY rowid")}
            rows.update({r["msgid"]: dict(r) for r in c.execute("SELECT * FROM odpowiedzi")})
        return ctx, imap, out, done, rows

    def test_reply_gets_link_once_and_owner_is_told(self):
        inbox = [raw("Jan Nowak <jan@example.com>", ME, "Re: " + SUBJ, "<r1@ex>", body="Poproszę link. Czy to bezpieczne?\n\n> cytat",
                     In_Reply_To="<orig1@inpartners.pl>")]
        ctx, imap, out, done, rows = self.run_once(inbox)
        self.assertEqual(len(out), 1)
        m = out[0]
        self.assertEqual(m["To"], "jan@example.com")
        self.assertIn("https://youtu.be/abc123", m.get_body(("plain",)).get_content())
        self.assertEqual(m["In-Reply-To"], "<r1@ex>")
        self.assertTrue(m["Subject"].startswith("Re: Incydent"))
        self.assertEqual(rows["jan@example.com"]["stan"], "wyslano")
        self.assertTrue(all(imap.readonly), "IMAP tylko do odczytu")
        self.assertTrue(any("wysłałem link" in t for t in ctx.sent))
        self.assertTrue(any("pytanie" in t for t in ctx.sent))
        self.assertNotIn("cytat", rows["jan@example.com"]["tresc"])
        # druga wiadomość od tej samej osoby — bez drugiego linku
        inbox.append(raw("jan@example.com", ME, "Re: " + SUBJ, "<r2@ex>", body="Dziękuję!"))
        _, _, out2, _, rows2 = self.run_once(inbox)
        self.assertEqual(out2, [])
        self.assertEqual(rows2["<r1@ex>"]["stan"], "wyslano")
        self.assertEqual(rows2["<r2@ex>"]["powod"], "link już wysłany wcześniej")

    def test_no_link_waits_and_reminds(self):
        inbox = [raw("ola@example.com", ME, "Odp: " + SUBJ, "<r3@ex>")]
        ctx, _, out, _, rows = self.run_once(inbox, link="")
        self.assertEqual(out, [])
        self.assertEqual(rows["ola@example.com"]["stan"], "czeka")
        self.assertTrue(any("Ustaw go" in t for t in ctx.sent))
        _, _, out2, _, rows2 = self.run_once(inbox)          # link ustawiony później — wysyła czekającym
        self.assertEqual(len(out2), 1)
        self.assertEqual(rows2["ola@example.com"]["stan"], "wyslano")

    def test_skips_auto_replies_strangers_and_other_subjects(self):
        inbox = [raw("jan@example.com", ME, "Automatyczna odpowiedź: " + SUBJ, "<a1@ex>"),
                 raw("obcy@example.com", ME, "Re: " + SUBJ, "<a2@ex>"),
                 raw("ola@example.com", ME, "Inny temat", "<a3@ex>"),
                 raw("noreply@bank.pl", ME, "Re: " + SUBJ, "<a4@ex>")]
        ctx, _, out, _, rows = self.run_once(inbox)
        self.assertEqual(out, [])
        self.assertEqual(rows["jan@example.com"]["powod"], "autoodpowiedź / zwrotka")
        self.assertEqual(rows["obcy@example.com"]["powod"], "nie był adresatem oryginalnego maila")
        self.assertNotIn("ola@example.com", rows)
        self.assertTrue(any("obcy@example.com" in t and "nie wysłałem" in t for t in ctx.sent))

    def test_colleagues_never_get_link(self):
        self.sent.append(raw(ME, "wiktor.krol@inpartners.pl", "Re: " + SUBJ, "<o2@inpartners.pl>"))
        inbox = [raw("wiktor.krol@inpartners.pl", ME, "Re: " + SUBJ, "<k1@ex>", In_Reply_To="<o2@inpartners.pl>")]
        ctx, _, out, _, rows = self.run_once(inbox)
        self.assertEqual(out, [])
        self.assertIn("współpracownik", rows["wiktor.krol@inpartners.pl"]["powod"])

    def test_default_text_has_link_and_apology(self):
        ctx = Ctx(self.tmp.name)
        t = OL.reply_text(ctx.settings())
        self.assertIn("https://youtu.be/dqgYt9RaIf0", t)
        self.assertIn("przepraszam za jakość nagrania", t)

    def test_failed_login_keeps_reply_waiting(self):
        inbox = [raw("ola@example.com", ME, "Re: " + SUBJ, "<r5@ex>")]
        ctx = Ctx(self.tmp.name, link="https://youtu.be/x")
        with contextlib.closing(OL.db(ctx)) as c:
            OL.scan(ctx, c, connect=lambda a: FakeIMAP(self.sent, inbox))

            def boom(m):
                raise OL.NotSent("logowanie")
            OL.send_pending(ctx, c, sender=boom)
            self.assertEqual(c.execute("SELECT stan FROM odpowiedzi").fetchone()[0], "czeka")

    def test_whatsapp_commands(self):
        ctx = Ctx(self.tmp.name, link="")
        self.assertIn("✓ Link ustawiony", OL.on_message(ctx, {"text": "link conseq https://youtu.be/abc"}))
        self.assertEqual(ctx.over["link"], "https://youtu.be/abc")
        self.assertIn("nie wygląda na link", OL.on_message(ctx, {"text": "link conseq youtube"}))
        self.assertIn("Odpowiedzi na maila", OL.on_message(ctx, {"text": "odpowiedzi conseq"}))
        self.assertIsNone(OL.on_message(ctx, {"text": "cześć"}))

    def test_planners_mail_then_bulk_after_reply(self):
        folder = Path(self.tmp.name)
        (folder / "planerzy.json").write_text(json.dumps([{"do": "wiktor.krol@inpartners.pl", "imie": "Wiktor",
            "temat": "Conseq — przekaż proszę info swoim klientom", "tresc": "Hej Wiktor, …",
            "zbiorczy": {"temat": "Incydent", "tresc": "Szanowni Państwo, …", "udw": ["a@x.pl", "b@y.pl"]}}]), encoding="utf-8")
        (folder / "stopka.htm").write_text('<table><tr><td><img src="data:image/png;base64,iVBORw0KGgo="> Andrzej</td></tr></table>',
                                          encoding="utf-8")
        ctx = Ctx(folder)
        out = []
        with contextlib.closing(OL.db(ctx)) as c:
            done = OL.send_planners(ctx, c, sender=lambda m: out.append(m) or {})
            OL.report_planners(ctx, c, done)
            self.assertEqual(len(out), 1)
            first = out[0]
            self.assertEqual(first["To"], "wiktor.krol@inpartners.pl")
            html = first.get_body(("html",)).get_content()
            self.assertIn("cid:stopka1", html)
            self.assertNotIn("data:image", html)
            self.assertTrue(any("Wysłałem planerom" in t for t in ctx.sent))
            self.assertEqual(OL.send_planners(ctx, c, sender=lambda m: out.append(m) or {}), [])   # drugi raz nic
            reply = raw("Wiktor Król <wiktor.krol@inpartners.pl>", ME, "Re: Conseq — przekaż proszę info swoim klientom", "<w1@ex>",
                        body="Tak, poproszę", In_Reply_To=first["Message-ID"])
            OL.scan(ctx, c, connect=lambda a: FakeIMAP(self.sent, [reply]))
            self.assertEqual(c.execute("SELECT COUNT(*) FROM odpowiedzi").fetchone()[0], 0, "planer nie trafia do odpowiedzi klientów")
            done = OL.send_planners(ctx, c, sender=lambda m: out.append(m) or {})
            OL.report_planners(ctx, c, done)
            self.assertEqual(len(out), 2)
            bulk = out[1].get_body(("plain",)).get_content()
            self.assertIn("a@x.pl; b@y.pl", bulk)
            self.assertIn("UDW", bulk)
            self.assertNotIn("youtu", bulk)
            self.assertEqual(out[1]["In-Reply-To"], "<w1@ex>")
            self.assertTrue(any("odpisał(a) — wysłałem gotowego maila zbiorczego" in t for t in ctx.sent))
            OL.scan(ctx, c, connect=lambda a: FakeIMAP(self.sent, [reply]))
            self.assertEqual(OL.send_planners(ctx, c, sender=lambda m: out.append(m) or {}), [])

    def test_clients_need_test_and_approval_then_replies_get_link(self):
        folder = Path(self.tmp.name)
        K = [{"email": "ola@x.pl", "forma": "Pani", "temat": "Incydent bezpieczeństwa w Conseq – Pani środki są bezpieczne", "tresc": "Szanowna Pani, …"},
             {"email": "jan@y.pl", "forma": "Pana", "temat": "Incydent bezpieczeństwa w Conseq – Pana środki są bezpieczne", "tresc": "Szanowny Panie, …"}]
        (folder / "klienci.json").write_text(json.dumps(K), encoding="utf-8")
        ctx = Ctx(folder)
        out = []
        snd = lambda m: out.append(m) or {}
        with contextlib.closing(OL.db(ctx)) as c:
            self.assertEqual(OL.send_clients(ctx, c, sender=snd, pause=0), (0, 0), "bez zatwierdzenia nic nie wychodzi")
            picks, me = OL.send_test(ctx, c, sender=snd)
            self.assertEqual([m["To"] for m in out], [ME, ME])
            self.assertTrue(all(m["Subject"].startswith("[TEST] ") for m in out))
            self.assertIn("ustawienia", "ustawienia")
            self.assertIn("zatwierdz", OL.on_message(ctx, {"text": "wysyłaj conseq"}).lower())
            ok, bad = OL.send_clients(ctx, c, sender=snd, pause=0)
            self.assertEqual((ok, bad), (2, 0))
            self.assertEqual(sorted(m["To"] for m in out[2:]), ["jan@y.pl", "ola@x.pl"])
            self.assertEqual(OL.send_clients(ctx, c, sender=snd, pause=0), (0, 0), "drugi raz nic")
            jan_id = next(m["Message-ID"] for m in out[2:] if m["To"] == "jan@y.pl")
            reply = raw("jan@y.pl", ME, "Re: Incydent bezpieczeństwa w Conseq – Pana środki są bezpieczne", "<j1@ex>", In_Reply_To=jan_id)
            OL.scan(ctx, c, connect=lambda a: FakeIMAP([], [reply]))
            OL.send_pending(ctx, c, sender=snd)
            self.assertEqual(out[-1]["To"], "jan@y.pl")
            self.assertIn("youtu.be", out[-1].get_body(("plain",)).get_content())

    def test_tick_w_testach_nic_nie_robi(self):
        """2.45.19 — na Macu testy innych dodatków odpalały tik tego dodatku: czytał prawdziwą skrzynkę i pisał na WhatsApp."""
        class Boom:
            def settings(self):
                raise AssertionError("tik nie powinien niczego czytać w testach")
        self.assertFalse(OL.START_WORKER)
        self.assertIsNone(OL.tick(Boom()))

    def test_manifest_valid(self):
        import dodatki_host as DH
        m = json.loads((FOLDER / "dodatek.json").read_text(encoding="utf-8"))
        self.assertEqual(DH.validate(m, FOLDER), [])


if __name__ == "__main__":
    unittest.main()
