"""Dobór 3 propozycji w budżecie i wybór najlepszej.

Szablony (z wzoru Andrzeja):
  P1  Warta + Simplea + Leadenhall
  P2  obecna polisa zostaje + Simplea + Leadenhall + KPP   (bez obecnej polisy: Warta + Leadenhall + KPP)
  P3  wszystko w Vienna + Leadenhall + KPP
Suma = składki + stałe koszty ≤ budżet. Za dużo → obniżamy kolejno: PZ, życie, (świadczenie Leadenhall), na końcu KPP.
KPP (kapitał dla dziecka, Vienna Kapitalna Przyszłość Pro) wypełnia resztę budżetu.
Najlepsza = mieści się w budżecie i daje najwięcej ochrony (życie + 2×PZ + uszczerbek + 24×świadczenie L4); remis → taniej.
"""
from . import rdzen as R

NAZWY = {"warta": "Warta Ochrona", "vienna": "Vienna — Vie na Życie", "simplea": "Simplea", "leadenhall": "Leadenhall (utrata dochodu)"}
ETAP = {"pz": 0, "zycie": 1, "lh": 2}


def templates(dane):
    obecne = dane.get("obecne") or []
    return [
        {"kod": "P1", "nazwa": "Warta + Simplea + Leadenhall", "sklad": ["warta", "simplea", "leadenhall"]},
        ({"kod": "P2", "nazwa": "Obecna polisa zostaje + Simplea + Leadenhall + KPP", "sklad": ["obecne", "simplea", "leadenhall", "kpp"]}
         if obecne else {"kod": "P2", "nazwa": "Warta + Leadenhall + KPP", "sklad": ["warta", "leadenhall", "kpp"]}),
        {"kod": "P3", "nazwa": "Vienna + Leadenhall + KPP", "sklad": ["vienna", "leadenhall", "kpp"]},
    ]


def _opts(wyniki, pid, i):
    r = (wyniki.get(pid) or {})
    if r.get("status") != "ok":
        return []
    return ((r.get("osoby") or {}).get(str(i)) or {}).get("opcje") or []


def _step_kind(pid, cur, nxt):
    if pid == "leadenhall":
        return "lh"
    return "pz" if cur.get("zycie") == nxt.get("zycie") else "zycie"


def score(lines):
    s = 0
    for l in lines:
        o = l.get("opcja") or {}
        s += o.get("zycie", 0) + 2 * o.get("pz", 0) + o.get("tu", 0) + 24 * o.get("ttd", 0)
    return s


def describe(pid, o):
    if pid in ("warta", "vienna"):
        return f"życie {R.money(o['zycie'])}, poważne zachorowanie {R.money(o['pz'])}, uszczerbek NW {R.money(o['tu'])}, {o['lata']} lat"
    if pid == "leadenhall":
        return f"świadczenie {R.money(o['ttd'])}/mies. przez 24 mies., trwała niezdolność {R.money(o['ptd'])}"
    if pid == "simplea":
        return "ochrona wg kalkulacji-szablonu Simplea"
    return ""


def build(dane, wyniki, ustawienia):
    people = dane["osoby"]
    budzet = float(dane.get("budzet") or 0)
    stale = sum(x["kwota"] for x in dane.get("stale") or [])
    obecne = sum(x["kwota"] for x in dane.get("obecne") or [])
    kpp_min = float(ustawienia.get("kpp_min", 100))
    kpp_on = dane.get("kpp", True)
    out = []
    for t in templates(dane):
        comps = [c for c in t["sklad"] if c in NAZWY]
        brak = [NAZWY[c] for c in comps if (wyniki.get(c) or {}).get("status") != "ok"]
        idx = {(i, c): 0 for i in range(len(people)) for c in comps if _opts(wyniki, c, i)}
        limit = budzet - stale - (obecne if "obecne" in t["sklad"] else 0)
        reserve = kpp_min if ("kpp" in t["sklad"] and kpp_on) else 0

        def total():
            return sum(_opts(wyniki, c, i)[k]["skladka"] for (i, c), k in idx.items())
        while budzet and total() > limit - reserve:
            steps = []
            for (i, c), k in idx.items():
                o = _opts(wyniki, c, i)
                if k + 1 < len(o):
                    steps.append((ETAP[_step_kind(c, o[k], o[k + 1])], -(o[k]["skladka"] - o[k + 1]["skladka"]), i, c))
            if not steps:
                if reserve:
                    reserve = 0
                    continue
                break
            _, _, i, c = min(steps)
            idx[(i, c)] += 1
        lines = []
        for (i, c), k in sorted(idx.items(), key=lambda x: (x[0][0], comps.index(x[0][1]))):
            o = _opts(wyniki, c, i)[k]
            lines.append({"portal": c, "nazwa": NAZWY[c], "osoba": i, "kto": R.nazwa(people[i]), "opcja": o, "opis": describe(c, o),
                          "skladka": round(o["skladka"], 2), "wariant": k})
        ins = round(total(), 2)
        kpp = 0
        if "kpp" in t["sklad"] and kpp_on and budzet:
            rest = limit - ins
            kpp = int(rest // 10 * 10) if rest >= kpp_min else 0
        extra = [{"nazwa": x["nazwa"], "kwota": x["kwota"], "rodzaj": "obecna"} for x in (dane.get("obecne") or []) if "obecne" in t["sklad"]]
        extra += [{"nazwa": x["nazwa"], "kwota": x["kwota"], "rodzaj": "stały koszt"} for x in dane.get("stale") or []]
        suma = round(ins + kpp + sum(x["kwota"] for x in extra), 2)
        out.append({"kod": t["kod"], "nazwa": t["nazwa"], "linie": lines, "dodatki": extra, "kpp": kpp, "skladki": ins, "suma": suma,
                    "budzet": budzet, "roznica": round(budzet - suma, 2) if budzet else 0, "miesci": (not budzet) or suma <= budzet + 0.01,
                    "brak": brak, "ochrona": score(lines), "najlepsza": False})
    ok = [p for p in out if p["linie"] and not p["brak"]] or [p for p in out if p["linie"]]
    if ok:
        fit = [p for p in ok if p["miesci"]]
        best = max(fit, key=lambda p: (p["ochrona"], -p["suma"])) if fit else min(ok, key=lambda p: p["suma"])
        best["najlepsza"] = True
        best["dlaczego"] = ("mieści się w budżecie i daje najwięcej ochrony" if fit else "żadna nie mieści się w budżecie — ta jest najbliżej")
    return out


def chosen(propozycje):
    """Warianty potrzebne do PDF-ów: {portal: {osoba: [[życie, pz], …] | True}}."""
    want = {}
    for p in propozycje:
        for l in p["linie"]:
            if l["portal"] in ("warta", "vienna"):
                lst = want.setdefault(l["portal"], {}).setdefault(str(l["osoba"]), [])
                if [l["opcja"]["zycie"], l["opcja"]["pz"]] not in lst:
                    lst.append([l["opcja"]["zycie"], l["opcja"]["pz"]])
            elif l["portal"] == "simplea":
                want.setdefault("simplea", {})[str(l["osoba"])] = True
    return want
