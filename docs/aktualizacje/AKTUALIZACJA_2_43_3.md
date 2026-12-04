# Sebastian 2.43.3 — logowanie do Warty i Vienny

Ta wersja zawiera wszystkie poprawki z 2.43.1 i 2.43.2.

- **Warta:**
  - Sebastian bierze z maila cały token „CASMFA-…”.
  - Zatwierdza go przyciskiem „Zaloguj”. Enter klikał wcześniej „Wyślij ponownie” i unieważniał token.
  - Gdy token nie przejdzie, próbuje raz jeszcze ze świeżym tokenem z nowego maila.
- **Vienna:**
  - Pulpit vLife („Mój pulpit”) jest rozpoznawany jako zalogowanie, choć wylogowanie to tam tylko ikonka.
  - Pole „wyszukaj klienta lub umowę” nie jest brane za pole kodu.
  - Kalkulacje wchodzą do Salsy jak człowiek: z pulpitu vLife klikają kafelek „Salsa”.

Po instalacji ustaw Viennę na „bez kodu”:
`python sebastian.py dodatek porownania portal-dodaj vienna "Vienna Life vLife" https://vlife.viennalife.pl/ brak`
