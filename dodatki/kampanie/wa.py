"""WhatsApp (obserwowane numery) — rozmowy z ludźmi z kampanii: po numerze z podpisu albo po pełnej nazwie czatu."""
import contextlib, re, sqlite3

from . import rdzen as R


def digits(jid):
    m = re.match(r"(\d{9,15})@s\.whatsapp\.net", jid or "")
    return m.group(1) if m else ""


def sync(c, wa_path, last_ts=None):
    """Nowe wiadomości 1:1 → oś czasu; przychodzące → skrzynka „Odpowiedzi” (żeby nic nie umknęło). → liczba dopasowanych."""
    if not wa_path.exists():
        return 0
    last = int(last_ts if last_ts is not None else (R.meta_get(c, "wa_ts", "0") or 0))
    people = [dict(r) for r in c.execute("SELECT email, nazwa, telefon, kampania FROM osoby")]
    by_phone = {p["telefon"]: p for p in people if p["telefon"]}
    by_name = {R.plain(p["nazwa"]).strip(): p for p in people if len(R.plain(p["nazwa"]).split()) >= 2}
    w = sqlite3.connect(f"file:{wa_path}?mode=ro", uri=True, timeout=30)
    w.row_factory = sqlite3.Row
    top, n = last, 0
    try:
        for m in w.execute("SELECT id, chat, chat_name, sender_name, from_me, ts, kind, text FROM wmsg WHERE is_group=0 AND ts>? ORDER BY ts LIMIT 5000", (last,)):
            top = max(top, m["ts"])
            p = by_phone.get(digits(m["chat"])) or by_name.get(R.plain(m["chat_name"] or "").strip())
            if not p:
                continue
            text = (m["text"] or "").strip()
            kind = "whatsapp_do" if m["from_me"] else "whatsapp_od"
            if R.event(c, "wa:" + m["id"], p["email"], m["ts"], kind, p["kampania"], "WhatsApp", text[:400]):
                n += 1
                if not m["from_me"] and text:
                    c.execute("INSERT OR IGNORE INTO odpowiedzi(msgid,email,kiedy,temat,tresc,kanal,status) VALUES(?,?,?,?,?,'whatsapp','czeka')",
                              ("wa:" + m["id"], p["email"], m["ts"], "WhatsApp", text[:4000]))
                if not p["telefon"] and digits(m["chat"]):
                    c.execute("UPDATE osoby SET telefon=? WHERE email=?", (digits(m["chat"]), p["email"]))
    finally:
        w.close()
    R.meta_set(c, "wa_ts", top)
    c.commit()
    return n
