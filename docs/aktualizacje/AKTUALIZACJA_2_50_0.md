# Sebastian 2.50.0 — Nowa praca: odsiew gadania i miejsca do sprawdzenia

**Tylko wiedza, bez pogaduszek.** Po przepisaniu nagrania (albo odczycie PDF-a) Sebastian odsiewa to, co nie jest wiedzą:
powitania, radosną rozgrzewkę przed szkoleniem, żarty, „czy mnie słychać”, przerwy, okładki i puste strony. Do wiki, podręcznika,
fiszek, ćwiczeń i czatu trafia tylko to, co zostało. Nic nie jest kasowane — zakładka **Do sprawdzenia → Wycięte gadanie** pokazuje
każdy wycięty kawałek z powodem i czasem; „Przywróć — to jednak wiedza” wkłada go z powrotem. Na stronie nagrania wycięte
kawałki są zakreskowane, a każdy inny można wyciąć ręcznie (✂). Bezpiecznik: jeśli model chciałby wyciąć ponad 60% pliku, nie wycina nic.

**Miejsca do sprawdzenia.** Gdy Whisper był niepewny albo model widzi przekręconą nazwę, urwane zdanie czy podejrzaną liczbę,
to miejsce dostaje znaczek **⚠ do sprawdzenia** — w haśle wiki, w transkrypcji, a w podręczniku PDF/EPUB jako odnośnik do panelu.
Klik → odsłuch dokładnie tego fragmentu (też wolniej i z szerszym kontekstem) albo strona PDF → Aga pisze albo **dyktuje**
(przepisuje lokalny Whisper), co tam powinno być → Sebastian poprawia linię, zapamiętuje nazwę na przyszłe nagrania i po kwadransie
(albo od razu: „Przebuduj wiedzę teraz”) przebudowuje wiedzę z tego pliku. „Jest dobrze” i „Pomiń” usuwają znaczek.

Dotychczasowe materiały: `python sebastian.py dodatek rekrutacja praca od-nowa --odsiew` (transkrypcje zostają).
Wszystko lokalnie.
