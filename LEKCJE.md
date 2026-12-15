# Lekcje laboratorium

Krótkie wnioski z wyników, które mają zmieniać to, co testujemy. Agenci czytają ten plik przed planowaniem hipotez.

## 2026-12-15 — HOLDOUT di_cross BTC 4h: niezaliczony
- W próbie (2017–2024): mocny kandydat. Spełniał c1–c11, przeszedł opóźnienie, przesunięcie i walk-forward, działał na ETH i SOL. VALID +0,13 R na transakcję, po kosztach MEXC +0,12 R.
- HOLDOUT (2025-01-01 – 2026-12-14): 331 transakcji, −0,05 R na transakcję po kosztach MEXC (t = −0,56). Rok 2025: −24,7 R, rok 2026: +8,9 R.
- Wniosek: cienka przewaga (~0,1 R) w podążaniu za trendem na BTC z lat 2017–2024 to w dużej części reżim rynku, a nie trwały mechanizm. Kolejne warianty trendu BTC z podobnie cienką przewagą mają małą szansę.
- Co robimy inaczej:
  - szukamy mechanizmów z wyraźniejszą przewagą na transakcję (≥ 0,2 R po kosztach),
  - c6 wymaga teraz większości monet, a nie jednej,
  - c11 liczy efektywną liczbę prób,
  - mocni kandydaci od razu trafiają do obserwacji na nowych danych.

## 2026-12-15 — strategia bota K1 (Trap DTR + filtr połowy kanału 44 dni, 30 min, cel 3R)
- Dokładne ustawienia bota (trap 40 min, 44 dni, 3R) na 11 monetach, lata 2017–2024: 2283 transakcje, średnio −0,04 R przy kosztach bazowych i −0,07 R przy kosztach MEXC (t = −2,27). Suma przy kosztach MEXC: −163 R.
- Siatka 27 ustawień: tylko DOGE dostała „słaba”, pozostałe monety „odrzucona”. Wybranie DOGE po fakcie byłoby dopasowaniem do wyniku (1 z 11 rynków, t = 1,7).
- Test w przód bota (+0,40 R z 32 transakcji) mieści się w szumie. Losując 32 transakcje z rozkładu z lat 2017–2024, średnia ≥ +0,40 R wychodzi w ok. 4–6% prób.
- Wniosek: nie budować kolejnych wariantów K1 bez nowego mechanizmu. Bot zostaje w trybie papierowym, dopóki test w przód nie zbierze ok. 120 transakcji.
