"""Plany finansowe — zakładka w panelu Andrzeja (/plany) i w panelu Gwarantów dla adeptów z uprawnieniem „plany”
(owner: każdy widzi tylko swoje plany; katalog ofert tylko do wyboru, import i edycja — Andrzej)."""
import contextlib, hmac, importlib, json, re, secrets
from pathlib import Path
from urllib.parse import quote

import jinja2
from flask import abort, redirect, request, send_file, session

from . import audyt as A
from . import karta as K
from . import obliczenia as O
from . import oferty as OF

_ENV = jinja2.Environment(loader=jinja2.FileSystemLoader(str(Path(__file__).parent / "szablony")), autoescape=True)
_ENV.filters["zl"] = O.zl
POZIOMY = ["najniższe ryzyko", "niskie ryzyko", "średnie ryzyko", "wysokie ryzyko", "najwyższe ryzyko"]
MAX_PDF = 25 * 1024 * 1024


def lines(rows, keys):
    return "\n".join("; ".join(str(r.get(k, "") if not isinstance(r.get(k), float) else f"{r[k]:g}") for k in keys) for r in rows or [])


def parse_lines(txt, keys, nums=()):
    out = []
    for ln in (txt or "").splitlines():
        parts = [p.strip() for p in ln.split(";")]
        if not parts or not parts[0]:
            continue
        row = {}
        for i, k in enumerate(keys):
            v = parts[i] if i < len(parts) else ""
            row[k] = (int(K.num(v)) if k in ("miesiace", "wiek") else round(K.num(v))) if k in nums else v
        out.append(row)
    return out


def from_form(dane, fm):
    num = lambda k: round(K.num(fm.get(k)))  # noqa: E731
    dane["klient"] = (fm.get("klient") or dane.get("klient") or "").strip()[:120]
    for k in ("dochod", "wydatki", "saldo", "rezerwa_aktualna", "rezerwa_cel", "do_dyspozycji", "kapital_start", "kredyt_rata"):
        dane[k] = num(k)
    dane["przeznaczam"] = {k: num("p_" + k) for k in ("rezerwa", "zabezpieczenie", "oszczednosci", "inwestycje")}
    if not dane["do_dyspozycji"]:
        dane["do_dyspozycji"] = sum(dane["przeznaczam"].values())
    dane["osoby"] = parse_lines(fm.get("osoby"), ["imie", "nazwisko", "wiek", "zawod", "dochod"], ("wiek", "dochod"))
    dane["cele"] = parse_lines(fm.get("cele"), ["nazwa", "kwota", "posiadane", "miesiace"], ("kwota", "posiadane", "miesiace"))
    dane["majatek"] = parse_lines(fm.get("majatek"), ["nazwa", "kwota"], ("kwota",))
    dane["wydatki_lista"] = parse_lines(fm.get("wydatki_lista"), ["nazwa", "kwota"], ("kwota",))
    dane["zabezpieczenie_cele"] = parse_lines(fm.get("zabezpieczenie_cele"), ["osoba", "zgon", "choroby", "uszczerbek"],
                                              ("zgon", "choroby", "uszczerbek"))
    dane["uwagi"] = [x.strip() for x in (fm.get("uwagi") or "").splitlines() if x.strip()][:8]
    dane["polisy_posiadane"] = (fm.get("polisy_posiadane") or "").strip()[:800]
    dane["email_klienta"] = (fm.get("email_klienta") or "").strip()[:160]
    if dane["email_klienta"] and not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", dane["email_klienta"]):
        dane["email_klienta"] = ""
    dane["list"] = (fm.get("list") or "").strip()[:2500]
    dane["list_wlacz"] = bool(fm.get("list_wlacz"))
    dane["planer"] = {"imie_nazwisko": (fm.get("pl_imie") or "").strip()[:80], "licencja": (fm.get("pl_licencja") or "").strip()[:80],
                      "telefon": (fm.get("pl_telefon") or "").strip()[:40], "email": (fm.get("pl_email") or "").strip()[:120],
                      "effp": bool(fm.get("pl_effp"))}
    audyt = []
    for i in range(int(K.num(fm.get("audyt_n")) or 0)):
        if fm.get(f"a{i}_usun"):
            continue
        old = (dane.get("audyt") or [])[i] if i < len(dane.get("audyt") or []) else {}
        item = dict(old)
        item.update({"produkt": (fm.get(f"a{i}_produkt") or "").strip()[:120], "opis": (fm.get(f"a{i}_opis") or "").strip()[:200],
                     "skladka_roczna": round(K.num(fm.get(f"a{i}_skladka"))), "rodzaj": fm.get(f"a{i}_rodzaj") or item.get("rodzaj", "inna"),
                     "ocena": fm.get(f"a{i}_ocena") if fm.get(f"a{i}_ocena") in A.OCENY else "DO WERYFIKACJI",
                     "odp_krotko": (fm.get(f"a{i}_odp_krotko") or "").strip()[:160],
                     "dobre": A.from_lines(fm.get(f"a{i}_dobre")), "uwaga": A.from_lines(fm.get(f"a{i}_uwaga")),
                     "odpowiedz": A.from_lines(fm.get(f"a{i}_odpowiedz"))})
        audyt.append(item)
    n = int(K.num(fm.get("audyt_n")) or 0)
    dane["audyt"] = audyt + list((dane.get("audyt") or [])[n:])     # polisy dodane w tle po otwarciu formularza zostają
    dane["audyt_uzupelnic"] = A.from_lines(fm.get("audyt_uzupelnic"))
    dane["audyt_bez_brakow"] = bool(fm.get("audyt_bez_brakow"))
    poziom = fm.get("test_poziom") or ""
    dane["test"] = {"zdany": bool(fm.get("test_zdany")), "poziom": poziom if poziom in POZIOMY else ""}
    for k in ("kredyt", "ike_ma", "ikze_ma", "emerytura"):
        dane[k] = bool(fm.get(k))
    kp = dane.setdefault("kpp", {})
    kp["lata"] = int(K.num(fm.get("kpp_lata")) or 20)
    kp["kwota"] = num("kpp_kwota") or dane["przeznaczam"]["inwestycje"]
    kp["zysk"] = num("kpp_zysk")
    kp["gwarantowana"] = num("kpp_gwarantowana")
    dane["kalkulacja_id"] = fm.get("kalkulacja_id") or ""
    osoby_u = []
    for n in range(4):
        row = {k: (fm.get(f"u{n}_{k}") or "").strip() for k in UB_POLA}
        if row["imie"]:
            osoby_u.append(row)
    dane["ubezp"] = {"osoby": osoby_u, "budzet": round(K.num(fm.get("u_budzet"))), "stale": (fm.get("u_stale") or "").strip()[:500],
                     "portale": [p for p in PORTALE if fm.get(f"u_p_{p}")] or list(PORTALE)}
    dane["oferty_ids"] = [x for x in fm.getlist("oferty") if x.isdigit()][:12]
    return dane


UB_POLA = ("imie", "nazwisko", "dob", "zawod", "klasa", "lata", "cel_pz", "cel_tu", "cel_zycie", "kredyt", "dodatkowe")
PORTALE = {"warta": "Warta", "vienna": "Vie na Życie", "simplea": "Simplea", "leadenhall": "Leadenhall"}


def ubezp_defaults(dane):
    """Formularz ubezpieczeń wstępnie z karty: osoby, sumy docelowe (zgon / choroby / uszczerbek), budżet na zabezpieczenie."""
    u = dict(dane.get("ubezp") or {})
    if u.get("osoby"):
        return u
    zc = dane.get("zabezpieczenie_cele") or []
    osoby = []
    for n, o in enumerate(dane.get("osoby") or []):
        if not o.get("imie"):
            continue
        cel = next((z for z in zc if z.get("osoba") and z["osoba"].split()[0].lower() == o["imie"].split()[0].lower()), zc[n] if n < len(zc) else {})
        osoby.append({"imie": o["imie"], "nazwisko": o.get("nazwisko", ""), "dob": "", "zawod": o.get("zawod", ""), "klasa": "1", "lata": "",
                      "cel_pz": cel.get("choroby") or "", "cel_tu": cel.get("uszczerbek") or "", "cel_zycie": cel.get("zgon") or "",
                      "kredyt": "", "dodatkowe": ""})
    u.update(osoby=osoby, budzet=u.get("budzet") or (dane.get("przeznaczam") or {}).get("zabezpieczenie") or "",
             stale=u.get("stale", ""), portale=u.get("portale") or list(PORTALE))
    return u


def register(app, ctx, prefix="/plany", back=("/", "← Panel Sebastiana"), owner=None, admin=True):
    M = importlib.import_module(__name__.rsplit(".", 1)[0])
    who = (lambda: str(owner()[0])) if owner else (lambda: None)

    def csrf():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(24)
        return session["csrf"]

    def check():
        if not hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", "-")):
            abort(400)

    def page(name, **kw):
        return _ENV.get_template(name).render(prefix=prefix, back=back, csrf=csrf(), STATUS=M.STATUS, admin=admin, O=O,
                                              info=request.args.get("info", ""), **kw)

    def go(path="", info=""):
        return redirect(f"{prefix}{path}" + ("?info=" + quote(info) if info else ""))

    def load(pid):
        row = M.get(ctx, pid)
        if not row or (owner and row["wlasciciel"] != who()):
            abort(404)
        return row

    @app.route(prefix, endpoint="plany_lista")
    def index():
        with contextlib.closing(M.con(ctx)) as c:
            q, args = "SELECT id, klient, status, zmieniono, wlasciciel_nazwa, plik FROM plany", ()
            if owner:
                q, args = q + " WHERE wlasciciel=?", (who(),)
            rows = [dict(r) for r in c.execute(q + " ORDER BY id DESC LIMIT 80", args)]
        return page("lista.html", rows=rows, busy=any(r["status"] == "czytam" for r in rows), tab="lista")

    @app.route(prefix + "/nowy", methods=["POST"], endpoint="plany_nowy")
    def new():
        check()
        f = request.files.get("karta")
        data = f.read(MAX_PDF + 1) if f and f.filename else None
        if data and len(data) > MAX_PDF:
            return go("", "Plik karty jest za duży (maks. 25 MB).")
        if data and not data.startswith(b"%PDF"):
            return go("", "Karta analizy musi być plikiem PDF.")
        klient = (request.form.get("klient") or "").strip()
        if not data and not klient:
            return go("", "Wgraj kartę analizy (PDF) albo wpisz imiona klientów.")
        pid = M.new_plan(ctx, klient, data, f.filename if data else "", *(map(str, owner()) if owner else ("", "")))
        return go(f"/{pid}", "Sebastian czyta kartę analizy lokalnym modelem — strona odświeży się sama." if data else "")

    @app.route(prefix + "/<int:pid>", endpoint="plany_plan")
    def detail(pid):
        row = load(pid)
        dane = M.jload(row["dane"], {})
        st = M.settings(ctx)
        with contextlib.closing(M.con(ctx)) as c:
            sugg = OF.suggest(c, dane) if dane else []
            all_of = [dict(r) for r in c.execute("SELECT * FROM oferty WHERE aktywna=1 ORDER BY lokalizacja, cena LIMIT 300")]
        kalk = M.kalkulacje_list(who() if owner else None)
        rz = O.rezerwa(dane) if dane else None
        cele, tot = O.cele(dane, st) if dane else ([], {})
        kp = O.kpp(dane, st) if dane else None
        from . import prezentacja as P
        pl = P.planer(dane, st) if not owner else dict({"imie_nazwisko": "", "licencja": "", "telefon": "", "email": "", "effp": False},
                                                      **(dane.get("planer") or {}))
        braki = A.braki(dane, M.insurance_for(ctx, dane.get("kalkulacja_id"))) if dane else []
        return page("plan.html", row=row, dane=dane, rz=rz, cele=cele, tot=tot, kp=kp, kalk=kalk, sugg=sugg, all_of=all_of,
                    pl=pl, A=A, braki=braki, pol_busy=M.policies_busy(pid), ub=ubezp_defaults(dane), PORTALE=PORTALE, kstatus=kalk_status(dane),
                    sel={str(x) for x in dane.get("oferty_ids") or []}, POZIOMY=POZIOMY, lines=lines,
                    busy=row["status"] in ("czytam", "liczy"), tab="plan")

    def kalk_status(dane):
        kid = dane.get("kalkulacja_id")
        k = M.kalkulacje_mod()
        if not (k and kid):
            return None
        mod, kctx = k
        with contextlib.suppress(Exception), contextlib.closing(mod.con(kctx)) as c:
            r = c.execute("SELECT status, dziennik FROM kalkulacje WHERE id=?", (int(kid),)).fetchone()
            if r:
                return {"status": r["status"], "log": [x for x in (r["dziennik"] or "").splitlines() if x.strip()][-8:]}
        return None

    @app.route(prefix + "/<int:pid>/zapisz", methods=["POST"], endpoint="plany_zapisz")
    def save(pid):
        check()
        row = load(pid)
        dane = from_form(M.jload(row["dane"], {}) or K.defaults(M.settings(ctx)), request.form)
        M.save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False), klient=dane["klient"] or row["klient"])
        if request.form.get("generuj") and request.form.get("licz_ubezp") and any(o.get("dob") for o in dane["ubezp"]["osoby"]):
            try:
                kid = M.start_insurance(ctx, pid, *(map(str, owner()) if owner else ("", "")))
            except Exception as e:
                return go(f"/{pid}", f"Nie zleciłem kalkulacji ({str(e)[:160]}) — możesz wygenerować plan bez niej.")
            return go(f"/{pid}", f"Liczę ubezpieczenia w portalach (kalkulacja nr {kid}) i KPP — plan złoży się sam, strona odświeża się co 15 s.")
        if request.form.get("generuj"):
            try:
                M.generate(ctx, pid)
            except Exception as e:
                M.save(ctx, pid, blad=f"Nie wygenerowałem prezentacji: {type(e).__name__}: {str(e)[:200]}")
                return go(f"/{pid}", "Błąd przy generowaniu prezentacji — szczegóły na górze strony.")
            return go(f"/{pid}", "Prezentacja gotowa — pobierz PPTX i zaimportuj w Google Prezentacjach.")
        return go(f"/{pid}", "Zapisane.")

    @app.route(prefix + "/<int:pid>/oferta-vienny", methods=["POST"], endpoint="plany_oferta_vienny")
    def vienna_offer(pid):
        check()
        row = load(pid)
        f = request.files.get("oferta")
        data = f.read(MAX_PDF + 1) if f and f.filename else b""
        if not data.startswith(b"%PDF") or len(data) > MAX_PDF:
            return go(f"/{pid}", "Wgraj PDF oferty z kalkulatora Vienny (Salsa → Generuj ofertę → Pobierz).")
        from . import oferta_kpp as OK
        path = M.folder(ctx, pid) / "oferta_vienna_kpp.pdf"
        path.write_bytes(data)
        o = OK.read(ctx, path, M.folder(ctx, pid) / "oferta")
        dane = OK.apply(M.jload(row["dane"], {}), o)
        M.save(ctx, pid, dane=json.dumps(dane, ensure_ascii=False))
        found = ", ".join(f"{k}: {O.zl(v) if k != 'lata' else v}" for k, v in dane["kpp"]["oferta"].items() if v) or "brak liczb"
        return go(f"/{pid}", f"Oferta Vienny wczytana ({found}). Strony oferty trafią do prezentacji.")

    @app.route(prefix + "/<int:pid>/polisy", methods=["POST"], endpoint="plany_polisy")
    def policies(pid):
        check()
        load(pid)
        files = []
        for f in request.files.getlist("polisy")[:12]:
            if not f or not f.filename:
                continue
            data = f.read(MAX_PDF + 1)
            ok = data.startswith(b"%PDF") or data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n"
            if ok and len(data) <= MAX_PDF:
                files.append((data, f.filename))
        if not files:
            return go(f"/{pid}", "Wgraj polisy jako PDF albo zdjęcia (JPG/PNG).")
        M.add_policies_bg(ctx, pid, files)
        return go(f"/{pid}", f"Sebastian czyta {len(files)} polis(y) lokalnym modelem — pojawią się w audycie za chwilę.")

    @app.route(prefix + "/<int:pid>/od-nowa", methods=["POST"], endpoint="plany_od_nowa")
    def reread(pid):
        check()
        row = load(pid)
        if not row["karta"]:
            return go(f"/{pid}", "Ten plan nie ma wgranej karty analizy.")
        M.save(ctx, pid, status="czytam", blad="")
        return go(f"/{pid}", "Czytam kartę jeszcze raz.")

    @app.route(prefix + "/<int:pid>/pobierz", endpoint="plany_pobierz")
    def download(pid):
        row = load(pid)
        p = Path(row["plik"] or "")
        base = M.folder(ctx, pid).resolve()
        if not row["plik"] or not p.is_file() or base not in p.resolve().parents:
            abort(404)
        return send_file(p, as_attachment=True, download_name=p.name, max_age=0)

    @app.route(prefix + "/<int:pid>/mail/<int:n>", endpoint="plany_mail")
    def mail(pid, n):
        row = load(pid)
        info = M.jload(row["dane"], {}).get("maile") or {}
        files = info.get("maile") or []
        if n not in (1, 2) or len(files) < n:
            abort(404)
        p = Path(files[n - 1])
        if not p.is_file() or M.folder(ctx, pid).resolve() not in p.resolve().parents:
            abort(404)
        return send_file(p, as_attachment=True, download_name=p.name, mimetype="message/rfc822", max_age=0)

    @app.route(prefix + "/<int:pid>/usun", methods=["POST"], endpoint="plany_usun")
    def delete(pid):
        check()
        load(pid)
        import shutil
        with M.LOCK, contextlib.closing(M.con(ctx)) as c:
            c.execute("DELETE FROM plany WHERE id=?", (pid,))
            c.commit()
        shutil.rmtree(M.folder(ctx, pid), ignore_errors=True)
        return go("", "Plan usunięty.")

    if not admin:
        return

    @app.route(prefix + "/dokumenty", methods=["GET", "POST"], endpoint="plany_dokumenty")
    def documents():
        from . import maile as ML, owu as W
        if request.method == "POST":
            check()
            act = request.form.get("akcja")
            kat, prod = request.form.get("kategoria", ""), request.form.get("produkt", "")
            try:
                if act == "dodaj":
                    n = 0
                    for f in request.files.getlist("pliki")[:20]:
                        if f and f.filename:
                            ML.lib_add(ctx, kat, prod, f.filename, f.read(MAX_PDF))
                            n += 1
                    return go("/dokumenty", f"Wgrano plików: {n}.")
                if act == "usun":
                    ML.lib_remove(ctx, kat, prod, request.form.get("plik", ""))
                    return go("/dokumenty", "Usunięte.")
                if act == "zrodlo":
                    W.add_source(ctx, prod, kat, request.form.get("url", ""))
                    return go("/dokumenty", "Źródło dodane — kliknij „Pobierz najświeższe OWU teraz”.")
                if act == "pobierz":
                    r = W.update(ctx, log=lambda *_: None)
                    return go("/dokumenty", f"Pobrane/zmienione: {r['pobrane']}, bez zmian: {r['bez_zmian']}, nie udało się: {len(r['bledy'])}.")
            except ValueError as e:
                return go("/dokumenty", str(e))
        files = {(k, p): ML.lib_files(ctx, k, p) for k in ML.KATEGORIE for p in ML.PRODUKTY}
        return page("dokumenty.html", PRODUKTY=ML.PRODUKTY, KATEGORIE=ML.KATEGORIE, files=files, man=W.manifest(ctx), tab="dokumenty")

    @app.route(prefix + "/oferty", methods=["GET", "POST"], endpoint="plany_oferty")
    def offers():
        if request.method == "POST":
            check()
            with contextlib.closing(M.con(ctx)) as c:
                act = request.form.get("akcja")
                if act == "lion_brick":
                    f = request.files.get("plik")
                    if not f or not f.filename.lower().endswith(".xlsx"):
                        return go("/oferty", "Wgraj plik XLSX z ofertą Lion & Brick.")
                    try:
                        n = OF.import_lion_brick(c, f.read(MAX_PDF), M.now())
                    except Exception as e:
                        return go("/oferty", f"Nie wczytałem arkusza: {str(e)[:200]}")
                    return go("/oferty", f"Wczytano {n} wolnych lokali Lion & Brick (sprzedane i zarezerwowane pominięte).")
                if act == "dodaj":
                    try:
                        OF.add_manual(c, request.form, M.now())
                    except ValueError as e:
                        return go("/oferty", str(e))
                    return go("/oferty", "Oferta dodana.")
                if act == "wylacz":
                    c.execute("UPDATE oferty SET aktywna=0 WHERE id=?", (int(request.form.get("id") or 0),))
                    c.commit()
                    return go("/oferty", "Oferta ukryta.")
        with contextlib.closing(M.con(ctx)) as c:
            rows = [dict(r) for r in c.execute("SELECT * FROM oferty WHERE aktywna=1 ORDER BY zrodlo, lokalizacja, cena")]
        return page("oferty.html", rows=rows, tab="oferty")
