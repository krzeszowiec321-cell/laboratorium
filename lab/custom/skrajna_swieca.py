"""Powrót po skrajnej świecy (wymuszone zamknięcia pozycji).

Bar o korpusie >= k x ATR(14) z poprzedniego baru i wolumenie >= v x mediana z 168 poprzednich barów (v = 0: bez wolumenu).
Gramy przeciw ruchowi: long po gwałtownym spadku, short po gwałtownym wzroście. Wyjście po hold barach albo na SL."""
import numpy as np, pandas as pd
from .. import ind as I

TFS = (60, 240)
SPACE = {"k": [2.0, 3.0, 4.0], "v": [2.0, 4.0], "hold": [4, 12, 24], "sl_atr": [1.5, 3.0]}
VWIN = 168


def strategy(df, k=3.0, v=2.0, hold=12, sl_atr=3.0):
    a = I.atr(df, 14)
    move = df.c.values - df.o.values
    ev = np.nan_to_num(np.abs(move) >= k * I.shift(a, 1), nan=0).astype(bool)
    if v > 0:
        med = pd.Series(df.v.values.astype(float)).rolling(VWIN).median().shift(1).values
        ev &= np.nan_to_num(df.v.values >= v * med, nan=0).astype(bool) & (np.nan_to_num(med) > 0)
    return dict(long_sig=ev & (move < 0), short_sig=ev & (move > 0), sl=sl_atr * a, max_hold_bars=int(hold))
