# Sebastian 2.40 — Kampanie: główne i podkampanie

Mniej bałaganu: na pulpicie tylko **kampanie główne** (np. „Rekrutacja – pośrednicy finansowi”, „Prywatne L4 – szkolenia dla firm”,
„Firmy – flota, grupówki, NNW, nieruchomości”), a pod każdą jej **podkampanie** — warianty maila (flota, grupowe, NNW dzieci…).
Lejek, cel, odpowiedzi i lista ludzi kampanii głównej liczą wszystkie jej podkampanie razem.

```
python sebastian.py dodatek kampanie importuj ~/Downloads/kampanie_inpartners.json
```
(działa też ze skryptem: `importuj ~/Downloads/Wysylka_WSZYSTKO_inPartners.bat` — Sebastian bierze z niego tylko nazwy kampanii i tematy, bez list odbiorców).

- Paczki, które Sebastian już znalazł w Wysłanych, trafiają pod właściwą kampanię — także małe (poniżej 15 maili).
- Nowa paczka spoza planu: na pulpicie „…albo to podkampania: [kampania] → Dołącz”.
- Na stronie kampanii: tabela podkampanii (temat, adresów, odpowiedzi, spotkania); w ustawieniach podkampanii „Należy do kampanii”.
