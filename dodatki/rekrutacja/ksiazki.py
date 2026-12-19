"""Książki i gotowe materiały (2.48.2) — PDF-y, prezentacje i dokumenty od banku → strony, rozdziały, streszczenia, wiki.

Wszystko lokalnie: PyMuPDF / pypdf do tekstu, Tesseract (pol+eng) do skanów, lokalny model Ollama do opracowania.
Źródło każdej informacji to konkretna strona (PDF), slajd (prezentacja) albo fragment (Word, tekst).
"""
import contextlib, json, re, shutil, subprocess, tempfile
from pathlib import Path

FRAGMENT_SLOW = 350          # Word / tekst: „fragment” to ok. 350 słów (nie mają stron)
CHUNK_SLOW = 1800            # ile słów książki naraz idzie do modelu przy wypisywaniu tematów
MAX_ROZDZIAL = 40            # dłuższe rozdziały dzielę na części (stron / slajdów / fragmentów)
GRUPA = 10                   # bez spisu treści: „rozdziały” po 10 stron


def kind_of(ext):
    ext = ext.lower()
    if ext == ".pdf":
        return "dokument"
    if ext == ".pptx":
        return "prezentacja"
    return "tekst"


def label(n, kind):
    n = int(n or 0)
    return {"dokument": f"s. {n}", "prezentacja": f"slajd {n}"}.get(kind, f"fragment {n}")


# ================================================================ OCR (lokalnie: Tesseract)

def tesseract_bin():
    for p in (shutil.which("tesseract"), "/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"):
        if p and Path(p).exists():
            return p
    return ""


def ocr_png(png_path):
    """Obraz strony → tekst (Tesseract, polski + angielski). Bez Tesseracta — pusty tekst."""
    tb = tesseract_bin()
    if not tb:
        return ""
    langs = "pol+eng"
    with contextlib.suppress(Exception):
        have = subprocess.run([tb, "--list-langs"], capture_output=True, text=True, timeout=30).stdout
        if "pol" not in have:
            langs = "eng"
    r = subprocess.run([tb, str(png_path), "stdout", "-l", langs, "--psm", "3"], capture_output=True, text=True, timeout=600)
    return r.stdout if r.returncode == 0 else ""


# ================================================================ odczyt

def read_pdf(path, on_progress=None):
    """→ (strony [(nr, tekst)], spis [(poziom, tytuł, strona)], uwagi). Puste strony ze skanem → OCR."""
    pages, toc, notes, ocr_n, ocr_miss = [], [], [], 0, 0
    try:
        try:
            import pymupdf as fz
        except ImportError:
            import fitz as fz
        doc = fz.open(str(path))
        toc = [(int(l), str(t).strip(), int(p)) for l, t, p, *_ in doc.get_toc(simple=True) if str(t).strip() and int(p) > 0]
        total = doc.page_count
        tmp = Path(tempfile.mkdtemp(prefix="np_ocr_"))
        try:
            for i, page in enumerate(doc, 1):
                text = page.get_text("text") or ""
                if len(text.strip()) < 25 and page.get_images():
                    png = tmp / f"{i}.png"
                    page.get_pixmap(dpi=300).save(str(png))
                    o = ocr_png(png)
                    if o.strip():
                        text, ocr_n = o, ocr_n + 1
                    else:
                        ocr_miss += 1
                pages.append((i, text))
                if on_progress:
                    on_progress(i / max(1, total))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    except ImportError:
        from pypdf import PdfReader
        rd = PdfReader(str(path))
        total = len(rd.pages)
        for i, p in enumerate(rd.pages, 1):
            pages.append((i, p.extract_text() or ""))
            if on_progress:
                on_progress(i / max(1, total))

        def walk(items, lvl=1):
            for it in items:
                if isinstance(it, list):
                    walk(it, lvl + 1)
                else:
                    with contextlib.suppress(Exception):
                        toc.append((lvl, str(it.title).strip(), rd.get_destination_page_number(it) + 1))
        with contextlib.suppress(Exception):
            walk(rd.outline)
    if ocr_n:
        notes.append(f"OCR (Tesseract) na {ocr_n} stronach ze skanu")
    if ocr_miss:
        notes.append(f"{ocr_miss} stron to skany bez rozpoznanego tekstu — zainstaluj Tesseract z językiem polskim "
                     f"(brew install tesseract tesseract-lang)")
    return pages, toc, notes


def read_pptx(path):
    from pptx import Presentation
    pages, toc = [], []
    for i, sl in enumerate(Presentation(str(path)).slides, 1):
        parts, title = [], ""
        for sh in sl.shapes:
            if getattr(sh, "has_text_frame", False) and sh.has_text_frame and sh.text_frame.text.strip():
                parts.append(sh.text_frame.text)
                if not title and getattr(sh, "is_placeholder", False) and "title" in str(getattr(sh.placeholder_format, "type", "")).lower():
                    title = sh.text_frame.text.strip()
        if sl.has_notes_slide and sl.notes_slide.notes_text_frame.text.strip():
            parts.append("Notatki prowadzącego: " + sl.notes_slide.notes_text_frame.text)
        pages.append((i, "\n".join(parts)))
    return pages, toc, []


def _blocks(items):
    """[(tekst, nagłówek_poziom|None)] → fragmenty po ~350 słów; nagłówki → spis treści wskazujący fragment."""
    pages, toc, buf, words = [], [], [], 0
    for text, head in items:
        if head and buf:
            pages.append((len(pages) + 1, "\n".join(buf)))
            buf, words = [], 0
        if head:
            toc.append((head, text.strip()[:120], len(pages) + 1))
        buf.append(text)
        words += len(text.split())
        if words >= FRAGMENT_SLOW:
            pages.append((len(pages) + 1, "\n".join(buf)))
            buf, words = [], 0
    if buf:
        pages.append((len(pages) + 1, "\n".join(buf)))
    return pages, toc


def read_docx(path):
    import docx
    d = docx.Document(str(path))
    items = []
    for p in d.paragraphs:
        if not p.text.strip():
            continue
        m = re.match(r"(?:Heading|Nagłówek)\s*(\d)", p.style.name or "")
        items.append((p.text, int(m.group(1)) if m else None))
    for t in d.tables:
        for r in t.rows:
            items.append((" | ".join(c.text.strip() for c in r.cells), None))
    pages, toc = _blocks(items)
    return pages, toc, []


def read_text(path):
    raw = Path(path).read_text(encoding="utf-8", errors="ignore")
    if Path(path).suffix.lower() in (".srt", ".vtt"):
        raw = "\n".join(l for l in raw.splitlines() if l.strip() and not re.match(r"^(\d+|WEBVTT|[\d:.,]+\s*-->.*)$", l.strip()))
    items = []
    for para in re.split(r"\n\s*\n", raw):
        para = para.strip()
        if not para:
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", para)
        items.append((m.group(2), len(m.group(1))) if m else (para, None))
    pages, toc = _blocks(items)
    return pages, toc, []


def read_document(path, on_progress=None):
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        return read_pdf(path, on_progress)
    if ext == ".pptx":
        return read_pptx(path)
    if ext == ".docx":
        return read_docx(path)
    return read_text(path)


def page_segments(pages):
    """Strony → kawałki (akapity) z numerem strony w „od” — do wyszukiwarki, czatu i podglądu."""
    segs = []
    for nr, text in pages:
        paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", text or "")]
        merged, buf = [], ""
        for p in paras:
            if not p:
                continue
            buf = f"{buf} {p}".strip()
            if len(buf) >= 280:
                merged.append(buf)
                buf = ""
        if buf:
            merged.append(buf)
        segs += [{"od": float(nr), "do": float(nr), "tekst": m} for m in merged]
    return segs


# ================================================================ rozdziały

def chapters(toc, pages, kind):
    """Spis treści → rozdziały [(tytuł, od, do)]. Wybieram poziom, który daje ≥ 2 rozdziały. Bez spisu: po 10 stron.
    Za długie rozdziały dzielę na części."""
    last = pages[-1][0] if pages else 0
    if not last:
        return []
    entries = []
    for lvl in sorted({l for l, _, _ in toc}):
        cand = sorted({(p, t) for l, t, p in toc if l == lvl and 1 <= p <= last})
        if len(cand) >= 2:
            entries = cand
            break
    out = []
    if entries:
        if entries[0][0] > 1:
            out.append(("Wstęp", 1, entries[0][0] - 1))
        for i, (p, t) in enumerate(entries):
            end = entries[i + 1][0] - 1 if i + 1 < len(entries) else last
            out.append((t, p, max(p, end)))
    else:
        for a in range(1, last + 1, GRUPA):
            b = min(last, a + GRUPA - 1)
            out.append((f"{label(a, kind).capitalize()}–{b}" if kind != "tekst" else f"Fragmenty {a}–{b}", a, b))
    final = []
    for t, a, b in out:
        if b - a + 1 <= MAX_ROZDZIAL:
            final.append((t, a, b))
            continue
        for k, s in enumerate(range(a, b + 1, MAX_ROZDZIAL), 1):
            final.append((f"{t} (cz. {k})", s, min(b, s + MAX_ROZDZIAL - 1)))
    return final


def chapter_chunks(segs, chaps, kind, words=CHUNK_SLOW):
    """Tekst rozdziałami, ze znacznikami [s. N] — po ~1800 słów do modelu."""
    out = []
    for title, a, b in chaps or [("Całość", 1, 10 ** 9)]:
        buf, n, cur, start = [f"## {title}"], 0, None, a
        for s in segs:
            if not (a <= s["od"] <= b):
                continue
            if s["od"] != cur:
                cur = s["od"]
                buf.append(f"[{label(cur, kind)}]")
            buf.append(s["tekst"])
            n += len(s["tekst"].split())
            if n >= words:
                out.append({"od": start, "do": cur, "rozdzial": title, "tekst": "\n".join(buf)})
                buf, n, start = [f"## {title} (ciąg dalszy)"], 0, cur
        if n:
            out.append({"od": start, "do": cur if cur is not None else b, "rozdzial": title, "tekst": "\n".join(buf)})
    return out


ROZDZIAL_PROMPT = """Streść rozdział materiałów szkoleniowych dla Agi ({stanowisko}). Prostym językiem — Aga ma ROZUMIEĆ, nie wkuwać.
Nie zmyślaj; jeśli tekst jest urwany albo nieczytelny (np. ze skanu), napisz to.
Zwróć JSON: {{"streszczenie": "3–6 zdań: o czym jest rozdział i po co to jest",
"najwazniejsze": ["5–8 najważniejszych rzeczy do zapamiętania"],
"w_rozmowie": ["jak to wykorzysta w rozmowie z klientem firmowym — 2–4 konkretne sytuacje"],
"procedury": ["nazwy procedur krok po kroku, które są w rozdziale (jeśli są)"]}}

ROZDZIAŁ „{tytul}” ({zakres}):
{tekst}
"""

KSIAZKA_PROMPT = """Aga ({stanowisko}) wrzuciła materiał „{nazwa}” ({strony}). Na podstawie spisu treści i początku tekstu napisz jej
krótko (po polsku, ciepło, prosto): 1–2 zdania, czym jest ten materiał i do czego jej się przyda, potem 3–6 punktów z najważniejszymi
działami. Bez zmyślania. Zakończ zdaniem, że teraz Sebastian czyta całość, streszcza rozdziały i układa wiki.

SPIS TREŚCI:
{spis}

POCZĄTEK:
{tekst}
"""


def chapter_text(segs, a, b, limit=14000):
    return "\n".join(s["tekst"] for s in segs if a <= s["od"] <= b)[:limit]


def summarize_chapter(llm, ctx, stanowisko, title, a, b, kind, segs):
    zakres = f"{label(a, kind)}–{label(b, kind).split(' ')[-1]}"
    return llm(ctx, ROZDZIAL_PROMPT.format(stanowisko=stanowisko, tytul=title, zakres=zakres, tekst=chapter_text(segs, a, b)),
               as_json=True, max_tokens=1800, temperature=0.25)


def teaser(llm, ctx, stanowisko, name, kind, pages, chaps, segs):
    spis = "\n".join(f"- {t} ({label(a, kind)})" for t, a, _ in chaps[:60]) or "(brak spisu treści)"
    n = len(pages)
    strony = {"dokument": f"{n} stron", "prezentacja": f"{n} slajdów"}.get(kind, f"{n} fragmentów")
    return llm(ctx, KSIAZKA_PROMPT.format(stanowisko=stanowisko, nazwa=name, strony=strony, spis=spis,
                                          tekst=" ".join(s["tekst"] for s in segs[:60])[:5000]), max_tokens=700, temperature=0.3)
