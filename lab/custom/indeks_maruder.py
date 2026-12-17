"""US100 i US500: kupno tego indeksu, który został w tyle za drugim (1D, tylko long).

Logarytm stosunku indeksu do partnera zamieniamy na z-score z n sesji. Long, gdy z spada poniżej -z0. Wyjście, gdy
z wróci do zera, po hold sesjach albo na SL. Partner: bar dzienny z tej samej lub wcześniejszej daty (metal_reszta).
Partner jest czytany bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np
from .. import engine as E, ind as I
from .metal_reszta import partner_close

TFS = ("D",)
SPACE = {"n": [40, 60, 120], "z0": [0.75, 1.0, 1.5], "hold": [20, 40], "sl_atr": [3.0, 5.0]}
PARTNER = {"US100": "US500", "US500": "US100"}


def strategy(df, n=120, z0=1.5, hold=40, sl_atr=5.0):
    p = PARTNER.get(df.attrs.get("sym"))
    none = np.zeros(len(df), bool)
    if p is None or not E.available(p):                         # bez partnera nie ma sygnałów
        return dict(long_sig=none, short_sig=none.copy(), sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=int(hold))
    z = I.zscore(np.log(df.c.values.astype(float) / partner_close(df, p, "D")), int(n))
    lo = np.nan_to_num(z) < -float(z0)
    return dict(long_sig=lo & ~I.bshift(lo, 1), short_sig=none, exit_long=np.nan_to_num(z, nan=-1.0) >= 0,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=int(hold))
