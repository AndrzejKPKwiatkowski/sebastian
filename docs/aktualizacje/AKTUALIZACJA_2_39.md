# Sebastian 2.39 — Kampanie: żadna odpowiedź nie umyka

Panel Andrzeja → **Kampanie** (`/kampanie`). Zawiera też 2.37 (Porównania) i 2.38 (logowanie do portali), jeśli nie były wgrane.

## Skąd dane (tylko odczyt)
- **Skrzynka inPartners**: *Wysłane* → kampanie i odbiorcy (korespondencja seryjna rozpoznana po temacie bez imienia odbiorcy, od 15 maili),
  *Odebrane* → odpowiedzi ludzi z kampanii (także gdy odpisali z innego adresu na temat kampanii) i zwrotki. Pierwsze czytanie: 120 dni wstecz.
- **Kalendarz Murena** (CalDAV): spotkanie z adresem albo imieniem i nazwiskiem osoby → etap „spotkanie”.
- **WhatsApp** (obserwowane numery): po numerze z podpisu maila albo po nazwie czatu → oś czasu, a wiadomości od nich → skrzynka „Odpowiedzi”.

## Zakładki
- **Pulpit** — ile odpowiedzi czeka, „do zrobienia”, nowe paczki maili do nazwania (nazwa, typ, cel), kafelki kampanii z lejkiem i paskiem celu.
- **Odpowiedzi** — każda odpowiedź czeka na decyzję: *odpisałem / umawiamy spotkanie / wróć za 30 dni / wypisz / zamknij*.
  Gdy Sebastian zobaczy Twój mail albo WhatsApp po ich wiadomości — odhacza sam. Automaty i zwrotki osobno, jednym kliknięciem.
- **Do zrobienia** — odpisz, po spotkaniu bez kontaktu, ucichł(a) od 7 dni, „wróć później”.
- **Kampania** — lejek, etykiety, cel, ludzie z filtrami, eksport CSV, łączenie kampanii.
- **Osoba** — oś czasu (maile, WhatsApp, spotkania, decyzje), etap, następny krok, notatka, szkic odpowiedzi.
- **Nie wysyłać** — wypisani, złe adresy, dopisani ręcznie; lista Twoich klientów; plik do odfiltrowania przed kolejną wysyłką.

Rano na WhatsAppie jedna linijka: ile odpowiedzi czeka, ilu przypomnieć się, spotkania dziś, postęp celów.

## Terminal
```
python sebastian.py dodatek kampanie kalendarz-haslo     # hasło aplikacji Murena (kalendarz)
python sebastian.py dodatek kampanie skanuj              # przeczytaj wszystko od razu
python sebastian.py dodatek kampanie status
python sebastian.py dodatek kampanie klienci ~/Downloads/Klienci.csv
```
