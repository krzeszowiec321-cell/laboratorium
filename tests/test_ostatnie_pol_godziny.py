"""ostatnie_pol_godziny: właściwa godzina i strona, pomijane święta, niezależność od przyszłości."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.custom import ostatnie_pol_godziny as M


def _df(a="2022-10-20", b="2023-03-31", seed=3):
    """Sztuczne bary 30 min bez weekendów."""
    t = pd.date_range(a, b, freq="30min", tz="UTC")
    t = t[t.dayofweek < 5]
    c = 4000 + np.cumsum(np.random.default_rng(seed).normal(0, 5, len(t)))
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame(dict(ts=t.as_unit("ns").asi8 // 10**6, o=o, h=np.maximum(o, c) + 2, l=np.minimum(o, c) - 2, c=c, v=1.0))
    df.attrs["tf"] = 30
    return df


def _ny(df):
    return pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)).tz_convert("America/New_York")


@pytest.mark.parametrize("start", [0, 1])
def test_godzina_strona_i_kalendarz(start):
    df = _df()
    r = M.strategy(df, start=start, zm=0, k=0)
    ev, ny = r["long_sig"] | r["short_sig"], _ny(df)
    assert ev.sum() > 70 and not (r["long_sig"] & r["short_sig"]).any()
    assert set((ny[ev].hour * 60 + ny[ev].minute).tolist()) == {15 * 60}       # bar 15:00–15:30
    days = set(ny[ev].strftime("%Y-%m-%d"))
    assert min(days) >= "2022-11-07" and max(days) <= "2023-03-10"              # tylko czas zimowy
    assert not days & {"2022-11-24", "2022-11-25", "2022-12-26", "2023-01-02", "2023-01-16", "2023-02-20"}
    assert "2022-11-11" in days                                                 # Dzień Weterana: giełda działa
    by = pd.Series(np.arange(len(df)), index=ny)
    for i in np.flatnonzero(ev):
        d0 = ny[i].normalize()
        if start == 0:
            ref = df.o.values[by[d0 + pd.Timedelta(hours=9, minutes=30)]]
        else:
            prev = [x for x in by.index[:i] if x.hour == 15 and x.minute == 30][-1]
            if (prev.strftime("%Y-%m-%d") in ("2022-11-25", "2022-11-24", "2022-12-26", "2023-01-02", "2023-01-16", "2023-02-20")):
                continue
            ref = df.c.values[by[prev]]
        assert r["long_sig"][i] == (df.c.values[i] > ref)


def test_warunki_tylko_zawezaja_i_niepelna_sesja():
    df = _df()
    f = lambda **p: (lambda r: r["long_sig"] | r["short_sig"])(M.strategy(df, **p))
    allv, vol, mv = f(zm=0, k=0), f(zm=1.0, k=0), f(zm=0, k=2.0)
    assert 0 < vol.sum() < allv.sum() and 0 < mv.sum() < allv.sum()
    assert not (vol & ~allv).any() and not (mv & ~allv).any()
    i = int(np.flatnonzero(allv)[5])
    cut = df.drop(index=i - 4).reset_index(drop=True)                           # brak jednego baru w sesji
    cut.attrs["tf"] = 30
    r = M.strategy(cut, zm=0, k=0)
    assert not (r["long_sig"] | r["short_sig"])[i - 1]


@pytest.mark.parametrize("p", [dict(start=0, zm=1.0, k=0), dict(start=1, zm=1.0, k=1.0), dict(start=0, zm=1.0, k=0, koniec=750)])
def test_przyszlosc_bez_wplywu(p):
    df = E.bars("US500", 30).iloc[-12000:].reset_index(drop=True) if E.available("US500") else _df()
    full = M.strategy(df, **p)
    i = np.flatnonzero(full["long_sig"] | full["short_sig"])
    assert len(i) > 5
    for c in [len(df) // 2] + [int(j) + d for j in i[-6:] for d in (0, 1, 2)]:
        part = M.strategy(df.iloc[:c].reset_index(drop=True), **p)
        for s in ("long_sig", "short_sig"):
            assert np.array_equal(full[s][:c], part[s])
        assert np.array_equal(full["sl"][:c], part["sl"], equal_nan=True)
