# Sebastian 2.44 — Ratownik

Gdy portal pokaże przy logowaniu albo przy wejściu do Salsy ekran, którego Sebastian nie zna, zamiast się zatrzymać:

1. **Sprawdza podręcznik.** Jeśli ten sam ekran był już kiedyś rozwiązany, powtarza zapisane kroki, bez modelu.
2. **Pyta lokalny model** (Ollama na Macu) o jeden następny krok: kliknij element, wpisz login, hasło, kod albo nazwę urządzenia, poczekaj
   albo „poddaję się”. Model widzi tylko układ ekranu, czyli nagłówki i napisy na przyciskach i polach. Liczby i e-maile są zamaskowane,
   a haseł nie widzi nigdy. Tekst ze strony traktuje jako dane, a nie polecenia.
3. **Bezpiecznik:** ratownik nigdy nie kliknie wniosku, podpisu, płatności, zgody, regulaminu ani usuwania.
   Hasło wpisze tylko w pole hasła.
4. **Uczy się:** gdy się uda, zapisuje kroki w podręczniku (`data/dodatki/porownania/ratownik/ratownik.json`, tylko na Macu).
5. **Raport dla Claude:** gdy się nie uda, wypisuje w konsoli blok „RAPORT RATOWNIKA DLA CLAUDE”. Wystarczy go wkleić do czatu;
   kopia zostaje w `…/ratownik/raporty/`.

Polecenia:
- `python sebastian.py dodatek porownania ratownik` — czego się nauczył i ostatnie raporty,
- `python sebastian.py dodatek porownania ratownik-zapomnij warta` — gdy jakiś zapamiętany krok okazał się zły.

Ratownik nie przepisuje kodu Sebastiana i niczego nie wysyła na GitHuba. Poprawki kodu dalej przychodzą jako aktualizacje.
