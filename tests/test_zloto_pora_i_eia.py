"""zloto_pora, eia_kontrola, waluta_ropa bez ropy: pora, strona, przyczynowość (dane sztuczne)."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.custom import eia_kontrola as ek, eia_reakcja as er, waluta_ropa as wr, zloto_pora as zp


def _df(sym):
    ts = pd.date_range("2018-10-01", "2020-01-01", freq="30min", tz="UTC", inclusive="left")
    c = 1500 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.001, len(ts))))
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame(dict(ts=ts.as_unit("ms").asi8, o=o, h=np.maximum(o, c) * 1.0005, l=np.minimum(o, c) * 0.9995, c=c, v=1.0))
    df.attrs.update(sym=sym, tf=30)
    return df


def _przyczynowe(f, df, sig):
    i = np.flatnonzero(sig)
    for c in [len(df) // 2] + [int(j) + 1 for j in i[-4:]]:
        part, full = f(df.iloc[:c].reset_index(drop=True)), f(df)
        for k in ("long_sig", "short_sig"):
            assert np.array_equal(full[k][:c], part[k])


@pytest.mark.parametrize("faza,start,koniec,strefa", [(0, 630, 900, "Europe/London"), (1, 540, 930, "Asia/Shanghai")])
def test_zloto_pora(faza, start, koniec, strefa):
    df = _df("XAUUSD")
    f = lambda d: zp.strategy(d, faza=faza, start=start, koniec=koniec)
    s = f(df)
    sig, inne = (s["long_sig"], s["short_sig"]) if faza else (s["short_sig"], s["long_sig"])
    end = pd.to_datetime(df.ts.values, unit="ms", utc=True).tz_convert(strefa) + pd.Timedelta(minutes=30)
    m = end.hour * 60 + end.minute
    assert sig.sum() > 300 and not inne.any() and set(m[sig]) == {start}
    assert s["exit_long"][m == koniec].all() and not s["exit_long"][(m >= start) & (m < koniec)].any()
    assert set(end.month[sig]) == set(range(1, 13))                # lato i zima
    _przyczynowe(f, df, sig)


def test_eia_kontrola():
    df = _df("WTIUSD")
    s = ek.strategy(df, k=0.0)
    sig = s["long_sig"] | s["short_sig"]
    ny = pd.to_datetime(df.ts.values, unit="ms", utc=True).tz_convert("America/New_York")
    assert sig.sum() > 40 and set(ny.dayofweek[sig]) == {1} and set((ny.hour * 60 + ny.minute)[sig]) == {630}
    e = er.strategy(df, k=0.0)
    assert not (sig & (e["long_sig"] | e["short_sig"])).any()
    _przyczynowe(lambda d: ek.strategy(d, k=0.0), df, sig)


def test_brak_ropy_to_blad(monkeypatch):
    monkeypatch.setattr(E, "available", lambda sym: False)
    with pytest.raises(RuntimeError, match="brak danych WTIUSD"):
        wr.strategy(_df("USDCAD"))
