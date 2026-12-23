# Aktualizacja 2.55.0 — maile po planie i najświeższe OWU

Instalacja: zwykła (aktualizator), z 2.54.0. Wymaga internetu na Macu do pobierania OWU (pobierane w tle raz w tygodniu).

## Co nowego
- **Dwa maile do klienta** po wygenerowaniu planu (pliki .eml przy planie — otwórz, sprawdź, kliknij Wyślij):
  1. podziękowanie za spotkanie + plan finansowy w załączniku,
  2. kalkulacje i dokumenty: `1_Kalkulacje_szczegolowe.zip`, `2_OWU.zip`, `3_Pozostale_wymagane_dokumenty.zip`.
  Nic nie wysyła się samo. Adres bierze się z pola „E-mail klienta”.
- **Dokumenty do maili** (Plany → Dokumenty do maili): OWU i pozostałe wymagane dokumenty per produkt; do maila idą tylko te z produktów w planie.
  Sebastian pobiera najświeższe OWU ze stron towarzystw raz w tygodniu, przyciskiem „Pobierz najświeższe OWU teraz” albo poleceniem
  `python sebastian.py dodatek plany pobierz-owu`. Gdy towarzystwo zmieni stronę — dodaj nowe źródło przy produkcie albo wgraj PDF ręcznie.
- **Powiadomienie planera**: „plan stworzony — możesz prezentować; po prezentacji wyślij dokładnie te dwa maile” (Andrzej — WhatsApp, adepci — mail).
- **Podsumowanie przed/po**: procenty na wykresach + tabela kwota · % pod każdym wykresem.
- **Wycinki ofert**: Vienna i Simplea — tylko tabela zakresu (bez nagłówka i drobnego druku), białe marginesy obcięte, obrazy w największym możliwym układzie.
- W planie i mailach nie pada imię Sebastiana — „symulacja”.
