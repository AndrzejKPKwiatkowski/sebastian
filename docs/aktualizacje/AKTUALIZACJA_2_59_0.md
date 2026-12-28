# Aktualizacja 2.59.0 — Vie na Życie: nowotwór osobną umową

- W Vienna Life **poważne zachorowanie nie obejmuje nowotworu** (żaden wariant). Nowotwór to osobna umowa dodatkowa
  „Zdiagnozowanie nowotworu” (NZ). Sebastian dolicza ją teraz domyślnie, z sumą równą poważnemu zachorowaniu
  (Kalkulacje → Ustawienia: przełącznik „nowotwór”, kod i wariant umowy, wariant PZ).
- Kod i wariant NZ Sebastian bierze z odpowiedzi kalkulatora Salsy (rider-setup) i pokazuje w dzienniku wszystkie umowy
  z wariantami i limitami sum. Podgląd bez liczenia: `python sebastian.py dodatek kalkulacje vienna-katalog`.
- Gdy Vienna nie ma umowy, wariantu albo jej nie przyjmie — wyraźny błąd zamiast cichego pominięcia.
- W wynikach, wariantach i slajdach: nazwa wariantu PZ i nowotwór jako osobna pozycja z sumą i składką.
