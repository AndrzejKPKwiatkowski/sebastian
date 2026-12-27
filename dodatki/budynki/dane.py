"""Zakresy prac i wczytywanie list adresatów.

Listy firm, adresy i przypomnienia są tylko na Macu: data/dodatki/budynki/dane.json (nigdy w repozytorium). Pola pliku:
  podwykonawcy  [nazwa, email, zakres, zdanie wstępne]        ogloszenia  [nazwa, email, "ogl", temat, treść]
  spoldzielnie, zarzadcy  [nazwa, "ulica|kod miasto", zdanie]  wspolnoty   [ulica, kod]
  przypomnienia  {id, kiedy "RRRR-MM-DD GG:MM", tekst}
"""
import json
from pathlib import Path

ZAKRES = {
    "klatki": [
        "sprzątania klatek schodowych i części wspólnych",
        [
            "W jakich dzielnicach Państwo pracują i czy mają Państwo wolne terminy na 2–3 budynki?",
            "Jaka jest orientacyjna stawka miesięczna netto za budynek z 4 piętrami i 2 klatkami, sprzątany dwa razy w tygodniu?",
            "Czy mają Państwo polisę OC i czy wystawiają Państwo faktury VAT?",
            "Kto zastępuje pracownika, gdy zachoruje?"
        ]
    ],
    "teren": [
        "koszenia, pielęgnacji zieleni i odśnieżania przy budynkach mieszkalnych",
        [
            "W jakich dzielnicach Państwo pracują i czy mają Państwo miejsce na 2–3 stałe obiekty w sezonie 2027?",
            "Jaka jest orientacyjna stawka netto za jedno koszenie ok. 500 m² trawnika?",
            "Czy zajmują się Państwo odśnieżaniem i w jakim czasie są Państwo na miejscu po opadach?",
            "Czy mają Państwo polisę OC i czy wystawiają Państwo faktury VAT?"
        ]
    ],
    "ogrod": [
        "koszenia i pielęgnacji zieleni przy budynkach mieszkalnych",
        [
            "Czy obsługują Państwo także tereny wokół bloków i wspólnot, na stałej umowie?",
            "Jaka jest orientacyjna stawka netto za jedno koszenie ok. 500 m² trawnika?",
            "Czy zimą zajmują się Państwo odśnieżaniem?",
            "Czy mają Państwo polisę OC i czy wystawiają Państwo faktury VAT?"
        ]
    ],
    "garaze": [
        "maszynowego mycia garaży podziemnych",
        [
            "Jaka jest orientacyjna stawka netto za m² i jaka jest najmniejsza powierzchnia, którą Państwo przyjmują?",
            "Z jakim wyprzedzeniem trzeba rezerwować termin?",
            "Czy przyjmują Państwo także stałe sprzątanie klatek schodowych jako podwykonawca?",
            "Czy mają Państwo polisę OC i czy wystawiają Państwo faktury VAT?"
        ]
    ]
}

KLUCZE = ("podwykonawcy", "spoldzielnie", "zarzadcy", "wspolnoty", "ogloszenia", "przypomnienia")
PODWYKONAWCY, SPOLDZIELNIE, ZARZADCY, WSPOLNOTY, OGLOSZENIA, PRZYPOMNIENIA = [], [], [], [], [], []


def wczytaj(folder):
    """Listy z dane.json do pamięci. Brak pliku = puste listy (nic nie wyjdzie)."""
    path = Path(folder) / "dane.json"
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for key in KLUCZE:
        globals()[key.upper()][:] = [tuple(x) if isinstance(x, list) else x for x in raw.get(key, [])]
    return bool(raw)


def wszyscy():
    """Adresaci maili: najpierw ci, którzy sami ogłosili, że szukają wykonawcy."""
    return OGLOSZENIA + PODWYKONAWCY
