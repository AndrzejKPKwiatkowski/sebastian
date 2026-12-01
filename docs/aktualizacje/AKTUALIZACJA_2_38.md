# Sebastian 2.38 — Sebastian sam loguje się do portali towarzystw

Panel Andrzeja → Porównania → **🔐 Portale towarzystw**.

| Portal | Adres | Kod |
|---|---|---|
| Warta eAgent | https://eagent.warta.pl/ | z maila (Sebastian czyta skrzynki) |
| Vienna Life vLife | https://vlife.viennalife.pl/ | bez kodu |
| Leadenhall LIS | https://lis.leadenhall.com/… | bez kodu |
| Generali | https://portal.generali.pl | SMS — Sebastian pyta na WhatsAppie, odpisujesz sam kod |

Pierwsze uruchomienie (Terminal na Macu):

```
cd ~/SebastianSystem/sebastian-start && source .venv/bin/activate
python sebastian.py dodatek porownania przygotuj            # raz: Playwright (sterowanie przeglądarką)
python sebastian.py dodatek porownania portal-haslo warta    # login i hasło → Pęk kluczy; tak samo vienna, leadenhall, generali
python sebastian.py dodatek porownania zaloguj wszystkie     # test logowania (dopisz --widac, żeby patrzeć)
python sebastian.py dodatek porownania nagraj warta          # nagranie kalkulatora → plik dla Claude'a
```

- Każdy portal ma własny profil przeglądarki — sesja i „zapamiętane urządzenie” zostają, więc kody są potrzebne rzadziej.
- Hasła tylko w Pęku kluczy macOS (usługa „SebastianPortale”), nigdy w plikach.
- Nowy portal: `portal-dodaj unum "Unum" https://adres mail unum` (kod: mail / sms / brak; na końcu fragment nadawcy maila z kodem).
- Bezpiecznik: Sebastian nie klika niczego, co wysyła wniosek, zawiera lub podpisuje umowę albo płaci.
- Następny krok: z nagrań (`nagraj`) powstają automaty kalkulatorów — wyceny trafią prosto do porównania.
