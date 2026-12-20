"""Porządki w wiedzy (2.50.0) — dwie rzeczy, obie lokalnie:

1. ODSIEW — z transkrypcji i materiałów wycinam to, co nie jest wiedzą: powitania, rozgrzewkę i pogaduszki przed właściwym
   szkoleniem, żarty, sprawy organizacyjne („czy mnie słychać”, przerwa), dygresje; w PDF-ach okładki, puste strony,
   „dziękuję za uwagę”. Nic nie jest kasowane: wycięte kawałki zostają w bazie z powodem i są na liście „Wycięte”
   (z odsłuchem i przyciskiem „Przywróć”). Do wiki, podręcznika, fiszek i ćwiczeń trafia tylko to, co zostało.
2. WĄTPLIWOŚCI — miejsca, gdzie Whisper był niepewny albo model widzi przekręcone słowo, urwane zdanie, podejrzaną liczbę.
   Dostają numer; w tekście dla modelu linia ma znacznik „[?N]”, który model przenosi do hasła wiki i rozdziału książki →
   w wiki i PDF to link „do sprawdzenia”. Aga klika, odsłuchuje fragment (albo widzi stronę PDF), pisze lub dyktuje, co tam
   powinno być — Sebastian poprawia linię, zapamiętuje termin na przyszłość i po chwili opracowuje wiedzę z tego pliku od nowa.
"""
import contextlib, datetime as dt, json, re, subprocess, tempfile
from pathlib import Path

from . import nowa_praca as NP

ODSIEW_PROMPT = """To fragment {co} ze szkolenia Agi ({stanowisko}). Każda linia: numer, potem [czas albo strona] i tekst.

ZADANIE 1 — ZBĘDNE. Wskaż linie, które NIE niosą żadnej wiedzy do pracy:
powitania i pożegnania, rozgrzewka i luźne, radosne pogaduszki przed właściwym szkoleniem albo po nim, żarty, sprawy
organizacyjne (czy mnie słychać, udostępnianie ekranu, przerwa, kawa, lista obecności, kiedy kolejne spotkanie), prywatne
dygresje, same „yyy / dobra / okej / no więc”. W materiałach: okładka, pusta strona, sama agenda bez treści, „dziękuję za uwagę”,
dane kontaktowe autora.
NIGDY nie wycinaj linii, w której jest choć jedna informacja przydatna w pracy: zasada, procedura, nazwa systemu lub produktu,
liczba, termin, przykład z klientem, pytanie uczestnika z odpowiedzią, ostrzeżenie, dobra rada trenera. Gdy masz wątpliwość — ZOSTAW.

ZADANIE 2 — NIEJASNE. Wśród linii Z WIEDZĄ wskaż miejsca, które wyglądają na źle rozpoznane albo niezrozumiałe: przekręcone
lub nieznane słowa i nazwy, urwane zdania, sprzeczności, liczby / kwoty / terminy, które brzmią podejrzanie. Podaj dokładny
podejrzany fragment (kilka słów z linii) i krótko, czemu jest wątpliwy. Nie zgłaszaj drobnej interpunkcji.

Zwróć JSON: {{"zbedne": [{{"od": <nr>, "do": <nr>, "powod": "krótko, np. powitanie i pogaduszki przed szkoleniem"}}],
"niejasne": [{{"nr": <nr>, "fragment": "...", "dlaczego": "..."}}]}}

LINIE:
{linie}
"""

POPRAW_PROMPT = """W {co} ze szkolenia Agi ({stanowisko}) jest niejasne miejsce. Aga je sprawdziła i wyjaśniła.

KONTEKST PRZED: {przed}
LINIA DO POPRAWY: „{tekst}”
PODEJRZANY FRAGMENT: „{fragment}” (powód: {powod})
KONTEKST PO: {po}
WYJAŚNIENIE AGI: „{odp}”

Aga mogła podać poprawne słowo, całe poprawne zdanie albo opisać własnymi słowami, co tam jest. Popraw TYLKO tę linię tak,
żeby mówiła to, co według Agi zostało powiedziane / napisane. Nie dodawaj niczego od siebie. Jeśli Aga podała nazwę własną,
skrót lub termin, który warto znać przy kolejnych nagraniach — wpisz go w „termin” (inaczej pusty).
Zwróć JSON: {{"tekst": "poprawiona linia", "termin": ""}}
"""


def now(ctx):
    return NP.now(ctx)


def _co(kind):
    return "nagrania" if kind == "nagranie" else "materiału"


def batches(rows, words=2200, lines=90):
    out, cur, n = [], [], 0
    for r in rows:
        cur.append(r)
        n += len(str(r["tekst"]).split())
        if n >= words or len(cur) >= lines:
            out.append(cur)
            cur, n = [], 0
    if cur:
        out.append(cur)
    return out


def odsiew(ctx, fid, kind, on_progress=None):
    """Oznacza zbędne kawałki i zapisuje niejasne miejsca. Zwraca krótką notkę do „jakości” pliku."""
    st = ctx.settings()
    with contextlib.closing(NP.db(ctx)) as c:
        rows = [dict(r) for r in c.execute("SELECT nr, od, tekst, pewnosc FROM segmenty WHERE plik=? ORDER BY nr", (fid,))]
    if not rows:
        return ""
    cut, doubts = {}, {}
    parts = batches(rows)
    for i, part in enumerate(parts):
        lines = "\n".join(f"{r['nr']}: [{NP.mmss(r['od'], kind)}] {r['tekst']}" for r in part)
        nrs = {r["nr"] for r in part}
        res = {}
        with contextlib.suppress(Exception):
            res = NP.llm(ctx, ODSIEW_PROMPT.format(co=_co(kind), stanowisko=NP.STANOWISKO, linie=lines), as_json=True,
                         max_tokens=2500, temperature=0.1)
        for z in res.get("zbedne") or []:
            with contextlib.suppress(Exception):
                a, b = int(z.get("od")), int(z.get("do", z.get("od")))
                for n in range(min(a, b), max(a, b) + 1):
                    if n in nrs:
                        cut[n] = str(z.get("powod") or "bez wiedzy do pracy").strip()[:160]
        for d in res.get("niejasne") or []:
            with contextlib.suppress(Exception):
                n = int(d.get("nr"))
                if n in nrs and n not in doubts:
                    doubts[n] = (str(d.get("fragment") or "").strip()[:200], str(d.get("dlaczego") or "niejasne").strip()[:200])
        if on_progress:
            on_progress((i + 1) / len(parts))
    total_words = sum(len(str(r["tekst"]).split()) for r in rows) or 1
    cut_words = sum(len(str(r["tekst"]).split()) for r in rows if r["nr"] in cut)
    note = ""
    if cut_words / total_words > float(st.get("praca_odsiew_max", 0.6) or 0.6):
        note = f"odsiew wstrzymany — model chciał wyciąć {round(100 * cut_words / total_words)}% (zostawiam wszystko)"
        cut = {}
        cut_words = 0
    # niska pewność Whispera — też do sprawdzenia (gdy to nie jest wycięte gadanie)
    if kind == "nagranie":
        limit = float(st.get("praca_pewnosc_prog", -1.0) or -1.0)
        for r in rows:
            p = float(r.get("pewnosc") or 0)
            if p and p < limit and r["nr"] not in doubts and len(str(r["tekst"]).split()) >= 3:
                doubts[r["nr"]] = ("", f"Whisper słabo słyszał to miejsce (pewność {p:.2f})")
    by_nr = {r["nr"]: r for r in rows}
    ranked = sorted((n for n in doubts if n not in cut), key=lambda n: (bool(doubts[n][0]) is False, float(by_nr[n].get("pewnosc") or 0)))
    ranked = sorted(ranked[:int(st.get("praca_watpliwosci_max", 40) or 40)])
    with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
        c.execute("UPDATE segmenty SET zbedne=0, zbedne_powod='' WHERE plik=?", (fid,))
        for n, why in cut.items():
            c.execute("UPDATE segmenty SET zbedne=1, zbedne_powod=? WHERE plik=? AND nr=?", (why, fid, n))
        c.execute("DELETE FROM watpliwosci WHERE plik=? AND status='otwarta'", (fid,))
        for n in ranked:
            frag, why = doubts[n]
            c.execute("INSERT INTO watpliwosci(plik, nr, od, fragment, powod, kiedy) VALUES(?,?,?,?,?,?)",
                      (fid, n, by_nr[n]["od"], frag, why, now(ctx)))
        c.commit()
    parts_note = [f"wycięte zbędne gadanie: {len(cut)} kawałków ({round(100 * cut_words / total_words)}% słów)" if cut else "",
                  f"do sprawdzenia: {len(ranked)} miejsc" if ranked else "", note]
    return " · ".join(x for x in parts_note if x)


def knowledge_segments(ctx, fid, markers=False):
    """Kawałki z wiedzą (bez wyciętych). markers=True: linie z otwartą wątpliwością dostają znacznik [?N]."""
    with contextlib.closing(NP.db(ctx)) as c:
        open_ = {}
        if markers:
            open_ = {r["nr"]: r["id"] for r in c.execute("SELECT id, nr FROM watpliwosci WHERE plik=? AND status='otwarta'", (fid,))}
        out = []
        for r in c.execute("SELECT * FROM segmenty WHERE plik=? AND zbedne=0 ORDER BY nr", (fid,)):
            t = r["tekst"]
            if r["nr"] in open_:
                t = f"{t} [?{open_[r['nr']]}]"
            out.append({"od": r["od"], "do": r["do_"], "tekst": t, "nr": r["nr"]})
        return out


def open_ids(ctx):
    with contextlib.closing(NP.db(ctx)) as c:
        return {r["id"] for r in c.execute("SELECT id FROM watpliwosci WHERE status='otwarta'")}


def live_markers(ctx, text):
    """Zostawia znaczniki tylko dla OTWARTYCH wątpliwości (wyjaśnione i pominięte znikają z wiki i książki)."""
    ids = open_ids(ctx)
    return NP.MARKER.sub(lambda m: m.group(0) if int(m.group(1)) in ids else "", str(text or ""))


def count_open(ctx):
    with contextlib.closing(NP.db(ctx)) as c:
        return c.execute("SELECT COUNT(*) FROM watpliwosci WHERE status='otwarta'").fetchone()[0]


def get(ctx, wid):
    with contextlib.closing(NP.db(ctx)) as c:
        w = c.execute("SELECT w.*, p.nazwa, p.rodzaj, p.sciezka FROM watpliwosci w JOIN pliki p ON p.id=w.plik WHERE w.id=?",
                      (wid,)).fetchone()
        if not w:
            return None
        w = dict(w)
        seg = c.execute("SELECT * FROM segmenty WHERE plik=? AND nr=?", (w["plik"], w["nr"])).fetchone()
        w["segment"] = dict(seg) if seg else {"tekst": "", "od": w["od"], "do_": w["od"], "mowca": "", "surowy": ""}
        w["przed"] = [dict(r) for r in c.execute("SELECT * FROM segmenty WHERE plik=? AND nr<? AND nr>=? ORDER BY nr",
                                                 (w["plik"], w["nr"], w["nr"] - 3))]
        w["po"] = [dict(r) for r in c.execute("SELECT * FROM segmenty WHERE plik=? AND nr>? AND nr<=? ORDER BY nr",
                                              (w["plik"], w["nr"], w["nr"] + 3))]
        w["hasla"] = [dict(r) for r in c.execute("SELECT slug, tytul FROM artykuly WHERE tresc LIKE ?", (f"%[?{wid}]%",))]
        return w


def resolve(ctx, wid, answer, action="popraw"):
    """action: popraw (Aga wyjaśniła) · dobrze (tak jak jest) · pomin (nieważne). Zwraca nowy tekst linii."""
    w = get(ctx, wid)
    if not w:
        raise KeyError(wid)
    seg = w["segment"]
    answer = " ".join(str(answer or "").split())
    new_text, term = seg["tekst"], ""
    if action == "popraw":
        if not answer:
            raise ValueError("Napisz albo podyktuj, co tam powinno być.")
        res = {}
        with contextlib.suppress(Exception):
            res = NP.llm(ctx, POPRAW_PROMPT.format(
                co=_co(w["rodzaj"]), stanowisko=NP.STANOWISKO, tekst=seg["tekst"], fragment=w["fragment"] or "(cała linia)",
                powod=w["powod"], odp=answer, przed=" ".join(r["tekst"] for r in w["przed"])[-800:] or "—",
                po=" ".join(r["tekst"] for r in w["po"])[:800] or "—"), as_json=True, max_tokens=800, temperature=0.1)
        cand = " ".join(str(res.get("tekst") or "").split())
        term = " ".join(str(res.get("termin") or "").split())[:80]
        if cand:
            new_text = cand
        elif w["fragment"] and w["fragment"] in seg["tekst"]:
            new_text = seg["tekst"].replace(w["fragment"], answer, 1)
        else:
            new_text = answer
    status = "pominieta" if action == "pomin" else "wyjasniona"
    with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
        c.execute("UPDATE watpliwosci SET status=?, odpowiedz=?, poprawka=?, kiedy=? WHERE id=?", (status, answer, new_text, now(ctx), wid))
        if new_text != seg["tekst"] and seg.get("nr") is not None:
            c.execute("UPDATE segmenty SET tekst=?, poprawiony=1, surowy=CASE WHEN surowy='' THEN ? ELSE surowy END WHERE plik=? AND nr=?",
                      (new_text, seg["tekst"], w["plik"], seg["nr"]))
            c.execute("DELETE FROM fts_seg WHERE plik=? AND od=?", (w["plik"], seg["od"]))
            c.execute("INSERT INTO fts_seg(plik, od, tekst) VALUES(?,?,?)", (w["plik"], seg["od"], new_text))
            c.execute("UPDATE pliki SET odswiez=? WHERE id=?", (now(ctx), w["plik"]))
        if term:
            c.execute("INSERT OR IGNORE INTO slownik(termin, dodano) VALUES(?,?)", (term, now(ctx)))
        c.commit()
    with contextlib.suppress(Exception):
        from . import ksiega
        ksiega.mark_dirty(ctx)                           # znacznik znika z książki od razu przy następnym składaniu
    return new_text


def next_open(ctx, after=0):
    with contextlib.closing(NP.db(ctx)) as c:
        r = c.execute("SELECT id FROM watpliwosci WHERE status='otwarta' AND id>? ORDER BY id LIMIT 1", (after,)).fetchone() or \
            c.execute("SELECT id FROM watpliwosci WHERE status='otwarta' ORDER BY id LIMIT 1").fetchone()
        return r["id"] if r else None


def apply_due(ctx, force=False):
    """Pliki z poprawkami (wyjaśnione miejsca, przywrócone fragmenty) — po kwadransie spokoju opracowuję je od nowa.
    Czekam, żeby Aga mogła wyjaśnić kilka miejsc z rzędu, a wiedza przebudowała się raz."""
    delay = float(ctx.settings().get("praca_poprawki_zwloka_min", 15) or 15)
    limit = (dt.datetime.fromisoformat(now(ctx)[:19]) - dt.timedelta(minutes=0 if force else delay)).isoformat(timespec="seconds")
    with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
        rows = c.execute("SELECT id FROM pliki WHERE odswiez<>'' AND substr(odswiez,1,19)<=? AND status IN ('gotowe','blad')",
                         (limit,)).fetchall()
        for r in rows:
            c.execute("UPDATE pliki SET odswiez='', status='czeka', postep=0, info='poprawki z wątpliwych miejsc — opracowuję ponownie' "
                      "WHERE id=?", (r["id"],))
        c.commit()
    return len(rows)


def pending_files(ctx):
    with contextlib.closing(NP.db(ctx)) as c:
        return c.execute("SELECT COUNT(*) FROM pliki WHERE odswiez<>''").fetchone()[0]


# ---------------------------------------------------------------- wycięte

def cut_ranges(ctx, fid=None):
    """Wycięte kawałki zgrupowane w ciągłe odcinki: [{plik, nazwa, rodzaj, od_nr, do_nr, od, do, powod, tekst}]."""
    q = ("SELECT s.*, p.nazwa, p.rodzaj FROM segmenty s JOIN pliki p ON p.id=s.plik WHERE s.zbedne=1"
         + (" AND s.plik=?" if fid else "") + " ORDER BY p.kolejnosc, s.nr")
    with contextlib.closing(NP.db(ctx)) as c:
        rows = c.execute(q, (fid,) if fid else ()).fetchall()
    out = []
    for r in rows:
        last = out[-1] if out else None
        if last and last["plik"] == r["plik"] and last["do_nr"] == r["nr"] - 1 and last["powod"] == r["zbedne_powod"]:
            last["do_nr"], last["do"] = r["nr"], r["do_"]
            last["tekst"].append(r["tekst"])
        else:
            out.append({"plik": r["plik"], "nazwa": r["nazwa"], "rodzaj": r["rodzaj"], "od_nr": r["nr"], "do_nr": r["nr"],
                        "od": r["od"], "do": r["do_"], "powod": r["zbedne_powod"], "tekst": [r["tekst"]]})
    return out


def restore(ctx, fid, a, b):
    """„To jednak wiedza” — przywracam odcinek; plik opracuję od nowa po chwili (jak przy poprawkach)."""
    with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
        n = c.execute("UPDATE segmenty SET zbedne=0, zbedne_powod='' WHERE plik=? AND nr BETWEEN ? AND ?", (fid, a, b)).rowcount
        if n:
            c.execute("UPDATE pliki SET odswiez=? WHERE id=?", (now(ctx), fid))
        c.commit()
    return n


def cut(ctx, fid, a, b, why="wycięte ręcznie"):
    with NP.LOCK, contextlib.closing(NP.db(ctx)) as c:
        n = c.execute("UPDATE segmenty SET zbedne=1, zbedne_powod=? WHERE plik=? AND nr BETWEEN ? AND ?", (why, fid, a, b)).rowcount
        if n:
            c.execute("UPDATE pliki SET odswiez=? WHERE id=?", (now(ctx), fid))
        c.commit()
    return n


# ---------------------------------------------------------------- dyktowanie (lokalny Whisper, nic nie idzie do chmury)

def dictate(ctx, save):
    """Krótkie nagranie z przeglądarki/telefonu → tekst. ffmpeg + szybki Whisper na Macu."""
    ffmpeg = NP.find_bin("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Brak ffmpeg na Macu (brew install ffmpeg).")
    with tempfile.TemporaryDirectory(dir=NP.folder(ctx)) as tmp:
        src, wav = Path(tmp) / "dyktando.bin", Path(tmp) / "dyktando.wav"
        save(str(src))
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", str(wav)],
                       check=True, timeout=300)
        model = str(ctx.settings().get("praca_whisper_podglad") or NP.WHISPER_PODGLAD)
        terms = NP.own_terms(ctx, 25)
        segs = NP.run_whisper(wav, model, NP.duration(wav) or 1, extra_terms=(" " + ", ".join(terms) + ".") if terms else "")
    return " ".join(s["tekst"] for s in segs).strip()
