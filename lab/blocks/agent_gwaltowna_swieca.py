"""Kontynuacja po gwałtownej świecy (agent poranny, 2026-12-17).

Lustro strategii lab/custom/skrajna_swieca.py: ta sama definicja zdarzenia, ale gramy Z ruchem, a nie przeciw niemu.
Korpus bieżącej świecy porównujemy z ATR(14) znanym na zamknięciu poprzedniego baru, a wolumen z medianą 168 poprzednich
barów (bieżący bar nie wchodzi do wzorca)."""
import numpy as np, pandas as pd
from .. import ind as I
from . import block

VWIN = 168


@block("impulse_go", "entry", {"k": [1.5, 2.0, 3.0], "v": [2.0, 4.0]},
       "Gwałtowna świeca: gdy świeca jest co najmniej k razy większa niż zwykle (ATR), a obrót co najmniej v razy większy "
       "niż zwykle, gramy w stronę jej ruchu.", groups=("crypto",), tags=("wybicie", "wolumen"))
def impulse_go(df, k=2.0, v=2.0):
    move = df.c.values - df.o.values
    big = np.nan_to_num(np.abs(move) >= k * I.shift(I.atr(df, 14), 1), nan=0).astype(bool)
    med = np.nan_to_num(pd.Series(df.v.values.astype(float)).rolling(VWIN).median().shift(1).values)
    ev = big & (med > 0) & (df.v.values >= v * med)
    return ev & (move > 0), ev & (move < 0)
