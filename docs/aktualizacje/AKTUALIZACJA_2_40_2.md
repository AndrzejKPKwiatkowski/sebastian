# Sebastian 2.40.2 — poprawka czytania skrzynki w Kampaniach

- Błąd „TypeError: expected string or bytes-like object, got 'Header'” — maile z polskimi znakami w nagłówkach bez kodowania
  są teraz czytane poprawnie. Jeden nieczytelny mail już nie zatrzymuje czytania całej skrzynki (licznik pominiętych na pulpicie).
- „Do zrobienia” pokazuje tylko ludzi ze śledzonych kampanii — nie z paczek, których jeszcze nie nazwałeś (np. maile z dokumentami do klientów).
- Przy nowej paczce przycisk **Ukryj** — gdy to nie kampania.
