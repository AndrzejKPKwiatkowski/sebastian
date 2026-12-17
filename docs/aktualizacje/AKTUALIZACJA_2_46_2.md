# Sebastian 2.46.2 — Kalkulacje: Warta liczy na sumach, o które prosimy

Problem (Przykładowy, 17.12): Warta nie przyjmowała części sum (życie, choroby; u drugiej osoby i przy PDF-ach — żadnych), a Sebastian
zapisywał składkę z niezmienionej kalkulacji-szablonu (78,83 zł). Stąd wycinki i PDF-y z 10 000 / 60 000 / 500 zł za 1 %.

- Sumy w listach rozwijanych Warty ustawiane po wartości (np. „number:20000”) albo cyfrach w opisie; pola tekstowe tak, żeby Angular je przyjął.
- Po ustawieniu Sebastian czyta tabelę i sprawdza, czy stoją dokładnie prośby: życie, choroby, uszczerbek (i nadwyżka ponad 100 000).
- Gdy nie — próbuje jeszcze raz; dalej źle → ten układ pomija (w dzienniku: co stało w tabeli), a gdy żaden się nie ustawi — błąd Warty
  w kalkulacji zamiast złej kwoty. PDF-y i wycinki powstają tylko z układów, które przeszły kontrolę.
