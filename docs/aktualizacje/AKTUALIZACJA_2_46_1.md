# Sebastian 2.46.1 — panel klientów nie zabiera portu Centrum dowodzenia

- Panel klientów w internecie działa teraz na porcie **10000** (`https://<mac>.ts.net:10000/k/<klient>/`).
- `klient internet wlacz` najpierw sprawdza, czy port w Tailscale jest wolny — jeśli coś na nim stoi (np. Centrum dowodzenia), nic nie zmienia i mówi, co go zajmuje.
- Po instalacji: przywrócenie Centrum na 8443 i przeniesienie panelu klientów — patrz komenda w czacie.
