# Sebastian 2.47.2 — Warta: komunikat „Niepoprawna wartość” nie zatrzymuje liczenia

- Stary szablon Warty dokleja „ERROR Niepoprawna wartość” do każdej odpowiedzi — także gdy zmianę przyjmuje (dziennik 17.12).
- Sebastian zapisuje teraz pełny komunikat w dzienniku (z polem, którego dotyczy) i liczy dalej.
- O tym, czy podać składkę, decyduje końcowy odczyt stanu z serwera: sumy, okres, jedna kolumna (albo ostrzeżenie) i składka większa od zera.
