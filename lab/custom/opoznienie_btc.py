"""Doganianie BTC przez altcoina, który nie nadążył za gwałtownym ruchem (1h i 30 min).

Zdarzenie: zwrot BTC w barze >= k x odchylenie standardowe zwrotów BTC z WIN poprzednich barów. Oczekiwany ruch monety to
beta (z WIN poprzednich barów) razy ruch BTC. Jeśli moneta wykonała mniej niż (1 - q) tego ruchu, gramy w stronę BTC.
Wyjście po hold barach albo na SL.
Źródło pomysłu: Guo, Sang, Tu, Wang, "Cross-cryptocurrency return predictability" (JEDC 2024); reguły własne.

BTC jest dopasowany po czasie baru (ref_close z klocka rel_strength_btc) i czytany bez okresu HOLDOUT, więc od 2025-01-01
moduł nie daje sygnałów. Na samym BTC sygnałów nie ma z definicji (moneta wykonuje zawsze 100% ruchu)."""
import numpy as np, pandas as pd
from .. import ind as I
from ..blocks.agent_sila_btc import ref_close

TFS = (60, 30)
SPACE = {"k": [1.5, 2.0, 3.0], "q": [0.3, 0.6], "hold": [2, 6, 12], "sl_atr": [1.5, 3.0]}
WIN = 168


def strategy(df, k=2.0, q=0.6, hold=6, sl_atr=3.0):
    ra = pd.Series(I.roc(df.c.values.astype(float), 1))
    rb = pd.Series(I.roc(ref_close(df), 1))
    sd = rb.rolling(WIN).std().shift(1).values
    beta = (ra.rolling(WIN).cov(rb) / rb.rolling(WIN).var()).shift(1).values
    b, a = rb.values, ra.values
    exp = beta * b
    with np.errstate(invalid="ignore"):
        big = (np.abs(b) >= k * sd) & (beta > 0)
        lag = np.sign(b) * (exp - a) >= q * np.abs(exp)      # NaN daje False
    ev = big & lag
    return dict(long_sig=ev & (b > 0), short_sig=ev & (b < 0), sl=sl_atr * I.atr(df, 14), max_hold_bars=int(hold))
