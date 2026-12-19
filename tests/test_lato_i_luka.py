"""gotobi_rok, luka_otwarcia: kalendarz, pora, strona i przyczynowość (kurs syntetyczny)."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import gotobi, gotobi_rok as gr, luka_otwarcia as lo


def _df30(sym):
    ts = pd.date_range("2018-10-01", "2021-12-01", freq="30min", tz="UTC", inclusive="left")
    c = 110 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.0005, len(ts))))
    df = pd.DataFrame(dict(ts=ts.as_unit("ms").asi8, o=c, h=c * 1.0005, l=c * 0.9995, c=c, v=1.0))
    df.attrs.update(sym=sym, tf=30)
    return df


def _causal(mod, df, p, i):
    s = mod.strategy(df, **p)
    for c in [len(df) // 2] + [int(j) + 1 for j in i[-4:]]:
        d = df.iloc[:c].reset_index(drop=True)
        d.attrs.update(df.attrs)
        q = mod.strategy(d, **p)
        for k in ("long_sig", "short_sig", "sl", "tp"):
            if k in s:
                assert np.array_equal(s[k][:c].astype(float), q[k].astype(float), equal_nan=True)


def test_swieta_japonii():
    T = pd.Timestamp
    off, g = gr.calendar(2015, 2021)
    for d in ("2015-09-22", "2015-05-06", "2019-05-06", "2019-10-22", "2020-07-24", "2021-08-09", "2016-08-11", "2017-03-20"):
        assert T(d) in off
    assert T("2021-07-19") not in off and T("2020-10-12") not in off
    assert T("2020-05-01") in g and T("2019-07-12") in g                # 5.05 w Złotym Tygodniu, 15.07 to Dzień Morza


def test_gotobi_rok():
    df = _df30("USDJPY")
    lato, rok = (gr.strategy(df, start=420, pora=x)["long_sig"] for x in (1, 2))
    zima = gotobi.strategy(df, start=420)["long_sig"]
    assert lato.sum() > 80 and not (lato & zima).any()
    t = pd.to_datetime(df.ts.values, unit="ms")
    full = ~np.isin(t.month, [3, 4, 11])                               # stary kalendarz nie znał świąt z wiosny
    assert np.array_equal((lato | zima)[full], rok[full])
    end = (t[lato].tz_localize("UTC").tz_convert("Asia/Tokyo") + pd.Timedelta(minutes=30))
    assert set(end.hour * 60 + end.minute) == {420}
    nie = gr.strategy(df, start=420, pora=2, gotobi=0)["long_sig"]
    assert nie.sum() > rok.sum() and not (nie & rok).any()
    _causal(gr, df, dict(start=420), np.flatnonzero(lato))


@pytest.mark.parametrize("sym,zone,op,cl", [("US500", "America/New_York", 570, 960), ("GER40", "Europe/Berlin", 540, 1050)])
@pytest.mark.parametrize("opoz", [0, 150])
def test_luka(sym, zone, op, cl, opoz):
    df, p = _df30(sym), dict(k=1.0, opoz=opoz, cel=1)
    s = lo.strategy(df, **p)
    i = np.flatnonzero(s["long_sig"] | s["short_sig"])
    end = pd.to_datetime(df.ts.values, unit="ms", utc=True).tz_convert(zone) + pd.Timedelta(minutes=30)
    m = np.asarray(end.hour * 60 + end.minute)
    assert len(i) > 150 and set(m[i]) == {op + opoz} and {1, 7} <= set(end[i].month)
    assert not (s["long_sig"] & s["short_sig"]).any()
    closes = np.flatnonzero(m == cl)
    for j in i[:60]:
        if end[j].dayofweek in (2, 3) and end[j].month in (2, 3, 8, 10):   # zwykły środek tygodnia: wczorajsze zamknięcie
            gap = df.c[j] - df.c[closes[closes < j][-1]]
            assert bool(s["short_sig"][j]) == (gap > 0) and np.isclose(s["tp"][j], abs(gap)) and np.isclose(s["sl"][j], 2 * abs(gap))
    _causal(lo, df, p, i)
