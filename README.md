# Sebastian — lokalne centrum spraw, które uczy się o Tobie

Sebastian działa na Macu właściciela. Codziennie pobiera pocztę z trzech skrzynek (tylko odczyt), lokalny model AI (Ollama) ją streszcza i porządkuje, a Ty w panelu decydujesz, co pominąć, co zrobić i na co odpowiedzieć. Moduł **Nauka** czyta w tle Dysk Google, całą pocztę i załączniki, a potem buduje **Bieżące sprawy** i **Profil wiedzy**. Wiedza trafia też do Open WebUI, żeby czat z lokalnym modelem znał kontekst. Moduł **Dokumenty** zamienia duże skany (także pisane ręcznie, np. księgi wieczyste) w mały PDF ze spisem treści i klikalnymi odnośnikami. Na **WhatsAppie** Sebastian co rano wysyła przegląd dnia z głosówką, odpowiada na pytania (tylko numerom z listy dozwolonych — z dostępem prywatnym albo pełnym), podsumowuje Twojego WhatsAppa (kto pisał, komu odpisać, do kogo oddzwonić) i pamięta rozmowy na stałe: czyta przesyłane załączniki i prowadzi akta osób. Od 2.7 nowe funkcje są **dodatkami** — pierwszy, **Przypominacz**, przyjmuje głosówki „przypomnij mi…” w ciągu dnia i wraca z nimi wieczorem po ostatnim spotkaniu. Od 2.8 dodatek **Rekrutacja** prowadzi poszukiwanie pracy dla Agi we własnym panelu przez Tailscale. Od 2.14 dodatek **Gwaranci** umawia spotkania gwaranckie zespołu Feniksów (osobiste linki, kalendarze gwarantów bez kolizji, zaproszenia z Gmaila); od 2.14.1 gwarant może po prostu podpiąć swój cal.com.

**Wersja: 2.59.1**

> **Dane prywatne** (adresy, telefony, imiona i nazwiska, miejsce pracy) trzymasz w `data/prywatne.json` — poza repozytorium. Szczegóły: [docs/PRYWATNOSC.md](docs/PRYWATNOSC.md).

## Od czego zacząć

| Potrzebujesz… | Przeczytaj |
| --- | --- |
| zrozumieć cały system, zainstalować go od zera, coś naprawić albo zmienić | **[DOKUMENTACJA.md](DOKUMENTACJA.md)** |
| przejść ze starszej wersji | [docs/aktualizacje/](docs/aktualizacje/) |
| wiedzieć, co zostało przetestowane | [docs/TESTY.md](docs/TESTY.md) |

## Najczęstsze polecenia

```bash
cd ~/SebastianSystem/sebastian-start && source .venv/bin/activate
python sebastian.py check           # pełne sprawdzenie: Ollama, panel, poranek, nauka, Dysk, bezpieczeństwo, dokumenty, WhatsApp
python sebastian.py doctor          # czy Ollama i model działają
python sebastian.py learn-status    # postęp nauki
python sebastian.py learn-drive     # Dysk Google: zaloguj ponownie albo wyłącz
python sebastian.py doc-add ~/Downloads/KW.pdf   # skan do opracowania (albo panel → Dokumenty)
python sebastian.py doc-list        # postęp opracowania dokumentów
python sebastian.py wa-status       # Sebastian na WhatsAppie: połączenie, ostatni przegląd
python sebastian.py wa-chat         # rozmowa z Sebastianem w Terminalu (jak na WhatsAppie)
python sebastian.py wa-watch podsumowanie   # kto pisał na Twoim WhatsAppie i do kogo oddzwonić
python sebastian.py wa-user          # lista numerów, które mogą pisać do Sebastiana
python sebastian.py dodatki          # dodatki (od 2.7)
python sebastian.py dodatek przypominacz lista   # co czeka na wieczorne przypomnienie
python sebastian.py backup          # kopia bazy panelu
```

Panel: **http://127.0.0.1:8765** (tylko na tym Macu).

## Zasady

- Wszystko lokalnie. Skrzynki tylko do odczytu, poza świadomą wysyłką odpowiedzi z panelu.
- AI proponuje, decyzja należy do człowieka.
- Hasła wyłącznie w Pęku kluczy macOS.
- **Folder `data/` (maile, bazy, klucze) nigdy nie trafia do repozytorium.** Przed każdym `git push` sprawdź `git status`. Szczegóły: DOKUMENTACJA.md, rozdział 13.
