# Sebastian 2.46.0 — szukanie pracy dla klientów (pilotaż)

Narzędzie, którym szukała pracy Aga, działa teraz dla wielu osób naraz. Każdy klient ma osobne dane, hasło i panel.

## Pierwsze uruchomienie (raz)
1. `python sebastian.py dodatek rekrutacja klient usluga instaluj` — panel klientów i praca w tle.
2. `python sebastian.py dodatek rekrutacja klient internet wlacz` — adres w internecie (Tailscale Funnel, port 8443).

## Nowy klient
`python sebastian.py dodatek rekrutacja klient dodaj "Jan Kowalski" jan.kowalski@gmail.com`
— Sebastian wysyła klientowi maila z linkiem. Klient: ustawia hasło → zgody i forma listów (Pani/Pan) → podłącza Gmail
hasłem aplikacji (kreator) → wgrywa CV (czyta je lokalny model) i sprawdza dane → wpisuje, jakich stanowisk szuka → start.
Gdy skończy, dostajesz WhatsApp. Pierwszy tydzień: 10 aplikacji dziennie, każda do zatwierdzenia.

## Na co dzień
- `klient lista` — kto, na jakim etapie, ile wysłanych / czeka / zaproszeń.
- `klient link "Jan Kowalski"` — nowy link (zapomniane hasło).
- `klient wstrzymaj|wznow "…"`, `klient praca "…"` (gratulacje i koniec), `klient usun "…" --tak` (usuwa wszystkie dane).
- Klient sam klika w panelu „🎉 Mam pracę!”.

## Ograniczenia pilotażu
- Skrzynki Gmail (hasło aplikacji). Szukanie w Krakowie, okolicy i zdalnie.
- Rozmowa z Sebastianem i WhatsApp do klienta — wyłączone (przyjdą w kolejnej aktualizacji, razem z dostrajaniem po pierwszym tygodniu).
- Panel i dane Agi — bez zmian.
