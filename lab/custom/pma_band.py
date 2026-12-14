"""Stosunek ceny do krótkiej średniej (PMA, Wei i in.): ln(P/MA(n)) jako stan z histerezą.
Long od chwili, gdy ln(P/MA) > b, do chwili, gdy spadnie poniżej -b. Opcjonalnie short symetrycznie."""
import numpy as np
from .. import ind as I

SPACE = {"n": [10, 20, 50], "b": [0.0, 0.02, 0.05], "sl_atr": [3.0, 5.0]}


def strategy(df, n=20, b=0.02, sl_atr=3.0):
    c = df.c.values
    x = np.log(c / I.sma(c, n))
    K = len(c)
    L = np.zeros(K, bool); S = np.zeros(K, bool)
    sl_, ss_ = False, False
    for i in range(K):
        if np.isnan(x[i]):
            continue
        if sl_ and x[i] < -b:
            sl_ = False
        elif not sl_ and x[i] > b:
            sl_ = True
        if ss_ and x[i] > b:
            ss_ = False
        elif not ss_ and x[i] < -b:
            ss_ = True
        L[i], S[i] = sl_, ss_
    a = I.atr(df, 14)
    return dict(long_sig=L & ~I.bshift(L, 1), short_sig=S & ~I.bshift(S, 1), exit_long=~L, exit_short=~S, sl=sl_atr * a)
