"""Strategia bota K1 (Trap DTR) rozbita na pory doby UTC: które sesje niosą wynik bota.

To tylko opis, bez zmiany bota. Sygnały liczy dokładnie ten sam kod co dtr_trap (jeden Trap na dobę, te same
stopy, cele i wyjście na koniec doby). Potem zostawiamy tylko te transakcje bota, których sygnał przyszedł w wybranym
oknie (godzina zamknięcia baru sygnału, czas UTC). Pozostałe dni są pomijane, a nie zastępowane innym sygnałem.

Okna ustalone z góry, przed obejrzeniem wyników (doba UTC; pierwsze 2 h to zakres otwarcia, więc Trap nie pada wcześniej):
- okno 1: Azja, 02:00–08:00 UTC;
- okno 2: Europa przed USA, 08:00–13:00 UTC;
- okno 3: USA i wieczór, 13:00–24:00 UTC (bot i tak nie daje sygnału po ok. 22:05);
- okno 0: cała doba (to samo co dtr_trap; tylko do porównania).
"""
import numpy as np
from . import dtr_trap as D

TFS = (30,)
SPACE = {"okno": [1, 2, 3], "trap_min": [40], "fib_days": [44], "rr": [3.0]}
OKNA = {0: (0, 24 * 60), 1: (2 * 60, 8 * 60), 2: (8 * 60, 13 * 60), 3: (13 * 60, 24 * 60)}


def okno_mask(df, okno):
    """True dla barów, których zamknięcie (UTC) wypada w oknie [od, do) minut doby."""
    tf = D._tf_minutes(df)
    ts = df.ts.values.astype(np.int64)
    m = ((ts + tf * 60000) % D.DAY) // 60000     # minuta doby UTC w chwili zamknięcia baru sygnału
    od, do = OKNA[int(okno)]
    return (m >= od) & (m < do)


def strategy(df, okno=0, trap_min=40, fib_days=44, rr=3.0):
    out = D.strategy(df, trap_min=trap_min, fib_days=fib_days, rr=rr)
    keep = okno_mask(df, okno)
    out["long_sig"] = out["long_sig"] & keep
    out["short_sig"] = out["short_sig"] & keep
    return out
