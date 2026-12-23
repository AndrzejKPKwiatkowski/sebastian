"""Audyt posiadanych produktów: polisy klienta (PDF / zdjęcia) → lokalny model opisuje każdą (co dobre, na co uważać, odpowiedź
w planie, ocena), obraz pierwszej strony na slajd. Braki (np. brak indywidualnej polisy na życie, brak ochrony dochodu)
Sebastian podpowiada sam — planer zatwierdza i poprawia w formularzu."""
import contextlib, json, re
from pathlib import Path

from . import karta as K

OCENY = ["ZOSTAJE", "REZYGNACJA", "ZMIANA", "DO WERYFIKACJI", "BRAK"]
KOLORY = {"ZOSTAJE": "93C01F", "REZYGNACJA": "35A8E0", "ZMIANA": "F39200", "DO WERYFIKACJI": "8A94A6", "BRAK": "B3261E"}

PROMPT = """Jesteś planerem finansowym inPartners i robisz audyt polisy klienta do jego planu finansowego. Poniżej tekst dokumentu
(polisa, OWU, zrzut z aplikacji). Opisz go KRÓTKO i konkretnie, po polsku, tylko na podstawie tekstu — nie wymyślaj liczb.
Kontekst klientów: {kontekst}

Zwróć JSON:
{{"produkt": "krótka nazwa na slajd, np. INTER – pakiet dla ratownika / Grupówka z pracy – Wojciech / ERGO Hestia – VW Passat",
 "opis": "Ubezpieczyciel – polisa nr … (od–do), jeśli są w tekście",
 "osoba": "imię ubezpieczonego, jeśli wiadomo",
 "rodzaj": "życie|grupowa|zdrowie|NNW|komunikacyjna|nieruchomość|OC|zawodowa|inwestycyjna|inna",
 "skladka_roczna": 0,
 "sumy": {{"zgon": 0, "choroby": 0, "uszczerbek": 0}},
 "dobre": [["pogrubiony początek", " – reszta zdania"], …3–5 punktów],
 "uwaga": [["pogrubiony początek", " – reszta zdania"], …3–4 punkty: luki, limity, wyłączenia, terminy rat],
 "odpowiedz": [["pogrubiony początek:", " reszta"], …2–3 punkty: co z tą polisą robimy w planie],
 "ocena": "ZOSTAJE|REZYGNACJA|ZMIANA|DO WERYFIKACJI",
 "odp_krotko": "jedno zdanie do tabeli podsumowania, np. Bez zmian, przegląd przy odnowieniu 2.09.2027"}}

Sumy: „uszczerbek” = suma za 100% trwałego uszczerbku (np. 480 zł za 1% → 48000); „choroby” = poważne zachorowanie.
Składka roczna: miesięczną × 12. Grupówka z pracy zwykle REZYGNACJA po przyjęciu polisy indywidualnej (jeśli plan ją przewiduje),
OC/komunikacja/zawodowa zwykle ZOSTAJE.

DOKUMENT:
{tekst}
"""


def read(ctx, path, outdir, kontekst=""):
    """Plik polisy → pozycja audytu (obraz pierwszej strony + opis z lokalnego modelu)."""
    path = Path(path)
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    item = {"plik": str(path), "obraz": "", "produkt": path.stem.replace("_", " ")[:60], "opis": "", "osoba": "", "rodzaj": "inna",
            "skladka_roczna": 0, "sumy": {"zgon": 0, "choroby": 0, "uszczerbek": 0}, "dobre": [], "uwaga": [], "odpowiedz": [],
            "ocena": "DO WERYFIKACJI", "odp_krotko": ""}
    if path.suffix.lower() in (".png", ".jpg", ".jpeg"):
        item["obraz"] = str(path)
        return item                                         # zdjęcie: model tekstowy go nie przeczyta — planer uzupełnia opis
    with contextlib.suppress(Exception):
        import pymupdf as fitz
        doc = fitz.open(str(path))
        png = outdir / (path.stem + "_s1.png")
        doc[0].get_pixmap(dpi=120).save(str(png))
        item["obraz"] = str(png)
    text = ""
    with contextlib.suppress(Exception):
        text = K.pdf_text(path)
    if len(text) < 40:
        return item
    with contextlib.suppress(Exception):
        raw = ctx.ask(PROMPT.format(kontekst=kontekst[:600], tekst=text[:12000]), as_json=True, max_tokens=1800, temperature=0.1) or {}
        item.update(normalize(raw))
    return item


def pairs(v):
    out = []
    for x in v or []:
        if isinstance(x, (list, tuple)) and x:
            out.append([str(x[0]).strip(), str(x[1]) if len(x) > 1 else ""])
        elif isinstance(x, str) and x.strip():
            m = re.match(r"^(.{3,60}?)( – .*| - .*|: .*)$", x.strip())
            out.append([m.group(1), m.group(2).replace(" - ", " – ", 1)] if m else ["", x.strip()])
    return out[:6]


def normalize(raw):
    out = {}
    for k in ("produkt", "opis", "osoba", "rodzaj", "odp_krotko"):
        if raw.get(k):
            out[k] = str(raw[k]).strip()[:200]
    if raw.get("skladka_roczna"):
        out["skladka_roczna"] = round(K.num(raw["skladka_roczna"]))
    s = raw.get("sumy") or {}
    out["sumy"] = {k: round(K.num(s.get(k))) for k in ("zgon", "choroby", "uszczerbek")}
    for k in ("dobre", "uwaga", "odpowiedz"):
        out[k] = pairs(raw.get(k))
    oc = str(raw.get("ocena") or "").upper().strip()
    out["ocena"] = oc if oc in OCENY else "DO WERYFIKACJI"
    return out


# ------------------------------------------------------------------ formularz

def to_lines(pairs_):
    return "\n".join((f"{b}{r}" if b else r) for b, r in pairs_ or [])


def from_lines(txt):
    return pairs([x for x in (txt or "").splitlines() if x.strip()])


# ------------------------------------------------------------------ braki i podsumowanie

def braki(dane, insurance=None):
    """Podpowiedzi Sebastiana: czego w ochronie brakuje (planer może je skreślić — „pomiń braki”)."""
    items = dane.get("audyt") or []
    rodzaje = {str(i.get("rodzaj", "")).lower() for i in items}
    out = []
    oferta = ""
    for p in (insurance or {}).get("propozycje") or []:
        if p.get("nazwa") and p["nazwa"] not in oferta:
            oferta += (" lub " if oferta else "") + p["nazwa"]
    if not ({"życie", "zycie", "zdrowie"} & rodzaje):
        out.append({"produkt": "Indywidualna polisa na życie i zdrowie", "skladka_roczna": 0, "ocena": "BRAK",
                    "odp_krotko": (oferta + " – kolejne slajdy") if oferta else "Propozycja w części „Zabezpieczenie standardu życia”"})
    osoby = [o for o in dane.get("osoby") or [] if o.get("dochod")]
    top = max(osoby, key=lambda o: o["dochod"]) if osoby else None
    share = round(100 * top["dochod"] / dane["dochod"]) if top and dane.get("dochod") else 0
    if "dochód" not in rodzaje and "l4" not in " ".join(str(i.get("produkt", "")).lower() for i in items):
        out.append({"produkt": "Ochrona utraty dochodu (prywatne L4)", "skladka_roczna": 0, "ocena": "BRAK",
                    "odp_krotko": (f"{top['imie']} wnosi {share}% dochodu domu – omówimy to w kolejnych krokach" if share >= 55
                                   else "Omówimy w kolejnych krokach")})
    if "nieruchomość" not in rodzaje and any(w in json.dumps(dane.get("polisy_posiadane", ""), ensure_ascii=False).lower()
                                               for w in ("brak: ubezp. nieruch", "brak ubezp. nieruch", "brak ubezpieczenia nieruch")):
        out.append({"produkt": "Ubezpieczenie nieruchomości", "skladka_roczna": 0, "ocena": "BRAK",
                    "odp_krotko": "Kalkulacja przez Dział Opieki Majątkowej (oferta@inpartners.pl)"})
    return out


def summary_rows(dane, insurance=None, limit=5):
    rows = [{"produkt": i.get("produkt", ""), "skladka_roczna": i.get("skladka_roczna", 0), "ocena": i.get("ocena", "DO WERYFIKACJI"),
             "odp_krotko": i.get("odp_krotko") or (i.get("odpowiedz") or [["", ""]])[0][0] + (i.get("odpowiedz") or [["", ""]])[0][1]}
            for i in dane.get("audyt") or []]
    if not dane.get("audyt_bez_brakow"):
        rows += braki(dane, insurance)
    return rows[:limit]
