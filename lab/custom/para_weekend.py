"""Pary krypto-krypto: powrót po dużym ruchu względnym z weekendu (1h i 4h).

Na pierwszym zamknięciu baru od północy UTC w dniu `dzien` (0 = poniedziałek) liczymy ruch pary z poprzednich 48 godzin.
Gdy przekracza k x typowy ruch z NW poprzednich takich okien (pierwiastek ze średniej kwadratów), gramy przeciw niemu.
Wyjście po `godz` godzinach albo na SL. cisza=1: średni obrót w oknie mniejszy niż w 5 dobach przed nim.
Inny `dzien` (np. 3 = czwartek, okno wtorek-środa) służy tylko jako próba kontrolna mechanizmu weekendu."""
import numpy as np, pandas as pd
from .. import ind as I
from ..blocks.extra import bar_ms

TFS = (240, 60)
SPACE = {"k": [0.25, 0.5, 0.75], "cisza": [0, 1], "godz": [24, 48, 96], "sl_atr": [2.0, 4.0], "dzien": [0]}
H, NW = 3600_000, 26


def strategy(df, k=0.5, cisza=0, godz=48, sl_atr=4.0, dzien=0):
    n, step = len(df), bar_ms(df)
    ls, ss = np.zeros(n, bool), np.zeros(n, bool)
    out = dict(long_sig=ls, short_sig=ss, sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=max(1, int(godz) * H // step))
    if n < 2 or step > 4 * H:
        return out
    end = df.ts.values.astype(np.int64) + step                  # chwila zamknięcia baru
    c, cv = df.c.values.astype(float), np.r_[0.0, np.cumsum(df.v.values.astype(float))]
    day = end // (24 * H)
    dow = (day + 3) % 7                                         # 1970-01-01 to czwartek; 0 = poniedziałek
    i = np.flatnonzero((dow == int(dzien)) & (np.r_[-1, day[:-1]] != day))
    i = i[end[i] % (24 * H) < step]                             # brak baru zaraz po północy = pomijamy
    if not len(i):
        return out
    a = np.searchsorted(end, end[i] - 48 * H, side="right") - 1
    b = np.searchsorted(end, end[i] - 168 * H, side="right") - 1
    ok = (b >= 0) & (i - a == 48 * H // step) & (a - b == 120 * H // step)          # tylko okna bez dziur
    mv = np.where(ok, np.log(c[i] / c[np.maximum(a, 0)]), np.nan)
    typ = np.sqrt(pd.Series(mv ** 2).rolling(NW, min_periods=NW // 2).mean().shift(1).values)
    with np.errstate(invalid="ignore", divide="ignore"):
        ev = np.abs(mv) >= float(k) * typ                       # NaN daje False
        if int(cisza):
            b0, a0 = np.maximum(b, 0), np.maximum(a, 0)
            ev &= (cv[i + 1] - cv[a0 + 1]) / 48 < (cv[a0 + 1] - cv[b0 + 1]) / 120
    ls[i[ev & (mv < 0)]] = True
    ss[i[ev & (mv > 0)]] = True
    return out
