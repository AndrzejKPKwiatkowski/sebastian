"""Nowa praca (2.48.0) — wdrożenie Agi w Banku Pekao S.A.: nagrania szkoleń → transkrypcja → wiki, podręcznik, testy, scenki, fiszki, czat.

POUFNOŚĆ: wszystko zostaje na tym Macu.
- transkrypcja: mlx-whisper (lokalnie, w osobnym procesie),
- opracowanie, czat, testy: lokalny model Ollama pod 127.0.0.1 — modele „chmurowe” Ollamy (nazwa z „cloud”) są blokowane,
- żadnego Gemini, żadnych zewnętrznych adresów, nic do WhatsAppa ani do pamięci Sebastiana,
- pliki: data/dodatki/rekrutacja/nowa_praca/ (poza repozytorium), panel tylko w prywatnej sieci Tailscale za hasłem Agi.
"""
import contextlib, datetime as dt, difflib, html as H, json, re, shutil, sqlite3, subprocess, sys, threading, time, unicodedata
from pathlib import Path

BANK = "Bank Pekao S.A."                                         # 2.48.1: Pekao (z żubrem), NIE PKO BP
STANOWISKO = ("inspektor w contact center dla klientów firmowych w Banku Pekao S.A. (infolinia dla firm: dzwonią głównie "
              "właściciele jednoosobowych działalności i spółek, gdy mają problem techniczny albo czegoś nie rozumieją)")
AUDIO = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".aac", ".flac", ".wma", ".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".3gp"}
DOCS = {".pdf", ".docx", ".pptx", ".txt", ".md", ".srt", ".vtt"}
OLLAMA = "http://127.0.0.1:11434/api/chat"
WHISPER_DOMYSLNY = "mlx-community/whisper-large-v3-mlx"          # najcięższy, najdokładniejszy (przebieg dokładny)
WHISPER_PODGLAD = "mlx-community/whisper-large-v3-turbo"          # szybki podgląd
DIARYZACJA = "pyannote/speaker-diarization-3.1"
FILTR_CZYSZCZENIA = "highpass=f=70,lowpass=f=7600,afftdn=nf=-25:tn=1,dynaudnorm=f=200:g=11:p=0.9"
SLOWNIK_PROMPT = ("Szkolenie Banku Pekao S.A., contact center dla klientów firmowych. Pekao, PekaoBiznes24, Pekao24, aplikacja PeoPay, "
                  "Mobilny Autoryzator, JDG, spółka z o.o., przelew, BLIK, uprawnienia użytkowników, limit, karta firmowa, rachunek firmowy, "
                  "CEIDG, KRS, NIP, REGON.")
LOCK = threading.Lock()


class Poufne(Exception):
    """Odmowa: coś wyprowadziłoby dane poza Maca."""


# ================================================================ baza i pliki

def folder(ctx):
    p = Path(ctx.folder()) / "nowa_praca"
    (p / "pliki").mkdir(parents=True, exist_ok=True)
    return p


SCHEMA = """
CREATE TABLE IF NOT EXISTS pliki(id INTEGER PRIMARY KEY, nazwa TEXT, rodzaj TEXT, sciezka TEXT, rozmiar INTEGER, dodano TEXT,
  status TEXT DEFAULT 'czeka', postep REAL DEFAULT 0, info TEXT DEFAULT '', czas_s REAL DEFAULT 0, kolejnosc INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS segmenty(plik INTEGER, nr INTEGER, od REAL, do_ REAL, tekst TEXT, poprawiony INTEGER DEFAULT 0,
  PRIMARY KEY(plik, nr));
CREATE TABLE IF NOT EXISTS artykuly(slug TEXT PRIMARY KEY, tytul TEXT, tresc TEXT DEFAULT '', streszczenie TEXT DEFAULT '',
  kolejnosc REAL DEFAULT 0, zmieniono TEXT, gotowy INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS notatki(id INTEGER PRIMARY KEY, artykul TEXT, plik INTEGER, od REAL, dane TEXT);
CREATE TABLE IF NOT EXISTS pojecia(termin TEXT PRIMARY KEY, wyjasnienie TEXT, artykul TEXT);
CREATE TABLE IF NOT EXISTS pytania(id INTEGER PRIMARY KEY, artykul TEXT, rodzaj TEXT, dane TEXT);
CREATE TABLE IF NOT EXISTS fiszki(id INTEGER PRIMARY KEY, artykul TEXT, przod TEXT, tyl TEXT, pudelko INTEGER DEFAULT 1,
  nastepna TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS postep(artykul TEXT PRIMARY KEY, przeczytane TEXT DEFAULT '', quiz_dobrze INTEGER DEFAULT 0,
  quiz_razem INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS czat(id INTEGER PRIMARY KEY, watek TEXT, rola TEXT, tekst TEXT, zrodla TEXT DEFAULT '[]', czas TEXT);
CREATE TABLE IF NOT EXISTS rozdzialy(id INTEGER PRIMARY KEY, plik INTEGER, nr INTEGER, tytul TEXT, od REAL, do_ REAL,
  streszczenie TEXT DEFAULT '', dane TEXT DEFAULT '{}');
CREATE TABLE IF NOT EXISTS watpliwosci(id INTEGER PRIMARY KEY, plik INTEGER, nr INTEGER, od REAL, fragment TEXT,
  powod TEXT, status TEXT DEFAULT 'otwarta', odpowiedz TEXT DEFAULT '', poprawka TEXT DEFAULT '', kiedy TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS np_licznik(k TEXT PRIMARY KEY, v INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS slownik(termin TEXT PRIMARY KEY, dodano TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS fts_art USING fts5(slug UNINDEXED, tytul, tresc, tokenize='unicode61 remove_diacritics 2');
CREATE VIRTUAL TABLE IF NOT EXISTS fts_seg USING fts5(plik UNINDEXED, od UNINDEXED, tekst, tokenize='unicode61 remove_diacritics 2');
"""


MIGRACJE = [("pliki", "zajawka", "TEXT DEFAULT ''"), ("pliki", "etap", "TEXT DEFAULT ''"), ("pliki", "mowcy", "TEXT DEFAULT '{}'"),
            ("pliki", "jakosc", "TEXT DEFAULT ''"), ("segmenty", "mowca", "TEXT DEFAULT ''"), ("pliki", "strony", "INTEGER DEFAULT 0"), ("segmenty", "surowy", "TEXT DEFAULT ''"),
            # 2.50: pewność Whispera, odsiew zbędnego gadania, poprawki do zastosowania
            ("segmenty", "pewnosc", "REAL DEFAULT 0"), ("segmenty", "zbedne", "INTEGER DEFAULT 0"),
            ("segmenty", "zbedne_powod", "TEXT DEFAULT ''"), ("pliki", "odswiez", "TEXT DEFAULT ''"),
            # 2.51: fiszka „nie wiem” wraca dopiero po kilku innych; wyjaśnienie odpowiedzi
            ("fiszki", "wroc_po", "INTEGER DEFAULT 0"), ("fiszki", "wyjasnienie", "TEXT DEFAULT ''")]


def db(ctx):
    con = sqlite3.connect(folder(ctx) / "praca.sqlite3", timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    for tab, col, typ in MIGRACJE:
        if col not in {r["name"] for r in con.execute(f"PRAGMA table_info({tab})")}:
            con.execute(f"ALTER TABLE {tab} ADD COLUMN {col} {typ}")
    return con


def now(ctx):
    with contextlib.suppress(Exception):
        return ctx.now().replace(microsecond=0).isoformat()
    return dt.datetime.now().replace(microsecond=0).isoformat()


def kind_of(name):
    """nagranie · dokument (PDF, ze stronami) · prezentacja (slajdy) · tekst (Word, txt — fragmenty)."""
    from . import ksiazki as K
    ext = Path(name).suffix.lower()
    return "nagranie" if ext in AUDIO else K.kind_of(ext) if ext in DOCS else ""


def safe_name(name):
    base = unicodedata.normalize("NFC", Path(str(name or "plik")).name)
    base = re.sub(r"[^\w.\- ()ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", "_", base).strip(" .") or "plik"
    return base[:120]


def add_file(ctx, filename, save):
    """save(path) zapisuje treść. Zwraca id albo podnosi ValueError dla nieobsługiwanego typu."""
    kind = kind_of(filename)
    if not kind:
        raise ValueError(f"Nie obsługuję pliku „{filename}” — wgraj nagranie (mp3, m4a, mp4, wav…) albo dokument (pdf, docx, pptx, txt).")
    with contextlib.closing(db(ctx)) as c:
        n = (c.execute("SELECT MAX(kolejnosc) m FROM pliki").fetchone()["m"] or 0) + 1
        cur = c.execute("INSERT INTO pliki(nazwa, rodzaj, sciezka, rozmiar, dodano, kolejnosc) VALUES(?,?,?,?,?,?)",
                        (safe_name(filename), kind, "", 0, now(ctx), n))
        fid = cur.lastrowid
        dest = folder(ctx) / "pliki" / f"{fid:04d}_{safe_name(filename)}"
        save(dest)
        c.execute("UPDATE pliki SET sciezka=?, rozmiar=? WHERE id=?", (str(dest), dest.stat().st_size, fid))
        c.commit()
    return fid


def status_text(r):
    s = r["status"]
    if s == "czeka":
        return "w kolejce"
    if s == "transkrypcja":
        return f"przepisuję nagranie — {int(r['postep'] or 0)}%"
    if s == "czytam":
        return f"czytam strony — {int(r['postep'] or 0)}%"
    if s == "podglad":
        return f"szybki podgląd — {int(r['postep'] or 0)}%"
    if s == "dokladna":
        return f"dokładna transkrypcja ({r['info'] or 'najcięższy model'}) — {int(r['postep'] or 0)}%"
    if s == "odsiew":
        return f"odsiewam zbędne gadanie i szukam niejasnych miejsc — {int(r['postep'] or 0)}%"
    if s == "opracowanie":
        return f"opracowuję wiedzę — {int(r['postep'] or 0)}%"
    if s == "gotowe":
        return "gotowe"
    return "błąd: " + (r["info"] or "")[:160]


# ================================================================ lokalny model (blokada chmury)

def model_name(ctx):
    m = str(ctx.settings().get("praca_model") or "").strip()
    if not m:
        with contextlib.suppress(Exception):
            import whatsapp as W
            m = W.model()
    return m


def guard_model(m):
    if not m:
        raise Poufne("Brak lokalnego modelu w Ollamie — ustaw go w Sebastianie (model) albo ustawieniem praca_model.")
    if re.search(r"cloud", m, re.I) or ":" in m and re.search(r"(^|[-:])(turbo|online)$", m, re.I):
        raise Poufne(f"Model „{m}” działa w chmurze Ollamy — materiałów z pracy nie wysyłam poza Maca. Ustaw lokalny model (praca_model).")
    return m


def llm(ctx, prompt, as_json=False, max_tokens=2000, temperature=0.2, system="", num_ctx=None):
    """Zapytanie WYŁĄCZNIE do lokalnej Ollamy (127.0.0.1). Brak modelu albo model chmurowy → Poufne."""
    import requests
    m = guard_model(model_name(ctx))
    msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    payload = {"model": m, "stream": False, "keep_alive": "30m", "messages": msgs,
               "options": {"temperature": temperature, "num_ctx": int(num_ctx or ctx.settings().get("praca_kontekst", 16384) or 16384),
                           "num_predict": max_tokens, "repeat_penalty": 1.1}}
    if re.search(r"qwen3|deepseek-r1|magistral|gpt-oss", m, re.I):
        payload["think"] = False
    if as_json:
        payload["format"] = "json"
    last = ""
    for _ in range(2):
        try:
            r = requests.post(OLLAMA, json=payload, timeout=1800)
            if r.ok:
                out = re.sub(r"(?s)<think>.*?</think>", "", r.json()["message"]["content"]).strip()
                return parse_json(out) if as_json else out
            last = f"{r.status_code} {r.text[:150]}"
        except Exception as e:
            last = f"{type(e).__name__}: {str(e)[:150]}"
        time.sleep(3)
    raise RuntimeError(f"Lokalny model nie odpowiedział ({last}). Czy Ollama działa?")


def parse_json(raw):
    raw = str(raw or "").strip()
    with contextlib.suppress(Exception):
        return json.loads(raw)
    m = re.search(r"(?s)\{.*\}", raw)
    if m:
        with contextlib.suppress(Exception):
            return json.loads(m.group(0))
    return {}


# ================================================================ transkrypcja (mlx-whisper, osobny proces)

def find_bin(name):
    for p in (shutil.which(name), f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}"):
        if p and Path(p).exists():
            return p
    return ""


def duration(path):
    ffprobe = find_bin("ffprobe")
    if not ffprobe:
        return 0.0
    with contextlib.suppress(Exception):
        r = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                           capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip() or 0)
    return 0.0


WHISPER_SCRIPT = r"""
import json, sys
import mlx_whisper
src, out, model, prompt = sys.argv[1:5]
r = mlx_whisper.transcribe(src, path_or_hf_repo=model, language="pl", verbose=True, condition_on_previous_text=False,
                           initial_prompt=prompt, word_timestamps=False, no_speech_threshold=0.6,
                           compression_ratio_threshold=2.4, logprob_threshold=-1.0)
json.dump([{"od": s["start"], "do": s["end"], "tekst": s["text"].strip(), "pewnosc": s.get("avg_logprob", 0) or 0,
            "kompresja": s.get("compression_ratio", 0) or 0} for s in r.get("segments", [])],
          open(out, "w", encoding="utf-8"), ensure_ascii=False)
"""
TS_LINE = re.compile(r"\[(\d+):(\d+)(?::(\d+))?\.\d+\s*-->")


def prepare_audio(ctx, fid, src, clean=False):
    """Nagranie → WAV 16 kHz mono. clean: odszumianie AI (DeepFilterNet, jeśli zainstalowany) + filtry ffmpeg
    (pasmo mowy, redukcja szumu, wyrównanie głośności cichych mówców)."""
    ffmpeg = find_bin("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("Brak ffmpeg na Macu (brew install ffmpeg).")
    work = folder(ctx) / "robocze"
    work.mkdir(exist_ok=True)
    wav = work / f"{fid}{'_czysty' if clean else ''}.wav"
    notes = []
    source = Path(src)
    if clean and find_bin("deepFilter"):
        raw48 = work / f"{fid}_48k.wav"
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", "48000", str(raw48)],
                       check=True, timeout=6 * 3600)
        outdir = work / f"{fid}_df"
        outdir.mkdir(exist_ok=True)
        r = subprocess.run([find_bin("deepFilter"), str(raw48), "-o", str(outdir)], capture_output=True, text=True, timeout=12 * 3600)
        done = sorted(outdir.glob("*.wav"))
        if r.returncode == 0 and done:
            source = done[0]
            notes.append("odszumianie AI (DeepFilterNet)")
        raw48.unlink(missing_ok=True)
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-vn", "-ac", "1", "-ar", "16000"]
    if clean:
        cmd += ["-af", FILTR_CZYSZCZENIA]
        notes.append("filtry szumu i wyrównanie głośności")
    subprocess.run(cmd + [str(wav)], check=True, timeout=6 * 3600)
    if source != Path(src):
        shutil.rmtree(source.parent, ignore_errors=True)
    return wav, notes


def playback_copy(ctx, fid, wav):
    ffmpeg = find_bin("ffmpeg")
    play = folder(ctx) / "pliki" / f"{fid:04d}_odsluch.m4a"
    if ffmpeg and not play.exists():
        with contextlib.suppress(Exception):
            subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "aac", "-b:a", "64k", str(play)],
                           check=True, timeout=6 * 3600)
    return play


def own_terms(ctx, limit=40):
    """2.50: nazwy i terminy, które Aga poprawiła w wątpliwych miejscach — Whisper i korekta znają je przy kolejnych plikach."""
    with contextlib.suppress(Exception), contextlib.closing(db(ctx)) as c:
        return [r["termin"] for r in c.execute("SELECT termin FROM slownik ORDER BY dodano DESC LIMIT ?", (limit,))]
    return []


def run_whisper(wav, model, total, on_progress=None, extra_terms=""):
    out = Path(str(wav) + ".json")
    proc = subprocess.Popen([sys.executable, "-c", WHISPER_SCRIPT, str(wav), str(out), model, SLOWNIK_PROMPT + extra_terms],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    tail = []
    for line in proc.stdout:
        tail = (tail + [line.strip()])[-8:]
        m = TS_LINE.search(line)
        if m and on_progress:
            a, b, c3 = m.groups()
            sec = int(a) * 3600 + int(b) * 60 + int(c3) if c3 else int(a) * 60 + int(b)
            on_progress(min(1.0, sec / (total or 1)))
    proc.wait()
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError("Transkrypcja się nie udała: " + " | ".join(tail)[-300:])
    segs = json.loads(out.read_text(encoding="utf-8"))
    out.unlink(missing_ok=True)
    return clean_segments(segs)


def transcribe(ctx, fid, src, on_progress=None, heavy=False):
    """Nagranie → ([{od, do, tekst}], długość, uwagi). heavy: czyszczenie dźwięku + najcięższy Whisper."""
    wav, notes = prepare_audio(ctx, fid, src, clean=heavy)
    playback_copy(ctx, fid, wav)
    total = duration(wav) or 1
    st = ctx.settings()
    model = str(st.get("praca_whisper") or WHISPER_DOMYSLNY) if heavy else str(st.get("praca_whisper_podglad") or WHISPER_PODGLAD)
    terms = own_terms(ctx, 25)
    segs = run_whisper(wav, model, total, on_progress, extra_terms=(" " + ", ".join(terms) + ".") if terms else "")
    notes.append(f"Whisper {model.split('/')[-1]}")
    return segs, total, notes, wav


DIAR_SCRIPT = r"""
import json, os, sys
import torch
from pyannote.audio import Pipeline
wav, out, name = sys.argv[1:4]
p = Pipeline.from_pretrained(name, use_auth_token=os.environ.get("HF_TOKEN") or None)
for dev in ("mps", "cpu"):
    try:
        p.to(torch.device(dev)); break
    except Exception:
        pass
d = p(wav)
json.dump([{"od": t.start, "do": t.end, "mowca": s} for t, _, s in d.itertracks(yield_label=True)], open(out, "w"))
"""


def diarize(ctx, wav):
    """Kto mówi (pyannote, lokalnie; model pobierany raz z Hugging Face — tylko pobieranie, nagranie nie wychodzi z Maca).
    Zwraca (tury, uwaga). Bez pyannote albo tokenu — pusta lista i wyjaśnienie."""
    import importlib.util
    import os
    if not ctx.settings().get("praca_mowcy", True):
        return [], "rozpoznawanie mówców wyłączone"
    if importlib.util.find_spec("pyannote") is None:
        return [], "rozpoznawanie mówców niedostępne (brak pyannote.audio — python sebastian.py dodatek rekrutacja praca narzedzia)"
    from . import rdzen as R
    token = R.secret(ctx, "huggingface") or ""
    out = Path(str(wav) + ".mowcy.json")
    env = dict(os.environ, HF_TOKEN=token, TOKENIZERS_PARALLELISM="false")
    r = subprocess.run([sys.executable, "-c", DIAR_SCRIPT, str(wav), str(out), DIARYZACJA], capture_output=True, text=True,
                       timeout=12 * 3600, env=env)
    if r.returncode != 0 or not out.exists():
        hint = " (brak tokenu Hugging Face?)" if not token else ""
        return [], f"rozpoznawanie mówców się nie udało{hint}: {(r.stderr or r.stdout or '')[-200:]}"
    turns = json.loads(out.read_text(encoding="utf-8"))
    out.unlink(missing_ok=True)
    return turns, "rozpoznawanie mówców (pyannote)"


def assign_speakers(segs, turns):
    """Każdemu kawałkowi — mówca z największym wspólnym czasem. Etykiety: Mówca 1, 2… w kolejności pojawiania się."""
    if not turns:
        return segs, {}
    names = {}
    for s in segs:
        best, ov = "", 0.0
        for t in turns:
            o = min(s["do"], t["do"]) - max(s["od"], t["od"])
            if o > ov:
                best, ov = t["mowca"], o
        if best and best not in names:
            names[best] = f"Mówca {len(names) + 1}"
        s["mowca"] = names.get(best, "")
    return segs, {v: v for v in names.values()}


KOREKTA_PROMPT = """Poniżej kawałki automatycznej transkrypcji szkolenia w Banku Pekao S.A. (contact center dla firm).
To jest bank Pekao — gdy w kontekście „naszego banku” pojawia się „PKO”, „iPKO” albo podobnie brzmiące słowo, to zwykle źle
rozpoznane „Pekao” / „PekaoBiznes24” (ale nazw innych banków, o których mowa wprost jako o konkurencji, nie zmieniaj).
Popraw TYLKO oczywiste błędy rozpoznawania mowy: przekręcone słowa i nazwy (np. bankowe nazwy systemów, produktów, skróty),
interpunkcję i wielkie litery. NIE zmieniaj sensu, NIE dopisuj treści, NIE skracaj. Jeśli nie masz pewności — zostaw bez zmian.
Zwróć JSON: {{"poprawki": {{"<nr>": "<poprawiony tekst>"}}}} — tylko kawałki, które naprawdę wymagają poprawy.

{kawalki}
"""


def correct_segments(ctx, segs, on_progress=None, batch=40):
    """Ostrożna korekta lokalnym modelem. Oryginał zostaje w „surowy” (do porównania w panelu)."""
    if not ctx.settings().get("praca_korekta", True):
        return segs, 0
    fixed = 0
    for i in range(0, len(segs), batch):
        part = segs[i:i + batch]
        text = "\n".join(f"{i + k}: {s['tekst']}" for k, s in enumerate(part))
        with contextlib.suppress(Exception):
            terms = own_terms(ctx)
            extra = ("\nPOPRAWNE NAZWY I TERMINY (potwierdzone przez Agę): " + ", ".join(terms) + "\n") if terms else ""
            res = llm(ctx, KOREKTA_PROMPT.format(kawalki=extra + text), as_json=True, max_tokens=3000, temperature=0.1)
            for nr, t in (res.get("poprawki") or {}).items():
                with contextlib.suppress(Exception):
                    n = int(nr)
                    t = re.sub(r"\s+", " ", str(t)).strip()
                    old = segs[n]["tekst"]
                    # bezpiecznik: odrzucam „poprawki”, które zmieniają za dużo (to już nie korekta, tylko przepisywanie)
                    if t and t != old and difflib.SequenceMatcher(None, old.lower(), t.lower()).ratio() >= 0.6:
                        segs[n].setdefault("surowy", old)
                        segs[n]["tekst"] = t
                        fixed += 1
        if on_progress:
            on_progress(min(1.0, (i + batch) / max(1, len(segs))))
    return segs, fixed


ZAJAWKA_PROMPT = """To szybka, robocza transkrypcja nagrania ze szkolenia Agi ({stanowisko}). Napisz Adze krótką zajawkę
(po polsku, ciepło, prosto): 1 zdanie „o czym jest to nagranie” i 3–6 punktów z najważniejszymi tematami. Bez zmyślania.
Zakończ zdaniem, że teraz Sebastian robi dokładną transkrypcję i pełne opracowanie.

TRANSKRYPCJA (fragmenty):
{tekst}
"""


def teaser(ctx, segs):
    words, out = 0, []
    step = max(1, len(segs) // 400)                    # z długiego nagrania — próbka z całości
    for s in segs[::step]:
        out.append(s["tekst"])
        words += len(s["tekst"].split())
        if words > 5000:
            break
    return llm(ctx, ZAJAWKA_PROMPT.format(stanowisko=STANOWISKO, tekst="\n".join(out)), max_tokens=700, temperature=0.3)


def clean_segments(segs):
    """Usuwa typowe „halucynacje” Whispera: powtórzenia tego samego zdania i puste kawałki."""
    out, prev, rep = [], "", 0
    for s in segs:
        t = re.sub(r"\s+", " ", str(s.get("tekst", ""))).strip()
        if not t:
            continue
        rep = rep + 1 if t == prev else 0
        prev = t
        if rep >= 2:
            continue
        d = {"od": float(s.get("od", 0)), "do": float(s.get("do", 0)), "tekst": t}
        with contextlib.suppress(Exception):
            p = float(s.get("pewnosc") or 0)
            if float(s.get("kompresja") or 0) > 2.4:     # powtarzanie się / bełkot
                p = min(p, -1.5)
            if p:
                d["pewnosc"] = round(p, 3)
        out.append(d)
    return out


def doc_text(path):
    ext = Path(path).suffix.lower()
    if ext in (".txt", ".md"):
        return Path(path).read_text(encoding="utf-8", errors="ignore")
    if ext in (".srt", ".vtt"):
        raw = Path(path).read_text(encoding="utf-8", errors="ignore")
        return "\n".join(l for l in raw.splitlines() if l.strip() and not re.match(r"^(\d+|WEBVTT|[\d:.,]+\s*-->.*)$", l.strip()))
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join(f"[Strona {i}]\n" + (p.extract_text() or "") for i, p in enumerate(PdfReader(str(path)).pages, 1))
    if ext == ".docx":
        import docx
        d = docx.Document(str(path))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for r in t.rows:
                parts.append(" | ".join(c.text for c in r.cells))
        return "\n".join(parts)
    if ext == ".pptx":
        from pptx import Presentation
        out = []
        for i, sl in enumerate(Presentation(str(path)).slides, 1):
            out.append(f"[Slajd {i}]")
            for sh in sl.shapes:
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                    out.append(sh.text_frame.text)
            if sl.has_notes_slide:
                out.append("Notatki: " + sl.notes_slide.notes_text_frame.text)
        return "\n".join(out)
    raise ValueError(f"Nie umiem odczytać {ext}")


def doc_segments(text):
    """Dokument → „segmenty” po akapitach (od = numer akapitu), żeby wszystko szło jedną drogą."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n(?=\[(?:Strona|Slajd) \d+\])", text) if p.strip()]
    return [{"od": float(i), "do": float(i), "tekst": re.sub(r"\s+", " ", p)} for i, p in enumerate(paras)]


def mmss(sec, kind="nagranie"):
    if kind != "nagranie":
        from . import ksiazki as K
        return K.label(sec, kind)
    sec = int(sec or 0)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ================================================================ opracowanie wiedzy (lokalny model)

PL_L = str.maketrans({"ł": "l", "Ł": "L"})                       # „ł” nie rozkłada się w NFKD


def slugify(t):
    t = unicodedata.normalize("NFKD", str(t or "").translate(PL_L)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:70] or "temat"


def norm_title(t):
    return re.sub(r"\s+", " ", re.sub(r"[^\w ]", " ", unicodedata.normalize("NFKD", str(t).translate(PL_L)).encode("ascii", "ignore")
                                       .decode().lower())).strip()


def chunks(segs, kind, words=1600):
    out, buf, n, start = [], [], 0, None
    for s in segs:
        if start is None:
            start = s["od"]
        buf.append(f"[{mmss(s['od'], kind)}] {s['tekst']}")
        n += len(s["tekst"].split())
        if n >= words:
            out.append({"od": start, "tekst": "\n".join(buf)})
            buf, n, start = [], 0, None
    if buf:
        out.append({"od": start or 0, "tekst": "\n".join(buf)})
    return out


EXTRACT_PROMPT = """Jesteś asystentem, który pomaga Adze wdrożyć się w nową pracę: {stanowisko}.
Poniżej fragment {co} ze szkolenia (w nawiasach kwadratowych czas w nagraniu albo numer akapitu).
Nagranie mogło być słabej jakości — jeśli coś brzmi bez sensu, NIE zgaduj, oznacz to jako niepewne.

Wypisz TEMATY omawiane w tym fragmencie (zwykle 1–4). Dla każdego tematu:
- "tytul": krótki, rzeczowy tytuł hasła jak w encyklopedii (np. „Blokada dostępu do PekaoBiznes24”),
- "od": znacznik czasu z nawiasu, w którym temat się zaczyna (dokładnie tak, jak w tekście),
- "prosto": 2–4 zdania prostym językiem — o co chodzi i po co to jest (Aga ma ROZUMIEĆ, nie wkuwać),
- "punkty": najważniejsze informacje (lista krótkich zdań, fakty z nagrania, bez zmyślania),
- "procedury": lista {{"nazwa", "kroki": [...]}} — TYLKO jeśli w nagraniu padają konkretne kroki (co kliknąć, gdzie wejść,
  co sprawdzić, w jakiej kolejności). Kroki przepisz wiernie i dokładnie, z nazwami przycisków i ekranów,
- "pojecia": lista {{"termin", "wyjasnienie"}} — fachowe słowa i skróty z wyjaśnieniem jak dla laika,
- "klient": typowe sytuacje lub pytania klientów firmowych związane z tematem (jeśli wynikają z nagrania),
- "niepewne": zdania, które w transkrypcji brzmią podejrzanie albo niezrozumiale.
Linie oznaczone „[?N]” (N to liczba) zawierają miejsce do sprawdzenia przez Agę. Jeśli bierzesz informację z takiej linii
(punkt, krok procedury, wyjaśnienie), dopisz na końcu tej informacji ten sam znacznik, np. „Kliknij Odblokuj [?12]”.

Zwróć JSON: {{"tematy": [ ... ]}}

FRAGMENT:
{tekst}
"""

MATCH_PROMPT = """Masz listę haseł, które już są w wiki, i listę nowych tematów. Dla każdego nowego tematu wskaż istniejące hasło,
jeśli to NAPRAWDĘ ten sam temat (inaczej null). Zwróć JSON: {{"dopasowania": {{"<nowy tytuł>": "<istniejące hasło albo null>"}}}}

Istniejące hasła: {istniejace}
Nowe tematy: {nowe}
"""

ARTICLE_PROMPT = """Napisz hasło do prywatnej wiki Agi o tytule „{tytul}”. Aga pracuje jako {stanowisko}.
Materiał to notatki z jej szkoleń (z oznaczeniem nagrania i czasu). Pisz po polsku, PROSTYM językiem — jak mądra koleżanka,
która tłumaczy sens, a nie jak regulamin. Każde fachowe słowo wyjaśnij przy pierwszym użyciu.
Nie zmyślaj niczego, czego nie ma w notatkach. Gdy coś jest niepewne, dopisz „⚠ do sprawdzenia w nagraniu”.
Znaczniki „[?N]” z notatek przepisz DOKŁADNIE przy tej samej informacji (na końcu zdania lub kroku) — to linki do miejsc,
które Aga sprawdzi i wyjaśni. Nie wymyślaj własnych znaczników.

Układ (Markdown, nagłówki ##):
## W skrócie
(2–4 zdania: o co chodzi i dlaczego to ważne w rozmowie z klientem)
## Jak to rozumieć
(wyjaśnienie prostym językiem, przykłady z życia firmy klienta)
## Krok po kroku
(TYLKO jeśli w notatkach są procedury: numerowane kroki, wiernie — dokładne nazwy przycisków, ekranów i kolejność)
## Jak to wygląda w rozmowie z klientem
(krótka przykładowa rozmowa: klient firmowy dzwoni z problemem, Aga prowadzi go do rozwiązania)
## Na co uważać
(typowe pułapki, wyjątki, bezpieczeństwo)
## Zobacz też
(linki do innych haseł w formie [[Tytuł hasła]] — WYŁĄCZNIE z tej listy: {inne})

NOTATKI:
{notatki}
"""

PRACTICE_PROMPT = """Na podstawie hasła z wiki przygotuj materiały do nauki i PRAKTYKI dla Agi ({stanowisko}).
Nastawienie na praktykę: jak najwięcej sytuacji z prawdziwych rozmów z klientem firmowym (JDG, spółka), który ma problem.

Zwróć JSON:
{{"pytania": [{{"pytanie", "odpowiedzi": [4 krótkie odpowiedzi], "dobra": <indeks 0-3>, "wyjasnienie"}}] — 5 pytań, sprawdzających
ROZUMIENIE (nie pamięciówkę słówek), część jako „Klient mówi… co robisz?”,
"scenki": [{{"tytul", "klient": "kto dzwoni (np. właścicielka JDG, księgowa spółki)", "sytuacja": "co się stało",
  "pierwsze_zdanie": "co klient mówi na początku", "dobre_kroki": ["co Aga powinna zrobić/powiedzieć"]}}] — 3 scenki,
"fiszki": [{{"przod": "pytanie/pojęcie", "tyl": "krótka odpowiedź prostym językiem"}}] — 6–10 fiszek}}

HASŁO „{tytul}”:
{tresc}
"""


def _times(ts, kind):
    """„1:02:03” / „12:34” / „akapit 5” → sekundy (albo numer akapitu)."""
    ts = str(ts or "").strip()
    m = re.match(r"akapit (\d+)", ts)
    if m:
        return float(int(m.group(1)) - 1)
    m = re.search(r"(?i)(?:s\.|str\.|strona|slajd|fragment)\s*(\d+)", ts)
    if m:
        return float(int(m.group(1)))
    parts = [int(x) for x in re.findall(r"\d+", ts)][:3]
    if not parts:
        return None
    if len(parts) == 3:
        return float(parts[0] * 3600 + parts[1] * 60 + parts[2])
    if len(parts) == 2:
        return float(parts[0] * 60 + parts[1])
    return float(parts[0])


def match_titles(ctx, c, topics):
    existing = [r["tytul"] for r in c.execute("SELECT tytul FROM artykuly")]
    by_norm = {norm_title(t): t for t in existing}
    out = {}
    unknown = []
    for t in topics:
        n = norm_title(t)
        if n in by_norm:
            out[t] = by_norm[n]
            continue
        best = difflib.get_close_matches(n, list(by_norm), n=1, cutoff=0.86)
        if best:
            out[t] = by_norm[best[0]]
        else:
            unknown.append(t)
    if unknown and existing:
        with contextlib.suppress(Exception):
            r = llm(ctx, MATCH_PROMPT.format(istniejace=json.dumps(existing, ensure_ascii=False)[:6000],
                                             nowe=json.dumps(unknown, ensure_ascii=False)), as_json=True, max_tokens=800)
            for k, v in (r.get("dopasowania") or {}).items():
                if k in unknown and v and v in existing:
                    out[k] = v
    for t in unknown:
        out.setdefault(t, t)
    return out


def ensure_article(c, title, order, stamp):
    slug = slugify(title)
    row = c.execute("SELECT slug FROM artykuly WHERE slug=?", (slug,)).fetchone()
    if not row:
        c.execute("INSERT INTO artykuly(slug, tytul, kolejnosc, zmieniono) VALUES(?,?,?,?)", (slug, title.strip()[:120], order, stamp))
    return slug


def article_notes(c, slug, limit_chars=14000):
    rows = c.execute("SELECT n.*, p.nazwa, p.rodzaj FROM notatki n JOIN pliki p ON p.id=n.plik WHERE n.artykul=? ORDER BY p.kolejnosc, n.od",
                     (slug,)).fetchall()
    out, used = [], 0
    for r in rows:
        d = json.loads(r["dane"] or "{}")
        block = f"### Z nagrania „{r['nazwa']}” @ {mmss(r['od'], r['rodzaj'])}\n" + json.dumps(
            {k: d.get(k) for k in ("prosto", "punkty", "procedury", "pojecia", "klient", "niepewne") if d.get(k)}, ensure_ascii=False)
        if used + len(block) > limit_chars:
            break
        out.append(block)
        used += len(block)
    return "\n\n".join(out)


MARKER = re.compile(r"\s?\[\?(\d+)\]")


def strip_markers(t):
    return MARKER.sub("", str(t or ""))


def write_article(ctx, slug):
    with contextlib.closing(db(ctx)) as c:
        art = c.execute("SELECT * FROM artykuly WHERE slug=?", (slug,)).fetchone()
        if not art:
            return
        notes = article_notes(c, slug)
        others = [r["tytul"] for r in c.execute("SELECT tytul FROM artykuly WHERE slug<>? ORDER BY kolejnosc", (slug,))][:80]
    md = llm(ctx, ARTICLE_PROMPT.format(tytul=art["tytul"], stanowisko=STANOWISKO, inne="; ".join(others) or "(brak innych haseł)",
                                        notatki=notes), max_tokens=3500, temperature=0.25)
    md = re.sub(r"(?s)^```(?:markdown)?\s*|\s*```$", "", md.strip())
    summary = ""
    m = re.search(r"(?s)##\s*W skrócie\s*\n(.+?)(\n##|\Z)", md)
    if m:
        summary = re.sub(r"\s+", " ", strip_markers(m.group(1))).strip()[:400]
    practice = {}
    with contextlib.suppress(Exception):
        practice = llm(ctx, PRACTICE_PROMPT.format(stanowisko=STANOWISKO, tytul=art["tytul"], tresc=strip_markers(md)[:9000]),
                       as_json=True, max_tokens=3500, temperature=0.3)
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("UPDATE artykuly SET tresc=?, streszczenie=?, zmieniono=?, gotowy=1 WHERE slug=?", (md, summary, now(ctx), slug))
        c.execute("DELETE FROM fts_art WHERE slug=?", (slug,))
        c.execute("INSERT INTO fts_art(slug, tytul, tresc) VALUES(?,?,?)", (slug, art["tytul"], strip_markers(md)))
        if practice:
            c.execute("DELETE FROM pytania WHERE artykul=?", (slug,))
            for q in practice.get("pytania") or []:
                if isinstance(q, dict) and q.get("pytanie") and len(q.get("odpowiedzi") or []) >= 2:
                    c.execute("INSERT INTO pytania(artykul, rodzaj, dane) VALUES(?,?,?)", (slug, "quiz", json.dumps(q, ensure_ascii=False)))
            for s in practice.get("scenki") or []:
                if isinstance(s, dict) and s.get("sytuacja"):
                    c.execute("INSERT INTO pytania(artykul, rodzaj, dane) VALUES(?,?,?)", (slug, "scenka", json.dumps(s, ensure_ascii=False)))
            old = {(r["przod"]) for r in c.execute("SELECT przod FROM fiszki WHERE artykul=?", (slug,))}
            for f in practice.get("fiszki") or []:
                if isinstance(f, dict) and f.get("przod") and f.get("tyl") and f["przod"] not in old:
                    c.execute("INSERT INTO fiszki(artykul, przod, tyl) VALUES(?,?,?)", (slug, str(f["przod"])[:300], str(f["tyl"])[:600]))
        c.commit()


def save_segments(ctx, fid, segs, total=None):
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("DELETE FROM segmenty WHERE plik=?", (fid,))
        c.execute("DELETE FROM fts_seg WHERE plik=?", (fid,))
        c.execute("DELETE FROM watpliwosci WHERE plik=?", (fid,))      # nowa transkrypcja → wątpliwości szukam od nowa
        for i, s in enumerate(segs):
            c.execute("INSERT INTO segmenty(plik, nr, od, do_, tekst, mowca, surowy, pewnosc) VALUES(?,?,?,?,?,?,?,?)",
                      (fid, i, s["od"], s["do"], s["tekst"], s.get("mowca", ""), s.get("surowy", ""), float(s.get("pewnosc") or 0)))
            c.execute("INSERT INTO fts_seg(plik, od, tekst) VALUES(?,?,?)", (fid, s["od"], s["tekst"]))
        if total is not None:
            c.execute("UPDATE pliki SET czas_s=? WHERE id=?", (total, fid))
        c.commit()


def process(ctx, fid):
    """Cały przebieg jednego pliku. Nagranie: szybki podgląd (+ zajawka) → dokładna transkrypcja (czyszczenie dźwięku,
    najcięższy Whisper, mówcy, korekta) → tematy → hasła wiki → ćwiczenia. Po restarcie wraca do przerwanego etapu."""
    def set_(**kw):
        with LOCK, contextlib.closing(db(ctx)) as c:
            c.execute("UPDATE pliki SET " + ", ".join(f"{k}=?" for k in kw) + " WHERE id=?", (*kw.values(), fid))
            c.commit()

    with contextlib.closing(db(ctx)) as c:
        row = c.execute("SELECT * FROM pliki WHERE id=?", (fid,)).fetchone()
    if not row:
        return
    st = ctx.settings()
    try:
        guard_model(model_name(ctx))                    # zanim cokolwiek ruszę: tylko lokalny model
        etap = row["etap"] or ""
        if row["rodzaj"] == "nagranie":
            if etap == "":
                set_(status="podglad", postep=0, info="")
                segs, total, _notes, wav = transcribe(ctx, fid, row["sciezka"], on_progress=lambda p: set_(postep=round(90 * p, 1)))
                wav.unlink(missing_ok=True)
                if not segs:
                    raise RuntimeError("W nagraniu nie ma mowy do przepisania (cisza?).")
                save_segments(ctx, fid, segs, total)
                z = ""
                with contextlib.suppress(Exception):
                    z = teaser(ctx, segs)
                set_(zajawka=z, etap="podglad", postep=100)
                etap = "podglad"
            if etap == "podglad" and st.get("praca_dokladna", True):
                set_(status="dokladna", postep=0, info="czyszczenie dźwięku")
                segs, total, notes, wav = transcribe(ctx, fid, row["sciezka"], heavy=True,
                                                     on_progress=lambda p: set_(postep=round(5 + 65 * p, 1), info="najcięższy model Whisper"))
                set_(postep=70, info="rozpoznaję, kto mówi")
                turns, dnote = diarize(ctx, wav)
                segs, names = assign_speakers(segs, turns)
                notes.append(dnote)
                wav.unlink(missing_ok=True)
                set_(postep=80, info="korekta lokalnym modelem")
                segs, fixed = correct_segments(ctx, segs, on_progress=lambda p: set_(postep=round(80 + 20 * p, 1)))
                notes.append(f"korekta: {fixed} poprawionych kawałków")
                save_segments(ctx, fid, segs, total)
                set_(etap="dokladna", mowcy=json.dumps(names, ensure_ascii=False), jakosc=" · ".join(n for n in notes if n), info="")
        elif etap == "":                               # 2.48.2: książki i gotowe materiały — strony, rozdziały, OCR
            from . import ksiazki as K
            set_(status="czytam", postep=0, info="")
            pages, toc, notes = K.read_document(row["sciezka"], on_progress=lambda p: set_(postep=round(90 * p, 1)))
            segs = K.page_segments(pages)
            if not segs:
                raise RuntimeError("Nie ma w nim tekstu do opracowania (pusty plik albo skan bez OCR — zainstaluj Tesseract).")
            save_segments(ctx, fid, segs, 0)
            chaps = K.chapters(toc, pages, row["rodzaj"])
            with LOCK, contextlib.closing(db(ctx)) as c:
                c.execute("DELETE FROM rozdzialy WHERE plik=?", (fid,))
                for n, (t, a, b) in enumerate(chaps, 1):
                    c.execute("INSERT INTO rozdzialy(plik, nr, tytul, od, do_) VALUES(?,?,?,?,?)", (fid, n, t[:160], a, b))
                c.commit()
            z = ""
            with contextlib.suppress(Exception):
                z = K.teaser(llm, ctx, STANOWISKO, row["nazwa"], row["rodzaj"], pages, chaps, segs)
            notes.append(f"{len(chaps)} rozdziałów" + (" (ze spisu treści)" if toc else ""))
            set_(etap="dokladna", strony=len(pages), zajawka=z, jakosc=" · ".join(notes), postep=100)
        from . import porzadki as PZ                    # 2.50: odsiew zbędnego gadania + niejasne miejsca
        with contextlib.closing(db(ctx)) as c:
            etap = c.execute("SELECT etap FROM pliki WHERE id=?", (fid,)).fetchone()["etap"] or ""
        if etap == "dokladna" or (etap == "podglad" and not st.get("praca_dokladna", True)):
            if st.get("praca_odsiew", True):
                set_(status="odsiew", postep=0, info="odsiewam powitania i pogadanki, szukam niejasnych miejsc")
                note = PZ.odsiew(ctx, fid, row["rodzaj"], on_progress=lambda p: set_(postep=round(100 * p, 1)))
                with contextlib.closing(db(ctx)) as c:
                    q = c.execute("SELECT jakosc FROM pliki WHERE id=?", (fid,)).fetchone()["jakosc"] or ""
                set_(jakosc=" · ".join(x for x in (q, note) if x))
            set_(etap="odsiew")
        set_(status="opracowanie", postep=0, info="")
        with contextlib.closing(db(ctx)) as c:
            c.execute("DELETE FROM notatki WHERE plik=?", (fid,))
            c.commit()
        segs = PZ.knowledge_segments(ctx, fid)                  # bez wyciętych; bez znaczników — do streszczeń
        marked = PZ.knowledge_segments(ctx, fid, markers=True)  # ze znacznikami [?N] — do wypisywania tematów
        if not segs:
            raise RuntimeError("Po odsianiu nie zostało nic z wiedzą — sprawdź listę „Wycięte” i przywróć potrzebne fragmenty.")
        doc = row["rodzaj"] != "nagranie"
        if doc:
            from . import ksiazki as K
            with contextlib.closing(db(ctx)) as c:
                chaps = [(r["tytul"], r["od"], r["do_"]) for r in c.execute("SELECT * FROM rozdzialy WHERE plik=? ORDER BY nr", (fid,))]
            parts = K.chapter_chunks(marked, chaps, row["rodzaj"])
        else:
            parts = chunks(marked, row["rodzaj"])
        share = 50.0 if doc else 60.0
        touched = []
        for i, ch in enumerate(parts):
            res = llm(ctx, EXTRACT_PROMPT.format(stanowisko=STANOWISKO, co="nagrania" if not doc else "materiałów (książki/podręcznika)",
                                                 tekst=ch["tekst"]), as_json=True, max_tokens=3000)
            topics = [t for t in (res.get("tematy") or []) if isinstance(t, dict) and str(t.get("tytul", "")).strip()]
            with LOCK, contextlib.closing(db(ctx)) as c:
                mapping = match_titles(ctx, c, [t["tytul"].strip() for t in topics])
                for t in topics:
                    title = mapping.get(t["tytul"].strip(), t["tytul"].strip())
                    od = _times(t.get("od"), row["rodzaj"])
                    if od is None or (doc and not (ch["od"] <= od <= (ch.get("do") or ch["od"]))):
                        od = ch["od"]                       # znacznik spoza tego kawałka — biorę jego początek
                    slug = ensure_article(c, title, row["kolejnosc"] * 100000 + od, now(ctx))
                    c.execute("INSERT INTO notatki(artykul, plik, od, dane) VALUES(?,?,?,?)", (slug, fid, od, json.dumps(t, ensure_ascii=False)))
                    for p in t.get("pojecia") or []:
                        if isinstance(p, dict) and p.get("termin") and p.get("wyjasnienie"):
                            c.execute("INSERT OR IGNORE INTO pojecia(termin, wyjasnienie, artykul) VALUES(?,?,?)",
                                      (str(p["termin"]).strip()[:80], str(p["wyjasnienie"]).strip()[:600], slug))
                    if slug not in touched:
                        touched.append(slug)
                c.commit()
            set_(postep=round(share * (i + 1) / len(parts), 1))
        if doc:                                             # streszczenia rozdziałów
            with contextlib.closing(db(ctx)) as c:
                rows = c.execute("SELECT * FROM rozdzialy WHERE plik=? ORDER BY nr", (fid,)).fetchall()
            for k, r in enumerate(rows):
                set_(info=f"streszczam rozdział {k + 1}/{len(rows)}")
                d = {}
                with contextlib.suppress(Exception):
                    d = K.summarize_chapter(llm, ctx, STANOWISKO, r["tytul"], r["od"], r["do_"], row["rodzaj"], segs) or {}
                with LOCK, contextlib.closing(db(ctx)) as c:
                    c.execute("UPDATE rozdzialy SET streszczenie=?, dane=? WHERE id=?",
                              (str(d.get("streszczenie") or ""), json.dumps(d, ensure_ascii=False), r["id"]))
                    c.commit()
                set_(postep=round(50 + 15.0 * (k + 1) / max(1, len(rows)), 1))
            set_(info="")
        base = 65.0 if doc else 60.0
        for j, slug in enumerate(touched):
            write_article(ctx, slug)
            set_(postep=round(base + (100 - base) * (j + 1) / len(touched), 1))
        set_(status="gotowe", postep=100, info=f"{len(touched)} haseł w wiki")
        with contextlib.suppress(Exception):
            from . import ksiega
            ksiega.mark_dirty(ctx)                      # 2.49: wspólny podręcznik złoży się od nowa, gdy kolejka się opróżni
    except Exception as e:
        ctx.log.exception(f"Nowa praca: plik {fid}")
        set_(status="blad", info=f"{type(e).__name__}: {str(e)[:300]}")


def next_job(ctx):
    with contextlib.closing(db(ctx)) as c:
        r = c.execute("SELECT id FROM pliki WHERE status IN ('czeka','czytam','podglad','dokladna','transkrypcja','odsiew','opracowanie') "
                      "ORDER BY kolejnosc LIMIT 1").fetchone()
        return r["id"] if r else None


def worker(ctx, stop):
    """Wątek w usłudze Rekrutacja: po kolei opracowuje wgrane pliki (po restarcie wraca do przerwanego)."""
    while not stop.is_set():
        fid = None
        with contextlib.suppress(Exception):
            fid = next_job(ctx)
        if fid:
            process(ctx, fid)
            continue
        with contextlib.suppress(Exception):            # 2.50: poprawki z wątpliwych miejsc / przywrócone fragmenty
            from . import porzadki as PZ
            if PZ.apply_due(ctx):
                continue
        with contextlib.suppress(Exception):            # 2.49: kolejka pusta → ewentualnie składam wspólny podręcznik
            from . import ksiega
            if ksiega.build_if_needed(ctx, stop):
                continue
        stop.wait(20)


def redo_all(ctx, transcription=False, sift=False):
    """2.48.1: opracuj wszystko od nowa (np. po poprawce nazwy banku). transcription=True — także transkrypcję od zera."""
    with LOCK, contextlib.closing(db(ctx)) as c:
        if transcription:
            c.execute("UPDATE pliki SET etap='', zajawka='', status='czeka', postep=0, info='od nowa — z poprawionym słownikiem'")
            c.execute("DELETE FROM rozdzialy")
        else:
            if sift:                                    # 2.50: odsiew i wątpliwości też od nowa (bez ponownej transkrypcji)
                c.execute("UPDATE pliki SET etap='dokladna' WHERE etap='odsiew'")
                c.execute("UPDATE segmenty SET zbedne=0, zbedne_powod=''")
                c.execute("DELETE FROM watpliwosci WHERE status='otwarta'")
            c.execute("UPDATE rozdzialy SET streszczenie='', dane='{}'")
            c.execute("UPDATE pliki SET status='czeka', postep=0, info='opracowuję ponownie' WHERE etap<>''")
        c.execute("DELETE FROM notatki")
        c.execute("DELETE FROM artykuly")
        c.execute("DELETE FROM fts_art")
        c.execute("DELETE FROM pojecia")
        c.execute("DELETE FROM pytania")
        c.execute("DELETE FROM fiszki WHERE pudelko<=1")
        c.commit()
        n = c.execute("SELECT COUNT(*) FROM pliki").fetchone()[0]
    with contextlib.suppress(Exception):
        from . import ksiega
        ksiega.mark_dirty(ctx, full=True)               # wiki od zera → książka też ułożona od nowa
    return n


def resegment_after_edit(ctx, fid):
    """Po ręcznych poprawkach transkrypcji: wiedzę z tego nagrania opracowuję od nowa (bez ponownej transkrypcji)."""
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("UPDATE pliki SET status='czeka', postep=0, info='poprawiona transkrypcja — opracowuję ponownie' WHERE id=?", (fid,))
        c.commit()


# ================================================================ wyszukiwanie i czat

def fts_query(q):
    words = [w for w in re.findall(r"\w{2,}", unicodedata.normalize("NFC", q or "")) if w.lower() not in STOP]
    return " OR ".join(f'"{w}"*' for w in words[:12])


STOP = set("i w z na do to że się jak co czy nie jest o a od po ze dla przez przy jaki jaka jakie mi mnie ten ta te tak".split())


def search(ctx, q, limit=20):
    fq = fts_query(q)
    if not fq:
        return [], []
    with contextlib.closing(db(ctx)) as c:
        arts = c.execute("SELECT slug, tytul, snippet(fts_art, 2, '<mark>', '</mark>', '…', 24) s FROM fts_art WHERE fts_art MATCH ? "
                         "ORDER BY bm25(fts_art, 0, 6.0, 1.0) LIMIT ?", (fq, limit)).fetchall()
        segs = c.execute("SELECT f.plik, f.od, snippet(fts_seg, 2, '<mark>', '</mark>', '…', 24) s, p.nazwa, p.rodzaj FROM fts_seg f "
                         "JOIN pliki p ON p.id=f.plik WHERE fts_seg MATCH ? ORDER BY bm25(fts_seg) LIMIT ?", (fq, limit)).fetchall()
    return [dict(r) for r in arts], [dict(r) for r in segs]


def context_for(ctx, question, slug=None, budget=9000):
    """Źródła do odpowiedzi: hasło (jeśli otwarte) + trafienia z wiki + fragmenty transkrypcji z okolicą."""
    srcs = []
    with contextlib.closing(db(ctx)) as c:
        if slug:
            a = c.execute("SELECT * FROM artykuly WHERE slug=?", (slug,)).fetchone()
            if a and a["tresc"]:
                srcs.append({"typ": "wiki", "slug": a["slug"], "tytul": a["tytul"], "tekst": strip_markers(a["tresc"])[:4000]})
        fq = fts_query(question)
        if fq:
            for r in c.execute("SELECT slug FROM fts_art WHERE fts_art MATCH ? ORDER BY bm25(fts_art, 0, 6.0, 1.0) LIMIT 3", (fq,)):
                if not any(s.get("slug") == r["slug"] for s in srcs):
                    a = c.execute("SELECT * FROM artykuly WHERE slug=?", (r["slug"],)).fetchone()
                    srcs.append({"typ": "wiki", "slug": a["slug"], "tytul": a["tytul"], "tekst": strip_markers(a["tresc"])[:2500]})
            for r in c.execute("SELECT plik, od FROM fts_seg WHERE fts_seg MATCH ? ORDER BY bm25(fts_seg) LIMIT 6", (fq,)):
                p = c.execute("SELECT nazwa, rodzaj FROM pliki WHERE id=?", (r["plik"],)).fetchone()
                lo, hi = (float(r["od"]) - 40, float(r["od"]) + 60) if p["rodzaj"] == "nagranie" else (float(r["od"]), float(r["od"]))
                near = c.execute("SELECT od, tekst FROM segmenty WHERE plik=? AND od BETWEEN ? AND ? AND zbedne=0 ORDER BY nr",
                                 (r["plik"], lo, hi)).fetchall()
                text = " ".join(x["tekst"] for x in near)[:1500]
                srcs.append({"typ": "nagranie", "plik": r["plik"], "od": float(r["od"]), "tytul": f"{p['nazwa']} @ {mmss(r['od'], p['rodzaj'])}",
                             "tekst": text})
    out, used = [], 0
    for s in srcs:
        if used + len(s["tekst"]) > budget:
            continue
        out.append(s)
        used += len(s["tekst"])
    return out


CHAT_SYSTEM = ("Jesteś Sebastianem — prywatnym asystentem Agi w jej nowej pracy ({stanowisko}). Odpowiadasz po polsku, ciepło i "
               "PROSTYM językiem, krótko i konkretnie. Opierasz się WYŁĄCZNIE na źródłach poniżej (wiki i transkrypcje jej szkoleń). "
               "Przy każdej informacji wskaż źródło w formie [Ź1], [Ź2]. Jeśli źródła nie wystarczą — powiedz to wprost i podpowiedz, "
               "o co dopytać na szkoleniu lub u przełożonego. Nie wymyślaj procedur. Jeśli Aga pyta, czy coś dobrze zostało "
               "przepisane — porównaj z fragmentem transkrypcji i wskaż miejsce w nagraniu do odsłuchania.")


def answer(ctx, question, slug=None, thread="ogolny"):
    srcs = context_for(ctx, question, slug)
    with contextlib.closing(db(ctx)) as c:
        hist = c.execute("SELECT rola, tekst FROM czat WHERE watek=? ORDER BY id DESC LIMIT 6", (thread,)).fetchall()[::-1]
    convo = "\n".join(f"{'Aga' if h['rola'] == 'aga' else 'Sebastian'}: {h['tekst'][:600]}" for h in hist)
    blocks = "\n\n".join(f"[Ź{i}] {s['tytul']}\n{s['tekst']}" for i, s in enumerate(srcs, 1)) or "(brak źródeł — nic nie pasuje)"
    prompt = f"ŹRÓDŁA:\n{blocks}\n\nDOTYCHCZASOWA ROZMOWA:\n{convo or '(początek)'}\n\nPYTANIE AGI: {question}"
    text = llm(ctx, prompt, system=CHAT_SYSTEM.format(stanowisko=STANOWISKO), max_tokens=1200, temperature=0.3)
    used = [dict(s, nr=i) for i, s in enumerate(srcs, 1) if f"[Ź{i}]" in text] or [dict(s, nr=i) for i, s in enumerate(srcs, 1)][:3]
    slim = [{k: s.get(k) for k in ("nr", "typ", "slug", "plik", "od", "tytul")} for s in used]
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("INSERT INTO czat(watek, rola, tekst, czas) VALUES(?,?,?,?)", (thread, "aga", question[:2000], now(ctx)))
        c.execute("INSERT INTO czat(watek, rola, tekst, zrodla, czas) VALUES(?,?,?,?,?)",
                  (thread, "seba", text, json.dumps(slim, ensure_ascii=False), now(ctx)))
        c.commit()
    return text, slim


# ================================================================ scenki (rozmowa z „klientem”)

SCENE_SYSTEM = ("Grasz KLIENTA FIRMOWEGO dzwoniącego na infolinię Banku Pekao S.A. dla firm. Rola: {klient}. Sytuacja: {sytuacja}. "
                "Mów naturalnie, krótko (1–3 zdania), jak prawdziwy klient: czasem zdenerwowany, czasem niepewny, nie znasz "
                "bankowych nazw. NIE podpowiadaj rozwiązania i nie wychodź z roli. Gdy konsultantka (Aga) rozwiąże problem — "
                "podziękuj i zakończ.")
SCENE_EVAL = """Oceń, jak Aga (konsultantka infolinii Banku Pekao S.A. dla firm) poprowadziła rozmowę. Scenka: {sytuacja}.
Wzorcowe kroki (z materiałów szkoleniowych): {kroki}
Wiedza z wiki: {wiki}
Rozmowa:
{rozmowa}

Zwróć JSON: {{"ocena": 1-5, "dobrze": ["co zrobiła dobrze"], "popraw": ["co poprawić — konkretnie"],
"wzorcowa_odpowiedz": "jak mogłaby brzmieć dobra odpowiedź (2–5 zdań)", "do_powtorki": ["tematy z wiki do powtórki"]}}
Oceniaj życzliwie, ale rzetelnie. Nie wymyślaj procedur spoza materiałów."""


def scene_reply(ctx, sid, aga_text=None):
    with contextlib.closing(db(ctx)) as c:
        q = c.execute("SELECT * FROM pytania WHERE id=? AND rodzaj='scenka'", (sid,)).fetchone()
        d = json.loads(q["dane"])
        th = f"scenka:{sid}"
        hist = c.execute("SELECT rola, tekst FROM czat WHERE watek=? ORDER BY id", (th,)).fetchall()
    if not hist:
        with LOCK, contextlib.closing(db(ctx)) as c:
            c.execute("INSERT INTO czat(watek, rola, tekst, czas) VALUES(?,?,?,?)", (th, "klient", d.get("pierwsze_zdanie") or "Dzień dobry…", now(ctx)))
            c.commit()
        if not aga_text:
            return
        hist = [{"rola": "klient", "tekst": d.get("pierwsze_zdanie") or ""}]
    convo = "\n".join(f"{'Konsultantka' if h['rola'] == 'aga' else 'Klient'}: {h['tekst']}" for h in hist)
    convo += f"\nKonsultantka: {aga_text}\nKlient:"
    reply = llm(ctx, convo, system=SCENE_SYSTEM.format(klient=d.get("klient", "klient firmowy"), sytuacja=d.get("sytuacja", "")),
                max_tokens=250, temperature=0.6)
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("INSERT INTO czat(watek, rola, tekst, czas) VALUES(?,?,?,?)", (th, "aga", aga_text[:2000], now(ctx)))
        c.execute("INSERT INTO czat(watek, rola, tekst, czas) VALUES(?,?,?,?)", (th, "klient", reply.strip().strip('"'), now(ctx)))
        c.commit()


def scene_eval(ctx, sid):
    with contextlib.closing(db(ctx)) as c:
        q = c.execute("SELECT * FROM pytania WHERE id=?", (sid,)).fetchone()
        d = json.loads(q["dane"])
        a = c.execute("SELECT tresc FROM artykuly WHERE slug=?", (q["artykul"],)).fetchone()
        hist = c.execute("SELECT rola, tekst FROM czat WHERE watek=? ORDER BY id", (f"scenka:{sid}",)).fetchall()
    convo = "\n".join(f"{'Aga' if h['rola'] == 'aga' else 'Klient'}: {h['tekst']}" for h in hist)
    return llm(ctx, SCENE_EVAL.format(sytuacja=d.get("sytuacja", ""), kroki=json.dumps(d.get("dobre_kroki") or [], ensure_ascii=False),
                                      wiki=(a["tresc"] if a else "")[:5000], rozmowa=convo), as_json=True, max_tokens=1200)


def scene_reset(ctx, sid):
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("DELETE FROM czat WHERE watek=?", (f"scenka:{sid}",))
        c.commit()


# ================================================================ fiszki (pudełka Leitnera) i postęp

BOX_DAYS = {1: 0, 2: 1, 3: 3, 4: 7, 5: 16}


def _answers(c):
    r = c.execute("SELECT v FROM np_licznik WHERE k='fiszki'").fetchone()
    return int(r["v"]) if r else 0


def cards_due(ctx, limit=20):
    """Fiszki na dziś w losowej kolejności (w obrębie pudełka). Fiszka „jeszcze nie” czeka, aż Aga odpowie na kilka innych;
    gdy innych już nie ma, wraca od razu (żeby nauka się nie zacinała)."""
    today = dt.date.today().isoformat()
    with contextlib.closing(db(ctx)) as c:
        n = _answers(c)
        rows = [dict(r) for r in c.execute("SELECT * FROM fiszki WHERE (nastepna='' OR nastepna<=?) AND wroc_po<=? "
                                           "ORDER BY pudelko, random() LIMIT ?", (today, n, limit))]
        if len(rows) < limit:
            rows += [dict(r) for r in c.execute("SELECT * FROM fiszki WHERE (nastepna='' OR nastepna<=?) AND wroc_po>? "
                                                "ORDER BY wroc_po, random() LIMIT ?", (today, n, limit - len(rows)))]
        return rows


def cards_left(ctx):
    today = dt.date.today().isoformat()
    with contextlib.closing(db(ctx)) as c:
        return c.execute("SELECT COUNT(*) FROM fiszki WHERE nastepna='' OR nastepna<=?", (today,)).fetchone()[0]


def card_answer(ctx, cid, knew):
    gap = int(ctx.settings().get("praca_fiszki_odstep", 5) or 5)
    with LOCK, contextlib.closing(db(ctx)) as c:
        r = c.execute("SELECT pudelko FROM fiszki WHERE id=?", (cid,)).fetchone()
        if not r:
            return
        n = _answers(c) + 1
        c.execute("INSERT INTO np_licznik(k, v) VALUES('fiszki', ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (n,))
        box = min(5, (r["pudelko"] or 1) + 1) if knew else 1
        nxt = (dt.date.today() + dt.timedelta(days=BOX_DAYS[box])).isoformat() if knew else ""
        c.execute("UPDATE fiszki SET pudelko=?, nastepna=?, wroc_po=? WHERE id=?", (box, nxt, 0 if knew else n + gap, cid))
        c.commit()


WYJASNIJ_PROMPT = """Fiszka do nauki dla Agi — {stanowisko}.
PYTANIE: {przod}
ODPOWIEDŹ: {tyl}

Wyjaśnij Adze, DLACZEGO odpowiedź jest właśnie taka — po polsku, prosto i ciepło, na „Ty”:
- skąd to wynika i jak to działa (sens, nie tylko regułka),
- jak to wygląda w praktyce, gdy dzwoni klient firmowy,
- z czym łatwo to pomylić i jak to odróżnić,
- jeśli dotyczy procedury — kroki dokładnie jak w materiale.
3–8 zdań, w razie potrzeby krótka lista. Tylko na podstawie materiału poniżej; czego w nim nie ma, nie zmyślaj
(napisz wtedy, że w materiałach nie ma więcej szczegółów). Bez emoji.
Zwróć JSON: {{"wyjasnienie": "tekst (Markdown)", "zapamietaj": "jedno krótkie zdanie do zapamiętania"}}

MATERIAŁ (hasło „{tytul}”):
{material}
"""
_EXPLAINING = set()


def card_explain(ctx, cid, force=False):
    """Wyjaśnienie odpowiedzi na fiszkę — lokalny model, zapisywane przy fiszce (drugi raz od razu)."""
    with contextlib.closing(db(ctx)) as c:
        f = c.execute("SELECT * FROM fiszki WHERE id=?", (cid,)).fetchone()
        if not f:
            raise KeyError(cid)
        if f["wyjasnienie"] and not force:
            return f["wyjasnienie"]
        a = c.execute("SELECT tytul, tresc FROM artykuly WHERE slug=?", (f["artykul"],)).fetchone()
    res = llm(ctx, WYJASNIJ_PROMPT.format(stanowisko=STANOWISKO, przod=f["przod"], tyl=f["tyl"], tytul=a["tytul"] if a else "—",
                                          material=strip_markers(a["tresc"] if a else "")[:7000] or "(brak hasła)"),
              as_json=True, max_tokens=1200, temperature=0.3)
    text = str(res.get("wyjasnienie") or "").strip()
    if not text:
        raise RuntimeError("Model nie zwrócił wyjaśnienia — spróbuj jeszcze raz.")
    if str(res.get("zapamietaj") or "").strip():
        text += "\n\n**Zapamiętaj:** " + str(res["zapamietaj"]).strip()
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("UPDATE fiszki SET wyjasnienie=? WHERE id=?", (text, cid))
        c.commit()
    return text


def prefetch_explanation(ctx, cid):
    """Gdy fiszka jest na ekranie, Sebastian w tle przygotowuje wyjaśnienie — żeby po kliknięciu było od razu."""
    if cid in _EXPLAINING or not ctx.settings().get("praca_fiszki_wyjasnienia_z_gory", True):
        return
    _EXPLAINING.add(cid)

    def run():
        try:
            card_explain(ctx, cid)
        except Exception:
            pass
        finally:
            _EXPLAINING.discard(cid)
    threading.Thread(target=run, name="fiszka-wyjasnienie", daemon=True).start()


def mark_read(ctx, slug):
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("INSERT INTO postep(artykul, przeczytane) VALUES(?,?) ON CONFLICT(artykul) DO UPDATE SET przeczytane=excluded.przeczytane",
                  (slug, now(ctx)))
        c.commit()


def quiz_result(ctx, slug, good, total):
    with LOCK, contextlib.closing(db(ctx)) as c:
        c.execute("INSERT INTO postep(artykul, quiz_dobrze, quiz_razem) VALUES(?,?,?) ON CONFLICT(artykul) DO UPDATE SET "
                  "quiz_dobrze=excluded.quiz_dobrze, quiz_razem=excluded.quiz_razem", (slug, good, total))
        c.commit()


def course(ctx, fid=None):
    """Kolejność kursu: tak, jak tematy pojawiały się na szkoleniach. fid — tylko hasła z jednej książki/nagrania (w jej kolejności)."""
    with contextlib.closing(db(ctx)) as c:
        if fid:
            return [dict(r) for r in c.execute(
                "SELECT a.slug, a.tytul, a.streszczenie, a.gotowy, p.przeczytane, p.quiz_dobrze, p.quiz_razem, MIN(n.od) od "
                "FROM notatki n JOIN artykuly a ON a.slug=n.artykul LEFT JOIN postep p ON p.artykul=a.slug "
                "WHERE n.plik=? AND a.gotowy=1 GROUP BY a.slug ORDER BY od", (fid,))]
        return [dict(r) for r in c.execute("SELECT a.slug, a.tytul, a.streszczenie, a.gotowy, p.przeczytane, p.quiz_dobrze, p.quiz_razem "
                                           "FROM artykuly a LEFT JOIN postep p ON p.artykul=a.slug WHERE a.gotowy=1 ORDER BY a.kolejnosc")]


# ================================================================ Markdown → HTML (z linkami [[…]])

def md_html(md, titles):
    """Prosty Markdown (##, listy, **, *) + [[Tytuł]] → link do hasła. Tekst z modelu jest escapowany."""
    by_norm = {norm_title(t): s for s, t in titles.items()}

    def inline(t):
        t = H.escape(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", t)

        def link(m):
            name = H.unescape(m.group(1)).strip()
            slug = by_norm.get(norm_title(name))
            if slug:
                return f'<a class="wl" href="/praca/wiki/{slug}">{H.escape(name)}</a>'
            return f'<span class="wl-brak" title="Takiego hasła jeszcze nie ma">{H.escape(name)}</span>'
        t = re.sub(r"\[\[(.+?)\]\]", link, t)
        t = t.replace("⚠ do sprawdzenia w nagraniu", '<span class="niepewne">⚠ do sprawdzenia w nagraniu</span>')
        t = MARKER.sub(lambda m: f' <a class="watpl" href="/praca/watpliwosc/{m.group(1)}" title="Niepewne miejsce w źródle — '
                       f'kliknij, odsłuchaj i wyjaśnij">⚠ do sprawdzenia</a>', t)
        return t
    out, lst = [], None
    for line in str(md or "").splitlines():
        s = line.rstrip()
        m_ol, m_ul = re.match(r"^\s*\d+[.)]\s+(.*)", s), re.match(r"^\s*[-*•]\s+(.*)", s)
        if m_ol or m_ul:
            kind = "ol" if m_ol else "ul"
            if lst != kind:
                if lst:
                    out.append(f"</{lst}>")
                out.append(f"<{kind}>")
                lst = kind
            out.append(f"<li>{inline((m_ol or m_ul).group(1))}</li>")
            continue
        if lst:
            out.append(f"</{lst}>")
            lst = None
        if not s.strip():
            continue
        h = re.match(r"^(#{1,4})\s+(.*)", s)
        if h:
            lvl = min(4, len(h.group(1)) + 1)
            out.append(f"<h{lvl}>{inline(h.group(2))}</h{lvl}>")
        else:
            out.append(f"<p>{inline(s.strip())}</p>")
    if lst:
        out.append(f"</{lst}>")
    return "\n".join(out)


# ================================================================ podręcznik PDF

def handbook_pdf(ctx, dest, slugs=None, title="Mój podręcznik", subtitle=""):
    """PDF: strona tytułowa, spis treści, hasła w kolejności kursu, po każdym „Sprawdź się” i scenki, na końcu słowniczek
    i odpowiedzi. Montserrat z dodatku (polskie znaki)."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer
    from . import dokumenty as DK
    reg, bold, ital, _light = DK.fonts() if hasattr(DK, "fonts") else ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica")
    bordo, gold = colors.HexColor("#7b1e2e"), colors.HexColor("#b8934a")
    st = {"t": ParagraphStyle("t", fontName=bold, fontSize=26, leading=32, textColor=bordo, alignment=TA_CENTER),
          "st": ParagraphStyle("st", fontName=reg, fontSize=12, leading=17, alignment=TA_CENTER, textColor=colors.HexColor("#555")),
          "h1": ParagraphStyle("h1", fontName=bold, fontSize=18, leading=23, textColor=bordo, spaceBefore=4, spaceAfter=8),
          "h2": ParagraphStyle("h2", fontName=bold, fontSize=13, leading=17, textColor=colors.HexColor("#23201c"), spaceBefore=10, spaceAfter=4),
          "p": ParagraphStyle("p", fontName=reg, fontSize=10.5, leading=15.5, spaceAfter=5),
          "li": ParagraphStyle("li", fontName=reg, fontSize=10.5, leading=15, leftIndent=12, spaceAfter=2),
          "sm": ParagraphStyle("sm", fontName=ital, fontSize=9, leading=12, textColor=colors.HexColor("#6e665d")),
          "q": ParagraphStyle("q", fontName=bold, fontSize=10.5, leading=15, spaceBefore=6)}

    def para(t, style="p"):
        t = H.escape(str(t))
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"\[\[(.+?)\]\]", r"<i>\1</i>", t)
        return Paragraph(t, st[style])

    def md_flow(md):
        out = []
        for line in str(md or "").splitlines():
            s = line.strip()
            if not s:
                continue
            h = re.match(r"^#{1,4}\s+(.*)", s)
            li = re.match(r"^(\d+[.)]|[-*•])\s+(.*)", s)
            if h:
                out.append(para(h.group(1), "h2"))
            elif li:
                mark = li.group(1) if li.group(1)[0].isdigit() else "•"
                out.append(para(f"{mark} {li.group(2)}", "li"))
            else:
                out.append(para(s))
        return out
    with contextlib.closing(db(ctx)) as c:
        arts = [dict(r) for r in c.execute("SELECT * FROM artykuly WHERE gotowy=1 ORDER BY kolejnosc")]
        if slugs:                                       # 2.48.2: w podanej kolejności (np. kolejność książki)
            pos = {sl: i for i, sl in enumerate(slugs)}
            arts = sorted([a for a in arts if a["slug"] in pos], key=lambda a: pos[a["slug"]])
        qs = {}
        for r in c.execute("SELECT * FROM pytania"):
            qs.setdefault(r["artykul"], []).append(dict(r))
        terms = [dict(r) for r in c.execute("SELECT * FROM pojecia ORDER BY termin COLLATE NOCASE")]

    def page(canv, doc):
        canv.saveState()
        canv.setFont(reg, 8)
        canv.setFillColor(colors.HexColor("#8a8179"))
        canv.drawString(18 * mm, 10 * mm, "POUFNE — materiał prywatny Agi do nauki. Nie udostępniać.")
        canv.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{doc.page}")
        canv.setStrokeColor(gold)
        canv.line(18 * mm, A4[1] - 12 * mm, A4[0] - 18 * mm, A4[1] - 12 * mm)
        canv.restoreState()
    story = [Spacer(1, 70 * mm), para(title, "t"), Spacer(1, 6 * mm)] + ([para(subtitle, "st"), Spacer(1, 4 * mm)] if subtitle else []) + [
             para("Inspektor w contact center dla klientów firmowych · Bank Pekao S.A.", "st"), Spacer(1, 4 * mm),
             para(f"Opracowane przez Sebastiana z Twoich szkoleń · {dt.date.today():%d.%m.%Y}", "st"), Spacer(1, 30 * mm),
             para("Wszystko prostym językiem. Procedury — krok po kroku, tak jak na szkoleniu. "
                  "Po każdym rozdziale: „Sprawdź się” i scenki z klientem do przećwiczenia.", "st"), PageBreak(),
             para("Spis treści", "h1")]
    for i, a in enumerate(arts, 1):
        story.append(para(f"{i}. {a['tytul']}", "li"))
    story.append(PageBreak())
    answers = []
    for i, a in enumerate(arts, 1):
        story.append(para(f"{i}. {a['tytul']}", "h1"))
        story += md_flow(strip_markers(a["tresc"]))
        quiz = [json.loads(q["dane"]) for q in qs.get(a["slug"], []) if q["rodzaj"] == "quiz"]
        scenes = [json.loads(q["dane"]) for q in qs.get(a["slug"], []) if q["rodzaj"] == "scenka"]
        if quiz:
            story.append(para("Sprawdź się", "h2"))
            for n, q in enumerate(quiz, 1):
                block = [para(f"{i}.{n}. {q.get('pytanie')}", "q")]
                for k, opt in enumerate(q.get("odpowiedzi") or []):
                    block.append(para(f"{'ABCD'[k] if k < 4 else k + 1}) {opt}", "li"))
                story.append(KeepTogether(block))
                good = q.get("dobra", 0)
                with contextlib.suppress(Exception):
                    answers.append(f"{i}.{n}: {'ABCD'[int(good)]} — {q.get('wyjasnienie', '')}")
        if scenes:
            story.append(para("Scenki z klientem", "h2"))
            for s in scenes:
                block = [para(f"{s.get('tytul') or 'Scenka'} — dzwoni: {s.get('klient', '')}", "q"), para(s.get("sytuacja", "")),
                         para(f"Klient: „{s.get('pierwsze_zdanie', '')}”", "sm"), para("Jak to poprowadzić:", "p")]
                block += [para(f"• {k}", "li") for k in s.get("dobre_kroki") or []]
                story.append(KeepTogether(block))
        story.append(PageBreak())
    if terms:
        story.append(para("Słowniczek", "h1"))
        for t in terms:
            story.append(para(f"**{t['termin']}** — {t['wyjasnienie']}"))
        story.append(PageBreak())
    if answers:
        story.append(para("Odpowiedzi do „Sprawdź się”", "h1"))
        story += [para(x, "li") for x in answers]
    doc = SimpleDocTemplate(str(dest), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title="Mój podręcznik — nowa praca", author="Sebastian")
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return dest
