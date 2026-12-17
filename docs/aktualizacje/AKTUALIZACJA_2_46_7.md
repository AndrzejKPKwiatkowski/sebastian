# Sebastian 2.46.7 — Warta: identyfikator wariantu z pola sumy

- Śmierć ubezpieczonego jest w Warcie obowiązkowa i nie ma pola do zaznaczania, więc Sebastian nie znajdował identyfikatora wariantu (dziennik 17.12).
- Teraz odczytuje go z pola sumy („…-ZU-INPUT”) albo z dowolnego pola ryzyka w ostatniej kolumnie.
- Ryzyk obowiązkowych nie wyłącza. Gdyby identyfikatora dalej nie było — w dzienniku lista id pól z tabeli.
