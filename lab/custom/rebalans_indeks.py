"""Indeksy na koniec miesiąca: gra przeciw ruchowi miesiąca, bo fundusze przywracają stałe proporcje akcji i obligacji (1D).

Po miesiącu wzrostów fundusz 60/40 ma za dużo akcji i w ostatnich dniach miesiąca je sprzedaje, a po spadkach dokupuje.
Źródło: Harvey, Mazzoleni, Melone, "The Unintended Consequences of Rebalancing" (NBER 33554): efekt w ostatnich 4-5 dniach.
Uproszczenie: publikacja liczy odchylenie portfela 60/40, my mamy tylko akcje (bez obligacji), więc sygnałem jest ruch indeksu.

- w: wejście na zamknięciu `w` dni roboczych przed końcem miesiąca, wyjście na zamknięciu ostatniego dnia;
- k: |ruch od końca poprzedniego miesiąca| >= k x typowy ruch z tylu sesji (odchylenie z 60 sesji);
- przes: okno o tyle dni roboczych wcześniej (10 = próba kontrolna w środku miesiąca)."""
import numpy as np, pandas as pd
from .. import ind as I

TFS = ("D",)
SPACE = {"w": [3, 4, 5], "k": [0.0, 0.5, 1.0], "sl_atr": [1.5, 3.0], "przes": [0]}


def month_z(df):
    lc = np.log(df.c.values.astype(float))
    ym = df.year.values.astype(np.int64) * 12 + df.month.values
    prev = np.searchsorted(ym, ym, side="left") - 1                      # ostatnia sesja poprzedniego miesiąca
    sd = pd.Series(lc).diff().rolling(60).std().values
    z, ok = np.full(len(df), np.nan), prev >= 0
    z[ok] = (lc[ok] - lc[prev[ok]]) / (sd[prev[ok]] * np.sqrt((np.arange(len(df)) - prev)[ok]))
    return z


def strategy(df, w=4, k=0.5, sl_atr=3.0, przes=0):
    sl = float(sl_atr) * I.atr(df, 14)
    if "tdl" not in df:
        none = np.zeros(len(df), bool)
        return dict(long_sig=none, short_sig=none.copy(), sl=sl, max_hold_bars=int(w))
    left, z = df["tdl"].values - int(przes), month_z(df)
    with np.errstate(invalid="ignore"):
        hi, lo = (z > 0) & (z >= float(k)), (z < 0) & (z <= -float(k))
    ev = left == int(w)
    out = (left < 1) | (left > int(w))                                   # także gdy ostatni dzień miesiąca jest świętem
    return dict(long_sig=ev & lo, short_sig=ev & hi, exit_long=out, exit_short=out, sl=sl, max_hold_bars=int(w) + 1)
