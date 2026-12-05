# Sebastian 2.45.4 — zawody przez model, Warta bez błędu szpitala

- **Zawód (Warta i Leadenhall):** planer wpisuje zawód własnymi słowami. Sebastian pobiera AKTUALNĄ listę zawodów z portalu,
  wybiera ok. 40 podobnych pozycji i lokalny model wskazuje najbliższą. Do modelu idzie tylko zawód i nazwy z listy — bez danych klienta.
  Gdy model poda coś spoza listy albo go nie ma, Sebastian dopasowuje regułami (też po odmianie: „pracownik biurowy” → „Pracownik obsługi biurowej”).
  Raz dopasowany zawód Sebastian pamięta; gdy towarzystwo usunie kod z listy, dopasowuje od nowa. W dzienniku widać, skąd jest wynik
  (lista / model / reguły / pamięć).
- **Warta:** po wyłączeniu „Pobytu w szpitalu” portal chowa wiersz „… w wyniku choroby”. Sebastian czyta listę wierszy od nowa po każdym kliknięciu.
- Zawiera wszystko z 2.45.2 i 2.45.3.
