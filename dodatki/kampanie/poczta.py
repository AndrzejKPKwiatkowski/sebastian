"""Skrzynka inPartners: Wysłane → kampanie i odbiorcy, Odebrane → odpowiedzi (tylko odczyt, BODY.PEEK).

Kampania = paczka podobnych maili: ten sam temat po odjęciu imienia/nazwiska odbiorcy i cyfr, co najmniej MIN_KAMPANIA sztuk.
Maile „Re:/Odp:” i pojedyncze to korespondencja osobista — liczą się jako Twój kontakt z daną osobą.
"""
import contextlib, email, email.header, email.utils, imaplib, re, time

from . import rdzen as R

MIN_KAMPANIA = 15
DAYS_BACK = 120
REPLY_SUBJ = re.compile(r"^\s*((re|odp|aw|fw|fwd|pd|odp\.)\s*(\[\d+\])?\s*:\s*)+", re.I)
DAEMON = re.compile(r"mailer-daemon|postmaster|mail delivery|delivery subsystem|no-?reply.*bounce", re.I)
BOUNCE_SUBJ = re.compile(r"undeliver|delivery status|niedostarcz|returned mail|nie mo[zż]na dostarczy|failure notice|delivery failure", re.I)
AUTO_SUBJ = re.compile(r"automatic reply|auto(matyczna)?[ -]?(odpowied|reply)|out of (the )?office|poza biurem|urlop|nieobecno|autoreply|vacation", re.I)


def dec(v):
    with contextlib.suppress(Exception):
        return str(email.header.make_header(email.header.decode_header(v or "")))
    return str(v or "")


def when(msg):
    with contextlib.suppress(Exception):
        return email.utils.parsedate_to_datetime(msg.get("Date")).timestamp()
    return time.time()


def campaign_key(subject, name="", addr=""):
    """Temat bez Re:, bez imienia/nazwiska i loginu odbiorcy, bez cyfr — wspólny klucz dla korespondencji seryjnej."""
    s = R.plain(dec(subject))
    if not s.strip() or REPLY_SUBJ.match(s):
        return ""
    drop = {t for t in re.split(r"[\W_]+", R.plain(name) + " " + R.plain(addr.split("@")[0])) if len(t) >= 3}
    words = [w for w in re.split(r"[^\w]+", s) if w and not w.isdigit() and w not in drop]
    return " ".join(words)[:140]


def body_text(msg, limit=6000):
    parts = []
    for p in (msg.walk() if msg.is_multipart() else [msg]):
        ctype = p.get_content_type()
        if ctype in ("text/plain", "text/html") and not p.get_filename():
            with contextlib.suppress(Exception):
                raw = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "replace")
                if ctype == "text/html":
                    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
                    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", raw)
                    raw = re.sub(r"<[^>]+>", " ", raw)
                parts.append((ctype, raw))
    plain = next((t for c, t in parts if c == "text/plain"), "") or next((t for c, t in parts if c == "text/html"), "")
    import html
    return re.sub(r"[ \t]+", " ", html.unescape(plain)).strip()[:limit]


def strip_quote(text):
    """Sama odpowiedź — bez cytatu Twojego maila."""
    out = []
    for line in (text or "").splitlines():
        l = line.strip()
        if re.match(r"^(>|-{2,}\s*(original|oryginalna|wiadomo)|_{5,}|from:|od:|wysłano:|sent:)", l, re.I) or \
                re.match(r"^(w dniu|dnia|on)\b.{5,160}(napisał|napisała|wrote|pisze)", l, re.I):
            break
        out.append(line)
    return "\n".join(out).strip()


# ================================================================ IMAP

def folders(m):
    """→ (wysłane, odebrane). Wysłane po fladze \\Sent albo nazwie (także „Wys&AUI-ane” w UTF-7)."""
    typ, data = m.list()
    names = []
    for raw in data or []:
        line = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        mt = re.match(r'\((?P<flags>[^)]*)\)\s+"?(?P<sep>[^"\s]*)"?\s+(?P<name>.+)$', line)
        if mt:
            names.append((mt.group("flags"), mt.group("name").strip().strip('"')))
    sent = next((n for f, n in names if "\\Sent" in f), "") or \
        next((n for f, n in names if re.search(r"sent|wys(&aui-|l)ane|elementy wys", n, re.I)), "")
    return sent, "INBOX"


def mutf7(name):
    """Nazwa folderu IMAP (zmodyfikowane UTF-7) → czytelna: „Wys&AUI-ane” → „Wysłane”."""
    import base64
    def dec_part(m):
        b = m.group(1)
        if not b:
            return "&"
        with contextlib.suppress(Exception):
            return base64.b64decode(b.replace(",", "/") + "=" * (-len(b) % 4)).decode("utf-16-be")
        return m.group(0)
    return re.sub(r"&([^-]*)-", dec_part, name or "")


def _quote(name):
    return '"' + name.replace('"', '\\"') + '"' if " " in name or "&" in name else name


def uids_since(m, folder, c, days=DAYS_BACK):
    """Nowe UID-y od ostatniego razu (albo z ostatnich `days` dni przy pierwszym czytaniu)."""
    typ, data = m.select(_quote(folder), readonly=True)
    if typ != "OK":
        return []
    validity = ""
    with contextlib.suppress(Exception):
        validity = (m.response("UIDVALIDITY")[1] or [b""])[-1]
        validity = validity.decode() if isinstance(validity, bytes) else str(validity or "")
    key = f"uid:{folder}"
    last, val = (R.meta_get(c, key, "0|").split("|") + [""])[:2]
    if validity and val and val != validity:
        last = "0"
    if int(last or 0):
        typ, data = m.uid("search", None, f"UID {int(last) + 1}:*")
    else:
        since = time.strftime("%d-%b-%Y", time.localtime(time.time() - days * 86400))
        typ, data = m.uid("search", None, f'(SINCE "{since}")')
    ids = [int(x) for x in (data[0] or b"").split() if int(x) > int(last or 0)]
    return ids, key, validity


HEAD = "BODY.PEEK[HEADER.FIELDS (FROM TO CC DATE SUBJECT MESSAGE-ID IN-REPLY-TO REFERENCES AUTO-SUBMITTED X-AUTORESPOND X-AUTOREPLY PRECEDENCE)]"


def fetch_headers(m, ids, batch=300):
    for i in range(0, len(ids), batch):
        part = ids[i:i + batch]
        typ, data = m.uid("fetch", ",".join(map(str, part)), f"(UID RFC822.SIZE {HEAD})")
        for item in data or []:
            if not isinstance(item, tuple):
                continue
            meta, raw = item
            uid = re.search(rb"UID (\d+)", meta)
            size = re.search(rb"RFC822\.SIZE (\d+)", meta)
            yield int(uid.group(1)) if uid else 0, int(size.group(1)) if size else 0, email.message_from_bytes(raw)


def fetch_full(m, uid):
    typ, data = m.uid("fetch", str(uid), "(BODY.PEEK[])")
    for item in data or []:
        if isinstance(item, tuple):
            return email.message_from_bytes(item[1])
    return None


def scan_sent(c, m, folder, me=""):
    """Wysłane → wyslane (+ grupowanie w kampanie). → liczba nowych."""
    got = uids_since(m, folder, c)
    if not got:
        return 0
    ids, key, validity = got
    n, top = 0, 0
    for uid, size, msg in fetch_headers(m, ids):
        top = max(top, uid)
        mid = (msg.get("Message-ID") or f"<uid{uid}@wyslane>").strip()
        subj = dec(msg.get("Subject"))
        ts = when(msg)
        rcpts = email.utils.getaddresses([msg.get("To", ""), msg.get("Cc", "")])
        for name, addr in rcpts:
            addr = R.norm_email(addr)
            if not addr or addr == me:
                continue
            k = campaign_key(subj, dec(name), addr)
            with contextlib.suppress(Exception):
                c.execute("INSERT OR IGNORE INTO wyslane(msgid,kiedy,email,nazwa,temat,klucz) VALUES(?,?,?,?,?,?)",
                          (mid + ("" if len(rcpts) == 1 else "#" + addr), ts, addr, dec(name)[:80], subj[:200], k))
                n += 1
    if top:
        R.meta_set(c, key, f"{top}|{validity}")
    group(c)
    c.commit()
    return n


def group(c, min_size=None):
    """Klucze z ≥ MIN_KAMPANIA maili → kampanie (nowe jako „propozycja” do nazwania); reszta to korespondencja osobista."""
    min_size = min_size or MIN_KAMPANIA
    for r in c.execute("SELECT klucz, COUNT(DISTINCT email) n, MIN(kiedy) a, MAX(kiedy) b, MIN(temat) t FROM wyslane "
                       "WHERE klucz<>'' GROUP BY klucz HAVING n>=?", (min_size,)).fetchall():
        k = c.execute("SELECT id FROM kampanie WHERE klucz=?", (r["klucz"],)).fetchone()
        if not k:
            cid = c.execute("INSERT INTO kampanie(klucz,nazwa,temat,pierwsza,ostatnia,utworzono) VALUES(?,?,?,?,?,?)",
                            (r["klucz"], r["t"][:80], r["t"], r["a"], r["b"], R.stamp())).lastrowid
        else:
            cid = k["id"]
            c.execute("UPDATE kampanie SET pierwsza=MIN(pierwsza,?), ostatnia=MAX(ostatnia,?) WHERE id=?", (r["a"], r["b"], cid))
        c.execute("UPDATE wyslane SET kampania=?, rodzaj='kampania' WHERE klucz=? AND kampania=0", (cid, r["klucz"]))
    # osoby z kampanii (kampanie scalone przez Andrzeja wskazują docelową przez status 'scalona:<id>')
    for r in c.execute("SELECT w.email, MAX(w.nazwa) nazwa, MAX(w.kiedy) kiedy, w.kampania FROM wyslane w JOIN kampanie k ON k.id=w.kampania "
                       "WHERE w.rodzaj='kampania' AND k.status<>'ukryta' GROUP BY w.email").fetchall():
        c.execute("INSERT OR IGNORE INTO osoby(email,nazwa,kampania,zmieniono) VALUES(?,?,?,?)", (r["email"], r["nazwa"], r["kampania"], R.stamp()))
        c.execute("UPDATE osoby SET kampania=CASE WHEN kampania=0 THEN ? ELSE kampania END, nazwa=CASE WHEN nazwa='' THEN ? ELSE nazwa END WHERE email=?",
                  (r["kampania"], r["nazwa"], r["email"]))
    # moje osobiste maile do ludzi z kampanii → oś czasu
    for r in c.execute("SELECT w.msgid, w.email, w.kiedy, w.temat FROM wyslane w JOIN osoby o ON o.email=w.email "
                       "WHERE w.rodzaj='osobisty'").fetchall():
        R.event(c, "mail-out:" + r["msgid"], r["email"], r["kiedy"], "moj_mail", 0, r["temat"])


def scan_inbox(c, m, folder="INBOX"):
    """Odpowiedzi od ludzi z kampanii (po adresie albo In-Reply-To) i zwrotki → odpowiedzi (do etykiet)."""
    got = uids_since(m, folder, c)
    if not got:
        return 0
    ids, key, validity = got
    known = {r[0] for r in c.execute("SELECT email FROM osoby")}                 # tylko ludzie z kampanii — reszta poczty nas nie dotyczy
    n, top = 0, 0
    for uid, size, head in fetch_headers(m, ids):
        top = max(top, uid)
        frm = R.norm_email(head.get("From"))
        refs = re.findall(r"<[^>]+>", (head.get("In-Reply-To") or "") + " " + (head.get("References") or ""))
        who = frm if frm in known else ""
        if not who and refs:
            r = c.execute(f"SELECT w.email FROM wyslane w JOIN osoby o ON o.email=w.email WHERE w.msgid IN ({','.join('?' * len(refs))}) LIMIT 1", refs).fetchone()
            who = r[0] if r else ""
        subj = dec(head.get("Subject"))
        if not who and frm and REPLY_SUBJ.match(R.plain(subj)):            # odpisał(a) z innego adresu na temat kampanii
            k = campaign_key(REPLY_SUBJ.sub("", subj), dec(head.get("From")), frm)
            camp = c.execute("SELECT id FROM kampanie WHERE klucz=?", (k,)).fetchone() if k else None
            if camp:
                c.execute("INSERT OR IGNORE INTO osoby(email,nazwa,kampania,zmieniono) VALUES(?,?,?,?)",
                          (frm, dec(email.utils.parseaddr(head.get("From") or "")[0])[:80], camp[0], R.stamp()))
                c.execute("INSERT OR IGNORE INTO wyslane(msgid,kiedy,email,temat,klucz,kampania,rodzaj) VALUES(?,?,?,?,?,?,'kampania')",
                          (f"<z-innego-adresu:{frm}>", when(head), frm, subj[:200], k, camp[0]))
                known.add(frm)
                who = frm
        bounce = bool(DAEMON.search(head.get("From") or "") or BOUNCE_SUBJ.search(subj))
        if not who and not bounce:
            continue
        msg = fetch_full(m, uid) if size < 3_000_000 else head
        text = body_text(msg) if msg is not None else ""
        if bounce:
            failed = [e for e in (R.norm_email(x) for x in R.EMAIL.findall(text)) if e in known and e != frm]
            for e in dict.fromkeys(failed):
                c.execute("INSERT OR IGNORE INTO odpowiedzi(msgid,email,kiedy,temat,tresc,auto,etykieta,status) VALUES(?,?,?,?,?,?,?,?)",
                          (f"{head.get('Message-ID') or uid}#{e}", e, when(head), subj[:200], "Zwrotka: adres nie istnieje.", 1, "zly_adres", "czeka"))
                n += 1
            continue
        auto = bool(head.get("Auto-Submitted", "no").lower() not in ("", "no") or head.get("X-Autoreply") or head.get("X-Autorespond")
                    or AUTO_SUBJ.search(subj))
        c.execute("INSERT OR IGNORE INTO odpowiedzi(msgid,email,kiedy,temat,tresc,auto,status) VALUES(?,?,?,?,?,?,?)",
                  ((head.get("Message-ID") or f"<uid{uid}@odebrane>").strip(), who, when(head), subj[:200], strip_quote(text)[:4000], int(auto), "czeka"))
        n += 1
    if top:
        R.meta_set(c, key, f"{top}|{validity}")
    c.commit()
    return n


def scan(c, connect, account):
    """Jedno przejście po skrzynce. connect(account) → zalogowany IMAP4 (sebastian.connect)."""
    m = connect(account)
    try:
        sent, inbox = folders(m)
        a = scan_sent(c, m, sent, R.norm_email(account.get("user"))) if sent else 0
        b = scan_inbox(c, m, inbox)
        R.meta_set(c, "poczta_ostatnio", R.stamp())
        R.meta_set(c, "poczta_wyslane_folder", mutf7(sent) or "(nie znaleziono)")
        c.commit()
        return a, b
    finally:
        with contextlib.suppress(Exception):
            m.logout()
