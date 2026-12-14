"""Klocki wyjścia sygnałem: (exit_long, exit_short) — wyjście na otwarciu następnego baru 5m."""
import numpy as np
from .. import ind as I
from . import block


def _b(x):
    return np.nan_to_num(np.asarray(x, float), nan=0.0).astype(bool)


@block("ma_exit", "exit", {"n": [10, 20, 50]},
       "Wyjście, gdy zamknięcie przetnie SMA(n) przeciwko pozycji.")
def ma_exit(df, n=20):
    m = I.sma(df.c.values, n)
    c = df.c.values
    return _b(c < m), _b(c > m)


@block("rsi_exit", "exit", {"n": [2, 14], "th": [60, 70]},
       "Wyjście na odbiciu: long zamykany gdy RSI(n) > th, short gdy RSI(n) < 100-th.")
def rsi_exit(df, n=2, th=70):
    r = I.rsi(df.c.values, n)
    return _b(r > th), _b(r < 100 - th)


@block("channel_mid_exit", "exit", {"n": [10, 20, 50]},
       "Wyjście, gdy zamknięcie przejdzie przez środek kanału Donchiana z n barów.")
def channel_mid_exit(df, n=20):
    hh, ll = I.roll_max(df.h.values, n), I.roll_min(df.l.values, n)
    mid = (hh + ll) / 2
    c = df.c.values
    return _b(c < mid), _b(c > mid)


@block("prev_extreme_exit", "exit", {"k": [1, 2]},
       "Wyjście, gdy zamknięcie wybije poprzednie ekstremum przeciw pozycji (long: poniżej dołka sprzed k barów).")
def prev_extreme_exit(df, k=1):
    c = df.c.values
    return _b(c < I.shift(df.l.values, k)), _b(c > I.shift(df.h.values, k))
