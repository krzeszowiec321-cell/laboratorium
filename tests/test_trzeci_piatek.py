"""trzeci_piatek: kalendarz wygasania, godziny wejścia i wyjścia, rozłączna kontrola."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import trzeci_piatek as M


def _df():
    ts = pd.date_range("2018-01-01", "2020-01-01", freq="30min", tz="UTC", inclusive="left")
    c = 4000 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.001, len(ts))))
    d = pd.DataFrame(dict(ts=ts.as_unit("ms").asi8, o=np.r_[c[0], c[:-1]], h=c * 1.001, l=c * 0.999, c=c, v=1.0))
    d.attrs.update(sym="US500", tf=30)
    return d


def test_kalendarz():
    x = set(M.expiry_days("2019-01-01", "2022-12-31").strftime("%Y-%m-%d"))
    assert {"2019-03-15", "2019-04-18", "2020-03-20", "2022-04-14", "2022-06-17"} <= x
    assert not {"2019-04-19", "2022-04-15"} & x            # Wielki Piątek


def test_godziny_i_kontrola():
    df = _df()
    ny = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)).tz_convert("America/New_York")
    end = np.asarray(ny.hour * 60 + ny.minute + 30)
    r, k = M.strategy(df, koniec=720), M.strategy(df, koniec=720, kontrola=1)
    assert 23 <= r["short_sig"].sum() <= 24 and not r["long_sig"].any()
    assert k["short_sig"].sum() > 60 and not (r["short_sig"] & k["short_sig"]).any()
    for s in (r, k):
        for i in np.flatnonzero(s["short_sig"]):
            j = i + 1 + int(np.argmax(s["exit_short"][i + 1:]))
            assert end[i] == 570 and end[j] == 720 and ny[i].date() == ny[j].date()
