"""gotobi, koniec_miesiaca_fx: kalendarz, pora, strona i przyczynowość (bez danych USD/JPY i EUR/USD: kurs syntetyczny)."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.custom import gotobi, koniec_miesiaca_fx as km


def _df30():
    ts = pd.date_range("2018-10-01", "2021-04-01", freq="30min", tz="UTC", inclusive="left")
    c = 110 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.0005, len(ts))))
    df = pd.DataFrame(dict(ts=ts.as_unit("ms").asi8, o=c, h=c * 1.0005, l=c * 0.9995, c=c, v=1.0))
    df.attrs.update(sym="USDJPY", tf=30)
    return df


def test_kalendarz_gotobi():
    off, g = gotobi.calendar(2018, 2021)
    T = pd.Timestamp
    assert T("2020-11-20") in g and T("2020-11-25") in g
    assert T("2020-12-04") in g and T("2020-12-05") not in g            # 5.12.2020 to sobota
    assert T("2021-02-10") in g and T("2020-12-30") in g
    assert T("2019-01-14") in off and T("2018-12-24") in off and T("2020-02-24") in off


@pytest.mark.parametrize("p", [dict(start=180), dict(start=480), dict(faza=1), dict(faza=1, ruch=1), dict(gotobi=0)])
def test_gotobi_pora_strona_i_bez_przyszlosci(p):
    df = _df30()
    s = gotobi.strategy(df, **p)
    sig = s["short_sig"] if p.get("faza") else s["long_sig"]
    other = s["long_sig"] if p.get("faza") else s["short_sig"]
    i = np.flatnonzero(sig)
    assert len(i) > 15 and not other.any()
    end = pd.to_datetime(df.ts.values[i], unit="ms", utc=True).tz_convert("Asia/Tokyo") + pd.Timedelta(minutes=30)
    want = 600 if p.get("faza") else p.get("start", 180)
    assert set(end.hour * 60 + end.minute) == {want} and set(end.month) <= {11, 12, 1, 2, 3}
    assert int(s["max_hold_bars"] * 6) == (24 if p.get("faza") else (595 - want) // 5)
    for c in [len(df) // 2] + [int(j) + 1 for j in i[-4:]]:
        d = df.iloc[:c].reset_index(drop=True)
        d.attrs.update(sym="USDJPY", tf=30)
        q = gotobi.strategy(d, **p)
        assert np.array_equal(s["long_sig"][:c], q["long_sig"]) and np.array_equal(s["short_sig"][:c], q["short_sig"])


@pytest.mark.parametrize("sym", ["EURUSD", "USDJPY"])
@pytest.mark.parametrize("przes", [0, 10])
def test_koniec_miesiaca(sym, przes):
    if not (E.available("US500") and E.available("EURGBP")):
        pytest.skip("brak danych")
    df = E.bars("EURGBP", "D").copy()                                    # tylko kalendarz i wyrównanie dat z US500
    df.attrs.update(sym=sym, tf="D")
    s = km.strategy(df, w=2, k=0.0, przes=przes)
    i = np.flatnonzero(s["long_sig"] | s["short_sig"])
    assert len(i) > 80 and set(df.tdl.values[i]) == {2 + przes}
    u = E.bars("US500", "D")
    ud = pd.DatetimeIndex(u["date"])
    for j in i[::9]:
        day = pd.Timestamp(df["date"].values[j])
        now = u.c.values[ud <= day][-1]
        prev = u.c.values[ud < day.replace(day=1)][-1]
        assert bool(s["long_sig"][j]) == ((now > prev) == (sym == "EURUSD"))
    for c in [len(df) // 2] + [int(j) + 1 for j in i[-4:]]:
        d = df.iloc[:c].reset_index(drop=True)
        d.attrs.update(sym=sym, tf="D")
        q = km.strategy(d, w=2, k=0.0, przes=przes)
        for key in ("long_sig", "short_sig", "exit_long", "exit_short"):
            assert np.array_equal(s[key][:c], q[key])
