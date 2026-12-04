"""Porównania ubezpieczeń (Sebastian 2.37) — tylko w panelu Andrzeja.

Andrzej wrzuca polisę klienta → lokalny model wyciąga ryzyka i sumy → wgrane OWU dają karty produktów (limity, karencje,
wyłączenia) → do każdej firmy Sebastian wypisuje dane do kalkulatora → wyceny z kalkulatorów (PDF albo ręcznie) →
silnik składa warianty: z jednej firmy i „konstelacje” z kilku → „Wygląda na to, że możemy pokazać kontrofertę” →
PDF przewodni dla klienta + ZIP z załącznikami (OWU, wyceny).
Ciężka praca modelu dzieje się w tle (tick w usłudze WhatsApp): sprawy, wyceny i OWU czekają w kolejce.
Etap 2 (osobno, po nagraniu każdego portalu): Sebastian sam liczy w kalkulatorach. Nigdy nie wysyła wniosków.
"""
import contextlib, mimetypes, os, shutil, threading
from pathlib import Path

from . import ekstrakcja as E
from . import portale as PT
from . import raport as RP
from . import rdzen as R
from . import silnik as S


def con(ctx):
    return R.db(ctx.folder() / "porownania.sqlite3")


def asker(ctx, max_tokens=2500):
    return lambda prompt: ctx.ask(prompt, as_json=True, max_tokens=max_tokens, temperature=0.1)


def read_text(ctx, path):
    path = Path(path)
    if path.suffix.lower() in (".txt", ".md", ".csv"):
        return path.read_text(encoding="utf-8", errors="ignore")
    import learner as L
    with contextlib.suppress(Exception):
        L.bind(ctx.W.S)
    return L.extract_text(path, {"name": path.name, "mime": mimetypes.guess_type(path.name)[0] or ""}) or ""


def folder(ctx, kind, oid):
    p = ctx.folder() / kind / str(oid)
    p.mkdir(parents=True, exist_ok=True)
    return p


def save_upload(ctx, kind, oid, filename, data_or_path):
    dest = folder(ctx, kind, oid) / R.safe_name(filename)
    if isinstance(data_or_path, (str, Path)):
        shutil.copyfile(data_or_path, dest)
    else:
        data_or_path.save(str(dest))
    return dest


# ================================================================ sprawy, wyceny, OWU

def new_case(ctx, name, file=None, filename="", text=""):
    with contextlib.closing(con(ctx)) as c:
        cid = c.execute("INSERT INTO sprawy(utworzono,zmieniono,nazwa,status) VALUES(?,?,?,?)",
                        (R.stamp(), R.stamp(), (name or "Klient").strip()[:80], "czeka")).lastrowid
        if file is not None:
            p = save_upload(ctx, "sprawy", cid, filename or "polisa.pdf", file)
            c.execute("UPDATE sprawy SET polisa_plik=? WHERE id=?", (str(p), cid))
        if text.strip():
            c.execute("UPDATE sprawy SET tekst=? WHERE id=?", (R.mask(text)[:60000], cid))
            if R.age_from_pesel(text):
                c.execute("UPDATE sprawy SET dane=? WHERE id=?", (R.jdump({"wiek_z_pesel": R.age_from_pesel(text)}), cid))
        c.commit()
    return cid


def process_case(ctx, cid):
    with contextlib.closing(con(ctx)) as c:
        row = dict(c.execute("SELECT * FROM sprawy WHERE id=?", (cid,)).fetchone())
        text = row["tekst"] or ""
        try:
            age = R.jload(row["dane"], {}).get("wiek_z_pesel")
            if row["polisa_plik"] and not text:
                full = read_text(ctx, row["polisa_plik"])
                age = R.age_from_pesel(full)
                text = R.mask(full)
            if len(text.strip()) < 40:
                raise ValueError("Nie udało się odczytać tekstu polisy — wklej go albo wpisz ryzyka ręcznie.")
            data = E.policy(text, asker(ctx))
            if data["wiek"] is None:
                data["wiek"] = age
            if not data["ryzyka"]:
                raise ValueError("Model nie znalazł w polisie ryzyk z sumami — uzupełnij je ręcznie poniżej.")
            c.execute("UPDATE sprawy SET tekst=?, dane=?, status='do_sprawdzenia', blad='', zmieniono=? WHERE id=?",
                      (text[:60000], R.jdump(data), R.stamp(), cid))
        except Exception as e:
            c.execute("UPDATE sprawy SET tekst=?, status='do_sprawdzenia', blad=?, zmieniono=? WHERE id=?",
                      (text[:60000], str(e)[:300], R.stamp(), cid))
        c.commit()


def add_quote(ctx, cid, file=None, filename="", firma="", produkt="", skladniki=None):
    with contextlib.closing(con(ctx)) as c:
        qid = c.execute("INSERT INTO wyceny(sprawa,firma,produkt,status,dodano,skladniki,skladka) VALUES(?,?,?,?,?,?,?)",
                        (cid, firma.strip()[:80], produkt.strip()[:120], "gotowa" if skladniki else "czeka", R.stamp(),
                         R.jdump(skladniki or []), round(sum(float(s.get("skladka") or 0) for s in skladniki or []), 2))).lastrowid
        if file is not None:
            p = save_upload(ctx, "wyceny", qid, filename or "wycena.pdf", file)
            c.execute("UPDATE wyceny SET plik=? WHERE id=?", (str(p), qid))
        c.commit()
    return qid


def process_quote(ctx, qid):
    with contextlib.closing(con(ctx)) as c:
        q = dict(c.execute("SELECT * FROM wyceny WHERE id=?", (qid,)).fetchone())
        try:
            data = E.quote(read_text(ctx, q["plik"]), asker(ctx))
            if not data["skladniki"]:
                raise ValueError("Nie znalazłem składników z sumami i składkami — wpisz je ręcznie.")
            c.execute("UPDATE wyceny SET firma=?, produkt=?, skladniki=?, skladka=?, status='gotowa', blad='' WHERE id=?",
                      (q["firma"] or data["firma"], q["produkt"] or data["produkt"], R.jdump(data["skladniki"]), data["skladka"], qid))
        except Exception as e:
            c.execute("UPDATE wyceny SET status='blad', blad=? WHERE id=?", (str(e)[:300], qid))
        c.commit()


def add_product(ctx, firma, produkt, file, filename):
    with contextlib.closing(con(ctx)) as c:
        pid = c.execute("INSERT INTO produkty(firma,produkt,status,dodano) VALUES(?,?,?,?)",
                        (firma.strip()[:80], produkt.strip()[:120], "czeka", R.stamp())).lastrowid
        p = save_upload(ctx, "owu", pid, filename or "owu.pdf", file)
        c.execute("UPDATE produkty SET owu_plik=? WHERE id=?", (str(p), pid))
        c.commit()
    return pid


def process_product(ctx, pid):
    with contextlib.closing(con(ctx)) as c:
        p = dict(c.execute("SELECT * FROM produkty WHERE id=?", (pid,)).fetchone())
        try:
            text = read_text(ctx, p["owu_plik"])
            if len(text.strip()) < 200:
                raise ValueError("Nie udało się odczytać OWU (skan bez tekstu?).")
            card = E.owu(text, asker(ctx, 1800), p["firma"], p["produkt"])
            c.execute("UPDATE produkty SET karta=?, status='gotowy', blad='' WHERE id=?", (R.jdump(card), pid))
        except Exception as e:
            c.execute("UPDATE produkty SET status='blad', blad=? WHERE id=?", (str(e)[:300], pid))
        c.commit()


def cards(c):
    return {(r["firma"], r["produkt"]): R.jload(r["karta"], {}) for r in c.execute("SELECT * FROM produkty WHERE aktywny=1")}


def card_for(c, firma, produkt=""):
    rows = [dict(r) for r in c.execute("SELECT * FROM produkty WHERE aktywny=1 AND status='gotowy'")]
    f, p = R.plain(firma), R.plain(produkt)
    best = next((r for r in rows if R.plain(r["firma"]) == f and (not p or R.plain(r["produkt"]) == p)), None) or \
        next((r for r in rows if f and (f in R.plain(r["firma"]) or R.plain(r["firma"]) in f)), None)
    return best


def quotes_of(c, cid):
    out = []
    for r in c.execute("SELECT * FROM wyceny WHERE sprawa=? AND status='gotowa' ORDER BY id", (cid,)):
        q = dict(r)
        q["skladniki"] = R.jload(q["skladniki"], [])
        card = card_for(c, q["firma"], q["produkt"])
        risks = R.jload(card["karta"], {}).get("ryzyka", {}) if card else {}
        for s in q["skladniki"]:
            s.setdefault("suma_max", (risks.get(R.risk_code(s.get("ryzyko"))) or {}).get("suma_max") or 0)
        out.append(q)
    return out


def compute(ctx, cid, max_firms=None):
    st = ctx.settings()
    with contextlib.closing(con(ctx)) as c:
        case = R.jload(c.execute("SELECT dane FROM sprawy WHERE id=?", (cid,)).fetchone()["dane"], {})
        vs = S.variants(case, quotes_of(c, cid), max_firms=int(max_firms or st.get("max_firm", 3)), firm_penalty=float(st.get("kara_za_firme_zl", 5)))
        res = {"warianty": vs, "werdykt": S.verdict(case, vs[0] if vs else None), "policzono": R.stamp()}
        c.execute("UPDATE sprawy SET wynik=?, wybrany=?, status='policzona', zmieniono=? WHERE id=?", (R.jdump(res), 0 if vs else -1, R.stamp(), cid))
        c.commit()
    return res


def proposal(ctx, cid, which=None):
    st = ctx.settings()
    with contextlib.closing(con(ctx)) as c:
        row = dict(c.execute("SELECT * FROM sprawy WHERE id=?", (cid,)).fetchone())
        res = R.jload(row["wynik"], {})
        vs = res.get("warianty") or []
        k = row["wybrany"] if which is None else int(which)
        if not vs or not (0 <= k < len(vs)):
            raise ValueError("Najpierw policz warianty.")
        v = vs[k]
        att = []
        for q in c.execute("SELECT * FROM wyceny WHERE sprawa=?", (cid,)):
            if q["id"] in v["wyceny"] and q["plik"]:
                att.append((f"Wycena {q['firma']} {q['produkt']}", q["plik"]))
        for firma, produkt in {(u["firma"], u["produkt"]) for u in v["skladniki"]}:
            card = card_for(c, firma, produkt)
            if card and card["owu_plik"]:
                att.append((f"OWU {card['firma']} {card['produkt']}", card["owu_plik"]))
        pdf, zp = RP.build(R.jload(row["dane"], {}), v, [x for i, x in enumerate(vs) if i != k], cards(c), folder(ctx, "propozycje", cid),
                           client=row["nazwa"], advisor=st.get("doradca", ""), attachments=att)
        c.execute("UPDATE sprawy SET pdf=?, zip=?, wybrany=?, status='propozycja', zmieniono=? WHERE id=?", (str(pdf), str(zp), k, R.stamp(), cid))
        c.commit()
    return pdf, zp


# ================================================================ praca w tle

def work_once(ctx):
    with contextlib.closing(con(ctx)) as c:
        case = c.execute("SELECT id FROM sprawy WHERE status='czeka' ORDER BY id LIMIT 1").fetchone()
        quote = c.execute("SELECT id FROM wyceny WHERE status='czeka' ORDER BY id LIMIT 1").fetchone()
        prod = c.execute("SELECT id FROM produkty WHERE status='czeka' ORDER BY id LIMIT 1").fetchone()
    if case:
        process_case(ctx, case[0])
    elif quote:
        process_quote(ctx, quote[0])
    elif prod:
        process_product(ctx, prod[0])
    return bool(case or quote or prod)


START_WORKER = os.environ.get("SEBASTIAN_TESTY") != "1"      # testy: bez wątku, work_once wołane ręcznie
_W = {"thread": None}


def _loop(ctx):
    try:
        while work_once(ctx):                                     # model pracuje w osobnym wątku — WhatsApp się nie zatrzymuje
            pass
    except Exception as e:
        with contextlib.suppress(Exception):
            ctx.log.warning(f"Porównania: {type(e).__name__}: {e}")


def tick(ctx):
    if not START_WORKER:
        return
    t = _W["thread"]
    if t and t.is_alive():
        return
    with contextlib.closing(con(ctx)) as c:
        waiting = sum(c.execute(f"SELECT COUNT(*) FROM {t} WHERE status='czeka'").fetchone()[0] for t in ("sprawy", "wyceny", "produkty"))
    if waiting:
        _W["thread"] = threading.Thread(target=_loop, args=(ctx,), daemon=True, name="porownania")
        _W["thread"].start()


# ================================================================ polecenia w Terminalu

def cmd_status(ctx, args):
    with contextlib.closing(con(ctx)) as c:
        for t in ("sprawy", "wyceny", "produkty"):
            rows = c.execute(f"SELECT status, COUNT(*) FROM {t} GROUP BY status").fetchall()
            print(f"{t}: " + (", ".join(f"{r[0]} {r[1]}" for r in rows) or "brak"))
    return 0


def cmd_przetworz(ctx, args):
    n = int(args[0]) if args and args[0].isdigit() else 5
    done = 0
    while done < n and work_once(ctx):
        done += 1
    print(f"Przerobione: {done}.")
    return 0


def cmd_owu(ctx, args):
    if len(args) < 3:
        print('Użycie: owu <plik.pdf> "Firma" "Produkt"')
        return 1
    pid = add_product(ctx, args[1], args[2], Path(os.path.expanduser(args[0])), Path(args[0]).name)
    print(f"OWU dodane (nr {pid}) — karta produktu powstanie w tle (albo: przetworz).")
    return 0


# ================================================================ portale towarzystw (2.38)

def on_message(ctx, msg):
    """Kod z SMS-a, o który Sebastian poprosił przy logowaniu (np. Generali)."""
    if msg.get("kind") not in ("text", None):
        return None
    with contextlib.closing(con(ctx)) as c:
        if PT.take_code_reply(c, msg.get("text") or ""):
            return "✅ Kod przyjęty — loguję się."
    return None


def cmd_przygotuj(ctx, args):
    import subprocess, sys
    print("Instaluję Playwright (sterowanie przeglądarką)…")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "playwright>=1.45,<2"])
    if r.returncode:
        return r.returncode
    print("Pobieram przeglądarkę Chromium (zapasowa — najpierw używam Google Chrome, jeśli jest)…")
    return subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"]).returncode


def cmd_portale(ctx, args):
    with contextlib.closing(con(ctx)) as c:
        for p in PT.all_portals(c):
            hint = {"mail": f"kod z maila ({p['nadawca']})", "sms": "kod z SMS-a (zapytam na WhatsAppie)", "brak": "bez kodu"}[p["kod"]]
            print(f"{p['id']:<11} {p['nazwa']:<22} {hint:<36} hasło: {'jest' if PT.has_creds(p['id']) else 'BRAK'} · "
                  f"ostatnio: {p['status'] or '—'} {p['kiedy']} {p['komunikat'][:60]}")
    return 0


def cmd_portal_haslo(ctx, args):
    import getpass
    if not args:
        print("Użycie: portal-haslo <portal>   (np. portal-haslo warta)")
        return 1
    with contextlib.closing(con(ctx)) as c:
        p = PT.get(c, args[0])
    login = input(f"Login do {p['nazwa']}: ").strip()
    pw = getpass.getpass(f"Hasło do {p['nazwa']} (nie będzie widać znaków): ")
    if not (login and pw):
        print("Puste — nic nie zapisałem.")
        return 1
    PT.set_creds(p["id"], login, pw)
    print("Zapisane w Pęku kluczy macOS (nie w plikach Sebastiana). Sprawdź: zaloguj " + p["id"])
    return 0


def cmd_portal_dodaj(ctx, args):
    if len(args) < 3:
        print('Użycie: portal-dodaj <id> "Nazwa" https://adres [mail|sms|brak] [nadawca maila z kodem]')
        return 1
    with contextlib.closing(con(ctx)) as c:
        pid = PT.add(c, args[0], args[1], args[2], args[3] if len(args) > 3 else "brak", args[4] if len(args) > 4 else "")
    print(f"Portal {pid} zapisany. Teraz: portal-haslo {pid}")
    return 0


def cmd_zaloguj(ctx, args):
    if not args:
        print("Użycie: zaloguj <portal> [--widac]   albo: zaloguj wszystkie")
        return 1
    with contextlib.closing(con(ctx)) as c:
        ids = [p["id"] for p in PT.all_portals(c)] if args[0] == "wszystkie" else [args[0]]
        bad = 0
        for pid in ids:
            print(f"\n— {pid}")
            try:
                res = PT.run_login(ctx, c, pid, headless="--widac" not in args, log=lambda m: print("  " + m))
            except PT.LoginError as e:
                res = {"status": "blad", "komunikat": str(e), "zrzut": ""}
            print(("  ✅ " if res["status"] == "ok" else "  ❌ ") + res["komunikat"] + (f"\n  zrzut ekranu: {res['zrzut']}" if res.get("zrzut") else ""))
            bad += res["status"] != "ok"
    return 1 if bad else 0


def cmd_nagraj(ctx, args):
    """Loguje się, a potem otwiera przeglądarkę z nagrywaniem — przeklikaj kalkulator na kliencie testowym."""
    import subprocess, sys
    if not args:
        print("Użycie: nagraj <portal>")
        return 1
    out = ctx.folder() / "nagrania"
    out.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(con(ctx)) as c:
        res = PT.run_login(ctx, c, args[0], headless=True, log=lambda m: print("  " + m))
        if res["status"] != "ok":
            print("❌ " + res["komunikat"])
            return 1
        p = PT.get(c, args[0])
    state = ctx.folder() / "przegladarka" / f"{p['id']}_sesja.json"
    target = out / f"{p['id']}_{R.stamp().replace(' ', '_').replace(':', '')}.py"
    print("Otwieram przeglądarkę z nagrywaniem. Przeklikaj kalkulator do wyniku (klient testowy, np. Jan Testowy, 40 lat),"
          " NIE wysyłaj wniosku, potem zamknij okno.")
    cmd = [sys.executable, "-m", "playwright", "codegen", "--target", "python", "--load-storage", str(state), "-o", str(target),
           "--lang", "pl-PL", p["url"]]
    r = subprocess.run(cmd[:3] + ["--channel", "chrome"] + cmd[3:])
    if r.returncode:
        r = subprocess.run(cmd)
    print(f"Nagranie: {target}\nWyślij ten plik Claude'owi — zrobi z niego automat kalkulatora.")
    return r.returncode


def cmd_ratownik(ctx, args):
    """Co ratownik umie (podręcznik) i ostatnie raporty dla Claude."""
    from . import ratownik as RT
    rt = RT.make(ctx)
    book = rt.book()
    if not book:
        print("Podręcznik ratownika jest pusty — jeszcze nie musiał nic rozwiązywać.")
    for pid, steps in book.items():
        print(f"{pid}: {len(steps)} zapamiętanych ekranów")
        for sig, st in steps.items():
            print(f"   {sig}  {st['akcja']} „{st.get('etykieta', '')}” {st.get('wartosc') or ''}")
    reps = sorted((rt.folder / "raporty").glob("*.txt"))[-5:] if (rt.folder / "raporty").exists() else []
    if reps:
        print("\nOstatnie raporty (do wklejenia Claude'owi):")
        for r in reps:
            print("   " + str(r))
    print(f"\nModel lokalny: {'tak' if rt.ask else 'nie'} · podręcznik: {rt.book_path}")
    return 0


def cmd_ratownik_zapomnij(ctx, args):
    from . import ratownik as RT
    rt = RT.make(ctx)
    book = rt.book()
    if not args or args[0] not in book:
        print("Użycie: ratownik-zapomnij <portal>   (portale w podręczniku: " + (", ".join(book) or "brak") + ")")
        return 1
    book.pop(args[0])
    rt._save_book(book)
    print(f"Zapomniane kroki ratownika dla: {args[0]}")
    return 0


COMMANDS = {"status": cmd_status, "przetworz": cmd_przetworz, "owu": cmd_owu, "przygotuj": cmd_przygotuj, "portale": cmd_portale,
            "portal-haslo": cmd_portal_haslo, "portal-dodaj": cmd_portal_dodaj, "zaloguj": cmd_zaloguj, "nagraj": cmd_nagraj,
            "ratownik": cmd_ratownik, "ratownik-zapomnij": cmd_ratownik_zapomnij}
