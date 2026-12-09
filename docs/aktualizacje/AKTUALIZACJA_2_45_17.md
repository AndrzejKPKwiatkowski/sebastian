# Sebastian 2.45.17 — dodatek „Odpowiedź z linkiem” (Conseq)

- Nowy dodatek `odpowiedz_z_linkiem`: pilnuje odpowiedzi na mail „Incydent bezpieczeństwa w Conseq” wysłany ze skrzynki inPartners.
  Gdy adresat odpisze, Sebastian od razu wysyła mu krótki mail z linkiem do nagrania na YouTube i daje znać na WhatsAppie,
  co ta osoba napisała (z oznaczeniem, gdy jest pytanie).
- Bezpieczniki: najwyżej jedna automatyczna odpowiedź na osobę; tylko osobom, które dostały oryginalny mail (folder Wysłane);
  bez autoodpowiedzi, zwrotek i adresów noreply; bez ustawionego linku nic nie wychodzi (Sebastian raz dziennie przypomina).
  Błąd logowania SMTP = odpowiedź czeka dalej; błąd w trakcie wysyłki = „niepewne”, bez ponawiania.
- IMAP tylko do odczytu; kopia wysłanej odpowiedzi trafia do Wysłanych (APPEND), więc Kampanie widzą, że odpisałeś.
- Ustawienie linku z WhatsAppa: `link conseq https://youtu.be/…`; podgląd: `odpowiedzi conseq`.
  W Terminalu: `python sebastian.py dodatek odpowiedz_z_linkiem status | link URL | proba | skanuj | ustaw NAZWA WARTOŚĆ`.
- Nowe uprawnienie dodatków `poczta.wysylanie`.
- Link do nagrania jest już wpisany (https://youtu.be/dqgYt9RaIf0), a w mailu z linkiem są przeprosiny za jakość nagrania (nagrane w drodze).
- Adresy z domeny inpartners.pl (współpracownicy) nigdy nie dostają linku — ustawienie `pomin_domeny`.
- Dodatek działa od 9.12.2026 do 31.01.2027 (ustawienia `od_dnia`, `aktywny_do`). Temat i treść można zmienić (`temat_zawiera`, `tresc`),
  więc ten sam dodatek posłuży przy kolejnych podobnych wysyłkach.
- Testy: `test_odpowiedz_link.py`.
