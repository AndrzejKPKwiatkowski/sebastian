"""Liczby planu: rezerwa, cele finansowe (oszczędzać vs inwestować), Vienna Kapitalna Przyszłość Pro."""
import math

KPP_GWARANCJA = [(10, 90), (15, 100), (20, 105), (25, 111), (30, 125)]   # % należnie wpłaconych składek (umowa podstawowa)


def zl(v, unit=" zł"):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return "—"
    s = f"{abs(v):,.0f}".replace(",", " ")
    return ("-" if v < 0 else "") + s + unit


def rezerwa(d):
    cel, ma, mies = float(d.get("rezerwa_cel") or 0), float(d.get("rezerwa_aktualna") or 0), float((d.get("przeznaczam") or {}).get("rezerwa") or 0)
    brak = max(0.0, cel - ma)
    return {"cel": cel, "ma": ma, "brak": brak, "mies": mies, "miesiecy": math.ceil(brak / mies) if mies > 0 and brak > 0 else 0,
            "krotnosc": round(ma / float(d.get("wydatki") or 1), 1) if d.get("wydatki") else 0}


def stopa(st, miesiace):
    if miesiace <= 24:
        return float(st.get("stopa_krotki", 2) or 2)
    if miesiace <= 60:
        return float(st.get("stopa_sredni", 3) or 3)
    return float(st.get("stopa_dlugi", 6) or 6)


def cel(c, st):
    """Ile miesięcznie odkładać bez inwestowania i ile przy przykładowej stopie zwrotu (wpłaty na początku miesiąca)."""
    kwota, ma, n = float(c.get("kwota") or 0), float(c.get("posiadane") or 0), int(c.get("miesiace") or 0)
    r = float(c.get("stopa") or stopa(st, n))
    if kwota <= 0 or n <= 0:
        return dict(c, stopa=r, oszczedzac=0, inwestowac=0)
    oszcz = max(0.0, kwota - ma) / n
    i = r / 100 / 12
    if i <= 0:
        inw = oszcz
    else:
        need = max(0.0, kwota - ma * (1 + i) ** n)
        inw = need * i / (((1 + i) ** n - 1) * (1 + i))
    return dict(c, stopa=r, oszczedzac=round(oszcz), inwestowac=round(inw))


def cele(d, st):
    rows = []
    rz = rezerwa(d)
    if rz["cel"] > 0:
        rows.append(cel({"nazwa": "Budowa żelaznej rezerwy", "kwota": rz["cel"], "posiadane": rz["ma"],
                         "miesiace": max(1, rz["miesiecy"] or 12)}, st))
    for c in d.get("cele") or []:
        if float(c.get("kwota") or 0) > 0 and int(c.get("miesiace") or 0) > 0:
            rows.append(cel(c, st))
    if d.get("emerytura", True):
        renta = float(st.get("emerytura_renta_mies", 10000) or 10000)
        rows.append(cel({"nazwa": f"Zabezpieczenie przyszłości ({zl(renta)}/mies. renty kapitałowej)",
                         "kwota": float(st.get("emerytura_kwota", 3000000) or 3000000),
                         "posiadane": sum(float(m.get("kwota") or 0) for m in d.get("majatek") or []
                                          if any(w in str(m.get("nazwa", "")).lower() for w in ("ppk", "ike", "ikze", "obligac", "fundusz", "inwest"))),
                         "miesiace": int(st.get("emerytura_miesiecy", 192) or 192), "stopa": float(st.get("stopa_dlugi", 6) or 6)}, st))
    return rows, totals(rows)


def totals(rows):
    tot = {"oszczedzac": sum(r["oszczedzac"] for r in rows), "inwestowac": sum(r["inwestowac"] for r in rows)}
    tot["roznica"] = tot["oszczedzac"] - tot["inwestowac"]
    tot["kwota"] = sum(float(r["kwota"]) for r in rows)
    tot["zainwestowac"] = round(sum(r["inwestowac"] * int(r["miesiace"]) for r in rows))
    tot["oszczednosc"] = round(tot["kwota"] - tot["zainwestowac"])
    return tot


def fv(mies, lata, r):
    """Wartość wpłat miesięcznych po latach przy rocznej stopie r % (kapitalizacja miesięczna, wpłata na początku miesiąca)."""
    n, i = int(lata * 12), r / 100 / 12
    return mies * n if i == 0 else mies * (((1 + i) ** n - 1) / i) * (1 + i)


def kpp(d, st):
    """Vienna Kapitalna Przyszłość Pro (M1X) tak jak w kalkulatorze Salsy: cała kwota inwestycyjna z analizy na KPP;
    połowa na część gwarantowaną (dożycie = % wpłaconych składek tej części), połowa na część inwestycyjną —
    po opłatach (obsługowa 7 zł + za ryzyko 1 zł) po równo na IKE i IKZE (tylko te, których klient jeszcze nie ma,
    do rocznych limitów), reszta na subkonto składek inwestycyjnych."""
    k = d.get("kpp") or {}
    kwota = float(k.get("kwota") or (d.get("przeznaczam") or {}).get("inwestycje") or 0)
    if kwota <= 0:
        return None
    lata = int(k.get("lata") or st.get("kpp_lata", 20) or 20)
    proc = float(st.get("kpp_podzial_podstawowa_proc", 50) or 50) / 100
    podst = round(float(k.get("gwarantowana") or kwota * proc))
    inw = round(kwota - podst, 2)
    oplaty = float(st.get("kpp_oplata_obslugowa", 7) or 0) + float(st.get("kpp_oplata_ryzyko", 1) or 0)
    netto = max(0.0, inw - oplaty)
    konta = [n for n, ma in (("IKE", d.get("ike_ma")), ("IKZE", d.get("ikze_ma"))) if not ma]
    limity = {"IKE": float(st.get("ike_limit_kwota", 28260) or 28260) / 12, "IKZE": float(st.get("ikze_limit_kwota", 11304) or 11304) / 12}
    podzial, reszta = {}, netto
    for n in konta:
        podzial[n] = round(min(netto / len(konta), limity[n]), 2)
        reszta -= podzial[n]
    podzial["Subkonto"] = round(max(0.0, reszta), 2)
    wplaty = podst * 12 * lata
    g = next((p for y, p in reversed(KPP_GWARANCJA) if lata >= y), KPP_GWARANCJA[0][1])
    zysk = float(k.get("zysk") or 0)
    szacunek = not zysk
    if szacunek:
        zysk = round(wplaty * float(st.get("kpp_zysk_szacunek_proc_rocznie", 1.6) or 1.6) / 100 * lata)
    scen = []
    for part in str(st.get("kpp_scenariusze") or "2,5,8").replace(";", ",").split(","):
        with __import__("contextlib").suppress(ValueError):
            r = float(part.strip())
            scen.append({"stopa": r, "wartosc": round(fv(netto, lata, r))})
    return {"kwota": kwota, "lata": lata, "podstawowa": podst, "inwestycyjna": inw, "oplaty": oplaty, "netto": round(netto, 2),
            "podzial": podzial, "wplaty": wplaty, "gwarancja_proc": g, "gwarantowana": round(wplaty * g / 100), "zysk": zysk,
            "zysk_szacunek": szacunek, "rachunki": konta or ["subkonto składek inwestycyjnych"],
            "wplaty_inw": round(inw * 12 * lata), "scenariusze": scen, "oferta_vienny": bool(k.get("z_oferty"))}
