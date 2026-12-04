# Sebastian 2.43 — logowanie do Warty (token MFA)

- **Warta:** po loginie i haśle prosi o „Token MFA”, a jej pole na token ukrywa znaki jak pole hasła.
  Sebastian brał je za ponowne pole hasła i zgłaszał „Portal nie przyjął loginu albo hasła”.
  Teraz rozpoznaje je jako kod: odczytuje go z maila od Warty i wpisuje sam.
- **Playwright:** `python sebastian.py dodatek porownania zaloguj …` sam doinstalowuje Playwright, jeśli go brak.

Po instalacji: `python sebastian.py dodatek porownania zaloguj warta --widac`.
