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

## Lokalnie

```bash
pip install -r requirements.txt
python -m lab.data update --markets BTCUSDT   # dane
python -m lab.runner --budget 5               # cykl
python -m pytest -q tests                     # testy
```
