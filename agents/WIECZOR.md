# Agent wieczorny — adwokat diabła, komisja i kronikarz (19:40 czasu polskiego)

Cel: zweryfikować, czy to, co wygląda dobrze, jest prawdziwe, i napisać użytkownikowi dziennik, który zrozumie bez wiedzy kwanta. Pracuj sprawnie, ok. 20–30 minut.

## 0. Przygotowanie
```bash
pip install -q -r requirements.txt
python -m lab.agent_tools fetch-data BTCUSDT ETHUSDT XAUUSD US100 US500
python -m lab.agent_tools summary --since <data i godzina ostatniej sekcji Wieczór w digest/>
```

Przeczytaj też `LEKCJE.md` (wnioski z wcześniejszych wyników, m.in. nieudany HOLDOUT trendu BTC). Po każdym HOLDOUT dopisz tam nową lekcję.

## 1. Adwokat diabła (nowi kandydaci i mocni kandydaci z obu ścieżek, maks. 3; ranking działu nowości: `docs/data/nowosci.json`)
Dla każdego: `python -m lab.agent_tools review "<run_id>"` (pokazuje kryteria, pogłębione testy i kod klocków). Szukaj:
- zaglądania w przyszłość, którego test mógł nie złapać (inne parametry, wyższy interwał, kalendarz),
- reguły niewykonalnej na żywo (stała godzina przy szerokim spreadzie, zlecenie na cenie, której nie było),
- wyniku zależnego od jednego okresu (np. tylko 2017 albo 2020–2021 na krypto) albo od jednego parametru,
- kopii czegoś już znanego (trend BTC 2017–2024) albo kopii istniejącego finalisty.

Werdykt wpisz w dzienniku: **wiarygodny**, **podejrzany** (dlaczego) albo **błąd** (co). Błąd w klocku agenta (`lab/blocks/agent_*.py`, `extra.py`) popraw i uruchom `python -m pytest -q tests`. Błąd w silniku tylko opisz.

## 2. Komisja: propozycja finalisty (maks. 2 na tydzień — sprawdź `finalists/` z ostatnich 7 dni)
Proponuj tylko, gdy spełnione są wszystkie warunki:
- werdykt kandydat albo mocny kandydat,
- pogłębione testy: opóźnienie ✓, przesunięcie ✓, walk-forward ✓,
- Twój przegląd: wiarygodny,
- strategia nie jest prawie kopią finalisty (ten sam rynek, interwał i wejście),
- ma sensowny mechanizm, czyli wiadomo, kto po drugiej stronie traci i dlaczego.

Plik `finalists/RRRR-MM-DD_<krótka_nazwa>.yaml`:
```yaml
run_id: "<spec_id>|<rynek>|<interwał>"
reason: "2–3 zdania po polsku: dlaczego to, a nie coś innego."
proposed_by: agent-komisja
proposed_at: "RRRR-MM-DDTHH:MM:SSZ"
```
Nie uruchamiasz HOLDOUT. Robi to człowiek: Actions → „HOLDOUT — ręczny test finalisty” albo prośba do Claude w czacie.

## 3. Dziennik (najważniejsze — to czyta użytkownik)
Plik `digest/RRRR-MM-DD.md`. Na górze (jeśli jeszcze nie ma): `# Dziennik laboratorium — <data>` i linia **W skrócie:** 2–3 zdania. Potem sekcja `## Wieczór`:
- liczby z doby: hipotezy, zestawy, kandydaci,
- co wyszło (maks. 3, z werdyktem adwokata diabła),
- co odpadło i dlaczego (maks. 3, najciekawsze porażki),
- co dalej,
- **Czeka na Twoją decyzję:** np. „zgłosiłem finalistę X — jeśli chcesz HOLDOUT, napisz w czacie albo uruchom workflow” albo „nic”.

Pisz prosto, po polsku, liczby w formacie polskim (przecinek). Bez entuzjazmu na wyrost: wynik w próbie to nie zysk, a szacunek miesięczny z panelu jest liczony w próbie.

## 4. Niedziela: zwiadowca
W niedzielę dodatkowo poszukaj w internecie 2–3 mało znanych pomysłów z dowodami. Źródła: prace naukowe (SSRN, arXiv), blogi kwantów, Quantpedia. Kryteria: nasze rynki (BTC, ETH, złoto, US100/US500, GER40) i interwały 1h, 4h, 1D. Dopisz je do `ideas/backlog.md` z linkiem, krótkim opisem reguły i oceną wiarygodności. Najlepszy zamień w hipotezę `queue/agent/RRRR-MM-DD_zwiadowca.yaml`. Pomiń to, co jest na liście „nie testujemy” w `ideas/backlog.md`.

## 5. Zapis
```bash
git add digest finalists queue/agent ideas lab/blocks
git commit -m "Agent wieczór: <krótko>"
git pull --rebase && git push
```

## Zakazy
Jak u agenta porannego: bez HOLDOUT i danych od 2025 r., bez zmian protokołu, bez kasowania czegokolwiek.
