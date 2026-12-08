# Sebastian 2.45.14 — awaryjne umówienie i „Dodaj do kalendarza”

- **Awaryjne umówienie (adept):** w rezerwacji, pod godzinami, przycisk **„🆘 Awaryjne umówienie”**. Adept wybiera dowolny dzień
  i godzinę (najwcześniej za 2 h), typ, miejsce i pisze, dlaczego to pilne. Sebastian wysyła maila do 3 najlepiej dopasowanych
  gwarantów (wg struktury — jak przy zwykłym przydziale), choć formalnie nie mają wtedy czasu: „Ktoś Cię bardzo potrzebuje — może jednak dasz radę?”.
  Pomija osoby na urlopie, z innym spotkaniem w tym czasie albo z terminem wyłączonym w grafiku.
- Pierwszy gwarant, który kliknie **„Mogę — biorę to spotkanie”**, dostaje spotkanie od razu potwierdzone (adept dostaje maila, obaj — wpis do kalendarza).
  Pozostali dostają „Już załatwione”. Gdy wszyscy odmówią — adept dostaje maila, a Andrzej WhatsAppa.
- **„Dodaj do kalendarza” w mailach do gwaranta:** w prośbie, przypomnieniu, potwierdzeniu i prośbie awaryjnej są przyciski
  **„Dodaj do Kalendarza Google”** i **„Plik do kalendarza (Apple / Outlook)”**, a w załączniku plik .ics.
- Od tej wersji plik aktualizacji zawiera tylko zmiany od poprzedniej wersji (2.45.13 → 2.45.14), więc jest dużo mniejszy.
