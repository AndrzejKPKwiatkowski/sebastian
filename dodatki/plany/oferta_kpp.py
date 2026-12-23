"""Oferta Vienna Life z kalkulatora Salsy (PDF „OFR-KALK-M1X-…”) wgrana do planu: składka, okres, podział, dożycie
i udział w zysku (scenariusz umiarkowany) — zastępują szacunek Sebastiana. Strony oferty (z wykresami) idą do prezentacji."""
import contextlib, re
from pathlib import Path

from . import karta as K

PROMPT = """Poniżej tekst kalkulacji Vienna Life „Kapitalna Przyszłość Pro” (oferta z kalkulatora). Wyciągnij liczby DOKŁADNIE
z tekstu (bez zgadywania; brak = 0). „zysk_umiarkowany” to suma udziałów w zysku na koniec okresu w scenariuszu
umiarkowanym/średnim z „Tabeli z wysokością udziału w zysku” (jeśli są tylko dwa scenariusze — niższy).
Zwróć JSON: {{"skladka": 0, "lata": 0, "gwarantowana_mies": 0, "inwestycyjna_mies": 0, "dozycie": 0, "zysk_umiarkowany": 0}}

TEKST:
{tekst}
"""


def read(ctx, path, outdir):
    path = Path(path)
    text = K.pdf_text(path)
    o = {"skladka": 0, "lata": 0, "gwarantowana_mies": 0, "inwestycyjna_mies": 0, "dozycie": 0, "zysk_umiarkowany": 0}
    flat = re.sub(r"\s+", " ", text)
    if m := re.search(r"Sk.adka .{1,2}czna\s*([\d\s.,]+?)\s*z.", flat):
        o["skladka"] = K.num(m.group(1))
    if m := re.search(r"na okres\s*(\d{2})\s*lat", flat):
        o["lata"] = int(m.group(1))
    if m := re.search(r"Cz..\S? gwarantowana\s*([\d\s.,]+?)\s*z.\s*/\s*mc", flat, re.I):
        o["gwarantowana_mies"] = K.num(m.group(1))
    if m := re.search(r"Cz..\S? inwestycyjna\s*([\d\s.,]+?)\s*z.\s*/\s*mc", flat, re.I):
        o["inwestycyjna_mies"] = K.num(m.group(1))
    if m := re.search(r"do.ycia\s*([\d\s.,]+?)\s*z.", flat, re.I):
        o["dozycie"] = K.num(m.group(1))
    with contextlib.suppress(Exception):
        raw = ctx.ask(PROMPT.format(tekst=text[:12000]), as_json=True, max_tokens=400, temperature=0) or {}
        for k in o:
            if not o[k] and K.num(raw.get(k)):
                o[k] = K.num(raw.get(k))
    o["strony"] = render(path, outdir)
    return o


def render(path, outdir, maxpages=4):
    """Strony PDF oferty → PNG (do slajdów). Bez PyMuPDF — bez obrazów (plan i tak powstaje)."""
    out = []
    with contextlib.suppress(Exception):
        import pymupdf as fitz
        outdir = Path(outdir)
        outdir.mkdir(parents=True, exist_ok=True)
        doc = fitz.open(str(path))
        for n, page in enumerate(doc):
            if n >= maxpages:
                break
            f = outdir / f"oferta_vienna_{n + 1}.png"
            page.get_pixmap(dpi=110).save(str(f))
            out.append(str(f))
    return out


def apply(dane, o):
    k = dane.setdefault("kpp", {})
    if o.get("skladka"):
        k["kwota"] = o["skladka"]
    if o.get("lata"):
        k["lata"] = int(o["lata"])
    if o.get("gwarantowana_mies"):
        k["gwarantowana"] = o["gwarantowana_mies"]
    if o.get("zysk_umiarkowany"):
        k["zysk"] = o["zysk_umiarkowany"]
    k["strony_oferty"] = o.get("strony") or []
    k["z_oferty"] = True
    k["oferta"] = {x: o.get(x) for x in ("skladka", "lata", "gwarantowana_mies", "inwestycyjna_mies", "dozycie", "zysk_umiarkowany")}
    return dane
