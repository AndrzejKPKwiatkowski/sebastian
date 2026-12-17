# Sebastian 2.46.6 — Warta: sumy bez usuwania kolumn

- Usuwanie zbędnego wariantu (removeVariant) Warta odrzucała błędem HTTP 500, więc sumy w ogóle nie były wysyłane (dziennik 17.12).
- Teraz Sebastian nie usuwa kolumn: sumy idą zapytaniem saveRisk do wariantu z ostatniej kolumny — tego, którego składkę czyta.
- Szablon w eAgencie zostaje bez zmian.
- Gdy Warta odrzuci zmianę sumy, w dzienniku jest odpowiedź serwera.
