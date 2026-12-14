"""Zespół 9 kanałów Donchiana na zamknięciach (5, 10, 20, 30, 60, 90, 150, 250, 360 barów), wg „Catching Crypto Trends”.
Każdy kanał jest 'włączony' od zamknięcia powyżej maksimum zamknięć z n poprzednich barów do zamknięcia poniżej środka
kanału (połowa między maksimum a minimum zamknięć). Pozycja long, gdy włączonych jest co najmniej m kanałów;
wyjście, gdy liczba spadnie poniżej m. Silnik ma jedną pozycję naraz, więc to przybliżenie stopniowanej ekspozycji."""
import numpy as np
from .. import ind as I

LOOKBACKS = (5, 10, 20, 30, 60, 90, 150, 250, 360)
SPACE = {"m": [3, 5, 7], "sl_atr": [3.0, 5.0]}


def channel_states(c, lookbacks=LOOKBACKS):
    K = len(c)
    on = np.zeros((len(lookbacks), K), bool)
    for j, n in enumerate(lookbacks):
        hh = I.shift(I.roll_max(c, n), 1)
        ll = I.shift(I.roll_min(c, n), 1)
        mid = (hh + ll) / 2
        st = False
        for i in range(K):
            if np.isnan(hh[i]):
                continue
            if st and c[i] < mid[i]:
                st = False
            elif not st and c[i] > hh[i]:
                st = True
            on[j, i] = st
    return on


def strategy(df, m=5, sl_atr=3.0):
    c = df.c.values
    cnt = channel_states(c).sum(0)
    warm = ~np.isnan(I.shift(I.roll_max(c, LOOKBACKS[-1]), 1))
    state = (cnt >= m) & warm
    entry = state & ~I.bshift(state, 1)
    a = I.atr(df, 14)
    return dict(long_sig=entry, exit_long=~state, sl=sl_atr * a)
