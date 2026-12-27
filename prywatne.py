"""Dane prywatne właściciela (2.57.0) — wyłącznie w data/prywatne.json, nigdy w repozytorium.

Sebastian jest publiczny (open source). Wszystko, co dotyczy konkretnych ludzi — adresy e-mail, telefony,
nazwiska, miejsce pracy — trzymamy w pliku data/prywatne.json (folder data/ jest w .gitignore).
Kod ma tylko neutralne wartości domyślne, więc każdy może uruchomić Sebastiana u siebie.

    import prywatne as P
    P.get("planer_telefon")            # → wartość z data/prywatne.json albo domyślna
    P.get("praca_firma", "Twoja firma")

Edycja: python sebastian.py prywatne              – pokaż (bez wartości)
        python sebastian.py prywatne ustaw KLUCZ WARTOŚĆ
"""
import json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

DOMYSLNE = {
    # właściciel / planer
    "wlasciciel_imie": "",                     # np. „Jan Kowalski” — podpis w mailach i planach
    "wlasciciel_dopelniacz": "właściciela",    # np. „Jana Kowalskiego” — „Sebastian, asystent …”
    "planer_email": "",
    "planer_telefon": "",
    "numer_dla_klientow": "",                  # dodatkowy numer WhatsApp do obserwacji (bez spacji, np. 600123456)
    "sebastian_gmail": "",                     # skrzynka Gmail, z której Sebastian wysyła maile
    "asystentka_email": "",
    "budynki_email": "",                       # skrzynka (Murena), z której dodatek Budynki wysyła zapytania                    # skrzynka osoby, dla której działa dodatek Rekrutacja
    "konta_poczty": [],                        # [{"id","scope","user","host","folders","sent_folder"}] — gdy brak config.json
    "wazni_nadawcy": [],                       # osoby, których ogłoszenia nigdy nie trafiają do „mało ważnych”
    "kategorie_prywatne": [],                  # dodatkowe kategorie w podsumowaniach (np. „Nieruchomość …”, imię partnera)
    # nowa praca (dodatek Rekrutacja → Nowa praca)
    "praca_firma": "Twoja firma",
    "praca_stanowisko": "nowe stanowisko (opis obowiązków ustawisz w data/prywatne.json)",
    "praca_stanowisko_krotko": "Nowa praca",
    "praca_slownik": "Szkolenie wdrożeniowe w nowej pracy.",
    "praca_korekta_uwagi": "",                 # dodatkowe wskazówki dla korekty transkrypcji (np. nazwy produktów firmy)
    "praca_klienci": "klient dzwoniący na infolinię",
}


def plik():
    data = Path(os.environ.get("SEBASTIAN_DATA", str(ROOT / "data"))).expanduser()
    return data / "prywatne.json"


def w_testach():
    """Testy nigdy nie czytają prawdziwych danych (wartości domyślne są przewidywalne)."""
    return os.environ.get("SEBASTIAN_TESTY") == "1" or any("unittest" in str(a) for a in sys.argv[:3])


def wczytaj():
    if w_testach():
        return {}
    try:
        return json.loads(plik().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(klucz, domyslna=None):
    v = wczytaj().get(klucz)
    if v in (None, "", []):
        return DOMYSLNE.get(klucz, domyslna) if domyslna is None else domyslna
    return v


def ustaw(klucz, wartosc):
    d = wczytaj()
    d[klucz] = wartosc
    p = plik()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return p


def cmd(args):
    if len(args) >= 3 and args[0] == "ustaw":
        v = " ".join(args[2:])
        try:
            v = json.loads(v) if v[:1] in "[{" else v
        except ValueError:
            pass
        print(f"Zapisane w {ustaw(args[1], v)} (plik poza repozytorium).")
        return 0
    d = wczytaj()
    print(f"Dane prywatne: {plik()}  ({'jest' if plik().exists() else 'brak — używam wartości domyślnych'})")
    for k in DOMYSLNE:
        print(f"  {'✓' if d.get(k) not in (None, '', []) else '·'} {k}")
    return 0
