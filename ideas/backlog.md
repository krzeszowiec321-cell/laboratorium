# Pomysły do sprawdzenia

Agenci biorą pomysły od góry, zamieniają je na hipotezy i oznaczają jako wzięte: `[wzięty RRRR-MM-DD → id]`.

## Do sprawdzenia
1. [wzięty 2026-12-15 → a20261215_ema_pullback_funding] **Filtr fundingu dla trendu BTC.** Wstrzymuje nowe longi, gdy średni funding z ostatnich 3–9 rozliczeń jest wysoki (przegrzanie lewarem). Raport 26.11, plan nr 4 (BIS 2023). Klocek `funding_filter`; potrzebne dane funding (pobiera je workflow „Dane”).
2. [wzięty 2026-12-15 → a20261215_nr_zloto_sesja] **NR7 na złocie z filtrem sesji.** Wybicia uruchamiane w godzinach Azji i Londynu, bez sesji COMEX. Raport 26.11, plan nr 9. Klocek `session_hours` na 1h.
3. **Rotacja złoto/BTC z momentum absolutnym, co tydzień.** Raport 26.11 (Quantpedia). Wymaga strategii na dwóch rynkach (`lab/custom`), bo silnik ma jeden rynek na hipotezę. Do zrobienia jako porównanie sygnałów.
   Uwaga (agent rano, 2026-12-19): nie używać do tego klocka `rel_strength_btc` na złocie. Doba złota kończy się o innej porze niż doba BTC, a godziny złota są latem przesunięte, więc grozi to zaglądaniem w przyszłość. Najpierw naprawa godzin albo osobny klocek, który bierze BTC z opóźnieniem co najmniej jednej doby.
4. [wzięty 2026-12-17 → a20261217p_ostatnie_pol_godziny, a20261217p_polgodziny_kontrola_pory] **Momentum ostatniego pół godziny na US500/US100.** Tylko przy dużej zmienności. Raport 26.11, plan nr 7. Wymaga interwału 30m albo wejścia o stałej godzinie NY.
5. [wzięty 2026-12-18 → a20261218p_strefa_szumu, a20261218p_strefa_szumu_kontrola] **Strefa szumu (noise area) na US500/US100, wersja niskoobrotowa.** Raport 26.11, plan nr 10. Wymaga 30m.
6. [wzięty 2026-12-19 → a20261219p_dryf_fomc_1h, a20261219p_dryf_fomc_1d, a20261219p_dryf_fomc_kontrola] **Dryf przed posiedzeniem FOMC.** Raport 26.11, plan nr 11. Wymaga kalendarza FOMC jako danych.
7. [wzięty 2026-12-15 → a20261215_squeeze_trend_htf] **Wybicie z kompresji zmienności (squeeze) z filtrem trendu wyższego interwału**, na złocie i indeksach 1h/4h.
8. [wzięty 2026-12-15 → a20261215_hts_ger40_czas] **Wstęgi HTS na GER40 z wyjściem czasowym do 2,5 h** (tak trzymają uczniowie kanału) zamiast TP/trailingu.

## Do zbudowania (agent południowy, od góry)
1. [zbudowane 2026-12-16 → rel_strength_btc] **Filtr siły względnej wobec BTC.** Long na altcoinie tylko wtedy, gdy jego zwrot z n barów jest większy niż zwrot BTC (short odwrotnie). Klocek ma dostęp do BTC wyrównany po czasie.
2. [zbudowane 2026-12-17 → ostatnie_pol_godziny, na razie tylko czas zimowy; cały rok po naprawie godzin] **Momentum ostatniego pół godziny na US500 i US100 (30m).** Zwrot od otwarcia sesji do 15:30 NY wyznacza kierunek pozycji na ostatnie 30 minut. Tylko przy dużej zmienności. Raport 26.11, nr 7.
3. [zbudowane 2026-12-18 → strefa_szumu, na razie tylko czas zimowy; cały rok po naprawie godzin] **Strefa szumu (noise area) na US500 i US100 (30m).** Wejście, gdy cena wyjdzie poza średni zakres ruchu z ostatnich 14 dni o tej samej porze. Wersja niskoobrotowa. Raport 26.11, nr 10.
4. [sprawdzone 2026-12-15 bez nowego klocka → a20261215_hts_ger40_czas, odrzucona: strata przy wyjściu po 1–3 h] **Wyjście czasowe do 2,5 h dla wstęg HTS na GER40.** Tak trzymają pozycje uczniowie kanału. GER40 wraca po uzupełnieniu danych.
5. [zbudowane 2026-12-19 → dryf_fomc, daty posiedzeń w tym samym pliku] **Dryf przed posiedzeniem FOMC.** Daty posiedzeń jako plik `lab/custom/fomc_dates.py` (publiczne daty od 2013). Raport 26.11, nr 11.
6. **Filtr godzin dla strategii bota (DTR Trap).** Sprawdzenie, które sesje UTC niosą wynik. Uwaga: to kalendarz, więc łatwo o dopasowanie do historii. Tylko jako opis, bez zmiany bota.

7. [zbudowane 2026-12-20 → strefa_szumu_rok, na razie samo lato i próba kontrolna; cały rok tylko wtedy, gdy lato potwierdzi zimę] **Strefa szumu latem na US500 i US100** (dopisane 2026-12-20 rano). Godziny w danych są naprawione, a lato jest okresem, którego `strefa_szumu` nie widziała. Nowy moduł z tą samą regułą i parametrem pory roku, jak `gotobi_rok`: najpierw samo lato i próba kontrolna (`pora: 0`), cały rok dopiero potem. Uwaga na święta letnie (Memorial Day, 19 czerwca, 4 lipca, Labor Day) i skrócone sesje. Siatka bez zmian. To uczciwe powtórzenie: zimą było +0,12 i +0,11 R na US500, ale bez istotności. Ta pozycja jest ważniejsza niż nr 6.

## Nowe kierunki (dział nowości, agent-odkrywca)
1. [częściowo wzięty 2026-12-16 → n20261216r_wti_raport_eia, n20261216r_wti_squeeze_htf; Brent czeka] **Ropa WTI i Brent** (HistData `wtiusd`, `bcousd`). Trend i sezonowość zapasów: środowy raport EIA, okresy wysokiej zmienności.
2. [częściowo wzięty 2026-12-16 → n20261216r_eurgbp_powrot, inna para: EUR/GBP; 2026-12-18 → oba rynki dodane, n20261218r_usdjpy_gotobi, n20261218r_usdjpy_po_fixingu, n20261218r_koniec_miesiaca_fx; sesja londyńska czeka] **USD/JPY i EUR/USD na 1h i 4h.** Powrót do średniej w sesji azjatyckiej, wybicia w sesji londyńskiej.
3. **Indeksy spoza USA: Nikkei (`jpxjpy`), FTSE (`ukxgbp`), Euro Stoxx 50 (`etxeur`).** Przełom miesiąca i dip-buying, porównanie z US500.
4. [krypto sprawdzone 2026-12-16 → bez wyprzedzenia, filtr gorszy od trzymania, zob. LEKCJE.md; złoto jeszcze nie] **Indeks dolara (`udxusd`) jako filtr reżimu dla złota i krypto.** Wymaga klocka z dostępem do drugiego rynku.
5. [wzięty 2026-12-16 → n20261216r_srebro_zloto_reszta] **Różnica złoto–srebro (spread/ratio)** jako sygnał powrotu do średniej. Strategia własna z dwoma rynkami.
6. [częściowo wzięty 2026-12-16 → n20261216w_krypto_kaskada, inny mechanizm: skrajna świeca z wolumenem; 2026-12-17 → n20261217r_para_przeplyw, n20261217r_para_powrot, n20261217r_para_squeeze_htf: ETH/BTC jako rynek, nie filtr; 2026-12-17 wieczór → n20261217w_para_weekend, n20261217w_para_po_panice] **Krypto poza trendem:** powrót do średniej po skrajnym fundingu (z filtrem), weekendowe luki na altach, ETH/BTC jako filtr.

7. **Perełki z GitHuba: `ideas/github_perelki.md`.** Kolejność: BTC EMA 600 h z filtrem fundingu, US100/US500 powrót stosunku do średniej, FVG z limitem na złocie i BTC, trend na złocie z filtrem realnych stóp (czeka na dane FRED). Nowe kandydatury co tydzień w `ideas/github_nowe.md`.

8. [częściowo wzięty 2026-12-19 wieczór → n20261219w_usdjpy_gotobi_lato, n20261219w_usdjpy_gotobi_rok, n20261219w_indeks_luka_powrot, z próbami kontrolnymi; godziny naprawione 2026-12-19; czekają: raport EIA (gdy ropa wyjdzie z blokady), fixing EUR/GBP na cały rok, fixing złota] **Czeka na naprawę godzin w danych HistData (digest 2026-12-16, wieczór).** Do tego czasu nie dodawać na CFD i FX hipotez zależnych od godziny w czasie letnim USA. Po naprawie: raport EIA na WTI jeszcze raz (nowe id), fixing EUR/GBP na cały rok, fixing złota o 15:00 w Londynie, powrót po luce otwarcia na US500 i US100.

9. [wzięty 2026-12-18 wieczór → n20261218w_eurusd_dzien_europy, n20261218w_eurusd_dzien_usa, n20261218w_indeks_rebalans] **Przepływy instytucji o znanej porze:** waluta słabnie w godzinach pracy własnego kraju (Breedon, Ranaldo) oraz przywracanie proporcji akcji i obligacji na koniec miesiąca (NBER 33554). Cały rok na EUR/USD dopiero po naprawie godzin.

10. [wzięty 2026-12-19 → n20261219r_usdcad_dogania_rope, n20261219r_audnzd_powrot, obie z próbą kontrolną] **Waluty surowcowe:** USD/CAD nadgania ruch ropy, AUD/NZD wraca do średniej. Po uzupełnieniu 2024 roku na ropie policzyć USD/CAD jeszcze raz (nowe id).

11. [wzięty 2026-12-20 → n20261220r_usdcad_dogania_rope (powtórka), n20261220r_eurnok_dogania_rope, n20261220r_zloto_londyn_short, n20261220r_zloto_azja_long, n20261220r_wti_raport_eia_kontrola] **Waluty krajów z ropą i pora doby na złocie.** Dalej tylko wtedy, gdy zarobią obie waluty (USD/CAD i EUR/NOK) albo obie strony na złocie. Czeka: CAD/JPY (eksporter przeciw importerowi ropy).

## Nie testujemy (dowody zerowe lub ujemne, z naszych badań i raportu 26.11)
Ehlers i egzotyczne wskaźniki, Heikin-Ashi/Renko, ICT/SMC/FVG, Elliott, Fibonacci jako sygnał, Wyckoff, skrypty ML z TradingView, dzień tygodnia i miesiąca na BTC, halving, okrągłe liczby, kontrariański funding 1h–1D, luki CME, nocny dryf indeksów, sezonowość złota, realne stopy dla złota. Także rodziny już odrzucone wcześniej: STRB (wybicie zakresu sesji), TP1 50% + BE na BTC 5m, Auto Trend Lines / Chart Pattern Blueprint na sztywnym SL/TP, RSIM, WaveTrend, MCE, DTR, VWAP, MMZX.
