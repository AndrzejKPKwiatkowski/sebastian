"""Dodatek Rekrutacja (Sebastian 2.8).

Osobny panel dla Agi w sieci Tailscale: baza faktów z CV, dopasowane CV i list motywacyjny z kontrolą prawdy,
wysyłka mailem po zatwierdzeniu, raport wieczorny. Panel i praca w tle działają jako własna usługa
(pl.sebastian.rekrutacja), żeby nie blokować pętli WhatsAppa.

    python sebastian.py dodatek rekrutacja usluga instaluj     # panel i praca w tle, start po zalogowaniu do Maca
    python sebastian.py dodatek rekrutacja adres               # adres panelu i link pierwszego uruchomienia
"""
import contextlib, os, plistlib, secrets, subprocess, sys
from pathlib import Path

from . import rdzen as R

LABEL = "pl.sebastian.rekrutacja"


def _plist():
    return Path.home() / "Library" / "LaunchAgents" / (LABEL + ".plist")


def _root():
    return Path(__file__).resolve().parents[2]


def _token(ctx, new=False):
    """Jednorazowy link do ustawienia hasła: istnieje, dopóki hasło nie jest ustawione (albo po poleceniu haslo)."""
    with R.db(ctx) as c:
        tok = R.meta_get(c, "token_startowy")
        if new or (not tok and not R.meta_get(c, "haslo")):
            tok = secrets.token_urlsafe(18)
            R.meta_set(c, "token_startowy", tok)
        return tok


def cmd_start(ctx, args):
    from . import panel
    panel.serve(ctx)
    return 0


def cmd_usluga(ctx, args):
    action = (args[0] if args else "status").lower()
    if sys.platform != "darwin":
        print("Usługę w tle instaluje się na Macu. Do prób: python sebastian.py dodatek rekrutacja start")
        return 1
    uid, path = str(os.getuid()), _plist()
    if action in ("instaluj", "usun", "usuń"):
        subprocess.run(["launchctl", "bootout", "gui/" + uid, str(path)], capture_output=True)
        if action != "instaluj":
            path.unlink(missing_ok=True)
            print("Usługa Rekrutacja wyłączona. Dane zostają w data/dodatki/rekrutacja/.")
            return 0
        root, data = _root(), ctx.folder().parents[1]
        (data / "logs").mkdir(exist_ok=True)
        py = root / ".venv" / "bin" / "python"
        job = {"Label": LABEL, "ProgramArguments": [str(py if py.exists() else sys.executable), str(root / "sebastian.py"), "dodatek", "rekrutacja", "start"],
               "WorkingDirectory": str(root), "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 20,
               "EnvironmentVariables": {"SEBASTIAN_DATA": str(data), "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
               "StandardOutPath": str(data / "logs" / "rekrutacja.log"), "StandardErrorPath": str(data / "logs" / "rekrutacja.err")}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(job))
        subprocess.run(["launchctl", "bootstrap", "gui/" + uid, str(path)], check=True)
        print("Usługa Rekrutacja działa i będzie startować po zalogowaniu do Maca.")
        return cmd_adres(ctx, [])
    r = subprocess.run(["launchctl", "print", f"gui/{uid}/{LABEL}"], capture_output=True, text=True)
    print("Usługa: " + ("działa" if r.returncode == 0 and "state = running" in r.stdout else
                         "zainstalowana, ale nie działa — zobacz data/logs/rekrutacja.err" if r.returncode == 0 else "nie jest zainstalowana"))
    return 0


def cmd_adres(ctx, args):
    from . import panel
    st = ctx.settings()
    ip = panel.tailscale_ip() if st.get("nasluch") == "tailscale" else ""
    name = panel.tailscale_name() if ip else ""
    base = f"http://{name or ip or '127.0.0.1'}:{int(st.get('port', 8790))}"
    print(f"Panel Rekrutacja:   {base}")
    if not ip and st.get("nasluch") == "tailscale":
        print("  (Tailscale na tym Macu nie odpowiada — włącz go, a potem: python sebastian.py dodatek rekrutacja usluga instaluj)")
    tok = _token(ctx)
    if tok:
        print(f"Pierwsze wejście:   {base}/start/{tok}")
        print("  Ten link wyślij Adze. Działa raz: Aga ustawia na nim własne hasło i przechodzi przez powitanie.")
    else:
        print("Hasło jest już ustawione. Nowy link do zmiany hasła: python sebastian.py dodatek rekrutacja haslo")
    return 0


def cmd_haslo(ctx, args):
    _token(ctx, new=True)
    print("Przygotowałem nowy jednorazowy link do ustawienia hasła (stare hasło działa, dopóki Aga nie ustawi nowego).")
    return cmd_adres(ctx, [])


def cmd_status(ctx, args):
    with R.db(ctx) as c:
        me, seb = R.mailboxes(c)
        step = R.meta_get(c, "onboarding", "1")
        print("Pierwsze uruchomienie: " + ("zakończone" if step == "gotowe" else f"krok {step} z 8"))
        print(f"Skrzynka Agi:        {me or '— niepodłączona'}" + ("" if not me or R.secret(ctx, 'aga') else "  (brak hasła w pęku kluczy!)"))
        print(f"Skrzynka Sebastiana: {seb or '— niepodłączona (raport pójdzie ze skrzynki Agi)'}")
        rows = c.execute("SELECT status, COUNT(*) n FROM aplikacje GROUP BY status ORDER BY n DESC").fetchall()
        print("Aplikacje: " + (", ".join(f"{R.STATUS.get(r['status'], r['status'])}: {r['n']}" for r in rows) or "brak"))
        print(f"Adres panelu: {R.meta_get(c, 'adres_panelu') or '— usługa jeszcze nie startowała'}")
    st = ctx.settings()
    print(f"Wysyłka: {'WSTRZYMANA' if st.get('wstrzymane') else 'włączona'}, {st.get('godziny')}, limit {st.get('limit_dzienny')} dziennie, raport {st.get('raport')}")
    return 0


def cmd_ustawienia(ctx, args):
    for k, v in ctx.settings().items():
        print(f"{k} = {v}")
    return 0


def cmd_ustaw(ctx, args):
    if len(args) < 2:
        print("Użycie: python sebastian.py dodatek rekrutacja ustaw KLUCZ WARTOŚĆ")
        return 1
    try:
        print(f"{args[0]} = {ctx.set_setting(args[0], ' '.join(args[1:]))}")
    except Exception as e:
        print(e)
        return 1
    if args[0] in ("port", "nasluch", "dodatkowy_host"):
        print("Zadziała po przeładowaniu: python sebastian.py dodatek rekrutacja usluga instaluj")
    return 0


def cmd_szukaj(ctx, args):
    from . import zrodla as Z
    with R.db(ctx) as c:
        Z.seed(c, ctx)
        c.execute("UPDATE zrodla SET sprawdzono=''")
        c.commit()
    n = Z.discover(ctx, max_new=int(args[0]) if args and args[0].isdigit() else 40)
    print(f"Nowe oferty w kolejce: {n}")
    with R.db(ctx) as c:
        for r in c.execute("SELECT * FROM zrodla ORDER BY id"):
            print(f"  {'✓' if r['wlaczone'] else '·'} {r['nazwa'] or r['url']}: {r['wynik'] or '—'}")
    return 0


def cmd_skrzynka(ctx, args):
    from . import odpowiedzi as A
    print(f"Nowe wiadomości od pracodawców: {A.check_inbox(ctx)}")
    return 0


def cmd_raport(ctx, args):
    from . import panel
    print("Raport wysłany." if panel.evening_report(ctx, force=True) else "Raport nie wyszedł — sprawdź skrzynki (status).")
    return 0


def cmd_uzupelnij(ctx, args):
    """Scala zatwierdzone uzupełnienia (JSON) z bazą faktów. Niczego nie usuwa poza tym, co plik wprost wskazuje."""
    import json
    from pathlib import Path
    if not args:
        print("Użycie: python sebastian.py dodatek rekrutacja uzupelnij PLIK.json")
        return 1
    patch = json.loads(Path(args[0]).expanduser().read_text(encoding="utf-8"))
    print(apply_patch(ctx, patch))
    return 0


def apply_patch(ctx, patch):
    if isinstance(patch.get("czesci"), list):                          # 2.22: części z numerem — każda wgrywa się tylko raz
        done, out = R.load_facts(ctx).get("wgrane_uzupelnienia", []), []
        for part in patch["czesci"]:
            pid = str(part.get("id") or "")
            if pid and pid in done:
                continue
            out.append(apply_patch(ctx, {k: v for k, v in part.items() if k != "id"}))
            if pid:
                f = R.load_facts(ctx)
                f["wgrane_uzupelnienia"] = list(dict.fromkeys(f.get("wgrane_uzupelnienia", []) + [pid]))
                R.save_facts(ctx, f)
                done = f["wgrane_uzupelnienia"]
        return "\n".join(out) or "Baza faktów: dodane 0 (wszystko było już wgrane)."
    f = R.load_facts(ctx)
    n = R.norm
    added = 0
    flat = lambda lst: [x["tekst"] if isinstance(x, dict) else x for x in lst]

    def add_list(key, items):
        nonlocal added
        cur = flat(f[key])
        for t in items:
            if n(t) not in {n(x) for x in cur}:
                cur.append(t)
                added += 1
        f[key] = cur

    for key in ("profil", "umiejetnosci", "kursy", "jezyki", "cechy"):
        add_list(key, patch.get(key, []))
    if patch.get("cechy_usun"):                                          # 2.25
        f["cechy"] = [x for x in flat(f.get("cechy", [])) if not any(n(u) == n(x) for u in patch["cechy_usun"])]
        added += 1
    kursy = flat(f["kursy"])
    for rule in patch.get("kursy_zmien", []):
        kursy = [rule["na"] if n(rule["zawiera"]) in n(k) else k for k in kursy]
    kursy = [k for k in kursy if not any(n(x) in n(k) for x in patch.get("kursy_usun", []))]
    f["kursy"] = list(dict.fromkeys(kursy))
    jobs = [dict(j, punkty=flat(j["punkty"])) for j in f["doswiadczenie"]]
    for s in patch.get("stanowiska", []):
        if not any(n(j["stanowisko"]) == n(s["stanowisko"]) and n(j.get("firma", "")) == n(s.get("firma", "")) for j in jobs):
            jobs.append(dict(s))
            added += 1
    for p in patch.get("punkty", []):
        j = next((j for j in jobs if (p.get("firma") and n(p["firma"]) in n(j.get("firma", ""))) or
                  (p.get("stanowisko") and n(p["stanowisko"]) == n(j["stanowisko"]))), None)
        if j is not None and n(p["tekst"]) not in {n(x) for x in j["punkty"]}:
            j["punkty"].append(p["tekst"])
            added += 1
    for s in patch.get("punkty_zastap", []):                            # 2.22: nowa lista punktów do CV dla stanowiska (opisy do listów zostają)
        keys = [n(k) for k in s.get("szukaj", [])]
        j = next((j for j in jobs if any(k and k in n(j["stanowisko"] + " " + j.get("firma", "")) for k in keys)), None)
        if j is not None:
            j["punkty"] = list(dict.fromkeys(s["punkty"]))
            added += 1
    for rule in patch.get("punkty_zmien", []):                           # doprecyzowanie istniejącego punktu (np. z liczbą)
        j = next((j for j in jobs if n(rule["firma"]) in n(j.get("firma", ""))), None)
        if j is not None:
            hit = [i for i, x in enumerate(j["punkty"]) if n(rule["zawiera"]) in n(x)]
            if hit and n(rule["na"]) not in {n(x) for x in j["punkty"]}:
                j["punkty"][hit[0]] = rule["na"]
                added += 1
    for rule in patch.get("szczegoly_zmien", []):                        # 2.25: dłuższe opisy do listów
        j = next((j for j in jobs if n(rule["firma"]) in n(j.get("firma", ""))), None)
        if j is not None and j.get("szczegoly"):
            j["szczegoly"] = [rule["na"] if n(rule["zawiera"]) in n(x) else x for x in j["szczegoly"]]
            added += 1
    pools = []
    for s in patch.get("stanowiska_pule", []):                          # 2.18: pełna lista punktów do CV + dłuższe opisy do listów
        keys = [n(k) for k in s.get("szukaj", [])]
        j = next((j for j in jobs if any(k and k in n(j["stanowisko"] + " " + j.get("firma", "")) for k in keys)), None)
        if j is None:
            j = {"stanowisko": s["stanowisko"], "firma": s.get("firma", ""), "miejsce": "", "od": "", "do": "", "punkty": []}
            if s.get("opcjonalne"):
                j["opcjonalne"] = True
            jobs.append(j)
            pools.append(f"dodane stanowisko: {s['stanowisko']} (uzupełnij daty w Ustawieniach)")
        elif j.get("szczegoly") and s.get("tylko_raz"):                   # już wgrane wcześniej — nie nadpisuję poprawek Agi
            continue
        else:
            pools.append(f"{s['stanowisko']}: {len(s['punkty'])} punktów do wyboru")
        j["stanowisko"], j["firma"] = s["stanowisko"], s.get("firma", j.get("firma", ""))
        j["punkty"] = list(dict.fromkeys(s["punkty"]))
        j["szczegoly"] = list(s.get("szczegoly", []))
        added += 1
    if patch.get("profil_wzory") and not (patch.get("tylko_raz") and f.get("profil_wzory")):
        f["profil_wzory"] = list(dict.fromkeys(patch["profil_wzory"]))
        added += 1
    for t in patch.get("profil_wzory_dodaj", []):                      # 2.19: kolejne wzory Agi, bez dublowania
        cur = f.get("profil_wzory") or []
        if n(t) not in {n(x) for x in cur}:
            f["profil_wzory"] = cur + [t]
            added += 1
    for k in patch.get("kursy_jesli_brak", []):
        if not any(n(k["zawiera"]) in n(x if isinstance(x, str) else x["tekst"]) for x in f["kursy"]):
            f["kursy"] = flat(f["kursy"]) + [k["tekst"]]
            added += 1
    f["doswiadczenie"] = jobs
    tools = [{"nazwa": t["nazwa"], "poziom": t["poziom"]} for t in f["narzedzia"]]
    tools = [t for t in tools if not any(n(x) in n(t["nazwa"]) for x in patch.get("narzedzia_usun", []))]
    for old_name, new_name in (patch.get("narzedzia_zmien") or {}).items():       # 2.34: zmiana nazwy (np. MS Office → Pakiet Microsoft Office)
        for t in tools:
            if n(t["nazwa"]) == n(old_name) and not any(n(x["nazwa"]) == n(new_name) for x in tools):
                t["nazwa"] = new_name
                added += 1
    for t in patch.get("narzedzia", []):
        cur = next((x for x in tools if n(x["nazwa"]) == n(t["nazwa"])), None)
        if cur:
            cur["poziom"] = t.get("poziom") or cur["poziom"]
        else:
            tools.append({"nazwa": t["nazwa"], "poziom": t.get("poziom", "")})
            added += 1
    f["narzedzia"] = tools
    crit = f["kryteria"]
    crit["nie_chce"] = list(dict.fromkeys(crit.get("nie_chce", []) + patch.get("nie_chce", [])))
    for k, v in (patch.get("osoba") or {}).items():
        f["osoba"][k] = v
    for k, v in (patch.get("warunki") or {}).items():
        f["warunki"][k] = v
    for k, v in (patch.get("ustawienia") or {}).items():
        ctx.set_setting(k, v)
    defaults = {"dojazd_skad": "Kraków", "dojazd_max_komunikacja": 60, "dojazd_max_samochod": 50}
    for k, v in (patch.get("ustawienia_jesli_domyslne") or {}).items():  # nie nadpisuję tego, co Aga zmieniła sama
        cur = ctx.settings().get(k)
        if cur in (None, "", defaults.get(k)):
            ctx.set_setting(k, v)
    if pools:                                                           # kopia faktów przed dużą zmianą
        import shutil, time as _t
        with contextlib.suppress(Exception):
            shutil.copy(R.facts_path(ctx), R.facts_path(ctx).with_name(f"fakty.kopia-{_t.strftime('%Y%m%d-%H%M%S')}.json"))
    R.save_facts(ctx, f)
    hist = 0
    with R.db(ctx) as c:
        for h in patch.get("historia", []):
            if R.find_duplicate(c, h["firma"], h.get("stanowisko", ""), zrodlo="oferta"):
                continue
            now = R.stamp(ctx)
            cur = c.execute("INSERT INTO aplikacje(utworzono,zmieniono,status,zrodlo,firma,stanowisko,miasto,klucz,notatka,wyslano) VALUES(?,?,?,?,?,?,?,?,?,?)",
                            (now, now, h.get("status", "wyslana_recznie"), "oferta", h["firma"], h.get("stanowisko", ""), h.get("miasto", "Kraków"),
                             R.dedupe_key(h["firma"], h.get("stanowisko", "")), h.get("notatka", "Aplikacja wysłana przed uruchomieniem Sebastiana."), ""))
            R.note(c, ctx, cur.lastrowid, "dopisana z historii poszukiwań (przed Sebastianem)")
            hist += 1
        c.commit()
    return (f"Baza faktów: dodane {added}. Historia aplikacji: dopisane {hist}." +
            "".join(f"\n    {x}" for x in pools if x.startswith("dodane")))


def cmd_przepisz(ctx, args):
    """Przepisuje teraz (Gemini) listy czekających aplikacji; z --takze-zatwierdzone także te zatwierdzone, a jeszcze niewysłane."""
    import time as _t
    from . import gemini as GM, panel as P
    if not GM.key(ctx):
        print("Brak klucza Gemini — wpisz go w panelu: Ustawienia → Klucze.")
        return 1
    statuses = P.REWRITE + (("zatwierdzona",) if "--takze-zatwierdzone" in args else ())
    todo = P.letters_to_rewrite(ctx, statuses)
    if not todo:
        print("Wszystkie czekające listy są już napisane przez Gemini.")
        return 0
    print(f"Do przepisania: {len(todo)} listów. Przy darmowym limicie Google to ok. {max(1, round(len(todo) * 30 / 60))} min albo dłużej. "
          "Możesz przerwać (Ctrl+C) — reszta i tak przepisze się w tle.")

    def mark():
        with R.db(ctx) as c:
            R.meta_set(c, "gemini_reczne", _t.time())

    def why():
        with R.db(ctx) as c:
            return R.meta_get(c, "gemini_powod") or "limit Google"
    done = 0
    for i, aid in enumerate(todo, 1):
        for attempt in range(8):
            mark()
            if not GM.available(ctx):
                with R.db(ctx) as c:
                    wait = max(5, float(R.meta_get(c, "gemini_przerwa", "0") or 0) - _t.time())
                if wait > 1800:
                    print(f"Stop: {why()}.")
                    print(f"Przepisano {done} z {len(todo)}. Resztę dokończę sam w tle, gdy Google znów pozwoli (dzienne limity wracają ok. 9:00).")
                    return 0
                print(f"   {why()} — czekam {int(wait)} s…")
                _t.sleep(wait + 1)
                continue
            if P.refresh_letter(ctx, statuses, only=aid):
                done += 1
                print(f"  {i}/{len(todo)} ✓")
                break
            if aid not in P.letters_to_rewrite(ctx, statuses):
                print(f"  {i}/{len(todo)} — pominięta (zmieniła status)")
                break
            print(f"   {why()}")
    print(f"Gotowe: przepisano {done} z {len(todo)}. Nowe listy i PDF-y są w panelu.")
    return 0


def on_user_message(ctx, msg):
    """WhatsApp od osoby z listy Sebastiana (nie właściciela): jeśli to Aga — Sebastian odpisuje jak w rozmowie."""
    from . import rozmowa as RZ
    return RZ.on_whatsapp(ctx, msg)


def cmd_sprawdz_linki(ctx, args):
    """2.36: ostatnie oferty dodane z linku — co z nich odczytałem, i próba otwarcia jeszcze raz (nic nie zmienia)."""
    from collections import Counter
    from urllib.parse import urlparse
    from . import oferty as O
    n = int(args[0]) if args and args[0].isdigit() else 15
    fetch = "--pobierz" in args                                       # 2.36.2: domyślnie bez otwierania stron — portale blokują serie
    with R.db(ctx) as c:
        rows = c.execute("SELECT id, url, firma, stanowisko, status, length(tresc) AS dl, blad FROM aplikacje "
                         "WHERE url<>'' AND zrodlo IN ('oferta','spontaniczna') ORDER BY id DESC LIMIT ?", (n,)).fetchall()
    bad = Counter()
    for r in rows:
        dom = urlparse(r["url"]).netloc.replace("www.", "")
        print(f"\n#{r['id']} {dom} · status: {R.STATUS.get(r['status'], r['status'])} · firma: {r['firma'] or '— NIEZNANA'} · treść: {r['dl']} zn.")
        print(f"   {r['url'][:110]}")
        if not fetch:
            continue
        try:
            text, title, mails, _ = O.fetch(r["url"])
            firm = next((l[12:] for l in text.splitlines()[:5] if l.startswith("Pracodawca: ")), "")
            print(f"   teraz: otwiera się ✓ ({len(text)} zn., tytuł: {title[:70]!r}" + (f", pracodawca w danych strony: {firm}" if firm else ", bez danych strukturalnych") + ")")
        except Exception as e:
            bad[dom] += 1
            print(f"   teraz: ✗ {e}")
    if not fetch:
        print("\n(Bez otwierania stron. Z „--pobierz” otwieram je po kolei w odstępach — pracuj.pl co 30 s.)")
    if bad:
        print("\nPortale, które się nie otwierają: " + ", ".join(f"{d} ({k})" for d, k in bad.most_common()))
        print("Dla nich wklejaj treść ogłoszenia (pole „Treść” przy dodawaniu albo w aplikacji „do uzupełnienia”).")
    return 0


# ================================================================ klienci Andrzeja (2.46.0)

KLIENT_HELP = """Klienci szukający pracy (panel w internecie, każdy widzi tylko swoje):
  klient dodaj "Imię Nazwisko" adres@gmail.com [telefon] [--k|--m] [--bez-maila]   nowy klient + mail powitalny z linkiem
  klient lista                                   wszyscy klienci i ich stan
  klient link "Imię Nazwisko"                    nowy link pierwszego wejścia (gdy stary wygasł albo klient zapomniał hasła)
  klient wstrzymaj|wznow "Imię Nazwisko"         pauza w szukaniu i wysyłce
  klient praca "Imię Nazwisko"                   znalazł(a) pracę: koniec szukania i gratulacje mailem
  klient usun "Imię Nazwisko" --tak              usuwa klienta i wszystkie jego dane
  klient usluga instaluj|usun|status             panel klientów i praca w tle (start po zalogowaniu do Maca)
  klient internet wlacz|wylacz|status            publiczny adres panelu (Tailscale Funnel, port 10000)
  klient start                                   panel klientów w tym oknie Terminala (do prób)"""


def _ts(*args):
    for exe in ("tailscale", "/opt/homebrew/bin/tailscale", "/usr/local/bin/tailscale", "/Applications/Tailscale.app/Contents/MacOS/Tailscale"):
        with contextlib.suppress(Exception):
            r = subprocess.run([exe, *args], capture_output=True, text=True, timeout=30)
            return r.returncode, (r.stdout + r.stderr).strip()
    return 1, "Nie znalazłem programu tailscale."


def cmd_klient(ctx, args):
    from . import klienci as K
    if not args:
        args = ["lista"]
    action, rest = args[0].lower(), args[1:]
    flags = {a for a in rest if a.startswith("--")}
    rest = [a for a in rest if not a.startswith("--")]
    if action in ("pomoc", "help"):
        print(KLIENT_HELP)
        return 0
    if action == "dodaj":
        if not rest:
            print(KLIENT_HELP)
            return 1
        name, email = rest[0], (rest[1] if len(rest) > 1 else "")
        phone = rest[2] if len(rest) > 2 else ""
        gender = "k" if "--k" in flags else ("m" if "--m" in flags else "")
        try:
            cl, link = K.add(ctx, name, email, phone, gender)
        except ValueError as e:
            print(e)
            return 1
        print(f"✅ Klient: {cl['imie_nazwisko']} ({'Pani' if cl['plec'] == 'k' else 'Pan'} — formy w listach zmieni na starcie)")
        print(f"   Link pierwszego wejścia: {link}")
        if not K.public_url(ctx):
            print("   ⚠ Panel klientów nie jest jeszcze w internecie — włącz: python sebastian.py dodatek rekrutacja klient internet wlacz")
        if email and "--bez-maila" not in flags:
            err = K.invite_mail(ctx, cl, link)
            print(f"   Mail powitalny: {'wysłany na ' + email if not err else 'nie wyszedł (' + err + ') — wyślij link sam'}")
        return 0
    if action in ("lista", "status") and not rest:
        rows = K.clients(ctx)
        if not rows:
            print("Brak klientów. Dodaj: python sebastian.py dodatek rekrutacja klient dodaj \"Imię Nazwisko\" adres@gmail.com")
        for r in rows:
            sm = K.summary(ctx, r["id"])
            print(f"• {r['imie_nazwisko']} [{r['id']}] — {K.STATUSES.get(r['status'], r['status'])}"
                  + (f" · wysłane {sm['wyslane']}, czeka {sm['do_zatwierdzenia']}, zaproszenia {sm['zaproszenia']}" if r["status"] in ("aktywny", "wstrzymany", "praca") else "")
                  + (f" · skrzynka {sm['skrzynka']}" if sm["skrzynka"] else ""))
        print(f"Panel klientów: {K.public_url(ctx) or 'tylko na tym Macu (włącz: klient internet wlacz)'}")
        return 0
    if action in ("usluga", "usługa"):
        return _klient_usluga(ctx, (rest or ["status"])[0].lower())
    if action == "internet":
        return _klient_internet(ctx, (rest or ["status"])[0].lower())
    if action == "start":
        K.serve(ctx)
        return 0
    if not rest:
        print(KLIENT_HELP)
        return 1
    cl = K.find(ctx, " ".join(rest))
    if not cl:
        print(f"Nie znam klienta „{' '.join(rest)}”. Lista: python sebastian.py dodatek rekrutacja klient lista")
        return 1
    k = K.ctx_for(ctx, cl["id"])
    if action == "link":
        print(f"Nowy link pierwszego wejścia dla {cl['imie_nazwisko']}: {K.new_link(ctx, cl['id'])}")
        print("(Gdy klient ma już hasło, link pozwoli ustawić nowe.)")
        return 0
    if action in ("wstrzymaj", "wznow", "wznów"):
        stop = action == "wstrzymaj"
        k.set_setting("wstrzymane", "tak" if stop else "nie")
        if cl["status"] in ("aktywny", "wstrzymany"):
            K.set_status(ctx, cl["id"], "wstrzymany" if stop else "aktywny")
        print(f"{cl['imie_nazwisko']}: {'wstrzymany' if stop else 'szukanie wznowione'}.")
        return 0
    if action == "praca":
        K.found_job(ctx, cl["id"])
        print(f"🎉 {cl['imie_nazwisko']}: szukanie zakończone, gratulacje wysłane.")
        return 0
    if action in ("usun", "usuń"):
        if "--tak" not in flags:
            print(f"To usunie WSZYSTKIE dane klienta {cl['imie_nazwisko']} (CV, aplikacje, hasło skrzynki). Dopisz --tak, żeby potwierdzić.")
            return 1
        K.remove(ctx, cl["id"])
        print(f"Usunięto klienta {cl['imie_nazwisko']} i jego dane.")
        return 0
    print(KLIENT_HELP)
    return 1


def _klient_usluga(ctx, action):
    from . import klienci as K
    if sys.platform != "darwin":
        print("Usługę w tle instaluje się na Macu. Do prób: python sebastian.py dodatek rekrutacja klient start")
        return 1
    uid = str(os.getuid())
    path = Path.home() / "Library" / "LaunchAgents" / (K.LABEL + ".plist")
    if action in ("instaluj", "usun", "usuń"):
        subprocess.run(["launchctl", "bootout", "gui/" + uid, str(path)], capture_output=True)
        if action != "instaluj":
            path.unlink(missing_ok=True)
            print("Panel klientów wyłączony. Dane klientów zostają.")
            return 0
        root, data = _root(), ctx.folder().parents[1]
        (data / "logs").mkdir(exist_ok=True)
        py = root / ".venv" / "bin" / "python"
        job = {"Label": K.LABEL, "ProgramArguments": [str(py if py.exists() else sys.executable), str(root / "sebastian.py"), "dodatek", "rekrutacja", "klient", "start"],
               "WorkingDirectory": str(root), "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 20,
               "EnvironmentVariables": {"SEBASTIAN_DATA": str(data), "PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"},
               "StandardOutPath": str(data / "logs" / "rekrutacja-klienci.log"), "StandardErrorPath": str(data / "logs" / "rekrutacja-klienci.err")}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(job))
        subprocess.run(["launchctl", "bootstrap", "gui/" + uid, str(path)], check=True)
        print("✅ Panel klientów i praca w tle działają (start po zalogowaniu do Maca).")
        return 0
    r = subprocess.run(["launchctl", "print", f"gui/{uid}/{K.LABEL}"], capture_output=True, text=True)
    print("Panel klientów: " + ("działa" if r.returncode == 0 and "state = running" in r.stdout else
                                "zainstalowany, ale nie działa — zobacz data/logs/rekrutacja-klienci.err" if r.returncode == 0 else "nie jest zainstalowany"))
    return 0


def port_taken(status_json, port, own_port):
    """2.46.1: co już stoi w Tailscale (serve/funnel) na danym porcie HTTPS — '' gdy wolny albo nasz panel klientów."""
    import json as _json
    try:
        web = (_json.loads(status_json or "{}") or {}).get("Web") or {}
    except ValueError:
        return ""
    for host, cfg in web.items():
        if host.endswith(f":{port}") or (port == 443 and ":" not in host):
            proxies = [h.get("Proxy", "") or h.get("Path", "") or h.get("Text", "") for h in (cfg.get("Handlers") or {}).values()]
            if proxies and not all(f":{own_port}" in p for p in proxies):
                return ", ".join(p for p in proxies if p) or "inna usługa"
    return ""


def _klient_internet(ctx, action):
    import re
    from . import klienci as K
    if action in ("wlacz", "włącz"):
        busy = port_taken(_ts("serve", "status", "--json")[1], K.FUNNEL_PORT, K.PORT)
        if busy:                                                              # 2.46.1: nie nadpisuj Centrum ani innych usług
            print(f"Port {K.FUNNEL_PORT} w Tailscale jest już zajęty przez: {busy}. Niczego nie zmieniłem.")
            return 1
        code, out = _ts("funnel", "--bg", f"--https={K.FUNNEL_PORT}", f"http://127.0.0.1:{K.PORT}")
        print(out)
        m = re.search(r"https://[a-z0-9.-]+\.ts\.net(:\d+)?", out or "")
        url = m.group(0) if m else ""
        if code != 0 or not url:
            print("\nNie udało się włączyć Funnel. Najczęściej trzeba go raz zezwolić w panelu Tailscale (login.tailscale.com → "
                  "Access controls → „Funnel” dla tego Maca) i uruchomić polecenie ponownie.")
            return 1
        if f":{K.FUNNEL_PORT}" not in url:
            url = url.rstrip("/") + f":{K.FUNNEL_PORT}"
        K.meta(ctx, "adres_publiczny", url)
        print(f"\n✅ Panel klientów w internecie: {url}  (każdy klient ma swój adres {url}/k/<klient>/)")
        return 0
    if action in ("wylacz", "wyłącz"):
        code, out = _ts("funnel", f"--https={K.FUNNEL_PORT}", "off")
        print(out or f"Funnel na porcie {K.FUNNEL_PORT} wyłączony.")
        K.meta(ctx, "adres_publiczny", "")
        return 0
    code, out = _ts("funnel", "status")
    print(out or "Funnel: brak danych.")
    print(f"Zapisany adres panelu klientów: {K.public_url(ctx) or '—'}")
    return 0


def cmd_praca(ctx, args):
    """2.48: „Nowa praca” — wdrożenie Agi w Banku Pekao S.A. (nagrania szkoleń → wiki, podręcznik, testy; wszystko lokalnie)."""
    from . import nowa_praca as NP, panel
    sub = (args[0] if args else "status").lower()
    if sub == "wlacz":
        ctx.set_setting("tryb", "praca")
        print("Panel Agi otwiera się teraz na „Witaj w nowej pracy” (rekrutacja zostaje w archiwum: /aplikacje).")
        return 0
    if sub == "wylacz":
        ctx.set_setting("tryb", "rekrutacja")
        print("Panel Agi wraca do rekrutacji.")
        return 0
    if sub == "powitanie":
        to = (args[1] if len(args) > 1 else str(ctx.settings().get("praca_email") or "")).strip().lower()
        if "@" not in to:
            print("Podaj adres: python sebastian.py dodatek rekrutacja praca powitanie adres@gmail.com")
            return 1
        ctx.set_setting("praca_email", to)
        ctx.set_setting("tryb", "praca")
        base = (panel.panel_url(ctx) or "").rstrip("/")
        if not base:
            print("Nie znam adresu panelu — uruchom usługę Rekrutacja (python sebastian.py dodatek rekrutacja usluga instaluj).")
            return 1
        link = base + "/praca"
        text = ("Cześć Aga!\n\nTo fajnie, że masz teraz pracę — gratuluję jeszcze raz! 🎉 A skoro ją masz, to teraz wdrażamy się razem.\n\n"
                "Przygotowałem dla Ciebie miejsce na naukę. Wrzucasz tam nagrania ze szkoleń (nawet kilkugodzinne) i materiały, a ja:\n"
                "• robię dokładną transkrypcję — najpierw szybki podgląd, potem porządne przepisanie najcięższymi modelami, "
                "z czyszczeniem dźwięku i rozpoznaniem, kto mówi,\n"
                "• układam z tego Twoją prywatną wiki — prostym językiem, z procedurami krok po kroku i wyszukiwarką,\n"
                "• robię podręcznik PDF, testy, scenki rozmów z klientami firmowymi i fiszki do powtórek,\n"
                "• a obok każdego tematu możesz mnie dopytać albo sprawdzić, czy dobrze coś przepisałem.\n\n"
                "Wszystko zostaje u mnie, na Macu — żadnej chmury, nic nie idzie do uczenia innych modeli. "
                "Panel otwiera się tak jak dotąd (to samo hasło), tylko zamiast rekrutacji przywita Cię nowa praca.\n\n"
                "Powodzenia na szkoleniach — dasz radę!")
        try:
            from . import poczta as P
            import mail_szablon as MS
            with R.db(ctx) as c:
                me, seb = R.mailboxes(c)
            sender, pwd = (seb, R.secret(ctx, "sebastian")) if seb and R.secret(ctx, "sebastian") else (me, R.secret(ctx, "aga"))
            if not sender or not pwd:
                print("Brak skrzynki do wysyłki (Sebastiana ani Agi) w pęku kluczy.")
                return 1
            html = MS.render("Cześć Aga, witaj w nowej pracy!", MS.text_to_html(text), buttons=[("Wejdź do nowej pracy", link)],
                             outro=MS.text_to_html("— Sebastian"), preheader="Wdrażamy się razem — nagrania szkoleń zamienię w wiki i podręcznik")
            P.send(sender, pwd, to, "🎉 Cześć Aga, witaj w nowej pracy!", text + f"\n\nWejdź tutaj: {link}\n\n— Sebastian",
                   name="Sebastian", html=html)
        except Exception as e:
            print(f"Mail nie wyszedł: {type(e).__name__}: {e}")
            return 1
        print(f"Wysłane do {to} (link: {link}). Panel Agi jest w trybie „Nowa praca”.")
        return 0
    if sub == "narzedzia":
        import importlib.util
        rows = [("ffmpeg", bool(NP.find_bin("ffmpeg")), "brew install ffmpeg"),
                ("mlx-whisper (transkrypcja)", importlib.util.find_spec("mlx_whisper") is not None, "python -m pip install mlx-whisper"),
                ("pyannote.audio (kto mówi)", importlib.util.find_spec("pyannote") is not None, "python -m pip install pyannote.audio"),
                ("token Hugging Face (do pobrania modelu mówców)", bool(R.secret(ctx, "huggingface")),
                 "python sebastian.py dodatek rekrutacja praca token"),
                ("DeepFilterNet (odszumianie AI, opcjonalnie)", bool(NP.find_bin("deepFilter")), "python -m pip install deepfilternet"),
                ("PyMuPDF (czytanie PDF-ów, spis treści)", importlib.util.find_spec("pymupdf") is not None or importlib.util.find_spec("fitz") is not None,
                 "python -m pip install pymupdf"),
                ("Tesseract (OCR skanów w PDF-ach)", bool(NP.find_bin("tesseract")), "brew install tesseract tesseract-lang"),
                ("lokalny model Ollama", True, "")]
        try:
            m = NP.guard_model(NP.model_name(ctx))
            rows[-1] = (f"lokalny model Ollama: {m}", True, "")
        except NP.Poufne as e:
            rows[-1] = ("lokalny model Ollama", False, str(e))
        for name, ok, fix in rows:
            print(("✅ " if ok else "⚠️  ") + name + ("" if ok else f"\n     → {fix}"))
        if len(args) > 1 and args[1] == "instaluj":
            import subprocess, sys
            for pkg, ok in (("mlx-whisper", rows[1][1]), ("pyannote.audio", rows[2][1]), ("pymupdf", rows[5][1])):
                if not ok:
                    print(f"Instaluję {pkg}…")
                    subprocess.run([sys.executable, "-m", "pip", "install", pkg])
        print("\nModele Whispera i mówców pobierają się raz z Hugging Face (tylko pobieranie — nagrania nie wychodzą z Maca).")
        print("Model mówców wymaga jednorazowej zgody na stronie huggingface.co/pyannote/speaker-diarization-3.1 i "
              "huggingface.co/pyannote/segmentation-3.0 (przycisk „Agree”), potem: praca token.")
        return 0
    if sub == "od-nowa":                                   # 2.48.1
        full = "--transkrypcja" in args
        sift = "--odsiew" in args or full
        n = NP.redo_all(ctx, transcription=full, sift=sift)
        print(f"{n} plików wraca do kolejki — " + ("transkrypcja i opracowanie od zera." if full else
              "odsiew gadania, wątpliwe miejsca i wiki od nowa (transkrypcje zostają)." if sift else
              "opracowanie wiki od nowa (transkrypcje zostają)."))
        return 0
    if sub == "sprawdz":                                    # 2.50: niejasne miejsca i wycięte gadanie
        from . import porzadki as PZ
        if len(args) > 1 and args[1] == "zastosuj":
            print(f"Przebudowuję wiedzę z {PZ.apply_due(ctx, force=True)} plików z poprawkami.")
            return 0
        with contextlib.closing(NP.db(ctx)) as c:
            one = lambda q: c.execute(q).fetchone()[0]  # noqa: E731
            n_open = one("SELECT COUNT(*) FROM watpliwosci WHERE status='otwarta'")
            n_done = one("SELECT COUNT(*) FROM watpliwosci WHERE status<>'otwarta'")
            n_cut, n_terms = one("SELECT COUNT(*) FROM segmenty WHERE zbedne=1"), one("SELECT COUNT(*) FROM slownik")
            print(f"Do sprawdzenia: {n_open} · wyjaśnione: {n_done} · wycięte kawałki: {n_cut} · znane nazwy: {n_terms}")
        from . import panel as PNL
        url = (PNL.panel_url(ctx) or "").rstrip("/")
        if url:
            print(f"Panel: {url}/praca/watpliwosci")
        return 0
    if sub == "ksiega":                                     # 2.49: wspólny podręcznik (PDF + EPUB)
        from . import ksiega as KS
        mode = (args[1] if len(args) > 1 else "").lower()
        if mode == "teraz":
            print("Składam podręcznik teraz (lokalny model — to może potrwać długo)…")
            ok = KS.build(ctx)
            print(("Gotowe: " + str(KS.pdf_path(ctx)) + " i .epub") if ok else ("Nie złożyłem: " + str(KS.status(ctx).get("info", ""))))
            return 0 if ok else 1
        KS.mark_dirty(ctx, full=(mode == "od-nowa"))
        st = KS.status(ctx)
        print(("Ułożę całą książkę od nowa" if mode == "od-nowa" else "Dołożę nową wiedzę jako nowe rozdziały")
              + " — w tle, gdy skończę bieżące pliki.")
        if st:
            print(f"Ostatnio: {st.get('etap', '')} {st.get('info', '')} · złożona {str(st.get('zbudowano', '—'))[:16]} · "
                  f"rozdziałów {st.get('rozdzialy', 0)}, słów {st.get('slowa', 0)}")
        return 0
    if sub == "token":
        import getpass
        tok = getpass.getpass("Wklej token Hugging Face (hf_…, uprawnienie „read”), nie będzie widoczny: ").strip()
        if not tok.startswith("hf_"):
            print("To nie wygląda na token Hugging Face (zaczyna się od hf_).")
            return 1
        R.set_secret(ctx, "huggingface", tok)
        print("Zapisane w pęku kluczy. Rozpoznawanie mówców włączy się przy następnym nagraniu.")
        return 0
    with __import__("contextlib").closing(NP.db(ctx)) as c:
        rows = c.execute("SELECT * FROM pliki ORDER BY kolejnosc").fetchall()
        n_art = c.execute("SELECT COUNT(*) FROM artykuly WHERE gotowy=1").fetchone()[0]
    print(f"Tryb panelu: {ctx.settings().get('tryb', 'rekrutacja')} · haseł w wiki: {n_art}")
    for r in rows:
        print(f"  {r['id']:>3}. {r['nazwa'][:60]:<60} {NP.status_text(r)}")
    if not rows:
        print("  (jeszcze żadnych nagrań)")
    print("Polecenia: praca wlacz · praca powitanie adres@gmail.com · praca narzedzia [instaluj] · praca token · praca od-nowa [--odsiew|--transkrypcja] · praca sprawdz [zastosuj] · praca ksiega [od-nowa|teraz] · praca wylacz")
    return 0


COMMANDS = {"sprawdz-linki": cmd_sprawdz_linki, "przepisz": cmd_przepisz, "uzupelnij": cmd_uzupelnij, "szukaj": cmd_szukaj, "skrzynka": cmd_skrzynka, "raport": cmd_raport, "start": cmd_start, "usluga": cmd_usluga, "adres": cmd_adres, "haslo": cmd_haslo, "status": cmd_status,
            "ustawienia": cmd_ustawienia, "ustaw": cmd_ustaw, "klient": cmd_klient, "klienci": cmd_klient, "praca": cmd_praca}
