# Aktualizacja 2.58.0 — prywatność i open source

- Wszystkie dane osobowe (adresy e-mail, telefony, imiona i nazwiska, nazwa pracodawcy i stanowisko) zniknęły z kodu,
  dokumentacji i testów. Sebastian czyta je z `data/prywatne.json` — pliku, który nigdy nie trafia na GitHuba.
- `python sebastian.py prywatne` — pokazuje, które dane są ustawione (bez wartości); `python sebastian.py prywatne ustaw KLUCZ WARTOŚĆ` — zmienia.
- W ustawieniach dodatków można wpisać `@prywatne:klucz` (np. `"doradca": "@prywatne:wlasciciel_imie"`).
- Nowy test pilnuje, żeby dane osobowe nie wróciły do repozytorium.
- Opis dla innych użytkowników: `docs/PRYWATNOSC.md`.
