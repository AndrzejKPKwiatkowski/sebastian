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
          "liczy": "liczę ubezpieczenia w portalach…", "blad": "błąd"}
KALK_DONE = ("gotowa", "czesciowo", "blad")


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def con(ctx):
    c = sqlite3.connect(str(ctx.folder() / "plany.sqlite3"), timeout=30)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    with contextlib.suppress(sqlite3.OperationalError):         # 2.55: powiadomienie planera o gotowym planie
        c.execute("ALTER TABLE plany ADD COLUMN powiadomiono INTEGER NOT NULL DEFAULT 1")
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


def new_plan(ctx, klient, karta_bytes=None, karta_name="karta.pdf", owner="", owner_name="", planer=None):
    with LOCK, contextlib.closing(con(ctx)) as c:
        pid = c.execute("INSERT INTO plany(klient, wlasciciel, wlasciciel_nazwa, status, utworzono, zmieniono) VALUES(?,?,?,?,?,?)",
                        (klient.strip()[:120], owner, owner_name, "czytam" if karta_bytes else "gotowy", now(), now())).lastrowid
        c.commit()
    if planer is None and owner:                              # adept: jego imię, bez licencji i kontaktu Andrzeja
        planer = {"imie_nazwisko": owner_name, "licencja": "", "telefon": "", "email": "", "effp": False}
    if karta_bytes:
        path = folder(ctx, pid) / ("karta_analizy" + (Path(karta_name).suffix.lower() or ".pdf"))
        path.write_bytes(karta_bytes)
        save(ctx, pid, karta=str(path), dane=json.dumps({"planer": planer} if planer else {}, ensure_ascii=False))
    else:
        from . import karta as K
        dane = K.defaults(settings(ctx), klient)
        if planer:
            dane["planer"] = planer
        save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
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
    keep = {k: v for k, v in jload(row["dane"], {}).items() if k in ("planer", "audyt", "audyt_uzupelnic")}
    try:
        dane = K.extract(ctx, Path(row["karta"]), row["klient"])
        dane.update(keep)
        save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False), status="gotowy", blad="",
             klient=row["klient"] or dane.get("klient", ""))
    except Exception as e:
        dane = K.defaults(settings(ctx), row["klient"])
        dane.update(keep)
        save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False), status="gotowy",
             blad=f"Nie odczytałem karty automatycznie ({type(e).__name__}: {str(e)[:200]}) — uzupełnij pola ręcznie.")


_BUSY = set()


def kalk_form(dane):
    """Dane ubezpieczeń z formularza planu → pola formularza Kalkulatora (o0_imie, o0_dob…, budzet, p_warta…)."""
    u = dane.get("ubezp") or {}
    form = {"klient": dane.get("klient") or "", "budzet": str(u.get("budzet") or ""), "stale": u.get("stale") or ""}
    for n, o in enumerate((u.get("osoby") or [])[:4]):
        for k, v in o.items():
            form[f"o{n}_{k}"] = "" if v is None else str(v)
    for p in u.get("portale") or []:
        form[f"p_{p}"] = "on"
    return form


def start_insurance(ctx, pid, owner="", owner_name=""):
    """„Stwórz plan”: zlecenie w Kalkulatorze ubezpieczeń (portale liczą w tle), plan czeka i składa się sam."""
    k = kalkulacje_mod()
    if not k:
        raise ValueError("Kalkulator ubezpieczeń jest niedostępny — plan powstanie bez kalkulacji.")
    mod, kctx = k
    row = get(ctx, pid)
    dane = jload(row["dane"], {})
    kd = mod.parse_form(kalk_form(dane))
    kid = mod.new_job(kctx, kd, owner, owner_name)
    dane["kalkulacja_id"] = str(kid)
    save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False), status="liczy", blad="")
    return kid


def check_insurance(ctx):
    """Plany czekające na kalkulację: gdy Kalkulator skończy — plan składa się sam (z ubezpieczeniami albo bez, z opisem)."""
    with contextlib.closing(con(ctx)) as c:
        rows = [dict(r) for r in c.execute("SELECT id, dane, zmieniono FROM plany WHERE status='liczy'")]
    k = kalkulacje_mod()
    for r in rows:
        kid = jload(r["dane"], {}).get("kalkulacja_id")
        status = blad = ""
        if k and kid:
            mod, kctx = k
            with contextlib.suppress(Exception), contextlib.closing(mod.con(kctx)) as c:
                x = c.execute("SELECT status, blad FROM kalkulacje WHERE id=?", (int(kid),)).fetchone()
                status, blad = (x["status"], x["blad"]) if x else ("blad", "kalkulacja zniknęła")
        old = r["zmieniono"] < (dt.datetime.now() - dt.timedelta(hours=3)).isoformat(timespec="seconds")
        if status not in KALK_DONE and not old and k:
            continue
        try:
            generate(ctx, r["id"])
            if status != "gotowa":
                save(ctx, r["id"], blad=("Kalkulacja ubezpieczeń: " + (blad or status or "nie skończyła się w 3 godziny"))[:300]
                     + " — plan powstał z tym, co się policzyło.")
        except Exception as e:
            save(ctx, r["id"], status="blad", blad=f"Nie wygenerowałem prezentacji: {type(e).__name__}: {str(e)[:200]}")


def tick(ctx):
    """Karty czekające na odczyt — po jednej, w osobnym wątku (model lokalny potrafi liczyć minutę)."""
    with contextlib.suppress(Exception):
        check_insurance(ctx)
    with contextlib.suppress(Exception):
        refresh_owu_bg(ctx)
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


def refresh_owu_bg(ctx):
    """Raz w tygodniu: świeże OWU ze stron towarzystw (w tle, nie w testach)."""
    import os
    from . import owu as W
    if os.environ.get("SEBASTIAN_TESTY") == "1" or "owu" in _BUSY or not W.due(ctx):
        return
    _BUSY.add("owu")

    def run():
        try:
            W.update(ctx, log=lambda *_: None)
        finally:
            _BUSY.discard("owu")
    threading.Thread(target=run, name="plany-owu", daemon=True).start()


def generate(ctx, pid):
    from . import prezentacja as P
    row = get(ctx, pid)
    dane = jload(row["dane"], {})
    name = re.sub(r"[^\w\- ]+", "", row["klient"] or "Klient").strip().replace(" ", "_") or "Klient"
    out = folder(ctx, pid) / f"Plan_finansowy_{name}.pptx"
    ins = insurance_for(ctx, dane.get("kalkulacja_id"))
    P.build(ctx, out, dane, insurance=ins, offers=offers_for(ctx, dane), karta=card_image(ctx, pid, row["karta"]))
    st = settings(ctx)
    pl = P.planer(dane, st) if not row["wlasciciel"] else dict({"imie_nazwisko": row["wlasciciel_nazwa"], "licencja": "", "telefon": "",
                                                                "email": "", "effp": False}, **(dane.get("planer") or {}))
    from . import maile as ML
    from . import obliczenia as O
    info = {}
    try:
        info = ML.build(ctx, dane, pl, out, folder(ctx, pid), insurance=ins, kp=O.kpp(dane, st))
    except Exception as e:
        info = {"blad": f"{type(e).__name__}: {str(e)[:200]}"}
    dane = jload(get(ctx, pid)["dane"], {})
    dane["maile"] = info
    save(ctx, pid, plik=str(out), status="plan", blad="", dane=json.dumps(dane, ensure_ascii=False))
    with LOCK, contextlib.closing(con(ctx)) as c:
        c.execute("UPDATE plany SET powiadomiono=0 WHERE id=?", (int(pid),))
        c.commit()
    if not row["wlasciciel"]:
        notify_owner(ctx, pid)
    return out


def notify_text(klient, info, link=""):
    """Treść powiadomienia dla planera — ta sama w WhatsAppie (Andrzej) i mailu (adepci)."""
    t = (f"Twój plan „{klient}” jest stworzony — możesz prezentować.\n"
         "Po prezentacji pamiętaj, żeby wysłać klientowi dokładnie te dwa maile (pliki .eml przy planie: otwórz, sprawdź, wyślij):\n"
         "1) plan finansowy z podziękowaniem za rozmowę,\n2) kalkulacje i dokumenty (OWU, pozostałe wymagane).")
    if (info or {}).get("bez_adresu"):
        t += "\nUwaga: brak e-maila klienta — wpisz go w mailu przed wysłaniem."
    if (info or {}).get("braki"):
        t += "\nBrakuje OWU w bibliotece: " + ", ".join(info["braki"]) + "."
    return t + (f"\n{link}" if link else "")


def notify_owner(ctx, pid):
    """Plan Andrzeja: WhatsApp (adepci dostają mail z panelu Gwarantów)."""
    row = get(ctx, pid)
    with contextlib.suppress(Exception):
        ctx.send_text(notify_text(row["klient"], jload(row["dane"], {}).get("maile")), purpose="plan-gotowy")
    with LOCK, contextlib.closing(con(ctx)) as c:
        c.execute("UPDATE plany SET powiadomiono=1 WHERE id=?", (int(pid),))
        c.commit()


def pending_notices(ctx):
    """Plany adeptów czekające na powiadomienie (gwaranci → mail). Zwraca [(id, klient, wlasciciel, tekst)]."""
    with contextlib.closing(con(ctx)) as c:
        rows = c.execute("SELECT id, klient, wlasciciel, dane FROM plany WHERE powiadomiono=0 AND status='plan' AND wlasciciel!=''").fetchall()
    return [(r["id"], r["klient"], r["wlasciciel"], jload(r["dane"], {}).get("maile") or {}) for r in rows]


def mark_notified(ctx, pid):
    with LOCK, contextlib.closing(con(ctx)) as c:
        c.execute("UPDATE plany SET powiadomiono=1 WHERE id=?", (int(pid),))
        c.commit()


def card_image(ctx, pid, karta):
    """Pierwsza strona karty analizy jako obraz (slajd „Podział majątku”)."""
    if not karta or not Path(karta).is_file():
        return None
    png = folder(ctx, pid) / "karta_s1.png"
    if png.is_file() and png.stat().st_mtime >= Path(karta).stat().st_mtime:
        return str(png)
    with contextlib.suppress(Exception):
        import pymupdf as fitz
        fitz.open(str(karta))[0].get_pixmap(dpi=130).save(str(png))
        return str(png)
    return None


_POL = {}


def policies_busy(pid):
    return _POL.get(pid, 0)


def add_policies_bg(ctx, pid, files):
    """Kilka polis naraz — czytane po kolei w tle (lokalny model), strona planu pokazuje, ile zostało."""
    _POL[pid] = _POL.get(pid, 0) + len(files)

    def run():
        for data, name in files:
            try:
                add_policy(ctx, pid, data, name)
            except Exception as e:
                save(ctx, pid, blad=f"Polisa {name}: {type(e).__name__}: {str(e)[:150]}")
            finally:
                _POL[pid] = max(0, _POL.get(pid, 1) - 1)
    threading.Thread(target=run, name=f"plany-polisy-{pid}", daemon=True).start()


def add_policy(ctx, pid, data, name):
    """Polisa klienta do audytu: zapis pliku + opis lokalnym modelem (w tle wywołuje to panel)."""
    from . import audyt as A
    row = get(ctx, pid)
    d = folder(ctx, pid) / "polisy"
    d.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\- ]+", "_", Path(name).name)[:80] or "polisa.pdf"
    path = d / safe
    n = 1
    while path.exists():
        path = d / f"{Path(safe).stem}_{n}{Path(safe).suffix}"
        n += 1
    path.write_bytes(data)
    dane = jload(row["dane"], {})
    kontekst = ", ".join(f"{o.get('imie', '')} ({o.get('wiek') or '?'} l., {o.get('zawod') or 'zawód ?'})" for o in dane.get("osoby") or [])
    item = A.read(ctx, path, d / "obrazy", kontekst)
    dane = jload(get(ctx, pid)["dane"], {})
    dane.setdefault("audyt", []).append(item)
    save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
    return item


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
            return {"klient": r["klient"], "propozycje": jload(r["propozycje"], []), "dane": jload(r["dane"], {}),
                    "pliki": jload(r["pliki"], {})}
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


def cmd_pobierz_owu(ctx, args):
    """Najświeższe OWU i dokumenty ze stron towarzystw do biblioteki maili."""
    from . import owu as W
    r = W.update(ctx, only=(args[0] if args else None))
    print(f"Pobrane/zmienione: {r['pobrane']}, bez zmian: {r['bez_zmian']}, błędy: {len(r['bledy'])}")
    if r["bledy"]:
        print("Tych nie pobrałem (dodaj adres w panelu: Plany → Dokumenty do maili albo wgraj ręcznie):")
        for b in r["bledy"]:
            print("  • " + b)
    return 0


COMMANDS = {"status": cmd_status, "pobierz-owu": cmd_pobierz_owu}
