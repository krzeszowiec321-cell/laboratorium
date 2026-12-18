"""godziny_lokalne, rebalans_indeks: pora, strona, wyjście i przyczynowość."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import godziny_lokalne as gl, rebalans_indeks as rb

KEYS = ("long_sig", "short_sig", "exit_long", "exit_short")


def _df30():
    ts = pd.date_range("2018-10-01", "2020-04-01", freq="30min", tz="UTC", inclusive="left")
    c = 1.1 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.0005, len(ts))))
    return pd.DataFrame(dict(ts=ts.as_unit("ms").asi8, o=c, h=c * 1.0005, l=c * 0.9995, c=c, v=1.0))


def _dfd():
    d = pd.bdate_range("2018-01-01", "2021-12-31")
    c = 3000 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.01, len(d))))
    me = (d + pd.offsets.MonthEnd(0)).values.astype("datetime64[D]")
    dd = d.values.astype("datetime64[D]")
    return pd.DataFrame(dict(ts=d.as_unit("ms").asi8, o=c, h=c * 1.005, l=c * 0.995, c=c, v=1.0, year=d.year, month=d.month,
                             date=d, tdl=np.busday_count(dd + np.timedelta64(1, "D"), me + np.timedelta64(1, "D"))))


def _causal(mod, df, tf, p, i):
    s = mod.strategy(df, **p)
    for c in [len(df) // 2] + [int(j) + 1 for j in i[-4:]]:
        d = df.iloc[:c].reset_index(drop=True)
        d.attrs.update(tf=tf)
        q = mod.strategy(d, **p)
        for k in KEYS:
            assert np.array_equal(s[k][:c], q[k])


@pytest.mark.parametrize("p", [dict(faza=0, start=420, koniec=780), dict(faza=1, start=780, koniec=1260)])
def test_godziny(p):
    df = _df30()
    df.attrs.update(tf=30)
    s = gl.strategy(df, **p)
    sig, other = (s["long_sig"], s["short_sig"]) if p["faza"] else (s["short_sig"], s["long_sig"])
    i = np.flatnonzero(sig)
    end = pd.to_datetime(df.ts.values[i], unit="ms") + pd.Timedelta(minutes=30)
    assert len(i) > 100 and not other.any() and not s["exit_long"][i].any()
    assert set(end.hour * 60 + end.minute) == {p["start"]} and set(end.month) <= {11, 12, 1, 2, 3} and end.dayofweek.max() < 5
    _causal(gl, df, 30, p, i)


@pytest.mark.parametrize("przes", [0, 10])
def test_rebalans(przes):
    df, p = _dfd(), dict(w=4, k=0.0, przes=przes)
    df.attrs.update(tf="D")
    s = rb.strategy(df, **p)
    i = np.flatnonzero(s["long_sig"] | s["short_sig"])
    assert len(i) > 35 and set(df.tdl.values[i]) == {4 + przes} and not s["exit_long"][i].any()
    for j in i:
        prev = df.c[df.date < df.date[j].replace(day=1)].iloc[-1]
        assert bool(s["short_sig"][j]) == (df.c[j] > prev)               # przeciw ruchowi miesiąca
        assert s["exit_long"][j + 4] and not s["exit_long"][j + 1:j + 4].any()
    _causal(rb, df, "D", p, i)
