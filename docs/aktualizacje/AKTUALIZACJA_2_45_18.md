# Sebastian 2.45.18 — Odpowiedź z linkiem: maile do planerów i stopka

- Dodatek `odpowiedz_z_linkiem` wysyła teraz (raz) maila do planerów ze struktury z listą ich klientów Conseq i ściągą, co im przekazać
  (dane w `data/dodatki/odpowiedz_z_linkiem/planerzy.json` — tylko na Macu, nie w repozytorium).
- Gdy planer odpisze, Sebastian od razu wysyła mu gotowego maila zbiorczego dla jego klientów (temat, treść, adresy do pola UDW).
  Planerzy nigdy nie dostają linku do nagrania.
- Wszystkie maile z dodatku idą ze stopką właściciela (`stopka.htm`, obrazki jako załączniki w treści — działają w Gmailu i Outlooku).
- Powiadomienia na WhatsAppie: po wysyłce do planerów i po każdej odpowiedzi planera. `odpowiedzi conseq` pokazuje też planerów.
- Ustawienia: `planerzy_wysylka` (wł./wył.), `stopka` (wł./wył.).
- Aktualizację można wgrać na 2.45.16 albo 2.45.17.
- Mail o Conseq do klientów (`data/dodatki/odpowiedz_z_linkiem/klienci.json`, zwrot Pani/Pana, stopka):
  `python sebastian.py dodatek odpowiedz_z_linkiem wyslij-klienci` — najpierw TEST (wersja „Pani” i „Pana”) na Twój adres,
  po wpisaniu TAK wysyłka do wszystkich (bez dziennego limitu, co `odstep_sekund`). Zatwierdzenie także na WhatsAppie: `wysyłaj conseq`.
  Każdy klient dostaje maila raz; wyjątki: ustawienie `pomin_adresy`. Odbiorcy trafiają od razu na listę adresatów, więc ich odpowiedzi dostają link.
