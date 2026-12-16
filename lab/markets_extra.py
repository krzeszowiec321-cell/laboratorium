"""Rynki dodawane przez dział nowości (agent „odkrywca”). Tylko DOPISUJEMY nowe wpisy — istniejących rynków nie zmieniamy.

Każdy wpis: symbol -> dict jak w config.MARKETS, plus źródło danych:
- krypto z Binance:  source="binance" (symbol musi istnieć na Binance spot, np. "AVAXUSDT")
- CFD/FX/surowce:    source="dukascopy", histdata="<para z lab/histdata_pairs.csv>" (historia M1 z HistData),
                     duka="<kod instrumentu Dukascopy>" (świeże dni), opcjonalnie duka_scale (dzielnik cen Dukascopy)
Pola kosztów: spread ("pts", x) albo ("bp", x), comm, comm_tp, slip, fin_l, fin_s (ułamki ceny; fin = na dobę).
day: "utc" | "fx" | "ny_cash" | "de_cash";  group: "crypto" | "metal" | "index" | "fx" | "energy";  controls: lista rynków.

Przykład (zakomentowany):
    "WTIUSD": dict(start="2012-01-02", spread=("bp", 4.0), comm=0.0, comm_tp=0.0, slip=0.00003, fin_l=0.0002, fin_s=0.0002,
                   group="energy", day="fx", controls=[], source="dukascopy", histdata="wtiusd", duka="lightcmdusd"),
"""
EXTRA = {
    # 2026-12-16 rano. Koszty ostrożne, jak u brokera detalicznego. Rynki kontrolne puste: c6 = 4/4 podokresy na plusie
    # (Brent byłby prawie kopią WTI, więc nie jest niezależnym sprawdzeniem).
    # Uwaga WTI: to CFD na kontrakt terminowy, zmiana serii może dać skok ceny — unikać długiego trzymania pozycji.
    "WTIUSD": dict(start="2011-01-03", spread=("pts", 0.04), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.0002, fin_s=0.0002,
                   group="energy", day="fx", controls=[], source="dukascopy", histdata="wtiusd", duka="lightcmdusd"),
    "EURGBP": dict(start="2010-01-04", spread=("bp", 1.5), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00005, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eurgbp", duka="eurgbp"),
}
