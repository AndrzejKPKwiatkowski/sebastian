"""Dobór 3 wariantów propozycji (Sebastian 2.42).

Klocki: Warta Ochrona i Vienna Vie na Życie (życie + poważne zachorowanie + uszczerbek NW; w Viennie nowotwór to osobna umowa NZ, doliczana do składki), Simplea (dokładka wg szablonu)
i Leadenhall SquareLife (dokładka na życie). Dla każdej osoby Sebastian sam wybiera układ, który wychodzi lepiej:
Warta albo Vienna (z jednym z policzonych poziomów sum) + ewentualnie Simplea + ewentualnie Leadenhall.

Cele bierze od planera (z analizy): choroby (PZ), uszczerbek, życie. Najważniejsze są choroby i uszczerbki.
Ocena ochrony = ważone pokrycie celów (PZ ×3, uszczerbek ×3, życie ×2), każde ryzyko liczone najwyżej do 100 % celu.
Ocena „rozszerzona” dodatkowo nagradza sumy ponad analizę (do 150 %, za pół wagi).

Trzy warianty (budżet = budżet klienta − stałe koszty):
  Dopasowany   — najbliżej sum z analizy w budżecie, najtaniej (★ rekomendacja),
  Rozszerzony  — najwięcej ochrony (także ponad analizę) do budżet + rozszerzony_proc % — może wyjść nieco ponad budżet,
  Budżetowy    — najwięcej ochrony do budzetowy_proc % ceny Dopasowanego.
Przy równej ochronie wygrywa tańszy układ.
"""
from . import rdzen as R

NAZWY = {"warta": "Warta Ochrona", "vienna": "Vienna — Vie na Życie", "simplea": "Simplea", "leadenhall": "Leadenhall SquareLife (życie)"}
KROTKO = {"warta": "Warta", "vienna": "Vie na Życie", "simplea": "Simplea", "leadenhall": "Leadenhall"}
WAGI = {"pz": 3, "tu": 3, "zycie": 2}
WARIANTY = [("P1", "Rozszerzony", "pełniejsza ochrona, nieco ponad budżet"),
            ("P2", "Dopasowany", "najwięcej ochrony w budżecie klienta"),
            ("P3", "Budżetowy", "najważniejsze ryzyka taniej")]


def _opts(wyniki, pid, i):
    r = wyniki.get(pid) or {}
    if r.get("status") != "ok":
        return []
    return ((r.get("osoby") or {}).get(str(i)) or {}).get("opcje") or []


def simplea_cover(st, o=None):
    """Co daje Simplea: sumy odczytane z kalkulacji, a gdy portal ich nie podał — z ustawień („co daje szablon Simplei”)."""
    found = (o or {}).get("pokrycie") or {}
    if any(found.values()):
        return {k: float(found.get(k) or 0) for k in ("zycie", "pz", "tu")}
    return {k: float(R.kwota(st.get(f"simplea_{k}", 0))) for k in ("zycie", "pz", "tu")}


def coverage(parts, st):
    """Sumy ochrony osoby z wybranych klocków."""
    cov = {"zycie": 0.0, "pz": 0.0, "tu": 0.0}
    for pid, o in parts:
        if pid in ("warta", "vienna"):
            for k in ("zycie", "pz", "tu"):
                cov[k] += float(o.get(k) or 0)
        elif pid == "simplea":
            for k, v in simplea_cover(st, o).items():
                cov[k] += v
        elif pid == "leadenhall":                       # SquareLife — dokładka na życie
            cov["zycie"] += float(o.get("zycie") or 0)
    return cov


def score(cov, cel, ext=False):
    s = 0.0
    for k, w in WAGI.items():
        if cel.get(k):
            r = cov[k] / cel[k]
            s += w * (min(r, 1.0) + (0.5 * min(max(r - 1.0, 0.0), 0.5) if ext else 0.0))
    return round(s, 4)


def person_options(wyniki, i, p, st, ext=False):
    """Wszystkie układy klocków dla jednej osoby: [(koszt, ocena, części)]. Warta albo Vienna obowiązkowo."""
    cel = R.cele(p, st)
    bases = [(pid, o) for pid in ("warta", "vienna") for o in _opts(wyniki, pid, i)]
    simp = [None] + [("simplea", o) for o in _opts(wyniki, "simplea", i)[:1]]
    lh = [None] + [("leadenhall", o) for o in _opts(wyniki, "leadenhall", i)]
    out = []
    for b in bases:
        for s in simp:
            for l in lh:
                parts = [x for x in (b, s, l) if x]
                cost = round(sum(float(o["skladka"]) for _, o in parts), 2)
                out.append((cost, score(coverage(parts, st), cel, ext), parts))
    return out


def pareto(opts):
    """Tylko układy, w których za więcej pieniędzy jest więcej ochrony."""
    best, out = -1.0, []
    for o in sorted(opts, key=lambda x: (x[0], -x[1])):
        if o[1] > best + 1e-9:
            out.append(o)
            best = o[1]
    return out


def combine(fronts):
    """Łączy fronty osób: [(koszt, ocena, [części osoby 0, części osoby 1, …])]."""
    acc = [(0.0, 0.0, [])]
    for f in fronts:
        acc = pareto([(round(a[0] + b[0], 2), round(a[1] + b[1], 4), a[2] + [b[2]]) for a in acc for b in f])
    return acc


def pick(front, cap):
    ok = [x for x in front if x[0] <= cap + 0.01]
    return max(ok, key=lambda x: (x[1], -x[0])) if ok else None


def describe(pid, o):
    if pid == "vienna":                                   # 2.59: PZ w Viennie bez nowotworu — nowotwór (NZ) osobno
        war = f" ({o['pz_wariant_nazwa']})" if o.get("pz_wariant_nazwa") else ""
        nz = f", nowotwór {R.money(o['nz'])}" if o.get("nz") else ", bez nowotworu"
        return f"życie {R.money(o['zycie'])}, choroby{war} {R.money(o['pz'])}{nz}, uszczerbek {R.money(o.get('tu', 0))}, {o.get('lata', '')} lat"
    if pid == "warta":
        return f"życie {R.money(o['zycie'])}, choroby {R.money(o['pz'])}, uszczerbek {R.money(o.get('tu', 0))}, {o.get('lata', '')} lat"
    if pid == "leadenhall":
        return f"życie {R.money(o['zycie'])} na {o.get('lata', '')} lat (SquareLife" + (", ponad analizę — minimum Leadenhalla)" if o.get("ponad_analize") else ")")
    if pid == "simplea":
        c = o.get("pokrycie") or {}
        parts = [f"{n} {R.money(c[k])}" for k, n in (("tu", "uszczerbek"), ("zycie", "życie"), ("pz", "choroby")) if c.get(k)]
        return "dokładka Simplea" + (": " + ", ".join(parts) if parts else " wg kalkulacji-szablonu")
    return ""


def build(dane, wyniki, ustawienia):
    st = ustawienia
    people = dane["osoby"]
    budzet = float(dane.get("budzet") or 0)
    stale = [{"nazwa": x["nazwa"], "kwota": x["kwota"], "rodzaj": "stały koszt"} for x in dane.get("stale") or []]
    stale_sum = sum(x["kwota"] for x in stale)
    fronts, ext_fronts, brak, idx = [], [], [], []
    for i, p in enumerate(people):
        f = pareto(person_options(wyniki, i, p, st))
        if not f:
            brak.append(R.nazwa(p))
            continue
        idx.append(i)
        fronts.append(f)
        ext_fronts.append(pareto(person_options(wyniki, i, p, st, ext=True)))
    portale_brak = [NAZWY[x] for x in ("warta", "vienna", "simplea", "leadenhall") if x in (dane.get("portale") or NAZWY)
                    and (wyniki.get(x) or {}).get("status") != "ok"]
    if not fronts:
        return []
    front, ext = combine(fronts), combine(ext_fronts)
    top = max(x[1] for x in front)
    full = min((x for x in front if x[1] >= top - 1e-9), key=lambda x: x[0])
    limit = (budzet - stale_sum) if budzet else full[0]
    roz = float(R.kwota(st.get("rozszerzony_proc", 20))) / 100
    bud = float(R.kwota(st.get("budzetowy_proc", 70))) / 100
    p2 = pick(front, limit) or front[0]
    p1 = pick(ext, max(limit, p2[0]) * (1 + roz)) or p2
    if p1[0] < p2[0] or [[id(x[1]) for x in pp] for pp in p1[2]] == [[id(x[1]) for x in pp] for pp in p2[2]]:
        p1 = p2
    p3 = pick(front, p2[0] * bud) or front[0]
    if p3[0] >= p2[0] and front.index(p2) > 0:          # budżetowy ma być wyraźnie tańszy
        p3 = front[front.index(p2) - 1]
    p1 = (p1[0], sum(score(coverage(pp, st), R.cele(people[i], st)) for i, pp in zip(idx, p1[2])), p1[2])
    out = []
    for (kod, wariant, sens), (cost, sc, parts) in zip(WARIANTY, (p1, p2, p3)):
        lines, pokrycie = [], []
        for i, person_parts in zip(idx, parts):
            p = people[i]
            cel = R.cele(p, st)
            cov = coverage(person_parts, st)
            pokrycie.append({"osoba": i, "kto": R.nazwa(p), "cel": cel, "ma": cov, "dodatkowe": p.get("dodatkowe") or []})
            for pid, o in person_parts:
                lines.append({"portal": pid, "nazwa": NAZWY[pid], "osoba": i, "kto": R.nazwa(p), "opcja": o, "opis": describe(pid, o),
                              "skladka": round(float(o["skladka"]), 2)})
        used = [KROTKO[x] for x in ("warta", "vienna", "simplea", "leadenhall") if any(l["portal"] == x for l in lines)]
        suma = round(cost + stale_sum, 2)
        out.append({"kod": kod, "wariant": wariant, "sens": sens, "nazwa": " + ".join(used), "linie": lines, "dodatki": stale,
                    "pokrycie": pokrycie, "kpp": 0, "skladki": round(cost, 2), "suma": suma, "budzet": budzet,
                    "roznica": round(budzet - suma, 2) if budzet else 0, "miesci": (not budzet) or suma <= budzet + 0.01,
                    "procent": round(100 * sc / top) if top else 0, "pelne": sc >= top - 1e-9,
                    "ponad_analize": any(c["ma"][k] > c["cel"][k] > 0 for c in pokrycie for k in ("pz", "tu", "zycie")),
                    "brak": portale_brak, "bez_ochrony": brak, "najlepsza": False})
    best = out[1]
    best["najlepsza"] = True
    best["rynek"] = rynek(people, wyniki, st, idx, p2[2])
    best["dlaczego"] = ("najwięcej ochrony w budżecie klienta" if best["miesci"]
                        else "nawet najtańszy układ nie mieści się w budżecie — ten jest najbliżej")
    if out[0]["suma"] <= out[1]["suma"] + 0.01:
        out[0]["sens"] = "wyższych sum nie da się dobrać w tym budżecie — ten sam układ co Dopasowany"
    elif out[0]["miesci"]:
        out[0]["sens"] = "sumy wyższe niż w analizie — nadal w budżecie"
    return out


def rynek(people, wyniki, st, idx, chosen_parts):
    """2.45.10 — „co na to konkurencja”: dla rekomendacji (Dopasowany) i każdej osoby — co dałoby się zrobić w drugim towarzystwie
    jako głównej polisie (z dokładkami Simplea/Leadenhall albo bez): najtańszy układ o tej samej ochronie, a gdy się nie da —
    najlepsza ochrona, jaką tam osiągniemy. Dla planera i klienta: dowód, że rynek został sprawdzony."""
    out = []
    for i, parts in zip(idx, chosen_parts):
        p = people[i]
        cel = R.cele(p, st)
        full = sum(w for k, w in WAGI.items() if cel.get(k)) or 1
        base = next((pid for pid, _ in parts if pid in ("warta", "vienna")), "")
        cost = round(sum(float(o["skladka"]) for _, o in parts), 2)
        sc = score(coverage(parts, st), cel)
        cov = coverage(parts, st)
        row = {"osoba": i, "kto": R.nazwa(p), "cel": cel,
               "wybrane": {"nazwa": " + ".join(KROTKO[x] for x, _ in parts), "skladka": cost, "procent": round(100 * sc / full), "ma": cov},
               "inne": []}
        for b in ("warta", "vienna"):
            if b == base:
                continue
            if (wyniki.get(b) or {}).get("status") != "ok":
                row["inne"].append({"portal": b, "nazwa": NAZWY[b], "uwaga": "nie policzone — portal niedostępny przy tej kalkulacji"})
                continue
            opts = [o for o in person_options(wyniki, i, p, st) if o[2][0][0] == b]
            if not opts:
                continue
            same = [o for o in opts if o[1] >= sc - 1e-9]
            o = min(same, key=lambda x: (x[0], -x[1])) if same else max(opts, key=lambda x: (x[1], -x[0]))
            ma = coverage(o[2], st)
            row["inne"].append({"portal": b, "nazwa": " + ".join(KROTKO[x] for x, _ in o[2]), "skladka": o[0],
                                "procent": round(100 * o[1] / full), "ma": ma, "roznica": round(o[0] - cost, 2),
                                "uwaga": ("ta sama ochrona — " + (f"drożej o {R.money(o[0] - cost)}" if o[0] > cost + 0.005
                                          else f"taniej o {R.money(cost - o[0])}" if o[0] < cost - 0.005 else "ta sama cena"))
                                if same else f"najwięcej, co się da: {round(100 * o[1] / full)} % sum z analizy"})
        out.append(row)
    return out


def key(l):
    o = l["opcja"]
    return f"{int(o['zycie'])}_{int(o['pz'])}_{int(o.get('tu') or 0)}" if l["portal"] in ("warta", "vienna") else ""


def chosen(propozycje):
    """Warianty potrzebne do PDF-ów: {portal: {osoba: [[życie, pz, uszczerbek], …] | True}}."""
    want = {}
    for p in propozycje:
        for l in p["linie"]:
            if l["portal"] in ("warta", "vienna"):
                o = l["opcja"]
                lst = want.setdefault(l["portal"], {}).setdefault(str(l["osoba"]), [])
                t = [int(o["zycie"]), int(o["pz"]), int(o.get("tu") or 0)]
                if t not in lst:
                    lst.append(t)
            elif l["portal"] == "simplea":
                want.setdefault("simplea", {})[str(l["osoba"])] = True
    return want
