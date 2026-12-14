"""Percentylowe momentum (Han, Kang, Ryu): zwrot z n barów zamieniony na percentyl jego własnej historii (okno hist barów).
Long, gdy percentyl >= q; trzymanie przez hold barów (wyjście po czasie), potem ponowne wejście, jeśli warunek trwa.
Tylko long (strona krótka w publikacji traciła)."""
import numpy as np
from .. import ind as I

SPACE = {"n": [21, 28, 35], "q": [0.6, 0.67, 0.75], "hist": [365, 730], "hold": [5], "sl_atr": [3.0, 5.0]}


def strategy(df, n=28, q=0.67, hist=365, hold=5, sl_atr=3.0):
    r = I.roc(df.c.values, n)
    pr = I.pct_rank(r, hist)
    sig = np.nan_to_num(pr, nan=0.0) >= q
    a = I.atr(df, 14)
    return dict(long_sig=sig, sl=sl_atr * a, max_hold_bars=int(hold))
