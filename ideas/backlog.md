# Pomysły do sprawdzenia

Agenci biorą pomysły od góry, zamieniają je na hipotezy i oznaczają jako wzięte: `[wzięty RRRR-MM-DD → id]`.

## Do sprawdzenia
1. [wzięty 2026-12-15 → a20261215_ema_pullback_funding] **Filtr fundingu dla trendu BTC.** Wstrzymuje nowe longi, gdy średni funding z ostatnich 3–9 rozliczeń jest wysoki (przegrzanie lewarem). Raport 26.11, plan nr 4 (BIS 2023). Klocek `funding_filter`; potrzebne dane funding (pobiera je workflow „Dane”).
2. [wzięty 2026-12-15 → a20261215_nr_zloto_sesja] **NR7 na złocie z filtrem sesji.** Wybicia uruchamiane w godzinach Azji i Londynu, bez sesji COMEX. Raport 26.11, plan nr 9. Klocek `session_hours` na 1h.
3. **Rotacja złoto/BTC z momentum absolutnym, co tydzień.** Raport 26.11 (Quantpedia). Wymaga strategii na dwóch rynkach (`lab/custom`), bo silnik ma jeden rynek na hipotezę. Do zrobienia jako porównanie sygnałów.
4. **Momentum ostatniego pół godziny na US500/US100.** Tylko przy dużej zmienności. Raport 26.11, plan nr 7. Wymaga interwału 30m albo wejścia o stałej godzinie NY.
5. **Strefa szumu (noise area) na US500/US100, wersja niskoobrotowa.** Raport 26.11, plan nr 10. Wymaga 30m.
6. **Dryf przed posiedzeniem FOMC.** Raport 26.11, plan nr 11. Wymaga kalendarza FOMC jako danych.
7. [wzięty 2026-12-15 → a20261215_squeeze_trend_htf] **Wybicie z kompresji zmienności (squeeze) z filtrem trendu wyższego interwału**, na złocie i indeksach 1h/4h.
8. [wzięty 2026-12-15 → a20261215_hts_ger40_czas] **Wstęgi HTS na GER40 z wyjściem czasowym do 2,5 h** (tak trzymają uczniowie kanału) zamiast TP/trailingu.

## Nie testujemy (dowody zerowe lub ujemne, z naszych badań i raportu 26.11)
Ehlers i egzotyczne wskaźniki, Heikin-Ashi/Renko, ICT/SMC/FVG, Elliott, Fibonacci jako sygnał, Wyckoff, skrypty ML z TradingView, dzień tygodnia i miesiąca na BTC, halving, okrągłe liczby, kontrariański funding 1h–1D, luki CME, nocny dryf indeksów, sezonowość złota, realne stopy dla złota. Także rodziny już odrzucone wcześniej: STRB (wybicie zakresu sesji), TP1 50% + BE na BTC 5m, Auto Trend Lines / Chart Pattern Blueprint na sztywnym SL/TP, RSIM, WaveTrend, MCE, DTR, VWAP, MMZX.
