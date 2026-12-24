# Aktualizacja 2.56.0 — prywatne L4 w Leadenhallu

Instalacja: zwykła (aktualizator), z 2.55.0.

## Co nowego
- **Prywatne L4 (ubezpieczenie od utraty dochodu) w Leadenhallu** — `python sebastian.py dodatek kalkulacje l4`.
  Pyta o osobę, zawód (po polsku), klasę ryzyka, świadczenie miesięczne, formę zatrudnienia, okres wypłaty i trwałą niezdolność.
  Liczy w portalu (rocznie i w 12 ratach), pokazuje wszystkie warianty, które daje Leadenhall, i robi PDF z tabelą i dymkami
  (na Biurku i w `data/dodatki/kalkulacje/l4/`). Przy umowie o pracę Leadenhall przyjmuje tylko 180 dni wyczekiwania — Sebastian ustawia to sam.
  Tylko kalkulacja: bez oferty w systemie, wniosku i polisy.
- **Strony z dymkami** dla klienta: zaznaczenia z numerkami i komentarze obok (albo pod wycinkiem, gdy jest szeroki);
  wycinki tylko z ważnych wierszy kalkulacji, bez pustych marginesów.
