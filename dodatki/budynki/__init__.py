"""Budynki (Sebastian 2.57.0) — zapytania do podwykonawców i pisma do spółdzielni, zarządców i wspólnot.

Zasady:
  • Maile idą do podwykonawców (pytamy o usługę, którą chcemy kupić) i do tych, którzy sami ogłosili, że szukają wykonawcy.
  • Do pozostałych spółdzielni, zarządców i wspólnot powstają pisma do druku. Oferta wysłana mailem bez wcześniejszej zgody narusza
    art. 398 Prawa komunikacji elektronicznej, także między firmami. Kto po piśmie sam napisze maila, temu można odpisać.
  • Listy adresatów i adres nadawcy są tylko na Macu (data/dodatki/budynki), nie w repozytorium.
  • Nic nie wychodzi bez podpisu (dane) i bez wpisania TAK (wyslij). Jeden mail na firmę, nigdy drugi raz.
  • Skrzynka odbiorcza tylko do odczytu; kopia wysłanego maila trafia do Wysłanych. Na nic nie odpisuję samodzielnie.
"""
import contextlib, datetime as dt, email, email.policy, imaplib, re, smtplib, sqlite3, ssl, subprocess, sys, threading, time
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid, parseaddr
from pathlib import Path

from . import dane as D

KONTO = "murena"                                              # konto Murena, które Sebastian już obsługuje
MAIL = (__import__("prywatne").get("budynki_email") or "twoj.adres@e.email").lower()   # 2.58: adres z data/prywatne.json
MARK = "X-Sebastian-Budynki"
TEMAT_ODP = "obsługa budynku"
BRAK = "Brak listy adresatów (data/dodatki/budynki/dane.json)."
_BG = {"t": None}


# ---------------------------------------------------------------- baza i skrzynka
def db(ctx):
    D.wczytaj(ctx.folder())
    c = ctx.db()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS maile(email TEXT PRIMARY KEY, nazwa TEXT, stan TEXT DEFAULT 'czeka', msgid TEXT DEFAULT '',
        wyslano TEXT DEFAULT '', powod TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS odpowiedzi(msgid TEXT PRIMARY KEY, email TEXT, temat TEXT, tresc TEXT, kiedy TEXT, zgloszono INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);""")
    for n, e, *_ in D.wszyscy():
        c.execute("INSERT OR IGNORE INTO maile(email,nazwa) VALUES(?,?)", (e, n))
    c.commit()
    return c


def mget(c, k, d=""):
    r = c.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r["v"] if r else d


def mset(c, k, v):
    c.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))
    c.commit()


def _sb():
    import sebastian
    return sebastian


def account():
    a = next((x for x in _sb().config()["accounts"] if x["id"] == KONTO), None)
    if not a or (a.get("user") or "").lower() != MAIL:
        raise NotSent(f"W ustawieniach Sebastiana nie ma skrzynki {MAIL}.")
    return a


def password():
    """Hasło, które Sebastian ma już w Pęku kluczy (SebastianMail/murena)."""
    try:
        return _sb().keyring_module().get_password("SebastianMail", KONTO) or ""
    except Exception:
        return ""


# ---------------------------------------------------------------- treść
def signed(ctx):
    st = ctx.settings()
    return bool(st["imie_nazwisko"].strip() and st["telefon"].strip() and st["adres"].strip())


def mail_text(ctx, row):
    st = ctx.settings()
    if row[2] == "ogl":
        return (f"Dzień dobry,\n\n{row[4]}\n\nDziękuję za odpowiedź. Można też do mnie zadzwonić.\n\n"
                f"Z poważaniem\n{st['imie_nazwisko']}\ntel. {st['telefon']}\n{st['adres']}")
    _, _, kind, intro = row
    what, qs = D.ZAKRES[kind]
    return (f"Dzień dobry,\n\n{intro[0].upper() + intro[1:]}\n\n"
            f"Przygotowuję w Krakowie stałą obsługę budynków mieszkalnych i szukam firmy do {what} w roli podwykonawcy. "
            "Jestem na etapie zbierania stawek, więc nie mam jeszcze ustalonego terminu startu.\n\n"
            "Proszę o krótką odpowiedź na kilka pytań:\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(qs, 1)) +
            "\n\nWystarczą kwoty orientacyjne. Jeśli wygodniej porozmawiać, proszę dzwonić.\n\n"
            f"Pozdrawiam serdecznie\n{st['imie_nazwisko']}\ntel. {st['telefon']}\n{st['adres']}\n\n"
            "Adres e-mail pochodzi z Państwa strony internetowej. Jeśli temat Państwa nie interesuje, wystarczy krótkie „nie” "
            "i nie będę więcej pisać.")


def subject(row):
    if row[2] == "ogl":
        return row[3]
    return {"klatki": "Zapytanie o podwykonawstwo: sprzątanie klatek, Kraków", "teren": "Zapytanie o podwykonawstwo: zieleń i odśnieżanie, Kraków",
            "ogrod": "Zapytanie o podwykonawstwo: zieleń przy budynkach, Kraków", "garaze": "Zapytanie o podwykonawstwo: mycie garaży, Kraków"}[row[2]]


def build(ctx, row, to=None, test=False):
    msg = EmailMessage(policy=email.policy.SMTP)
    msg["From"] = formataddr((ctx.settings()["imie_nazwisko"], MAIL))
    msg["To"] = to or row[1]
    msg["Subject"] = ("[TEST] " if test else "") + subject(row)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="e.email")
    msg[MARK] = "1"
    msg.set_content(mail_text(ctx, row))
    return msg


class NotSent(RuntimeError):
    """Na pewno nie wyszło — można ponowić."""


def smtp_send(ctx, msg):
    acc, pwd = account(), password()
    if not pwd:
        raise NotSent(f"Brak hasła do {MAIL} w Pęku kluczy. Zapisz je: python sebastian.py password {KONTO}")
    try:
        s = smtplib.SMTP("mail.ecloud.global", 587, timeout=60)
        s.starttls(context=ssl.create_default_context())
        s.login(acc["user"], pwd)
    except Exception as e:
        raise NotSent(f"Murena: brak połączenia albo logowania ({type(e).__name__}). Hasło zmienisz: python sebastian.py password {KONTO}") from e
    try:
        s.send_message(msg)
    finally:
        with contextlib.suppress(Exception):
            s.quit()
    with contextlib.suppress(Exception):                      # mail już wyszedł; brak kopii nie jest błędem wysyłki
        keep_copy(acc, msg)


def keep_copy(acc, msg, connect=None):
    """Kopia w Wysłanych (Murena nie odkłada jej sama)."""
    m = (connect or _sb().connect)(acc)
    try:
        folder = acc.get("sent_folder") or ""
        if not folder:
            for raw in m.list()[1] or []:
                line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
                hit = re.match(r'\(([^)]*)\)\s+(?:"[^"]*"|NIL)\s+(.+)$', line)
                if hit and "\\Sent" in hit.group(1):
                    folder = hit.group(2).strip().strip('"')
        if folder:
            m.append(f'"{folder}"', "(\\Seen)", imaplib.Time2Internaldate(time.time()), bytes(msg))
    finally:
        with contextlib.suppress(Exception):
            m.logout()


# ---------------------------------------------------------------- wysyłka i odpowiedzi (w tle)
def waiting(c):
    """Czekające, w kolejności z listy (najpierw odpowiedzi na ogłoszenia)."""
    rows = {r["email"]: r for r in c.execute("SELECT * FROM maile WHERE stan='czeka'")}
    return [rows[x[1]] for x in D.wszyscy() if x[1] in rows]


def send_next(ctx, c, now, sender=None):
    st = ctx.settings()
    if mget(c, "zatwierdzone") != "1" or mget(c, "test") != MAIL or not signed(ctx):
        return None
    if now.weekday() > 4 or not int(st["od_godziny"]) <= now.hour < int(st["do_godziny"]):
        return None
    if now.timestamp() - float(mget(c, "ostatni", "0")) < int(st["co_minut"]) * 60:
        return None
    r = next(iter(waiting(c)), None)
    if not r:
        mset(c, "zatwierdzone", "0")
        return None
    mset(c, "ostatni", now.timestamp())
    return send_one(ctx, c, r, now, sender)


def send_one(ctx, c, r, now, sender=None):
    if not c.execute("UPDATE maile SET stan='wysylanie' WHERE email=? AND stan='czeka'", (r["email"],)).rowcount:
        return None
    c.commit()
    row = next(x for x in D.wszyscy() if x[1] == r["email"])
    msg = build(ctx, row)
    state, why = "wyslano", ""
    try:
        (sender or (lambda m: smtp_send(ctx, m)))(msg)
    except NotSent as e:
        state, why = "czeka", str(e)
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused) as e:
        state, why = "blad", f"adres odrzucony ({type(e).__name__})"
    except Exception as e:
        state, why = "niepewne", f"{type(e).__name__}: sprawdź w Wysłanych"
    c.execute("UPDATE maile SET stan=?, powod=?, msgid=?, wyslano=? WHERE email=?",
              (state, why, msg["Message-ID"], now.strftime("%Y-%m-%d %H:%M") if state == "wyslano" else "", r["email"]))
    c.commit()
    mset(c, "blad", why if state == "czeka" else "")
    return r["nazwa"], state


def dec(v):
    with contextlib.suppress(Exception):
        return str(make_header(decode_header(v or "")))
    return str(v or "")


def body(msg):
    with contextlib.suppress(Exception):
        p = msg.get_body(preferencelist=("plain", "html"))
        t = p.get_content()
        if p.get_content_type() == "text/html":
            t = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", "", t))
        t = re.split(r"\n\s*(?:W dniu .{5,120}|On .{5,120}wrote:|-{3,}|Od: )", t)[0]
        return re.sub(r"\s+", " ", "\n".join(l for l in t.splitlines() if not l.startswith(">"))).strip()[:1500]
    return ""


def ours(head, sent, ids):
    """Odpowiedź podwykonawcy (adres albo wątek) lub mail po naszym piśmie (temat)."""
    if head.get(MARK):
        return False
    frm = parseaddr(dec(head.get("From")))[1].lower()
    refs = set(re.findall(r"<[^>]+>", f"{head.get('In-Reply-To') or ''} {head.get('References') or ''}"))
    return frm in sent or bool(refs & ids) or (TEMAT_ODP in dec(head.get("Subject")).lower() and frm != MAIL)


def read_replies(ctx, c, connect=None):
    since = mget(c, "od")
    if not since:
        return 0
    if not connect and not password():
        return 0
    m = connect() if connect else _sb().connect(account())
    n = 0
    try:
        m.select("INBOX", readonly=True)
        d = dt.date.fromisoformat(since)
        mon = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[d.month - 1]
        _, data = m.uid("SEARCH", None, "SINCE", f"{d.day}-{mon}-{d.year}")
        sent = {r["email"].lower() for r in c.execute("SELECT email FROM maile WHERE stan IN ('wyslano','niepewne','odpisal')")}
        ids = {r["msgid"] for r in c.execute("SELECT msgid FROM maile WHERE msgid<>''")}
        last = int(mget(c, "uid", "0"))
        for uid in sorted(int(x) for x in (data[0] or b"").split()):
            if uid <= last:
                continue
            _, rows = m.uid("FETCH", str(uid), "(BODY.PEEK[])")
            raw = next((x[1] for x in rows if isinstance(x, tuple)), None)
            if raw:
                msg = email.message_from_bytes(raw, policy=email.policy.default)
                if ours(msg, sent, ids):
                    frm = parseaddr(dec(msg.get("From")))[1].lower()
                    c.execute("INSERT OR IGNORE INTO odpowiedzi(msgid,email,temat,tresc,kiedy) VALUES(?,?,?,?,?)",
                              ((msg.get("Message-ID") or f"uid{uid}").strip(), frm, dec(msg.get("Subject"))[:200], body(msg),
                               dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
                    c.execute("UPDATE maile SET stan='odpisal' WHERE lower(email)=? AND stan='wyslano'", (frm,))
                    n += 1
            mset(c, "uid", uid)
    finally:
        with contextlib.suppress(Exception):
            m.logout()
    return n


def background(ctx):
    with contextlib.suppress(Exception), contextlib.closing(db(ctx)) as c:
        send_next(ctx, c, ctx.now())
        if time.time() - float(mget(c, "czytane", "0")) > 900:
            mset(c, "czytane", time.time())
            read_replies(ctx, c)


def tick(ctx):
    """Poczta idzie w osobnym wątku; WhatsApp dostaje tylko gotowe powiadomienia."""
    if not (_BG["t"] and _BG["t"].is_alive()):
        _BG["t"] = threading.Thread(target=background, args=(ctx,), daemon=True)
        _BG["t"].start()
    if ctx.in_quiet():
        return
    with contextlib.closing(db(ctx)) as c:
        names = {r["email"].lower(): r["nazwa"] for r in c.execute("SELECT email,nazwa FROM maile")}
        for r in c.execute("SELECT * FROM odpowiedzi WHERE zgloszono=0 LIMIT 5").fetchall():
            ctx.send_text(f"🏢 Budynki: odpisuje {names.get(r['email'], r['email'])}\nTemat: {r['temat']}\n\n{r['tresc'][:900]}\n\n"
                          f"Odpowiedź czeka w skrzynce {MAIL}.", "odpowiedz")
            c.execute("UPDATE odpowiedzi SET zgloszono=1 WHERE msgid=?", (r["msgid"],))
            c.commit()


# ---------------------------------------------------------------- pisma do druku
def letter(kind, name, extra, st):
    who = st["imie_nazwisko"]
    if kind == "wspolnoty":
        intro = ("rozpoczynam w Krakowie działalność polegającą na stałej obsłudze budynków mieszkalnych: sprzątaniu klatek i części wspólnych, "
                 "pielęgnacji zieleni oraz odśnieżaniu. Piszę do Państwa, bo z publicznego wykazu miasta wynika, że wspólnotą zarządza jej własny zarząd. "
                 "W takich budynkach umawianie i pilnowanie wykonawców spada zwykle na samych właścicieli.")
        offer = "Mogę przejąć tę część pracy: jedna osoba do kontaktu, stały harmonogram i zdjęcia po każdej wizycie."
        qs = ["Czy obecne sprzątanie i odśnieżanie działa tak, jak Państwo chcą?", "Czy umowa z obecnym wykonawcą kończy się w 2027 r.?"]
        close = "Chętnie obejrzę budynek i przygotuję bezpłatną wycenę na piśmie, którą można pokazać na zebraniu właścicieli."
    else:
        intro = ("rozpoczynam w Krakowie działalność polegającą na stałej obsłudze budynków mieszkalnych: sprzątaniu klatek i części wspólnych, "
                 "pielęgnacji zieleni oraz odśnieżaniu. Prace będą wykonywać lokalne firmy, a po Państwa stronie zostaje jedna osoba do kontaktu, "
                 "stały harmonogram i zdjęcia po każdej wizycie.")
        offer = ""
        qs = (["Czy utrzymanie czystości zlecają Państwo firmom zewnętrznym, czy własnym pracownikom?",
               "Gdzie ogłaszają Państwo zapytania ofertowe i kiedy planują Państwo najbliższe?",
               "Jakie warunki musi spełnić wykonawca i czy może korzystać z podwykonawców?"] if kind == "spoldzielnie" else
              ["Czy wśród obsługiwanych wspólnot są budynki, w których sprzątanie albo odśnieżanie sprawia kłopot?",
               "Jakie warunki musi spełnić wykonawca, aby składać Państwu oferty?"])
        close = "Mogę zacząć od jednego budynku, na próbę. Chętnie go obejrzę i przygotuję bezpłatną wycenę."
    contact = (f"Najłatwiej skontaktować się telefonicznie: {st['telefon']}. Można też napisać na adres {MAIL}, z tematem „{TEMAT_ODP}”. "
               "Wtedy odpowiem mailem i prześlę szczegóły.")
    return [p for p in ("Szanowni Państwo,", intro, extra, offer, "Proszę o odpowiedź na krótkie pytania:", qs, close, contact) if p], who


def fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    import dodatki_host as H
    for reg, bold in ((H.code_root() / "dodatki/rekrutacja/fonty/Montserrat-Regular.ttf", H.code_root() / "dodatki/rekrutacja/fonty/Montserrat-Bold.ttf"),
                      (Path("/System/Library/Fonts/Supplemental/Arial.ttf"), Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"))):
        if reg.exists() and bold.exists():
            pdfmetrics.registerFont(TTFont("BudR", str(reg)))
            pdfmetrics.registerFont(TTFont("BudB", str(bold)))
            return
    raise RuntimeError("Nie znalazłem czcionki z polskimi znakami.")


def recipients():
    """Adresaci pism: rodzaj → [(nazwa, "ulica|kod miasto", zdanie)]."""
    coop = lambda n: n if "półdzielnia" in n else f"Spółdzielnia Mieszkaniowa {n if n.startswith('im.') else '„' + n + '”'}"
    return {"spoldzielnie": [(coop(n), a, z) for n, a, z in D.SPOLDZIELNIE], "zarzadcy": D.ZARZADCY,
            "wspolnoty": [("Zarząd Wspólnoty Mieszkaniowej", f"{a}|{k} Kraków", "") for a, k in D.WSPOLNOTY]}


def make_labels(kinds, path):
    """Naklejki na koperty 70 × 37 mm (3 × 8 na A4), w kolejności pism."""
    from reportlab.lib.units import mm
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas
    fonts()
    c = canvas.Canvas(str(path), pagesize=(210 * mm, 297 * mm))
    c.setTitle("Naklejki adresowe")
    items = [x for k in kinds for x in recipients()[k]]
    for i, (name, address, _) in enumerate(items):
        if i and i % 24 == 0:
            c.showPage()
        x, y = (i % 24 % 3) * 70 * mm + 6 * mm, 287.5 * mm - (i % 24 // 3) * 37 * mm
        for font, line in [("BudB", t) for t in simpleSplit(name, "BudB", 9, 58 * mm)] + \
                          [("BudR", t) for part in address.split("|") for t in simpleSplit(part, "BudR", 9, 58 * mm)]:
            c.setFont(font, 9)
            c.drawString(x, y, line)
            y -= 4.3 * mm
    c.save()
    return len(items)


def make_pdf(kinds, st, path, when):
    from html import escape
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer
    fonts()
    body_ = ParagraphStyle("b", fontName="BudR", fontSize=11, leading=17, spaceAfter=9)
    right = ParagraphStyle("r", parent=body_, alignment=2)
    addr = ParagraphStyle("a", parent=body_, leftIndent=95 * mm, spaceAfter=0)
    groups = recipients()
    items = [(k, *x) for k in kinds for x in groups[k]]
    titles = {"spoldzielnie": "Spółdzielnie", "zarzadcy": "Zarządcy", "wspolnoty": "Małe wspólnoty"}
    flow = []
    for i, (kind, name, address, extra) in enumerate(items):
        parts, who = letter(kind, name, extra, st)
        flow += [Paragraph(f"Kraków, {when}", right),
                 Paragraph(f"{escape(who)}<br/>{escape(st['adres'])}<br/>tel. {escape(st['telefon'])}<br/>{MAIL}", body_), Spacer(1, 6 * mm),
                 Paragraph(f'<font name="BudB">{escape(name)}</font><br/>' + "<br/>".join(escape(x) for x in address.split("|")), addr), Spacer(1, 12 * mm)]
        for p in parts:
            if isinstance(p, list):
                flow += [Paragraph(f"{k}. {escape(q)}", ParagraphStyle("q", parent=body_, leftIndent=6 * mm, spaceAfter=4)) for k, q in enumerate(p, 1)] + [Spacer(1, 3 * mm)]
            else:
                flow.append(Paragraph(escape(p), body_))
        flow += [Spacer(1, 6 * mm), Paragraph(f"Z poważaniem<br/><br/><br/>{escape(who)}", body_)]
        if i < len(items) - 1:
            flow.append(PageBreak())
    first = {}
    for i, x in enumerate(items, 1):
        first.setdefault(x[0], i)

    def mark(canvas, doc):
        for k, page in first.items():
            if page == doc.page:
                canvas.bookmarkPage(k)
                canvas.addOutlineEntry(titles[k], k)
    SimpleDocTemplate(str(path), pagesize=A4, leftMargin=25 * mm, rightMargin=25 * mm, topMargin=20 * mm, bottomMargin=18 * mm,
                      title="Pisma: obsługa budynków", author=st["imie_nazwisko"]).build(flow, onFirstPage=mark, onLaterPages=mark)
    return len(items)


# ---------------------------------------------------------------- polecenia
def cmd_dane(ctx, args):
    for key, label in (("imie_nazwisko", "Imię i nazwisko do podpisu"), ("telefon", "Telefon do kontaktu"), ("adres", "Adres do podpisu")):
        now = ctx.settings()[key]
        v = input(f"{label}{f' [Enter = {now}]' if now else ''}: ").strip()
        if v:
            ctx.set_setting(key, v)
    print("Zapisane." if signed(ctx) else "Brakuje imienia i nazwiska albo telefonu. Bez nich nic nie wyślę.")
    return 0 if signed(ctx) else 1


def cmd_podglad(ctx, args):
    with contextlib.closing(db(ctx)) as c:
        states = {r["email"]: r["stan"] for r in c.execute("SELECT * FROM maile")}
    for row in D.wszyscy():
        print(f"{'=' * 70}\nDo: {row[0]} <{row[1]}>  [{states[row[1]]}]\nTemat: {subject(row)}\n\n{mail_text(ctx, row)}\n")
    return 0


def cmd_test(ctx, args):
    if not signed(ctx):
        print("Najpierw podpis: python sebastian.py dodatek budynki dane")
        return 1
    D.wczytaj(ctx.folder())
    if not D.wszyscy():
        print(BRAK)
        return 1
    to = args[0] if args else MAIL
    try:
        smtp_send(ctx, build(ctx, D.wszyscy()[-1], to=to, test=True))
    except Exception as e:
        print(f"Test nie wyszedł. {e}")
        return 1
    with contextlib.closing(db(ctx)) as c:
        mset(c, "test", MAIL)
    print(f"Test wysłany na {to}. Jeśli wygląda dobrze: python sebastian.py dodatek budynki wyslij")
    return 0


def cmd_wyslij(ctx, args):
    import dodatki_host as H
    if not signed(ctx):
        print("Najpierw podpis: python sebastian.py dodatek budynki dane")
        return 1
    with contextlib.closing(db(ctx)) as c:
        if mget(c, "test") != MAIL:
            print("Najpierw test: python sebastian.py dodatek budynki test")
            return 1
        rows = waiting(c)
        if not rows:
            print("Wszystkie maile już wyszły. Zobacz: python sebastian.py dodatek budynki status")
            return 0
        print(f"Wyślę {len(rows)} osobnych maili ze skrzynki {MAIL}, podpis: {ctx.settings()['imie_nazwisko']}:")
        for r in rows:
            print(f"  • {r['nazwa']} <{r['email']}>")
        st = ctx.settings()
        print(f"Po jednym co {st['co_minut']} minut, od poniedziałku do piątku, {st['od_godziny']}:00–{st['do_godziny']}:00.")
        if input("Wpisz TAK, żeby zatwierdzić: ").strip().upper() != "TAK":
            print("Nic nie wysyłam.")
            return 1
        if not mget(c, "od"):
            mset(c, "od", ctx.now().date().isoformat())
        mset(c, "zatwierdzone", "1")
    if not H.switches().get("budynki"):
        H.set_enabled("budynki", True)
    print("Zatwierdzone. Dodatek jest włączony; przeładuj usługę: python sebastian.py wa-start")
    return 0


def cmd_dzis(ctx, args, sender=None, pause=90):
    """Wszystko od razu, w tym oknie Terminala, bez czekania na dzień roboczy."""
    if not signed(ctx):
        print("Najpierw podpis: python sebastian.py dodatek budynki dane")
        return 1
    send = sender or (lambda m: smtp_send(ctx, m))
    with contextlib.closing(db(ctx)) as c:
        rows = waiting(c)
        if not D.wszyscy():
            print(BRAK)
            return 1
        if not rows:
            print("Wszystkie maile już wyszły.")
            return 0
        try:
            send(build(ctx, D.wszyscy()[0], to=MAIL, test=True))
        except Exception as e:
            print(f"Skrzynka {MAIL} nie działa, więc nic nie wysłałem. {e}")
            return 1
        mset(c, "test", MAIL)
        print(f"Skrzynka działa: mail próbny jest na {MAIL}.\n\nWyślę teraz {len(rows)} osobnych maili od: {ctx.settings()['imie_nazwisko']}")
        for r in rows:
            print(f"  • {r['nazwa']} <{r['email']}>")
        print(f"\nPotrwa to około {max(1, round(len(rows) * pause / 60))} minut. Nie zamykaj tego okna.")
        if input("Wpisz TAK, żeby wysłać: ").strip().upper() != "TAK":
            print("Nic nie wysyłam.")
            return 1
        if not mget(c, "od"):
            mset(c, "od", ctx.now().date().isoformat())
        fails = 0
        for i, r in enumerate(rows, 1):
            out = send_one(ctx, c, r, ctx.now(), send)
            if not out:
                continue
            print(f"  {i}/{len(rows)} {out[0]}: {'wysłano' if out[1] == 'wyslano' else out[1]}", flush=True)
            fails = fails + 1 if out[1] == "czeka" else 0
            if fails == 3:
                print("Trzy nieudane próby z rzędu, zatrzymuję się. " + mget(c, "blad"))
                break
            if i < len(rows):
                time.sleep(pause)
        left = len(waiting(c))
        done = c.execute("SELECT COUNT(*) FROM maile WHERE stan IN ('wyslano','odpisal')").fetchone()[0]
        print(f"\nWysłano łącznie: {done}. Czeka: {left}." + (" Powtórz polecenie: wyśle tylko brakujące." if left else ""))
    return 1 if left else 0


def cmd_przypomnij(ctx, args):
    """Przypomnienia z dane.json → kolejka WhatsAppa do właściciela. Każde raz, także po powtórzeniu polecenia."""
    ctx.need("whatsapp.wysylanie")
    D.wczytaj(ctx.folder())
    W = ctx.W
    if not D.PRZYPOMNIENIA:
        print("Nie ma przypomnień do ustawienia.")
    for p in D.PRZYPOMNIENIA:
        when = dt.datetime.strptime(p["kiedy"], "%Y-%m-%d %H:%M").replace(tzinfo=ctx.now().tzinfo)
        label = f"Przypomnienie na WhatsAppie, {when:%d.%m.%Y %H:%M}, „{p['tekst'].splitlines()[0]}”"
        if ctx.now() > when:
            print(f"{label}: termin już minął.")
            continue
        with contextlib.closing(W.db()) as con:
            new = W.enqueue(con, "text", p["tekst"], purpose="budynki:przypomnienie", not_before=when, dedupe=f"budynki:{p['id']}", to="")
        print(f"{label}: {'ustawione' if new else 'było już ustawione'}.")
    return 0


def cmd_whatsapp(ctx, args):
    """Sprawdza połączenie Sebastiana z WhatsAppem, przeładowuje usługę i wysyła wiadomość próbną."""
    W = ctx.W
    get = lambda k: W.meta_get(con, k, "") or ""
    with contextlib.closing(W.db()) as con:
        beat, err = get("heartbeat"), con.execute("SELECT error FROM outbox WHERE status='error' ORDER BY id DESC LIMIT 1").fetchone()
        waiting_ = con.execute("SELECT COUNT(*) FROM outbox WHERE status='pending'").fetchone()[0]
        print(f"Ostatni znak życia: {beat[:16].replace('T', ' ') or 'brak'}\nPołączony: {'tak' if get('connected') == '1' else 'nie'}\n"
              f"Ostatni przegląd: {get('sent:rano') or 'brak'}\nWiadomości w kolejce: {waiting_}" + (f"\nOstatni błąd wysyłki: {err['error']}" if err else ""))
        if W.muted(con):
            print(f"UWAGA: powiadomienia są wyciszone do {get('mute_until')[:16].replace('T', ' ')}. Napisz do Sebastiana: wznów")
        out = get("logged_out")
    if out:
        print(f"\nPRZYCZYNA: WhatsApp wylogował Sebastiana ({out[:16].replace('T', ' ')}). Trzeba połączyć go ponownie telefonem z numerem Sebastiana:\n"
              "  .venv/bin/python sebastian.py wa-login\nTelefon: WhatsApp → Ustawienia → Połączone urządzenia → Połącz urządzenie → zeskanuj kod.")
        return 1
    try:
        W.cmd_start()
    except Exception as e:
        print(f"\nUsługa nie ruszyła: {e}")
        return 1
    print("Usługa przeładowana, czekam na połączenie (do 3 minut)…", flush=True)
    start = ctx.now().isoformat(timespec="seconds")
    ok = False
    for _ in range(32):
        time.sleep(5)
        with contextlib.closing(W.db()) as con:
            if get("logged_out"):
                break
            if get("connected") == "1" and get("heartbeat") > start:
                ok = True
                break
    if not ok:
        print("\nSebastian nadal nie łączy się z WhatsAppem. Skopiuj do czatu wynik polecenia:\n  tail -n 50 data/logs/whatsapp.log")
        return 1
    mid = ctx.send_text("Połączenie działa. Znowu jestem na WhatsAppie.", "proba")
    print("Połączony. Wysłałem Ci na WhatsAppie wiadomość próbną; jeśli jej nie ma za minutę, pokaż w czacie wynik: .venv/bin/python sebastian.py wa-status")
    return 0


def cmd_stop(ctx, args):
    with contextlib.closing(db(ctx)) as c:
        mset(c, "zatwierdzone", "0")
    print("Wysyłka zatrzymana. Wznowienie: python sebastian.py dodatek budynki wyslij")
    return 0


def cmd_pomin(ctx, args):
    with contextlib.closing(db(ctx)) as c:
        n = c.execute("UPDATE maile SET stan='pominieto' WHERE lower(email)=? AND stan='czeka'", ((args or [""])[0].lower(),)).rowcount
        c.commit()
    print("Pominięte." if n else "Nie ma takiego adresu wśród czekających.")
    return 0 if n else 1


def cmd_status(ctx, args):
    names = {"czeka": "czeka", "wysylanie": "w trakcie", "wyslano": "wysłano", "odpisal": "ODPISAŁ", "blad": "błąd", "niepewne": "niepewne", "pominieto": "pominięto"}
    with contextlib.closing(db(ctx)) as c:
        print("Wysyłka: " + ("trwa" if mget(c, "zatwierdzone") == "1" else "zatrzymana albo zakończona"))
        for r in c.execute("SELECT * FROM maile ORDER BY rowid"):
            print(f"  {names.get(r['stan'], r['stan']):<10} {r['nazwa']}  {r['wyslano']} {r['powod']}")
        for r in c.execute("SELECT * FROM odpowiedzi ORDER BY kiedy"):
            print(f"\n{r['kiedy']}  {r['email']}  „{r['temat']}”\n{r['tresc'][:500]}")
        if mget(c, "blad"):
            print("\nOstatni problem: " + mget(c, "blad"))
    return 0


def month_year(d):
    return "styczeń luty marzec kwiecień maj czerwiec lipiec sierpień wrzesień październik listopad grudzień".split()[d.month - 1] + f" {d.year} r."


def cmd_pisma(ctx, args):
    kinds = {"spoldzielnie": "Pisma_spoldzielnie.pdf", "zarzadcy": "Pisma_zarzadcy.pdf", "wspolnoty": "Pisma_wspolnoty.pdf"}
    pick = list(kinds) if args[:1] == ["wszystko"] else [a for a in args if a in kinds]
    D.wczytaj(ctx.folder())
    if pick and not any(getattr(D, k.upper()) for k in pick):
        print(BRAK)
        return 1
    if not pick:
        print("Wybierz: pisma spoldzielnie | zarzadcy | wspolnoty | wszystko")
        return 1
    if not signed(ctx):
        print("Najpierw podpis: python sebastian.py dodatek budynki dane")
        return 1
    out = Path.home() / "Desktop"
    out = out if out.is_dir() else ctx.folder()
    for k in pick:
        n = make_pdf([k], ctx.settings(), out / kinds[k], month_year(ctx.now()))
        print(f"{n} pism → {out / kinds[k]}")
    print(f"{make_labels(pick, out / 'Naklejki_adresowe.pdf')} naklejek → {out / 'Naklejki_adresowe.pdf'} (70 × 37 mm, druk w skali 100%)")
    return 0


COMMANDS = {"dane": cmd_dane, "podglad": cmd_podglad, "test": cmd_test, "wyslij": cmd_wyslij, "dzis": cmd_dzis, "whatsapp": cmd_whatsapp,
            "przypomnij": cmd_przypomnij, "stop": cmd_stop, "status": cmd_status,
            "pomin": cmd_pomin, "pisma": cmd_pisma}
