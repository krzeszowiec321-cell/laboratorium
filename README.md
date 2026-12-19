# Laboratorium strategii

Automatyczne laboratorium, które non stop sprawdza strategie tradingowe, wskaźniki i ich połączenia na BTC, ETH, SOL, złocie i indeksach. Działa samo na GitHub Actions. Co godzinę bierze kolejne hipotezy, przepuszcza je przez ten sam surowy protokół co nasze ręczne badania i publikuje wyniki na panelu (GitHub Pages). Dwa razy dziennie agenci AI (Claude) czytają wyniki, szukają błędów, dokładają nowe pomysły i piszą dziennik.

Nic tu nie handluje i nie ma żadnych kluczy. Laboratorium używa wyłącznie publicznych danych rynkowych.

## Jak to działa

| Co | Kiedy | Gdzie |
|---|---|---|
| Cykl badań: do 8 hipotez, pogłębione testy kandydatów, portfel, panel | co 30 min (:17 i :47 UTC) | `.github/workflows/lab.yml` |
| Aktualizacja danych 5m + test w przód finalistów i mocnych kandydatów | 4× dziennie | `.github/workflows/data.yml` |
| HOLDOUT finalisty (raz na strategię, tylko ręcznie) | na żądanie | `.github/workflows/holdout.yml` |
| Testy silnika i klocków (zaglądanie w przyszłość) | przy każdej zmianie kodu | `.github/workflows/testy.yml` |
| Agent rano: analiza wyników, nowe hipotezy i klocki | 07:40 czasu PL | `agents/RANO.md` |
| Agent w południe: inżynier — nowe typy strategii, klocki, obserwacja | 13:40 czasu PL | `agents/POLUDNIE.md` |
| Dział nowości: agent-odkrywca — nowe rynki i mechanizmy, osobna ścieżka i ranking | 10:40 i 22:10 czasu PL | `agents/ODKRYWCA.md` |
| Zwiadowca GitHub (automat): publiczne strategie ze wszystkich rynków, ocena rygoru → `ideas/github_nowe.md`, przegląd ręczny w `ideas/github_perelki.md` | poniedziałek 6:13 czasu PL | `lab/zwiadowca_github.py` |
| Agent wieczorem: adwokat diabła, propozycje finalistów, dziennik | 19:40 czasu PL | `agents/WIECZOR.md` |

Są dwie ścieżki: **główna** (do 8 hipotez na cykl) i **dział nowości** (do 4 hipotez na cykl, osobny ranking „Nowe kierunki”, premia za brak korelacji z czołówką, nowe rynki w `lab/markets_extra.py`). Protokół i kryteria są te same.

Hipoteza przechodzi drogę: **kolejka → siatka parametrów (≤ 200 zestawów) → kryteria c1–c11 → pogłębione testy → finalista → HOLDOUT (raz) → test w przód na nowych danych → dopiero wtedy bot**.

## Okresy (stałe)

- **TRAIN**: początek danych – 2020-12-31
- **VALID**: 2021-01-01 – 2024-12-31
- **HOLDOUT**: od 2025-01-01. Zablokowany w kodzie (`LAB_HOLDOUT=1` ma tylko workflow HOLDOUT i test w przód). Każda strategia może go użyć tylko raz.

## Kryteria (szczegóły w `PROTOCOL.md`)

c1 liczba transakcji · c2 R/transakcję ≥ 0,05 w TRAIN i VALID · c3 ≥ 60% lat na plusie · c4 plateau parametrów · c5 koszty ×2 · c6 rynek kontrolny · c7 PBO ≤ 0,3 · c8 istotność · c9 lepsze od losowych wejść · c10 koszty MEXC · c11 deflowany Sharpe (poprawka na liczbę wszystkich prób w laboratorium).

Werdykty: **odrzucona** (nie przechodzi c1–c3), **słaba**, **obiecująca** (c1–c5 i co najmniej 8 z 10), **kandydat** (c1–c10), **mocny kandydat** (c1–c11).

## Jak dodać hipotezę

Dodaj plik YAML w `queue/` (opis formatu w `lab/spec.py`). Przykład:

```yaml
- id: moja_hipoteza_btc
  title: Wybicie Keltnera z filtrem trendu na BTC 4h
  author: uzytkownik
  priority: 2
  markets: [BTCUSDT]
  tfs: [240]
  side: long
  entry: {block: keltner_breakout}
  filters:
    - {block: trend_sma, params: {n: [100, 200]}}
  exit: {sl_atr: [2, 3], tp_r: [0, 3], trail_atr: [0, 4]}
```

Klocki (wejścia, filtry, wyjścia) są w `lab/blocks/`, strategie nietypowe w `lab/custom/`. Każdy nowy klocek musi przejść `python -m pytest tests` (test zaglądania w przyszłość).

## HOLDOUT

Agenci zgłaszają finalistów w `finalists/*.yaml`. Uruchamia go człowiek: GitHub → Actions → „HOLDOUT — ręczny test finalisty” → Run workflow → wpisz `run_id` (albo `WSZYSTKIE`). Można też napisać do Claude w czacie.

## Mapa BTC (`docs/mapa/`, panel → „Mapa BTC”)
Wykres BTCUSDT na żywo (Binance) na 15m/1h/4h/1D. Na wykresie: wyrocznia (podobne układy z historii: ścieżka, świece-duchy i stożek 50%/80%), Fibonacci z golden pocket i OTE, FVG, order blocki, CRT, płynność (PDH/PDL, PWH/PWL, równe szczyty i dołki), dywergencje RSI i CVD oraz profil wolumenu. Werdykt łączy wszystko w jedno prawdopodobieństwo wzrostu w 16 świec (regresja logistyczna).
- Jeden silnik dla strony i statystyk: `docs/mapa/silnik.js`. Testy: `node mapa/test_silnik.mjs`, w tym test braku podglądania przyszłości.
- Statystyki i model liczy `node mapa/statystyki.mjs <katalog .f64>` (workflow „Mapa BTC”, zadanie `statystyki`) na latach 2017–2024: TRAIN do 2020, sprawdzian 2021–2024. Każdy element jest porównany z bazą z losowych momentów. Danych od 2025 statystyki nie używają.
- Historię świec z wolumenem kupujących pobiera zadanie `historia` do wydania „mapa”.
- Rozliczenie na żywo: `mapa/rozliczenie.mjs` w każdym cyklu (co 30 min). Zapisuje prognozy do `results/mapa_prognozy.jsonl` i rozlicza je po 16 świecach (`docs/data/mapa/rozliczenie.json`). Zapisuje też świeże świece jako zapas dla strony.

## Lokalnie

```bash
pip install -r requirements.txt
python -m lab.data update --markets BTCUSDT   # dane
python -m lab.runner --budget 5               # cykl
python -m pytest -q tests                     # testy
```

### Poprawka danych (2026-12-19)
Historia rynków spoza krypto (HistData) była latem przesunięta o godzinę. Dane zostały przebudowane z poprawnym czasem i sprawdzone tydzień po tygodniu, a dziury w historii uzupełnione z Dukascopy. Workflow „Dane” ma do tego przycisk `przebuduj = tak`; diagnozę pokazuje `python -m lab.data diagnoza`. Przebiegi policzone na starych danych są nieaktualne: zniknęły z rankingów i przeliczają się same w kolejnych cyklach. Szczegóły w `PROTOCOL.md`, w sekcji „Poprawki 2026-12-19”.

