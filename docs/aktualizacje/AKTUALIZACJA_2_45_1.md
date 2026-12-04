# Sebastian 2.45.1 — poprawki po pierwszym liczeniu na żywo

- **Warta:** porównywarka pokazuje „1 78,26 zł 2 148,82 zł … mies”, czyli wariant 1 i wariant 2 miesięcznie.
  Sebastian czytał „2 148,82” jako 2 148,82 zł i do tego źle dzielił przez 6. Teraz bierze 148,82 zł/mies.
- **Simplea:** w ustawieniach można wkleić cały adres kalkulacji-szablonu; Sebastian sam wytnie z niego id.
- **Leadenhall:** przed pierwszym liczeniem Sebastian zawsze robi „init”, tak jak formularz. Przy pustej odpowiedzi ponawia,
  a jeśli dalej nic nie ma, pokazuje w błędzie, co wysłał i co wróciło. W dzienniku widać też wybrany kod zawodu.
