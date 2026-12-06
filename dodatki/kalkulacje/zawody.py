"""Dopasowanie zawodu wpisanego przez planera do listy zawodów towarzystwa (Sebastian 2.45.4).

Towarzystwa zmieniają swoje listy, więc nie trzymamy tabel na sztywno: Sebastian pobiera aktualną listę z portalu,
wybiera kilkudziesięciu kandydatów podobnych do tego, co wpisał planer, i prosi LOKALNY model, żeby wskazał najbliższy.
Do modelu idzie tylko nazwa zawodu i lista nazw z portalu — bez danych klienta. Odpowiedź modelu musi być kodem z tej listy;
inaczej (albo gdy modelu nie ma) Sebastian dopasowuje regułami. Wynik trafia do pamięci podręcznej (per towarzystwo),
a pamięć sama się unieważnia, gdy kod zniknie z listy towarzystwa.
"""
import contextlib
import difflib
import json
import re

from . import rdzen as R

ILE_KANDYDATOW = 40


def norm(x):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", R.plain(x).replace("_", " "))).strip()


def kandydaci(zawod, codes, n=ILE_KANDYDATOW):
    """Najbardziej podobne pozycje listy: wspólne rdzenie słów (odmiana: „biurowy” ~ „biurowej”) + podobieństwo napisów."""
    z = norm(zawod)
    stems = {w[:5] for w in z.split() if len(w) >= 3}

    def score(code):
        lab = norm(codes[code])
        words = lab.split()
        hit = sum(any(x.startswith(s) for x in words) for s in stems)
        return (hit, difflib.SequenceMatcher(None, z, lab).ratio())
    return sorted(codes, key=score, reverse=True)[:n]


def _prompt(towarzystwo, zawod, codes, cands):
    lines = "\n".join(f"- {c}: {codes[c]}" for c in cands)
    return (f"Planer finansowy wpisał zawód klienta: „{zawod}”.\n"
            f"Z listy zawodów towarzystwa {towarzystwo} wybierz JEDEN kod, który najlepiej opisuje ten zawód "
            "(ta sama praca; przy wątpliwości — najbliższa praca o podobnym ryzyku, np. biurowa do biurowej).\n"
            "Lista (kod: nazwa):\n" + lines + "\n\n"
            'Odpowiedz wyłącznie JSON-em: {"kod": "<kod z listy>", "pewnosc": "wysoka|srednia|niska"}')


def _cache(ctx):
    if ctx is None:
        return None, {}
    with contextlib.suppress(Exception):
        p = ctx.folder() / "zawody_dopasowane.json"
        return p, (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {})
    return None, {}


def dopasuj(ctx, towarzystwo, zawod, codes, rules=None, log=None):
    """→ (kod | "", skąd): skąd ∈ {"lista", "pamięć", "model (…)", "reguły", ""}.
    codes = {kod: nazwa}; rules(zawod, codes) → (kod, czy_dopasowany) — zapasowe dopasowanie bez modelu."""
    z = norm(zawod)
    if not z or not codes:
        return "", ""
    for c, lab in codes.items():                                          # ta sama nazwa — bez pytania modelu
        if norm(lab) == z or norm(c) == z:
            return c, "lista"
    path, mem = _cache(ctx)
    key = f"{towarzystwo}|{z}"
    if mem.get(key) in codes:
        return mem[key], "pamięć"
    cands = kandydaci(zawod, codes)
    kod, skad = "", ""
    if ctx is not None and hasattr(ctx, "ask"):
        try:
            ans = ctx.ask(_prompt(towarzystwo, zawod, codes, cands), as_json=True, max_tokens=120, temperature=0.0) or {}
            k = str(ans.get("kod") or "").strip().strip('"') if isinstance(ans, dict) else ""
            if k in codes:
                kod, skad = k, f"model ({ans.get('pewnosc') or '?'})"
            elif log:
                log(f"{towarzystwo}: model podał „{k[:40]}”, którego nie ma na liście — dopasowuję regułami")
        except Exception as e:                                             # brak modelu / uprawnienia — reguły
            if log:
                log(f"{towarzystwo}: model niedostępny ({type(e).__name__}) — dopasowuję regułami")
    if not kod and rules:
        k, ok = rules(zawod, codes)
        if ok and k in codes:
            kod, skad = k, "reguły"
    if kod and path is not None:
        mem[key] = kod
        with contextlib.suppress(Exception):
            path.write_text(json.dumps(mem, ensure_ascii=False, indent=1), encoding="utf-8")
    return kod, skad


def warta_lista(raw_list):
    """Odpowiedzi słownika PROFESSION Warty → {kod (P33, D22…): nazwa}, {kod: klasa}."""
    codes, klasy = {}, {}

    def walk(o):
        if isinstance(o, dict):
            kod = next((v for v in o.values() if isinstance(v, str) and re.fullmatch(r"[A-Z]{1,2}\d{1,4}", v)), None)
            if kod:
                nazwa = next((v for k, v in o.items() if isinstance(v, str) and v != kod and re.search(r"[a-ząćęłńóśźż]{3}", v, re.I)
                              and not re.search(r"klas|class", k, re.I)), kod)
                codes.setdefault(kod, nazwa)
                kl = next((str(v) for k, v in o.items() if re.search(r"klas|class", k, re.I) and re.fullmatch(r"\d", str(v))), None)
                if kl:
                    klasy.setdefault(kod, kl)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for raw in raw_list:
        try:
            walk(json.loads(raw))
        except Exception:                          # ucięty albo nietypowy JSON — każdy płaski obiekt z kodem P… osobno (2.45.6)
            for m in re.finditer(r"\{[^{}]*\"[A-Z]{1,2}\d{1,4}\"[^{}]*\}", raw or ""):
                with contextlib.suppress(Exception):
                    walk(json.loads(m.group(0)))
    return codes, klasy


def warta_szukaj(zawod):
    """Hasła do słownika Warty: cała nazwa i rdzenie słów (słownik szuka po fragmencie)."""
    z = norm(zawod)
    out = [zawod.strip()] + [w[:5] for w in z.split() if len(w) >= 4]
    return list(dict.fromkeys(x for x in out if x))[:4]
