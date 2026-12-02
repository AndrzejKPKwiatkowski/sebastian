"""Kampanie mailowe (Sebastian 2.39) — tylko w panelu Andrzeja.

Śledzi paczki maili wysyłane ze skrzynki inPartners (rekrutacja, klienci, szkolenia): kto dostał, kto odpisał i co,
spotkania z kalendarza Murena, rozmowy na WhatsAppie. Podstawowa zasada: ŻADNA odpowiedź nie umyka — każda trafia do
skrzynki „Odpowiedzi” i czeka na Twoją decyzję (albo znika sama, gdy Sebastian zobaczy, że już odpisałeś).
Wszystko tylko do odczytu: Sebastian niczego nie wysyła z Twojej skrzynki.
"""
import contextlib, datetime as dt, os, threading, time
from pathlib import Path

from . import kalendarz as KAL
from . import poczta as PO
from . import rdzen as R
from . import silnik as S
from . import wa as WAX

START_WORKER = os.environ.get("SEBASTIAN_TESTY") != "1"
_W = {"thread": None}
KEY_SERVICE = "SebastianKalendarz"


def con(ctx):
    return R.db(ctx.folder() / "kampanie.sqlite3")


def asker(ctx, tokens=500):
    return lambda prompt: ctx.ask(prompt, as_json=True, max_tokens=tokens, temperature=0.1)


def _sb():
    import sebastian as SB
    return SB


def mail_account(ctx):
    acc = ctx.settings().get("skrzynka", "partners")
    return next(a for a in _sb().config()["accounts"] if a["id"] == acc)


def calendar_password(ctx):
    kr = _sb().keyring_module()
    return kr.get_password(KEY_SERVICE, "murena") or kr.get_password("SebastianMail", "murena")


def wa_path():
    import whatsapp_watch as WW
    return WW.path()


def due(c, key, every):
    last = float(R.meta_get(c, key, "0") or 0)
    if time.time() - last < every:
        return False
    R.meta_set(c, key, time.time())
    c.commit()
    return True


def work(ctx, force=False):
    """Jedno pełne przejście: poczta → etykiety → WhatsApp → kalendarz → co jest obsłużone."""
    st = ctx.settings()
    report = {}
    with contextlib.closing(con(ctx)) as c:
        PO.MIN_KAMPANIA = int(st.get("min_maili_w_kampanii", 15))
        if force or due(c, "t_poczta", 60 * int(st.get("poczta_co_minut", 10))):
            try:
                report["poczta"] = PO.scan(c, _sb().connect, mail_account(ctx))
                R.meta_set(c, "poczta_blad", "")
            except Exception as e:
                R.meta_set(c, "poczta_blad", f"{R.stamp()}: {type(e).__name__}: {str(e)[:200]}")
                c.commit()
        with contextlib.suppress(Exception):
            report["whatsapp"] = WAX.sync(c, wa_path())
        report["etykiety"] = S.label_pending(c, asker(ctx), limit=40)
        if force or due(c, "t_kalendarz", 60 * int(st.get("kalendarz_co_minut", 30))):
            try:
                pw = calendar_password(ctx)
                if pw:
                    user = st.get("kalendarz_login") or next((a["user"] for a in _sb().config()["accounts"] if a["id"] == "murena"), "")
                    report["kalendarz"] = KAL.sync(c, user, pw, st.get("kalendarz_adres") or KAL.DEFAULT_URL)
                    R.meta_set(c, "kalendarz_blad", "")
                else:
                    R.meta_set(c, "kalendarz_blad", "brak hasła — python sebastian.py dodatek kampanie kalendarz-haslo")
            except Exception as e:
                R.meta_set(c, "kalendarz_blad", f"{R.stamp()}: {str(e)[:200]}")
        report["obsluzone_automatycznie"] = S.auto_handled(c)
        c.commit()
    return report


def morning_line(c, now=None):
    now = now or time.time()
    _, counts = S.inbox(c, "wszystkie")
    waiting = sum(v for k, v in counts.items() if k not in ("autoodpowiedz", "zly_adres"))
    todo = S.todo(c, now)
    today = [o for o in c.execute("SELECT email FROM zdarzenia WHERE rodzaj='spotkanie' AND kiedy BETWEEN ? AND ?",
                                  (now - 3600, now + 16 * 3600))]
    parts = []
    if waiting:
        parts.append(f"{waiting} odpowiedzi czeka na decyzję")
    late = [t for t in todo if t["rodzaj"] in ("po_spotkaniu", "ucichl", "wroc")]
    if late:
        parts.append(f"{len(late)} osób do przypomnienia się")
    if today:
        parts.append(f"{len(today)} spotkań z kampanii dziś")
    goals = []
    for k in c.execute("SELECT id, nazwa, cel_liczba FROM kampanie WHERE status='aktywna' AND cel_liczba>0 AND rodzic=0"):
        s = S.stats(c, k["id"])
        goals.append(f"{k['nazwa']}: {s['osiagniete']}/{k['cel_liczba']}")
    if not parts and not goals:
        return ""
    return "📬 Kampanie: " + (", ".join(parts) if parts else "nic nie czeka") + (". Cele — " + "; ".join(goals) if goals else "") + "."


def _loop(ctx):
    with contextlib.suppress(Exception):
        work(ctx)


def tick(ctx):
    if not START_WORKER:
        return
    t = _W["thread"]
    if not (t and t.is_alive()):
        _W["thread"] = threading.Thread(target=_loop, args=(ctx,), daemon=True, name="kampanie")
        _W["thread"].start()
    now = ctx.now()
    with contextlib.suppress(Exception), contextlib.closing(con(ctx)) as c:
        if now.hour >= int(ctx.settings().get("poranna_godzina", 8)) and R.meta_get(c, "poranek") != now.strftime("%Y-%m-%d") \
                and not ctx.in_quiet():
            R.meta_set(c, "poranek", now.strftime("%Y-%m-%d"))
            c.commit()
            line = morning_line(c)
            if line:
                ctx.send_text(line + " Szczegóły: panel → Kampanie.", "poranek")


# ================================================================ Terminal

def cmd_status(ctx, args):
    with contextlib.closing(con(ctx)) as c:
        print(f"Poczta: ostatnio {R.meta_get(c, 'poczta_ostatnio', '—')}, folder Wysłane: {R.meta_get(c, 'poczta_wyslane_folder', '—')}"
              + (f"\n  błąd: {R.meta_get(c, 'poczta_blad')}" if R.meta_get(c, "poczta_blad") else ""))
        print(f"Kalendarz: ostatnio {R.meta_get(c, 'kalendarz_ostatnio', '—')} ({R.meta_get(c, 'kalendarz_wydarzen', '0')} wydarzeń)"
              + (f"\n  {R.meta_get(c, 'kalendarz_blad')}" if R.meta_get(c, "kalendarz_blad") else ""))
        for k in c.execute("SELECT * FROM kampanie WHERE rodzic=0 AND status<>'ukryta' ORDER BY ostatnia DESC"):
            s = S.stats(c, k["id"])
            print(f"#{k['id']} [{k['status']}] {k['nazwa'][:60]} — wysłanych {s['wyslanych']}, odpowiedzi {s['odpowiedzi_proc']}%")
            for sub in s["podkampanie"]:
                print(f"     └ #{sub['id']} {sub['nazwa'][:60]} — {sub['wyslanych']} adresów, odpowiedzi {sub['odpowiedzi_proc']}%")
        _, counts = S.inbox(c, "wszystkie")
        print("Nieobsłużone odpowiedzi: " + (", ".join(f"{R.ETYKIETY.get(k, k)} {v}" for k, v in counts.items()) or "0"))
    return 0


def cmd_skanuj(ctx, args):
    print("Czytam skrzynkę, WhatsAppa i kalendarz… (pierwszy raz: ostatnie 120 dni — może potrwać kilka minut)")
    print(work(ctx, force=True))
    return cmd_status(ctx, [])


def cmd_kalendarz_haslo(ctx, args):
    import getpass
    pw = getpass.getpass("Hasło aplikacji Murena do kalendarza (nie będzie widać znaków): ")
    if not pw:
        print("Puste — nic nie zapisałem.")
        return 1
    _sb().keyring_module().set_password(KEY_SERVICE, "murena", pw)
    print("Zapisane w Pęku kluczy. Sprawdź: python sebastian.py dodatek kampanie skanuj")
    return 0


def import_clients(c, text):
    emails = sorted({R.norm_email(x) for x in R.EMAIL.findall(text or "")} - {""})
    for e in emails:
        c.execute("INSERT OR IGNORE INTO klienci(email,kiedy) VALUES(?,?)", (e, R.stamp()))
    c.commit()
    return len(emails)


def cmd_klienci(ctx, args):
    if not args:
        print("Użycie: klienci ~/Downloads/Klienci.csv   (wystarczy, że w pliku są adresy e-mail)")
        return 1
    with contextlib.closing(con(ctx)) as c:
        n = import_clients(c, Path(os.path.expanduser(args[0])).read_text(encoding="utf-8", errors="ignore"))
    print(f"Klienci: {n} adresów. Kampanie pokażą, czy trafiły do Twoich klientów.")
    return 0


def cmd_importuj(ctx, args):
    """Kampanie główne i podkampanie z pliku wysyłki (Wysylka_WSZYSTKO_inPartners.bat albo .json). Bez list odbiorców."""
    if not args:
        print("Użycie: importuj ~/Downloads/Wysylka_WSZYSTKO_inPartners.bat   (albo kampanie_inpartners.json)")
        return 1
    plan = PO.plan_from_file(Path(os.path.expanduser(args[0])).read_text(encoding="utf-8", errors="ignore"))
    with contextlib.closing(con(ctx)) as c:
        mains, subs = PO.import_plan(c, plan)
        print(f"Zaimportowane: {len(plan)} kampanii głównych ({mains} nowych), podkampanie (warianty): {subs} nowych.")
    return cmd_status(ctx, [])


COMMANDS = {"importuj": cmd_importuj, "status": cmd_status, "skanuj": cmd_skanuj, "kalendarz-haslo": cmd_kalendarz_haslo, "klienci": cmd_klienci}
