"""Liczenie w portalach: siatka wariantów na osobę (przebieg 1) i PDF-y wybranych wariantów (przebieg 2).

`drv` to przeglądarka (przegladarka.Driver) albo atrapa w testach: open(pid), reload(), setvar(n, v), call(fn, *a), captured, screenshot(p).
"""
import contextlib, difflib, json, re, time
from pathlib import Path

from . import przegladarka as PB
from . import rdzen as R, zawody as Z

MONEY = re.compile(r"(?<![\d,])(\d{1,3}(?:[ \u00a0\u202f]\d{3})*,\d\d)\s*zł")


def _amount(s):
    return R.kwota((s or "").replace(" ", " "))


def warta_variants(text):
    """Kwoty wariantów z porównywarki Warty: „Ubezpieczony 1 78,26 zł 2 148,82 zł … mies” → [78.26, 148.82].
    Numer wariantu stoi tuż przed kwotą — bez tego „2 148,82” czytało się jako 2 148,82 zł (2.45.1)."""
    t = re.sub(r"\s+", " ", str(text or ""))
    m = re.search(r"(?<!\d)1 (\d{1,3}(?: \d{3})*,\d\d) ?zł 2 (\d{1,3}(?: \d{3})*,\d\d) ?zł", t)
    if m:
        return [_amount(m.group(1)), _amount(m.group(2))]
    one = re.search(r"Ubezpieczony (\d) (\d{1,3}(?: \d{3})*,\d\d) ?zł", t)   # 2.46.5: jedna kolumna — „Ubezpieczony 2 261,06 zł”
    if one:
        return [_amount(one.group(2))]
    return []


def warta_divider(res):
    """Ile rat w roku ma składka (2.45.1): najpierw napis przy kwotach porównywarki („mies”, „rok”, „kwart”, „półr”),
    potem wybrana wartość pola „Częstotliwość”. Bez pewnej informacji — miesięczna (1)."""
    razem = str((res or {}).get("razem") or "")
    tail = razem[razem.rfind("zł"):] if "zł" in razem else razem
    for pat, div in ((r"(?i)mies", 1), (r"(?i)półr|polr", 6), (r"(?i)kwart", 3), (r"(?i)\brok|rocz", 12)):
        if re.search(pat, tail):
            return div
    rows = (res or {}).get("wiersze") or []
    text = " ".join(f"{r.get('wartosc', '')}" for r in rows if re.search(r"(?i)częstotliwo", r.get("nazwa", "")))
    text += " " + str((res or {}).get("czestotliwosc") or "").split("|")[0]
    if re.search(r"(?i)półrocz|polrocz|SEMI|HALF", text):
        return 6
    if re.search(r"(?i)kwarta|QUARTER", text):
        return 3
    if re.search(r"(?i)\broczn|jednorazow|ANNUAL|YEAR", text):
        return 12
    return 1


def warta_price(res):
    """Składka MIESIĘCZNA wariantu 2 z wyniku wconf: porównywarka (2. kwota), inaczej suma cen zaznaczonych wierszy;
    przy składce rocznej/półrocznej/kwartalnej w szablonie — przeliczona na miesiąc. → (miesięczna, suma wierszy, dzielnik)"""
    rows = [r for r in (res or {}).get("wiersze") or [] if not re.search(r"(?i)częstotliwo|^składk|^okres", r.get("nazwa", ""))]
    by_rows = round(sum(_amount(r.get("cena")) for r in rows), 2)
    variants = warta_variants((res or {}).get("razem"))
    if variants:
        top = variants[-1]
    else:
        text = re.sub(r"(?i)wariant\w*\s*(nr\s*)?\d+", " | ", (res or {}).get("razem") or "")    # „Wariant 2 160,50 zł” ≠ 2 160,50
        tops = [_amount(m) for m in MONEY.findall(text)]
        top = tops[1] if len(tops) >= 2 else (tops[0] if len(tops) == 1 else 0)
    div = warta_divider(res)
    return round((top or by_rows) / div, 2), round(by_rows / div, 2), div


def warta_code(raw, fallback):
    """Kod zawodu i klasa ze słownika Warty (pierwsza pozycja); inaczej fallback."""
    m = re.search(r'"(?:code|key|value|id|kod)"\s*:\s*"([A-Z]{1,2}\d{1,4})"', raw or "")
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
            "calc": cap["calc"], "obj": cap["pageid"], "aid": cap["aid"], "wait": int(st.get("warta_czekaj_ms", 3500))}


def _warta_person(drv, st, p, log):
    cfg = _warta_cfg(drv, st)
    drv.setvar("__wcfg", cfg)
    code, cls = p["warta_zawod"], p["warta_klasa"]
    note = f"zawód {code}, klasa {cls}"
    if p.get("warta_kod_z_klasy") and p.get("zawod"):
        with contextlib.suppress(Exception):
            raws = [drv.call("wzawod", q) for q in Z.warta_szukaj(p["zawod"])]
            codes, klasy = Z.warta_lista(raws)
            first = warta_code(raws[0] if raws else "", (code, cls))
            kod, skad = Z.dopasuj(getattr(drv, "ctx", None), "Warta", p["zawod"], codes,
                                  rules=lambda z, c: (first[0], first[2]), log=log)
            if kod:
                code, cls = kod, klasy.get(kod, first[1] if first[0] == kod else cls)
                note = f"zawód „{p['zawod']}” → {code} {codes.get(code, '')}, klasa {cls} (słownik Warty, {skad})"
            else:
                note = f"zawód {code}, klasa {cls} (z klasy ryzyka — sprawdź; w słowniku Warty: {len(codes)} podobnych)"
                if not codes:                              # do raportu: co odpowiedział słownik Warty (2.45.6)
                    log("warta: słownik zawodów — " + " · ".join(f"„{q}”: {len(r or '')} zn. {(r or '')[:160]!r}"
                                                                for q, r in zip(Z.warta_szukaj(p["zawod"]), raws)))
    st_ = drv.call("wperson", p["imie"], p.get("nazwisko") or "-", R.dmy(R.data_ur(p["dob"])), code, cls)
    if any(int(x) >= 400 for x in (st_ or [])):
        raise PB.PortalError(f"Warta nie przyjęła osoby ({st_}).")
    drv.reload()
    drv.setvar("__wcfg", cfg)
    log(f"warta: {R.nazwa(p)} — {note}")
    return cfg, note


def warta_okienka(drv, log=None):
    """2.46.4: okienka eAgenta przykrywające pola sum. Informacyjne zamykam (×/OK/Zamknij), ładowanie przeczekuję; okienka,
    które czegoś chcą (akceptacja, zgoda, zatwierdzenie…) — nie ruszam, tylko przerywam z jego treścią."""
    r = drv.call("wmodalClear")
    for o in r.get("okienka", []):
        if log:
            log(f"warta: okienko — {o[:250]}")
    if not r.get("ok"):
        raise RuntimeError(f"Warta pokazuje okienko, którego nie zamykam sam: „{r.get('tekst', '')[:250]}” "
                           f"(przyciski: {', '.join(r.get('przyciski', [])) or 'brak'}). Nie podaję składki, żeby nie pokazać złej kwoty.")


WARTA_PZ = "PZR_PLUS_UNI"          # 2.47.0 (decyzja Agi): poważne zachorowanie ZAWSZE w katalogu otwartym (10 000–1 000 000 zł)
NW_MIN = 10000


def warta_plan(c, log=None):
    """Sumy do ustawienia w Warcie: ZU życie, PZR_PLUS_UNI choroby, NW1 uszczerbek do 100 000, NW nadwyżka ponad 100 000
    (min. 10 000 — mniejszą nadwyżkę zaokrąglam w górę i piszę o tym w dzienniku)."""
    risks = {"ZU": int(c["life"])}
    if c["pz"] > 0:
        risks[WARTA_PZ] = int(c["pz"])
    if c["tu"] > 0:
        risks["NW1"] = int(min(c["tu"], 100000))
    if c["tu"] > 100000:
        nad = int(c["tu"] - 100000)
        if nad < NW_MIN:
            if log:
                log(f"warta: nadwyżka uszczerbku {nad} zł < minimum {NW_MIN} zł — ustawiam znaczny uszczerbek (NW) na {NW_MIN} zł")
            nad = NW_MIN
        risks["NW"] = nad
    return {"years": int(c["years"]), "risks": risks, "keepGroups": ["HOSPITAL_STAY"] if c.get("szpital") else []}


ZU_MIN = 50000


def warta_life(life, st):
    """2.47.3 (Aga, 17.12): śmierć (ZU) w Warcie to 500 zł albo od 50 000 zł w górę — kwoty pomiędzy Warta oznacza
    „Niepoprawna wartość”. Poniżej 50 000: domyślnie 50 000 (ustawienie warta_zycie_ponizej_min = "500" → 500 zł)."""
    life = int(life)
    if life <= 500 or ZU_MIN <= life:
        return max(life, 500)
    return 500 if str(st.get("warta_zycie_ponizej_min", "50000")).strip() == "500" else ZU_MIN


def freq_div(text):
    """Dzielnik do składki miesięcznej z w.paymentFrequencyCode („miesięczna”, „kwartalna”, „półroczna”, „roczna”)."""
    t = str(text or "")
    for pat, div in ((r"(?i)mies|MONTH", 1), (r"(?i)półr|polr|SEMI|HALF", 6), (r"(?i)kwart|QUARTER", 3), (r"(?i)rocz|ANNUAL|YEAR", 12)):
        if re.search(pat, t):
            return div
    return 1


def warta_conf(drv, c, wait_ms=3500, log=None):
    """2.47.0: sumy w Warcie przez stan serwera (metoda sprawdzona na żywym eAgencie 17.12): jeden wariant (wybrany), okres,
    szpital, zbędne ryzyka wyłączone, sumy z planu, weryfikacja ponownym GET stanu; składka z aggregatedPremium, nie z ekranu.
    Atrapa w testach (bez prawdziwej przeglądarki) — stara ścieżka wconf."""
    if not hasattr(drv, "type_text"):
        return drv.call("wconf", c)
    want = warta_plan(c, log)
    r = drv.call("wsConfigure", want)
    if log:
        for line in r.get("log") or []:
            log("warta: " + str(line)[:400])
    if not r.get("ok"):
        raise RuntimeError(f"Warta nie przyjęła sum (życie {c['life']}, choroby {c['pz']}, uszczerbek {c['tu']}): "
                           + " · ".join(r.get("bad") or []) + ". Nie podaję składki, żeby nie pokazać złej kwoty.")
    div = freq_div(r.get("czestotliwosc"))
    mies = round(float(r.get("skladka") or 0) / div, 2)
    return {"api": True, "skladka": r.get("skladka"), "mies": mies, "dzielnik": div, "czestotliwosc": str(r.get("czestotliwosc") or ""),
            "razem": "", "wiersze": [{"nazwa": x.split("=")[0], "wartosc": x.split("=")[-1], "wl": True, "cena": ""}
                                     for x in r.get("wlaczone") or []], "sprawdzone": True, "wariant": r.get("vid")}


def warta(drv, st, people, log, only=None):
    drv.open("warta")
    out = {}
    for i, p in enumerate(people):
        if only is not None and i not in only:
            continue
        cfg, note = _warta_person(drv, st, p, log)
        opts, pdfs = [], {}
        grid = only[i] if only is not None else grid_for(p, st)
        bledy, seen = [], set()
        for life0, pz, tu in grid:
            life = warta_life(life0, st)                  # 2.47.3: ZU tylko 500 albo ≥ 50 000
            if life != life0 and ("zycie", life0) not in seen:
                seen.add(("zycie", life0))
                log(f"warta: {R.nazwa(p)} — życie {life0} zł: Warta przyjmuje 500 zł albo od 50 000 zł, liczę z życiem {life} zł")
            if (life, pz, tu) in seen:                    # ten sam układ po zaokrągleniu życia — już policzony
                continue
            seen.add((life, pz, tu))
            try:                                          # 2.46.2: Warta nie przyjęła sum → ten układ pomijam, nie zgaduję składki
                res = warta_conf(drv, {"years": p["lata_ochrony"], "life": life, "pz": pz, "tu": tu, "szpital": bool(R.szpital(p, st))},
                                 int(st.get("warta_czekaj_ms", 3500)), log)
            except Exception as e:
                if "Warta" not in str(e):                 # 2.47.0: każdy błąd z Warty (akcja, zakres, weryfikacja) — pomijam układ
                    raise
                bledy.append(str(e)[:300])
                log(f"warta: {R.nazwa(p)} życie {life} choroby {pz} uszczerbek {tu} — ⚠ {str(e)[:300]}")
                continue
            if (res or {}).get("api"):                    # 2.47.0: składka ze stanu serwera
                price, by_rows, div = res["mies"], res["mies"], res["dzielnik"]
            else:
                price, by_rows, div = warta_price(res)
            opts.append({"zycie": life, "pz": pz, "tu": tu, "lata": p["lata_ochrony"], "skladka": price,
                         "wiersze": (res or {}).get("wiersze", [])[:14], "kontrola": by_rows, "dzielnik": div,
                         "porownywarka": str((res or {}).get("razem") or "")[:160], "czestotliwosc": str((res or {}).get("czestotliwosc") or "")[:120]})
            log(f"warta: {R.nazwa(p)} życie {life} choroby {pz} uszczerbek {tu} → {R.money(price)}/mies."
                + (f" (składka w szablonie co {12 // div} mies. ÷{div})" if div > 1 else "")
                + (f" · wariant {res.get('wariant')}, {', '.join(r['nazwa'] + '=' + r['wartosc'] for r in res['wiersze'])}" if (res or {}).get("api")
                   else f" · porównywarka: „{str((res or {}).get('razem') or '')[:70]}” · suma wierszy: {R.money(by_rows)}"))
            if only is not None:
                pdfs[f"{life}_{pz}_{tu}"] = PB.pdf_bytes(drv.call("wpdf"))
        if not opts and bledy:
            raise PB.PortalError(f"Warta: dla {R.nazwa(p)} żaden układ sum się nie ustawił — {bledy[0]}")
        out[str(i)] = {"opcje": opts, "info": note + (f" · pominięte układy: {len(bledy)} (Warta nie przyjęła sum)" if bledy else ""),
                       "pdfy": pdfs}
    return out


def nz_on(st):
    """2.59: umowa „Zdiagnozowanie nowotworu” (NZ) w Vie na Życie — domyślnie włączona (Ustawienia Kalkulacji)."""
    return str(st.get("vienna_nowotwor", "tak")).strip().lower() not in ("nie", "0", "false", "off", "")


def _vienna_p(p, st, life, pz, tu, nz=None, pzw=None):
    """2.59: PZ (poważne zachorowanie) w Vie na Życie NIE obejmuje nowotworu — to osobna umowa NZ (OWU ALL-OWDU-0625).
    nz = {"kod", "wariant"} potwierdzone w rider-setup; suma NZ = suma PZ."""
    riders = [{"code": "PZ", "v": pzw or st.get("vienna_pz_wariant", "PZ_2"), "sum": pz}]
    if nz and pz:
        riders.append({"code": nz["kod"], "v": nz.get("wariant") or "", "sum": pz})
    if tu:
        riders.append({"code": "TUNW", "sum": tu})
    if R.szpital(p, st):
        riders.append({"code": "SZP", "sum": R.szpital(p, st)})
    return {"dob": p["dob"], "prof": p["zawod"], "fn": p["imie"], "ln": p.get("nazwisko") or "-", "life": life, "years": p["lata_ochrony"],
            "riders": riders}


def katalog_txt(kat):
    """Katalog umów z rider-setup do dziennika: kod — nazwa · warianty (kod — nazwa) · limity sum."""
    out = []
    for k in kat or []:
        lim = ", ".join(f"{a}={b:g}" for a, b in (k.get("limity") or {}).items())
        war = "; ".join(f"{w['kod']}" + (f" — {w['nazwa']}" if w.get("nazwa") else "")
                        + (" [" + ", ".join(f"{a}={b:g}" for a, b in (w.get("limity") or {}).items()) + "]" if w.get("limity") else "")
                        for w in k.get("warianty") or [])
        out.append(f"{k.get('kod')}" + (f" — {k['nazwa']}" if k.get("nazwa") else "") + (f" · warianty: {war}" if war else "")
                   + (f" · limity: {lim}" if lim else ""))
    return out


NAJWYZSZY = ("", "najwyzszy", "najwyższy", "max", "auto")
PZ_KOLEJNOSC = ("totalmed",)                        # 2.59.1: zawsze TotalMed (najszerszy zakres poważnych zachorowań)


def _num(kod):
    m = re.findall(r"\d+", str(kod or ""))
    return int(m[-1]) if m else -1


def pick_variant(vs, want, kolejnosc=()):
    """Wariant umowy z katalogu: konkretny kod z Ustawień albo „najwyższy” (domyślnie) — wg nazwy (kolejnosc), inaczej najwyższy numer.
    → (wariant, powód); None, gdy wpisanego kodu nie ma."""
    vs = list(vs or [])
    if not vs:
        return None, "brak wariantów"
    want = str(want or "").strip()
    if want.lower() not in NAJWYZSZY:
        v = next((w for w in vs if w.get("kod") == want), None)
        return v, "wariant z Ustawień"
    for name in kolejnosc:
        v = next((w for w in vs if name in re.sub(r"[\s_-]", "", str(w.get("nazwa") or "")).lower()), None)
        if v:
            return v, f"najwyższy wariant ({name})"
    if len(vs) == 1:
        return vs[0], "jedyny wariant"
    v = max(vs, key=lambda w: _num(w.get("kod")))
    return v, ("najwyższy numer wariantu — Salsa nie podała nazw" + (f" (szukałem: {', '.join(kolejnosc)})" if kolejnosc else ""))


def nz_resolve(kat, st):
    """Kod i wariant umowy „Zdiagnozowanie nowotworu” WYŁĄCZNIE z katalogu rider-setup (bez zgadywania).
    Ustawienie vienna_nz_kod / vienna_nz_wariant wymusza konkretny kod; puste = umowa o kodzie NZ albo z „nowotw” w nazwie —
    dokładnie jedna, inaczej błąd z listą dostępnych umów."""
    kod = str(st.get("vienna_nz_kod") or "").strip()
    if kod:
        c = [k for k in kat or [] if k.get("kod") == kod]
    else:
        c = [k for k in kat or [] if str(k.get("kod") or "").upper() == "NZ"] or \
            [k for k in kat or [] if re.search(r"nowotw|onkolog|cancer", str(k.get("nazwa") or ""), re.I)]
    if len(c) != 1:
        raise PB.PortalError("Vienna: " + ("nie znalazłem umowy „Zdiagnozowanie nowotworu” (NZ)" if not c else "kilka pasujących umów nowotworowych")
                             + " w rider-setup. Dostępne umowy: " + " | ".join(katalog_txt(kat))
                             + ". Ustaw kod w Kalkulacje → Ustawienia (Vie na Życie — kod umowy nowotworowej) albo wyłącz nowotwór.")
    k = c[0]
    vs = k.get("warianty") or []
    want = st.get("vienna_nz_wariant", "najwyzszy")
    v, why = pick_variant(vs, want)
    if not v:
        raise PB.PortalError(f"Vienna: umowa {k.get('kod')} " + (f"nie ma wariantu {want}" if vs else "nie ma wariantów") + " — dostępne: "
                             + "; ".join(f"{w.get('kod')} {w.get('nazwa') or ''}".strip() for w in vs)
                             + ". Wpisz właściwy w Kalkulacje → Ustawienia (wariant umowy nowotworowej) albo „najwyzszy”.")
    return {"kod": k["kod"], "wariant": v["kod"], "nazwa": k.get("nazwa") or "Zdiagnozowanie nowotworu",
            "wariant_nazwa": v.get("nazwa") or "", "powod": why, "limity": {**(k.get("limity") or {}), **(v.get("limity") or {})}}


def pz_resolve(kat, st):
    """2.59.1: wariant poważnego zachorowania z rider-setup — domyślnie najwyższy (TotalMed), albo kod z Ustawień.
    → {"kod", "nazwa", "powod"}; błąd, gdy umowy PZ albo wpisanego wariantu nie ma."""
    k = next((k for k in kat or [] if k.get("kod") == "PZ"), None)
    if not k:
        raise PB.PortalError("Vienna: w rider-setup nie ma umowy PZ (poważne zachorowanie). Dostępne: " + " | ".join(katalog_txt(kat)))
    want = st.get("vienna_pz_wariant", "najwyzszy")
    if str(want or "").strip().lower() in NAJWYZSZY:                       # bez TotalMed nie liczę po cichu słabszego wariantu
        v = next((w for w in k.get("warianty") or [] if "totalmed" in re.sub(r"[\s_-]", "", str(w.get("nazwa") or "")).lower()), None)
        if not v:
            raise PB.PortalError("Vienna: nie znalazłem wariantu TotalMed poważnego zachorowania w rider-setup. Warianty: "
                                 + "; ".join(f"{x.get('kod')} {x.get('nazwa') or '(bez nazwy)'}".strip() for x in k.get("warianty") or [])
                                 + ". Wpisz kod wariantu TotalMed w Kalkulacje → Ustawienia (wariant poważnego zachorowania).")
        return {"kod": v["kod"], "nazwa": v.get("nazwa") or v["kod"], "powod": "TotalMed — najwyższy wariant"}
    v, why = pick_variant(k.get("warianty"), want)
    if not v:
        raise PB.PortalError(f"Vienna: umowa PZ nie ma wariantu {want}. Dostępne: "
                             + "; ".join(f"{x.get('kod')} {x.get('nazwa') or ''}".strip() for x in k.get("warianty") or []))
    return {"kod": v["kod"], "nazwa": v.get("nazwa") or v["kod"], "powod": why}


def pz_variant_name(kat, st):
    return pz_resolve(kat, st)["nazwa"]


def vienna_limit(grid, st):
    """2.52: w Vienna Life suma uszczerbku (TUNW) najwyżej N × suma na życie (kalkulator Salsy; domyślnie 2×) —
    nie obchodzimy limitu, tylko przycinamy uszczerbek i pomijamy powtórzone układy."""
    try:
        m = float(st.get("vienna_tu_mnoznik", 2) or 0)
    except (TypeError, ValueError):
        m = 2.0
    out, seen = [], set()
    for life, pz, tu in grid:
        if m > 0 and tu and tu > life * m:
            tu = int(life * m)
        if (life, pz, tu) not in seen:
            seen.add((life, pz, tu))
            out.append((life, pz, tu))
    return out


def vienna(drv, st, people, log, only=None):
    drv.open("vienna")
    out = {}
    for i, p in enumerate(people):
        if only is not None and i not in only:
            continue
        kat = drv.call("vkatalog", p["dob"]) or {}
        if kat.get("err"):
            raise PB.PortalError(f"Vienna (rider-setup): {str(kat.get('info'))[:200]}")
        kat = kat.get("katalog") or []
        log(f"vienna: {R.nazwa(p)} — umowy dodatkowe w rider-setup:")
        for line in katalog_txt(kat):
            log(f"vienna:   {line}")
        pzv = pz_resolve(kat, st)
        pz_name = pzv["nazwa"]
        nz = nz_resolve(kat, st) if nz_on(st) else None
        log(f"vienna: poważne zachorowanie = {pzv['kod']} ({pz_name}; {pzv['powod']}) — BEZ nowotworu; "
            + (f"nowotwór = osobna umowa {nz['kod']}/{nz['wariant']}" + (f" ({nz['wariant_nazwa']})" if nz.get("wariant_nazwa") else "")
               + f" — {nz['powod']}, suma jak PZ" if nz
               else "nowotwór WYŁĄCZONY w Ustawieniach — składka nie obejmuje nowotworu"))
        opts, pdfs = [], {}
        grid = vienna_limit(only[i] if only is not None else grid_for(p, st), st)
        for life, pz, tu in grid:
            res = drv.call("vcalc", _vienna_p(p, st, life, pz, tu, nz, pzv["kod"]), (R.slug(R.nazwa(p)) if only is not None else None))
            if not isinstance(res, dict) or res.get("err"):
                raise PB.PortalError(f"Vienna ({(res or {}).get('err')}): {str((res or {}).get('info', res))[:300]}")
            dod = res.get("dodatki", [])
            nzp = sum(float(d.get("skladka") or 0) for d in dod if nz and d.get("kod") == nz["kod"])
            opts.append({"zycie": life, "pz": pz, "tu": tu, "nz": pz if nz and pz else 0, "lata": p["lata_ochrony"], "skladka": float(res["razem"]),
                         "skladka_bez_nz": round(float(res["razem"]) - nzp, 2), "skladka_nz": round(nzp, 2),
                         "podstawowa": float(res.get("podstawowa") or 0), "pz_wariant": pzv["kod"], "nz_wariant": (nz or {}).get("wariant", ""),
                         "pz_wariant_nazwa": pz_name, "szpital": R.szpital(p, st), "dodatki": dod})
            log(f"vienna: {R.nazwa(p)} życie {life} choroby {pz}" + (f" nowotwór {pz}" if nz and pz else "") + f" uszczerbek {tu} → "
                + f"{R.money(res['razem'])} (życie {R.money(res.get('podstawowa') or 0)}; "
                + "; ".join(f"{d.get('kod')}{'/' + d['wariant'] if d.get('wariant') else ''} {R.money(d.get('skladka') or 0)}" for d in dod) + ")")
            if only is not None:
                pdfs[f"{life}_{pz}_{tu}"] = PB.pdf_bytes(drv.call("vpdf", res.get("docId")))
        out[str(i)] = {"opcje": opts, "pdfy": pdfs, "info": "" if nz else "bez umowy nowotworowej (wyłączona w Ustawieniach)"}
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
        tid = R.guid(p.get("simplea_id") or st.get("simplea_szablon", ""))
        if not tid:
            out[str(i)] = {"opcje": [], "info": "brak kalkulacji-szablonu Simplea (Ustawienia portali)"}
            continue
        res = drv.call("scalc", tid, p["dob"], p["wiek"])
        price = max(float(res.get("razem") or 0), float(st.get("simplea_min", 43)))
        out[str(i)] = {"opcje": [{"skladka": price, "wiersze": res.get("wiersze", []), "szablon": tid, "pokrycie": simplea_cover_rows(res.get("wiersze"))}],
                       "info": "minimalna składka Simplei" if price > float(res.get("razem") or 0) else ""}
        log(f"simplea: {R.nazwa(p)} → {R.money(price)}")
        if only is not None:
            cov = simplea_cover_rows(res.get("wiersze")) or {}
            opis = " + ".join(f"{n} {int(cov[k]) // 1000}k" for k, n in (("zycie", "życie"), ("pz", "choroby"), ("tu", "uszczerbek")) if cov.get(k))
            nazwa = f"{p.get('nazwisko') or ''} {p['imie']}".strip() + (f" - {opis}" if opis else "")
            with contextlib.suppress(Exception):       # 2.45.10 (RODO): na PDF nazwa i dane BIEŻĄCEGO klienta, nie z szablonu
                rn = drv.call("srename", nazwa, p["imie"], p.get("nazwisko") or "") or {}
                if any(not re.search(r"Participants|Insured|Policyholder|PolicyHolder", x) for x in rn.get("zmienione") or []):
                    log(f"simplea: nazwa kalkulacji na PDF → „{nazwa}” (pola: {', '.join((rn.get('zmienione') or [])[:6])})")
                else:
                    log("simplea: ⚠ nie znalazłem pola z nazwą kalkulacji — sprawdź nagłówek PDF. Pola tekstowe szablonu: "
                        + "; ".join((rn.get("inne_teksty") or [])[:20]))
            out[str(i)]["pdfy"] = {"": PB.pdf_bytes(drv.call("spdf"))}
    return out


def lh_job_codes(raw):
    """Zawody SquareLife z types.json: JOB_LIST [{key, label: {pl}}] → {kod: polska nazwa}."""
    out = {}

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, v in o.items():
                walk(v, k)
        elif isinstance(o, list):
            if re.search(r"JOB", key, re.I):
                for x in o:
                    if isinstance(x, str):
                        out[x] = x
                    elif isinstance(x, dict):
                        code = next((x.get(k) for k in ("key", "code", "value", "id") if isinstance(x.get(k), str)), None)
                        lab = x.get("label")
                        lab = (lab.get("pl") or lab.get("en")) if isinstance(lab, dict) else (lab if isinstance(lab, str) else code)
                        if code:
                            out[code] = lab or code
            else:
                for x in o:
                    walk(x, key)
    with contextlib.suppress(Exception):
        walk(json.loads(raw))
    return {c: l for c, l in out.items() if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", c)}


def lh_job(zawod, codes, fallback=""):
    """Zawód z formularza → kod Leadenhalla po polskiej nazwie. Kolejno: ta sama nazwa; nazwa zawierająca wszystkie słowa zawodu
    (np. „biurowy” w „administracyjno-biurowy”), najkrótsza; bardzo podobna nazwa (≥ 0,85). Inaczej — domyślny z ustawień.
    → (kod, czy_dopasowany)"""
    if isinstance(codes, (list, tuple)):
        codes = {c: c for c in codes}
    norm = lambda x: re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", R.plain(x).replace("_", " "))).strip()   # noqa: E731
    labels = {}
    for c, lab in codes.items():
        labels.setdefault(norm(lab), c)
        labels.setdefault(norm(c), c)
    z = norm(zawod)
    if not z:
        return (fallback if fallback in codes or not codes else ""), False
    if z in labels:
        return labels[z], True
    words = [w for w in z.split() if len(w) >= 3]
    full = [(len(n), n) for n in labels if words and all(w in n.split() for w in words)]
    if full:
        return labels[min(full)[1]], True
    stems = [w[:5] for w in words]                    # odmiana: „biurowy” ~ „biurowej”, ale nie „biura” (2.45.4)
    near = [(len(n), n) for n in labels
            if stems and all(any(x.startswith(st) for x in n.split()) for st in stems)]
    if near:
        return labels[min(near)[1]], True
    hit = difflib.get_close_matches(z, list(labels), 1, 0.85)
    if hit:
        return labels[hit[0]], True
    if fallback and codes and fallback not in codes:  # domyślny z ustawień też szukam po nazwie (np. PRACOWNIK_BIUROWY)
        fb, ok = lh_job(fallback, codes, "")
        return fb, False
    return (fallback if (fallback in codes or not codes) else ""), False


def lh_suggest(zawod, codes, n=4):
    """Podpowiedzi kodów, gdy zawód nie pasuje (do dziennika)."""
    norm = lambda x: R.plain(x).replace("_", " ")                                  # noqa: E731
    by = {norm(l): c for c, l in (codes or {}).items()}
    return [f"{by[h]} ({codes[by[h]]})" for h in difflib.get_close_matches(norm(zawod), list(by), n, 0.5)]


LH_PROBE, LH_PROBE_LATA = 100000, 20                    # suma i okres, które Leadenhall zawsze przyjmuje (nagranie: 500 000 / 20 lat)


def lh_snap(value, allowed, up=True):
    """Najbliższa dozwolona wartość z listy Leadenhalla (sumy: w górę, okres: w dół); bez listy — bez zmian."""
    allowed = sorted({int(float(x)) for x in allowed or [] if str(x).replace(".", "").isdigit()})
    if not allowed:
        return int(value)
    if up:
        return next((x for x in allowed if x >= value), allowed[-1])
    return next((x for x in reversed(allowed) if x <= value), allowed[0])


def leadenhall(drv, st, people, log, only=None):
    """Leadenhall SquareLife — dokładka na ŻYCIE (od śmierci). Poziomy: % sumy życia z analizy (domyślnie 100 i 50 %),
    dopasowane do sum i okresów dozwolonych przez Leadenhall. Za mała suma (minimalna składka) — pomijana."""
    drv.open("leadenhall")
    out, codes = {}, None
    for i, p in enumerate(people):
        if only is not None and i not in only:
            continue
        job, matched = p.get("lh_job_zycie") or "", True
        if not job:
            if codes is None:
                codes, why = {}, ""
                try:
                    codes = lh_job_codes(drv.call("lhjobs"))
                except Exception as e:
                    why = f" ({str(e)[:120]})"
                log(f"leadenhall: lista zawodów SquareLife: {len(codes)} pozycji{why}")
            job, skad = Z.dopasuj(getattr(drv, "ctx", None), "Leadenhall", p.get("zawod") or "", codes, rules=lh_job, log=log)
            matched = bool(job)
            if not job:
                job, _ = lh_job("", codes, st.get("lh_zawod_zycie", "PRACOWNIK_OBSLUGI_BIUROWEJ")) if codes else ("", False)
                if not job and codes:
                    job, _ = lh_job(st.get("lh_zawod_zycie", "PRACOWNIK_OBSLUGI_BIUROWEJ"), codes)
            log(f"leadenhall: {R.nazwa(p)} — zawód „{p.get('zawod')}” → {job or '?'} ({codes.get(job, '?') if codes else 'bez listy'})"
                + (f" [{skad}]" if matched else " — nie dopasowałem, biorę domyślny z ustawień (lh_zawod_zycie). Podobne: "
                   + "; ".join(lh_suggest(p.get("zawod") or "", codes))))
        if not job:
            raise PB.PortalError("Leadenhall: nie znam kodu zawodu — wpisz go przy osobie (Kody zawodów) albo w Ustawieniach (lh_zawod_zycie).")
        dob = R.data_ur(p["dob"]).isoformat()            # SquareLife: rrrr-mm-dd (nagranie 04.12)
        levels = R.poziomy(R.cele(p, st)["zycie"], st.get("poziomy_lh", "100,50"))
        years = int(p["lata_ochrony"])
        try:
            first = drv.call("lhlife", {"dob": dob, "job": job, "sum": levels[0], "years": years})
        except Exception as e:
            if "pusta odpowied" not in str(e):
                raise
            # 2.45.16 (Piotr K., 09.12): suma poniżej minimum Leadenhalla (np. 20 000 < 50 000) albo okres spoza listy — portal
            # zwraca wtedy pustą listę. Pytam o bezpieczną sumę, żeby poznać dozwolone sumy i okresy, i dopasowuję w górę.
            probe = drv.call("lhlife", {"dob": dob, "job": job, "sum": max(LH_PROBE, levels[0]), "years": min(years, LH_PROBE_LATA)})
            log(f"leadenhall: {R.nazwa(p)} — suma {levels[0]} / {years} lat poza zakresem Leadenhalla; dozwolone sumy od "
                f"{min((probe or {}).get('sumy') or [0])}, okresy do {max((probe or {}).get('okresy') or [0])} lat — dopasowuję")
            first = None
            sums, durs = (probe or {}).get("sumy") or [], (probe or {}).get("okresy") or []
        else:
            sums, durs = (first or {}).get("sumy") or [], (first or {}).get("okresy") or []
        years_ok = lh_snap(years, durs, up=False)
        opts, done, skipped = [], set(), []
        for lvl in levels:
            suma = lh_snap(lvl, sums)
            if suma in done:
                continue
            done.add(suma)
            res = first if (first and suma == levels[0] and years_ok == years) else drv.call("lhlife", {"dob": dob, "job": job, "sum": suma, "years": years_ok})
            res = res or {}
            if res.get("bledy") or not res.get("mies"):
                why = ", ".join(res.get("bledy") or ["brak składki"])
                skipped.append(f"{suma} ({'za niska składka — minimum Leadenhall' if 'MINIMUM_PREMIUM' in why else why})")
                log(f"leadenhall: {R.nazwa(p)} życie {suma} — pomijam: {why}")
                continue
            ponad = suma > R.cele(p, st)["zycie"] > 0                 # najniższa suma Leadenhalla wyższa niż w analizie
            opts.append({"zycie": int(res.get("limit") or suma), "lata": int(res.get("okres") or years_ok), "skladka": round(float(res["mies"]), 2),
                         "bez_oplaty": res.get("skladka"), "oplata": res.get("oplata"), "zawod": job, **({"ponad_analize": True} if ponad else {})})
            log(f"leadenhall: {R.nazwa(p)} życie {suma} na {res.get('okres') or years_ok} lat → {R.money(res['mies'])}/mies. "
                f"(z opłatą; zawód {job}{'' if matched else ' — domyślny, sprawdź'})" + (" — PONAD ANALIZĘ (minimum Leadenhalla)" if ponad else ""))
        cel = R.cele(p, st)["zycie"]
        if not opts and any("minimum Leadenhall" in x for x in skipped) and cel:
            # 2.45.5 (Andrzej, 05.12): za niska składka — podnoszę sumę do najniższej, którą Leadenhall przyjmie, maks. lh_maks_proc % analizy
            cap = cel * float(st.get("lh_maks_proc", 200) or 200) / 100
            top = max(done) if done else 0
            tries = [x for x in sorted(sums) if top < x <= cap] or \
                [int(round(cel * k / 100 / 10000) * 10000) for k in (125, 150, 175, 200) if top < cel * k / 100 <= cap]
            for suma in tries[:8]:
                res = drv.call("lhlife", {"dob": dob, "job": job, "sum": suma, "years": years_ok}) or {}
                if res.get("bledy") or not res.get("mies"):
                    log(f"leadenhall: {R.nazwa(p)} życie {suma} — nadal: {', '.join(res.get('bledy') or ['brak składki'])}")
                    continue
                opts.append({"zycie": int(res.get("limit") or suma), "lata": int(res.get("okres") or years_ok), "skladka": round(float(res["mies"]), 2),
                             "bez_oplaty": res.get("skladka"), "oplata": res.get("oplata"), "zawod": job, "ponad_analize": True})
                skipped.append(f"podniesiona do {R.money(suma)} — najniższa suma, którą Leadenhall przyjmuje (ponad analizę: {R.money(cel)})")
                log(f"leadenhall: {R.nazwa(p)} życie {suma} na {res.get('okres') or years_ok} lat → {R.money(res['mies'])}/mies. "
                    f"— PONAD ANALIZĘ ({R.money(cel)}), bo niższe sumy są poniżej minimalnej składki Leadenhalla")
                break
        info = f"zawód {job}" + ("" if matched else " (domyślny — sprawdź)") + (f"; okres {years_ok} zamiast {years}" if years_ok != years else "")
        if skipped:
            info += "; pominięte sumy: " + ", ".join(skipped)
        out[str(i)] = {"opcje": opts, "info": info}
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
            msg = str(e) if isinstance(e, PB.PortalError) else f"{type(e).__name__}: {str(e)[:1100]}"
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
