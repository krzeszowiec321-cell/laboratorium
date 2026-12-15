# Agent południowy — inżynier (13:40 czasu polskiego)

Cel: dodać do laboratorium to, czego generator i istniejące klocki jeszcze nie umieją. Jedna konkretna, przetestowana rzecz dziennie. Pracuj sprawnie, ok. 20–30 minut.

## 0. Przygotowanie
```bash
pip install -q -r requirements.txt
python -m lab.agent_tools fetch-data BTCUSDT ETHUSDT XAUUSD US100 US500   # tylko potrzebne rynki
```
Przeczytaj `LEKCJE.md`, ostatni plik w `digest/` i `PROTOCOL.md` (zasady).

## 1. Przegląd (5 minut)
- `python -m lab.agent_tools summary --since <data ostatniego pliku w digest/>`
- `docs/data/shadow.json`: test w przód (finaliści i obserwacja mocnych kandydatów na nowych danych). Strategia z co najmniej 20 transakcjami na nowych danych: porównaj średni R z oczekiwaniem i zapisz to w dzienniku.

## 2. Budowa (główna część)
Weź pierwszą niezrobioną pozycję z listy „Do zbudowania” w `ideas/backlog.md`. Zbuduj ją jako jedno z dwóch:
- nowy klocek: `lab/blocks/agent_<nazwa>.py`, dekorator `@block`, opis po polsku jednym zdaniem zrozumiałym dla laika;
- strategię własną: `lab/custom/<nazwa>.py` z funkcją `strategy(df, **params)`, siatką `SPACE` i opcjonalnie `TFS` (np. `(30,)`).

Potem:
```bash
python -m pytest -q tests          # wszystko musi przejść; zaglądanie w przyszłość jest sprawdzane automatycznie
```
Dodaj 1–3 hipotezy, które używają nowej rzeczy, w pliku `queue/agent/RRRR-MM-DD_poludnie.yaml`. Każda ma `author: agent-inzynier`, `priority` 2–3, unikalne `id` z datą i powód w `notes`. Sprawdź je:
```bash
python -m lab.agent_tools dry-run queue/agent/RRRR-MM-DD_poludnie.yaml   # błędy, liczba transakcji, czas (bez wyników R)
```
Oznacz pozycję w backlogu jako zbudowaną: `[zbudowane RRRR-MM-DD → nazwa]`.

Dostęp do innego rynku w klocku (np. BTC dla altcoina) bierz przez `engine.bars("BTCUSDT", df.attrs["tf"])`, wyrównując po czasie zamknięcia baru (`ts`). Nigdy nie wyrównuj po indeksie.

## 3. Zapis
Dopisz do `digest/RRRR-MM-DD.md` sekcję `## Południe`: 2–4 punkty, prosto. Co zbudowałeś i co to sprawdzi.
```bash
git add lab/blocks lab/custom queue/agent ideas digest
git commit -m "Agent południe: <krótko>"
git pull --rebase && git push
```

## Zakazy
- Nigdy `LAB_HOLDOUT=1`, `allow_holdout=True` ani zaglądanie w dane od 2025-01-01.
- Nie zmieniasz plików silnika (`engine.py`, `sim.c`, `protocol.py`, `runner.py`, `config.py`, `data.py`). Potrzebną zmianę opisz w dzienniku w sekcji „Do poprawy w silniku”.
- Nie zmieniasz protokołu, nie kasujesz plików, nie zgłaszasz finalistów i nie uruchamiasz HOLDOUT.
