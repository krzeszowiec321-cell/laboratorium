"""Zespół trendów Donchiana w obie strony (agent poranny, 2026-12-24).

Lustro klocka donchian_ens (extra.py), który gra tylko long. Strona short: kanał n jest w trendzie spadkowym od zamknięcia
pod minimum z n POPRZEDNICH barów do zamknięcia nad środkiem tego kanału (dokładne lustro I2.donchian_state).
Dla jednego kanału stan wzrostowy i spadkowy się wykluczają (włączenie jednego wyłącza drugi, bo przecina środek).
Gdy przy małym m oba warunki zachodzą naraz (np. 2 kanały w górę i 2 w dół), klocek nie daje żadnego stanu.

Po co: na indeksach USA i krypto donchian_ens wychodzi „obiecujący”, ale gra tylko na wzrosty na rosnących rynkach.
Wersja dwustronna pozwala sprawdzić, czy stronie short też coś zostaje (mechanizm), czy zarabia tylko hossa.
auto=False: to narzędzie do prób obalenia, nie do losowania przez generator."""
import numpy as np
from .. import ind2 as I2
from . import block
from .extra import DON_ENS


def donchian_state_dn(df, n):
    """Stan spadkowy kanału n: włączony od zamknięcia pod minimum z n poprzednich barów do zamknięcia nad środkiem."""
    hh = I2.shift(I2.roll_max(df.h.values, n), 1)
    ll = I2.shift(I2.roll_min(df.l.values, n), 1)
    mid = (hh + ll) / 2.0
    c = df.c.values
    return I2.latch(c < ll, c > mid)


@block("donchian_ens_obie", "entry", {"m": [2, 3, 4]},
       "Zespół trendów Donchiana w obie strony: long, gdy co najmniej m z 5 kanałów (20–320 barów) jest w trendzie "
       "wzrostowym, short, gdy co najmniej m jest w trendzie spadkowym.",
       mode="state", tags=("trend", "wybicie"), auto=False)
def donchian_ens_obie(df, m=3):
    up = np.zeros(len(df), int)
    dn = np.zeros(len(df), int)
    for n in DON_ENS:
        up += I2.donchian_state(df, n)
        dn += donchian_state_dn(df, n)
    lo, sh = up >= m, dn >= m
    both = lo & sh
    return lo & ~both, sh & ~both
