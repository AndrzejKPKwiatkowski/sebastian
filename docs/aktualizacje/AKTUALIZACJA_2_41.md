# Sebastian 2.41 — Kalkulacje ubezpieczeń

Nowy kafelek **Kalkulacje** w Centrum dowodzenia (i zakładka w panelu Andrzeja). Panel Agi bez zmian.

1. Wpisujesz klienta: osoby (imię, data urodzenia, zawód, rodzaj pracy, lata ochrony, kredyt), budżet, stałe koszty i polisę, która może zostać.
2. Sebastian otwiera po kolei Vienna (Salsa), Wartę (eAgent), Simpleę i Leadenhall. Loguje się sam, jeśli hasło jest w Pęku kluczy
   (`python sebastian.py dodatek porownania portal-haslo <portal>`). Jeśli go nie ma, czeka, aż zalogujesz się w oknie, i pisze o tym na WhatsAppie.
3. Liczy warianty (życie × poważne zachorowanie, świadczenie L4 4000/3000 zł) skryptami Andrzeja i układa 3 propozycje w budżecie:
   - P1: Warta + Simplea + Leadenhall
   - P2: obecna polisa zostaje (albo Warta) + Leadenhall + KPP
   - P3: Vienna + Leadenhall + KPP

   Gdy budżet nie starcza, obniża najpierw PZ, potem życie, potem L4, a na końcu KPP. KPP dostaje resztę budżetu.
4. Wskazuje najlepszą propozycję (★), pobiera PDF-y wybranych wariantów, wycina z nich fragmenty (te same pola co crop_*.py)
   i składa **slajdy PPTX w stylu inPartners** (tło, logo PARTNERS i strzałki z prezentacji „Audyt Ubezpieczeń”, tytuły Montserrat,
   treść Open Sans, 16:9) oraz paczkę ZIP z PDF-ami i wycinkami.

Jednorazowo uzupełnij w **Kalkulacje → Ustawienia portali**:
- adres strony „Konfiguracja wariantu” zapisanej kalkulacji Warta Ochrona (szablon),
- id kalkulacji-szablonu Simplea.

Sprawdzenie jednego portalu: `python sebastian.py dodatek kalkulacje sprawdz warta`.

Tylko liczy i drukuje kalkulacje. Nie składa wniosków, nie zawiera umów, niczego nie wysyła do klienta.
