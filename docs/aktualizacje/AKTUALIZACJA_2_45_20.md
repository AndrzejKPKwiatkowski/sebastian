# Sebastian 2.45.20 — Gwaranci: kto nie może zapisywać się do kogo

- W panelu Gwarantów, w **Administratorze**, jest nowa karta **„Kto nie może zapisywać się do kogo”**:
  wybierasz osobę (adepta) i gwaranta → **Zablokuj**. Lista blokad z przyciskiem **„Usuń blokadę”**.
- Zablokowana osoba nie widzi terminów tego gwaranta i nie trafia do niego z prośbą — ani zwykłą, ani w **awaryjnym umówieniu**
  (gwarant nie wchodzi do kaskady). Pozostali gwaranci działają dla niej bez zmian, a gwarant dalej przyjmuje innych.
  Spotkania już umówione zostają.
- To samo z Terminala:
  - `python sebastian.py dodatek gwaranci nie-dla "Olga Surma" "Michno"` — blokuje (gwarant, potem adept),
  - `python sebastian.py dodatek gwaranci nie-dla usun "Olga Surma" "Michno"` — cofa,
  - `python sebastian.py dodatek gwaranci nie-dla` — lista.
- Porównania: kwoty w PDF nie łamią się już między wierszami (np. „1 380” / „zł”) — nierozdzielne spacje.
