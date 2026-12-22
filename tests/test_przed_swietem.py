"""przed_swietem: kalendarze świąt, okno wejścia i wyjścia, przyczynowość."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import przed_swietem as P


def _dfd(sym):
    d = pd.bdate_range("2016-01-01", "2020-12-31")
    d = d[~d.isin(P.holidays(sym, d[0], d[-1]))]
    c = 3000 * np.exp(np.cumsum(np.random.default_rng(7).normal(0, 0.01, len(d))))
    df = pd.DataFrame(dict(ts=d.as_unit("ms").asi8, o=c, h=c * 1.005, l=c * 0.995, c=c, v=1.0, date=d.values))
    df.attrs.update(sym=sym, tf="D")
    return df


def test_kalendarze():
    fmt = lambda h: [x.strftime("%m-%d") for x in h]
    assert fmt(P.holidays("US500", "2019-01-01", "2019-12-31")) == \
        ["01-01", "01-21", "02-18", "04-19", "05-27", "07-04", "09-02", "11-28", "12-25"]
    assert fmt(P.holidays("UK100", "2019-01-01", "2019-12-31")) == \
        ["01-01", "04-19", "04-22", "05-06", "05-27", "08-26", "12-25", "12-26"]
    assert "05-01" in fmt(P.holidays("GER40", "2019-01-01", "2019-12-31"))


def test_okno_k1():
    df = _dfd("US500")
    s = P.strategy(df, k=1, sl_atr=2.0, tom=0, przes=0)
    d = pd.DatetimeIndex(df.date)
    # Święto Dziękczynienia 2019 (28.11): wejście na zamknięciu 26.11, wyjście na zamknięciu 27.11
    assert s["long_sig"][d.get_loc(pd.Timestamp("2019-11-26"))]
    assert s["exit_long"][d.get_loc(pd.Timestamp("2019-11-27"))]
    assert not s["exit_long"][d.get_loc(pd.Timestamp("2019-11-26"))]
    # Boże Narodzenie: 24.12 to sesja skrócona, więc brak wejścia 23.12
    assert not s["long_sig"][d.get_loc(pd.Timestamp("2019-12-23"))]
    assert not s["short_sig"].any()


def test_przyczynowosc():
    for sym in ("US500", "GER40", "UK100"):
        df = _dfd(sym)
        for p in (dict(k=2, tom=1, przes=0), dict(k=3, tom=0, przes=7)):
            s = P.strategy(df, sl_atr=2.0, **p)
            for c in (300, 700, 1100):
                q = P.strategy(df.iloc[:c].reset_index(drop=True).copy(), sl_atr=2.0, **p)
                for key in ("long_sig", "exit_long"):
                    assert np.array_equal(s[key][:c], q[key])
