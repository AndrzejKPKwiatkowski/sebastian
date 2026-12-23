"""Maile do klienta po prezentacji planu (pliki .eml do otwarcia w programie pocztowym i wysłania):
  1) podziękowanie za spotkanie + plan finansowy w załączniku,
  2) dokumenty: ZIP „Kalkulacje szczegółowe”, ZIP „OWU”, ZIP „Pozostałe wymagane dokumenty”.
OWU i dokumenty wymagane prawem planer wgrywa raz do biblioteki (Plany → Dokumenty do maili), osobno dla każdego produktu;
do maila trafiają tylko te, które pasują do planu. Nic nie jest wysyłane automatycznie."""
import contextlib, io, re, zipfile
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path

PRODUKTY = {"ogolne": "Dokumenty ogólne (zawsze)", "warta": "Warta Ochrona", "vienna": "Vienna Life — Vie na Życie",
            "simplea": "Simplea", "leadenhall": "Leadenhall (SquareLife / utrata dochodu)", "vienna_kpp": "Vienna Life — Kapitalna Przyszłość Pro",
            "conseq": "Conseq (kąsek)"}
KATEGORIE = {"owu": "OWU", "inne": "Pozostałe wymagane dokumenty"}
OK_EXT = (".pdf", ".docx", ".doc", ".jpg", ".png", ".zip")


def library(ctx):
    return ctx.folder() / "dokumenty"


def lib_files(ctx, kategoria, produkt):
    d = library(ctx) / kategoria / produkt
    return sorted(p for p in d.glob("*") if p.is_file()) if d.is_dir() else []


def lib_add(ctx, kategoria, produkt, name, data):
    if kategoria not in KATEGORIE or produkt not in PRODUKTY:
        raise ValueError("nieznana kategoria albo produkt")
    safe = re.sub(r"[^\w.\- ()ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]+", "_", Path(name).name)[:120] or "dokument.pdf"
    if not safe.lower().endswith(OK_EXT):
        raise ValueError("dozwolone: PDF, DOC/DOCX, JPG, PNG, ZIP")
    d = library(ctx) / kategoria / produkt
    d.mkdir(parents=True, exist_ok=True)
    (d / safe).write_bytes(data)
    return safe


def lib_remove(ctx, kategoria, produkt, name):
    p = (library(ctx) / kategoria / produkt / Path(name).name)
    if p.is_file() and library(ctx).resolve() in p.resolve().parents:
        p.unlink()


def products_in_plan(dane, insurance, kp):
    out = ["ogolne"]
    for p in (insurance or {}).get("propozycje") or []:
        for ln in p.get("linie") or []:
            if ln.get("portal") and ln["portal"] not in out:
                out.append(ln["portal"])
    if kp:
        out.append("vienna_kpp")
    if (dane.get("test") or {}).get("zdany"):
        out.append("conseq")
    return out


def calc_files(dane, insurance, plan_folder):
    """PDF-y kalkulacji z Kalkulatora (warianty z planu) + oferta Vienny KPP z Salsy, jeśli wgrana."""
    files = []
    from dodatki.kalkulacje import dobor as D
    pdfy = ((insurance or {}).get("pliki") or {}).get("pdfy") or {}
    for p in (insurance or {}).get("propozycje") or []:
        for ln in p.get("linie") or []:
            with contextlib.suppress(Exception):
                f = ((pdfy.get(ln["portal"]) or {}).get(str(ln["osoba"])) or {}).get(D.key(ln))
                if f and Path(f).is_file() and f not in files:
                    files.append(f)
    oferta = Path(plan_folder) / "oferta_vienna_kpp.pdf"
    if oferta.is_file():
        files.append(str(oferta))
    return [Path(f) for f in files]


def zip_bytes(files, prefix=""):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        seen = set()
        for f in files:
            name = (prefix + f.name)
            n = 1
            while name in seen:
                name = f"{prefix}{f.stem}_{n}{f.suffix}"
                n += 1
            seen.add(name)
            z.write(f, name)
    return buf.getvalue()


def salutation(dane):
    imiona = [o.get("imie") for o in dane.get("osoby") or [] if o.get("imie")]
    if len(imiona) >= 2:
        return "Dzień dobry " + " i ".join(imiona[:2]) + "!", True
    if imiona:
        return f"Dzień dobry {imiona[0]}!", False
    return "Dzień dobry!", True


def signature(pl):
    lines = [pl.get("imie_nazwisko") or "", "Planer finansowy · Investment Partners"]
    if pl.get("telefon"):
        lines.append("tel. " + pl["telefon"])
    if pl.get("email"):
        lines.append(pl["email"])
    return [x for x in lines if x]


def html(before, bullets, after, sig):
    esc = lambda t: (t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))  # noqa: E731
    body = "".join(f"<p>{esc(p)}</p>" for p in before)
    if bullets:
        body += "<ul>" + "".join(f"<li>{esc(b)}</li>" for b in bullets) + "</ul>"
    body += "".join(f"<p>{esc(p)}</p>" for p in after)
    body += "<p style='color:#173358'>" + "<br>".join(esc(s) for s in sig) + "</p>"
    return ("<html><body style=\"font-family:Arial,Helvetica,sans-serif;font-size:14px;color:#222;line-height:1.5\">" + body
            + "</body></html>")


def message(pl, to, subject, before, bullets=None, after=()):
    m = EmailMessage()
    m["Subject"] = subject
    if pl.get("email"):
        m["From"] = formataddr((pl.get("imie_nazwisko") or "", pl["email"]))
    if to:
        m["To"] = to
    m["X-Unsent"] = "1"                                       # Outlook / Apple Mail: wersja robocza do wysłania
    m["Message-ID"] = make_msgid(domain="inpartners.pl")
    sig = signature(pl)
    text = "\n\n".join(list(before) + (["\n".join("• " + b for b in bullets)] if bullets else []) + list(after) + ["\n".join(sig)])
    m.set_content(text)
    m.add_alternative(html(before, bullets, after, sig), subtype="html")
    return m


def build(ctx, dane, pl, plan_pptx, plan_folder, insurance=None, kp=None):
    """Dwa pliki .eml w folderze planu. Zwraca {"maile": [ścieżki], "braki": [czego brakuje w bibliotece]}."""
    from . import obliczenia as O
    plan_folder = Path(plan_folder)
    to = (dane.get("email_klienta") or "").strip()
    hello, plural = salutation(dane)
    prz = dane.get("przeznaczam") or {}
    wy = (lambda a, b: a if plural else b)  # noqa: E731
    steps = []
    for k, label in (("rezerwa", "żelazna rezerwa"), ("zabezpieczenie", "zabezpieczenie (ubezpieczenie na życie i zdrowie)"),
                     ("oszczednosci", "oszczędności na wydatki nieregularne"), ("inwestycje", "inwestycje na przyszłość")):
        if float(prz.get(k) or 0) > 0:
            steps.append(f"{O.zl(prz[k])} miesięcznie – {label}")
    m1 = message(pl, to, "Plan finansowy – " + (dane.get("klient") or wy("dla Państwa", "dla Pana/Pani")), [
        hello,
        wy("Dziękuję za dzisiejsze spotkanie i rozmowę. W załączniku przesyłam Wasz plan finansowy – wszystko, co omawialiśmy, w jednym miejscu.",
           "Dziękuję za dzisiejsze spotkanie i rozmowę. W załączniku przesyłam plan finansowy – wszystko, co omawialiśmy, w jednym miejscu."),
        "Najważniejsze kroki planu:"], steps, [
        wy("W osobnej wiadomości wyślę kalkulacje oraz dokumenty (OWU i pozostałe wymagane informacje) – warto je zachować. "
           "Gdyby pojawiły się pytania, jestem do dyspozycji – śmiało piszcie lub dzwońcie.",
           "W osobnej wiadomości wyślę kalkulacje oraz dokumenty (OWU i pozostałe wymagane informacje) – warto je zachować. "
           "Gdyby pojawiły się pytania, jestem do dyspozycji."),
        "Wszystkiego dobrego!"])
    if plan_pptx and Path(plan_pptx).is_file():
        m1.add_attachment(Path(plan_pptx).read_bytes(), maintype="application",
                          subtype="vnd.openxmlformats-officedocument.presentationml.presentation", filename=Path(plan_pptx).name)
    produkty = products_in_plan(dane, insurance, kp)
    kalk = calc_files(dane, insurance, plan_folder)
    owu = [f for p in produkty for f in lib_files(ctx, "owu", p)]
    inne = [f for p in produkty for f in lib_files(ctx, "inne", p)]
    zips = [(n, files) for n, files in (("1_Kalkulacje_szczegolowe.zip", kalk), ("2_OWU.zip", owu), ("3_Pozostale_wymagane_dokumenty.zip", inne)) if files]
    opis = [f"{n.split('_', 1)[1].replace('_', ' ').replace('.zip', '')} ({len(fs)} plik{'i' if 1 < len(fs) < 5 else 'ów' if len(fs) >= 5 else ''})"
            for n, fs in zips]
    m2 = message(pl, to, "Plan finansowy – kalkulacje i dokumenty", [
        hello,
        wy("Zgodnie z obietnicą przesyłam kalkulacje i dokumenty do Waszego planu finansowego. W załącznikach znajdziecie:",
           "Zgodnie z obietnicą przesyłam kalkulacje i dokumenty do planu finansowego. W załącznikach znajdzie Pan/Pani:")],
        opis or ["dokumenty dośle planer w kolejnej wiadomości"], [
        wy("Prosimy o zapoznanie się z dokumentami przed podjęciem decyzji. Chętnie odpowiem na wszystkie pytania.",
           "Proszę o zapoznanie się z dokumentami przed podjęciem decyzji. Chętnie odpowiem na wszystkie pytania."),
        "Pozdrawiam serdecznie"])
    for n, files in zips:
        m2.add_attachment(zip_bytes(files), maintype="application", subtype="zip", filename=n)
    out1, out2 = plan_folder / "Mail_1_plan_finansowy.eml", plan_folder / "Mail_2_kalkulacje_i_dokumenty.eml"
    out1.write_bytes(bytes(m1))
    out2.write_bytes(bytes(m2))
    braki = [PRODUKTY[p] for p in produkty if p != "ogolne" and not lib_files(ctx, "owu", p)]
    return {"maile": [str(out1), str(out2)], "braki": braki, "bez_adresu": not to,
            "zipy": {n: len(fs) for n, fs in zips}}
