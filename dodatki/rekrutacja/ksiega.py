"""Wspólny podręcznik (2.49.0) — JEDNA książka ze wszystkich materiałów i nagrań Agi, w naszym stylu.

Nie zbiór streszczeń poszczególnych PDF-ów: Sebastian bierze całą wiedzę z wiki (która powstała ze wszystkich źródeł), układa ją
tematycznie w części i rozdziały, pisze każdy rozdział od nowa — prostym, ciepłym językiem, z procedurami krok po kroku, ramkami
„Zapamiętaj / Uwaga / W praktyce”, przykładowymi rozmowami z klientem, ćwiczeniami i scenkami — i wydaje to w dwóch formach:
  • PDF — okładka, klikalny spis treści z numerami stron, zakładki, nagłówki z tytułem rozdziału, ramki, ćwiczenia, odpowiedzi,
    słowniczek, źródła,
  • EPUB 3 — do czytnika i do słuchania przez syntezator mowy (semantyczne nagłówki, język polski, spis nawigacyjny, bez emoji,
    metadane dostępności).
Wszystko lokalnie (lokalny model Ollama, reportlab, zip). Rozdziały, których źródła się nie zmieniły, nie są pisane od nowa.
"""
import contextlib, datetime as dt, hashlib, html as H, json, re, uuid, zipfile
from pathlib import Path

from . import nowa_praca as NP

TITLE = "Podręcznik nowej pracy"
SUBTITLE = "Inspektor w contact center dla klientów firmowych · Bank Pekao S.A."
WERSJA_PROMPTOW = "1"
RAMKI = {"ZAPAMIĘTAJ": ("Zapamiętaj", "#f4ecdb", "#b8934a"), "UWAGA": ("Uwaga", "#f7ecee", "#7b1e2e"),
         "W PRAKTYCE": ("W praktyce", "#eaf3ee", "#2e7d4f"), "KROK PO KROKU": ("Krok po kroku", "#eef1f6", "#3d5a80")}
MOWCY = ("Klient", "Klientka", "Aga", "Konsultantka", "Konsultant")

SCHEMA = """
CREATE TABLE IF NOT EXISTS np_meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS ksiega_cache(hash TEXT PRIMARY KEY, tresc TEXT, zmieniono TEXT);
CREATE TABLE IF NOT EXISTS ksiega(nr INTEGER PRIMARY KEY, czesc TEXT, tytul TEXT, cel TEXT, hasla TEXT, hash TEXT, tresc TEXT,
  zmieniono TEXT);
"""


def db(ctx):
    c = NP.db(ctx)
    c.executescript(SCHEMA)
    return c


def meta_get(ctx, k, default=""):
    with contextlib.closing(db(ctx)) as c:
        r = c.execute("SELECT v FROM np_meta WHERE k=?", (k,)).fetchone()
        return r["v"] if r else default


def meta_set(ctx, k, v):
    with NP.LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("INSERT INTO np_meta(k, v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, str(v)))
        c.commit()


def mark_dirty(ctx, full=False):
    """full=True — ułóż całą książkę od nowa (nowy plan); inaczej nowa wiedza dochodzi jako nowe rozdziały."""
    if full:
        meta_set(ctx, "ksiega_od_nowa", "1")
    meta_set(ctx, "ksiega_nieaktualna", "1")


def status(ctx):
    with contextlib.suppress(Exception):
        return json.loads(meta_get(ctx, "ksiega_stan", "{}") or "{}")
    return {}


def set_status(ctx, **kw):
    st = status(ctx)
    st.update(kw)
    meta_set(ctx, "ksiega_stan", json.dumps(st, ensure_ascii=False))


def folder(ctx):
    p = NP.folder(ctx) / "ksiega"
    p.mkdir(parents=True, exist_ok=True)
    return p


def pdf_path(ctx):
    return folder(ctx) / "Podrecznik_nowej_pracy.pdf"


def epub_path(ctx):
    return folder(ctx) / "Podrecznik_nowej_pracy.epub"


# ================================================================ materiał i plan

def articles(ctx):
    with contextlib.closing(db(ctx)) as c:
        return [dict(r) for r in c.execute("SELECT slug, tytul, streszczenie, tresc, kolejnosc FROM artykuly WHERE gotowy=1 "
                                           "ORDER BY kolejnosc")]


PLAN_PROMPT = """Układasz JEDNĄ spójną książkę-podręcznik dla Agi ({stanowisko}) z jej prywatnej wiki (hasła powstały z wielu
szkoleń, nagrań i materiałów banku). Ułóż hasła tematycznie — tak, jak uczy się nowej pracy: od podstaw (bank, rola, systemy,
bezpieczeństwo, rozmowa z klientem) do spraw szczegółowych i trudnych przypadków. NIE układaj według źródeł.

Zasady:
- 3–8 CZĘŚCI, w każdej 2–7 ROZDZIAŁÓW, w rozdziale 1–6 haseł, które naprawdę do siebie pasują,
- KAŻDE hasło dokładnie raz (użyj podanych identyfikatorów „slug”),
- tytuły części i rozdziałów — krótkie, ludzkie, zachęcające (np. „Kiedy klient nie może się zalogować”),
- „cel” — jedno zdanie: co Aga będzie umiała po rozdziale.

Zwróć JSON: {{"czesci": [{{"tytul": "...", "rozdzialy": [{{"tytul": "...", "cel": "...", "hasla": ["slug", ...]}}]}}]}}

HASŁA:
{hasla}
"""

CHAPTER_PROMPT = """Piszesz rozdział {nr} z {n} JEDNEJ książki-podręcznika dla Agi — {stanowisko}.
Część: „{czesc}”. Rozdział: „{tytul}”. Cel rozdziału: {cel}
Poprzedni rozdział: „{poprzedni}”. Następny: „{nastepny}”.

Materiał źródłowy to hasła z jej wiki (powstały z różnych szkoleń i dokumentów banku, każde trochę innym stylem).
Twoje zadanie: napisać z tego JEDEN, płynny, BARDZO SZCZEGÓŁOWY rozdział książki w NASZYM stylu — styl źródeł ma zniknąć.

NASZ STYL:
- po polsku, ciepło i prosto, do Agi na „Ty” — jak mądra, życzliwa koleżanka z doświadczeniem, która tłumaczy SENS,
- każde fachowe słowo wyjaśnione przy pierwszym użyciu, krótkie akapity, przykłady z życia firm klientów (JDG, spółki),
- procedury krok po kroku WIERNIE z materiału (dokładne nazwy przycisków, ekranów, kolejność) — ich nie upraszczaj,
- nie zmyślaj niczego, czego nie ma w materiale; co niepewne — oznacz „(do potwierdzenia na szkoleniu)”,
- znaczniki „[?N]” z materiału przepisz DOKŁADNIE przy tej samej informacji (na końcu zdania lub kroku) — to odnośniki
  do miejsc, które Aga sprawdzi w nagraniu; nie wymyślaj własnych,
- bez powtarzania tych samych informacji z różnych haseł — połącz je w jedną opowieść,
- długość: wyczerpująco, typowo 2000–4000 słów.

UKŁAD I FORMAT (Markdown, bez emoji, bez nagłówka z tytułem rozdziału — go dodam sam):
- zacznij 2–4 zdaniami wprowadzenia: o czym jest rozdział i dlaczego to ważne przy telefonie od klienta,
- podrozdziały „## …”, niżej „### …”,
- kroki procedur jako lista numerowana „1. …”,
- ramki — linie zaczynające się od „> ZAPAMIĘTAJ:”, „> UWAGA:”, „> W PRAKTYCE:” (kolejne linie ramki też od „> ”),
- przykładowe rozmowy — każda kwestia w osobnej linii: „Klient: …” / „Aga: …”,
- na koniec „## Podsumowanie” (5–8 punktów) — bez ćwiczeń, ćwiczenia dodam sama.

MATERIAŁ (hasła wiki i wierne procedury z notatek):
{material}
"""

INTRO_PROMPT = """Napisz wstęp do książki „{tytul}” — podręcznika dla Agi ({stanowisko}), złożonego przez Sebastiana z jej szkoleń
i materiałów banku. Po polsku, ciepło, prosto, na „Ty”, bez emoji. Markdown z podrozdziałami „## …”:
## Witaj w nowej pracy (2–3 akapity: czym jest jej praca i dlaczego jest ważna dla firm-klientów)
## Jak korzystać z tej książki (czytanie po kolei vs. sięganie do rozdziałów; ramki Zapamiętaj/Uwaga/W praktyce; ćwiczenia
i scenki na końcu rozdziałów; odpowiedzi i słowniczek na końcu; wersja do słuchania)
## Co znajdziesz w środku (krótko o każdej części)
Na końcu jedno zdanie otuchy. Nie zmyślaj procedur.

CZĘŚCI I ROZDZIAŁY:
{spis}
"""


def make_plan(ctx, arts):
    """→ [{czesc, tytul, cel, hasla}]. Model układa tematycznie; każde hasło dokładnie raz; brakujące — do rozdziału „Inne tematy”.
    Gdy model zawiedzie — po 4 hasła w kolejności kursu."""
    slugs = [a["slug"] for a in arts]
    listing = "\n".join(f"- {a['slug']}: {a['tytul']} — {str(a['streszczenie'] or '')[:180]}" for a in arts)
    plan = {}
    with contextlib.suppress(Exception):
        plan = NP.llm(ctx, PLAN_PROMPT.format(stanowisko=NP.STANOWISKO, hasla=listing), as_json=True, max_tokens=6000,
                      temperature=0.2, num_ctx=_ctx_len(ctx))
    out, used = [], set()
    for part in plan.get("czesci") or []:
        if not isinstance(part, dict):
            continue
        for ch in part.get("rozdzialy") or []:
            if not isinstance(ch, dict):
                continue
            hs = [h for h in ch.get("hasla") or [] if h in slugs and h not in used]
            if not hs:
                continue
            used.update(hs)
            out.append({"czesc": str(part.get("tytul") or "Część").strip()[:120], "tytul": str(ch.get("tytul") or "Rozdział").strip()[:140],
                        "cel": str(ch.get("cel") or "").strip()[:300], "hasla": hs})
    rest = [s for s in slugs if s not in used]
    if out and rest:
        for i in range(0, len(rest), 5):
            out.append({"czesc": "Uzupełnienia", "tytul": "Inne ważne tematy" + (f" ({i // 5 + 1})" if len(rest) > 5 else ""),
                        "cel": "Poznasz tematy, które nie zmieściły się w poprzednich rozdziałach.", "hasla": rest[i:i + 5]})
    if not out:
        by = {a["slug"]: a for a in arts}
        for i in range(0, len(slugs), 4):
            grp = slugs[i:i + 4]
            out.append({"czesc": "Podręcznik", "tytul": by[grp[0]]["tytul"] + (" i pokrewne" if len(grp) > 1 else ""),
                        "cel": "", "hasla": grp})
    return out


def _ctx_len(ctx):
    return int(ctx.settings().get("praca_ksiega_kontekst", 24576) or 24576)


def chapter_material(ctx, slugs, limit=26000):
    with contextlib.closing(db(ctx)) as c:
        parts = []
        for s in slugs:
            a = c.execute("SELECT tytul, tresc FROM artykuly WHERE slug=?", (s,)).fetchone()
            if not a:
                continue
            procs = []
            for n in c.execute("SELECT dane FROM notatki WHERE artykul=?", (s,)):
                with contextlib.suppress(Exception):
                    for p in json.loads(n["dane"] or "{}").get("procedury") or []:
                        if isinstance(p, dict) and p.get("kroki"):
                            procs.append(f"- {p.get('nazwa', 'Procedura')}: " + " → ".join(map(str, p["kroki"])))
            block = f"### HASŁO: {a['tytul']}\n{(a['tresc'] or '')[:6000]}"
            if procs:
                block += "\nWIERNE PROCEDURY Z NOTATEK:\n" + "\n".join(dict.fromkeys(procs))[:3000]
            parts.append(block)
    text = "\n\n".join(parts)
    return text[:limit]


def chapter_hash(ctx, ch):
    with contextlib.closing(db(ctx)) as c:
        bodies = [c.execute("SELECT tresc FROM artykuly WHERE slug=?", (s,)).fetchone() for s in ch["hasla"]]
    raw = json.dumps([WERSJA_PROMPTOW, ch["tytul"], ch["cel"], ch["hasla"], [b["tresc"] if b else "" for b in bodies]], ensure_ascii=False)
    return hashlib.sha1(raw.encode()).hexdigest()


def clean_md(md):
    md = re.sub(r"(?s)^```(?:markdown)?\s*|\s*```$", "", str(md or "").strip())
    md = re.sub(r"^#\s+.*\n", "", md)                    # własny tytuł rozdziału — dodaję sama
    return md.replace("⚠", "Uwaga:").strip()


# ================================================================ składanie

def build(ctx, stop=None):
    """Plan → rozdziały (z pamięcią podręczną) → wstęp → PDF + EPUB. Zwraca True, gdy książka powstała."""
    arts = articles(ctx)
    if not arts:
        set_status(ctx, etap="pusto", info="Książka powstanie, gdy w wiki będą pierwsze hasła.", postep=0)
        meta_set(ctx, "ksiega_nieaktualna", "0")
        return False
    NP.guard_model(NP.model_name(ctx))
    full = meta_get(ctx, "ksiega_od_nowa") == "1"
    with contextlib.closing(db(ctx)) as c:
        old = [dict(r) for r in c.execute("SELECT * FROM ksiega ORDER BY nr")]
    plan = []
    key = hashlib.sha1(json.dumps([full, sorted(a["slug"] for a in arts), [r["hash"] for r in old]]).encode()).hexdigest()
    with contextlib.suppress(Exception):               # przerwane składanie — ten sam plan, żeby napisane rozdziały pasowały
        saved = json.loads(meta_get(ctx, "ksiega_plan_w_toku", "{}") or "{}")
        if saved.get("klucz") == key:
            plan = saved.get("plan") or []
    if plan:
        pass
    elif old and not full:                               # 2.49: układ zostaje — nowa wiedza to NOWE rozdziały na końcu
        alive = {a["slug"] for a in arts}
        for r in old:
            hs = [h for h in json.loads(r["hasla"] or "[]") if h in alive]
            if hs:
                plan.append({"czesc": r["czesc"], "tytul": r["tytul"], "cel": r["cel"], "hasla": hs})
        known = {h for ch in plan for h in ch["hasla"]}
        fresh = [a for a in arts if a["slug"] not in known]
        if fresh:
            set_status(ctx, etap="plan", info=f"dokładam nowe rozdziały ({len(fresh)} nowych haseł)", postep=1, start=NP.now(ctx))
            used_parts = {ch["czesc"] for ch in plan}
            for ch in make_plan(ctx, fresh):
                if ch["czesc"] in used_parts:          # nowe części nie mieszają się ze starymi
                    ch["czesc"] = f"{ch['czesc']} (uzupełnienie)"
                plan.append(ch)
    else:
        set_status(ctx, etap="plan", info="układam plan książki", postep=1, start=NP.now(ctx))
        plan = make_plan(ctx, arts)
    meta_set(ctx, "ksiega_plan_w_toku", json.dumps({"klucz": key, "plan": plan}, ensure_ascii=False))
    with contextlib.closing(db(ctx)) as c:
        cache = {r["hash"]: r["tresc"] for r in c.execute("SELECT hash, tresc FROM ksiega_cache WHERE tresc<>''")}
        cache.update({r["hash"]: r["tresc"] for r in c.execute("SELECT hash, tresc FROM ksiega WHERE tresc<>''")})
    rows = []
    for i, ch in enumerate(plan, 1):
        if stop is not None and stop.is_set():
            return False
        if NP.next_job(ctx):                            # nowe pliki mają pierwszeństwo — wrócę do książki później
            set_status(ctx, etap="przerwa", info="przerwa — najpierw opracowuję nowe pliki (napisane rozdziały są zapisane)")
            return False
        h = chapter_hash(ctx, ch)
        md = cache.get(h)
        if not md:
            set_status(ctx, etap="rozdzialy", info=f"piszę rozdział {i}/{len(plan)}: {ch['tytul']}", postep=round(2 + 88 * (i - 1) / len(plan), 1))
            md = clean_md(NP.llm(ctx, CHAPTER_PROMPT.format(
                nr=i, n=len(plan), stanowisko=NP.STANOWISKO, czesc=ch["czesc"], tytul=ch["tytul"], cel=ch["cel"] or "—",
                poprzedni=plan[i - 2]["tytul"] if i > 1 else "(to pierwszy rozdział)",
                nastepny=plan[i]["tytul"] if i < len(plan) else "(to ostatni rozdział)",
                material=chapter_material(ctx, ch["hasla"])), max_tokens=7000, temperature=0.35, num_ctx=_ctx_len(ctx)))
            with NP.LOCK, contextlib.closing(db(ctx)) as c:
                c.execute("INSERT OR REPLACE INTO ksiega_cache(hash, tresc, zmieniono) VALUES(?,?,?)", (h, md, NP.now(ctx)))
                c.commit()
        rows.append((i, ch["czesc"], ch["tytul"], ch["cel"], json.dumps(ch["hasla"]), h, md, NP.now(ctx)))
    spis = "\n".join(f"{r[1]} → {r[2]}" for r in rows)
    ih = hashlib.sha1((WERSJA_PROMPTOW + spis).encode()).hexdigest()
    intro = meta_get(ctx, "ksiega_wstep") if meta_get(ctx, "ksiega_wstep_hash") == ih else ""
    if not intro:
        set_status(ctx, etap="wstep", info="piszę wstęp", postep=91)
        intro = clean_md(NP.llm(ctx, INTRO_PROMPT.format(tytul=TITLE, stanowisko=NP.STANOWISKO, spis=spis), max_tokens=2500,
                                temperature=0.35, num_ctx=_ctx_len(ctx)))
        meta_set(ctx, "ksiega_wstep", intro)
        meta_set(ctx, "ksiega_wstep_hash", ih)
    with NP.LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("DELETE FROM ksiega")
        c.executemany("INSERT INTO ksiega(nr, czesc, tytul, cel, hasla, hash, tresc, zmieniono) VALUES(?,?,?,?,?,?,?,?)", rows)
        c.commit()
    set_status(ctx, etap="sklad", info="składam PDF i EPUB", postep=95)
    book = load_book(ctx)
    render_pdf(ctx, book, pdf_path(ctx))
    render_epub(ctx, book, epub_path(ctx))
    words = sum(len(ch["tresc"].split()) for ch in book["rozdzialy"]) + len(book["wstep"].split())
    set_status(ctx, etap="gotowe", info="", postep=100, zbudowano=NP.now(ctx), rozdzialy=len(rows),
               czesci=len({r[1] for r in rows}), slowa=words, hasla=len(arts))
    meta_set(ctx, "ksiega_nieaktualna", "0")
    meta_set(ctx, "ksiega_od_nowa", "0")
    meta_set(ctx, "ksiega_plan_w_toku", "{}")
    return True


def build_if_needed(ctx, stop=None):
    if meta_get(ctx, "ksiega_nieaktualna") != "1" or not ctx.settings().get("praca_ksiega_auto", True):
        return False
    try:
        return build(ctx, stop)
    except Exception as e:
        ctx.log.exception("Nowa praca: podręcznik")
        set_status(ctx, etap="blad", info=f"{type(e).__name__}: {str(e)[:300]}")
        meta_set(ctx, "ksiega_nieaktualna", "0")      # bez pętli błędów — „Złóż od nowa” albo nowy plik uruchomi ponownie
        return False


def load_book(ctx):
    """Książka do składu: wstęp, rozdziały z ćwiczeniami i źródłami, słowniczek."""
    with contextlib.closing(db(ctx)) as c:
        chs = [dict(r) for r in c.execute("SELECT * FROM ksiega ORDER BY nr")]
        for ch in chs:
            slugs = json.loads(ch["hasla"] or "[]")
            q = ",".join("?" * len(slugs)) or "''"
            ch["quiz"] = [json.loads(r["dane"]) for r in c.execute(
                f"SELECT dane FROM pytania WHERE rodzaj='quiz' AND artykul IN ({q}) ORDER BY id", slugs)][:8]
            ch["scenki"] = [json.loads(r["dane"]) for r in c.execute(
                f"SELECT dane FROM pytania WHERE rodzaj='scenka' AND artykul IN ({q}) ORDER BY id", slugs)][:3]
            src = []
            for r in c.execute(f"SELECT DISTINCT p.nazwa, p.rodzaj, n.od FROM notatki n JOIN pliki p ON p.id=n.plik "
                               f"WHERE n.artykul IN ({q}) ORDER BY p.kolejnosc, n.od", slugs):
                src.append(f"{r['nazwa']} ({NP.mmss(r['od'], r['rodzaj'])})")
            ch["zrodla"] = list(dict.fromkeys(src))[:14]
        terms = [dict(r) for r in c.execute("SELECT termin, wyjasnienie FROM pojecia ORDER BY termin COLLATE NOCASE")]
    global LINK_BASE
    with contextlib.suppress(Exception):
        from . import panel as PNL
        LINK_BASE = (PNL.panel_url(ctx) or "").rstrip("/")
    with contextlib.suppress(Exception):                # 2.50: wyjaśnione wątpliwości znikają, otwarte zostają jako odnośniki
        from . import porzadki as PZ
        for ch in chs:
            ch["tresc"] = PZ.live_markers(ctx, ch["tresc"])
    return {"wstep": meta_get(ctx, "ksiega_wstep"), "rozdzialy": chs, "pojecia": terms,
            "data": dt.date.today().strftime("%d.%m.%Y"), "id": book_id(ctx)}


def book_id(ctx):
    bid = meta_get(ctx, "ksiega_id")
    if not bid:
        bid = str(uuid.uuid4())
        meta_set(ctx, "ksiega_id", bid)
    return bid


# ================================================================ Markdown → bloki (wspólne dla PDF, EPUB i panelu)

LINK_BASE = ""


def _marker_link(m, pdf=False):
    href = f"{LINK_BASE}/praca/watpliwosc/{m.group(1)}"
    if pdf:
        return f' <a href="{href}" color="#7b1e2e"><u>[do sprawdzenia]</u></a>' if LINK_BASE else " [do sprawdzenia]"
    return f' <a class="watpl" href="{href}">[do sprawdzenia]</a>' if LINK_BASE else " [do sprawdzenia]"


EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]")


def tidy(t):
    return EMOJI.sub("", str(t or "")).strip()


def blocks(md):
    """→ [(typ, …)]: ('h', poziom, tekst) · ('p', tekst) · ('ol'|'ul', [teksty]) · ('ramka', rodzaj, [linie]) · ('rozmowa', kto, tekst)."""
    out, lst, box = [], None, None
    for raw in str(md or "").splitlines():
        line = tidy(raw)
        mq = re.match(r"^>\s?(.*)", line)
        if mq:
            body = mq.group(1).strip()
            mk = re.match(r"^\*{0,2}(ZAPAMIĘTAJ|UWAGA|W PRAKTYCE|KROK PO KROKU)\*{0,2}\s*:?\s*(.*)", body, re.I)
            if mk:
                box = ("ramka", mk.group(1).upper(), [mk.group(2)] if mk.group(2) else [])
                out.append(box)
            elif box is not None:
                if body:
                    box[2].append(body)
            else:
                box = ("ramka", "ZAPAMIĘTAJ", [body] if body else [])
                out.append(box)
            lst = None
            continue
        box = None
        m_ol, m_ul = re.match(r"^\s*(\d+)[.)]\s+(.*)", line), re.match(r"^\s*[-*•]\s+(.*)", line)
        if m_ol or m_ul:
            kind = "ol" if m_ol else "ul"
            if not lst or lst[0] != kind:
                lst = (kind, [])
                out.append(lst)
            lst[1].append((m_ol or m_ul).group(2 if m_ol else 1))
            continue
        lst = None
        if not line:
            continue
        h = re.match(r"^(#{1,4})\s+(.*)", line)
        if h:
            out.append(("h", max(2, min(4, len(h.group(1)))), h.group(2).strip("# ")))
            continue
        d = re.match(r"^\*{0,2}(" + "|".join(MOWCY) + r")\*{0,2}\s*:\s*(.+)", line)
        if d:
            out.append(("rozmowa", d.group(1), d.group(2)))
            continue
        out.append(("p", line))
    return [b for b in out if not (b[0] == "ramka" and not b[2])]


def inline_html(t):
    t = H.escape(tidy(t), quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", t)
    t = NP.MARKER.sub(_marker_link, t)
    return re.sub(r"\[\[(.+?)\]\]", r"<em>\1</em>", t)


def inline_pdf(t):
    t = H.escape(tidy(t), quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<i>\1</i>", t)
    t = NP.MARKER.sub(lambda m: _marker_link(m, pdf=True), t)
    return re.sub(r"\[\[(.+?)\]\]", r"<i>\1</i>", t)


def blocks_html(md, base_level=0):
    """XHTML (EPUB i panel). base_level podnosi nagłówki (## → h2 + base)."""
    out = []
    for b in blocks(md):
        if b[0] == "h":
            lvl = min(6, b[1] + base_level)
            out.append(f"<h{lvl}>{inline_html(b[2])}</h{lvl}>")
        elif b[0] == "p":
            out.append(f"<p>{inline_html(b[1])}</p>")
        elif b[0] in ("ol", "ul"):
            out.append(f"<{b[0]}>" + "".join(f"<li>{inline_html(x)}</li>" for x in b[1]) + f"</{b[0]}>")
        elif b[0] == "ramka":
            name = RAMKI.get(b[1], (b[1].capitalize(),))[0]
            cls = {"ZAPAMIĘTAJ": "zapamietaj", "UWAGA": "uwaga", "W PRAKTYCE": "w-praktyce"}.get(b[1], "krok")
            out.append(f'<div class="ramka {cls}" role="note"><p class="ramka-tytul"><strong>{name}</strong></p>'
                       + "".join(f"<p>{inline_html(x)}</p>" for x in b[2]) + "</div>")
        elif b[0] == "rozmowa":
            out.append(f'<p class="rozmowa"><strong>{H.escape(b[1])}:</strong> {inline_html(b[2])}</p>')
    return "\n".join(out)


# ================================================================ PDF

def render_pdf(ctx, book, dest):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.platypus import (BaseDocTemplate, Frame, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph,
                                    Spacer, Table, TableStyle)
    from reportlab.platypus.tableofcontents import TableOfContents
    from . import dokumenty as DK
    reg, bold, ital, light = DK.fonts()
    with contextlib.suppress(Exception):
        pdfmetrics.registerFontFamily(reg, normal=reg, bold=bold, italic=ital, boldItalic=bold)
    bordo, gold, ink, soft = colors.HexColor("#7b1e2e"), colors.HexColor("#b8934a"), colors.HexColor("#23201c"), colors.HexColor("#6e665d")
    S = lambda name, **kw: ParagraphStyle(name, fontName=kw.pop("font", reg), textColor=kw.pop("color", ink), **kw)  # noqa: E731
    st = {"cover": S("cover", font=bold, fontSize=34, leading=40, color=colors.white, alignment=TA_CENTER),
          "coversub": S("coversub", fontSize=13, leading=19, color=colors.HexColor("#f4ecdb"), alignment=TA_CENTER),
          "part": S("part", font=bold, fontSize=28, leading=34, color=bordo, alignment=TA_CENTER),
          "partsub": S("partsub", fontSize=12, leading=18, color=soft, alignment=TA_CENTER),
          "ch": S("ch", font=bold, fontSize=22, leading=27, color=bordo, spaceAfter=6),
          "chnum": S("chnum", font=bold, fontSize=10, leading=13, color=gold, keepWithNext=1),
          "cel": S("cel", font=ital, fontSize=11, leading=16, color=soft, spaceAfter=12),
          "h2": S("h2", font=bold, fontSize=15, leading=20, color=ink, spaceBefore=14, spaceAfter=6, keepWithNext=1),
          "h3": S("h3", font=bold, fontSize=12.5, leading=17, color=bordo, spaceBefore=10, spaceAfter=4, keepWithNext=1),
          "h4": S("h4", font=bold, fontSize=11, leading=15, color=ink, spaceBefore=8, spaceAfter=3, keepWithNext=1),
          "p": S("p", fontSize=10.6, leading=16.2, spaceAfter=6),
          "li": S("li", fontSize=10.6, leading=15.5, leftIndent=16, bulletIndent=4, spaceAfter=3),
          "talk": S("talk", fontSize=10.4, leading=15.5, leftIndent=14, spaceAfter=3, color=colors.HexColor("#3b352f")),
          "box": S("box", fontSize=10.2, leading=15, spaceAfter=3),
          "boxt": S("boxt", font=bold, fontSize=10.5, leading=14, spaceAfter=4),
          "small": S("small", font=ital, fontSize=8.8, leading=12, color=soft),
          "q": S("q", font=bold, fontSize=10.5, leading=15, spaceBefore=7, spaceAfter=2),
          "toc0": S("toc0", font=bold, fontSize=12, leading=18, color=bordo, spaceBefore=8),
          "toc1": S("toc1", fontSize=10.5, leading=15, leftIndent=14)}

    class Doc(BaseDocTemplate):
        def __init__(self, fn, **kw):
            super().__init__(fn, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=22 * mm, bottomMargin=20 * mm,
                             title=TITLE, author="Sebastian", subject=SUBTITLE, **kw)
            fr = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
            self.addPageTemplates([PageTemplate("okladka", [fr], onPage=cover_bg), PageTemplate("tresc", [fr], onPage=decor)])
            self.chapter = ""
            self._npn = 0

        def beforeDocument(self):
            self._npn = 0
            self.chapter = ""

        def afterFlowable(self, f):
            info = getattr(f, "_np_toc", None)
            if not info:
                return
            lvl, text = info
            self._npn += 1
            key = f"np{self._npn}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=lvl, closed=lvl > 0)
            if lvl <= 1 and text != "Spis treści":
                self.notify("TOCEntry", (lvl, text, self.page, key))
            if lvl == 1 or (lvl == 0 and getattr(f, "_np_set_header", False)):
                self.chapter = text

    def cover_bg(canv, doc):
        canv.saveState()
        canv.setFillColor(bordo)
        canv.rect(0, 0, A4[0], A4[1], stroke=0, fill=1)
        canv.setFillColor(gold)
        canv.rect(0, A4[1] * 0.38, A4[0], 3, stroke=0, fill=1)
        canv.setFont(reg, 9)
        canv.setFillColor(colors.HexColor("#f4ecdb"))
        canv.drawCentredString(A4[0] / 2, 16 * mm, "POUFNE — materiał prywatny do nauki. Nie udostępniać.")
        canv.restoreState()

    def decor(canv, doc):
        canv.saveState()
        canv.setStrokeColor(gold)
        canv.setLineWidth(0.6)
        canv.line(20 * mm, A4[1] - 14 * mm, A4[0] - 20 * mm, A4[1] - 14 * mm)
        canv.setFont(reg, 8)
        canv.setFillColor(soft)
        canv.drawString(20 * mm, A4[1] - 12 * mm, TITLE)
        canv.drawRightString(A4[0] - 20 * mm, A4[1] - 12 * mm, (doc.chapter or "")[:80])
        canv.drawString(20 * mm, 10 * mm, "Poufne — materiał prywatny Agi")
        canv.drawRightString(A4[0] - 20 * mm, 10 * mm, str(doc.page))
        canv.restoreState()

    def P(text, style, toc=None, header=False):
        para = Paragraph(text, st[style])
        if toc is not None:
            para._np_toc = toc
            para._np_set_header = header
        return para

    def ramka(kind, lines):
        name, bg, edge = RAMKI.get(kind, (kind.capitalize(), "#f4ecdb", "#b8934a"))
        cell = [Paragraph(name, st["boxt"])] + [Paragraph(inline_pdf(x), st["box"]) for x in lines]
        t = Table([[cell]], colWidths=[170 * mm - 2])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
                               ("LINEBEFORE", (0, 0), (0, -1), 3, colors.HexColor(edge)),
                               ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                               ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        return [Spacer(1, 4), t, Spacer(1, 6)]

    def md_flow(md, sections=False):
        out = []
        for b in blocks(md):
            if b[0] == "h":
                style = {2: "h2", 3: "h3"}.get(b[1], "h4")
                out.append(P(inline_pdf(b[2]), style, toc=(2, tidy(b[2])) if sections and b[1] == 2 else None))
            elif b[0] == "p":
                out.append(P(inline_pdf(b[1]), "p"))
            elif b[0] in ("ol", "ul"):
                for k, x in enumerate(b[1], 1):
                    out.append(Paragraph(inline_pdf(x), st["li"], bulletText=f"{k}." if b[0] == "ol" else "•"))
                out.append(Spacer(1, 3))
            elif b[0] == "ramka":
                out += ramka(b[1], b[2])
            elif b[0] == "rozmowa":
                out.append(P(f"<b>{H.escape(b[1])}:</b> {inline_pdf(b[2])}", "talk"))
        return out

    toc = TableOfContents()
    toc.levelStyles = [st["toc0"], st["toc1"]]
    toc.dotsMinLevel = 0
    story = [Spacer(1, 70 * mm), Paragraph(TITLE, st["cover"]), Spacer(1, 10 * mm), Paragraph(SUBTITLE, st["coversub"]),
             Spacer(1, 6 * mm), Paragraph(f"Złożył Sebastian z Twoich szkoleń i materiałów · {book['data']}", st["coversub"]),
             NextPageTemplate("tresc"), PageBreak(),
             P("Spis treści", "ch", toc=(0, "Spis treści"), header=True), toc, PageBreak()]
    if book["wstep"]:
        story += [P("Wstęp", "ch", toc=(0, "Wstęp"), header=True)] + md_flow(book["wstep"]) + [PageBreak()]
    part, answers = None, []
    for ch in book["rozdzialy"]:
        if ch["czesc"] != part:
            part = ch["czesc"]
            story += [Spacer(1, 80 * mm), P(H.escape(part), "part", toc=(0, part), header=True), Spacer(1, 6 * mm),
                      Paragraph(" · ".join(H.escape(c["tytul"]) for c in book["rozdzialy"] if c["czesc"] == part), st["partsub"]),
                      PageBreak()]
        story += [P(f"ROZDZIAŁ {ch['nr']}", "chnum"), P(H.escape(ch["tytul"]), "ch", toc=(1, f"{ch['nr']}. {ch['tytul']}"))]
        if ch["cel"]:
            story.append(P(f"Po tym rozdziale: {H.escape(ch['cel'])}", "cel"))
        story += md_flow(ch["tresc"], sections=True)
        if ch["quiz"]:
            story.append(P("Sprawdź się", "h2"))
            for n, q in enumerate(ch["quiz"], 1):
                blk = [P(f"{ch['nr']}.{n}. {inline_pdf(q.get('pytanie', ''))}", "q")]
                blk += [Paragraph(inline_pdf(o), st["li"], bulletText=f"{'ABCD'[k] if k < 4 else k + 1})")
                        for k, o in enumerate(q.get("odpowiedzi") or [])]
                story.append(KeepTogether(blk))
                with contextlib.suppress(Exception):
                    answers.append((ch["nr"], n, "ABCD"[int(q.get("dobra", 0))], q.get("wyjasnienie", "")))
        if ch["scenki"]:
            story.append(P("Scenki do przećwiczenia", "h2"))
            for s in ch["scenki"]:
                blk = [P(f"{inline_pdf(s.get('tytul') or 'Scenka')} — dzwoni: {inline_pdf(s.get('klient', ''))}", "q"),
                       P(inline_pdf(s.get("sytuacja", "")), "p"), P(f"Klient: „{inline_pdf(s.get('pierwsze_zdanie', ''))}”", "talk"),
                       P("Jak to dobrze poprowadzić:", "p")]
                blk += [Paragraph(inline_pdf(k), st["li"], bulletText="•") for k in s.get("dobre_kroki") or []]
                story.append(KeepTogether(blk))
        if ch["zrodla"]:
            story += [Spacer(1, 6), P("Na podstawie: " + H.escape("; ".join(ch["zrodla"])), "small")]
        story.append(PageBreak())
    if answers:
        story.append(P("Odpowiedzi do ćwiczeń", "ch", toc=(0, "Odpowiedzi do ćwiczeń"), header=True))
        for nr, n, letter, why in answers:
            story.append(P(f"<b>{nr}.{n}: {letter}</b> — {inline_pdf(why)}", "p"))
        story.append(PageBreak())
    if book["pojecia"]:
        story.append(P("Słowniczek", "ch", toc=(0, "Słowniczek"), header=True))
        for t in book["pojecia"]:
            story.append(P(f"<b>{inline_pdf(t['termin'])}</b> — {inline_pdf(t['wyjasnienie'])}", "p"))
    doc = Doc(str(dest))
    doc.multiBuild(story)
    return dest


# ================================================================ EPUB 3 (czytnik i synteza mowy)

CSS = """
body { font-family: serif; line-height: 1.55; margin: 0 4%; }
h1 { color: #7b1e2e; font-size: 1.6em; margin: 1.2em 0 0.3em; page-break-before: always; }
h2 { color: #23201c; font-size: 1.25em; margin: 1.2em 0 0.4em; }
h3 { color: #7b1e2e; font-size: 1.08em; margin: 1em 0 0.3em; }
p { margin: 0 0 0.7em; text-align: left; }
.rozdzial-nr { font-variant: small-caps; color: #b8934a; letter-spacing: 0.08em; margin: 0; }
.cel { font-style: italic; color: #555; }
.ramka { border-left: 4px solid #b8934a; background: #f7f2e7; padding: 0.5em 0.9em; margin: 1em 0; }
.ramka.uwaga { border-color: #7b1e2e; background: #f7ecee; }
.ramka.w-praktyce { border-color: #2e7d4f; background: #eaf3ee; }
.ramka-tytul { margin-bottom: 0.3em; }
.rozmowa { margin-left: 1em; }
.zrodla { font-size: 0.85em; color: #666; }
.okladka { text-align: center; margin-top: 30%; }
dt { font-weight: bold; margin-top: 0.6em; } dd { margin: 0 0 0.4em 1em; }
"""


def _x(title, body, epub_type="", role=""):
    sect_open = f'<section epub:type="{epub_type}"' + (f' role="{role}"' if role else "") + ">" if epub_type else "<section>"
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="pl" lang="pl">\n'
            f'<head><meta charset="UTF-8"/><title>{H.escape(title)}</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n'
            f'<body>{sect_open}\n{body}\n</section></body></html>\n')


def cover_png(path):
    from PIL import Image, ImageDraw, ImageFont
    w, h = 1600, 2560
    im = Image.new("RGB", (w, h), "#7b1e2e")
    d = ImageDraw.Draw(im)
    fdir = Path(__file__).resolve().parent / "fonty"
    try:
        fb, fr = ImageFont.truetype(str(fdir / "Montserrat-Bold.ttf"), 120), ImageFont.truetype(str(fdir / "Montserrat-Regular.ttf"), 52)
    except Exception:
        fb = fr = ImageFont.load_default()
    d.rectangle([0, int(h * 0.62), w, int(h * 0.62) + 10], fill="#b8934a")
    y = 760
    for line in ("Podręcznik", "nowej pracy"):
        tw = d.textlength(line, font=fb)
        d.text(((w - tw) / 2, y), line, font=fb, fill="white")
        y += 160
    for line in ("Inspektor w contact center", "dla klientów firmowych", "Bank Pekao S.A."):
        tw = d.textlength(line, font=fr)
        d.text(((w - tw) / 2, y + 60), line, font=fr, fill="#f4ecdb")
        y += 80
    im.save(path, "PNG")


def render_epub(ctx, book, dest):
    """EPUB 3 z nawigacją (nav + toc.ncx dla starszych czytników), xml:lang=pl, metadane dostępności, bez emoji."""
    files, spine, nav = {}, [], []
    files["style.css"] = CSS
    files["okladka.xhtml"] = _x(TITLE, f'<div class="okladka"><h1 style="page-break-before:auto">{H.escape(TITLE)}</h1>'
                                       f'<p>{H.escape(SUBTITLE)}</p><p>Złożył Sebastian · {book["data"]}</p>'
                                       '<p>Poufne — materiał prywatny do nauki.</p></div>', "cover", "")
    spine.append("okladka.xhtml")
    if book["wstep"]:
        files["wstep.xhtml"] = _x("Wstęp", "<h1>Wstęp</h1>\n" + blocks_html(book["wstep"]), "introduction", "doc-introduction")
        spine.append("wstep.xhtml")
        nav.append(("Wstęp", "wstep.xhtml", []))
    part, pn, answers = None, 0, []
    for ch in book["rozdzialy"]:
        if ch["czesc"] != part:
            part, pn = ch["czesc"], pn + 1
            fn = f"czesc-{pn:02d}.xhtml"
            lst = "".join(f"<li>{H.escape(c['tytul'])}</li>" for c in book["rozdzialy"] if c["czesc"] == part)
            files[fn] = _x(part, f"<h1>Część {pn}. {H.escape(part)}</h1><p>W tej części:</p><ul>{lst}</ul>", "part", "doc-part")
            spine.append(fn)
            nav.append((f"Część {pn}. {part}", fn, []))
        fn = f"rozdzial-{ch['nr']:02d}.xhtml"
        body = [f'<p class="rozdzial-nr">Rozdział {ch["nr"]}</p>', f"<h1>{H.escape(ch['tytul'])}</h1>"]
        if ch["cel"]:
            body.append(f'<p class="cel">Po tym rozdziale: {H.escape(ch["cel"])}</p>')
        body.append(blocks_html(ch["tresc"]))
        if ch["quiz"]:
            body.append("<h2>Sprawdź się</h2><ol>")
            for n, q in enumerate(ch["quiz"], 1):
                opts = "".join(f"<li>{'ABCD'[k] if k < 4 else k + 1}) {inline_html(o)}</li>" for k, o in enumerate(q.get("odpowiedzi") or []))
                body.append(f"<li><p>{inline_html(q.get('pytanie', ''))}</p><ul>{opts}</ul></li>")
                with contextlib.suppress(Exception):
                    answers.append((ch["nr"], n, "ABCD"[int(q.get("dobra", 0))], q.get("wyjasnienie", "")))
            body.append(f'</ol><p><a href="odpowiedzi.xhtml#r{ch["nr"]}">Odpowiedzi do tego rozdziału</a></p>')
        if ch["scenki"]:
            body.append("<h2>Scenki do przećwiczenia</h2>")
            for s in ch["scenki"]:
                kroki = "".join(f"<li>{inline_html(k)}</li>" for k in s.get("dobre_kroki") or [])
                body.append(f"<h3>{inline_html(s.get('tytul') or 'Scenka')}</h3><p>Dzwoni: {inline_html(s.get('klient', ''))}. "
                            f"{inline_html(s.get('sytuacja', ''))}</p><p class=\"rozmowa\"><strong>Klient:</strong> "
                            f"{inline_html(s.get('pierwsze_zdanie', ''))}</p><p>Jak to dobrze poprowadzić:</p><ul>{kroki}</ul>")
        if ch["zrodla"]:
            body.append(f'<p class="zrodla">Na podstawie: {H.escape("; ".join(ch["zrodla"]))}</p>')
        files[fn] = _x(ch["tytul"], "\n".join(body), "chapter", "doc-chapter")
        spine.append(fn)
        nav[-1][2].append((f"{ch['nr']}. {ch['tytul']}", fn))
    if answers:
        rows, cur = [], None
        for nr, n, letter, why in answers:
            if nr != cur:
                if cur is not None:
                    rows.append("</ul>")
                rows.append(f'<h2 id="r{nr}">Rozdział {nr}</h2><ul>')
                cur = nr
            rows.append(f"<li><strong>{nr}.{n}: {letter}</strong> — {inline_html(why)}</li>")
        rows.append("</ul>")
        files["odpowiedzi.xhtml"] = _x("Odpowiedzi", "<h1>Odpowiedzi do ćwiczeń</h1>\n" + "\n".join(rows), "appendix", "doc-appendix")
        spine.append("odpowiedzi.xhtml")
        nav.append(("Odpowiedzi do ćwiczeń", "odpowiedzi.xhtml", []))
    if book["pojecia"]:
        dl = "".join(f"<dt><dfn>{inline_html(t['termin'])}</dfn></dt><dd>{inline_html(t['wyjasnienie'])}</dd>" for t in book["pojecia"])
        files["slowniczek.xhtml"] = _x("Słowniczek", f"<h1>Słowniczek</h1>\n<dl>{dl}</dl>", "glossary", "doc-glossary")
        spine.append("slowniczek.xhtml")
        nav.append(("Słowniczek", "slowniczek.xhtml", []))

    def li(t, href, kids):
        sub = ("<ol>" + "".join(f'<li><a href="{h}">{H.escape(tt)}</a></li>' for tt, h in kids) + "</ol>") if kids else ""
        return f'<li><a href="{href}">{H.escape(t)}</a>{sub}</li>'
    files["nav.xhtml"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" '
                          'xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="pl" lang="pl"><head><meta charset="UTF-8"/>'
                          '<title>Spis treści</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>'
                          '<nav epub:type="toc" id="toc" role="doc-toc"><h1>Spis treści</h1><ol>'
                          + "".join(li(*n) for n in nav) + "</ol></nav>"
                          '<nav epub:type="landmarks" hidden=""><ol><li><a epub:type="cover" href="okladka.xhtml">Okładka</a></li>'
                          f'<li><a epub:type="bodymatter" href="{spine[1] if len(spine) > 1 else spine[0]}">Początek</a></li></ol></nav>'
                          "</body></html>\n")
    points, k = [], 0
    for t, href, kids in nav:
        k += 1
        inner = ""
        for tt, hh in kids:
            k += 1
            inner += f'<navPoint id="n{k}" playOrder="{k}"><navLabel><text>{H.escape(tt)}</text></navLabel><content src="{hh}"/></navPoint>'
        points.append(f'<navPoint id="n{k - len(kids)}" playOrder="{k - len(kids)}"><navLabel><text>{H.escape(t)}</text></navLabel>'
                      f'<content src="{href}"/>{inner}</navPoint>')
    files["toc.ncx"] = ('<?xml version="1.0" encoding="UTF-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1" '
                        f'xml:lang="pl"><head><meta name="dtb:uid" content="urn:uuid:{book["id"]}"/></head><docTitle><text>'
                        f'{H.escape(TITLE)}</text></docTitle><navMap>{"".join(points)}</navMap></ncx>\n')
    modified = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
                '<item id="css" href="style.css" media-type="text/css"/>',
                '<item id="cover-image" href="okladka.png" media-type="image/png" properties="cover-image"/>']
    for i, fn in enumerate(spine):
        manifest.append(f'<item id="x{i}" href="{fn}" media-type="application/xhtml+xml"/>')
    opf = ('<?xml version="1.0" encoding="UTF-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
           'unique-identifier="bookid" xml:lang="pl"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
           f'<dc:identifier id="bookid">urn:uuid:{book["id"]}</dc:identifier><dc:title>{H.escape(TITLE)}</dc:title>'
           f'<dc:language>pl</dc:language><dc:creator>Sebastian</dc:creator><dc:description>{H.escape(SUBTITLE)}</dc:description>'
           f'<meta property="dcterms:modified">{modified}</meta>'
           '<meta property="schema:accessMode">textual</meta><meta property="schema:accessModeSufficient">textual</meta>'
           '<meta property="schema:accessibilityFeature">structuralNavigation</meta>'
           '<meta property="schema:accessibilityFeature">tableOfContents</meta>'
           '<meta property="schema:accessibilityFeature">readingOrder</meta>'
           '<meta property="schema:accessibilityHazard">none</meta>'
           '<meta property="schema:accessibilitySummary">Tekst z nagłówkami, spisem treści i polskim językiem dokumentu — '
           'przystosowany do czytania i syntezy mowy.</meta><meta name="cover" content="cover-image"/></metadata>'
           f'<manifest>{"".join(manifest)}</manifest><spine toc="ncx">'
           + "".join(f'<itemref idref="x{i}"/>' for i in range(len(spine))) + "</spine></package>\n")
    files["content.opf"] = opf
    tmpcover = Path(str(dest) + ".okladka.png")
    cover_png(tmpcover)
    with zipfile.ZipFile(dest, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<container version="1.0" '
                   'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" '
                   'media-type="application/oebps-package+xml"/></rootfiles></container>\n', compress_type=zipfile.ZIP_DEFLATED)
        for name, data in files.items():
            z.writestr(f"OEBPS/{name}", data, compress_type=zipfile.ZIP_DEFLATED)
        z.write(tmpcover, "OEBPS/okladka.png", compress_type=zipfile.ZIP_DEFLATED)
    tmpcover.unlink(missing_ok=True)
    return dest
