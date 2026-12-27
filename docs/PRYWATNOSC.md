# Dane prywatne — `data/prywatne.json`

Sebastian jest publiczny. Kod nie zawiera żadnych danych osobowych — wszystko, co dotyczy konkretnych ludzi, trzymasz
w pliku `data/prywatne.json` (folder `data/` jest w `.gitignore`, więc plik nigdy nie trafia do repozytorium).

Ustawianie: `python sebastian.py prywatne ustaw KLUCZ WARTOŚĆ` (listy i słowniki jako JSON), podgląd: `python sebastian.py prywatne`.

| Klucz | Do czego |
|---|---|
| `wlasciciel_imie` | imię i nazwisko właściciela — podpis w mailach, planach, kalkulacjach |
| `wlasciciel_dopelniacz` | to samo w dopełniaczu („Sebastian — asystent Jana Kowalskiego”) |
| `planer_email`, `planer_telefon` | kontakt na ostatnim slajdzie planu finansowego |
| `numer_dla_klientow` | dodatkowy numer WhatsApp do obserwacji |
| `sebastian_gmail` | skrzynka Gmail, z której Sebastian wysyła maile |
| `budynki_email` | skrzynka, z której dodatek Budynki wysyła zapytania |
| `asystentka_email` | domyślna skrzynka w dodatku Rekrutacja |
| `konta_poczty` | skrzynki do `init` (lista jak w `data/config.json`) |
| `wazni_nadawcy` | lista „Imię Nazwisko” — ich ogłoszenia nigdy nie trafiają do „mało ważnych” |
| `kategorie_prywatne` | dodatkowe kategorie w podsumowaniach |
| `praca_firma`, `praca_stanowisko`, `praca_stanowisko_krotko`, `praca_slownik`, `praca_korekta_uwagi`, `praca_klienci` | dodatek „Nowa praca” |

W ustawieniach dodatku wartość `@prywatne:klucz` oznacza „weź z `data/prywatne.json`”.
