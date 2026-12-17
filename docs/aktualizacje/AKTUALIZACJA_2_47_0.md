# Sebastian 2.47.0 — Warta przez stan serwera

Metoda sprawdzona na żywym eAgencie 17.12.2026 (kalkulacja próbna). Dlaczego 2.46.x nie działało: szpital to grupa (nie ryzyko), więc saveRisk na niej dawał HTTP 500 i przerywał wysyłkę; „ostatnia kolumna” bywała wariantem niewybranym; strona nie odświeża widoku po zapytaniach, więc sumy i składki nie wolno czytać z ekranu.

Co robi teraz Sebastian (tylko „Konfiguracja wariantu” — liczenie i wydruk):
1. Czyta stan strony z serwera.
2. Usuwa warianty niewybrane — zostaje jeden, wybrany.
3. Ustawia okres z analizy.
4. Wyłącza grupy (np. szpital), jeśli nie ma ich w analizie.
5. Wyłącza zbędne ryzyka — w tym zwykły katalog A (PZR_A_UNI, PZ_A_UNI).
6. Ustawia sumy: życie (ZU), poważne zachorowanie **zawsze w katalogu otwartym (PZR_PLUS_UNI)**, uszczerbek do 100 000 (NW1) i nadwyżkę jako znaczny uszczerbek (NW, min. 10 000).
7. Sprawdza wszystko ponownym odczytem stanu; składka = składka wariantu z serwera przeliczona na miesiąc.
Każda akcja i odpowiedź Warty jest w dzienniku. Gdy coś się nie zgadza — brak składki dla tego układu zamiast złej kwoty.
