"""dryf_fomc: kalendarz, wejście i wyjście przed ogłoszeniem, jedna transakcja na posiedzenie."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import dryf_fomc as M


def _df(tf=60, a="2014-01-02", b="2016-12-30"):
    t = pd.date_range(a, b, freq=f"{tf}min", tz="America/New_York").tz_convert("UTC")
    ny = t.tz_convert("America/New_York")
    t = t[(ny.dayofweek < 5) & (ny.hour != 17)]
    c = 2000 + np.cumsum(np.random.default_rng(1).normal(0, 2, len(t)))
    df = pd.DataFrame(dict(ts=t.tz_localize(None).values.astype("datetime64[ms]").astype(np.int64),
                           o=c, h=c + 3, l=c - 3, c=c, v=1.0))
    df.attrs.update(sym="US500", tf=tf)
    return df


def _end(df):
    return pd.DatetimeIndex(pd.to_datetime(df.ts + 3600000, unit="ms", utc=True)).tz_convert("America/New_York").tz_localize(None)


def test_kalendarz():
    f = M.FOMC
    assert f.is_monotonic_increasing and f.is_unique and (f.dayofweek < 5).all()
    n = pd.Series(1, index=f).groupby(f.year).sum()
    assert all(n[y] == (7 if y in (2020, 2027) else 8) for y in range(2013, 2028))
    d = np.array(["2024-12-13", "2024-12-16", "2024-12-17", "2024-12-18", "2024-12-19"], "datetime64[D]")
    assert list(M.days_left(d)[:4]) == [3, 2, 1, 0] and M.days_left(d)[4] > 20


@pytest.mark.parametrize("start", [1, 2])
@pytest.mark.parametrize("zapas", [0, 60])
@pytest.mark.parametrize("przes", [0, 10])
def test_godziny_1h(start, zapas, przes):
    df = _df()
    r, end = M.strategy(df, start=start, zapas=zapas, przes=przes), _end(df)
    ev = np.flatnonzero(r["long_sig"])
    assert 23 <= len(ev) <= 24 and not r["short_sig"].any() and not (r["long_sig"] & r["exit_long"]).any()
    for i in ev:
        j = i + 1 + int(np.argmax(r["exit_long"][i + 1:]))
        assert end[i].hour == 14 and end[j].hour == 14 - zapas // 60
        assert np.busday_count(end[i].date(), end[j].date()) == start and j - i < r["max_hold_bars"]
        assert (np.datetime64(end[j].date()) in M.FOMC.values.astype("datetime64[D]")) == (przes == 0)


def test_dziura_w_danych_nie_trzyma_przez_tygodnie():
    df, end = _df(), None
    end = _end(df)
    df = df[~np.asarray(end.normalize() == pd.Timestamp("2015-03-18"))].reset_index(drop=True)
    r, end = M.strategy(df, start=1), _end(df)
    i = np.flatnonzero(r["long_sig"] & np.asarray(end.normalize() == pd.Timestamp("2015-03-17")))[0]
    j = i + 1 + int(np.argmax(r["exit_long"][i + 1:]))
    assert (end[j] - end[i]) < pd.Timedelta(days=2)
