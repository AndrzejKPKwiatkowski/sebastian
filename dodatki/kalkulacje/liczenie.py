"""Liczenie w portalach: siatka wariantów na osobę (przebieg 1) i PDF-y wybranych wariantów (przebieg 2).

`drv` to przeglądarka (przegladarka.Driver) albo atrapa w testach: open(pid), reload(), setvar(n, v), call(fn, *a), captured, screenshot(p).
"""
import contextlib, json, re
from pathlib import Path

from . import przegladarka as PB
from . import rdzen as R

MONEY = re.compile(r"(?<![\d,])(\d{1,3}(?:[ \u00a0\u202f]\d{3})*,\d\d)\s*zł")


def _amount(s):
    return R.kwota((s or "").replace(" ", " "))


def warta_price(res):
    """Składka wariantu 2 z wyniku wconf: porównywarka (2. kwota), inaczej suma cen zaznaczonych wierszy."""
    rows = (res or {}).get("wiersze") or []
    by_rows = round(sum(_amount(r.get("cena")) for r in rows), 2)
    text = re.sub(r"(?i)wariant\w*\s*(nr\s*)?\d+", " | ", (res or {}).get("razem") or "")    # „Wariant 2 160,50 zł” ≠ 2 160,50
    tops = [_amount(m) for m in MONEY.findall(text)]
    top = tops[1] if len(tops) >= 2 else (tops[0] if len(tops) == 1 else 0)
    return (top or by_rows), by_rows


def warta_code(raw, fallback):
    """Kod zawodu i klasa ze słownika Warty (pierwsza pozycja); inaczej fallback."""
    m = re.search(r'"(?:code|key|value|id|kod)"\s*:\s*"(P\d{1,4})"', raw or "")
    k = re.search(r'"\w*(?:[Cc]lass|[Kk]las)\w*"\s*:\s*"?(\d)', raw or "")
    if m:
        return m.group(1), (k.group(1) if k else fallback[1]), True
    return fallback[0], fallback[1], False


def options_grid(lifes, pzs, tus=(0,)):
    """Wszystkie układy sum od najwyższych: (życie, choroby, uszczerbek)."""
    return [(l, z, u) for l in sorted(set(lifes), reverse=True) for z in sorted(set(pzs), reverse=True) for u in sorted(set(tus), reverse=True)]


def grid_for(p, st):
    """Poziomy sum z celów planera (analiza): życie, choroby (PZ), uszczerbek."""
    c = R.cele(p, st)
    return options_grid(R.poziomy(c["zycie"], st.get("poziomy_zycie", "100,60")), R.poziomy(c["pz"], st.get("poziomy_pz", "100,70,50")),
                        R.poziomy(c["tu"], st.get("poziomy_tu", "100,50")))


def _warta_cfg(drv, st):
    cap = dict(getattr(drv, "captured", {}).get("warta") or {})
    manual = R.liczby(st.get("warta_api", "")) if st.get("warta_api") else []
    if len(manual) == 3:
        cap = {"calc": str(manual[0]), "pageid": str(manual[1]), "aid": str(manual[2])}
    if not cap:
        raise PB.PortalError("Warta: nie rozpoznałem kalkulacji-szablonu. Otwórz w Ustawieniach portali adres strony „Konfiguracja wariantu” "
                             "zapisanej kalkulacji Warta Ochrona.")
    return {"page": f"/life/api/rest/polon/page/{cap['calc']}/{cap['pageid']}/action/variants/VIEW?aid={cap['aid']}",
            "calc": cap["calc"], "aid": cap["aid"], "wait": int(st.get("warta_czekaj_ms", 3500))}


def _warta_person(drv, st, p, log):
    cfg = _warta_cfg(drv, st)
    drv.setvar("__wcfg", cfg)
    code, cls = p["warta_zawod"], p["warta_klasa"]
    note = f"zawód {code}, klasa {cls}"
    if p.get("warta_kod_z_klasy") and p.get("zawod"):
        with contextlib.suppress(Exception):
            code, cls, found = warta_code(drv.call("wzawod", p["zawod"]), (code, cls))
            note = f"zawód {code}, klasa {cls}" + (" (ze słownika Warty)" if found else " (z klasy ryzyka — sprawdź)")
    st_ = drv.call("wperson", p["imie"], p.get("nazwisko") or "-", R.dmy(R.data_ur(p["dob"])), code, cls)
    if any(int(x) >= 400 for x in (st_ or [])):
        raise PB.PortalError(f"Warta nie przyjęła osoby ({st_}).")
    drv.reload()
    drv.setvar("__wcfg", cfg)
    log(f"warta: {R.nazwa(p)} — {note}")
    return cfg, note


def warta(drv, st, people, log, only=None):
    drv.open("warta")
    out = {}
    for i, p in enumerate(people):
        if only is not None and i not in only:
            continue
        cfg, note = _warta_person(drv, st, p, log)
        opts, pdfs = [], {}
        grid = only[i] if only is not None else grid_for(p, st)
        for life, pz, tu in grid:
            res = drv.call("wconf", {"years": p["lata_ochrony"], "life": life, "pz": pz, "tu": tu})
            price, by_rows = warta_price(res)
            opts.append({"zycie": life, "pz": pz, "tu": tu, "lata": p["lata_ochrony"], "skladka": price,
                         "wiersze": (res or {}).get("wiersze", [])[:12], "kontrola": by_rows})
            log(f"warta: {R.nazwa(p)} życie {life} choroby {pz} uszczerbek {tu} → {R.money(price)}")
            if only is not None:
                pdfs[f"{life}_{pz}_{tu}"] = PB.pdf_bytes(drv.call("wpdf"))
        out[str(i)] = {"opcje": opts, "info": note, "pdfy": pdfs}
    return out


def _vienna_p(p, st, life, pz, tu):
    riders = [{"code": "PZ", "v": st.get("vienna_pz_wariant", "PZ_2"), "sum": pz}]
    if tu:
        riders.append({"code": "TUNW", "sum": tu})
    if R.szpital(p, st):
        riders.append({"code": "SZP", "sum": R.szpital(p, st)})
    return {"dob": p["dob"], "prof": p["zawod"], "fn": p["imie"], "ln": p.get("nazwisko") or "-", "life": life, "years": p["lata_ochrony"],
            "riders": riders}


def vienna(drv, st, people, log, only=None):
    drv.open("vienna")
    out = {}
    for i, p in enumerate(people):
        if only is not None and i not in only:
            continue
        opts, pdfs = [], {}
        grid = only[i] if only is not None else grid_for(p, st)
        for life, pz, tu in grid:
            res = drv.call("vcalc", _vienna_p(p, st, life, pz, tu), (R.slug(R.nazwa(p)) if only is not None else None))
            if not isinstance(res, dict) or res.get("err"):
                raise PB.PortalError(f"Vienna ({(res or {}).get('err')}): {str((res or {}).get('info', res))[:200]}")
            opts.append({"zycie": life, "pz": pz, "tu": tu, "lata": p["lata_ochrony"], "skladka": float(res["razem"]),
                         "szpital": R.szpital(p, st), "dodatki": res.get("dodatki", [])})
            log(f"vienna: {R.nazwa(p)} życie {life} choroby {pz} uszczerbek {tu} → {R.money(res['razem'])}")
            if only is not None:
                pdfs[f"{life}_{pz}_{tu}"] = PB.pdf_bytes(drv.call("vpdf", res.get("docId")))
        out[str(i)] = {"opcje": opts, "pdfy": pdfs}
    return out


def simplea_cover_rows(rows):
    """Sumy z wierszy Simplei: FAM_…DTH → życie, …ACC → uszczerbek, choroby (CI/ILL/SER) → PZ. Puste, gdy portal nie podał sum."""
    cov = {"zycie": 0, "pz": 0, "tu": 0}
    for r in rows or []:
        kod, suma = str(r.get("kod") or "").upper(), float(r.get("suma") or 0)
        k = "zycie" if "DTH" in kod else "tu" if "ACC" in kod else "pz" if re.search(r"CI|ILL|SER|CRIT", kod) else None
        if k and suma:
            cov[k] += suma
    return cov


def simplea(drv, st, people, log, only=None):
    drv.open("simplea")
    out = {}
    for i, p in enumerate(people):
        if only is not None and i not in only:
            continue
        tid = p.get("simplea_id") or st.get("simplea_szablon", "")
        if not tid:
            out[str(i)] = {"opcje": [], "info": "brak kalkulacji-szablonu Simplea (Ustawienia portali)"}
            continue
        res = drv.call("scalc", tid, p["dob"], p["wiek"])
        price = max(float(res.get("razem") or 0), float(st.get("simplea_min", 43)))
        out[str(i)] = {"opcje": [{"skladka": price, "wiersze": res.get("wiersze", []), "szablon": tid, "pokrycie": simplea_cover_rows(res.get("wiersze"))}],
                       "info": "minimalna składka Simplei" if price > float(res.get("razem") or 0) else ""}
        log(f"simplea: {R.nazwa(p)} → {R.money(price)}")
        if only is not None:
            out[str(i)]["pdfy"] = {"": PB.pdf_bytes(drv.call("spdf"))}
    return out


def leadenhall(drv, st, people, log, only=None):
    drv.open("leadenhall")
    out = {}
    for i, p in enumerate(people):
        if not p.get("dochod"):
            continue
        opts = []
        cel = R.cele(p, st)["l4"]
        for ttd in R.poziomy(cel, st.get("poziomy_l4", "100,75"), 500, 1000):
            res = drv.call("lhq", {"dob": R.dmy(R.data_ur(p["dob"])), "job": p["lh_job"], "cls": p["lh_klasa"], "ttd": ttd,
                                   "ptd": int(st.get("lh_trwala", 100000)), "wait": "_30_DAYS", "comp": "_24_MONTHS", "inst": "_12"})
            base = next((o for o in (res or []) if o.get("wariant") == "BAZA"), (res or [None])[0])
            if not base:
                raise PB.PortalError("Leadenhall nie zwrócił oferty — otwórz raz formularz „Nowa kalkulacja” Utrata Dochodu.")
            opts.append({"ttd": ttd, "ptd": int(st.get("lh_trwala", 100000)), "skladka": float(base["miesiecznie"]), "rocznie": float(base["rocznie"])})
            log(f"leadenhall: {R.nazwa(p)} świadczenie {ttd} zł/mies. → {R.money(base['miesiecznie'])}")
        out[str(i)] = {"opcje": opts, "info": f"zawód {p['lh_job']}, {p['lh_klasa']}"}
    return out


RUN = {"warta": warta, "vienna": vienna, "simplea": simplea, "leadenhall": leadenhall}


def grid_pass(drv, st, people, portals, log, results=None):
    """Przebieg 1: wszystkie warianty. Błąd jednego portalu nie zatrzymuje pozostałych."""
    results = results or {}
    for pid in R.KOLEJNOSC:
        if pid not in portals:
            continue
        try:
            results[pid] = {"status": "ok", "osoby": RUN[pid](drv, st, people, log), "komunikat": ""}
        except Exception as e:
            msg = str(e) if isinstance(e, PB.PortalError) else f"{type(e).__name__}: {str(e)[:240]}"
            results[pid] = {"status": "blad", "osoby": {}, "komunikat": msg}
            log(f"{pid}: ❌ {msg}")
            with contextlib.suppress(Exception):
                drv.screenshot(Path(st.get("_folder", ".")) / f"blad_{pid}.png", pid)
    return results


def pdf_pass(drv, st, people, chosen, folder, log):
    """Przebieg 2: PDF-y wariantów wybranych do propozycji. chosen = {portal: {osoba: [[życie, pz, uszczerbek], …] | True}}.
    → {portal: {osoba: {"życie_pz_uszczerbek" | "": ścieżka}}}"""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    saved = {}
    for pid in ("warta", "vienna", "simplea"):
        want = chosen.get(pid) or {}
        if not want:
            continue
        try:
            only = {int(k): ([tuple(x) for x in v] if isinstance(v, list) else None) for k, v in want.items()}
            res = RUN[pid](drv, st, people, log, only=only)
            for k, v in res.items():
                p = people[int(k)]
                for key, data in (v.get("pdfy") or {}).items():
                    extra = ("_" + "_".join(f"{int(x) // 1000}k" for x in key.split("_"))) if key and len(v.get("pdfy")) > 1 else ""
                    path = folder / f"{pid.title()}_{R.slug(p.get('nazwisko') or '')}_{R.slug(p['imie'])}_{p['wiek']}{extra}.pdf"
                    path.write_bytes(data)
                    saved.setdefault(pid, {}).setdefault(k, {})[key] = str(path)
                    log(f"{pid}: PDF {path.name}")
        except Exception as e:
            log(f"{pid}: PDF się nie udał — {str(e)[:200]}")
            saved.setdefault("_bledy", {})[pid] = str(e)[:200]
    return saved
