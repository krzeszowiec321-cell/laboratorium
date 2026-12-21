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

## 2026-12-16 — indeks dolara (DXY) jako wskazówka dla BTC
- W tej samej chwili związek jest, ale słaby i zmienny. Korelacja dziennych zmian 2017–2024: od +0,09 (2017) do −0,36 (2022), w 2024 −0,02. Godzinowo w 2021–2024: −0,085 w tej samej godzinie.
- Wyprzedzenia brak. Zmiana DXY w godzinie t nie mówi nic o BTC w t+1..t+3 (korelacje 0,000 do −0,009). Na danych dziennych na 18 kombinacji (1, 5, 20 dni wstecz i do przodu) tylko jedna miała |t| ≈ 2 w 2017–2020 i nie powtórzyła się w 2021–2024.
- Filtr „BTC long tylko przy słabym dolarze (DXY < SMA50)” był dużo gorszy od trzymania: 2017–2020 +11% wobec +575%, 2021–2024 −13% wobec +224%. W 2021–2024 BTC rósł nawet szybciej przy mocnym dolarze (t = −1,3, nieistotne).
- Wniosek: DXY nie służy do wybierania kierunku na BTC. Może być tylko tłem, które pokazuje, że rynek reaguje na dane z USA.

## 2026-12-18 — DAX: wybicie pierwszej świecy po otwarciu o 9:00 (pomysł użytkownika)
- Reguła: świeca 9:00 (5, 10 lub 15 min). Gdy następna zamknie się powyżej jej szczytu (albo poniżej dołka), wejście long (short) na otwarciu kolejnej świecy. SL na drugim końcu pierwszej świecy, TP 1R / 1,5R / 2R / 3R albo wyjście na koniec sesji (17:30). Koszt: spread 1,5 pkt i poślizg. W jednej świecy 5m najpierw liczony stop.
- 2013-10–2020 (ok. 700–810 transakcji): wszystkie warianty 5m i 10m ujemne, od −0,07 do −0,14 R na transakcję, część z t ≈ −2 do −2,7. Na 15m od −0,07 do +0,05 R, nieistotnie.
- 2021–2024 (ok. 410–430 transakcji): wyniki wokół zera, od −0,11 do +0,16 R, żaden z t > 1,3.
- 120 wariantów (świeca 5/10/15, poziom knot/korpus, tylko 2. świeca albo do 10:00, SL za 1. świecą albo za świecą sygnału, 5 wyjść): dodatni w obu okresach tylko 1, istotnie dodatni w obu — 0. Koszt to ok. 0,08 R na transakcję przy 5m (mediana ryzyka 25 pkt), a przed kosztami wynik jest blisko zera.
- Wniosek: w tej formie brak przewagi. Zgodne z ORB na złocie z GitHuba i z ujemnym CRT. Ewentualne filtry (luka na otwarciu, reżim zmienności, dzień tygodnia) tylko przez pełny protokół, bo łatwo o dopasowanie do historii.

## 2026-12-19 — ropa WTI: wybicie pierwszej świecy (pomysł użytkownika, ta sama reguła co DAX)
- Wariant 1: pierwsza świeca o 17:00 czasu polskiego, wyjście najpóźniej o 20:00. Wariant 2: otwarcie NYMEX o 9:00 w Nowym Jorku (15:00 u nas), wyjście najpóźniej o 14:30 NY. Koszt: spread 0,04 USD i poślizg; w jednej świecy 5m najpierw liczony stop. Dane: 2011–2023 (2024 jeszcze niepobrany).
- 17:00–20:00: wszystkie 120 wariantów ujemne w obu okresach. Dosłowna reguła 5m: od −0,17 do −0,23 R na transakcję w 2011–2020 (t do −7,6) i ok. −0,2 R w 2021–2023. Na 10m i 15m od −0,07 do −0,15 R.
- Otwarcie NYMEX: jeszcze gorzej, od −0,11 do −0,34 R, wszystkie 120 wariantów ujemne.
- Koszt (spread) to 0,20–0,25 R na transakcję przy świecach 5m, bo zakres pierwszej świecy jest mały. Przed kosztami wynik jest bliski zera.
- Wniosek: brak przewagi. Wybicie pierwszej świecy nie działa ani na DAX, ani na ropie.

## 2026-12-19 — POPRAWKA do testów DAX i ropy (przesunięty czas w danych HistData)
- Dane z HistData były latem (czas letni w USA) przesunięte o +1 h. Na DAX ruch otwarcia był w danych o 10:00 zamiast o 9:00 (2013 do połowy 2020 i 2024), na ropie przerwa dzienna wypadała o 18:00 zamiast o 17:00 NY (2012–2023). Część testów brała latem złą świecę.
- Przeliczenie po poprawce (−1 h w czasie letnim USA na odcinkach z HistData; pominięte miesiące z niepewnym czasem: 2014-10, 2014-11, marzec 2019, 2020, 2024):
  - DAX, dosłowna reguła: 5m od −0,10 do +0,08 R, 10m od −0,08 do +0,11 R, 15m od −0,06 do +0,05 R. Ze 120 wariantów 10 jest dodatnich w obu okresach, ale żaden istotnie. Najlepszy (10m, SL za świecą sygnału, do zamknięcia): +0,04 R do 2020 i +0,23 R (t 1,6) w 2021–2024. Wniosek bez zmian: brak udowodnionej przewagi, wynik bliżej zera niż przed poprawką.
  - Ropa (2012–2023): nadal 0 ze 120 wariantów dodatnich w obu okresach, przy 17:00 i przy otwarciu NYMEX. Wniosek bez zmian.
- Do naprawy w laboratorium: konwersja czasu HistData w `lab/data.py` (agenci zgłosili to 16.12, czeka na decyzję człowieka).

## 2026-12-21 — „hedge” z HTS (Zsuirad_Nezrok), czyli martyngał / zone recovery, na EUR/USD
- Mechanika z filmu: start 0,1 lota; zamiast SL po D pipsach (10–20) pozycja przeciwna o wielkości mnożnik × druga strona (×2: 0,2 → dokładka 0,3 → 0,6…). Zamknięcie wszystkiego przy małym zysku (2 $) albo przy limicie straty. Wariant „duży mnożnik” (×5, ×10) ma tylko jeden poziom.
- Test: EUR/USD, świece 1 min, 2013–2024. Wejście: zamknięcie M5 poza wstęgą Bollingera 20/2 (gra na powrót) w sesji 7–17 Londyn, bez ściśnięcia wstęg; do porównania wejścia losowe. Koszt 1 pip na każdy otwarty lot.
- Teza „hedge ratuje 8 z 10 stratnych sytuacji” się potwierdza: 80–95% cykli z hedge kończy się na plusie, ogólna trafność 90–98%. Średni zysk to jednak 6–11 $, a średnia strata 100–500 $, więc PF wynosi 0,40–0,83 i wszystkie warianty tracą w obu okresach. Wejścia losowe dają prawie to samo.
- Bez kosztów wynik jest wokół zera (losowe wejścia nawet lepiej niż wstęga). Hedge nie tworzy przewagi, tylko zamienia wiele małych strat na rzadkie duże i mnoży obroty, czyli koszty.
- Samo wejście na wstędze ze zwykłym SL/TP 20/20: PF 0,92 i 0,96 przy losowych 0,90 i 0,92. Lekko lepsze od losowego, ale nie pokrywa kosztów.
- Wniosek: nie testujemy kolejnych martyngałów ani siatek. Pasuje do jego myfxbook: 74% trafień, PF 1,07.

## 2026-12-21 — bot HTS (drugi film): wstęgi 33/144, siatka na AUDCAD, luki na DAX
- Wstęgi HTS to SMMA 33 i 144 liczone z high i z low (szybka i wolna wstęga). W laboratorium to blok smma_bands: GER40 odrzucone, US100 i złoto na 4h słabe (nie biją losowych wejść ani rynku kontrolnego), BTC/ETH/XRP 1h jako kandydaci (brakuje tylko c11).
- Odtworzone reguły bota:
  - rynki i świece: GER40, US100, EUR/USD na 5m, 15m i 1h;
  - wejście przy dotknięciu wstęgi albo na przecięciu wstęg;
  - wyjście za szybką lub wolną wstęgą, stały SL/TP w ATR albo przeciwny sygnał;
  - wersje z filtrem wyższego interwału i bez; koszty laboratorium; okresy 2013/14–2020 i 2021–2024.
- Wynik: 180 wariantów, 12 na plusie w obu okresach, żaden istotnie lepszy od losowych wejść w kierunku trendu (najwyższe t = 1,44). Przed kosztami średnio około zera, a na 5 i 15 min koszt 1,2–2,4 bp na transakcję zjada wszystko.
- Siatka z jego setu na AUDCAD:
  - reguły: MACD, tylko short, dokładka co 10 pipsów ×1,8, cel 18 $, bez SL;
  - test: start 0,1 lota, koszt 1,5 pipsa na lot, świece 1 min 2013–2024;
  - wynik: 100% zamkniętych koszyków na plusie, razem +34 do +135 tys. $, ale obsunięcie 17–128 tys. $, a koszyki wiszą do 757 dni;
  - konto 1000 $ zerowało się w pierwszych tygodniach (w wariancie 1h/10 zleceń w 2015). Nawet przy 0,01 lota obsunięcie przekracza 1000 $ w każdym wariancie;
  - lustrzany long z 5 zleceniami traci 6–23 tys. $. Zysk shorta to w dużej części spadek AUDCAD z 1,03 do 0,89.
- Luka na DAX w wersji bota: wejście 9:00 w stronę zamknięcia luki, cel to zamknięcie poprzedniej sesji o 17:30, wyjście najpóźniej o 17:30.
  - 2014–2020: wszystkie 15 wariantów na minusie (PF 0,78–0,86).
  - 2021–2024: plus tylko dla luk ≥1% (82 transakcje, t ≤ 1,14).
  - Zgodne z odrzuconą wcześniej luka_otwarcia.
- Wniosek: żadna mechanika z obu filmów (hedge, siatka, wstęgi, luki) nie ma przewagi w danych. Do tego tradera wracamy tylko wtedy, gdy poda dokładne reguły wejść.

## 2026-12-21 (popołudnie) — wstęgi HTS z regułami bota na kryptowalutach i metalach
- **Zakres:**
  - rynki: BTC, ETH, BNB, XRP, ADA, LINK, DOGE i SOL jako rynek kontrolny; złoto oraz srebro jako jego kontrola;
  - świece 1h, 4h i dzienne; te same wejścia, wyjścia i filtr wyższego interwału co w teście porannym;
  - koszty: MEXC dla krypto, dla metali koszty rynku ×2; okresy do 2020 i 2021–2024.
- **Wynik pojedynczo:** 600 wariantów, 181 na plusie w obu okresach. Żaden nie jest istotnie lepszy od losowych wejść w kierunku trendu: t > 2 w obu okresach nie ma żaden, t > 1,5 tylko jeden.
- **Wynik łącznie** (7 rynków krypto bez SOL, 40 wariantów 1h/4h): najwyższe łączne z względem losowych wejść to 1,58 i 1,14, a żaden wariant nie ma z > 1,5 w obu okresach. Na SOL najlepsze warianty wypadają gorzej od losowych.
- **Wniosek:** na krypto zarabia sam trend (wstęgi rozjechane), a nie moment wejścia na wstędze. Świece dzienne dają po kilka transakcji, za mało do oceny. Złoto i srebro bez przewagi.
