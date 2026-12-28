# Weryfikacja paczki 1.0

Data: 2026-10-01. Środowisko: Linux, Python 3.12. Nie wykonano połączeń do prywatnych skrzynek użytkownika ani do jego Maca.

Wynik: 8 testów automatycznych zaliczonych.

- Pilotaż wybiera 100 unikalnych UID, w tym 70 najnowszych.
- Symulowany IMAP potwierdza readonly=True i BODY.PEEK, pomijanie pobranych rekordów oraz obsługę kolejnych ograniczonych partii nowych wiadomości i historii.
- Parsowanie HTML usuwa skrypty z tekstu, nie pobiera zewnętrznych zasobów i oznacza skrócenie treści.
- Walidacja odrzuca niepoprawne wyniki AI i usuwa termin bez pasującego cytatu. Nie dowodzi to semantycznej trafności daty.
- Błąd AI zapisuje się w bazie; zwykła analiza go pomija, jawne --retry ponawia i zapisuje poprawny wynik. Wywołanie API było symulowane.
- Panel wymaga klucza, sprawdza host i token CSRF; decyzja zapisuje się w SQLite.
- Powtórny identyczny import tekstu nie dubluje fragmentów.
- Narzędzie Open WebUI blokuje nieuprawniony profil i nie zwraca firmowego ID przy prywatnym zakresie.

Dodatkowo: kompilacja składni Python, kontrola składni skryptów Bash, uruchomienie lokalnego serwera panelu, przegląd renderów wszystkich 30 stron PDF.

## 2.59.1 — Najwyższe warianty w Viennie

`ViennaNZLogic`: domyślnie TotalMed (po nazwie), brak TotalMed = błąd z listą wariantów, kod z Ustawień ma pierwszeństwo; nowotwór domyślnie w najwyższym wariancie, zły kod = błąd.

## 2.59.0 — Vie na Życie: nowotwór (NZ)

`test_kalkulacje.ViennaNZScript` (skrypt Salsy w przeglądarce na atrapie API, zmyślone dane): NZ wysyłany jako osobna umowa z sumą PZ, składka każdej umowy w wyniku, katalog z rider-setup (kody, nazwy, limity); brak umowy, nieznany wariant i umowa pominięta w odpowiedzi Vienny = błąd bez składki. `ViennaNZLogic`: kod i wariant NZ tylko z katalogu (brak / kilka wariantów = błąd z listą), nazwa wariantu PZ, NZ w opcjach i opisie wariantu, przełącznik „bez nowotworu”, Warta bez zmian.
Nie sprawdzono na prawdziwej Salsie: faktycznego kodu i wariantu umowy nowotworowej — pokaże je `dodatek kalkulacje vienna-katalog` i dziennik liczenia.

## 2.58.0 — Bez danych osobowych w repozytorium

`test_prywatnosc.BezDanychOsobowych`: żaden plik w repozytorium nie zawiera zakazanych słów (adresy, telefony, nazwiska — zapisane jako skróty SHA-256 z solą, więc test niczego nie ujawnia); `prywatne.DOMYSLNE` są neutralne. `test_nowa_praca.*.test_firma_z_ustawien`: firma, stanowisko i słownik tylko z `data/prywatne.json`.

## 2.57.0 — Budynki

- `test_budynki.py` (zmyślone firmy, udawana wysyłka): w repozytorium nie ma list firm ani adresu nadawcy; bez listy, bez adresu albo bez TAK nic nie wychodzi; każdy adres dostaje mail raz, a ponowne uruchomienie wysyła tylko brakujące; w tle nic bez zatwierdzenia; rozpoznawanie odpowiedzi; przypomnienie trafia do kolejki raz i na właściwą godzinę, a po terminie wcale; pisma i naklejki PDF z polskimi znakami.
- Nie sprawdzono na prawdziwych usługach: logowania do Mureny i WhatsAppa (robi to polecenie na Macu przed wysyłką).

## 2.56.0 — Prywatne L4 w Leadenhallu, strony z dymkami

`test_kalkulacje.L4Script` (skrypt w przeglądarce na atrapie portalu jak w nagraniu: init z nagłówkiem x-eis-id-qs, lista zawodów, dozwolone okresy, wyliczenie, format odpowiedzi; nigdy create-offers), `L4Licz` (dobór zawodu, warianty, raty roczne i miesięczne, UoP = 180 dni, nieznany zawód z podpowiedziami, PDF bez słowa „Sebastian”, polecenie `l4`), `DymkiPasy` (pasy tylko z ważnymi wierszami, pominięcie trafień bez kwoty, jedna strona).

## 2.55.0 — Maile po planie, OWU ze stron towarzystw

`test_plany.Maile255` (5 testów): dwa maile .eml (adresat, X-Unsent, powitanie dla dwojga, plan w załączniku, ZIP-y z kalkulacjami / OWU / pozostałymi tylko dla produktów z planu, lista braków OWU); w prezentacji i mailach nie ma słowa „Sebastian”; WhatsApp do Andrzeja; mail do adepta przez `gwaranci.przebieg.plan_notify`; pobieranie OWU ze strony towarzystwa (link z HTML, odrzucenie nie-PDF, „bez zmian” przy tym samym pliku, własne źródła); panel: pobieranie maili, biblioteka dokumentów (adept nie ma dostępu); wycinki Vienny/Simplei tylko z tabelą zakresu.

## 2.54.0 — Stwórz plan: ubezpieczenia i KPP same

- `test_plany.AutoUbezpieczenia.test_formularz_z_karty_i_auto_plan` — formularz ubezpieczeń wypełniony z karty (osoby, górne sumy, budżet), „Stwórz plan” zleca kalkulację (właściciel adept, budżet, portale, osoby), plan czeka, po zakończeniu kalkulacji sam powstaje z wariantami Warty/Vienny i KPP.
- `test_blad_kalkulacji_plan_i_tak_powstaje` — błąd portalu: plan i tak gotowy, z opisem błędu.

## 2.53.0 — Plan na wzorze inPartners

- `test_plany.Prezentacja.test_wzor_bez_danych_klienta` — we wzorze nie ma danych Nowakowskich (imiona, polisy, kwoty, kontakt), są znaczniki.
- `test_caly_plan_na_wzorze` — pełny plan: list, tytuł, audyt (slajd polisy + podsumowanie z brakami), 3 oferty z Kalkulatora z wycinkami, porównanie, cele, KPP, kąsek, inwestycje jednorazowe, kontakt planera; 3 wykresy; spis treści linkuje do sekcji; żaden znacznik nie zostaje.
- `test_adept_bez_listu_testu_i_kalkulacji` — plan adepta bez licencji i telefonu Andrzeja, bez listu, kąska, ofert i slajdów kalkulacji.
- `test_plany.Panel.test_polisy_do_audytu` — wgranie polis (zły plik odrzucony), odczyt w tle lokalnym modelem, podpowiedzi braków, edycja audytu w formularzu.

## 2.52.0 — Plany finansowe

- `test_plany.Liczby.test_kpp_jak_w_salsie` — 800 zł/30 lat: 400/400, po opłatach IKE 196 + IKZE 196, dożycie 180 000 zł (jak w kalkulatorze Vienny z nagrania Andrzeja).
- `test_kpp_ike_juz_jest_i_limity` — plan Nowakowskich (700 zł, 20 lat → 88 200 zł), tylko IKZE gdy IKE jest, limit IKZE, subkonto, udział w zysku z oferty.
- `test_rezerwa_i_cele` — rezerwa 6×, miesiące do celu, oszczędzać vs inwestować, PPK liczone do emerytury.
- `test_plany.Karta.*` — pola karty z Kreatora (bez modelu), zakresy sum („277k – 462k” → górna), uwagi, karta bez pól → lokalny model.
- `test_plany.Oferty.*` — import Lion & Brick (pominięte sprzedane, rezerwacje i przypisane plannerom, bez JB), oferty ręczne, dopasowanie do kapitału/kredytu.
- `test_plany.Prezentacja.*` — cały plan w PPTX (list, rezerwa, KPP, kąsek po teście, oferty, licencja planera, zastrzeżenia); bez testu — bez kąska.
- `test_plany.OfertaVienny.test_pdf_z_salsy` — PDF oferty → składka, okres, dożycie, udział w zysku; strony jako obrazy.
- `test_plany.Panel.*` — adept widzi tylko swoje plany, bez katalogu ofert; CSRF; formularz → prezentacja → pobranie; karta w tle; import katalogu.
- `test_plany.ViennaLimit` — uszczerbek Vienny przycinany do 2× życie, bez dubli.
- `test_gwaranci.Plany252.*` — kafelek „Plany finansowe” w centrum adepta, 403 bez uprawnienia, przełącznik w Administracji.

## 2.51.0 — Fiszki: odstęp po „Jeszcze nie” i wyjaśnienia

- `test_nowa_praca.Fiszki.test_nie_wiem_wraca_po_kilku_innych` — fiszka „Jeszcze nie” znika na 5 odpowiedzi, potem wraca na początek kolejki.
- `test_ostatnia_fiszka_wraca_mimo_odstepu` — gdy nie ma innych fiszek, wraca od razu.
- `test_losowa_kolejnosc` — kolejność losowa.
- `test_wyjasnienie` — przycisk na stronie, wyjaśnienie z modelu (bez znaczników wątpliwości), zapis i ponowne użycie, „wyjaśnij inaczej”, 404.
- `test_wyjasnienie_w_tle` — przygotowanie w tle startuje raz na fiszkę i zapisuje wynik.

## 2.50.0 — Odsiew gadania i miejsca do sprawdzenia

- `test_nowa_praca.Porzadki.test_odsiew_watpliwosci_wiki_i_poprawka` — nagranie: powitanie i „kawa” wycięte (z powodem), do wiedzy idą tylko kawałki z treścią; 2 wątpliwości (model + niska pewność Whispera); znacznik [?N] w tekście dla modelu → link w haśle wiki; strona wyjaśniania z odsłuchem i hasłami; poprawka przez model (oryginał w „surowy”), termin w słowniku, przejście do następnego miejsca, znacznik znika z wiki; „pomiń”; przebudowa po zwłoce / na żądanie bez ponownego odsiewu, z poprawionym tekstem.
- `test_wyciete_lista_przywroc_i_wytnij` — lista wyciętych (sąsiednie kawałki w jednym odcinku), zakreskowanie na stronie pliku, przywrócenie i ręczne wycięcie zmieniają to, co trafia do wiedzy.
- `test_bezpiecznik_nie_wycina_wszystkiego` — gdy model chce wyciąć > 60%, nic nie jest wycinane, notka w jakości.
- `test_od_nowa_z_odsiewem` — `redo_all(sift=True)` cofa etap do „dokladna” i odsiew idzie od nowa.
- `test_odnosnik_w_podreczniku_pdf_i_epub` — otwarta wątpliwość = klikalny odnośnik do panelu w PDF i EPUB; nieznana/wyjaśniona — bez odnośnika.
- `test_dyktowanie_lokalnie` — `/praca/dyktuj`: ffmpeg + lokalny Whisper → tekst.

## 2.49.0 — Jeden wspólny podręcznik (PDF + EPUB)

- `test_nowa_praca.Ksiega.test_ksiazka_pdf_epub` — po opracowaniu pliku książka oznaczona do złożenia i złożona w tle: 2 części, 2 rozdziały; w PDF zakładki (spis, wstęp, część, rozdział, podrozdział, słowniczek), ramka i ćwiczenia, bez tytułu dopisanego przez model; EPUB: `mimetype` pierwszy i niekompresowany, każdy plik XML poprawny, bez emoji, `dc:language pl`, nav, metadane dostępności, ramki i rozmowy jako semantyczny HTML, okładka.
- `test_nowa_wiedza_to_nowe_rozdzialy` — nowe hasło → stary układ bez zmian, nowy rozdział na końcu, pisany tylko on; „od nowa” → nowy plan.
- `test_nowe_pliki_maja_pierwszenstwo` — plik w kolejce przerywa składanie (etap „przerwa”, książka nadal do złożenia).
- `test_panel_podrecznik` — strona Podręcznik, rozdział online, wstęp, pobieranie PDF i EPUB, „Ułóż od nowa”.
- Ręcznie: epubcheck 5 — 0 błędów, 0 ostrzeżeń; przegląd renderu stron PDF.

## 2.48.2 — Książki i gotowe materiały

- `test_nowa_praca.Ksiazki.test_pdf_strony_rozdzialy_ocr_i_panel` — PDF z zakładkami (2 rozdziały) i stroną-skanem: 4 strony, rozdziały z zakładek, OCR na 1 stronie (udawany Tesseract), streszczenia rozdziałów, tekst z OCR w wyszukiwarce ze stroną 4; strona książki, lista, podgląd oryginału na stronie 3, kurs przez materiał (ks=), źródło „s. 1” w haśle, podręcznik PDF z materiału.
- `test_prezentacja_slajdy_i_word_z_naglowkami` — prezentacja → 2 slajdy, „slajd 2”; Word z nagłówkami → spis i rozdziały; bez spisu → „S. 21–25”.

## 2.48.1 — Nowa firma

- `test_nowa_praca.NowaPraca.test_firma_z_ustawien` — w kodzie i na stronie startowej nie ma PKO (poza instrukcją korekty), słownik Whispera z Firma; `redo_all` czyści wiki i zostawia transkrypcje, z `--transkrypcja` zeruje etap.

## 2.48.0 — Nowa praca (nagrania szkoleń → wiki i nauka, lokalnie)

- `test_nowa_praca.NowaPraca` (udawany model, Whisper i pyannote): dokument → hasła wiki, quizy, scenki, fiszki, pojęcia, wyszukiwanie, kolejność kursu, [[linki]]; ten sam temat z drugiego pliku → to samo hasło.
- nagranie: najpierw szybki podgląd (+ zajawka), potem dokładny przebieg; mówcy przypisani po czasie; korekta przyjęta, „poprawka” zmieniająca sens odrzucona, oryginał zachowany; po restarcie — od przerwanego etapu.
- poufność: modele „cloud” zablokowane (plik w błędzie, nic nie odczytane); w kodzie jedyny adres to 127.0.0.1:11434, bez Gemini/WhatsAppa/ctx.ask.
- panel: start, transkrypcja z poprawką, hasło z czatem, wyszukiwarka, quiz, scenka z oceną, fiszki, słowniczek, czat (CSRF), PDF; wgrywanie (zły typ odrzucony); `tryb` = praca → „/” prowadzi do /praca; bez logowania → logowanie; w panelu klienta 404; mail powitalny z linkiem do /praca.

## 2.47.3 — Warta: życie 500 zł albo od 50 000 zł

- `test_kalkulacje.WartaStan.test_zycie_500_albo_od_50000` — 10 000 / 20 000 / 49 999 → 50 000; ≤ 500 → 500; ustawienie „500” → 500.
- `WartaNiePrzyjela.test_pomija_zle_uklady` — opcje Warty z życiem 50 000.

## 2.47.2 — Warta: ERROR w każdej odpowiedzi

- `test_kalkulacje.WartaStan.test_error_w_kazdej_odpowiedzi_nie_zatrzymuje` — ERROR doklejany do każdej odpowiedzi: sumy ustawione, kontrola zgodna, pełny komunikat w dzienniku.

## 2.47.1 — Warta: numer kolumny przy usuwaniu wariantu

- `test_kalkulacje.WartaStan.test_index_rowny_id_i_nieudane_usuwanie` — stan z index = id → removeVariant z index 1; odrzucone usunięcie → liczenie na wariancie wybranym z ostrzeżeniem.

## 2.47.0 — Warta: stan serwera

- `test_kalkulacje.WartaStan` (atrapa JSON stanu i akcji widżetu): dwie kolumny z wybraną pierwszą → removeVariant `{"id":102,"label":"2","index":2}`; okres 15 → saveVariantHeader 10; szpital (HOSPITAL_STAY) przez saveRiskGroup, nie saveRisk; ZNW, PZR_A_UNI, LSP_UNI wyłączone; ZU 300000, PZR_PLUS_UNI 150000, NW1 100000, NW 50000; składka z aggregatedPremium.
- szablon z włączonym PZR_A_UNI → włączony tylko PZR_PLUS_UNI; tu ≤ 100 000 → NW wyłączone; szpital w analizie zostaje; suma poza zakresem → błąd; składka kwartalna → ÷3; plan NW min. 10 000.
- Usunięte testy ścieżek DOM/klawiatury z 2.46.3–2.46.8 (nieużywane).

## 2.46.8 — Warta: odpowiedzi saveRisk w dzienniku

- `test_kalkulacje.WartaSaveRisk` — w dzienniku linia „odpowiedzi:” ze statusem każdego ryzyka i komunikatem WARN z odpowiedzi.

## 2.46.7 — Warta: id wariantu z pola sumy

- `test_kalkulacje.WartaSaveRisk` — atrapa: śmierć (ZU) bez checkboxa, tylko pole `…-ZU-INPUT`; identyfikator wariantu i saveRisk ZU działają.

## 2.46.6 — Warta: saveRisk bez usuwania kolumn

- `test_kalkulacje.WartaSaveRisk.test_jedna_kolumna_i_saverisk` — obie kolumny zostają, brak `removeVariant`, saveRisk tylko dla wariantu z ostatniej kolumny (222), składka 261,06.

## 2.46.5 — Warta: saveRisk i jedna kolumna

- `test_kalkulacje.WartaSaveRisk.test_jedna_kolumna_i_saverisk` — dwie kolumny → zostaje jedna; saveRisk: ZU 20000, PZR_A_UNI 180000, NW1 100000, NW 50000, ZNW i LSP_UNI wyłączone, wszystko dla wariantu 222; składka 261,06 po przeładowaniu.
- `test_jedna_kolumna_cena` — cena z porównywarki z jedną kolumną.

## 2.46.4 — Warta: okienka nad polami sum

- `test_kalkulacje.WartaOkienko` — okienko informacyjne zamknięte („OK”) i sumy wpisane; okienko z „Akceptuję/Zatwierdź” nie ruszone, błąd z jego treścią; wpisywanie działa mimo warstwy przykrywającej pola.

## 2.46.3 — Warta: wpisywanie klawiszami

- `test_kalkulacje.WartaKlawisze.test_wpisywanie_klawiszami` — pola przyjmujące tylko prawdziwe klawisze: skrypt zawodzi, `warta_conf` ustawia wszystkie sumy.

## 2.46.2 — Warta: sumy naprawdę ustawione

- `test_kalkulacje.WartaScript.test_listy_rozwijane_z_number` — Śmierć i choroby jako listy „number:…” ustawiają się; suma spoza listy — jasny błąd.
- `test_kalkulacje.WartaScript.test_warta_nie_przyjela_sum_blad_zamiast_skladki` — pole wraca do szablonu → błąd, nie składka.
- `test_kalkulacje.WartaNiePrzyjela` — układ, którego Warta nie przyjęła, pominięty i opisany; gdy żaden — błąd portalu.

## 2.46.1 — port panelu klientów

- `test_rekrutacja_klienci.Klienci.test_nie_nadpisuje_centrum_w_tailscale` — zajęty port (Centrum na 8443) wykryty, wolny/nasz — nie; port 10000.

## 2.46.0 — Rekrutacja dla klientów

- `test_rekrutacja_klienci` — osobne dane i sekrety klientów (dane Agi nietknięte), mail powitalny, panel pod `/k/<id>/` z osobnymi sesjami, start (zgody, forma męska, hasło aplikacji, pominięcie skrzynki Sebastiana, wgranie CV), blokady funkcji Agi (Centrum, pamięć, klucze), stanowiska klienta w wyszukiwaniu, formy męskie w promptach / kontroli listu / przypomnieniach, wzory tonu bez faktów Agi, praca w tle po kolei (błąd jednego klienta nie zatrzymuje innych), „Mam pracę!”, usunięcie klienta, polecenia.

## 2.45.20 — gwarant „nie dla” adepta

- `test_gwaranci.NieDla24520` — po ustaleniu gwarant znika z terminów i z awaryjnej kaskady tego adepta, inni adepci bez zmian; bez duplikatów; usunięcie przywraca.
- `test_gwaranci.Panel.test_admin_blokada_nie_dla` — karta w Administratorze: dodanie blokady, lista z „Usuń blokadę”, ta sama osoba odrzucona, usunięcie.

## 2.45.19 — Kalkulator dla asystentów

- `test_odpowiedz_link.test_tick_w_testach_nic_nie_robi` — tik dodatku Conseq w testach niczego nie czyta.
- `test_gwaranci.Kalkulator24517` — centrum, tylko swoje kalkulacje (cudza 404), brak Ustawień portali, 403 bez uprawnienia, mail po gotowej kalkulacji (raz), włączanie dostępu w Administratorze.
- `test_kalkulacje.Sprzatanie24517` — kalkulacje asystentów starsze niż 90 dni usunięte z plikami, Andrzeja zostają.

## 2.45.16 — Leadenhall: suma poniżej minimum

- `test_kalkulacje.LeadenhallPonizejMinimum` — analiza 20 000 zł: atrapa zwraca pustą listę jak portal, Sebastian poznaje sumy i liczy od 50 000 zł z oznaczeniem „ponad analizę”.

## 2.45.15 — awaryjne: kaskada TAK/NIE

- `test_gwaranci.Awaryjne24514.test_kaskada_po_nie` — „Nie” → mail do adepta i prośba do kolejnego; podwójna odpowiedź ignorowana; „Tak” od dopytanego → potwierdzone.
- `test_gwaranci.Awaryjne24514.test_wszyscy_odmawiaja` — wszyscy „Nie” → „PILNE: zadzwoń do menedżera”.

## 2.45.14 — awaryjne umówienie, „Dodaj do kalendarza”

- `test_gwaranci.Awaryjne24514` — prośba poza dostępnością do najlepiej dopasowanych, pierwszy „Mogę” wygrywa (potwierdzone, reszta CANCEL, spóźniony nie dubluje), wszyscy odmawiają → mail do adepta, przyciski kalendarza w prośbie.
- `test_gwaranci.Panel.test_panel_awaryjne_i_ics` — formularz awaryjny (walidacja, wysyłka), strona odpowiedzi gwaranta, plik `/ics/<token>.ics`.

## 2.45.13 — pojedyncze godziny w grafiku gwaranta

- `test_gwaranci.Godziny24513` — wyłączona półgodzina 10:30–11:00: 10:30 i godzina od 10:00 niedostępne, 10:00 (30 min) i 11:00 dostępne.
- `test_gwaranci.Panel.test_panel_grafik` — rozwijany dzień z półgodzinnymi przyciskami.

## 2.45.12 — grafik gwaranta i wyłączanie terminów

- `test_gwaranci.Grafik24512` — grafik następnego tygodnia, wyłączenie okna i całego dnia (adepci ich nie widzą), przywrócenie.
- `test_gwaranci.Panel.test_panel_grafik` — karta „Twój grafik” i przycisk „Niedostępny”.

## 2.45.11 — gwaranci: dostępność dla struktury albo osoby

- `test_gwaranci.Dodatkowa24511` — godziny tylko dla zespołu w dół i dla jednej osoby; dodatkowy limit tylko dla wskazanej osoby.
- `test_gwaranci.Panel.test_panel_dodatkowa_dostepnosc` — dodawanie, walidacja i usuwanie w Panelu gwaranta.

## 2.45.10 — porównanie rynku, Simplea bez danych z szablonu

- `test_kalkulacje.EndToEnd.test_rynek_konkurencja` — rekomendacja ma `rynek` z innym towarzystwem, slajd „Porównanie rynku”, nazwa Simplei z bieżącą osobą.
- `test_kalkulacje.SimpleaScript` — `srename`: nazwa i osoba podmienione, produkt i zgody bez zmian, nazwiska z szablonu nie ma w modelu.

## 2.45.9 — zapamiętane urządzenie w panelu

- `test_panel_logowanie` — „Zapamiętaj” daje trwałe ciasteczko, bez zaznaczenia — sesyjne; `panel-wyloguj-wszystkie` wylogowuje; zły klucz nie wpuszcza.

## 2.45.8 — Warta: znaczny uszczerbek

- `test_kalkulacje.WartaScript` — atrapa z prawdziwymi nazwami wierszy eAgenta: „znaczny trwały uszczerbek” dostaje nadwyżkę ponad 100 000, „… dla aktywnych” wyłączony.

## 2.45.7 — Warta: kody D…, powrót na kalkulację

- `test_kalkulacje.JobModel.test_warta_kody_nie_tylko_P` — odpowiedź słownika z dziennika (D22, D7), model wybiera D22.
- `test_kalkulacje.JobModel.test_strona_kalkulatora` — start /life/ ≠ adres kalkulacji z #…

## 2.45.6 — kilka polis na jednym slajdzie

- `test_kalkulacje.EndToEnd.test_slides_combine_policies_on_one_slide` — wariant Rozszerzony (Vie na Życie + Simplea + Leadenhall): jeden slajd na osobę, co najmniej dwa wycinki obok siebie.

## 2.45.5 — Leadenhall: suma podniesiona do minimum

- `test_kalkulacje.LeadenhallMinimum` — analiza 100 000 (za niska składka) → 150 000 oznaczone „ponad analizę”; przy limicie 120 % — brak opcji.

## 2.45.4 — Warta: znikające wiersze; Leadenhall: zawód po odmianie

- `test_kalkulacje.WartaScript` — atrapa, w której wiersz szpitala „w wyniku choroby” znika po wyłączeniu pobytu w szpitalu.
- `test_kalkulacje.JobModel` — model wybiera kod z listy; odpowiedź spoza listy → reguły; ta sama nazwa bez pytania modelu; pamięć; lista Warty ze słownika.
- `test_kalkulacje.LeadenhallJob` — „pracownik biurowy” → obsługa biurowa (nie biuro podróży); stary domyślny PRACOWNIK_BIUROWY też trafia.

## 2.45.3 — poważne uszczerbki: nadwyżka

- `test_kalkulacje.WartaScript` — analiza 150 000: uszczerbek 100 000, poważne uszczerbki 50 000.

## 2.45.2 — Warta bez dodatków, poważne uszczerbki, Leadenhall z nagłówkiem

- `test_kalkulacje.WartaScript` — atrapa tabeli wariantów eAgenta: wyłączone leczenie specjalistyczne, szpital i śmierć NW; uszczerbek 100 000 + poważne uszczerbki 150 000;
  szpital zostaje, gdy jest w dodatkowych ryzykach.
- `test_kalkulacje.LeadenhallScript` — bez nagłówka `x-eis-id-qs` portal (atrapa) zwraca `[]`; data `"1985-06-15"`, suma jako obiekt.

## 2.45.1 — kwota Warty, id Simplei, init Leadenhalla

- `test_kalkulacje.Form.test_warta_price_and_code` — tekst porównywarki z eAgenta „1 78,26 zł 2 148,82 zł … mies” → 148,82 zł/mies.;
  id Simplei z wklejonego adresu.

## 2.45 — Simplea, Warta, Leadenhall SquareLife

- `test_kalkulacje.SimpleaScript` — prawdziwa przeglądarka: token pojawia się 1,2 s po zalogowaniu; skrypt czeka, czyta szablon, przelicza; zły szablon → czytelny błąd.
- `test_kalkulacje.LeadenhallScript` — atrapa jak w nagraniu: ERR1025 bez `init`, pola jako tekst JSON, `monthlyTotalPremium` 53,90 zł,
  MINIMUM_PREMIUM_REQUIREMENT dla małej sumy, nigdy `quote-and-create-offer`.
- `test_kalkulacje.Form.test_warta_price_and_code` — składka roczna z szablonu Warty → miesięczna.
- `test_kalkulacje.Selection.test_leadenhall_life_topup_when_cheaper` — Leadenhall dokłada życie, gdy tańszy.

## 2.44 — Ratownik

- `test_porownania.Rescue` (prawdziwa przeglądarka, model-atrapa): nieznany ekran → model wskazuje „Przejdź dalej” → zalogowany, krok w podręczniku;
  drugi raz ten sam ekran → z podręcznika, bez modelu; hasło i liczby nie trafiają do modelu; „Wyślij wniosek” zablokowany → raport dla Claude
  (zamaskowany, zapisany w pliku); hasło tylko w pole hasła; polecenia `ratownik` / `ratownik-zapomnij`; maskowanie PESEL/telefonów/e-maili.

## 2.43.4 — nazwa urządzenia w Warcie, logowanie do Salsy

- `test_porownania.Portals.test_warta_mfa_token_in_password_field` — po tokenie „Nadaj nazwę dla tego urządzenia” (radio „Wpisz nazwę” + pole + Zatwierdź),
  potem okienko „Nowość w eAgencie” zamknięte; nazwa = „Sebastian Mac Studio”.
- `test_kalkulacje.ViennaSalsaBrowser` — kafelek „Salsa” → ekran z dwoma przyciskami → drugi („Zaloguj się”) → login i hasło → kalkulator.

## 2.43.3 — Vienna: pulpit vLife i przejście do Salsy

- `test_porownania.Portals.test_no_code_portal_ignores_lone_field_after_password` — pulpit jak na zrzucie Andrzeja (bez „Wyloguj”, z wyszukiwarką): zalogowany, bez pytania o kod.
- `test_kalkulacje.ViennaSalsaBrowser` — prawdziwa przeglądarka: Salsa bez sesji → pulpit vLife → kafelek „Salsa” (nowa karta) → kalkulator.

## 2.43.2 — „Zaloguj”, nie „Wyślij ponownie”

- Atrapa Warty CAS ma — jak prawdziwa — „Wyślij ponownie” przed „Zaloguj”; Enter unieważniał token (test odtwarza błąd
  „Portal nie przyjął kodu” przy starym zachowaniu). `test_warta_mfa_token_in_password_field` sprawdza, że nie było ponownej wysyłki.
- `test_stale_token_retried_with_fresh_mail` — pierwszy token nieaktualny, drugi ze świeżego maila przechodzi.

## 2.43.1 — token Warty z maila, Vienna bez kodu

- `PortalCodes` — „CASMFA-358028532” z treści HTML maila Warty rozpoznany w całości.
- `Portals.test_warta_mfa_token_in_password_field` — pełny token; portal chcący samych cyfr — druga próba cyframi.
- `Portals.test_no_code_portal_ignores_lone_field_after_password` — Vienna: pulpit z wyszukiwarką po haśle, bez pytania o kod.

## 2.43 — Token MFA Warty

- `test_porownania.Portals.test_warta_mfa_token_in_password_field` — atrapa Warty CAS: login + hasło, potem „Przekaż Token MFA” z polem `type=password`;
  Sebastian pobiera kod i loguje się; przy złym haśle nadal zgłasza „Nieprawidłowy login lub hasło” i nie pyta o kod.

## 2.42 — Kalkulacje: 3 warianty z sum z analizy

- `test_kalkulacje.Selection` — Rozszerzony (nieco ponad budżet, lepsza ochrona), Dopasowany ★ w budżecie, Budżetowy ≤ 70 % ceny Dopasowanego;
  różni ubezpieczyciele dla różnych osób; Simplea wchodzi, gdy tani uszczerbek się opłaca (sumy z portalu mają pierwszeństwo przed ustawieniami);
  brak portalu i osoba bez dochodu (bez L4).
- `test_kalkulacje.Form` — cele z analizy i dodatkowe ryzyka z formularza, życie z kredytu, siatka 18 poziomów (z 130 %).
- `test_kalkulacje.EndToEnd` — szpital z dodatkowych ryzyk trafia do Vie na Życie (SZP), slajdy z wierszami „z analizy” i dodatkowymi ryzykami.

## Czego nie sprawdzono w tym środowisku

Prawdziwych serwerów IMAP, uprawnień i haseł, Pęku kluczy macOS, launchd, ruchu do rzeczywistej Ollamy, jakości odpowiedzi wybranego modelu oraz instalacji narzędzia we własnym Open WebUI/Docker. Ilustracje w PDF są schematami, nie zrzutami działającej instalacji użytkownika.

## Powtórzenie testów (opcjonalne)

Po aktywacji .venv:

```bash
python -m pip install -r requirements-test.txt
python -m unittest test_sebastian.py -v
```

Testy używają tymczasowej bazy i nie logują się do poczty. Nie zastępują listy odbiorczej na Macu z podręcznika.


# Weryfikacja 2.0 — moduł nauki

Data: 2026-10-15. Środowisko: Linux, Python 3.13 (składnia sprawdzona także w 3.11). Bez połączeń z prawdziwymi skrzynkami, Dyskiem Google ani Ollamą.

Wynik: 17 testów automatycznych zaliczonych (8 dotychczasowych + 9 nowych w `test_learner.py`).

- Wątki: odpowiedź łączy się z mailem źródłowym (References), cytowana korespondencja jest wycinana, Twoje wysłane maile są oznaczone, decyzja i komentarz z panelu trafiają do tekstu wątku.
- Filtry: newsletter (kategoria), mail oznaczony w panelu jako Pomiń oraz nadawca no-reply nie trafiają do nauki; notatka z `import-text` trafia.
- Nowa odpowiedź w przeczytanym wątku przywraca go do kolejki; ten sam mail z archiwum i z Sebastiana (to samo Message-ID) nie dubluje się.
- Archiwum IMAP: tylko `select(readonly=True)` i `BODY.PEEK`, wyłącznie polecenia search/fetch, częściowe pobieranie treści, pomijanie Kosza, rozpoznanie folderu Wysłane, w Gmailu wyłącznie „Wszystkie”. Archiwum nie pojawia się w kolejce decyzji panelu.
- Fakty z mailem → Bieżące sprawy i Profil; kategoria spraw bieżących nie trafia do trwałego profilu.
- Import dawnego Drive Learnera (stan, fakty, teksty, ustawienia z config.py) i ochrona przed przypadkowym nadpisaniem.
- Ustawienia (`learn-set`): tak/nie, liczby, listy; nieznany klucz odrzucony.
- Zakładka Nauka wymaga zalogowania do panelu i pokazuje wątki.
- Dodatkowo: pełna pętla pracy z symulowanym modelem (kolejka → fakty → Bieżące sprawy → Profil → zatrzymanie).

Nie sprawdzono w tym środowisku: prawdziwych serwerów IMAP (Gmail, Murena, Partners), Pęku kluczy z poziomu launchd dla nowego zadania, rzeczywistej Ollamy i jakości faktów na Twoich mailach.

```bash
python -m pip install -r requirements-test.txt
python -m unittest test_sebastian.py test_learner.py -v
```


# Weryfikacja 2.1 — załączniki

Data: 2026-10-15. Wynik: 22 testy zaliczone (8 Sebastiana + 9 nauki + 5 nowych dla załączników).

- Wątek z mailem zawierającym PDF i DOCX: tekst obu plików trafia do wątku, logo ze stopki (image001.png) i ZIP są pomijane, pliki tymczasowe są usuwane.
- Ponowne czytanie wątku korzysta z pamięci, bez łączenia z serwerem; ten sam plik w odpowiedzi nie jest powtarzany.
- Do serwera trafiają wyłącznie polecenia FETCH z RFC822.SIZE, BODY.PEEK[] i BODY.PEEK[HEADER.FIELDS (CONTENT-TYPE)], folder otwierany tylko do odczytu.
- Wiadomość przeniesiona na serwerze (inne UIDVALIDITY) jest pomijana bez błędu; wyłączone ustawienie nie łączy się z serwerem.
- Wątki bez załączników zachowują podpis z 2.0 (nie są czytane ponownie); wątek z załącznikiem wraca do kolejki.
- Archiwum z 2.0: rozpoznanie maili z załącznikami po nagłówku Content-Type.

Nie sprawdzono tu: prawdziwych serwerów IMAP i jakości OCR na Twoich skanach.


# Weryfikacja 2.1.1 — „zapętlenie” modelu

Data: 2026-10-15. Wynik: 23 testy zaliczone.

- Symulowana Ollama zwraca `token repeat limit reached` dla jednego fragmentu: fragment jest ponawiany najwyżej 2 razy, potem pomijany. Fakty z pozostałych fragmentów zostają, a dokument nie jest oznaczany jako błąd.

# Weryfikacja 2.1.2 — check, scalenie Drive Learnera, start nauki

Data: 2026-10-15. Wynik: 26 testów zaliczonych.

- `learn-import --merge`: fakty z Dysku dostają niższe numery niż fakty z poczty, profil startuje od podsumowań z Dysku (`last_fact_id` = liczba faktów z Dysku), archiwum poczty, wątki i wybrany model zostają, ustawienia Dysku przechodzą, powstaje kopia przed scaleniem, drugie scalenie jest odrzucane.
- Zwykłe `learn-import` przy działającej nauce odmawia i wskazuje `--merge`.
- `check` działa bez Ollamy, launchd i gita (zgłasza problemy z podpowiedziami, kod wyjścia 1).
- Aktualizator na kopii instalacji 2.1.1: podmiana, test, ponowne uruchomienie rozpoznaje zainstalowaną wersję.

# Weryfikacja 2.1.3 — wygaśnięcie logowania do Dysku

Data: 2026-10-19. Wynik: 30 testów zaliczonych.

- Wygasłe logowanie: przy 20 kolejnych wątkach jedna próba połączenia, jeden wpis w dzienniku i jedno powiadomienie. Stan `expired` zapisany w bazie.
- Nowe logowanie (zmiana `token.json`) od razu uruchamia ponowną próbę. Udane połączenie przywraca stan `ok`.
- `learn-drive off` / `on` / wybór „2” z menu zmieniają ustawienie. `check` przy wyłączonym Dysku pokazuje stan jako świadomy wybór, nie problem.
- Zakładka Nauka pokazuje baner przy wygasłym logowaniu.

Nie sprawdzono tu: prawdziwego wygaśnięcia tokenu Google i powiadomień macOS. Sprawdzisz je na Macu poleceniem `python sebastian.py learn-drive`.


# Weryfikacja 2.2 — Dokumenty (skany → uporządkowany PDF)

Data: 2026-10-19. Wynik: 43 testy zaliczone (13 nowych w `test_docs.py`).

Testy generują własny „skan” (obrazy stron z tekstem księgi wieczystej) i udają model wizyjny oraz tekstowy:

- **Cały przebieg:** przygotowanie → czytanie stron → porządkowanie → PDF. Strona „pisana ręcznie” jest czytana dwa razy. Słowo, w którym odczyty się różnią, jest oznaczone jako niepewne, a strona trafia „do sprawdzenia”. Słowo oznaczone przez model `[?]` jest niepewne.
- **Weryfikacja cytatów:** wpis „wymyślony” przez model (cytatu nie ma w odczycie) jest oznaczony i trafia do „Do wyjaśnienia”. Odwołanie podsumowania do nieistniejącego wpisu jest odrzucane. Tekst przekreślony (`~~`) oznacza wpis jako wykreślony.
- **PDF:** strona 1 ma spis treści i numer księgi. Wszystkie linki „skan s. N” prowadzą do właściwych stron skanu (żaden link `scan:` nie zostaje). W bocznym spisie jest „6. Skany oryginału” i każda strona. Na skanie działa wyszukiwanie tekstu z odczytu pisma. Link „« spis treści” prowadzi do strony 1.
- **Wznawianie:** przerwanie w trakcie strony (Ctrl+C / zatrzymanie usługi) nie zapisuje niedokończonej strony. Po wznowieniu gotowe strony nie są czytane ponownie.
- **Poprawki w panelu:** zła CSRF → 403, zapis strony, „Złóż PDF z poprawkami” porządkuje ponownie tylko poprawioną stronę. Strona sprawdzona znika z listy „do sprawdzenia”. ZIP „do sprawdzenia” zawiera obraz strony i odczyt.
- **Duży plik w panelu:** wgranie pliku > 7 MB przechodzi (osobny limit tylko dla wgrywania), a inne formularze nadal mają limit 6 MB (413).
- **Folder „wrzuc-tutaj”:** świeżo kopiowany plik czeka, starszy trafia do kolejki. Blokada: drugi proces nie wejdzie, `busy()` działa.
- **Usługa nauki:** `learn-run` ma w środku wątek dokumentów, który opracowuje dokument z kolejki. Zatrzymanie kończy wątki.
- **Nauka:** opracowany dokument trafia do kolejki nauki (`doc:<nr>`) i jest przetwarzany jak dokument. Nie liczy się do „Dysku”.
- Polecenia `doc-*` są kierowane do modułu, a `doctor` nie.
- Dodatkowo, ręcznie: 12-stronicowy kolorowy skan 300 dpi (48 MB) po przygotowaniu przez ocrmypdf ma 5,1 MB (bez ocrmypdf 5,3 MB), strona przekrzywiona o 1,5° została wyprostowana, a polskie znaki w PDF są poprawne (Arial/DejaVu, tylko użyte litery).

Nie sprawdzono tu: **jakości odczytu prawdziwym modelem wizyjnym** (`qwen2.5vl:7b`) na Twoich skanach, w szczególności pisma ręcznego i kurrenty, ani rzeczywistego czasu pracy na Macu. Sprawdzisz to poleceniem `python sebastian.py doc-test PLIK --strona N` na kilku trudnych stronach przed wrzuceniem całej księgi.


# Weryfikacja 2.3 — WhatsApp

Data: 2026-10-20. Wynik: 59 testów zaliczonych (16 nowych w `test_whatsapp.py`).

Bez prawdziwego WhatsAppa i bez Ollamy (model udawany, połączenie „plik” albo udawany klient neonize):

- **Przegląd:** dane z panelu (zadania z terminami, nowe maile, kalendarz z importowanego ICS) trafiają do modelu, a wynik to tekst i głosówka zaczynająca się od „Hej Andrzej!”. Bez modelu powstaje przegląd awaryjny z samych faktów. `WA_SCOPES private` wyklucza sprawy firmowe.
- **Harmonogram:** nie przed 07:00, nie po 11:30, nie dwa razy dziennie, tylko w wybrane dni. Czeka na poranną analizę, ale najwyżej godzinę. Wieczór o 20:30.
- **Usługa (`tick`):** powitanie raz po połączeniu, potem przegląd. Zlecenie z panelu („Wyślij przegląd teraz”) składa przegląd. Znak życia zapisany.
- **Rozmowa:** pomoc, zadania (numery i terminy), `zrobione 1` (status w bazie, wpis `whatsapp_done` w `events` i `undo_decisions`, drugi raz — „już zamknięte”, zły numer — komunikat), przegląd, `zapamiętaj:` (notatka prywatna), cisza/wznów, poczta, kalendarz, pytanie do modelu.
- **Wiadomości przychodzące:** duplikat ignorowany, nasze własne wiadomości (echo w czacie „Ty”) ignorowane. Wiadomość starsza niż 6 h jest zapisana bez odpowiedzi. Głosówka bez transkrypcji dostaje grzeczną odpowiedź, a głosówka z transkrypcją — odpowiedź tekstem i głosem.
- **Powiadomienia:** w ciszy nocnej czekają do rana, bez powtórzeń w ciągu doby, wyciszenie działa. `learner.notify` (np. „dokument gotowy”) trafia też na WhatsApp. Przy wyłączonym WhatsAppie nic nie jest kolejkowane.
- **Głos:** prawdziwy ffmpeg zamienia nagranie na Opus (format głosówki). Znaczniki i linki są usuwane z tekstu do czytania.
- **Filtr nadawcy na prawdziwych strukturach neonize 0.5.2:** osobny numer — tylko właściciel, także w adresacji LID (zapamiętany i rozpoznany przez bibliotekę); obcy, grupy i nasze wiadomości odrzucone. Czat „Ty” — tylko wiadomości właściciela do siebie, bez echa. Głosówka wysyłana jako PTT `audio/ogg; codecs=opus`, zawsze do właściciela.
- **Panel:** strona, podgląd (nic nie wysyła), zła CSRF → 403, „Wyślij teraz” → zlecenie.
- Dodatkowo, ręcznie: prawdziwy klient neonize tworzy się, rejestruje zdarzenia i przy braku sieci ponawia połączenie bez zawieszania usługi. Zatrzymanie działa.

Nie sprawdzono tu: **parowania i wysyłki na prawdziwym WhatsAppie** (sieć WhatsApp jest tu niedostępna), brzmienia polskiego głosu Piper (głosu nie da się tu pobrać), rozpoznawania mowy mlx-whisper (tylko Mac z Apple Silicon) ani jakości przeglądów pisanych przez prawdziwy model. Sprawdzisz to na Macu: `wa-test` (głos), `wa-brief --podglad`, `wa-login`, a potem „pomoc” na WhatsAppie.


# Weryfikacja 2.4 — rodzina i obserwacja Twojego WhatsAppa

Data: 2026-10-20. Wynik: 67 testów zaliczonych (8 nowych).

- **Rodzina:** żona widzi tylko prywatne zadania i maile (zadanie firmowe niewidoczne; w prompcie modelu brak treści firmowych, jest „Rozmawiasz z Ania (żona …)”). `zrobione`, `dokumenty`, `whatsapp` → „to może zrobić tylko …”. `zapamiętaj:` → notatka „Od Ania: …”. Osobny przegląd (adresat, cel `brief:rano:<numer>`, znacznik wysłania osobno od Twojego), powitanie z informacją, że rozmowy widzi właściciel, odpowiedzi idą do niej, a obcy numer jest ignorowany. Usunięcie osoby działa.
- **Filtr połączenia (struktury neonize):** numer żony przyjęty z polem „od kogo”. Gdy Sebastian jest na numerze właściciela — wiadomości żony ignorowane, wysyłka do niej zablokowana.
- **Obserwacja:** „czeka na odpowiedź”, „nieodebrane”, „warto się odezwać” liczone bez modelu, lista pomijanych działa. Sugestie bez modelu z reguł, z modelem — streszczenia. Tekst podsumowania z listami Oddzwoń/Odpisz/Warto się odezwać. Przegląd poranny zawiera WhatsApp i osobną wiadomość „📱”. Komendy `do kogo`, `kto pisał`, `rozmowa jan`. Żona nie widzi Twojego WhatsAppa. Sprzątanie starych wiadomości. Zapis z kolejki i powiadomienie o wylogowaniu.
- **Odczyt struktur neonize w obserwacji:** tekst, nazwa z kontaktów albo profilu, głosówka, zdjęcie z podpisem, Twoje wiadomości, LID → numer, grupy pominięte (lub z nazwą grupy po włączeniu), statusy i reakcje pominięte, **brak oznaczania jako przeczytane**.
- Ręcznie: prawdziwy klient obserwacji tworzy się z obsługą połączeń przychodzących, przy braku sieci ponawia bez zawieszania.

Nie sprawdzono tu: połączenia z prawdziwym WhatsAppem (sieć niedostępna) — w szczególności tego, jak WhatsApp przekazuje połączonemu urządzeniu informacje o połączeniach i nazwy kontaktów na Twoim koncie. Sprawdzisz po `wa-watch login`: następnego dnia `python sebastian.py wa-watch podsumowanie`.


# Weryfikacja 2.5 — pamięć rozmów, załączniki, akta osób, dostęp pełny

Data: 2026-10-20. Wynik: 77 testów zaliczonych (10 nowych; `test_whatsapp.py`: 34).

- **Na stałe:** domyślnie `WA_WATCH_KEEP_DAYS 0` — sprzątanie niczego nie usuwa; po ustawieniu liczby dni starsze wiadomości znikają jak dotąd.
- **Załączniki:** PDF przesłany w rozmowie (także przez Ciebie) jest czytany raz (ten sam plik drugi raz — z pamięci), tekst trafia do zapisu rozmowy i podsumowań („📎 …”), zdjęcia bez tekstu są pomijane.
- **Historia przy połączeniu:** odczyt struktur `HistorySync` (rozmowy, Twoje wiadomości, nazwy), pominięte statusy, grupy i kanały, głosówki z historii oznaczone bez pobierania.
- **Nauka z rozmów:** miesiąc rozmowy → pozycja `wa:<rozmowa>:<miesiąc>` w nauce (zakres `whatsapp`), tekst z oznaczeniem Twoich wiadomości i załącznikami, przetworzenie przez `process_file`, ponowne przeczytanie po nowej wiadomości; fakty z WhatsAppa nie trafiają do osób z dostępem prywatnym ani do Open WebUI.
- **Akta osób:** aktualizacja z rozmowy (model udawany), `kto to Jan?` (także z odmianą i znakiem zapytania), akta w kontekście zwykłych pytań, plik `.md`, odmowa dla dostępu prywatnego.
- **Dostęp pełny:** osoba dodana z `--dostep pelny` widzi zadania firmowe, dokumenty, może zamykać zadania (własna numeracja), ma zakresy jak właściciel, a model dostaje informację, że rozmawia z osobą z pełnym dostępem. Powitanie mówi o pełnym dostępie. Numer spoza listy jest ignorowany. Nieznany poziom dostępu → błąd.

Nie sprawdzono tu: jak dużo historii przekaże prawdziwy telefon przy połączeniu, pobierania plików z serwerów WhatsAppa (sieć niedostępna) ani jakości akt pisanych przez prawdziwy model. Sprawdzisz na Macu: `python sebastian.py wa-watch` (liczba akt i załączników), potem `kto to <imię>` na WhatsAppie.


# Weryfikacja 2.5.1 — diagnostyka odrzuconych numerów

Data: 2026-10-20. Wynik: 78 testów zaliczonych (1 nowy).

- Wiadomość z numeru spoza listy: brak odpowiedzi, jeden wpis w logu na godzinę z zamaskowanym numerem (`+48123***789`) i **bez treści**; nadawca w adresacji LID bez numeru opisany jako „numer ukryty przez WhatsApp”. Lista „Odrzucone” w `wa-status` bez duplikatów, najwyżej 8 pozycji.
- Wszystkie testy 2.5 (lista dozwolonych, dostęp pełny i prywatny, filtr nadawcy) bez zmian.


# Weryfikacja 2.5.2 — nauka z rozmów WhatsApp w procesie nauki

Data: 2026-10-20. Wynik: 78 testów zaliczonych.

- Odtworzony błąd z Maca: przetwarzanie pozycji `wa:…` przy niepodłączonym module WhatsAppa (tak jest w osobnym procesie nauki) kończyło się `AttributeError: … 'TZ'` — test na wersji 2.5/2.5.1 nie przechodzi, na 2.5.2 przechodzi (pozycja „przeczytana”, fakty zapisane).
- Pętla nauki: pozycja z trzema błędami z rzędu dostaje status „błąd” zamiast blokować kolejkę (sprawdzone przeglądem kodu; `learn-retry` przywraca pozycje z błędem).

Lekcja: test nauki z rozmów uruchamiał się w procesie, w którym WhatsApp był już podłączony — dlatego nie wykrył błędu. Test odtwarza teraz warunki osobnego procesu.


# Weryfikacja 2.6 — asystent na WhatsAppie

Data: 2026-11-03. Wynik: **84 testy zaliczone** (6 nowych w `test_whatsapp.py`).

- **Zakres asystenta:** widzi zadania firmowe, nie widzi prywatnych; „whatsapp” i „dokumenty” odmówione; model dostaje
  „dane wyłącznie z FIRMOWEJ poczty”; notatka `zapamiętaj:` trafia do Pamięci bota jako firmowa; powitanie „Cześć, Janie!”
  z opisem roli. Numer podany ze spacjami i bez kierunkowego zapisany w pełnej postaci (48…).
- **Zadania z WhatsAppa:** `dodaj zadanie: … do piątku` → wiersz w panelu (zakres firmowy, kategoria „termin”, termin
  w najbliższy piątek), widoczny w `zadania`, `szczegóły N` pokazuje autora, `zrobione N` zamyka; właściciel dostaje
  wiadomości „dodał zadanie” i „zamknął zadanie”. `dodaj zadanie: prywatne: …` (właściciel) → zadanie prywatne,
  niewidoczne dla asystenta. Rodzina nie może dodawać zadań. Panel (funkcja `enriched`) czyta takie zadanie poprawnie.
- **Terminy:** 15.11, 05.01.2027, 10.01 (→ przyszły rok), „do jutra”, „na piątek”; „do Kowalskiej” nie jest terminem.
- **Pytania:** pytanie z numerem trafia do właściciela, `pytania` je pokazuje, `odpowiedz 1: …` wraca do pytającego,
  `odp: …` bez numeru przy jednym otwartym pytaniu.
- **Pomysły:** zgłoszenie od asystenta → wiadomość do właściciela; własny pomysł właściciela bez powiadomienia;
  `pomysły` tylko dla właściciela; `wa-pomysly` w Terminalu; panel pokazuje pytania i pomysły.
- Poprawiony test rodziny, który miał wpisaną na sztywno datę 20.10 i od 21.10 przestał przechodzić (błąd testu, nie programu).


# Weryfikacja 2.7 — dodatki i Przypominacz

Data: 2026-11-09. Wynik: **100 testów zaliczonych** (16 nowych w `test_dodatki.py`). Bez WhatsAppa, Ollamy i Twilio
(udawane), z prawdziwym kalendarzem ICS w bazie i zegarem przesuwanym w teście.

- **Gniazdo:** Przypominacz wykryty i domyślnie włączony; „pomoc” pokazuje dodatki; wyłączenie działa; zepsuty dodatek
  (nieznane uprawnienie, błąd w kodzie) jest wyłączony z opisem problemu i nie psuje reszty; Twój dodatek domyślnie
  wyłączony, po włączeniu odpowiada; brak uprawnienia → błąd, po 3 błędach pauza; kalendarz podaje początek i koniec spotkań.
- **Godzina:** spotkania 10–11 i 16–17:30 → 17:45; bez spotkań 18:00; spotkanie rano → 17:00; spotkanie do 23 → 21:30;
  nagrane o 18:30 → dziś (19:30), o 21:00 → jutro. Terminy wprost: jutro, „o 16”, „o 9:30” (→ jutro), „za 2 godziny”,
  „za pół godziny”, „w piątek o 10”.
- **Rozpoznanie:** „Sebastian, przypomnij mi, żeby oddzwonić…” bez modelu → „Oddzwonić do pani Kowalskiej w sprawie umowy”
  i bez zwykłej odpowiedzi; głosówka bez słowa „przypomnij” → model dzieli na dwie sprawy; pytanie głosowe → zwykła
  odpowiedź; zwykły tekst i „zapamiętaj:” nie są przypomnieniem.
- **Cały wieczór:** kontekst z WhatsAppa w tle; o 17:40 nic, o 17:45 wiadomość z „↳ kontekstem” i głos „Hej Andrzeju!
  … Masz jedną sprawę…”; po 61 min „Andrzej, przypominam”; po kolejnych 16 min minka — dokładnie raz; następnego dnia
  sprawa wraca wieczorem z dopiskiem „czeka od wczoraj”.
- **Odpowiedzi:** „1 zrobione, 2 jutro” (a 3 czeka — bez drugiego telefonu), „3 do zadań” → zadanie w panelu; swobodne
  zdanie głosem → model: „po kolacji” = 20:30, „już ktoś kupił” = skreślone; pytanie z liczbą w trakcie przypomnienia →
  zwykła odpowiedź; „ok” kończy dzwonienie; reguły dla 10 wariantów zapisu.
- **Komendy:** `przypomnienia`, `przypomnij teraz`; drugi telefon w ciszy nocnej pominięty (bez minki).
- **Twilio:** połączenie na numer właściciela z polskim głosem zamiast głosówki; drugie nieodebrane → od razu minka;
  brak tokenu → głosówka; niezałatwione sprawy dołączają do kolejnego przypomnienia.
- **Polecenia w Terminalu:** `dzis`, `sprawdz`, `dodaj`, `lista`, `ustaw`, `historia`.

Nie sprawdzono tu: prawdziwego WhatsAppa i głosu na Macu, jakości rozpoznawania przez qwen2.5 na prawdziwych głosówkach,
prawdziwego Twilio.


# Weryfikacja 2.8 — dodatek Rekrutacja

Data: 2026-11-11. Środowisko: Linux, Python 3.13. Bez Gmaila, Ollamy, Tailscale, WhatsAppa i launchd — wszystko udawane.

Wynik: 100 testów zaliczonych, 7 pominiętych (`test_sebastian`, `test_dodatki`, `test_whatsapp`, nowy `test_rekrutacja` — 35 testów).

- **Fakty i dokumenty:** wybór faktów z modelu odrzuca nieistniejące numery i niczego nie gubi; CV ma jedną stronę i zawiera
  wyłącznie dane z bazy (stanowiska, daty, punkty, narzędzia z poziomem, prawo jazdy, RODO); własna klauzula RODO pracodawcy trafia do CV;
  kontroler prawdy łapie zmyśloną liczbę lat, SAP, język niemiecki i certyfikat, a nie zgłasza prawdziwych faktów.
- **Duplikaty:** „ABC Sp. z o.o. / … (K/M)” = „abc / …”; ta sama oferta drugi raz → `duplikat`; ta sama firma bez ogłoszenia dwa razy → jedna aplikacja.
- **Przebieg:** przygotowanie → nic nie wychodzi bez zatwierdzenia → wysyłka z dwoma PDF-ami i właściwym tematem; okno godzin,
  sobota, pauza i limit blokują wysyłkę; błąd wysyłki → `blad` z opisem (nic nie ginie); raport raz dziennie ze skrzynki Sebastiana.
- **Panel:** link pierwszego wejścia działa raz; bez CSRF → 400; obcy host → 403; 5 błędnych haseł → przerwa; całe powitanie (8 kroków)
  zapisuje dane, narzędzia z poziomami i ustawienia pracy; dodanie oferty, przygotowanie w tle, zatwierdzenie, wysyłka; brak dostępu do
  plików spoza folderu aplikacji; wszystkie strony renderują się bez błędów.
- **Odpowiedzi:** zaproszenie → status, WhatsApp na numer Agi z listy, mail od Sebastiana, pytanie „czy termin pasuje”, odpowiedź Agi
  zapamiętana, szkic w wątku (`Re:`); ta sama wiadomość drugi raz nie jest liczona; odmowa → podziękowanie; prywatna poczta nie jest
  zapisywana; autoresponder nie zmienia statusu; przypomnienie po 10 dniach dokładnie raz.
- **Źródła i formularze:** strona z listą → tylko pasujący link, drugi przegląd nic nie dubluje, Pracuj.pl wyłączony automatycznie; JSON-LD
  JobPosting; oferta z Gdańska i oferta z niską oceną pominięte; autopilot; import firm i aplikacja bez ogłoszenia; kanał formularza z zestawem pól
  (oczekiwania netto); Recruitee: poprawne pola, zgoda RODO zaznaczona, wymagane pytanie otwarte → bez wysyłki.
- **Po niezależnym przeglądzie kodu (15 poprawek):** własne powiadomienia i raporty Sebastiana nie są czytane jako odpowiedzi
  (znacznik `X-Sebastian-Rekrutacja` i adres nadawcy); adresy IOD/RODO z ogłoszenia nigdy nie są adresatem; „niestety … zapraszamy”
  to zaproszenie, a podziękowanie wychodzi tylko przy odmowie potwierdzonej przez model, w oknie wysyłki i nie na adresy no-reply;
  brak odpowiedzi kontrolera prawdy = „do sprawdzenia” (autopilot nie wyśle); stara poczta z domeny pracodawcy sprzed wysyłki jest
  pomijana; aplikacja jest zajmowana przed wysyłką (`wysylanie`), po restarcie nie wychodzi drugi raz, błąd „nic nie wyszło” wraca do
  kolejki, a „mogło wyjść” czeka na Agę; szkic odpowiedzi wychodzi raz; Recruitee da się zatwierdzić bez maila; pominiętą ofertę można
  przygotować ponownie; oferty ponad limit przeglądu nie przepadają; „raport teraz” nie odwołuje wieczornego; linki tylko http(s);
  przekierowania źródeł sprawdzane krok po kroku; skrzynka czytana od najstarszych, pozycja zapisywana po przetworzeniu wiadomości.

Nie sprawdzono tu: prawdziwego Gmaila (logowanie hasłem aplikacji, IMAP), prawdziwych stron startowych źródeł (z tego środowiska
nie ma do nich dostępu), formularza Recruitee na żywo, jakości listów z modelu na Macu, wyglądu w Safari, nasłuchu na adresie Tailscale
i zapory macOS.


# Weryfikacja 2.8.1

Data: 2026-11-11. Wynik: `test_rekrutacja` — 46 testów zaliczonych; `test_sebastian`, `test_dodatki`, `test_whatsapp` bez zmian (zaliczone).

- RODO: informacja o administratorze nie jest zgodą → w CV klauzula domyślna z nazwą firmy; prawdziwa zgoda przechodzi bez zmian; migracja przelicza czekające aplikacje.
- Sprzedaż i obsługa klienta przechodzą filtry; przy ustawionym wykluczeniu nadal są pomijane; social media wykluczone.
- CV: od najnowszego; ranking z oferty decyduje o długości opisu; stanowiska opcjonalne tylko na życzenie modelu; tylko „Kraków” w kontakcie; jedna strona.
- Adres firmy: strona z nazwą firmy i adres w jej domenie (IOD pominięty); obca strona z podobną nazwą odrzucona; mail „w nawiązaniu do ogłoszenia … (link)”; adres zgadnięty → bez autopilota; liczby w linkach nie są zgłaszane przez kontrolę prawdy.
- Agregatory: Adzuna i Jooble — poprawne parametry (Kraków, promień z ustawień), bez klucza „czeka na klucz”.
- Import wiedzy: z eksportu tylko wiadomości użytkowniczki z rozmów o pracy; niepewne i zarobki nigdy nie trafiają do bazy; dopisywanie bez duplikatów; uzupełnienia z pliku idempotentne.

Nie sprawdzono tu: prawdziwych odpowiedzi Jooble, Adzuny i Brave, prawdziwych stron firm.


# Weryfikacja 2.8.2

Data: 2026-11-12. Wynik: `test_rekrutacja` — 50 testów zaliczonych; `test_sebastian`, `test_dodatki`, `test_whatsapp` zaliczone.

- Najwyżej 3 punkty przy stanowisku, w kolejności od modelu; kursy od najnowszego (bez roku na końcu).
- Profil pod ofertę: przechodzi tylko tekst bez liczb i narzędzi spoza faktów; zapisany jako wersja Sebastiana.
- Edycja CV: własne punkty i opis, ukrycie stanowiska, przywrócenie wersji Sebastiana; brak zmian nie tworzy „własnej wersji”; zatwierdzona aplikacja wraca do zatwierdzenia; wysłanej nie można zmienić.
- Podgląd: CV z prawdziwymi danymi mieści się na jednej stronie i jest wypełnione.


# Weryfikacja 2.8.3

Data: 2026-11-12. Wynik: `test_rekrutacja` — 57 testów zaliczonych; `test_sebastian`, `test_dodatki`, `test_whatsapp` zaliczone.

- Klauzula RODO: luka po „stanowisko” uzupełniona, dwie zgody w jednym zdaniu, bez stanowiska — bez „na stanowisko”.
- Język: formy męskie, przesadne obietnice i zdania bez sensu wykrywane; „działem”, „jestem gotowa” nie są błędem.
- List z formami męskimi → druga próba → list z faktów (bez błędów); mail zawsze z szablonu, „list motywacyjny”.
- List PDF: dane nadawczyni nad treścią, „Dotyczy”, „Z poważaniem”, klauzula RODO; jedna strona (sprawdzone wizualnie).
- Oferta: wynagrodzenie tylko z treści ogłoszenia, dopasowanie wymagań (mam/częściowo/brak), strona aplikacji z dojazdem i pobieraniem.
- Migracja: czekające aplikacje przygotowane od nowa, jednorazowo.
- Izolacja: przy `SEBASTIAN_TESTY=1` kontekst dodatku nie wywołuje `security` (ani odczytu, ani zapisu); próbne hasła z dawnych testów są ignorowane; brak hasła skrzynki nie psuje kolejki (zatwierdzone czekają).


# Weryfikacja 2.8.4

Data: 2026-11-12. Wynik: `test_rekrutacja` — 63 testy zaliczone; `test_sebastian`, `test_dodatki`, `test_whatsapp` zaliczone.
Przypadki z prawdziwej skrzynki: list „Droga Agnieszko… przygotowywałaś” odrzucony i zastąpiony listem z faktów; eRecruiter „Czy to Twoja
aplikacja?” → potwierdź aplikację (mimo że model mówi „zaproszenie”); „Twoje zgłoszenie trafiło…” → potwierdzenie; „skontaktujemy się
wyłącznie z wybranymi” → potwierdzenie (nie odmowa); Pracuj.pl „sprawdź kompetencje innych kandydatów” → reklama; prawdziwe zaproszenie
z adresu no-reply i prawdziwa odmowa rozpoznane; „&nbsp;” usunięte, przycisk potwierdzenia wyciągnięty; migracja poprawia zapisane wiadomości.


# Weryfikacja 2.8.5

Data: 2026-11-12. `test_rekrutacja` — 65 testów zaliczonych; pozostałe zestawy zaliczone. Wyjaśnienia ze zrzutu Agi porządkowane (bez „FAKTY”, „kandydatka”, powtórzeń wymagania); wymaganie spoza treści ogłoszenia pomijane; stara analiza odświeżana raz.


# Weryfikacja 2.9

Data: 2026-11-12. `test_rekrutacja` — 70 testów zaliczonych; pozostałe zestawy zaliczone. Owca: rano raz, przypomnienie w pierwszym tygodniu, potem tylko w tyle, gratulacje raz, nic w weekend; link z celem tylko z tokenem i z dnia maila; daty z terminów (20.11, 17 listopada, jutro; 10.00 h to godzina); etapy zaproszenie → dzień rozmowy → jak poszło → oferta → przyjęcie (z potwierdzeniem) → koniec, każdy mail raz. Maile i karta „Dziś” obejrzane w przeglądarce.


# Weryfikacja 2.10

Data: 2026-11-12. `test_rekrutacja` — 75 testów zaliczonych; pozostałe zestawy zaliczone. Alert Pracuj.pl: 4 oferty w mailu → 2 w kolejce (bez kierowcy i bez Bochni przy 20 km), firma z treści maila, bez powiadomień, bez powtórek; potwierdzenie z portalu i mail od pracodawcy nie są alertem. CBOP: bez nazwy partnera i w dzień nic; wieczorem zapytanie z Partner i Wojewodztwo 12, ZIP z JSON → oferta z e-mailem urzędu gminy (magazynier i Tarnów odfiltrowane), raz na dobę, „Niepoprawna autoryzacja” rozpoznana. Zakładka i strona „Więcej ofert” działają; mail „Mam pomysł!” wychodzi dopiero w następny dzień roboczy rano, raz. Strukturę zapytania CBOP oparto na instrukcji ePraca (wersja 3); prawdziwego połączenia z CBOP nie sprawdzono (wymaga nazwy partnera).


# Weryfikacja 2.11

Data: 2026-11-12. `test_rekrutacja` — 77 testów zaliczonych; pozostałe zestawy zaliczone. Raport wieczorny: HTML z owcą wieczorną, odpowiedzi, lista wysłanych, przycisk do panelu, linia owcy w wersji tekstowej. Powiadomienie o zaproszeniu: HTML z owcą, streszczeniem, terminem i linkiem do wiadomości. Oba obejrzane w przeglądarce.


# Weryfikacja 2.12

Data: 2026-11-13. `test_rekrutacja` — 83 testy zaliczone; pozostałe zestawy zaliczone. Gemini (symulowane API): wybór modelu (najnowszy stabilny flash), bez klucza zero zapytań, w zapytaniu brak imienia, nazwiska, e-maila i telefonu, podpis dopisany lokalnie, 429 → przerwa i list lokalny, dzienny limit i wyłącznik, czekający list napisany na nowo raz (z PDF). Prawdziwego klucza Gemini nie sprawdzono.

# Weryfikacja 2.12.1

- `Rewrite2121.test_backoff_grows_and_resets` — przerwy po 429 rosną od ok. minuty, zerują się po sukcesie.
- `Rewrite2121.test_local_text_not_marked_as_gemini` — bez odpowiedzi Gemini list nie jest oznaczany jako przepisany.
- `Rewrite2121.test_command_rewrites_all_and_keeps_approved` — `przepisz` przepisuje czekające, zatwierdzone tylko z flagą.
- W testach tempo (`PACE`) wyłączone; bez sieci.

# Weryfikacja 2.13

`Conversation213` (bez sieci, model udawany):
- „nie mam dziś czasu” bez modelu → pytanie o termin, owca milczy do końca dnia; „w czwartek o 10” → przypomnienie 12.11 10:00;
- odpowiedź modelu: przerwa, przypomnienie, pamięć; kolejna wiadomość ma w poleceniu historię i pamięć; cel dnia z rozmowy; bez powtórek w pamięci;
- zły rodzaj gramatyczny → poprawka, potem reguły;
- mail od Agi: odpowiedź w tym samym wątku, bez cytatu, obcy nadawca pominięty, bez podwójnej odpowiedzi, wyłączenie w ustawieniach;
- WhatsApp od Agi przez `dodatki_host.on_message` → odpowiedź na jej numer; „/…” i obce numery przechodzą dalej;
- przypomnienie wychodzi raz i kończy przerwę; dni przerwy nie przerywają serii;
- wiadomość o kryzysie → troska i telefon zaufania, bez modelu i bez pchania;
- rozpoznawanie terminów (dzień tygodnia, „jutro wieczorem”, „za tydzień”, data); strona Rozmowa w panelu.

# Weryfikacja 2.13.1

`GeminiLimits2131`: kolejność modeli (flash → starszy flash → flash-lite, bez preview i pro); dzienny limit (QuotaFailure *PerDay*) blokuje model do rana i następne zapytanie idzie innym; 503 → krótka przerwa i inny model; `retryDelay` z odpowiedzi Google; gdy wszystkie odpoczywają — przerwa bez zapytań; przepisywanie nie woła modelu lokalnego.

# Weryfikacja 2.14.3

`test_gwaranci.Naprawy2143`: cal.com odrzuca formularz → druga, prostsza próba, potem prośba mailem do tego samego gwaranta (z .ics), błąd w WhatsAppie i w meta; adept bez maila → droga mailowa bez cal.com; kolejka maili (ponowienie w `periodic`, komunikat „wyszedł za 2. razem”, złe hasło bez kolejki); SMTP: zerwane połączenie → 587, 587, 465; złe hasło → jasny błąd; domyślna skrzynka Sebastiana.

# Weryfikacja 2.14.4

`Naprawy2143.test_calcom_test_pokazuje_szczegoly`: `calcom test` pokazuje wolne terminy, ostrzeżenie o ukrytym wydarzeniu i pełną odpowiedź cal.com na odmowę (kod 400, pole obowiązkowe).
`test_mail_szablon`: układ, pomijanie pustych wierszy, jeden przycisk główny, ucieczka HTML, linki, list z podpisem; `Naprawy2143.test_maile_w_eleganckim_stylu`: maile Gwarantów w nowym stylu, bez emoji w tytule.

# Weryfikacja 2.15.1

`test_kalendarz_apple`: instrukcja Apple w panelu; link-zaproszenie iCloud → podpowiedź; Google + Apple (webcal→https) razem zapisane i odczytane.

# Weryfikacja 2.16

`Feedback216`: nauka bez modelu (programy z wymagań, bez Excela), z modelem tylko hasła obecne w ofercie lub słowach Agi, angielski (ogłoszenie po angielsku, „biegły angielski”), automatyczne pominięcie nowej oferty i ostrzeżenie dla dodanej ręcznie, oznaczanie czekających, panel: karta uwagi, „Zapisz i pomiń”, sekcja w Ustawieniach i usuwanie zasady.

# Weryfikacja 2.16.2

`Details2162`: wycinanie sekcji z ogłoszenia, analiza bez modelu i z uciętą odpowiedzią (druga próba Gemini), uzupełnianie starszych ofert w tle z dopasowaniem, linki Edge tylko na Windows i tylko przy włączonym ustawieniu.

# Weryfikacja 2.16.3

`Truth2163`: opis z ogłoszenia (CMS, Agile, 3. osoba) odrzucony po jednej poprawce, zatwierdzone zdania przechodzą; gotowe CV cofnięte w tle; „Kraków”/„AI” nie trafiają i są czyszczone, ostrzeżenia liczone od nowa; ogólna uwaga bez zasady i bez modelu; zapis w panelu od razu z „✓ Zapisane”. `Improvements282.test_tailored_profile_only_from_facts` zaktualizowany do zasad 2.16.3.

# Weryfikacja 2.17

`Look217.test_kolory_panelu`: domyślnie bordo, zmiana na zieleń w ustawieniach, nieznana wartość → bordo.

# Weryfikacja 2.18

`Pool218`: uzupełnienie faktów podmienia punkty i zostawia daty, dodaje brakujące stanowiska, kurs EFG tylko raz, MS Office;
dłuższe opisy i wzory profilu trafiają do faktów dla listów, ale nie do wyboru punktów CV; wybór 3–5 punktów; „Edytuj CV” pokazuje
całą listę i zapisuje zaznaczone + własny punkt; ustawienia nie gubią opisów i wzorów; opis profilu w 1. osobie z liczbą z faktów przechodzi.

# Weryfikacja 2.19

`Commute219` (usługi map udawane, w testach nigdy prawdziwy internet): 4 czasy dojazdu i przyjazd na 8:00 w dzień roboczy; reguła
„komunikacją > 60 i samochodem > 50, chyba że netto > 6500”; przeliczanie pensji brutto/godzinowej; oferta automatyczna z za długim
dojazdem odłożona; czekające oferty dostają dojazd i jawny procent (60/40); strona oferty z kartą dojazdu i składnikami; plik .reg dla Chrome;
w Edge zwykły link; ogłoszenie jak na portalu (nagłówki, punkty, bez menu i „podobnych ofert”); opis profilu: od 2. zdania 1. osoba;
staż z dat; ponowne wgranie danych 2.18 nie nadpisuje poprawek Agi.

# Weryfikacja 2.19.1

`Commute219.test_too_far_rule`: komunikacją ≥ 70 min albo samochodem > 40 min — odpada; 69 i 40 zostają; pensja > 6500 netto — zostaje; tryb „i”.

# Weryfikacja 2.19.2

`Pay2192`: 7000 brutto → 5101,67 netto, 9785 → 7001, 4806 → 3606 (jak kalkulatory płac 2026); B2B bez przeliczania; kolejność: UoP ≥ 5000 netto od najwyższej, potem reszta z pensją, na końcu bez pensji; strona oferty pokazuje kwotę na rękę.

# Weryfikacja 2.20

`Star220`: gwiazdka włącza i zdejmuje się na stronie oferty, oferta pojawia się w zakładce „★ Ważne” z licznikiem, bez tokenu CSRF nic się nie zmienia, przekierowanie tylko w obrębie panelu.

# Weryfikacja 2.20.1

`Pool218.test_aga_can_choose_more_than_five`: 8 zaznaczonych punktów trafia do CV w całości, CV dalej na jednej stronie.

# Weryfikacja 2.20.2

`Commute219.test_commute_counted_on_open_and_while_queue_is_busy`: dojazd i procent liczą się przy otwarciu oferty i w tle, także gdy w kolejce czekają nowe oferty.

# Weryfikacja 2.21

`Centrum221`: rozpoznawanie pliku aktualizacji i wersji (z podpowiedzią, co napisać w czacie), złe hasło, cała aktualizacja z postępem i historią, nieudana aktualizacja zostawia poprzednią wersję, skrót na pulpit, CSRF.

# Weryfikacja 2.22

`Traits222`: części uzupełnień wgrywają się raz (poprawki Agi zostają), ustawienia nie nadpisują zmian Agi, dopasowanie cech z ogłoszenia (także bez modelu), sekcja „Cechy” w CV, wybór cech w „Edytuj CV”, kolejność i oznaczenie dobrze płatnych w „Do zrobienia”.

# Weryfikacja 2.23

`Courses223`: domyślnie wszystkie kursy, wybór ogranicza CV do zaznaczonych, „Edytuj CV” pokazuje listę i zapisuje wybór Agi.

# Weryfikacja 2.24

`NoSkills224`: CV bez „Umiejętności”, z „Cechami” (bez puli cech — po staremu), dopasowanie „kultury osobistej”, czekające CV układane na nowo jeden raz.

# Weryfikacja 2.25

`Fixes225`: usunięcie i dodanie cechy, nowe brzmienie osiągnięć (punkt i opis do listów), 12 zaznaczonych cech zostaje, CV poprawione ręcznie dostaje nowe brzmienie awansu.

# Weryfikacja 2.26

`Rodo226`: klauzula widoczna w „Edytuj CV”, wersja Agi zapisuje się i trafia do PDF, puste pole przywraca klauzulę Sebastiana.

# Weryfikacja 2.27

`Crash227`: strona oferty z niepełnym dojazdem (bez roweru/pieszo), z dojazdem i dopasowaniem w złym formacie oraz z czasem jako liczbą zmiennoprzecinkową otwiera się; błąd 500 pokazuje czytelną stronę i trafia do `bledy.log`. Dodatkowo ręczny test z ok. 2700 kombinacjami nietypowych danych — bez błędów.

# Weryfikacja 2.28

`Konto228`: rozpoznanie po wzorze imie.nazwisko@inpartners.pl (wielkość liter, polskie znaki, tylko domena firmowa); pełna droga adepta (mail → link → hasło → wylogowanie → logowanie) i gwaranta (po haśle onboarding); link jednorazowy, unieważniany nowym i wygasający po 48 h; nieznany mail → prośba → przypisanie przez administratora z wysyłką linku; limit wysyłki linków, blokada po 8 złych hasłach na 15 minut, CSRF; polecenia `wspolny`, `maile` i WhatsApp „gwaranci wspólny link”.

# Weryfikacja 2.29

`test_glosowki.py`: paczka 3 głosówek (2:15) → podsumowanie z „Pyta o” i „Do zrobienia” + pytanie → „tak” → cała treść; krótkie i rozdzielone w czasie głosówki pominięte; dwie osoby osobno („tak” pyta od kogo); „nie”, „treść N”, „głosówki”; „tak” łapane tylko jako odpowiedź na nasze pytanie; cisza nocna; model niedostępny → po 3 próbach wiadomość bez podsumowania; działanie wstecz tylko dla Witolda Lipko z 22.11 (wszystkie jego głosówki w jednej paczce), potem tylko nowe; brak jego głosówek → informacja; polecenie `wstecz`; długi tekst dzielony na części ≤ 3500 znaków i zapisany w całości; grupy i własne głosówki pomijane.

# Weryfikacja 2.30

`test_pamiec.py`: osoby z listy WhatsAppa; eksport ChatGPT (tylko wiadomości osoby, ukryty numer karty), Claude, Gemini; dzielenie długich tekstów; fakty z łączeniem powtórek i profil w kategoriach; codzienne pytania o 19:00 (raz dziennie, właściciel i rodzina osobno) i odpowiedzi „1 tak, 2 nie — …” z poprawką i księgą poprawek; poprawki ważniejsze przy składaniu profilu; nauka z rozmów (bez komend); „co o mnie wiesz”, „pytaj mnie”, „wszystko się zgadza”; pamięć w odpowiedziach tylko o pytającym; `ctx.memory` i `ctx.send_to` z uprawnieniami; folder wrzuc-tutaj i start z Profilu wiedzy; `wgraj` z Terminala zostawia oryginał; gramatyka odpowiedzi; zakładka w panelu (pytania, wgrywanie, wklejanie, poprawki) i w panelu Agi tylko jej pamięć. Ręcznie: zakładka w prawdziwym panelu głównym i w panelu Rekrutacji (z kafelkiem w Centrum).

# Weryfikacja 2.31

`test_wysylka_pliku.py`: wyszukanie osoby po imieniu, numerze i „ja”; wiadomość i PDF w kolejce w dobrej kolejności, do właściwego numeru, oryginał zostaje; nieznana osoba i brak pliku; budowa dokumentu WhatsAppa (nazwa bez znacznika czasu, typ application/pdf).

# Weryfikacja 2.32

`test_obserwacja_konta.py`: rozpakowanie głosówek znikających i jednorazowych; pobieranie świeżych głosówek z historii (starsze bez nagrania); zapis numeru konta i długości, log przy błędzie przepisania i braku nagrania; lista dodatkowych numerów i ścieżki sesji; `wa-watch login --numer` zapisuje numer, `status` go pokazuje; tik dodatkowego konta zapisuje wiadomości i raz ostrzega o wylogowaniu; podsumowanie głosówki z numerem, na który przyszła.

# Weryfikacja 2.33

`test_obserwacja_konta.py` (Fixes233, Forwarded): strażnik połączenia obserwacji (ponowne łączenie po 3 min, co 5 min, jedna wiadomość po 30 min); naprawa nazw rozmów błędnie nazwanych imieniem właściciela; przekazana głosówka → potwierdzenie, podsumowanie (także w ciszy nocnej) i pytanie o całą treść.

# Weryfikacja 2.34

`Tools234`: zmiana nazwy MS Office → Pakiet Microsoft Office bez duplikatu; wybór więcej niż 7 narzędzi; sekcja „Narzędzia” w „Edytuj CV” zapisuje wybór; w CV tylko zaznaczone narzędzia.

# Weryfikacja 2.35

`test_biblioteka.py`: wyszukiwanie bez polskich końcówek i znaków, tylko we własnej bibliotece, bez faktów o osobie; nowszy materiał wyżej, „nieaktualne” pomijane; „poradnik:” na WhatsAppie → PDF wysłany jako dokument; „wyjaśnij:” od Agi → odpowiedź do Agi; pusta biblioteka i brak trafień; fragmenty w zwykłych odpowiedziach; panel: wgranie do biblioteki z rokiem, zlecenie, pobranie PDF (cudzego nie); folder `biblioteka` i polecenie `poradnik`.

# Weryfikacja 2.36

`Fixes236`: JSON-LD JobPosting → firma/stanowisko/miasto/wynagrodzenie na stronie bez treści HTML; nagłówki przeglądarki; firma z tytułu strony bez modelu; ukryte stanowisko zostaje ukryte po drugiej edycji; przycisk zapisu także pod profilem; różne oferty → różne punkty; gastronomia 2 punkty, ręcznie Aga może więcej.

# Weryfikacja 2.36.1

`Fixes236.test_links_pasted_with_brackets_are_cleaned_and_repaired`: `clean_url` usuwa „>”, „<…>”, `&gt;`, cudzysłów, kropkę i nawias bez pary; adres z nawiasem w parze zostaje; naprawa bazy czyści adres i śmieciową treść (bez ruszania wysłanych).

# Weryfikacja 2.36.2

`Fixes236.test_rate_limit_block_is_recognised_paced_and_retried`: 429 Cloudflare → komunikat i 45 min przerwy bez zapytań; pusta strona pracuj.pl bez JobPosting → błąd zamiast śmieciowej treści; odstęp 30 s tylko dla pracuj.pl; `junk_text`; jednorazowe czyszczenie starych śmieci (bez ruszania dobrych i pominiętych); ponowienie zablokowanych po 15 min.

# Weryfikacja 2.36.3

`Fixes236.test_queue_waits_while_portal_pauses_and_429_items_return`: oferty z 429 wracają do kolejki; w czasie przerwy pracuj.pl kolejka bierze inne oferty, po przerwie wraca do pracuj.pl; `pauses()` dla strony „Dziś”.

# Weryfikacja 2.37

`test_porownania`: kwoty i nazwy ryzyk; polisa bez danych osobowych do modelu, wiek z PESEL-u, składka kwartalna → miesięczna; konstelacja tańsza od jednej firmy, wyceny bez wkładu odrzucane, limity z OWU dzielą ryzyko między firmy, braki; cały przebieg do PDF + ZIP (treść PDF, załączniki); strony i formularze; zakładka tylko w panelu Andrzeja.

# Weryfikacja 2.38

`test_porownania.Portals` (udawany portal w prawdziwej przeglądarce): logowanie z kodem i „zapamiętaj urządzenie”, kod w „gołym” polu (jak SMS), logowanie dwuetapowe bez kodu, złe hasło z komunikatem portalu, bezpiecznik „Wyślij wniosek”. `PortalCodes`: kod z treści maila, kod z WhatsAppa (prośba → odpowiedź → logowanie), dodawanie portali, hasła tylko w Pęku kluczy. Strona „Portale towarzystw”.

# Weryfikacja 2.39

`test_kampanie` (udawany serwer IMAP, CalDAV i baza WhatsAppa): kampania z personalizowanych tematów, odbiorcy, odpowiedzi (także z innego adresu), zwrotki i automaty, newsletter i poczta prywatna pominięte, etykiety, lista „nie wysyłać”, nic nie znika bez decyzji, automatyczne odhaczenie po Twoim mailu, lejek i cel, szkic, poranna linijka; kalendarz (principal → home → kalendarze → wydarzenia), dopasowanie po adresie i nazwisku, złe hasło; WhatsApp po numerze i nazwie czatu, bez grup, bez dubli; panel: pulpit, nazwanie kampanii, odpowiedzi i decyzje, osoba, etap ręcznie, CSV; brak zakładki u Agi.

# Weryfikacja 2.40

`test_kampanie.Plan240`: plan ze skryptu wysyłki (bez odbiorców), import → kampanie główne z typem, warianty jako podkampanie (przejęte propozycje + mała paczka poniżej progu), odpowiedź z małej paczki łapana po imporcie, statystyki łączne, ponowny import bez dubli; panel: pulpit z podkampaniami, „Dołącz” nowej paczki, strona kampanii głównej i podkampanii; migracja starej bazy.

# Weryfikacja 2.40.1

`test_kampanie.CentrumTile`: w Centrum dokładnie jeden kafelek „Kampanie” (po „Sebastianie”), adres panelu + /kampanie, bez osobnego kafelka Porównań.

# Weryfikacja 2.40.2

`test_kampanie.OddHeaders2402`: surowe nagłówki UTF-8 (adresat i temat z polskimi znakami) → poprawny odbiorca i kampania; zepsuta data nie zatrzymuje czytania; „do zrobienia” pomija nienazwane paczki.

# Weryfikacja 2.41

`test_kalkulacje`: formularz → osoby (daty w kilku formatach, wiek, kody zawodów z klasy), atrapa portali (Warta: kod ze słownika, przeładowanie po zmianie osoby, adres API z ruchu sieciowego; Leadenhall: data dd-mm-rrrr), dobór (najpierw PZ, potem życie; KPP = reszta budżetu; obecna polisa w P2; ponad budżet; brakujący portal), PDF-y wybranych wariantów, wycinki o wymiarach z crop_*.py, slajdy PPTX z rekomendacją, ZIP, awaria jednego portalu, przeliczenie budżetu bez portali, zakładka (formularz, wynik, pliki bez wyjścia poza folder, ustawienia), jeden kafelek w Centrum.
