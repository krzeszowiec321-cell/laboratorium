# Protokół laboratorium (ustalony 2026-12-14, przed uruchomieniem)

Zasady obowiązują silnik, generator i wszystkich agentów. Zmiana progu albo okresu to nowa wersja protokołu z datą. Nie wolno zmieniać jej po obejrzeniu wyników konkretnej hipotezy.

## Dane i wykonanie

- Bary bazowe 5m (bid). Krypto z Binance (zapasowo Coinbase), złoto i indeksy z Dukascopy. Ask to bid plus model spreadu (`lab/config.py`).
- Sygnał na zamknięciu baru strategii (1h, 4h, 1D), wykonanie na otwarciu następnego baru 5m. SL, TP i trailing sprawdzane na 5m. SL i TP w tym samym barze 5m to SL.
- Wynik w R: 1R to ryzyko transakcji (odległość od wejścia z kosztami do SL), finansowanie odejmowane za każdą dobę.
- Koszty bazowe: krypto taker 0,02% + poślizg 0,005% na stronę, TP jako maker 0%, funding long 0,03%/dobę. CFD: spread, poślizg i finansowanie wg `config.MARKETS`.
- Świeca dzienna: krypto UTC, złoto doba FX do 16:55 NY, US100/US500 sesja 9:30–15:55 NY, GER40 9:00–17:25 Frankfurt.

## Okresy

TRAIN do 2020-12-31, VALID 2021–2024, HOLDOUT od 2025-01-01. HOLDOUT jest ucinany przy wczytaniu danych. `allow_holdout=True` działa tylko ze zmienną `LAB_HOLDOUT=1`, którą mają wyłącznie workflow HOLDOUT i codzienny test w przód finalistów.

## Hipoteza

Struktura (wejście, filtry, wyjścia) plus siatka parametrów. Maks. 200 zestawów: większa siatka jest losowo próbkowana. Do 5 najlepszych zestawów dochodzą ich sąsiedzi (plateau). Każdy przebieg (hipoteza × rynek × interwał) trafia do rejestru prób (`results/ledger.json`). Nic nie jest kasowane.

## Kryteria

| | Kryterium | Próg |
|---|---|---|
| c1 | liczba transakcji | TRAIN ≥ 60 i VALID ≥ 30 (1D: 25 i 20, bo TRAIN krypto to tylko 3,3 roku) |
| c2 | R/transakcję | ≥ 0,05 w TRAIN i w VALID |
| c3 | lata na plusie | ≥ 60% lat TRAIN+VALID |
| c4 | plateau | mediana sąsiednich zestawów > 0 i ≥ 60% sąsiadów na plusie (krypto 70%) |
| c5 | koszty ×2 | R/transakcję > 0 w TRAIN i VALID przy podwójnych kosztach i finansowaniu |
| c6 | niezależność | co najmniej połowa rynków kontrolnych z ≥ 30 transakcjami (1D: 20) na plusie; bez danych kontrolnych: 4/4 podokresy na plusie |
| c7 | PBO | ≤ 0,3 (CSCV, 10 bloków, cała rodzina na rynku i interwale) |
| c8 | istotność | t ≥ 2 (TRAIN+VALID) i VALID ≥ 8 R/rok (1D: 4 R/rok) |
| c9 | losowe wejścia | p ≤ 0,05 (300 symulacji, ta sama strona, czas trzymania i ryzyko) |
| c10 | koszty wykonania | R/transakcję > 0 w TRAIN i VALID. Krypto w USDT: MEXC, taker 0,04%. Pary krypto (ETH/BTC, BNB/BTC): MEXC ×2, bo to dwie nogi. FX, surowce i indeksy: koszty rynku ×2. Od 2026-12-19; te same koszty w HOLDOUT, obserwacji i portfelu. |
| c11 | deflowany Sharpe | ≥ 0,95; liczba prób = efektywna liczba niezależnych zestawów w całym laboratorium (z korelacji dziennych wyników w każdym przebiegu), wariancja Sharpe'a ze wszystkich zestawów |

Rynki kontrolne: krypto ↔ pozostałe monety z długą historią (BTC, ETH, SOL, BNB, XRP, ADA, LINK, DOGE); złoto ↔ srebro; US100, US500 ↔ GER40.

Zmiany 2026-12-15 (zaostrzenie, przed obejrzeniem wyników kolejnych hipotez): c6 wymaga większości rynków kontrolnych zamiast jednego, c11 liczy efektywną liczbę prób zamiast liczby przebiegów (uwaga agenta wieczornego z 14.12). Przebiegi sprzed zmiany wchodzą do licznika jako 1 próba na 10 zestawów. Werdykty sprzed zmiany nie są przeliczane. Dodany interwał 30 min (strategia bota K1).

Test w przód (obserwacja): każdy mocny kandydat jest liczony na nowych danych od chwili odkrycia, bez czekania na HOLDOUT.

Dział nowości (od 2026-12-15): osobna ścieżka z tymi samymi kryteriami c1–c11 i tym samym rejestrem prób (deflowany Sharpe liczy próby obu ścieżek razem). Ranking działu porządkuje wyniki według werdyktu, a potem według wyniku pomnożonego przez nowość: 1 minus najwyższa korelacja dziennych wyników z czołówką obu rankingów. Nowe rynki dopisuje się tylko w `lab/markets_extra.py`. Finalistów z obu ścieżek zgłasza agent wieczorny, łączny limit to 2 tygodniowo.

## Pogłębione testy kandydatów (automatyczne)

Opóźnienie wejścia o 1 bar, przesunięcie siatki barów o pół interwału, walk-forward wyboru parametrów (co rok najlepszy zestaw z przeszłości handluje kolejny rok). Agent wieczorny proponuje finalistę tylko wtedy, gdy wszystkie trzy wypadły dodatnio.

## Finaliści i HOLDOUT

- Maks. 2 nowe propozycje tygodniowo. Każda zjada czysty okres, więc wybieramy oszczędnie.
- Finalista nie może być prawie kopią innego (ten sam rynek, interwał i wejście albo korelacja dziennego R > 0,7).
- HOLDOUT uruchamia człowiek, raz na strategię (odcisk struktury i parametrów).
- Zaliczenie: ≥ 10 transakcji, R/transakcję przy kosztach MEXC > 0, t ≥ 1,0. Zaliczony finalista przechodzi do testu w przód na danych po dacie zamrożenia. Dopiero ten test decyduje o dodaniu do bota, po decyzji człowieka.

## Uczciwość

- Szacunki miesięczne (ryzyko dobrane do obsunięcia 20%) są liczone w próbie. Ranking wybierany jest spośród tysięcy prób, więc przyszły wynik będzie zwykle wyraźnie gorszy. Panel zawsze to zaznacza.
- Raportujemy także porażki. Cmentarz klocków i powody odrzucenia są publiczne.
- Błąd w silniku albo w klocku zgłaszamy i poprawiamy. Wyniki sprzed poprawki oznaczamy, a nie kasujemy.

Poprawki 2026-12-19:
- c10 i HOLDOUT liczą koszty wykonania według rynku (wyżej); wcześniej wszystkie rynki miały koszty MEXC.
- Pogłębione testy (opóźnienie o 1 świecę, przesunięcie o pół świecy, walk-forward) obejmują też dział nowości: do 2 wpisów na cykl.
- Dane z HistData: czas liczony w strefie Nowego Jorku z czasem letnim. Wcześniej było to stałe UTC−5, przez co latem dane były przesunięte o +1 h; widać to po ruchu otwarcia DAX o 10:00 zamiast 9:00 i po przerwie ropy o 18:00 zamiast 17:00 czasu NY. Do tego każdy tydzień jest sprawdzany po znaku rozpoznawczym rynku:
  - przerwa 17:00–18:00 NY dla metali, ropy i indeksów USA;
  - otwarcie tygodnia w niedzielę o 17:00 NY dla walut;
  - skok zmienności o 9:00 w Berlinie dla GER40.

  Tygodnie przesunięte o ±1 h są poprawiane. Tygodnie przesunięte bardziej (np. ropa w 2011 roku) są usuwane i pobierane z Dukascopy.
- Dziury w środku historii (dni robocze bez świec, np. ropa od 12.2023 do 2026) trafiają na listę braków i są pobierane z Dukascopy. Dni, w których Dukascopy też nic nie ma (święta), są zapamiętywane w `<rynek>_puste.json`. Kwarantanna bez zmian: rynek z ponad 20 brakującymi dniami jest niedostępny, dopóki dane się nie uzupełnią.
- Wersje danych: przebudowa zapisuje wersję rynku w manifeście danych. Wersje niezależne od danych (np. koszty c10 dla ETH/BTC i BNB/BTC) są w `config.WERSJE`. Każdy przebieg zapisuje `dane_wersja`. Przebieg na starszej wersji jest nieaktualny:
  - znika z rankingów (kopia trafia do `results/archiwum/`);
  - nie liczy się do portfela, obserwacji ani finalistów;
  - jego hipoteza wraca do kolejki tylko dla tych rynków.

  Wkład starego przebiegu w rejestr prób do c11 jest odejmowany dopiero przy przeliczeniu, więc poprzeczka deflowanego Sharpe'a chwilowo nie spada. Momenty SR dla przebiegów sprzed 2026-12-19 nie były zapisywane osobno i zostają w rejestrze (przybliżenie).

