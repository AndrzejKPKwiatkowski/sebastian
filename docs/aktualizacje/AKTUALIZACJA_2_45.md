# Sebastian 2.45 — Kalkulacje: Simplea, Warta i Leadenhall SquareLife

Na podstawie raportów z portali (zbadaj.py).

- **Simplea:** po zalogowaniu Sebastian czeka, aż portal zapisze token (do 15 s). Wcześniej pytał o szablon za wcześnie i dostawał pustą
  odpowiedź („reading '0'”). Teraz sprawdza też, czy wczytał prawdziwą kalkulację, i raz ponawia; jeśli się nie uda, podaje czytelny błąd.
- **Warta:** jeśli kalkulacja-szablon ma składkę roczną, półroczną albo kwartalną, Sebastian przelicza ją na miesięczną.
  W dzienniku widać obie liczby: kwotę z porównywarki i sumę wierszy.
- **Leadenhall: ubezpieczenie na życie (SquareLife)** zamiast utraty dochodu:
  - Sebastian tylko liczy: `init`, potem `quote`; nie zakłada oferty;
  - bierze składkę miesięczną z opłatą, czyli tę, którą płaci klient;
  - sumę i okres dopasowuje do wartości dozwolonych przez Leadenhall;
  - zbyt małe sumy (poniżej minimalnej składki) pomija;
  - zawód dobiera z listy Leadenhalla po polskiej nazwie.
- **Dobór:** Leadenhall jest dokładką do życia. Sebastian sam sprawdza, czy taniej wychodzi np. życie 60 % w Warcie lub Vie na Życie
  + 50–100 % w Leadenhallu, czy pełne życie w jednym towarzystwie.
- **L4** zniknęło z formularza, doboru i slajdów. Zostają trzy główne ryzyka: choroby, uszczerbek, życie.
