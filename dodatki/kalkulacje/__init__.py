"""Kalkulacje ubezpieczeń (Sebastian 2.42) — tylko w panelu Andrzeja.

Jeden formularz o kliencie (osoby, daty urodzenia, zawód, kredyt, budżet) → Sebastian liczy składki w portalach
Vienna, Warta, Simplea i Leadenhall (skrypty Andrzeja), pobiera PDF-y kalkulacji, wycina z nich fragmenty i układa 3 warianty
z klocków Warta / Vie na Życie / Simplea / Leadenhall: Rozszerzony (nieco ponad budżet), Dopasowany (★) i Budżetowy.
Sumy (choroby, uszczerbek, życie + dodatkowe ryzyka) wpisuje planer z analizy; Leadenhall SquareLife dokłada życie. Slajdy PPTX w stylu „Audyt Ubezpieczeń”
(do zaimportowania w Google Prezentacjach).

Logowanie: hasła z Pęku kluczy i profile przeglądarki są wspólne z dodatkiem Porównania (portal-haslo, zaloguj).
Gdy hasła nie ma albo automat się nie zaloguje — Sebastian otwiera okno i czeka, aż zalogujesz się sam.
Bezpiecznik: skrypty tylko LICZĄ i drukują kalkulacje. Nie składają wniosków, nie zawierają umów, niczego nie wysyłają do klienta.
"""
import contextlib, json, os, shutil, threading, time, zipfile
from pathlib import Path

from . import dobor as D
from . import dymki as DY  # noqa: F401
from . import l4 as L4
from . import liczenie as L
from . import przegladarka as PB
from . import rdzen as R
from . import slajdy as SL
from . import wycinki as WY

START_WORKER = os.environ.get("SEBASTIAN_TESTY") != "1"
_W = {"thread": None}


def con(ctx):
    return R.db(ctx.folder() / "kalkulacje.sqlite3")


def settings(ctx):
    st = dict(ctx.settings())
    st["_folder"] = str(ctx.folder())
    return st


def urls(st):
    return {"warta": st.get("warta_url", ""), "vienna": st.get("vienna_url", ""), "simplea": st.get("simplea_url", ""),
            "leadenhall": st.get("leadenhall_url", "")}


def folder(ctx, kid, klient=""):
    base = ctx.folder() / "wyniki"
    found = sorted(base.glob(f"{kid:04d}_*")) if base.exists() else []
    if found:
        return found[0]
    p = base / f"{kid:04d}_{R.slug(klient)}"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ================================================================ nowa kalkulacja

def parse_form(form, dzis=None):
    """Słownik pól formularza (osoby jako o0_imie, o0_dob…) → dane kalkulacji. Rzuca ValueError z opisem dla człowieka."""
    people = []
    for n in range(6):
        row = {k: form.get(f"o{n}_{k}", "") for k in ("imie", "nazwisko", "dob", "zawod", "klasa", "lata", "kredyt", "simplea_id",
                                                      "warta_zawod", "warta_klasa", "lh_job", "lh_klasa", "cel_zycie",
                                                      "cel_pz", "cel_tu", "dodatkowe")}
        if not row["imie"].strip():
            continue
        p = R.osoba(row, dzis)
        if p:
            people.append(p)
    if not people:
        raise ValueError("Wpisz co najmniej jedną osobę (imię i datę urodzenia).")
    portals = [p for p in R.PORTALE if form.get(f"p_{p}")] or list(R.PORTALE)
    return {"klient": (form.get("klient") or people[0].get("nazwisko") or people[0]["imie"]).strip()[:80],
            "budzet": R.kwota(form.get("budzet")), "stale": R.pozycje(form.get("stale")), "osoby": people, "portale": portals}


def new_job(ctx, dane, owner="", owner_name=""):
    """owner — id osoby z panelu Gwarantów (asystent, np. Szymon); '' = Andrzej w swoim panelu."""
    with contextlib.closing(con(ctx)) as c:
        kid = c.execute("INSERT INTO kalkulacje(klient,dane,status,utworzono,zmieniono,wlasciciel,wlasciciel_nazwa) VALUES(?,?,?,?,?,?,?)",
                        (dane["klient"], json.dumps(dane, ensure_ascii=False), "czeka", R.stamp(), R.stamp(), owner, owner_name)).lastrowid
        c.commit()
    return kid


def _save(c, kid, **kw):
    kw["zmieniono"] = R.stamp()
    cols = ", ".join(f"{k}=?" for k in kw)
    vals = [json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for v in kw.values()]
    c.execute(f"UPDATE kalkulacje SET {cols} WHERE id=?", (*vals, kid))
    c.commit()


def _logger(c, kid):
    def log(m):
        line = f"{time.strftime('%H:%M:%S')} {m}"
        c.execute("UPDATE kalkulacje SET dziennik = substr(dziennik || ? || char(10), -20000) WHERE id=?", (line, kid))
        c.commit()
    return log


# ================================================================ liczenie

def outputs(ctx, c, kid, dane, wyniki, propozycje, pdfy, log):
    """Wycinki + slajdy + ZIP z tego, co już jest (bez przeglądarki)."""
    out = folder(ctx, kid, dane["klient"])
    crops = []
    for portal, per in (pdfy or {}).items():
        if portal.startswith("_"):
            continue
        for i, files in per.items():
            for key, pdf in files.items():
                if not Path(pdf).exists():
                    continue
                try:
                    png = WY.crop(portal, pdf, out / "wycinki" / (Path(pdf).stem + ".png"), int(settings(ctx).get("warta_dol", 895)))
                    if png:
                        crops.append(((portal, i, key), png))
                except Exception as e:
                    log(f"wycinek {Path(pdf).name}: {str(e)[:120]}")
    used = {(l["portal"], str(l["osoba"]), D.key(l)) for p in propozycje for l in p["linie"]}
    crops = [x for x in crops if x[0] in used]
    order = {k: n for n, k in enumerate(("warta", "simplea", "vienna"))}
    crops.sort(key=lambda x: (order.get(x[0][0], 9), int(x[0][1])))
    pptx = out / f"Slajdy_{R.slug(dane['klient'])}.pptx"
    SL.build(pptx, dane, propozycje, wyniki, crops, settings(ctx).get("doradca", ""))
    zpath = out / f"Kalkulacje_{R.slug(dane['klient'])}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(pptx, pptx.name)
        for f in sorted((out / "pdf").glob("*.pdf")) if (out / "pdf").exists() else []:
            z.write(f, "PDF/" + f.name)
        for _, png in crops:
            z.write(png, "wycinki/" + Path(png).name)
        z.writestr("wyniki.json", json.dumps({"propozycje": propozycje, "wyniki": wyniki}, ensure_ascii=False, indent=1, default=str))
    log(f"Slajdy: {pptx.name} ({len(crops)} wycinków), paczka: {zpath.name}")
    return {"pptx": str(pptx), "zip": str(zpath), "wycinki": [str(p) for _, p in crops]}


def run(ctx, kid, driver=None, log_print=False):
    """Pełne liczenie jednej kalkulacji. driver — fabryka przeglądarki (testy podają atrapę)."""
    st = settings(ctx)
    with contextlib.closing(con(ctx)) as c:
        row = c.execute("SELECT * FROM kalkulacje WHERE id=?", (kid,)).fetchone()
        if not row:
            raise ValueError(f"Nie ma kalkulacji nr {kid}.")
        dane = R.jload(row["dane"], {})
        _save(c, kid, status="liczy", blad="", dziennik="")
        log0 = _logger(c, kid)
        log = (lambda m: (print("  " + m), log0(m))) if log_print else log0
        try:
            make = driver or (lambda: PB.Driver(ctx, urls(st), visible=bool(st.get("okno_przegladarki", True)), log=log))
            out = folder(ctx, kid, dane["klient"])
            with make() as drv:
                wyniki = L.grid_pass(drv, st, dane["osoby"], dane.get("portale") or list(R.PORTALE), log)
                _save(c, kid, wyniki=wyniki)
                props = D.build(dane, wyniki, st)
                _save(c, kid, propozycje=props)
                pdfy = L.pdf_pass(drv, st, dane["osoby"], D.chosen(props), out / "pdf", log)
            files = outputs(ctx, c, kid, dane, wyniki, props, pdfy, log)
            files["pdfy"] = pdfy
            bad = [p for p, r in wyniki.items() if r.get("status") != "ok"]
            _save(c, kid, pliki=files, status="gotowa" if not bad else "czesciowo",
                  blad=("Nie policzyłem: " + ", ".join(R.PORTALE[p] for p in bad)) if bad else "")
            best = next((p for p in props if p["najlepsza"]), None)
            if best:
                kto = row["wlasciciel_nazwa"] if "wlasciciel_nazwa" in row.keys() else ""
                msg = (f"🧮 Kalkulacje — {dane['klient']}{f' (zlecił(a): {kto})' if kto else ''}: rekomenduję wariant {best['wariant']} "
                       f"({best['nazwa']}) za {R.money(best['suma'])}/mies."
                       + (f" Nie policzyłem: {', '.join(bad)}." if bad else "") + " Slajdy: panel → Kalkulacje.")
                with contextlib.suppress(Exception):
                    if not log_print:
                        ctx.send_text(msg, "kalkulacje")
            return props
        except Exception as e:
            msg = str(e) if isinstance(e, (PB.PortalError, ValueError)) else f"{type(e).__name__}: {str(e)[:300]}"
            log(f"❌ {msg}")
            _save(c, kid, status="blad", blad=msg[:500])
            raise


def recompute(ctx, kid):
    """Nowy budżet / stałe koszty → nowe propozycje i slajdy bez ponownego liczenia w portalach."""
    st = settings(ctx)
    with contextlib.closing(con(ctx)) as c:
        row = c.execute("SELECT * FROM kalkulacje WHERE id=?", (kid,)).fetchone()
        dane, wyniki, files = R.jload(row["dane"], {}), R.jload(row["wyniki"], {}), R.jload(row["pliki"], {})
        props = D.build(dane, wyniki, st)
        new = outputs(ctx, c, kid, dane, wyniki, props, files.get("pdfy", {}), _logger(c, kid))
        new["pdfy"] = files.get("pdfy", {})
        _save(c, kid, propozycje=props, pliki=new)
        return props


def cleanup(ctx, days=90):
    """2.45.17: kalkulacje asystentów (z panelu Gwarantów) usuwam po `days` dniach — razem z PDF-ami i slajdami (RODO).
    Kalkulacje Andrzeja z jego panelu zostają."""
    limit = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - days * 86400))
    gone = 0
    with contextlib.closing(con(ctx)) as c:
        for r in c.execute("SELECT id, klient FROM kalkulacje WHERE COALESCE(wlasciciel,'')!='' AND utworzono < ? AND status!='liczy'",
                           (limit,)).fetchall():
            with contextlib.suppress(Exception):
                shutil.rmtree(folder(ctx, r["id"], r["klient"]), ignore_errors=True)
            c.execute("DELETE FROM kalkulacje WHERE id=?", (r["id"],))
            gone += 1
        c.commit()
    return gone


def _loop(ctx):
    while True:
        with contextlib.closing(con(ctx)) as c:
            r = c.execute("SELECT id FROM kalkulacje WHERE status='czeka' ORDER BY id LIMIT 1").fetchone()
        if not r:
            return
        with contextlib.suppress(Exception):
            run(ctx, r["id"])


def tick(ctx):
    if not START_WORKER:
        return
    if time.time() - _W.get("sprzatanie", 0) > 3600:
        _W["sprzatanie"] = time.time()
        with contextlib.suppress(Exception):
            cleanup(ctx, int(settings(ctx).get("asystenci_dni", 90)))
    t = _W["thread"]
    if t and t.is_alive():
        return
    with contextlib.closing(con(ctx)) as c:
        c.execute("UPDATE kalkulacje SET status='czeka' WHERE status='liczy' AND zmieniono < ?",
                  (time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 3 * 3600)),))
        c.commit()
        waiting = c.execute("SELECT COUNT(*) FROM kalkulacje WHERE status='czeka'").fetchone()[0]
    if waiting:
        _W["thread"] = threading.Thread(target=_loop, args=(ctx,), daemon=True, name="kalkulacje")
        _W["thread"].start()


# ================================================================ Terminal

def cmd_status(ctx, args):
    st = settings(ctx)
    print("Portale (adres strony kalkulatora):")
    for p, u in urls(st).items():
        print(f"  {p:<11} {u or 'BRAK — uzupełnij w panelu: Kalkulacje → Ustawienia portali'}")
    print(f"  Simplea — kalkulacja-szablon: {st.get('simplea_szablon') or 'BRAK'}")
    with contextlib.closing(con(ctx)) as c:
        for r in c.execute("SELECT id, klient, status, zmieniono, blad FROM kalkulacje ORDER BY id DESC LIMIT 10"):
            print(f"  nr {r['id']:<4} {r['klient']:<24} {r['status']:<10} {r['zmieniono']} {r['blad'][:60]}")
    return 0


def cmd_licz(ctx, args):
    """Liczy od razu w Terminalu (z widocznym oknem): licz <nr>  albo  licz ostatnia."""
    with contextlib.closing(con(ctx)) as c:
        if args and args[0].isdigit():
            kid = int(args[0])
        else:
            r = c.execute("SELECT id FROM kalkulacje ORDER BY id DESC LIMIT 1").fetchone()
            if not r:
                print("Nie ma jeszcze kalkulacji — dodaj ją w panelu (Kalkulacje → Nowa).")
                return 1
            kid = r["id"]
    try:
        props = run(ctx, kid, log_print=True)
    except Exception as e:
        print(f"❌ {e}")
        return 1
    for p in props:
        print(f"{'★' if p['najlepsza'] else ' '} {p['wariant']:<11} {p['nazwa']}: {R.money(p['suma'])}, ochrona {p['procent']}%"
              + ("" if p["miesci"] else " (ponad budżet)"))
    return 0


def cmd_sprawdz(ctx, args):
    """Otwiera portal, loguje się i sprawdza, czy skrypt kalkulatora działa: sprawdz warta|vienna|simplea|leadenhall."""
    pid = (args or [""])[0]
    if pid not in R.PORTALE:
        print("Użycie: sprawdz warta | vienna | simplea | leadenhall")
        return 1
    st = settings(ctx)
    test = R.osoba({"imie": "Jan", "nazwisko": "Testowy", "dob": "1985-06-15", "zawod": "pracownik biurowy", "klasa": "1", "lata": "15",
                    "cel_zycie": "100000", "cel_pz": "50000", "cel_tu": "30000"})
    for k in ("poziomy_zycie", "poziomy_pz", "poziomy_tu", "poziomy_lh"):
        st[k] = "100"                                    # jeden wariant — szybka próba
    try:
        with PB.Driver(ctx, urls(st), visible=True, log=print) as drv:
            res = L.RUN[pid](drv, st, [test], print)
        print("✅ działa:", json.dumps(res, ensure_ascii=False, default=str)[:600])
        return 0
    except Exception as e:
        print(f"❌ {e}")
        return 1


def cmd_vienna_katalog(ctx, args):
    """2.59: umowy dodatkowe Vie na Życie z rider-setup Salsy — kody, nazwy, warianty i limity sum (osoba testowa, nic nie liczy).
    Opcjonalnie: data urodzenia RRRR-MM-DD."""
    dob = (args or ["1990-01-01"])[0]
    st = settings(ctx)
    try:
        with PB.Driver(ctx, urls(st), visible=True, log=print) as drv:
            drv.open("vienna")
            res = drv.call("vkatalog", dob) or {}
        if res.get("err"):
            print(f"❌ rider-setup: {res.get('info')}")
            return 1
        kat = res.get("katalog") or []
        print(f"Umowy dodatkowe Vie na Życie (rider-setup, data urodzenia {dob}):")
        for line in L.katalog_txt(kat):
            print("  " + line)
        print()
        try:
            v = L.pz_resolve(kat, st)
            print(f"Poważne zachorowanie → {v['kod']} = {v['nazwa']} ({v['powod']}) — BEZ nowotworu")
        except Exception as e:
            print(f"⚠ {e}")
        try:
            nz = L.nz_resolve(kat, st)
            print(f"Nowotwór → umowa {nz['kod']}, wariant {nz['wariant']}" + (f" ({nz['wariant_nazwa']})" if nz.get("wariant_nazwa") else "")
                  + f" — {nz['powod']}"
                  + (f", limity: {nz['limity']}" if nz.get("limity") else ""))
        except Exception as e:
            print(f"⚠ {e}")
        return 0
    except Exception as e:
        print(f"❌ {e}")
        return 1


def cmd_nagraj_kpp(ctx, args):
    """2.54: nagranie rozmowy kalkulatora Salsy z serwerem Vienny przy liczeniu Kapitalnej Przyszłości Pro (do automatu KPP).
    Tylko zapis zapytań i odpowiedzi kalkulatora — bez haseł i ciasteczek. Klient testowy, NIE składaj wniosku."""
    import json as _json
    out = ctx.folder() / "nagrania"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"salsa_kpp_{time.strftime('%Y%m%d_%H%M')}.json"
    calls = []

    def on_response(resp):
        try:
            url = resp.url
            if "/salsa/api/" not in url:
                return
            req = resp.request
            body = req.post_data or ""
            try:
                data = resp.json() if "json" in (resp.headers.get("content-type") or "") else (resp.text()[:2000] if resp.status >= 400 else "")
            except Exception:
                data = ""
            calls.append({"metoda": req.method, "url": url.split("viennalife.pl")[-1], "status": resp.status,
                          "zapytanie": _json.loads(body) if body.startswith(("{", "[")) else body[:3000], "odpowiedz": data})
        except Exception:
            pass

    print("Otwieram Salsę (zaloguję się hasłem z Pęku kluczy albo poczekam, aż się zalogujesz).")
    with PB.Driver(ctx, urls(settings(ctx)), visible=True) as drv:
        drv.open("vienna")
        page = drv.pages["vienna"]
        page.on("response", on_response)
        print("\nW tym oknie przelicz KPP jak na nagraniu: Kapitalna Przyszłość Pro → data urodzenia TESTOWA (np. 01-01-1990) → zawód →")
        print("okres → IKE i IKZE → składka (np. 800) → strategia dynamiczna → Generuj ofertę → Pobierz.")
        print("Nie składaj wniosku. Gdy skończysz — po prostu ZAMKNIJ okno przeglądarki.\n")
        end = time.time() + 30 * 60
        while time.time() < end:
            try:
                if page.is_closed():
                    break
                page.wait_for_timeout(1000)
            except Exception:
                break
            print(f"\r  nagrane zapytania kalkulatora: {len(calls)}", end="", flush=True)
    target.write_text(_json.dumps(calls, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"\n\nNagranie: {target}  ({len(calls)} zapytań)\nWyślij ten plik Claude'owi — zrobi z niego automat liczenia KPP w Salsie.")
    return 0


def cmd_l4(ctx, args):
    """2.56: prywatne L4 w Leadenhallu (utrata dochodu) — pyta o osobę i kwotę, liczy, robi PDF z dymkami. „l4 pdf <plik.json>” — sam PDF."""
    try:
        return L4.cmd(ctx, args, settings, urls, PB)
    except (KeyboardInterrupt, EOFError):
        print("\nPrzerwane.")
        return 1
    except Exception as e:
        print(f"❌ {e}")
        return 1


COMMANDS = {"status": cmd_status, "licz": cmd_licz, "sprawdz": cmd_sprawdz, "nagraj-kpp": cmd_nagraj_kpp, "vienna-katalog": cmd_vienna_katalog, "l4": cmd_l4}
