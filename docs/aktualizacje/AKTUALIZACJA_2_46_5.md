# Sebastian 2.46.5 — Warta: sumy tym samym zapytaniem co strona

Diagnoza z przeglądarki (17.12): kalkulacja miała dwie kolumny wariantów, a Sebastian trafiał w złą; pole sumy jest zablokowane, dopóki ryzyko nie jest zaznaczone.

- Zostaje jedna kolumna wariantu (zbędne warianty usuwane jak krzyżykiem).
- Sumy i zaznaczenia ryzyk idą zapytaniem `saveRisk` — tym samym, które wysyła strona przy ręcznej zmianie — po kolei.
- Po wysłaniu strona jest przeładowana i Sebastian sprawdza sumy oraz okres; gdy coś się nie zgadza — nie podaje składki.
- Wpisywanie klawiszami zostaje jako zapas.
- Wszystko na stronie „Konfiguracja wariantu”: bez DALEJ, bez wniosku, zgód i podpisów.
