"""Odpowiedź z linkiem (Sebastian 2.45.17).

Pilnuje odpowiedzi na jeden wybrany mail wysłany ze skrzynki (ustawienie `temat_zawiera`, np. „Incydent bezpieczeństwa
w Conseq”). Gdy ktoś odpisze, Sebastian od razu wysyła mu ustaloną treść z linkiem (`tresc`, `{link}`) i daje znać
właścicielowi na WhatsAppie, co ta osoba napisała.

Zasady bezpieczeństwa:
  • IMAP tylko do odczytu (select readonly, BODY.PEEK) — nic nie zmienia w skrzynce; kopia wysłanej odpowiedzi trafia
    do „Wysłanych” przez APPEND (jak przy zwykłej wysyłce z panelu), żeby Kampanie widziały, że odpisałeś.
  • Najwyżej JEDNA automatyczna odpowiedź na osobę (adres e-mail), niezależnie od liczby jej maili.
  • Tylko osobom, które dostały oryginalny mail (folder „Wysłane”) — `tylko_adresaci`.
  • Bez autoodpowiedzi („poza biurem”), zwrotek i adresów typu noreply.
  • Bez linku nic nie wychodzi: odpowiedzi czekają, a Sebastian raz dziennie przypomina, żeby ustawić link.
  • Wiersz jest „zajmowany” przed wysyłką; błąd w trakcie wysyłki = stan „niepewne”, bez ponawiania (żeby nie wysłać dwa razy).
"""
import contextlib, datetime as dt, email, email.policy, email.utils, imaplib, re, smtplib, sqlite3, ssl, threading, time, unicodedata
from email.header import decode_header, make_header
from email.message import EmailMessage

MARK = "X-Sebastian-Odpowiedz-Link"
AUTO_SUBJ = re.compile(r"automatic reply|auto(matyczna)?[ -]?(odpowied|reply)|out of (the )?office|poza biurem|urlop|nieobecno|"
                       r"autoreply|vacation|undeliver|niedostarcz|delivery status|returned mail|zwrot", re.I)
NO_REPLY = re.compile(r"^(no-?reply|noreply|do-?not-?reply|mailer-daemon|postmaster|bounce)", re.I)
URL = re.compile(r"^https?://\S+$")
_W = {"thread": None}


# ================================================================ drobne

def plain(s):
    s = unicodedata.normalize("NFKD", str(s or "")).lower()
    return re.sub(r"\s+", " ", "".join(ch for ch in s if not unicodedata.combining(ch))).strip()


def dec(v):
    with contextlib.suppress(Exception):
        return str(make_header(decode_header(v or "")))
    return str(v or "")


def addr(v):
    return (email.utils.parseaddr(dec(v))[1] or "").strip().lower()


def name_of(v):
    return (email.utils.parseaddr(dec(v))[0] or "").strip()


def stamp(ts=None):
    return dt.datetime.fromtimestamp(ts or time.time()).strftime("%Y-%m-%d %H:%M")


def msgids(v):
    return set(re.findall(r"<[^>]+>", v or ""))


def imap_date(day):
    d = dt.date.fromisoformat(day)
    return f"{d.day}-{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][d.month - 1]}-{d.year}"


def strip_quote(text):
    """Sama odpowiedź, bez cytatu oryginału."""
    out = []
    for line in (text or "").splitlines():
        if line.startswith(">") or re.match(r"^\s*(-----|W dniu .* pisze|On .* wrote|Od:|From:)", line):
            break
        out.append(line)
    return "\n".join(out).strip()


# ================================================================ baza

def db(ctx):
    c = sqlite3.connect(ctx.folder() / "odpowiedzi.sqlite3", timeout=30)
    c.row_factory = sqlite3.Row
    migrate(c)
    return c


def migrate(c):
    c.executescript("""
    CREATE TABLE IF NOT EXISTS adresaci(email TEXT PRIMARY KEY, msgid TEXT, kiedy TEXT);
    CREATE TABLE IF NOT EXISTS odpowiedzi(
        msgid TEXT PRIMARY KEY, email TEXT, nazwa TEXT, temat TEXT, kiedy TEXT, tresc TEXT,
        stan TEXT, powod TEXT DEFAULT '', wyslano TEXT DEFAULT '', zgloszono INTEGER DEFAULT 0, references_ TEXT DEFAULT '');
    CREATE INDEX IF NOT EXISTS ix_odp_email ON odpowiedzi(email);
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    """)
    c.commit()


def meta_get(c, k, default=""):
    r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r["v"] if r else default


def meta_set(c, k, v):
    c.execute("INSERT OR REPLACE INTO meta(k,v) VALUES(?,?)", (k, str(v)))


# ================================================================ dopasowanie

def matches_subject(subject, needle):
    return bool(needle) and plain(needle) in plain(subject)


def is_auto(head):
    subj = dec(head.get("Subject", ""))
    return bool((head.get("Auto-Submitted", "no") or "no").lower() not in ("", "no") or head.get("X-Autoreply")
                or head.get("X-Autorespond") or (head.get("Precedence", "") or "").lower() in ("bulk", "auto_reply", "junk")
                or AUTO_SUBJ.search(subj) or NO_REPLY.match(addr(head.get("From", ""))))


def classify(head, st, me, recipients, sent_ids):
    """→ (czy to odpowiedź na nasz mail, powód pominięcia albo '')."""
    if head.get(MARK):
        return False, ""
    frm = addr(head.get("From", ""))
    refs = msgids(head.get("In-Reply-To", "")) | msgids(head.get("References", ""))
    ours = matches_subject(dec(head.get("Subject", "")), st.get("temat_zawiera", "")) or bool(refs & sent_ids)
    if not ours or not frm or frm == me:
        return False, ""
    if is_auto(head):
        return True, "autoodpowiedź / zwrotka"
    skip = [d.strip().lower().lstrip("@") for d in str(st.get("pomin_domeny", "")).replace(";", ",").split(",") if d.strip()]
    if any(frm.endswith("@" + d) for d in skip):
        return True, "współpracownik (domena z pomin_domeny) — link tylko dla klientów"
    if st.get("tylko_adresaci", True) and frm not in recipients:
        return True, "nie był adresatem oryginalnego maila"
    return True, ""


def body_text(msg, limit=4000):
    with contextlib.suppress(Exception):
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is not None:
            text = part.get_content()
            if part.get_content_type() == "text/html":
                text = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", "", text))
            return re.sub(r"[ \t]+", " ", text)[:limit]
    return ""


def reply_text(st):
    return (st.get("tresc") or "").replace("{link}", (st.get("link") or "").strip())


def build_reply(st, me, row):
    subj = row["temat"] or st.get("temat_zawiera", "")
    msg = EmailMessage(policy=email.policy.SMTP)
    msg["From"] = email.utils.formataddr((st.get("nadawca_nazwa") or "", me))
    msg["To"] = row["email"]
    msg["Subject"] = subj if re.match(r"(?i)^\s*(re|odp)\s*:", subj) else "Re: " + subj
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=me.split("@")[-1])
    msg["In-Reply-To"] = row["msgid"]
    msg["References"] = ((row["references_"] or "") + " " + row["msgid"]).strip()
    msg[MARK] = "1"
    text = reply_text(st)
    msg.set_content(text)
    try:
        import mail_szablon as MS
        inner = MS.text_to_html(text)
    except Exception:
        inner = "".join(f"<p>{p}</p>" for p in text.split("\n\n"))
    msg.add_alternative('<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.5;color:#2c2c2e">'
                        + inner + "</div>", subtype="html")
    return msg


# ================================================================ skrzynka

def _sb():
    import sebastian as SB
    return SB


def account(ctx):
    acc = ctx.settings().get("skrzynka", "partners")
    return next(a for a in _sb().config()["accounts"] if a["id"] == acc)


def sent_folder(m, a):
    if a.get("sent_folder"):
        return a["sent_folder"]
    typ, data = m.list()
    names = []
    for raw in data or []:
        line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        mt = re.match(r'\((?P<flags>[^)]*)\)\s+"?(?P<sep>[^"\s]*)"?\s+(?P<name>.+)$', line)
        if mt:
            names.append((mt.group("flags"), mt.group("name").strip().strip('"')))
    return next((n for f, n in names if "\\Sent" in f), "") or \
        next((n for f, n in names if re.search(r"sent|wys(&aui-|l)ane|elementy wys", n, re.I)), "")


def _q(name):
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def headers_since(m, folder, day, fields, full=False):
    typ, _ = m.select(_q(folder), readonly=True)
    if typ != "OK":
        return []
    typ, data = m.uid("SEARCH", None, "SINCE", imap_date(day))
    uids = (data[0] or b"").split() if typ == "OK" and data else []
    out = []
    what = "(BODY.PEEK[])" if full else f"(BODY.PEEK[HEADER.FIELDS ({' '.join(fields)})])"
    for i in range(0, len(uids), 200):
        typ, rows = m.uid("FETCH", b",".join(uids[i:i + 200]).decode(), what)
        for r in rows or []:
            if isinstance(r, tuple) and len(r) > 1:
                out.append(email.message_from_bytes(r[1], policy=email.policy.default))
    return out


def scan(ctx, c, connect=None):
    """Czyta Wysłane (adresaci oryginału) i Odebrane (odpowiedzi). Zwraca liczbę nowych odpowiedzi."""
    st, a = ctx.settings(), account(ctx)
    me = (a.get("user") or "").lower()
    m = (connect or _sb().connect)(a)
    new = 0
    try:
        sent = sent_folder(m, a)
        if sent:
            for h in headers_since(m, sent, st["od_dnia"], ["SUBJECT", "TO", "CC", "BCC", "MESSAGE-ID", MARK.upper()]):
                if h.get(MARK) or not matches_subject(dec(h.get("Subject", "")), st.get("temat_zawiera", "")):
                    continue
                for _, e in email.utils.getaddresses([v for v in (dec(h.get(k, "")) for k in ("To", "Cc", "Bcc")) if v.strip()]):
                    if e:
                        c.execute("INSERT OR IGNORE INTO adresaci(email,msgid,kiedy) VALUES(?,?,?)",
                                  (e.strip().lower(), (h.get("Message-ID") or "").strip(), stamp()))
        meta_set(c, "wyslane_folder", sent or "(nie znaleziono)")
        recipients = {r["email"] for r in c.execute("SELECT email FROM adresaci")}
        sent_ids = {r["msgid"] for r in c.execute("SELECT msgid FROM adresaci") if r["msgid"]}
        known = {r["msgid"] for r in c.execute("SELECT msgid FROM odpowiedzi")}
        heads = headers_since(m, "INBOX", st["od_dnia"], ["FROM", "SUBJECT", "MESSAGE-ID", "IN-REPLY-TO", "REFERENCES", "DATE",
                                                          "AUTO-SUBMITTED", "X-AUTOREPLY", "X-AUTORESPOND", "PRECEDENCE", MARK.upper()])
        for h in heads:
            mid = (h.get("Message-ID") or "").strip()
            if not mid or mid in known:
                continue
            ours, why = classify(h, st, me, recipients, sent_ids)
            if not ours:
                continue
            text = ""
            with contextlib.suppress(Exception):
                typ, _ = m.select("INBOX", readonly=True)
                typ, data = m.uid("SEARCH", None, "HEADER", "Message-ID", mid)
                uid = (data[0] or b"").split()[-1:] if typ == "OK" else []
                if uid:
                    typ, rows = m.uid("FETCH", uid[0].decode(), "(BODY.PEEK[])")
                    raw = next((r[1] for r in rows if isinstance(r, tuple)), b"")
                    text = strip_quote(body_text(email.message_from_bytes(raw, policy=email.policy.default)))
            frm = addr(h.get("From", ""))
            state = "pominieto" if why else "czeka"
            if not why and c.execute("SELECT 1 FROM odpowiedzi WHERE email=? AND stan IN ('wyslano','wysylanie','niepewne')",
                                     (frm,)).fetchone():
                state, why = "pominieto", "link już wysłany wcześniej"
            c.execute("INSERT OR IGNORE INTO odpowiedzi(msgid,email,nazwa,temat,kiedy,tresc,stan,powod,references_) VALUES(?,?,?,?,?,?,?,?,?)",
                      (mid, frm, name_of(h.get("From", "")), dec(h.get("Subject", ""))[:300], stamp(), text[:4000], state, why,
                       (h.get("References") or "").strip()[:2000]))
            new += 1
        meta_set(c, "ostatnio", stamp())
        meta_set(c, "blad", "")
        c.commit()
    finally:
        with contextlib.suppress(Exception):
            m.logout()
    return new


class NotSent(RuntimeError):
    """Nic nie wyszło (logowanie, połączenie) — odpowiedź wraca do kolejki."""


def smtp_send(ctx, a, msg):
    st = ctx.settings()
    try:
        secret = _sb().keyring_module().get_password("SebastianMail", a["id"])
    except Exception as e:
        raise NotSent(f"Pęk kluczy: {type(e).__name__}") from e
    if not secret:
        raise NotSent("Brak hasła do skrzynki w Pęku kluczy.")
    host = st.get("smtp_host") or a.get("host")
    try:
        s = smtplib.SMTP(host, int(st.get("smtp_port") or 587), timeout=45)
        s.ehlo(); s.starttls(context=ssl.create_default_context()); s.ehlo()
        s.login(a["user"], secret)
    except Exception as e:
        raise NotSent(f"Brak połączenia lub logowania SMTP ({type(e).__name__}).") from e
    try:
        return s.send_message(msg)
    finally:
        with contextlib.suppress(Exception):
            s.quit()


def keep_copy(ctx, a, msg):
    if not ctx.settings().get("kopia_w_wyslanych", True):
        return
    m = _sb().connect(a)
    try:
        folder = sent_folder(m, a)
        if folder:
            m.append(_q(folder), "(\\Seen)", imaplib.Time2Internaldate(time.time()), bytes(msg))
    finally:
        with contextlib.suppress(Exception):
            m.logout()


def send_pending(ctx, c, sender=None, limit=10):
    """Wysyła link czekającym. Zwraca listę (wiersz, stan)."""
    st = ctx.settings()
    if not URL.match((st.get("link") or "").strip()):
        return []
    a = account(ctx)
    me = (a.get("user") or "").lower()
    done = []
    for row in c.execute("SELECT * FROM odpowiedzi WHERE stan='czeka' ORDER BY kiedy LIMIT ?", (limit,)).fetchall():
        if c.execute("SELECT 1 FROM odpowiedzi WHERE email=? AND stan IN ('wyslano','wysylanie','niepewne')", (row["email"],)).fetchone():
            c.execute("UPDATE odpowiedzi SET stan='pominieto', powod='link już wysłany wcześniej' WHERE msgid=?", (row["msgid"],))
            c.commit()
            continue
        claimed = c.execute("UPDATE odpowiedzi SET stan='wysylanie' WHERE msgid=? AND stan='czeka'", (row["msgid"],)).rowcount
        c.commit()
        if not claimed:
            continue
        msg = build_reply(st, me, row)
        try:
            refused = (sender or (lambda m: smtp_send(ctx, a, m)))(msg)
            state, why = ("blad", "serwer odrzucił adres") if refused else ("wyslano", "")
        except NotSent as e:
            c.execute("UPDATE odpowiedzi SET stan='czeka' WHERE msgid=?", (row["msgid"],))
            meta_set(c, "blad", f"{stamp()}: {e}")
            c.commit()
            break
        except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused) as e:
            state, why = "blad", f"serwer odrzucił ({type(e).__name__})"
        except Exception as e:
            state, why = "niepewne", f"{type(e).__name__} — sprawdź w webmailu, czy wyszło"
        c.execute("UPDATE odpowiedzi SET stan=?, powod=?, wyslano=? WHERE msgid=?",
                  (state, why, stamp() if state == "wyslano" else "", row["msgid"]))
        c.commit()
        if state == "wyslano" and sender is None:
            with contextlib.suppress(Exception):
                keep_copy(ctx, a, msg)
        done.append((dict(row), state))
    return done


# ================================================================ powiadomienia

def who(row):
    return f"{row['nazwa']} ({row['email']})" if row.get("nazwa") else row["email"]


def notice(row, state):
    frag = re.sub(r"\s+", " ", row.get("tresc") or "").strip()
    frag = (frag[:350] + "…") if len(frag) > 350 else frag
    head = {"wyslano": "📩 {w} odpisał(a) na maila o Conseq — wysłałem link do nagrania.",
            "blad": "⚠️ {w} odpisał(a) na maila o Conseq, ale wysyłka linku się nie udała ({p}). Wyślij ręcznie.",
            "niepewne": "⚠️ {w} odpisał(a) na maila o Conseq — nie wiem, czy link wyszedł ({p}). Sprawdź w webmailu, nie ponawiam.",
            "pominieto": "📬 {w} odpisał(a) na maila o Conseq — linku nie wysłałem ({p})."}[state]
    out = head.format(w=who(row), p=row.get("powod") or "")
    if frag:
        out += f"\nNapisał(a): „{frag}”"
    if "?" in frag:
        out += "\n❓ Jest pytanie — warto odpisać osobiście."
    return out


def report(ctx, c):
    for row in c.execute("SELECT * FROM odpowiedzi WHERE zgloszono=0 AND stan IN ('wyslano','blad','niepewne','pominieto')").fetchall():
        row = dict(row)
        if row["stan"] == "pominieto" and row["powod"] in ("autoodpowiedź / zwrotka",):
            c.execute("UPDATE odpowiedzi SET zgloszono=1 WHERE msgid=?", (row["msgid"],))
            continue
        ctx.send_text(notice(row, row["stan"]), "odpowiedz")
        c.execute("UPDATE odpowiedzi SET zgloszono=1 WHERE msgid=?", (row["msgid"],))
    waiting = c.execute("SELECT COUNT(*) FROM odpowiedzi WHERE stan='czeka'").fetchone()[0]
    today = time.strftime("%Y-%m-%d")
    if waiting and not URL.match((ctx.settings().get("link") or "").strip()) and meta_get(c, "przypomnienie") != today:
        meta_set(c, "przypomnienie", today)
        ctx.send_text(f"🔗 {waiting} os. odpisało na maila o Conseq i czeka na link do nagrania. Ustaw go: *link conseq https://youtu.be/…*",
                      "link")
    c.commit()


# ================================================================ pętla

def active_now(st, today=None):
    today = today or dt.date.today().isoformat()
    return st.get("od_dnia", "") <= today <= (st.get("aktywny_do") or "9999-12-31")


def work(ctx):
    st = ctx.settings()
    with contextlib.closing(db(ctx)) as c:
        try:
            scan(ctx, c)
        except Exception as e:
            meta_set(c, "blad", f"{stamp()}: {type(e).__name__}: {str(e)[:200]}")
            c.commit()
        send_pending(ctx, c)
        report(ctx, c)


def _loop(ctx):
    with contextlib.suppress(Exception):
        work(ctx)


def tick(ctx):
    st = ctx.settings()
    if not active_now(st):
        return
    with contextlib.closing(db(ctx)) as c:
        last = float(meta_get(c, "t_tik", "0") or 0)
        if time.time() - last < 60 * max(1, int(st.get("co_minut", 3))):
            return
        meta_set(c, "t_tik", time.time())
        c.commit()
    t = _W["thread"]
    if not (t and t.is_alive()):
        _W["thread"] = threading.Thread(target=_loop, args=(ctx,), daemon=True, name="odpowiedz_z_linkiem")
        _W["thread"].start()


def set_link(ctx, url):
    url = (url or "").strip()
    if not URL.match(url):
        return "To nie wygląda na link. Wyślij np.: link conseq https://youtu.be/abc123"
    ctx.set_setting("link", url)
    with contextlib.closing(db(ctx)) as c:
        n = c.execute("SELECT COUNT(*) FROM odpowiedzi WHERE stan='czeka'").fetchone()[0]
        meta_set(c, "t_tik", 0)
        c.commit()
    return f"✓ Link ustawiony: {url}" + (f"\nWysyłam go teraz {n} os., które już odpisały." if n else
                                        "\nWyślę go każdemu, kto odpisze na maila o Conseq.")


def summary(c, limit=15):
    rows = c.execute("SELECT * FROM odpowiedzi ORDER BY kiedy DESC LIMIT ?", (limit,)).fetchall()
    counts = dict(c.execute("SELECT stan, COUNT(*) FROM odpowiedzi GROUP BY stan").fetchall())
    lines = [f"Odpowiedzi na maila: {sum(counts.values())} · link wysłany: {counts.get('wyslano', 0)} · czeka: {counts.get('czeka', 0)}"
             f" · pominięte: {counts.get('pominieto', 0)} · do sprawdzenia: {counts.get('blad', 0) + counts.get('niepewne', 0)}"]
    for r in rows:
        lines.append(f"• {r['kiedy']} {who(dict(r))} — {r['stan']}" + (f" ({r['powod']})" if r["powod"] else ""))
    return "\n".join(lines)


def on_message(ctx, msg):
    text = (msg.get("text") or "").strip()
    m = re.match(r"(?i)^link\s+conseq\s+(\S+)\s*$", text)
    if m:
        return set_link(ctx, m.group(1))
    if re.match(r"(?i)^odpowiedzi\s+conseq\s*$", text):
        with contextlib.closing(db(ctx)) as c:
            return summary(c)
    return None


# ================================================================ Terminal

def cmd_status(ctx, args):
    st = ctx.settings()
    with contextlib.closing(db(ctx)) as c:
        print(f"Temat: „{st['temat_zawiera']}” · od {st['od_dnia']} do {st['aktywny_do']} · skrzynka {st['skrzynka']}")
        print(f"Link: {st.get('link') or '(nie ustawiony — nic nie wysyłam)'}")
        print(f"Adresatów oryginału: {c.execute('SELECT COUNT(*) FROM adresaci').fetchone()[0]} · folder Wysłane: {meta_get(c, 'wyslane_folder', '?')}")
        print(f"Ostatnie sprawdzenie: {meta_get(c, 'ostatnio', 'jeszcze nie')}" + (f" · BŁĄD: {meta_get(c, 'blad')}" if meta_get(c, "blad") else ""))
        print(summary(c, 50))
    return 0


def cmd_link(ctx, args):
    print(set_link(ctx, args[0] if args else ""))
    return 0


def cmd_proba(ctx, args):
    st = ctx.settings()
    with contextlib.closing(db(ctx)) as c:
        n = scan(ctx, c)
        print(f"Nowych odpowiedzi: {n}. Adresatów oryginału: {c.execute('SELECT COUNT(*) FROM adresaci').fetchone()[0]}.")
        for r in c.execute("SELECT * FROM odpowiedzi WHERE stan='czeka'"):
            print(f"→ wysłałbym do {who(dict(r))}")
        print("\n--- treść ---\n" + (reply_text(st) if st.get("link") else "(brak linku — ustaw: link https://…)"))
    return 0


def cmd_skanuj(ctx, args):
    work(ctx)
    with contextlib.closing(db(ctx)) as c:
        print(summary(c))
    return 0


def cmd_ustaw(ctx, args):
    if len(args) < 2:
        print("Użycie: ustaw NAZWA WARTOŚĆ. Ustawienia: " + ", ".join(ctx.settings()))
        return 1
    print(f"{args[0]} = {ctx.set_setting(args[0], ' '.join(args[1:]))}")
    return 0


COMMANDS = {"status": cmd_status, "link": cmd_link, "proba": cmd_proba, "skanuj": cmd_skanuj, "ustaw": cmd_ustaw}
