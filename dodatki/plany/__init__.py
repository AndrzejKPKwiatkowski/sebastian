"""Plany finansowe (2.52.0): karta analizy (PDF) → dane i wnioski (lokalny model) → formularz planera → prezentacja planu (PPTX).

Andrzej: zakładka /plany w panelu Sebastiana (wszystkie plany, katalog ofert). Adepci: panel Gwarantów /plany — z uprawnieniem
„plany” (nadaje Andrzej w Administracji), każdy widzi tylko swoje plany. Wszystko lokalnie: model z Ollamy na Macu, pliki na Macu.
"""
import contextlib, datetime as dt, json, re, sqlite3, threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS plany(id INTEGER PRIMARY KEY, klient TEXT NOT NULL DEFAULT '', wlasciciel TEXT NOT NULL DEFAULT '',
  wlasciciel_nazwa TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'nowy', blad TEXT NOT NULL DEFAULT '',
  dane TEXT NOT NULL DEFAULT '{}', karta TEXT NOT NULL DEFAULT '', plik TEXT NOT NULL DEFAULT '',
  utworzono TEXT NOT NULL DEFAULT '', zmieniono TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS oferty(id INTEGER PRIMARY KEY, zrodlo TEXT NOT NULL DEFAULT 'reczna', rodzaj TEXT NOT NULL DEFAULT 'nieruchomość',
  nazwa TEXT NOT NULL, lokalizacja TEXT NOT NULL DEFAULT '', cena REAL NOT NULL DEFAULT 0, wynajem REAL NOT NULL DEFAULT 0,
  zysk_proc REAL NOT NULL DEFAULT 0, opis TEXT NOT NULL DEFAULT '', link TEXT NOT NULL DEFAULT '', kredyt INTEGER NOT NULL DEFAULT 0,
  aktywna INTEGER NOT NULL DEFAULT 1, dodano TEXT NOT NULL DEFAULT '');
"""
LOCK = threading.RLock()
STATUS = {"nowy": "nowy", "czytam": "czytam kartę analizy…", "gotowy": "dane gotowe — sprawdź i generuj", "plan": "plan gotowy",
          "blad": "błąd"}


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def con(ctx):
    c = sqlite3.connect(str(ctx.folder() / "plany.sqlite3"), timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


def settings(ctx):
    return dict(ctx.settings())


def jload(s, default):
    with contextlib.suppress(Exception):
        v = json.loads(s or "")
        return v if v is not None else default
    return default


def folder(ctx, pid):
    p = ctx.folder() / "plany" / f"{int(pid):05d}"
    p.mkdir(parents=True, exist_ok=True)
    return p


def new_plan(ctx, klient, karta_bytes=None, karta_name="karta.pdf", owner="", owner_name=""):
    with LOCK, contextlib.closing(con(ctx)) as c:
        pid = c.execute("INSERT INTO plany(klient, wlasciciel, wlasciciel_nazwa, status, utworzono, zmieniono) VALUES(?,?,?,?,?,?)",
                        (klient.strip()[:120], owner, owner_name, "czytam" if karta_bytes else "gotowy", now(), now())).lastrowid
        c.commit()
    if karta_bytes:
        path = folder(ctx, pid) / ("karta_analizy" + (Path(karta_name).suffix.lower() or ".pdf"))
        path.write_bytes(karta_bytes)
        save(ctx, pid, karta=str(path))
    else:
        from . import karta as K
        save(ctx, pid, dane=json.dumps(K.defaults(settings(ctx), klient), ensure_ascii=False))
    return pid


def save(ctx, pid, **kw):
    kw["zmieniono"] = now()
    with LOCK, contextlib.closing(con(ctx)) as c:
        c.execute("UPDATE plany SET " + ", ".join(f"{k}=?" for k in kw) + " WHERE id=?", (*kw.values(), pid))
        c.commit()


def get(ctx, pid):
    with contextlib.closing(con(ctx)) as c:
        r = c.execute("SELECT * FROM plany WHERE id=?", (pid,)).fetchone()
        return dict(r) if r else None


def read_card(ctx, pid):
    """Karta analizy → dane planu (lokalny model + reguły). Błąd modelu nie blokuje — zostają wartości domyślne do uzupełnienia."""
    from . import karta as K
    row = get(ctx, pid)
    try:
        dane = K.extract(ctx, Path(row["karta"]), row["klient"])
        save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False), status="gotowy", blad="",
             klient=row["klient"] or dane.get("klient", ""))
    except Exception as e:
        dane = K.defaults(settings(ctx), row["klient"])
        save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False), status="gotowy",
             blad=f"Nie odczytałem karty automatycznie ({type(e).__name__}: {str(e)[:200]}) — uzupełnij pola ręcznie.")


_BUSY = set()


def tick(ctx):
    """Karty czekające na odczyt — po jednej, w osobnym wątku (model lokalny potrafi liczyć minutę)."""
    with contextlib.closing(con(ctx)) as c:
        r = c.execute("SELECT id FROM plany WHERE status='czytam' ORDER BY id LIMIT 1").fetchone()
    if not r or r["id"] in _BUSY:
        return
    pid = r["id"]
    _BUSY.add(pid)

    def run():
        try:
            read_card(ctx, pid)
        finally:
            _BUSY.discard(pid)
    threading.Thread(target=run, name=f"plany-karta-{pid}", daemon=True).start()


def generate(ctx, pid):
    from . import prezentacja as P
    row = get(ctx, pid)
    dane = jload(row["dane"], {})
    name = re.sub(r"[^\w\- ]+", "", row["klient"] or "Klient").strip().replace(" ", "_") or "Klient"
    out = folder(ctx, pid) / f"Plan_finansowy_{name}.pptx"
    P.build(ctx, out, dane, insurance=insurance_for(ctx, dane.get("kalkulacja_id")), offers=offers_for(ctx, dane))
    save(ctx, pid, plik=str(out), status="plan", blad="")
    return out


# ---------------------------------------------------------------- powiązania: Kalkulator ubezpieczeń i katalog ofert

KALK = {}                                                    # testy: KALK["x"] = (moduł, ctx) atrapy Kalkulatora


def kalkulacje_mod():
    if "x" in KALK:
        return KALK["x"]
    import os
    if os.environ.get("SEBASTIAN_TESTY") == "1":
        return None
    with contextlib.suppress(Exception):
        import dodatki_host as DH
        info = DH.discover().get("kalkulacje")
        if info:
            return DH.load(info)
    return None


def kalkulacje_list(owner=None, limit=40):
    k = kalkulacje_mod()
    if not k:
        return []
    mod, kctx = k
    with contextlib.suppress(Exception), contextlib.closing(mod.con(kctx)) as c:
        q = "SELECT id, klient, status, zmieniono FROM kalkulacje WHERE status IN ('gotowa','czesciowo')"
        args = ()
        if owner is not None:
            q += " AND COALESCE(wlasciciel,'')=?"
            args = (owner,)
        return [dict(r) for r in c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, limit))]
    return []


def insurance_for(ctx, kid):
    """Propozycje z Kalkulatora ubezpieczeń (3 warianty, sumy, składki) — do slajdów polisy."""
    if not kid:
        return None
    k = kalkulacje_mod()
    if not k:
        return None
    mod, kctx = k
    with contextlib.suppress(Exception), contextlib.closing(mod.con(kctx)) as c:
        r = c.execute("SELECT * FROM kalkulacje WHERE id=?", (int(kid),)).fetchone()
        if r:
            return {"klient": r["klient"], "propozycje": jload(r["propozycje"], []), "dane": jload(r["dane"], {})}
    return None


def offers_for(ctx, dane):
    ids = [int(x) for x in dane.get("oferty_ids") or [] if str(x).isdigit()]
    if not ids:
        return []
    with contextlib.closing(con(ctx)) as c:
        q = ",".join("?" * len(ids))
        return [dict(r) for r in c.execute(f"SELECT * FROM oferty WHERE id IN ({q}) ORDER BY rodzaj, cena", ids)]


def cmd_status(ctx, args):
    with contextlib.closing(con(ctx)) as c:
        rows = c.execute("SELECT id, klient, status, wlasciciel_nazwa FROM plany ORDER BY id DESC LIMIT 15").fetchall()
        n_of = c.execute("SELECT COUNT(*) FROM oferty WHERE aktywna=1").fetchone()[0]
    for r in rows:
        print(f"#{r['id']} {r['klient']} — {STATUS.get(r['status'], r['status'])}" + (f" ({r['wlasciciel_nazwa']})" if r["wlasciciel_nazwa"] else ""))
    print(f"Oferty w katalogu: {n_of}")
    return 0


COMMANDS = {"status": cmd_status}
