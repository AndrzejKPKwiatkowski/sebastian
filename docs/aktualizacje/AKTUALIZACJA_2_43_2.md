# Sebastian 2.43.2 — Warta: „Zaloguj”, nie „Wyślij ponownie”

**Przyczyna:** pod polem tokenu Warta ma najpierw przycisk „Wyślij ponownie”, a dopiero obok „Zaloguj”.
Sebastian zatwierdzał token Enterem, a Enter w formularzu działa jak kliknięcie pierwszego przycisku.
Warta wysyłała więc nowy token i odrzucała ten wpisany.

**Co się zmienia:**
- Sebastian klika „Zaloguj”/„Zatwierdź” i omija „wyślij ponownie”, „SMS” i „alternatywnie”.
- Gdy token nie przejdzie, czeka na nowy mail i próbuje raz jeszcze z najświeższym tokenem.

Sprawdzenie: `python sebastian.py dodatek porownania zaloguj warta --widac`
