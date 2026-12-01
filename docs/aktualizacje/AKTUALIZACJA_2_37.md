# Sebastian 2.37 — Porównania ubezpieczeń

Nowa zakładka **Porównania** w panelu Andrzeja (`/porownania`; nie ma jej w panelu Agi).

1. **Nowe porównanie** — wrzuć polisę klienta (PDF, zdjęcie, Word) albo wklej treść/parametry. Lokalny model wyciąga towarzystwo,
   składkę (kwartalną/roczną przelicza na miesięczną), wiek (z PESEL-u, na Macu) i wszystkie ryzyka z sumami. Do modelu nie idzie
   PESEL, numer konta, telefon ani mail. Dane sprawdzasz i poprawiasz w formularzu.
2. **Produkty i OWU** — wgraj OWU produktów, które sprzedajesz. Sebastian robi kartę: ryzyka, limity sum, karencje, wyłączenia, wiek, ankieta.
3. **Dane do kalkulatorów** — dla każdej firmy: co wpisać (nazwami z jej OWU), czego produkt nie ma.
4. **Wyceny** — wrzuć PDF z kalkulatora (Sebastian odczyta składniki) albo wpisz składniki ręcznie.
5. **Warianty** — z jednej firmy i „konstelacje” z kilku (np. uszczerbek z jednej, zachorowania z drugiej). Świadczenia z różnych polis
   się sumują; składki składników dodatkowych przeskalowane do potrzebnej sumy są oznaczone gwiazdką (do potwierdzenia w kalkulatorze);
   limity z OWU są pilnowane. Werdykt: „Wygląda na to, że możemy pokazać klientowi kontrofertę…”.
6. **Propozycja** — PDF przewodni dla klienta (obecna ochrona → proponowana, inne pełne warianty, na co uważać, co dalej, nota prawna)
   i ZIP z załącznikami (OWU i wyceny użytych produktów).

Terminal: `python sebastian.py dodatek porownania status | przetworz | owu <plik> "Firma" "Produkt"`.
Etap 2 (osobno): samodzielne liczenie w kalkulatorach po nagraniu każdego portalu — Sebastian nigdy nie wysyła wniosków.
