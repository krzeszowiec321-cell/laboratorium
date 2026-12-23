"""Testy strategii korekta_okno na sztucznych świecach: wejście po korekcie i przebiciu jej szczytu, okno gaśnie."""
import os, sys
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import korekta_okno as K


def _df(c):
    c = np.asarray(c, float)
    o = np.r_[c[0], c[:-1]]
    return pd.DataFrame({"ts": np.arange(len(c)) * 3_600_000, "o": o, "h": np.maximum(o, c) + 0.1,
                         "l": np.minimum(o, c) - 0.1, "c": c, "v": 1.0})


def _trend(n=60):
    return list(np.linspace(100, 130, n))


def test_wejscie_po_korekcie():
    c = _trend() + [129.5, 129.0, 129.6, 131.0]            # 2 świece w dół, potem w górę, potem przebicie szczytu
    r = K.strategy(_df(c), k=2, okno=3, tp_r=2.0, buf=0.5, fast=5, slow=20, dotyk=0)
    sig = np.flatnonzero(r["long_sig"])
    assert sig[-1] == len(c) - 1
    i = sig[-1]
    assert r["sl"][i] > 0 and np.isclose(r["tp"][i], 2.0 * r["sl"][i])
    assert not r["short_sig"][-10:].any()


def test_okno_gasnie():
    c = _trend() + [129.5, 129.0, 129.4, 129.45, 129.5, 129.55, 131.0]   # przebicie dopiero po 5 świecach
    r = K.strategy(_df(c), k=2, okno=3, fast=5, slow=20, dotyk=0)
    assert not r["long_sig"][-7:].any()


def test_za_krotka_korekta():
    c = _trend() + [129.5, 129.9, 131.0]                   # tylko 1 świeca w dół przy k=2
    r = K.strategy(_df(c), k=2, okno=3, fast=5, slow=20, dotyk=0)
    assert not r["long_sig"][-3:].any()


def test_short_lustrzany():
    up = _trend() + [129.5, 129.0, 129.6, 131.0]
    dn = list(260 - np.asarray(up))
    ru = K.strategy(_df(up), k=2, okno=3, fast=5, slow=20, dotyk=0)
    rd = K.strategy(_df(dn), k=2, okno=3, fast=5, slow=20, dotyk=0)
    assert np.array_equal(ru["long_sig"], rd["short_sig"])
