"""Rekrutacja — wgranie CV klienta i propozycja bazy faktów (2.46.0).

Klient wgrywa CV (PDF, Word albo tekst). Tekst czyta LOKALNY model Sebastiana (CV to dane osobowe — nie idzie do
Gemini ani nigdzie poza Maca) i rozpisuje go na pola bazy faktów. Wynik trafia do formularzy startu, gdzie klient
sprawdza i poprawia każde pole, zanim cokolwiek zostanie użyte. Praca w tle — strona odświeża się sama.
"""
import contextlib, io, json, re, threading, zipfile

from . import rdzen as R

MAX_BYTES = 8 * 1024 * 1024
MAX_CHARS = 14000


def text_of(data, filename):
    name = (filename or "").lower()
    if name.endswith(".pdf") or data[:4] == b"%PDF":
        import fitz
        with fitz.open(stream=data, filetype="pdf") as doc:
            return "\n".join(page.get_text() for page in doc)
    if name.endswith(".docx") or data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            xml = z.read("word/document.xml").decode("utf-8", "ignore")
        xml = re.sub(r"</w:p>", "\n", xml)
        xml = re.sub(r"<w:tab/>", "\t", xml)
        return re.sub(r"<[^>]+>", "", xml).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return data.decode("utf-8", "ignore")


PROMPT = """Rozpisz to CV na pola bazy faktów. Przepisuj WYŁĄCZNIE to, co jest w CV — nic nie dodawaj, nie oceniaj, nie upiększaj.
Daty jako MM.RRRR (gdy jest tylko rok: RRRR; trwające: „obecnie”). Punkty obowiązków — krótkie, po polsku, każdy osobno.
Profil: 2–4 zdania w pierwszej osobie, zbudowane tylko z informacji z CV (bez liczb, których w CV nie ma).

CV:
{text}

Zwróć JSON:
{{"osoba": {{"imie": "", "nazwisko": "", "email": "", "telefon": "", "miasto": "", "linkedin": ""}},
 "profil": ["zdanie", "..."],
 "doswiadczenie": [{{"stanowisko": "", "firma": "", "miejsce": "", "od": "", "do": "", "punkty": ["..."]}}],
 "wyksztalcenie": [{{"uczelnia": "", "kierunek": "", "tytul": "", "okres": ""}}],
 "kursy": ["..."], "jezyki": ["np. angielski — B2"], "umiejetnosci": ["..."], "narzedzia": ["np. Excel"], "prawo_jazdy": false}}"""


def _s(x, n=300):
    return re.sub(r"\s+", " ", str(x or "")).strip()[:n]


def merge(f, got):
    """Wpisuje propozycję z modelu do faktów; dane z zaproszenia (imię, nazwisko, mail) mają pierwszeństwo, gdy już są."""
    if not isinstance(got, dict):
        return f, 0
    o = got.get("osoba") or {}
    for k in ("imie", "nazwisko", "email", "telefon", "miasto", "linkedin"):
        if _s(o.get(k)) and not f["osoba"].get(k):
            f["osoba"][k] = _s(o.get(k), 120)
    jobs = []
    for j in got.get("doswiadczenie") or []:
        if isinstance(j, dict) and _s(j.get("stanowisko")):
            jobs.append({"stanowisko": _s(j.get("stanowisko"), 120), "firma": _s(j.get("firma"), 120), "miejsce": _s(j.get("miejsce"), 80),
                         "od": _s(j.get("od"), 20), "do": _s(j.get("do"), 20),
                         "punkty": [_s(p, 300) for p in (j.get("punkty") or []) if _s(p)][:12], "szczegoly": [], "opcjonalne": False})
    edu = [{"uczelnia": _s(e.get("uczelnia"), 160), "kierunek": _s(e.get("kierunek"), 160), "tytul": _s(e.get("tytul"), 80),
            "okres": _s(e.get("okres"), 40)} for e in (got.get("wyksztalcenie") or []) if isinstance(e, dict) and _s(e.get("uczelnia"))]
    n = 0
    if jobs:
        f["doswiadczenie"], n = jobs, n + len(jobs)
    if edu:
        f["wyksztalcenie"], n = edu, n + len(edu)
    for key in ("profil", "kursy", "jezyki", "umiejetnosci"):
        items = [_s(x, 400) for x in (got.get(key) or []) if _s(x)][:20]
        if items:
            f[key], n = items, n + len(items)
    tools = [{"nazwa": _s(x, 60), "poziom": ""} for x in (got.get("narzedzia") or []) if _s(x)][:25]
    if tools:
        f["narzedzia"], n = tools, n + len(tools)
    if got.get("prawo_jazdy") is True:
        f["prawo_jazdy"] = True
    return f, n


def run(ctx, data, filename):
    """Czyta CV i zapisuje propozycję w faktach. Stan w meta „cv_import”: trwa / gotowe:<n> / blad:<opis>."""
    try:
        text = re.sub(r"[ \t]+", " ", text_of(data, filename) or "")
        text = re.sub(r"\n\s*\n+", "\n\n", text).strip()[:MAX_CHARS]
        if len(text) < 200:
            raise ValueError("Z tego pliku nie da się odczytać tekstu (może to skan?). Wgraj CV jako PDF z tekstem albo plik Word.")
        got = ctx.ask(PROMPT.format(text=text), as_json=True, max_tokens=3000, temperature=0.0)
        f, n = merge(R.load_facts(ctx), got)
        if not n:
            raise ValueError("Nie udało się rozpisać CV — uzupełnij dane ręcznie albo spróbuj innego pliku.")
        R.save_facts(ctx, f)
        state = f"gotowe:{n}"
    except Exception as e:
        state = "blad:" + (str(e) if isinstance(e, ValueError) else f"model nie odpowiedział ({type(e).__name__}). Spróbuj za chwilę.")
    with R.db(ctx) as c:
        R.meta_set(c, "cv_import", state[:400])
    return state


def start(ctx, data, filename, background=True):
    if len(data) > MAX_BYTES:
        return "Plik jest za duży (najwyżej 8 MB)."
    if not data:
        return "Wybierz plik z CV."
    with contextlib.suppress(Exception):
        (ctx.folder() / ("cv_oryginal" + ("." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""))[:60]).write_bytes(data)
    with R.db(ctx) as c:
        R.meta_set(c, "cv_import", "trwa")
    if background:
        threading.Thread(target=run, args=(ctx, data, filename), daemon=True, name="cv-import").start()
    else:
        run(ctx, data, filename)
    return ""


def state(c):
    v = R.meta_get(c, "cv_import") or ""
    if v.startswith("gotowe:"):
        return {"stan": "gotowe", "ile": int(v.split(":", 1)[1] or 0)}
    if v.startswith("blad:"):
        return {"stan": "blad", "opis": v.split(":", 1)[1]}
    return {"stan": v}
