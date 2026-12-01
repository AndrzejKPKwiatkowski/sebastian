"""Silnik wariantów: z wycen kilku firm składa ochronę co najmniej taką jak obecna polisa klienta, jak najtaniej.

Wycena = jedna kalkulacja jednego produktu: składniki [{ryzyko, suma, skladka (mies.), podstawowa, suma_max}].
• Składnik podstawowy (umowa główna) jest obowiązkowy, gdy bierzemy cokolwiek z tego produktu — jego cena jest stała.
• Składnik dodatkowy można przeskalować do potrzebnej sumy (składka proporcjonalnie — oznaczone jako szacunek
  do potwierdzenia w kalkulatorze), najwyżej do suma_max z OWU, jeśli ją znamy.
• Świadczenia z różnych polis się sumują (ubezpieczenia osobowe), więc jedno ryzyko można złożyć z kilku firm —
  to są „konstelacje”.
Wynik: warianty posortowane — najpierw bez braków w ochronie, potem najtańsze (z lekką karą za każdą kolejną firmę).
"""
import itertools

from . import rdzen as R

TOL = 0.005          # 0,5% — zaokrąglenia sum w kalkulatorach


def _comps(q):
    out = []
    for i, s in enumerate(q.get("skladniki") or []):
        code = R.risk_code(s.get("ryzyko"))
        suma, skl = float(s.get("suma") or 0), float(s.get("skladka") or 0)
        out.append({"i": i, "ryzyko": code, "suma": suma, "skladka": skl, "podstawowa": bool(s.get("podstawowa")),
                    "suma_max": float(s.get("suma_max") or 0), "nazwa": s.get("nazwa") or R.LABEL.get(code, code)})
    return out


def _firm(q):
    return R.plain(q.get("firma") or q.get("produkt") or f"wycena {q.get('id')}").strip()


def cover(targets, quotes, scale=True):
    """Najtańsze pokrycie celów z danego zestawu wycen (wszystkie są „użyte”). → (koszt, linie, braki, użyte_składniki)."""
    cost, lines, gaps, used = 0.0, [], [], []
    comps = [(q, c) for q in quotes for c in _comps(q)]
    for q, c in comps:
        if c["podstawowa"]:
            cost += c["skladka"]
            used.append({"firma": q.get("firma", ""), "produkt": q.get("produkt", ""), "wycena": q.get("id"), "ryzyko": c["ryzyko"],
                         "nazwa": c["nazwa"], "suma": c["suma"], "skladka": round(c["skladka"], 2), "szacunek": False, "podstawowa": True})
    for code, target in targets.items():
        if R.KIND.get(code) == "flaga":
            have = any(c["ryzyko"] == code for _, c in comps)
            lines.append({"ryzyko": code, "cel": 0, "pokryte": 1 if have else 0, "z": [], "brak": not have})
            if not have:
                gaps.append(code)
            continue
        got, parts = 0.0, []
        for q, c in comps:                                                  # najpierw to, co i tak jest w umowach podstawowych
            if c["podstawowa"] and c["ryzyko"] == code and c["suma"] > 0:
                take = c["suma"]
                got += take
                parts.append({"firma": q.get("firma", ""), "produkt": q.get("produkt", ""), "suma": take, "skladka": 0.0, "w_podstawowej": True})
        need = target * (1 - TOL) - got
        extra = sorted([(c["skladka"] / c["suma"], q, c) for q, c in comps if not c["podstawowa"] and c["ryzyko"] == code and c["suma"] > 0],
                       key=lambda x: x[0])
        for unit, q, c in extra:
            if need <= 0:
                break
            cap = c["suma_max"] or (float("inf") if scale else c["suma"])
            take = min(cap, max(need + target * TOL, 0)) if scale else c["suma"]
            take = round(take, 2)
            price = round(unit * take, 2)
            est = abs(take - c["suma"]) > 0.01 * max(c["suma"], 1)
            got += take
            need -= take
            cost += price
            parts.append({"firma": q.get("firma", ""), "produkt": q.get("produkt", ""), "suma": take, "skladka": price, "szacunek": est})
            used.append({"firma": q.get("firma", ""), "produkt": q.get("produkt", ""), "wycena": q.get("id"), "ryzyko": code, "nazwa": c["nazwa"],
                         "suma": take, "skladka": price, "szacunek": est, "podstawowa": False})
        short = need > 0
        if short:
            gaps.append(code)
        lines.append({"ryzyko": code, "cel": target, "pokryte": round(got, 2), "z": parts, "brak": short})
    return round(cost, 2), lines, gaps, used


def variants(client, quotes, max_firms=3, firm_penalty=5.0, top=6):
    """client: {"ryzyka": {kod: suma}, "skladka": obecna mies.}. quotes: lista wycen. → lista wariantów (najlepszy pierwszy)."""
    targets = {k: float(v or 0) for k, v in (client.get("ryzyka") or {}).items() if k in R.CODES and (float(v or 0) > 0 or R.KIND.get(k) == "flaga")}
    quotes = [q for q in quotes if q.get("skladniki")][:14]
    out, seen = [], set()
    for n in range(1, min(len(quotes), 6) + 1):
        for combo in itertools.combinations(quotes, n):
            firms = {_firm(q) for q in combo}
            if len(firms) > max_firms:
                continue
            cost, lines, gaps, used = cover(targets, combo)
            if n > 1 and any(len(r[2]) <= len(gaps) and r[0] <= cost
                             for r in (cover(targets, [x for x in combo if x is not q]) for q in combo)):
                continue                                                    # któraś wycena niczego nie wnosi — bez niej jest tak samo dobrze i taniej
            key = tuple(sorted(q.get("id") or 0 for q in combo))
            if key in seen:
                continue
            seen.add(key)
            extra_cover = sorted({u["ryzyko"] for u in used if u["ryzyko"] not in targets})
            out.append({"wyceny": [q.get("id") for q in combo], "firmy": sorted({q.get("firma", "") for q in combo}),
                        "produkty": [f"{q.get('firma', '')} — {q.get('produkt', '')}".strip(" —") for q in combo],
                        "skladka": cost, "linie": lines, "braki": gaps, "skladniki": used, "dodatkowo": extra_cover,
                        "szacunek": any(u["szacunek"] for u in used), "roznica": round(float(client.get("skladka") or 0) - cost, 2) if client.get("skladka") else None,
                        "rodzaj": "jedna firma" if len(firms) == 1 else f"konstelacja {len(firms)} firm"})
    out.sort(key=lambda v: (len(v["braki"]), v["skladka"] + firm_penalty * (len(v["firmy"]) - 1)))
    best, single = out[:top], [v for v in out if len(v["firmy"]) == 1]
    for v in single[:1]:                                                    # zawsze pokaż najlepszy wariant „z jednej firmy”
        if v not in best:
            best.append(v)
    return best


def verdict(client, v):
    """Jedno zdanie: czy da się klientowi pokazać kontrofertę."""
    if not v:
        return "Brak wycen — dodaj kalkulacje, a policzę warianty."
    if v["braki"]:
        return "Żaden zestaw nie pokrywa wszystkiego: brakuje " + ", ".join(R.LABEL[g].lower() for g in v["braki"]) + "."
    cur = float(client.get("skladka") or 0)
    if cur and v["skladka"] < cur:
        return (f"Wygląda na to, że możemy pokazać klientowi kontrofertę: ta sama lub wyższa ochrona za {R.money(v['skladka'])} miesięcznie "
                f"zamiast {R.money(cur)} — {R.money((cur - v['skladka']) * 12)} rocznie mniej.")
    if cur:
        return (f"Pełna ochrona wychodzi {R.money(v['skladka'])} miesięcznie — drożej niż obecne {R.money(cur)}. "
                "Kontroferta ma sens tylko, jeśli wygrywa zakresem (sprawdź OWU).")
    return f"Pełna ochrona wychodzi {R.money(v['skladka'])} miesięcznie."
