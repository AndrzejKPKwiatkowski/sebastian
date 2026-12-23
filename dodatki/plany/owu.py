"""Najświeższe OWU i dokumenty wymagane prawem — pobierane ze stron towarzystw do biblioteki dokumentów (owu/<produkt>, inne/<produkt>).
Źródła: bezpośrednie PDF-y (kod dokumentu w nazwie) i strony z dokumentami, na których szukam linków do PDF pasujących do wzorca.
Pobrany plik musi być PDF-em; poprzednia wersja z tego samego źródła jest zastępowana. Raz w tygodniu sam + przycisk w panelu."""
import contextlib, datetime as dt, html, json, re, time, urllib.parse, urllib.request
from pathlib import Path

from . import maile as ML

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
# produkt: lista (kategoria, rodzaj, adres, wzorzec linku — tylko dla stron)
ZRODLA = {
    "vienna_kpp": [
        ("owu", "pdf", "https://viennalife.pl/wp-content/uploads/M1X-OWU-1024.pdf", ""),
        ("inne", "pdf", "https://viennalife.pl/wp-content/uploads/KID-M1X-1024.pdf", ""),
        ("inne", "pdf", "https://viennalife.pl/wp-content/uploads/KID-ULR-1024.pdf", ""),
        ("inne", "pdf", "https://viennalife.pl/wp-content/uploads/UKP-M1X-1024-1.pdf", ""),
    ],
    "vienna": [
        ("owu", "pdf", "https://viennalife.pl/wp-content/uploads/VNZ-OWU-0625.pdf", ""),
        ("owu", "pdf", "https://viennalife.pl/wp-content/uploads/ALL-OWDU-0625.pdf", ""),
        ("inne", "strona", "https://viennalife.pl/vie-na-zycie/", r"(?i)(karta|KID|ZAL|VNZ).*\.pdf"),
    ],
    "warta": [
        ("owu", "strona", "https://www.warta.pl/ubezpieczenia/zycie/warta-ochrona/", r"(?i)ochron.*owu.*\.pdf|owu.*ochron.*\.pdf"),
        ("inne", "strona", "https://www.warta.pl/ubezpieczenia/zycie/warta-ochrona/", r"(?i)(karta[_ -]?produktu|kp1).*\.pdf"),
    ],
    "simplea": [
        ("owu", "strona", "https://www.simplea.pl/dokumenty", r"(?i)(owu|warunki).*\.pdf"),
        ("inne", "strona", "https://www.simplea.pl/dokumenty", r"(?i)(karta|kid|informacja).*\.pdf"),
    ],
    "leadenhall": [
        ("owu", "strona", "https://leadenhall.pl/dokumenty", r"(?i)(squarelife|zycie|życie|owu|warunki).*\.pdf"),
    ],
    "conseq": [
        ("inne", "strona", "https://www.conseq.pl/dokumenty", r"(?i)(kid|prospekt|tabela[_ -]?opłat|tabela[_ -]?oplat).*\.pdf"),
    ],
}


def sources(ctx):
    """Źródła domyślne + dopisane w panelu (dokumenty/zrodla.json: {produkt: [[kategoria, rodzaj, adres, wzorzec], …]})."""
    out = {k: list(v) for k, v in ZRODLA.items()}
    with contextlib.suppress(Exception):
        extra = json.loads((ML.library(ctx) / "zrodla.json").read_text(encoding="utf-8"))
        for prod, rows in extra.items():
            if prod in ML.PRODUKTY:
                out.setdefault(prod, [])
                out[prod] += [tuple(r) for r in rows if isinstance(r, list) and len(r) == 4]
    return out


def add_source(ctx, produkt, kategoria, url, wzorzec=""):
    if produkt not in ML.PRODUKTY or kategoria not in ML.KATEGORIE or not re.match(r"https?://", url or ""):
        raise ValueError("podaj produkt, kategorię i adres zaczynający się od https://")
    p = ML.library(ctx) / "zrodla.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    with contextlib.suppress(Exception):
        data = json.loads(p.read_text(encoding="utf-8"))
    kind = "pdf" if url.lower().split("?")[0].endswith(".pdf") else "strona"
    data.setdefault(produkt, []).append([kategoria, kind, url.strip(), wzorzec.strip() or r"(?i)\.pdf"])
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def fetch(url, timeout=60, opener=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with (opener or urllib.request.urlopen)(req, timeout=timeout) as r:
        return r.read(60 * 1024 * 1024)


def links(page_html, base, pattern):
    found = []
    for m in re.finditer(r"""href\s*=\s*["']([^"']+)["']""", page_html, re.I):
        url = urllib.parse.urljoin(base, html.unescape(m.group(1)))
        name = urllib.parse.unquote(url.split("?")[0].rsplit("/", 1)[-1])
        if url.lower().split("?")[0].endswith(".pdf") and re.search(pattern, name):
            if url not in found:
                found.append(url)
    return found[:8]


def manifest(ctx):
    p = ML.library(ctx) / "pobrane.json"
    with contextlib.suppress(Exception):
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def save_manifest(ctx, m):
    p = ML.library(ctx) / "pobrane.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def update(ctx, log=print, opener=None, only=None):
    """Pobiera dokumenty ze wszystkich źródeł. Zwraca {"pobrane": n, "bez_zmian": n, "bledy": [..]}."""
    m = manifest(ctx)
    res = {"pobrane": 0, "bez_zmian": 0, "bledy": []}
    for prod, rows in sources(ctx).items():
        if only and prod != only:
            continue
        for kat, kind, url, pattern in rows:
            try:
                urls = [url]
                if kind == "strona":
                    page = fetch(url, opener=opener).decode("utf-8", errors="ignore")
                    urls = links(page, url, pattern or r"(?i)\.pdf")
                    if not urls:
                        raise ValueError("na stronie nie ma pasujących PDF-ów")
                for u in urls:
                    data = fetch(u, opener=opener)
                    if not data.startswith(b"%PDF"):
                        raise ValueError(f"{u} — to nie jest PDF")
                    name = urllib.parse.unquote(u.split("?")[0].rsplit("/", 1)[-1]) or "dokument.pdf"
                    key = f"{prod}|{kat}|{u}"
                    old = m.get(key) or {}
                    import hashlib
                    sha = hashlib.sha1(data).hexdigest()
                    if old.get("sha") == sha and (ML.library(ctx) / kat / prod / old.get("plik", "")).is_file():
                        res["bez_zmian"] += 1
                        continue
                    if old.get("plik") and old["plik"] != name:
                        ML.lib_remove(ctx, kat, prod, old["plik"])
                    saved = ML.lib_add(ctx, kat, prod, name, data)
                    m[key] = {"plik": saved, "sha": sha, "kiedy": dt.datetime.now().isoformat(timespec="seconds"), "zrodlo": url}
                    res["pobrane"] += 1
                    log(f"✓ {ML.PRODUKTY[prod]} / {ML.KATEGORIE[kat]}: {saved}")
            except Exception as e:
                res["bledy"].append(f"{ML.PRODUKTY.get(prod, prod)}: {url} — {str(e)[:160]}")
                log(f"✗ {ML.PRODUKTY.get(prod, prod)}: {url} — {str(e)[:160]}")
    m["_ostatnio"] = dt.datetime.now().isoformat(timespec="seconds")
    m["_bledy"] = res["bledy"]
    save_manifest(ctx, m)
    return res


def due(ctx, days=7):
    last = manifest(ctx).get("_ostatnio")
    if not last:
        return True
    with contextlib.suppress(Exception):
        return dt.datetime.now() - dt.datetime.fromisoformat(last) > dt.timedelta(days=days)
    return True
