# Aktualizacja 2.57.0 — dodatek Budynki

Instalacja: zwykła (aktualizator), z 2.56.0. Zastępuje jednorazowy plik `Sebastian_budynki.py`; jeśli był uruchomiony, historia wysyłki zostaje i nikt nie dostanie maila drugi raz.

## Co nowego
- **Maile:** `python sebastian.py dodatek budynki dzis` — mail próbny na własną skrzynkę, lista adresatów, po wpisaniu TAK wysyłka co 90 sekund. Powtórzenie polecenia wysyła tylko brakujące.
- **Odpowiedzi:** Sebastian sprawdza skrzynkę co 15 minut i daje znać na WhatsAppie. Sam na nic nie odpisuje.
- **Przypomnienia:** `przypomnij` — wiadomości na WhatsAppie o wskazanej godzinie (z `dane.json`).
- **Pisma i naklejki:** `pisma wszystko` — PDF-y na Biurku.
- **WhatsApp:** `whatsapp` — sprawdza połączenie, przeładowuje usługę i mówi, co zrobić, gdy konto jest wylogowane.
- Pozostałe: `podglad`, `status`, `pomin adres@firma.pl`, `dane`, `stop`.

## Gdzie są dane
`data/dodatki/budynki/` na Macu: `dane.json` (listy firm, przypomnienia), `ustawienia.json` (adres nadawcy), `stan.sqlite3` (komu wysłano, kto odpisał). Folder `data/` nie trafia na GitHuba. Budowa pliku `dane.json` jest opisana w `dodatki/budynki/dane.py`.

## Cofnięcie
Kopia zmienionych plików jest w `backups/aktualizacja-2.57.0-…`. Sam dodatek wyłącza `python sebastian.py dodatki wylacz budynki`.
