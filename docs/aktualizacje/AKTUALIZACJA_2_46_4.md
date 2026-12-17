# Sebastian 2.46.4 — Warta: okienka przykrywające pola sum

- eAgent pokazywał okienko, które zasłaniało pola sum (dziennik 17.12: TimeoutError, „modal … intercepts pointer events”).
- Sebastian przeczekuje okienka ładowania, zamyka tylko informacyjne (×, OK, Zamknij, Rozumiem, Anuluj) i zapisuje ich treść w dzienniku.
- Okienek, które czegoś chcą (akceptacja, zgoda, zatwierdzenie, wysyłka…), nie rusza — układ jest pomijany, a w dzienniku jest treść okienka.
- Sumy wpisuje bez klikania myszą (fokus + klawisze), więc warstwa nad polem już nie blokuje.
