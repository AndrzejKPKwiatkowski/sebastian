"""Gwaranci — przebieg rezerwacji: maile z zaproszeniem, decyzje gwaranta, przypomnienia, powiadomienia dla właściciela."""
import contextlib, datetime as dt, json, re

from . import rdzen as R


def base_url(ctx, c):
    return (R.meta_get(c, "adres_publiczny") or ctx.settings().get("adres", "") or "").rstrip("/")


def notify_owner(ctx, text, purpose="info"):
    if not ctx.settings().get("whatsapp", True):
        return
    with contextlib.suppress(Exception):
        ctx.send_text(text[:1500], purpose=purpose)


def _when(b):
    s = R.parse(b["start"])
    m = s.hour * 60 + s.minute
    return f"{R.fdate(s)}, {R.hm(m)}–{R.hm(m + b['minuty'])}"


def _rows(c, b):
    ppl = R.people(c)
    return [("Spotkanie", f"{R.TYPES[b['typ']][0]} · {R.dur(b['minuty'])}"), ("Kiedy", _when(b)), ("Gdzie", R.place_label(b)),
            ("Adept", f"{ppl[b['adept']]['imie_nazwisko']} · {ppl[b['adept']]['stanowisko']}"),
            ("Gwarant", f"{ppl[b['gwarant']]['imie_nazwisko']}")] + ([("Od adepta", b["notatka"])] if b.get("notatka") else [])


def after_booking(ctx, c, b):
    """Nowa prośba: zaproszenie do kalendarza dla gwaranta (z przyciskami Akceptuję / Nie mogę) i potwierdzenie dla adepta."""
    ppl = R.people(c)
    g, a = ppl[b["gwarant"]], ppl[b["adept"]]
    url = base_url(ctx, c)
    errors = []
    if b.get("calcom_uid"):
        return _after_calcom_booking(ctx, c, b, g, a, url)
    err = R.send_or_queue(ctx, c, g["email"], f"Prośba o spotkanie gwaranckie: {a['imie_nazwisko']}, {_when(b)}",
                    f"Cześć {g['imie_nazwisko'].split()[0]}!\n\n{a['imie_nazwisko']} prosi Cię o spotkanie gwaranckie.\n\n"
                    + R.description(ctx, c, b) + f"\n\nAkceptuję: {url}/decyzja/{b['token']}/tak\nNie mogę: {url}/decyzja/{b['token']}/nie\n",
                    html=R.html_mail("Prośba o spotkanie gwaranckie",
                                     f"Cześć {g['imie_nazwisko'].split()[0]}! <b>{a['imie_nazwisko']}</b> prosi Cię o spotkanie gwaranckie. "
                                     "Termin pasuje do Twojej dostępności i jest wolny w Twoim kalendarzu.",
                                     _rows(c, b), [("Akceptuję", f"{url}/decyzja/{b['token']}/tak"), ("Nie mogę", f"{url}/decyzja/{b['token']}/nie")]
                                     + R.calendar_buttons(ctx, c, b, url, b["token"]),
                                     "Możesz też odpowiedzieć przyciskami Tak / Nie w zaproszeniu w swoim kalendarzu. Prosimy o odpowiedź w ciągu 24 h. "
                                     "Wpis do kalendarza: przycisk powyżej albo plik zaproszenie.ics w załączniku."),
                    ics=R._event_ics(ctx, c, b), booking_id=b["id"])
    if err:
        errors.append(f"mail do gwaranta: {err}")
    if a.get("email"):
        with contextlib.suppress(Exception):
            R.send_or_queue(ctx, c, a["email"], f"Twoje spotkanie gwaranckie – {R.TYPES[b['typ']][0]}, {_when(b)}",
                        f"Cześć {a['imie_nazwisko'].split()[0]}!\n\nProśba poszła do: {g['imie_nazwisko']}. Gdy zaakceptuje, dostaniesz "
                        "zaproszenie do kalendarza.\n\n" + R.description(ctx, c, b),
                        html=R.html_mail("Prośba wysłana", f"Cześć {a['imie_nazwisko'].split()[0]}! Prośba poszła do: <b>{g['imie_nazwisko']}</b>. "
                                         "Gdy zaakceptuje (najpóźniej w ciągu 24 h), dostaniesz zaproszenie do kalendarza.", _rows(c, b),
                                         [("Moje spotkania", f"{url}/moje")],
                                         "Po spotkaniu wypełnij feedback po usłudze i wyślij gwarantowi kilka zdań: czego się nauczyłeś/nauczyłaś "
                                         "i za co jesteś wdzięczny/wdzięczna. Gwaranci robią to bez wynagrodzenia — Twoje słowa są dla nich "
                                         "najważniejszym podziękowaniem."))
    notify_owner(ctx, f"🗓️ Gwaranci: {a['imie_nazwisko']} → {g['imie_nazwisko']} · {R.TYPES[b['typ']][0]} · {_when(b)} (czeka na akceptację)"
                 + (f"\nℹ️ cal.com nie przyjął rezerwacji ({b['calcom_blad']}) — prośba poszła mailem z zaproszeniem." if b.get("calcom_blad") else "")
                 + (f"\n⚠️ {'; '.join(errors)}" if errors else ""), "rezerwacja")
    return errors


FEEDBACK = ("Po spotkaniu wypełnij feedback po usłudze i wyślij gwarantowi kilka zdań: czego się nauczyłeś/nauczyłaś "
            "i za co jesteś wdzięczny/wdzięczna. Gwaranci robią to bez wynagrodzenia — Twoje słowa są dla nich najważniejszym podziękowaniem.")


def _after_calcom_booking(ctx, c, b, g, a, url):
    """Gwarant z cal.com: prośbę i zaproszenia wysyła jego cal.com — ja dokładam tylko maila dla adepta i powiadomienie dla Ciebie."""
    if a.get("email"):
        with contextlib.suppress(Exception):
            R.send_mail(ctx, c, a["email"], f"Twoje spotkanie gwaranckie – {R.TYPES[b['typ']][0]}, {_when(b)}",
                        f"Cześć {a['imie_nazwisko'].split()[0]}!\n\nProśba poszła do: {g['imie_nazwisko']} (przez cal.com). "
                        "Gdy zaakceptuje, cal.com wyśle Ci potwierdzenie z wpisem do kalendarza.\n\n" + R.description(ctx, c, b) + "\n\n" + FEEDBACK,
                        html=R.html_mail("Prośba wysłana", f"Cześć {a['imie_nazwisko'].split()[0]}! Prośba poszła do: <b>{g['imie_nazwisko']}</b>. "
                                         "Gdy zaakceptuje, <b>cal.com</b> wyśle Ci potwierdzenie z wpisem do kalendarza.", _rows(c, b),
                                         [("Moje spotkania", f"{url}/moje")], FEEDBACK))
    notify_owner(ctx, f"🗓️ Gwaranci: {a['imie_nazwisko']} → {g['imie_nazwisko']} · {R.TYPES[b['typ']][0]} · {_when(b)} "
                 "(zapisane w cal.com, czeka na akceptację)", "rezerwacja")
    return []


def calcom_key(ctx):
    with contextlib.suppress(Exception):
        return ctx.secret("calcom_klucz") or ""
    return ""


def sync_calcom(ctx, c, when):
    """Statusy rezerwacji z cal.com: akceptacja, odrzucenie, odwołanie w cal.com trafiają do Sebastiana."""
    key = calcom_key(ctx)
    ppl = R.people(c)
    rows = c.execute("SELECT * FROM rezerwacje WHERE calcom_uid!='' AND status IN ('czeka','potwierdzone')").fetchall()
    for r in rows:
        b = dict(r)
        if R.parse(b["start"]) < when - dt.timedelta(hours=12):
            continue
        st = R.calcom_booking_status(b["calcom_uid"], key)
        g, a = ppl.get(b["gwarant"], {}), ppl.get(b["adept"], {})
        if st == "accepted" and b["status"] == "czeka":
            R.set_status(c, b["id"], "potwierdzone")
            notify_owner(ctx, f"✅ Gwaranci: {g.get('imie_nazwisko', '?')} potwierdził(a) w cal.com spotkanie z {a.get('imie_nazwisko', '?')} · {_when(b)}", "decyzja")
        elif st == "rejected" and b["status"] == "czeka":
            b = R.set_status(c, b["id"], "odrzucone")
            if a.get("email"):
                with contextlib.suppress(Exception):
                    R.send_mail(ctx, c, a["email"], "Wybierz proszę inny termin spotkania gwaranckiego",
                                f"{g.get('imie_nazwisko', 'Gwarant')} nie może w tym terminie. Wybierz inny: {base_url(ctx, c)}/rezerwuj",
                                html=R.html_mail("Wybierz inny termin", f"<b>{g.get('imie_nazwisko', 'Gwarant')}</b> nie może w tym terminie. "
                                                 "Wybierz proszę inny — system znów dobierze gwaranta.", _rows(c, b),
                                                 [("Wybierz termin", f"{base_url(ctx, c)}/rezerwuj?typ={b['typ']}")]))
            notify_owner(ctx, f"↩️ Gwaranci: {g.get('imie_nazwisko', '?')} odrzucił(a) w cal.com ({a.get('imie_nazwisko', '?')}, {_when(b)}). "
                         "Adept dostał prośbę o inny termin.", "decyzja")
        elif st == "cancelled":
            R.set_status(c, b["id"], "anulowane")
            notify_owner(ctx, f"✖️ Gwaranci: spotkanie {a.get('imie_nazwisko', '?')} z {g.get('imie_nazwisko', '?')} ({_when(b)}) odwołane w cal.com.", "anulowanie")


def decide(ctx, c, b, yes, source="link"):
    """Decyzja gwaranta. Zwraca zaktualizowaną rezerwację (albo tę samą, gdy decyzja już zapadła)."""
    if b["status"] != "czeka":
        return b
    ppl = R.people(c)
    g, a = ppl[b["gwarant"]], ppl[b["adept"]]
    url = base_url(ctx, c)
    if yes:
        b = R.set_status(c, b["id"], "potwierdzone")
        if a.get("email"):
            with contextlib.suppress(Exception):
                R.send_mail(ctx, c, a["email"], f"Potwierdzone: spotkanie gwaranckie z {g['imie_nazwisko']}, {_when(b)}",
                            f"{g['imie_nazwisko']} potwierdził(a) spotkanie.\n\n" + R.description(ctx, c, b),
                            html=R.html_mail("Spotkanie potwierdzone", f"<b>{g['imie_nazwisko']}</b> potwierdził(a) Wasze spotkanie. "
                                             "Wpis jest w załączniku — kliknij „Tak”, żeby dodać go do kalendarza.", _rows(c, b),
                                             [("Moje spotkania", f"{url}/moje")],
                                             "Po spotkaniu: feedback po usłudze i kilka zdań podziękowania dla gwaranta."),
                            ics=R._event_ics(ctx, c, b, with_adept=True, accepted=True))
        if source == "link" and g.get("email"):                 # przy kliknięciu linku wpis trafia też do kalendarza gwaranta
            with contextlib.suppress(Exception):
                R.send_mail(ctx, c, g["email"], f"Potwierdzone: {a['imie_nazwisko']}, {_when(b)}",
                            "Dziękujemy! Wpis jest w załączniku.\n\n" + R.description(ctx, c, b),
                            html=R.html_mail("Dziękujemy!", "Spotkanie jest potwierdzone, adept dostał wiadomość. "
                                             "Dodaj je do kalendarza jednym kliknięciem — albo otwórz plik zaproszenie.ics z załącznika.",
                                             _rows(c, b), R.calendar_buttons(ctx, c, b, url, b["token"])),
                            ics=R._event_ics(ctx, c, b, with_adept=True, accepted=True))
        notify_owner(ctx, f"✅ Gwaranci: {g['imie_nazwisko']} potwierdził(a) spotkanie z {a['imie_nazwisko']} · {_when(b)}", "decyzja")
    else:
        b = R.set_status(c, b["id"], "odrzucone")
        with contextlib.suppress(Exception):
            R.send_mail(ctx, c, g["email"], f"Odwołane: {a['imie_nazwisko']}, {_when(b)}", "Zapisaliśmy, że nie możesz. Usuwamy wpis.",
                        ics=R._event_ics(ctx, c, b, method="CANCEL"), method="CANCEL")
        if a.get("email"):
            with contextlib.suppress(Exception):
                R.send_mail(ctx, c, a["email"], "Wybierz proszę inny termin spotkania gwaranckiego",
                            f"{g['imie_nazwisko']} nie może w tym terminie. Wybierz inny: {url}/rezerwuj",
                            html=R.html_mail("Wybierz inny termin", f"<b>{g['imie_nazwisko']}</b> nie może w tym terminie. "
                                             "Wybierz proszę inny — system znów dobierze gwaranta.", _rows(c, b),
                                             [("Wybierz termin", f"{url}/rezerwuj?typ={b['typ']}")]))
        notify_owner(ctx, f"↩️ Gwaranci: {g['imie_nazwisko']} nie może ({a['imie_nazwisko']}, {_when(b)}). Adept dostał prośbę o inny termin.", "decyzja")
    return b


def cancel_by_adept(ctx, c, b):
    if b["status"] not in R.ACTIVE:
        return b
    ppl = R.people(c)
    g, a = ppl[b["gwarant"]], ppl[b["adept"]]
    if b.get("calcom_uid"):                                    # odwołanie w cal.com gwaranta — cal.com zawiadamia obie strony
        try:
            R.calcom_cancel(b["calcom_uid"], f"{a['imie_nazwisko']} odwołał(a) spotkanie w panelu gwarantów.", calcom_key(ctx))
            note = ""
        except Exception as e:
            note = f"\n⚠️ Nie udało się odwołać w cal.com ({e}) — odwołaj ręcznie w cal.com {g['imie_nazwisko']}."
        R.set_status(c, b["id"], "anulowane")
        notify_owner(ctx, f"✖️ Gwaranci: {a['imie_nazwisko']} odwołał(a) spotkanie z {g['imie_nazwisko']} · {_when(b)}" + note, "anulowanie")
        return R.booking(c, b["id"])
    b = R.set_status(c, b["id"], "anulowane")
    with contextlib.suppress(Exception):
        R.send_mail(ctx, c, g["email"], f"Odwołane: {a['imie_nazwisko']}, {_when(b)}",
                    f"{a['imie_nazwisko']} odwołał(a) spotkanie. Wpis znika z kalendarza.",
                    ics=R._event_ics(ctx, c, b, method="CANCEL"), method="CANCEL")
    notify_owner(ctx, f"✖️ Gwaranci: {a['imie_nazwisko']} odwołał(a) spotkanie z {g['imie_nazwisko']} · {_when(b)}", "anulowanie")
    return b


def ask_manager(ctx, c, a, boss, when=None):
    """Adept prosi swojego menedżera o udostępnienie spotkań gwaranckich. Raz na 24 h. Zwraca tekst dla adepta."""
    when = when or R.now(ctx)
    key = f"popros:{a['id']}:{boss['id']}"
    last = R.meta_get(c, key)
    if last and (when - R.parse(last)).total_seconds() < 24 * 3600:
        return f"Prośba do {boss['imie_nazwisko']} już poszła — dostaniesz maila, gdy udostępni swoje spotkania."
    R.meta_set(c, key, R.iso(when))
    url = base_url(ctx, c)
    first, af = boss["imie_nazwisko"].split()[0], a["imie_nazwisko"]
    sent = False
    if boss.get("email"):
        rows = [("Kto czeka", f"{af} ({a['stanowisko']}) — i każda osoba z Twojej linii"),
                ("Krok 1", "Kliknij „Udostępnij moje spotkania” — link loguje od razu, bez hasła."),
                ("Krok 2", "Podłącz cal.com albo kalendarz (Google / Apple) — zajęte godziny będą blokowane same."),
                ("Krok 3", "Zaznacz, kiedy możesz, wybierz liczbę spotkań w tygodniu i kliknij „Zapisz”.")]
        intro = (f"Cześć {first}!<br><br><b>{af}</b> chce umówić spotkanie gwaranckie, ale osoby z Twojej linii mogą rezerwować "
                 "gwarantów dopiero wtedy, gdy Ty udostępnisz swoje spotkania do wspólnej puli. To zajmie minutę — "
                 "a Twój adept od razu dostanie dostęp do wszystkich wolnych terminów.")
        with contextlib.suppress(Exception):
            R.send_mail(ctx, c, boss["email"], f"{af} czeka na Twoje spotkania gwaranckie",
                        f"Cześć {first}!\n\n{af} chce umówić spotkanie gwaranckie. Osoby z Twojej linii mogą rezerwować gwarantów, "
                        f"gdy udostępnisz swoje spotkania. Zajmie to minutę: {url}/l/{boss['token']}\n",
                        html=R.html_mail("Twój adept czeka na Twoje spotkania gwaranckie", intro, rows,
                                         [("Udostępnij moje spotkania", f"{url}/l/{boss['token']}")],
                                         "Gdy zapiszesz dostępność, Sebastian sam da znać adeptowi, że może rezerwować."))
            sent = True
    notify_owner(ctx, f"🔒 Gwaranci: {af} prosi {boss['imie_nazwisko']} o udostępnienie spotkań gwaranckich"
                 + ("" if sent else " — brak maila menedżera w systemie, przekaż mu to proszę."), "pula")
    return (f"Wysłane — {boss['imie_nazwisko']} dostał(a) maila z prośbą. Gdy udostępni swoje spotkania, dostaniesz od Sebastiana maila "
            "i od razu zarezerwujesz termin." if sent else
            f"Prośba zapisana — Sebastian przekaże ją {boss['imie_nazwisko']}. Napisz też do niego/niej bezpośrednio.")


def notify_unlocked(ctx, c):
    """Menedżer udostępnił spotkania → mail do adeptów, którzy o to prosili."""
    url = base_url(ctx, c)
    ppl = R.people(c)
    for r in c.execute("SELECT k FROM meta WHERE k LIKE 'popros:%'").fetchall():
        _, aid, bid = r["k"].split(":", 2)
        if not R.manager_in_pool(c, bid):
            continue
        a, boss = ppl.get(aid), ppl.get(bid, {})
        c.execute("DELETE FROM meta WHERE k=?", (r["k"],))
        c.commit()
        if a and a.get("email"):
            with contextlib.suppress(Exception):
                R.send_mail(ctx, c, a["email"], "Możesz już rezerwować spotkania gwaranckie",
                            f"{boss.get('imie_nazwisko', 'Twój menedżer')} udostępnił(a) swoje spotkania gwaranckie. Zarezerwuj termin: {url}/rezerwuj\n",
                            html=R.html_mail("Możesz już rezerwować", f"Cześć {a['imie_nazwisko'].split()[0]}! "
                                             f"<b>{boss.get('imie_nazwisko', 'Twój menedżer')}</b> udostępnił(a) swoje spotkania gwaranckie — "
                                             "masz dostęp do wszystkich wolnych terminów.", (),
                                             [("Wybierz termin", f"{url}/l/{a['token']}")]))


def calc_notify(ctx, c, kalk):
    """2.45.17: gotowe kalkulacje asystentów (Kalkulator w panelu Gwarantów) — mail do osoby, która zleciła."""
    if not kalk:
        return 0
    kmod, kctx = kalk
    sent = 0
    url = base_url(ctx, c)
    with contextlib.closing(kmod.con(kctx)) as kc:
        rows = kc.execute("SELECT id, klient, status, blad, propozycje, wlasciciel FROM kalkulacje WHERE COALESCE(wlasciciel,'')!='' "
                          "AND powiadomiono=0 AND status IN ('gotowa','czesciowo','blad')").fetchall()
        for r in rows:
            p = R.person(c, r["wlasciciel"])
            if p and p.get("email"):
                best = next((x for x in json.loads(r["propozycje"] or "[]") if isinstance(x, dict) and x.get("najlepsza")), None)
                ok = r["status"] != "blad"
                rows_ = [("Klient", r["klient"])] + ([("Rekomendacja", f"{best['wariant']} · {best['nazwa']} · {best['suma']:.2f} zł/mies.".replace(".", ","))]
                                                    if best else []) + ([("Uwaga", r["blad"])] if r["blad"] else [])
                with contextlib.suppress(Exception):
                    R.send_or_queue(ctx, c, p["email"], f"Kalkulacja {'gotowa' if ok else 'nie wyszła'}: {r['klient']}",
                                    f"Cześć {p['imie_nazwisko'].split()[0]}!\n\nKalkulacja „{r['klient']}” jest "
                                    + ("gotowa — slajdy i PDF-y czekają w Kalkulatorze" if ok else "niepoliczona") + f": {url}/kalkulator/{r['id']}\n",
                                    html=R.html_mail("Kalkulacja gotowa 🧮" if ok else "Kalkulacja nie wyszła",
                                                     f"Cześć {p['imie_nazwisko'].split()[0]}! " + ("Sebastian policzył kalkulację — warianty, "
                                                     "porównanie rynku, slajdy i PDF-y czekają w Kalkulatorze." if ok else
                                                     "Sebastian nie dał rady policzyć tej kalkulacji. Szczegóły i „Policz ponownie” — w Kalkulatorze."),
                                                     rows_, [("Otwórz kalkulację", f"{url}/kalkulator/{r['id']}")]))
                    sent += 1
            kc.execute("UPDATE kalkulacje SET powiadomiono=1 WHERE id=?", (r["id"],))
        kc.commit()
    return sent


def plan_notify(ctx, c, plany):
    """2.55: gotowe plany finansowe adeptów — mail „możesz prezentować, po spotkaniu wyślij dokładnie te dwa maile”."""
    if not plany:
        return 0
    pmod, pctx = plany
    sent = 0
    url = base_url(ctx, c)
    for pid, klient, owner, info in pmod.pending_notices(pctx):
        p = R.person(c, owner)
        if p and p.get("email"):
            first = (p["imie_nazwisko"].split() or [""])[0]
            text = pmod.notify_text(klient, info, f"{url}/plany/{pid}")
            rows_ = [("Klient", klient)] + ([("Uwaga", "brak e-maila klienta — wpisz go w mailach przed wysłaniem")] if info.get("bez_adresu") else []) \
                + ([("Brakuje OWU", ", ".join(info["braki"]))] if info.get("braki") else [])
            with contextlib.suppress(Exception):
                R.send_or_queue(ctx, c, p["email"], f"Plan gotowy: {klient}", f"Cześć {first}!\n\n{text}\n",
                                html=R.html_mail("Twój plan jest gotowy 📊", f"Cześć {first}! Plan „{klient}” jest stworzony — możesz prezentować. "
                                                 "Po prezentacji pamiętaj, żeby wysłać klientowi dokładnie te dwa maile, które czekają przy planie: "
                                                 "1) plan finansowy z podziękowaniem za rozmowę, 2) kalkulacje i dokumenty (OWU i pozostałe wymagane).",
                                                 rows_, [("Otwórz plan", f"{url}/plany/{pid}")]))
                sent += 1
        pmod.mark_notified(pctx, pid)
    return sent


def periodic(ctx, c, when=None, refresh=True, mail=True, kalk=None, plany=None):
    """Praca w tle: świeża zajętość gwarantów, odpowiedzi Tak/Nie z Gmaila, przypomnienia, wygasanie."""
    when = when or R.now(ctx)
    with contextlib.suppress(Exception):
        calc_notify(ctx, c, kalk)
    with contextlib.suppress(Exception):
        plan_notify(ctx, c, plany)
    with contextlib.suppress(Exception):
        notify_unlocked(ctx, c)
    st = ctx.settings()
    if refresh:
        every = int(st.get("odswiezanie_min", 5)) * 60
        for pid in R.ready_guarantors(c):
            g = R.guarantor(c, pid)
            last = R.parse(g["odczyt"]) if g["odczyt"] else None
            if not last or (when - last).total_seconds() >= every:
                with contextlib.suppress(Exception):
                    R.refresh_busy(c, pid, when=when)
        last = R.meta_get(c, "calcom_sync")
        if not last or (when - R.parse(last)).total_seconds() >= every:
            with contextlib.suppress(Exception):
                sync_calcom(ctx, c, when)
            R.meta_set(c, "calcom_sync", R.iso(when))
    with contextlib.suppress(Exception):                       # maile, których Gmail wcześniej nie przyjął
        for r, err in R.flush_queue(ctx, c, when):
            if err:
                notify_owner(ctx, f"⚠️ Gwaranci: mail do {r['do_kogo']} („{r['temat']}”) nie wyszedł mimo kilku prób: {err}", "poczta")
            elif r["proby"] >= 1 and r["rezerwacja"]:
                notify_owner(ctx, f"✉️ Gwaranci: mail do {r['do_kogo']} („{r['temat']}”) wyszedł za {r['proby'] + 1}. razem.", "poczta")
    if mail:
        with contextlib.suppress(Exception):
            for b, ans in R.check_replies(ctx, c):
                decide(ctx, c, b, ans == "tak", source="gmail")
    ppl = R.people(c)
    for r in c.execute("SELECT * FROM rezerwacje WHERE status='czeka' AND calcom_uid=''").fetchall():
        b = dict(r)
        start, made = R.parse(b["start"]), R.parse(b["utworzono"])
        if start - when < dt.timedelta(hours=2):
            b = R.set_status(c, b["id"], "wygaslo")
            a = ppl.get(b["adept"], {})
            if a.get("email"):
                with contextlib.suppress(Exception):
                    R.send_mail(ctx, c, a["email"], "Spotkanie gwaranckie bez potwierdzenia",
                                f"Gwarant nie potwierdził spotkania ({_when(b)}). Wybierz proszę inny termin: {base_url(ctx, c)}/rezerwuj")
            notify_owner(ctx, f"⌛ Gwaranci: {ppl.get(b['gwarant'], {}).get('imie_nazwisko', '?')} nie odpowiedział(a) — spotkanie {_when(b)} wygasło.", "wygaslo")
        elif not b["przypomniano"] and when - made >= dt.timedelta(hours=int(st.get("przypomnienie_h", 20))):
            c.execute("UPDATE rezerwacje SET przypomniano=1 WHERE id=?", (b["id"],))
            c.commit()
            g = ppl.get(b["gwarant"], {})
            url = base_url(ctx, c)
            with contextlib.suppress(Exception):
                R.send_mail(ctx, c, g.get("email", ""), f"Przypomnienie: prośba o spotkanie gwaranckie, {_when(b)}",
                            f"Czeka na Twoją decyzję.\nAkceptuję: {url}/decyzja/{b['token']}/tak\nNie mogę: {url}/decyzja/{b['token']}/nie",
                            html=R.html_mail("Czeka na Twoją decyzję", "Adept czeka na odpowiedź — wystarczy jedno kliknięcie.", _rows(c, b),
                                             [("Akceptuję", f"{url}/decyzja/{b['token']}/tak"), ("Nie mogę", f"{url}/decyzja/{b['token']}/nie")]
                                             + R.calendar_buttons(ctx, c, b, url, b["token"])),
                            ics=R._event_ics(ctx, c, b))
            notify_owner(ctx, f"⏰ Gwaranci: {g.get('imie_nazwisko', '?')} od {st.get('przypomnienie_h', 20)} h nie odpowiada na prośbę "
                         f"{ppl.get(b['adept'], {}).get('imie_nazwisko', '?')} ({_when(b)}). Wysłałem przypomnienie.", "przypomnienie")


# ================================================================ konta (2.28): wspólny link → mail służbowy → hasło

def send_account_link(ctx, c, p, mail, when=None):
    """Mail z jednorazowym linkiem „Ustaw konto” (albo „Ustaw nowe hasło”) na podany adres służbowy. Zwraca '' albo opis problemu."""
    tok = R.account_link(c, p["id"], when)
    url = f"{base_url(ctx, c)}/konto/{tok}"
    first = p["imie_nazwisko"].split()[0]
    new = not p.get("haslo")
    role = "gwarant" if R.can_guarantee(p) else "adept"
    what = ("podłączysz kalendarz (widać tylko zajętość), zaznaczysz, kiedy możesz, i ile spotkań w tygodniu"
            if role == "gwarant" else "zarezerwujesz spotkanie gwaranckie — gwaranta dobiera Sebastian")
    title = "Ustaw swoje konto" if new else "Ustaw nowe hasło"
    intro = (f"Cześć {first}! Rozpoznaliśmy Cię w strukturze: <b>{p['imie_nazwisko']}</b> · {p['stanowisko']}. "
             + (f"Kliknij przycisk i ustaw hasło — potem od razu {what}." if new else "Kliknij przycisk i ustaw nowe hasło."))
    text = (f"Cześć {first}!\n\n{title} w systemie spotkań gwaranckich Feniksów: {url}\n\n"
            f"Link działa {R.LINK_HOURS} h i tylko raz. Jeśli to nie Ty prosił(a)ś o link — po prostu zignoruj tę wiadomość.\n")
    try:
        R.send_mail(ctx, c, mail, f"{title} — spotkania gwaranckie Feniksów", text,
                    html=R.html_mail(title, intro, [("Osoba", p["imie_nazwisko"]), ("Stanowisko", p["stanowisko"]), ("Rola", role)],
                                     [(title, url)],
                                     f"Link działa {R.LINK_HOURS} h i tylko raz. Jeśli to nie Ty prosił(a)ś o link — zignoruj tę wiadomość."))
        return ""
    except Exception as e:
        notify_owner(ctx, f"⚠️ Gwaranci: nie wysłałem linku „{title}” do {p['imie_nazwisko']} ({mail}): {str(e)[:200]}", "konto")
        return str(e)[:300]


# ================================================================ awaryjne umówienie (2.45.14, kaskada 2.45.15)

def _emergency_invite(ctx, c, e, a, gid, url):
    """Jeden mail „Ktoś Cię bardzo potrzebuje” z szybkimi przyciskami Tak / Nie. Zwraca True, gdy wyszedł (albo czeka w kolejce)."""
    import secrets
    g = R.people(c)[gid]
    tok = secrets.token_urlsafe(18)
    c.execute("INSERT INTO awaryjne_linki(token,prosba,gwarant) VALUES(?,?,?)", (tok, e["id"], gid))
    c.commit()
    b = R.emergency_as_booking(e, gid)
    first = g["imie_nazwisko"].split()[0]
    why = f" Od adepta: „{e['notatka']}”." if e["notatka"] else ""
    err = R.send_or_queue(ctx, c, g.get("email", ""), f"Pilne: {a['imie_nazwisko']} potrzebuje gwaranta — {_when(b)}",
                          f"Hej {first}!\n\n{a['imie_nazwisko']} bardzo potrzebuje spotkania gwaranckiego, a w tym terminie nikt nie ma wolnego. "
                          f"Wiem, że formalnie nie masz wtedy czasu — może jednak dasz radę?{why}\n\n" + R.description(ctx, c, b)
                          + f"\n\nTAK, mogę: {url}/awaryjne/{tok}/tak\nNIE, nie dam rady: {url}/awaryjne/{tok}/nie\n",
                          html=R.html_mail("Ktoś Cię bardzo potrzebuje",
                                           f"Hej {first}! <b>{a['imie_nazwisko']}</b> bardzo potrzebuje spotkania gwaranckiego, a w tym terminie "
                                           "nikt nie ma wolnego. Wiem, że formalnie nie masz wtedy czasu — <b>może jednak dasz radę?</b> "
                                           "Odpowiedz jednym kliknięciem.",
                                           _rows(c, b),
                                           [("TAK — mogę", f"{url}/awaryjne/{tok}/tak"), ("NIE — nie dam rady", f"{url}/awaryjne/{tok}/nie")]
                                           + R.calendar_buttons(ctx, c, b, url, tok),
                                           "Spotkanie dostaje pierwsza osoba, która odpowie TAK. Adept od razu dostaje informację o Twojej odpowiedzi."),
                          ics=R._event_ics(ctx, c, b, method="PUBLISH"), method="PUBLISH")
    return not err or "kolejce" in err


def _invite_next(ctx, c, e, a, url, n=1):
    """Dopraszam kolejnych z kolejki (najlepiej dopasowani, jeszcze niepytani). Zwraca listę zaproszonych."""
    asked = {r[0] for r in c.execute("SELECT gwarant FROM awaryjne_linki WHERE prosba=?", (e["id"],))}
    ppl = R.people(c)
    out = []
    for k in R.emergency_candidates(c, ctx.settings(), e["adept"], R.parse(e["start"]), e["minuty"]):
        if len(out) >= n:
            break
        if k["gwarant"] in asked or not ppl[k["gwarant"]].get("email"):
            continue
        if _emergency_invite(ctx, c, e, a, k["gwarant"], url):
            out.append(ppl[k["gwarant"]]["imie_nazwisko"])
    return out


def emergency_request(ctx, c, a, typ, start, place="online", place_text="", note="", when=None):
    """Adept potrzebuje terminu, którego nikt nie ma wolnego. System sam wybiera najlepiej dopasowanych gwarantów
    (`awaryjne_ile`, domyślnie 5) i pisze do nich; każde „Nie” → kolejny gwarant z kolejki. Zwraca (prośba, lista gwarantów)."""
    import secrets
    when = when or R.now(ctx)
    st = ctx.settings()
    minutes = R.TYPES[typ][1]
    if not R.emergency_candidates(c, st, a["id"], start, minutes):
        raise ValueError("Nie mam w tym terminie żadnego gwaranta, do którego mógłbym napisać (urlopy albo spotkania). Wybierz inną godzinę.")
    cur = c.execute("INSERT INTO awaryjne(adept,typ,start,minuty,miejsce,miejsce_opis,notatka,uid,utworzono) VALUES(?,?,?,?,?,?,?,?,?)",
                    (a["id"], typ, R.iso(start), minutes, place, place_text.strip()[:200], note.strip()[:500],
                     f"gwaranci-{secrets.token_hex(8)}@sebastian", when.isoformat(timespec="seconds")))
    c.commit()
    e = R.emergency(c, cur.lastrowid)
    sent = _invite_next(ctx, c, e, a, base_url(ctx, c), int(st.get("awaryjne_ile", 5)))
    if not sent:
        c.execute("UPDATE awaryjne SET status='bez_gwaranta' WHERE id=?", (e["id"],))
        c.commit()
        raise ValueError("Nie udało się wysłać prośby do żadnego gwaranta (brak maili). Zadzwoń proszę do swojego menedżera.")
    notify_owner(ctx, f"🆘 Gwaranci: awaryjna prośba — {a['imie_nazwisko']} · {R.TYPES[typ][0]} · {_when(R.emergency_as_booking(e, ''))}. "
                 f"Napisałem do: {', '.join(sent)}.", "awaryjne")
    return e, sent


def _tell_adept(ctx, c, e, a, subject, intro, buttons=(), outro=""):
    if not a.get("email"):
        return
    b = R.emergency_as_booking(e, "")
    rows = [("Spotkanie", f"{R.TYPES[b['typ']][0]} · {R.dur(b['minuty'])}"), ("Kiedy", _when(b)), ("Gdzie", R.place_label(b))]
    with contextlib.suppress(Exception):
        R.send_mail(ctx, c, a["email"], subject, re.sub(r"<[^>]+>", "", intro) + "\n\n" + "\n".join(f"{k}: {v}" for k, v in rows),
                    html=R.html_mail(subject, intro, rows, buttons, outro))


def emergency_answer(ctx, c, tok, yes, when=None):
    """Odpowiedź gwaranta na prośbę awaryjną. Adept po każdej odpowiedzi dostaje maila: kto może / kto nie.
    „Nie” → prośba idzie do kolejnego gwaranta. Gdy nikt nie może — adept: pilnie zadzwoń do menedżera. Zwraca (tytuł, tekst)."""
    when = when or R.now(ctx)
    ln = R.emergency_link(c, tok)
    e = R.emergency(c, ln["prosba"]) if ln else None
    if not e:
        return "Ten link nie działa", "Nie znalazłem tej prośby."
    ppl = R.people(c)
    a, g = ppl.get(e["adept"], {}), ppl.get(ln["gwarant"], {})
    url = base_url(ctx, c)
    if e["status"] == "przyjeta":
        b = R.booking(c, e["rezerwacja"]) or {}
        kto = ppl.get(b.get("gwarant", ""), {}).get("imie_nazwisko", "inny gwarant")
        return "Już załatwione — dziękujemy!", (f"To spotkanie wziął/wzięła już {kto}. " if b.get("gwarant") != g.get("id") else
                                                "To spotkanie jest już Twoje i potwierdzone. ") + "Dzięki, że chciałeś/chciałaś pomóc!"
    if e["status"] != "otwarta" or R.parse(e["start"]) <= when:
        return "Prośba nieaktualna", "Ten termin już minął albo prośba została zamknięta."
    if ln["odpowiedz"]:
        return "Już zapisane", "Twoja odpowiedź jest już zapisana — dziękujemy!"
    c.execute("UPDATE awaryjne_linki SET odpowiedz=? WHERE token=?", ("tak" if yes else "nie", tok))
    c.commit()
    if not yes:
        nxt = _invite_next(ctx, c, e, a, url, 1)
        left = c.execute("SELECT COUNT(*) FROM awaryjne_linki WHERE prosba=? AND odpowiedz=''", (e["id"],)).fetchone()[0]
        if left:
            _tell_adept(ctx, c, e, a, f"Awaryjne spotkanie: {g.get('imie_nazwisko', 'gwarant')} nie może",
                        f"<b>{g.get('imie_nazwisko', 'Gwarant')}</b> odpowiedział(a), że <b>nie może</b> w tym terminie. "
                        + (f"Pytam kolejną osobę: <b>{nxt[0]}</b>. " if nxt else "")
                        + f"Czekam jeszcze na odpowiedź {left} {'gwaranta' if left == 1 else 'gwarantów'} — dam znać od razu.")
            return "Zapisane", "Dzięki za odpowiedź — pytam kolejnego gwaranta."
        # wszyscy się wypowiedzieli i nikt nie może
        c.execute("UPDATE awaryjne SET status='bez_gwaranta' WHERE id=?", (e["id"],))
        c.commit()
        boss = ppl.get(R.nearest_manager(ppl, e["adept"]), {})
        kogo = boss.get("imie_nazwisko", "swojego menedżera")
        tel = f" (tel. {boss['telefon']})" if boss.get("telefon") else ""
        asked = c.execute("SELECT COUNT(*) FROM awaryjne_linki WHERE prosba=?", (e["id"],)).fetchone()[0]
        _tell_adept(ctx, c, e, a, "PILNE: nikt z gwarantów nie może — zadzwoń do menedżera",
                    f"Zapytałem wszystkich dopasowanych gwarantów ({asked}) i <b>nikt nie może</b> w tym terminie. "
                    f"<b>Pilnie zadzwoń do {kogo}{tel}</b> i powiedz, że nikt z gwarantów nie może — razem znajdziecie rozwiązanie.",
                    [("Wolne terminy", f"{url}/rezerwuj")])
        notify_owner(ctx, f"🆘❌ Gwaranci: nikt nie może na awaryjną prośbę {a.get('imie_nazwisko', '?')} "
                     f"({_when(R.emergency_as_booking(e, ln['gwarant']))}) — zapytałem {asked} os. Adept ma zadzwonić do: {kogo}.", "awaryjne")
        return "Zapisane", "Dzięki za odpowiedź."
    # „TAK”: spotkanie dla tego gwaranta, od razu potwierdzone (zaproszenia i wpisy do kalendarzy jak przy akceptacji)
    import secrets
    cur = c.execute("INSERT INTO rezerwacje(adept,gwarant,typ,start,minuty,miejsce,miejsce_opis,notatka,status,poziom,kategoria,token,uid,"
                    "utworzono) VALUES(?,?,?,?,?,?,?,?,'czeka',?,?,?,?,?)",
                    (e["adept"], g["id"], e["typ"], e["start"], e["minuty"], e["miejsce"], e["miejsce_opis"],
                     ("[awaryjnie] " + e["notatka"]).strip(), R.tier(ppl, g["id"], e["adept"]), R.category(ppl, g["id"], e["adept"]),
                     secrets.token_urlsafe(18), e["uid"], when.isoformat(timespec="seconds")))
    c.execute("UPDATE awaryjne SET status='przyjeta', rezerwacja=? WHERE id=?", (cur.lastrowid, e["id"]))
    c.commit()
    decide(ctx, c, R.booking(c, cur.lastrowid), True)          # adept: „Potwierdzone: … z <gwarant>” + wpis do kalendarza
    for r in c.execute("SELECT * FROM awaryjne_linki WHERE prosba=? AND gwarant!=? AND odpowiedz=''", (e["id"], g["id"])).fetchall():
        other = ppl.get(r["gwarant"], {})
        if other.get("email"):                                 # pozostałym: już załatwione, wpis z kalendarza może zniknąć
            with contextlib.suppress(Exception):
                ob = R.emergency_as_booking(e, other["id"])
                R.send_mail(ctx, c, other["email"], f"Już załatwione: {a.get('imie_nazwisko', '')}, {_when(ob)}",
                            f"{g['imie_nazwisko']} wziął/wzięła to spotkanie — dziękujemy, że byłeś/byłaś gotów/gotowa pomóc.",
                            ics=R._event_ics(ctx, c, ob, method="CANCEL"), method="CANCEL")
    notify_owner(ctx, f"🆘✅ Gwaranci: {g['imie_nazwisko']} wziął/wzięła awaryjne spotkanie z {a.get('imie_nazwisko', '?')} "
                 f"({_when(R.emergency_as_booking(e, g['id']))}).", "awaryjne")
    return "Dziękujemy! 🙌", (f"Spotkanie z {a.get('imie_nazwisko', 'adeptem')} jest Twoje i potwierdzone. Adept dostał wiadomość, "
                              "a w Twojej skrzynce jest mail z przyciskiem „Dodaj do kalendarza”.")
