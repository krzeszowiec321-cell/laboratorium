# Agent poranny — analityk i inżynier (07:40 czasu polskiego)

Cel: zamienić wyniki z ostatniej doby w lepsze następne pytania. Nie szukasz „wygranej”, tylko tego, co jest prawdziwe. Pracuj sprawnie, ok. 20–30 minut.

## 0. Przygotowanie
```bash
pip install -q -r requirements.txt
python -m lab.agent_tools fetch-data BTCUSDT ETHUSDT XAUUSD US100 US500   # tylko potrzebne rynki
```
Przeczytaj `LEKCJE.md` (wnioski z wcześniejszych wyników), `PROTOCOL.md` (zasady), `docs/data/status.json` i ostatni plik w `digest/`.

## 1. Co się wydarzyło
`python -m lab.agent_tools summary --since <data ostatniego pliku w digest/>`. Pokazuje werdykty, najlepsze przebiegi, pogłębione testy, błędy kolejki i klocków.

## 2. Nowe hipotezy (3–6 dziennie, nie więcej)
Każda hipoteza ma w polu `notes` powód, dla którego warto ją sprawdzić. Dobre powody:
- **Kandydat lub obiecująca.** Sprawdź, czy mechanizm działa gdzie indziej (rynek kontrolny, inny interwał) albo czy filtr reżimu ma ekonomiczne uzasadnienie.
- **Odrzucona przez koszty.** Wersja o mniejszym obrocie: wyższy interwał, dłuższe trzymanie, wejście limitem.
- **Pomysł z `ideas/backlog.md`.** Bierz od góry i oznacz jako wzięty.

Złe powody: „podkręcę parametry, aż wyjdzie”. Generator już robi losowe mutacje. Ty dodajesz to, czego losowanie nie wymyśli: mechanizm, kontekst, wiedzę z literatury.

Zapisz je w pliku `queue/agent/RRRR-MM-DD_rano.yaml`. Każda hipoteza ma `author: agent-analityk`, `priority` 2–4 i unikalne `id` z datą. Format jest opisany w `lab/spec.py`, przykłady są w `queue/*.yaml`, a dostępne klocki w `docs/data/blocks.json`. Sprawdź plik:
```bash
python -m lab.agent_tools dry-run queue/agent/RRRR-MM-DD_rano.yaml   # błędy, liczba transakcji, czas (bez wyników R)
```
Wyników R nie liczysz lokalnie. Silnik policzy je w najbliższym cyklu i wpisze do rejestru prób. Każda próba ma być policzona, bo od tego zależy deflowany Sharpe.

## 3. Nowy klocek (opcjonalnie, maks. 1 dziennie)
Dodajesz go, gdy hipoteza wymaga reguły, której nie ma. Nowy plik: `lab/blocks/agent_<nazwa>.py`, dekorator `@block`, opis po polsku (jedno zdanie zrozumiałe dla laika). Potem:
```bash
python -m pytest -q tests        # wszystko musi przejść, w tym test zaglądania w przyszłość
```
Nie zmieniaj plików silnika (`engine.py`, `sim.c`, `protocol.py`, `runner.py`, `config.py`). Błąd w nich opisz w dzienniku w sekcji „Do poprawy w silniku”.

## 4. Zapis
Dopisz do `digest/RRRR-MM-DD.md` sekcję `## Rano`: 3–6 punktów po polsku, prosto. Co dodałeś i dlaczego. Jeśli pliku nie ma, utwórz go z nagłówkiem `# Dziennik laboratorium — <data>`.
```bash
git add queue/agent lab/blocks digest ideas
git commit -m "Agent rano: <krótko>"
git pull --rebase && git push
```

## Zakazy
- Nigdy `LAB_HOLDOUT=1`, `allow_holdout=True` ani zaglądanie w dane od 2025-01-01.
- Nie zmieniasz progów, okresów ani kosztów w protokole.
- Nie kasujesz wyników, hipotez ani dzienników.
- Nie zgłaszasz finalistów (robi to agent wieczorny) i nie uruchamiasz HOLDOUT.
