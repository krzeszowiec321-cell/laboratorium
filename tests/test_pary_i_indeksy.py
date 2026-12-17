"""para_weekend, para_po_panice, indeks_maruder na właściwych rynkach: przyczynowość, strona i pora sygnału."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.custom import indeks_maruder, para_po_panice, para_weekend

CASES = [(para_weekend, "ETHBTC", 240, dict(k=0.75)), (para_weekend, "BNBBTC", 60, dict(k=0.75, cisza=1)),
         (para_po_panice, "ETHBTC", 240, dict(kb=1.0, kp=0.5)), (para_po_panice, "BNBBTC", 60, dict(kb=1.0, kp=0.5)),
         (indeks_maruder, "US100", "D", dict(n=60, z0=1.0)), (indeks_maruder, "US500", "D", dict(n=60, z0=1.0))]
NEED = {"ETHBTC": "BTCUSDT", "BNBBTC": "BTCUSDT", "US100": "US500", "US500": "US100"}


@pytest.mark.parametrize("mod,sym,tf,p", CASES)
def test_bez_przyszlosci(mod, sym, tf, p):
    if not (E.available(sym) and E.available(NEED[sym])):
        pytest.skip("brak danych")
    df = E.bars(sym, tf).iloc[-9000:].reset_index(drop=True)
    df.attrs.update(sym=sym, tf=tf)
    full = mod.strategy(df, **p)
    i = np.flatnonzero(full["long_sig"] | full["short_sig"])
    assert len(i) > 5
    for c in [len(df) // 2] + [int(j) + 1 for j in i[-4:]]:
        d = df.iloc[:c].reset_index(drop=True)
        d.attrs.update(sym=sym, tf=tf)
        part = mod.strategy(d, **p)
        for s in ("long_sig", "short_sig", "exit_long"):
            if s in full:
                assert np.array_equal(full[s][:c], part[s])
        assert np.allclose(full["sl"][:c], part["sl"], equal_nan=True)


@pytest.mark.parametrize("dzien", [0, 3])
def test_weekend_pora_i_strona(dzien):
    ts = pd.date_range("2020-01-01", "2021-06-01", freq="4h", tz="UTC", inclusive="left")
    c = np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, len(ts))))
    df = pd.DataFrame(dict(ts=ts.as_unit("ms").asi8, o=c, h=c * 1.01, l=c * 0.99, c=c, v=1.0))
    s = para_weekend.strategy(df, k=0.75, godz=24, dzien=dzien)
    i = np.flatnonzero(s["long_sig"] | s["short_sig"])
    assert len(i) > 10 and s["max_hold_bars"] == 6
    end = ts[i] + pd.Timedelta(hours=4)
    assert set(end.dayofweek) == {dzien} and set(end.hour) == {0}
    assert np.array_equal(c[i] < c[i - 12], s["long_sig"][i])
