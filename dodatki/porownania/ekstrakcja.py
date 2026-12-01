"""Odczyt polisy, wyceny z kalkulatora i OWU lokalnym modelem → uporządkowane dane (kody ryzyk, kwoty).

ask(prompt) → dict (JSON od modelu). Do modelu idzie tekst bez PESEL-u, kont, telefonów i maili (R.mask);
wiek liczę z PESEL-u na Macu, zanim go zamaskuję.
"""
import re

from . import rdzen as R

CODES_HELP = "; ".join(f"{c} = {l}" for c, l, _ in R.RISKS)

POLICY = """Jesteś asystentem agenta ubezpieczeniowego. Poniżej tekst polisy (albo oferty) ubezpieczenia na życie / zdrowie klienta.
Wypisz WSZYSTKIE ryzyka z sumami. Odpowiedz wyłącznie JSON-em:
{{"towarzystwo": "", "produkt": "", "nr_polisy": "", "skladka_miesieczna": 0, "czestotliwosc": "miesięczna|kwartalna|roczna",
  "rok_urodzenia": 0, "zawod": "", "okres_do": "", "ryzyka": [{{"ryzyko": "kod", "nazwa": "nazwa z polisy", "suma": 0, "skladka": 0, "osoba": "ubezpieczony|małżonek|dziecko"}}],
  "uwagi": ""}}
Kody ryzyk: {codes}.
Sumy i składki jako liczby w złotych (bez spacji); za pobyt w szpitalu — kwota za dzień; przy utracie dochodu — kwota miesięczna.
Jeśli składka jest kwartalna lub roczna, podaj też jej odpowiednik miesięczny w skladka_miesieczna. Niczego nie zgaduj — czego nie ma, zostaw puste.

TEKST:
{text}"""

QUOTE = """Poniżej wydruk kalkulacji (wyceny) ubezpieczenia na życie / zdrowie z kalkulatora towarzystwa. Wypisz składniki. Tylko JSON:
{{"firma": "", "produkt": "", "skladka_miesieczna": 0, "skladniki": [{{"ryzyko": "kod", "nazwa": "nazwa z wyceny", "suma": 0, "skladka": 0, "podstawowa": false}}]}}
Kody ryzyk: {codes}.
"podstawowa": true dla umowy głównej / podstawowej (bez niej nie można kupić dodatkowych). Składki miesięczne w złotych.

TEKST:
{text}"""

OWU = """Fragment OWU produktu „{product}” ({firm}). Wypisz, jakie ryzyka obejmuje ten fragment i najważniejsze warunki. Tylko JSON:
{{"ryzyka": [{{"ryzyko": "kod", "nazwa": "nazwa w OWU", "suma_max": 0, "karencja_dni": 0, "wylaczenia": ["krótko"], "uwagi": ""}}],
  "wiek_max": 0, "ankieta_medyczna": "", "uwagi_ogolne": ""}}
Kody ryzyk: {codes}. Pisz krótko, po polsku. Gdy fragment nic nie mówi o ryzykach — zwróć pustą listę.

FRAGMENT:
{text}"""


def _num(v):
    return R.parse_pln(v)


def _monthly(x, freq):
    f = R.plain(freq)
    return x / 3 if "kwart" in f else x / 12 if "rocz" in f else x / 6 if "pol" in f else x


def policy(text, ask, today=None):
    """→ {"towarzystwo", "produkt", "nr_polisy", "skladka", "wiek", "zawod", "ryzyka": {kod: suma}, "pozycje": [...], "uwagi"}."""
    age = R.age_from_pesel(text, today)
    raw = ask(POLICY.format(codes=CODES_HELP, text=R.mask(text)[:24000])) or {}
    rows, sums = [], {}
    for r in raw.get("ryzyka") or []:
        if not isinstance(r, dict):
            continue
        code = R.risk_code(r.get("ryzyko") or r.get("nazwa"))
        if code not in R.CODES:
            code = R.risk_code(r.get("nazwa"))
        suma = _num(r.get("suma"))
        who = R.plain(r.get("osoba") or "ubezpieczony")
        if "malzon" in who or "partner" in who:
            code = "malzonek"
        elif "dzieck" in who:
            code = "dziecko"
        rows.append({"ryzyko": code, "nazwa": str(r.get("nazwa") or R.LABEL[code])[:120], "suma": suma, "skladka": _num(r.get("skladka"))})
        if suma or R.KIND[code] == "flaga":
            sums[code] = sums.get(code, 0) + suma                      # dwa świadczenia na to samo ryzyko się sumują
    prem = _num(raw.get("skladka_miesieczna"))
    if not prem and rows:
        prem = _monthly(sum(r["skladka"] for r in rows), raw.get("czestotliwosc") or "")
    year = int(_num(raw.get("rok_urodzenia")) or 0)
    if age is None and 1920 < year < 2030:
        age = (today or __import__("datetime").date.today()).year - year
    return {"towarzystwo": str(raw.get("towarzystwo") or "")[:80], "produkt": str(raw.get("produkt") or "")[:120],
            "nr_polisy": str(raw.get("nr_polisy") or "")[:40], "skladka": round(prem, 2), "wiek": age,
            "zawod": str(raw.get("zawod") or "")[:80], "okres_do": str(raw.get("okres_do") or "")[:40],
            "ryzyka": sums, "pozycje": rows, "uwagi": str(raw.get("uwagi") or "")[:500]}


def quote(text, ask):
    raw = ask(QUOTE.format(codes=CODES_HELP, text=R.mask(text)[:20000])) or {}
    comps = []
    for s in raw.get("skladniki") or []:
        if not isinstance(s, dict):
            continue
        code = R.risk_code(s.get("ryzyko") or s.get("nazwa"))
        comps.append({"ryzyko": code, "nazwa": str(s.get("nazwa") or R.LABEL[code])[:120], "suma": _num(s.get("suma")),
                      "skladka": _num(s.get("skladka")), "podstawowa": bool(s.get("podstawowa"))})
    if comps and not any(c["podstawowa"] for c in comps):
        main = next((c for c in comps if c["ryzyko"] == "smierc"), None)
        if main:
            main["podstawowa"] = True                                    # umowa na życie bywa podstawą — Andrzej może to poprawić
    total = _num(raw.get("skladka_miesieczna")) or round(sum(c["skladka"] for c in comps), 2)
    return {"firma": str(raw.get("firma") or "")[:80], "produkt": str(raw.get("produkt") or "")[:120], "skladka": total, "skladniki": comps}


def chunks(text, size=12000, overlap=600):
    text = re.sub(r"[ \t]+", " ", text or "")
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        i += size - overlap
    return out


def owu(text, ask, firm="", product="", limit=12):
    """Karta produktu z OWU: ryzyka (suma max, karencja, wyłączenia), wiek max, ankieta. Kawałek po kawałku."""
    card = {"ryzyka": {}, "wiek_max": 0, "ankieta_medyczna": "", "uwagi": []}
    for part in chunks(text)[:limit]:
        raw = ask(OWU.format(codes=CODES_HELP, firm=firm, product=product, text=part)) or {}
        for r in raw.get("ryzyka") or []:
            if not isinstance(r, dict):
                continue
            code = R.risk_code(r.get("ryzyko") or r.get("nazwa"))
            cur = card["ryzyka"].setdefault(code, {"nazwa": "", "suma_max": 0, "karencja_dni": 0, "wylaczenia": [], "uwagi": ""})
            cur["nazwa"] = cur["nazwa"] or str(r.get("nazwa") or "")[:120]
            cur["suma_max"] = max(cur["suma_max"], _num(r.get("suma_max")))
            cur["karencja_dni"] = max(cur["karencja_dni"], int(_num(r.get("karencja_dni"))))
            for w in r.get("wylaczenia") or []:
                w = str(w).strip()[:160]
                if w and w not in cur["wylaczenia"] and len(cur["wylaczenia"]) < 8:
                    cur["wylaczenia"].append(w)
            if r.get("uwagi") and not cur["uwagi"]:
                cur["uwagi"] = str(r["uwagi"])[:300]
        card["wiek_max"] = max(card["wiek_max"], int(_num(raw.get("wiek_max"))))
        card["ankieta_medyczna"] = card["ankieta_medyczna"] or str(raw.get("ankieta_medyczna") or "")[:200]
        if raw.get("uwagi_ogolne") and len(card["uwagi"]) < 6:
            card["uwagi"].append(str(raw["uwagi_ogolne"])[:300])
    return card


def calculator_sheet(case, card, firm, product):
    """Co wpisać w kalkulator danej firmy: wiek, zawód, sumy — nazwami z OWU tej firmy; czego produkt nie ma."""
    lines = [f"{firm} — {product}".strip(" —"), f"Wiek ubezpieczonego: {case.get('wiek') or '?'}" + (f" · zawód: {case['zawod']}" if case.get("zawod") else "")]
    risks = (card or {}).get("ryzyka") or {}
    missing = []
    for code, suma in (case.get("ryzyka") or {}).items():
        unit = R.UNIT[R.KIND.get(code, "suma")]
        if code in risks or not risks:
            info = risks.get(code, {})
            name = info.get("nazwa") or R.LABEL.get(code, code)
            cap = info.get("suma_max") or 0
            note = f"  (w OWU najwyżej {R.money(cap, unit)} — resztę dobierzemy z innej firmy)" if cap and suma > cap else ""
            lines.append(f"• {name}: {R.money(suma, unit) if R.KIND.get(code) != 'flaga' else 'tak'}{note}")
        else:
            missing.append(R.LABEL.get(code, code).lower())
    if missing:
        lines.append("Tego produkt nie ma (weźmiemy z innej firmy): " + ", ".join(missing) + ".")
    return "\n".join(lines)
