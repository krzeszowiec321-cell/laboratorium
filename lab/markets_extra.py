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
}
