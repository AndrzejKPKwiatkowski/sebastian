# Sebastian 2.48.0 — Nowa praca: nagrania szkoleń → wiki, podręcznik i nauka (lokalnie)

Aga ma nową pracę: inspektor w contact center dla klientów firmowych w Banku Pekao S.A.. Panel, w którym była rekrutacja, wita ją teraz
„Cześć Aga, witaj w nowej pracy” (rekrutacja zostaje w archiwum).

**Wgrywanie:** nagrania szkoleń (nawet kilkugodzinne: mp3, m4a, mp4, mov, wav…) i dokumenty (pdf, docx, pptx, txt).

**Transkrypcja w dwóch przebiegach:**
1. Szybki podgląd — lżejszy Whisper (large-v3-turbo) i krótka zajawka „o czym jest to nagranie”.
2. Dokładna — czyszczenie dźwięku (filtry szumu i wyrównanie głośności; odszumianie AI DeepFilterNet, jeśli zainstalowane),
   najcięższy Whisper (large-v3), rozpoznawanie, kto mówi (pyannote), ostrożna korekta lokalnym modelem (oryginał zostaje do porównania).
   Może trwać kilka godzin — za to wynik jest porządny. Transkrypcję można odsłuchać od dowolnego miejsca i poprawić ręcznie.

**Wiki:** hasła prostym językiem (rozumieć, nie wkuwać), procedury krok po kroku wiernie z nagrania, przykładowe rozmowy z klientem,
linki między hasłami, wyszukiwarka w wiki i w transkrypcjach, przy każdym haśle „skąd to wiem” z odsłuchem i czat z Sebastianem.

**Nauka:** „Prowadź mnie” (kurs w kolejności szkoleń), „Sprawdź się” po każdym haśle, scenki z klientem firmowym (Sebastian gra klienta,
na końcu ocena i wzorcowa odpowiedź), fiszki z powtórkami, słowniczek, podręcznik PDF z testami i scenkami.

**Poufność:** wszystko zostaje na Macu. Tylko lokalny model Ollama (modele „cloud” są blokowane), bez Gemini, bez WhatsAppa, bez pamięci
Sebastiana. Panel tylko w prywatnej sieci Tailscale, za hasłem Agi. Modele Whispera i rozpoznawania mówców pobierają się raz z Hugging Face
— to tylko pobieranie, nagrania nigdzie nie wychodzą.

Polecenia: `python sebastian.py dodatek rekrutacja praca powitanie adres@gmail.com` (tryb „Nowa praca” + mail do Agi),
`praca narzedzia [instaluj]`, `praca token` (Hugging Face — do rozpoznawania mówców), `praca` (stan).
