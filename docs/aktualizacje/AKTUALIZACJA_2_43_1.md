# Sebastian 2.43.1 — token Warty z maila, Vienna bez kodu

- **Warta:** mail „Logowanie dwuetapowe” od ssouser@warta.pl przychodził, ale Sebastian szukał w nim samych cyfr
  (najwyżej 8), a token wygląda tak: „CASMFA-358028532”. Teraz bierze cały token i wpisuje go sam.
  Gdyby Warta go nie przyjęła, raz spróbuje samych cyfr.
- **Vienna:** loguje się bez kodu. Pole wyszukiwania na pulpicie nie jest już brane za pole na kod.

Po instalacji ustaw Viennę z powrotem na „bez kodu”:
`python sebastian.py dodatek porownania portal-dodaj vienna "Vienna Life vLife" https://vlife.viennalife.pl/ brak`
