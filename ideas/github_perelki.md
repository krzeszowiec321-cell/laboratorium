# Perełki z GitHuba (wszystkie rynki)

Ręcznie przejrzane kandydatury z publicznych repozytoriów. Liczby podajemy za autorami, nie są sprawdzone. Każda perełka przechodzi u nas pełny protokół c1–c11, a HOLDOUT może puścić tylko człowiek.
Nowe kandydatury szuka co tydzień automat (`lab/zwiadowca_github.py` → `ideas/github_nowe.md`). Odkrywca przegląda je i dopisuje tutaj decyzję.

Status: **do zrobienia** · **wzięty → id hipotezy** · **odrzucony (powód)** · **do obserwacji**

## Do przetestowania

| # | Rynek, interwał | Repozytorium | Reguły według autora | Dowód autora | Jak testujemy u nas | Status |
|---|---|---|---|---|---|---|
| 1 | BTC, 1h | [Chshjohnnyhappy119/btc-strategy-lab](https://github.com/Chshjohnnyhappy119/btc-strategy-lab) | EMA z 600 h. Kupno, gdy cena przebije ją w górę; sprzedaż, gdy zamknięcie wypadnie 2% pod nią. Bez nowych wejść, gdy funding jest w górnych 45% zakresu z 180 dni. Tylko long. | 8 lat, koszt 0,1% na stronę. +1604% przy kupnie i trzymaniu +781%; Sharpe 1,31; DD −33,8%; 96 transakcji. PBO 0,21, ocena krocząca 8 z 13 okien. Ich okres obejmuje nasz HOLDOUT. | Strategia własna w `lab/custom/` z fundingiem z `data/BTCUSDT_funding.npy`. ETH jako rynek kontrolny. Nowością jest filtr fundingu. | [zbudowane 2026-12-22 → ema_funding] wzięty → a20261222p_ema_funding, kontrola a20261222p_ema_funding_kontrola |
| 2 | Złoto, 1D | [burugupallyprem-coder/Gold_Research](https://github.com/burugupallyprem-coder/Gold_Research) | Trend dzienny (time-series momentum) z filtrem realnych stóp (10-letnie TIPS) i dopasowaniem wielkości pozycji do zmienności. | Sharpe ok. 1,7 na danych spoza okresu dopasowania, przetrwało 5× wyższe koszty. Na całej próbie Sharpe ok. 0,5 i DD ok. 36%. Autor zaznacza, że okres testowy pokrywa się z hossą złota. | Potrzebne realne stopy z FRED (seria DFII10). Dane dodaje koordynator w `data.py`. Do tego czasu wariant bez filtru stóp. | do zrobienia (czeka na dane FRED) |
| 3 | Indeksy, 1D | [paappraiser/Quantloopp-Top-stratagies](https://github.com/paappraiser/Quantloopp-Top-stratagies) | Gdy stosunek QQQ/SPY odbiega o więcej niż 1 odchylenie od średniej z 252 dni, gra na powrót do średniej. | Sharpe 1,18 w backteście, najlepszy z ponad 550 prób. Autor przyznał, że błąd w kodzie unieważnił część wcześniejszych wyników. | US100 / US500: strategia własna na dwóch rynkach (stosunek, z-score, powrót). | wzięty 2026-12-17 → n20261217w_indeks_maruder (jedna noga, krótsze okna z powodu liczby transakcji) |
| 4 | Złoto, M15–1h | [foeed/FvgGold-EA](https://github.com/foeed/FvgGold-EA) | Zlecenie z limitem przy krawędzi FVG, stop za przeciwną krawędzią z buforem. | Tylko backtest. | XAU i BTC na 1h. Nasza mapa: FVG na 1h daje lekką przewagę (odbicie 53,5% przy 51,4% losowo). | odrzucony 2026-12-23 (FVG jest na liście „nie testujemy” w `ideas/backlog.md`: ICT/SMC/FVG) |
| 5 | Złoto | [ilahuerta-IA/backtrader-pullback-window-xauusd](https://github.com/ilahuerta-IA/backtrader-pullback-window-xauusd) | Okno wejścia po korekcie w trendzie. | Tylko backtest: Sharpe 0,89, PF 1,64, DD 5,8%. | XAU 1h i 4h. | do zrobienia (niski priorytet) |

## Do obserwacji (brak jawnych reguł albo za mało informacji)
- [nerdfilip/NISS-Algorithm](https://github.com/nerdfilip/NISS-Algorithm): kontrakty na indeksy. Backtest: CAGR 19,6%, Sharpe 1,41, DD −13,1% przy kupnie i trzymaniu 16,9% / 0,85 / −36,1%. Na żywo od listopada 2026, bez potwierdzonych wyników.
- [Iftekhar-mobin/quant-market-regime-research](https://github.com/Iftekhar-mobin/quant-market-regime-research): reżimy rynku na FX i złocie. „Każdy model znajduje tę samą małą przewagę”.
- [DIO1009/resonance-breakout](https://github.com/DIO1009/resonance-breakout): wybicie potwierdzone na kilku interwałach, tylko long. PF 1,57, za mało transakcji na żywo.

## Nie testujemy (autorzy sami pokazali brak przewagi)
- **SMC/ICT na złocie w krótkim terminie** ([Gold_Research](https://github.com/burugupallyprem-coder/Gold_Research)): na danych spoza okresu dopasowania −0,016 R na transakcję, przy 5× kosztach PF < 1. Zgodne z naszą mapą: CRT −0,30 R na 15m.
- **Wybicie zakresu otwarcia (ORB) na złocie** ([datxbt/xauusd-research-ORB](https://github.com/datxbt/xauusd-research-ORB)): efekt z lat 2024–2026 nie powtarza się na 2020–2023.
- **Domyślny Supertrend (10, 3) na SPY** ([lucky8drummer-ai](https://github.com/lucky8drummer-ai/supertrend-walk-forward-case-study)): traci na 5m, 15m i 60m, zarówno w próbie, jak i poza nią.
- **Uczenie ze wzmocnieniem na złocie** ([zero-was-here/tradingbot](https://github.com/zero-was-here/tradingbot), 243★): autor sam pisze o braku wykazanej przewagi (najlepszy DSR w ocenie kroczącej 0,05).
- **Strategie dzienne na BTC po opłatach** ([btc-strategy-lab](https://github.com/Chshjohnnyhappy119/btc-strategy-lab)): zyskowna 1 z 22.
- **Cechy z modeli akcji przeniesione na BTC** ([solarkyle/trading-lab](https://github.com/solarkyle/trading-lab)): Sharpe −0,19.
- **[mr-scrooge-v6](https://github.com/BrockStar3540/mr-scrooge-v6)** (forex, 22★), przejrzany 2026-12-17, **odrzucony**: prawdziwe konto autora straciło ok. 66% od 29.07.2026 mimo 78% zyskownych transakcji (1214). Do tego dokłada do stratnych pozycji, a 1,7 tys. ustawień wybiera po wynikach.
- **[trade-foundry](https://github.com/rp7o/trade-foundry)** (10★), przejrzany 2026-12-17, **odrzucony (brak reguł)**: to narzędzie do szukania strategii na akcjach z Australii, autor nie publikuje żadnej strategii.
- **[crypto_systematic_research](https://github.com/EstebanSP23/crypto_systematic_research)** (3★), przejrzany 2026-12-17, **odrzucony (kopia)**: grana na żywo strategia to wybicie Donchiana na BTC 4h (94 transakcje, +1107% w backteście 2022–2026), czyli kolejny trend na BTC. Autor nie liczy finansowania ani poślizgu.
- **[argus](https://github.com/velesxbt/argus)** (4★), przejrzany 2026-12-17, **odrzucony (brak przewagi)**: w przykładowym przebiegu autora wszystkie 4 strategie odpadły, a powrót różnicy BTC–ETH stracił 35,6%.
- **[xau-traderbot](https://github.com/Mazonia/xau-traderbot)** (3★), przejrzany 2026-12-18, **do obserwacji**: jawne reguły, trend na złocie 4h z wejściem po korekcie do EMA 20. Backtest autora 2005–2026: 529 transakcji, +0,30 R, PF 1,59. Bardzo podobne do pozycji nr 5, więc sprawdzić razem z nią po naprawie godzin w danych złota.
- **[trading-strategy-lab](https://github.com/CollinChris/trading-strategy-lab)** (0★), przejrzany 2026-12-18, **odrzucony (brak przewagi)**: autor sam pisze, że żadna z ośmiu strategii nie ma potwierdzonej przewagi.
- **[cryptobot](https://github.com/Kureshi25/cryptobot)** (1★), przejrzany 2026-12-18, **odrzucony (kopia)**: wybicie Donchiana na krypto z filtrem reżimu, czyli kolejny trend na krypto.
- **[botstocks](https://github.com/Cyberger877241/botstocks)** (5★), przejrzany 2026-12-19, **odrzucony (brak prawdziwego rynku)**: to gra, w której boty handlują na sztucznych danych.
- **[quant-pilot-ai](https://github.com/developer-kirill-nefodov/quant-pilot-ai)** (4★), przejrzany 2026-12-19 (tylko pierwsza część README), **do obserwacji**: krypto, handel wyłącznie papierowy. Autor pokazuje, że cztery próby z uczeniem maszynowym nie dały przewagi, a działać mają tylko reguły zwrotu ceny. W przeczytanej części nie ma ich dokładnego opisu.
- **[Aurifer](https://github.com/MarcelNazare/Aurifer)** (0★, złoto), przejrzany 2026-12-21, **odrzucony (brak nowych reguł)**: to narzędzie do testów w Rust. Rodziny strategii (powrót RSI, wybicie Donchiana, ściśnięcie wstęg, model ML) już mamy, a autor nie podaje wyników żadnej z nich. Dane dzienne z Yahoo.
- **[quant-backtesting](https://github.com/aaravgupta626/quant-backtesting)** (0★, złoto i NIFTY), przejrzany 2026-12-23, **odrzucony (autor sam pokazał brak przewagi)**: powrót do kanału regresji na złocie (1D, tylko long) „rzadko daje sygnał i mało zarabia”, reguła 3 czerwonych świec + RSI na NIFTY traci po kosztach kontraktów, a 100% trafień wariantu FVG to według autora zaglądanie w przyszłość.
