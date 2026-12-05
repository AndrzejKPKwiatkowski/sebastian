# Sebastian 2.45.2 — Warta i Leadenhall

- **Warta:**
  - W wariancie zostaje tylko to, co z analizy. Leczenie specjalistyczne, pobyt w szpitalu i inne dodatki z szablonu Sebastian wyłącza;
    szpital zostaje tylko wtedy, gdy planer wpisze go w dodatkowych ryzykach.
  - Uszczerbek najwyżej 100 000 zł. Przy wyższej sumie z analizy Sebastian włącza „poważne uszczerbki” na pełną kwotę.
- **Leadenhall (SquareLife):** zapytania jak w formularzu. Identyfikator z „init” idzie w nagłówku, data jako rrrr-mm-dd, suma z walutą.
  Bez nagłówka portal zwracał pustą listę.
- **Zawód w Leadenhallu:** Sebastian dopasowuje najpierw całą nazwę, potem nazwę zawierającą wszystkie słowa zawodu
  (np. „pracownik biurowy” → „Pracownik administracyjno-biurowy”, a nie „biura podróży”). Gdy nic nie pasuje, w dzienniku są podpowiedzi.
