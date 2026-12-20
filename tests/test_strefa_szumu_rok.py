"""strefa_szumu_rok: pora roku, święta, zgodność z wersją zimową, dziury w sesji, niezależność od przyszłości."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import strefa_szumu as Z, strefa_szumu_rok as M

KEYS = ("long_sig", "short_sig", "exit_long", "exit_short", "sl")


@pytest.fixture(scope="module")
def df():
    ts = pd.date_range("2020-10-01", "2023-10-01", freq="30min", tz="UTC", inclusive="left")
    c = 4000 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 0.001, len(ts))))
    d = pd.DataFrame(dict(ts=ts.as_unit("ms").asi8, o=np.r_[c[0], c[:-1]], h=c * 1.001, l=c * 0.999, c=c, v=1.0))
    d.attrs.update(sym="US500", tf=30)
    return d


def _ev(r):
    return r["long_sig"] | r["short_sig"]


def _ny(df):
    return pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)).tz_convert("America/New_York")


def test_tylko_lato_bez_swiat(df):
    r, ny = M.strategy(df, powrot=0), _ny(df)
    ev = _ev(r)
    assert ev.sum() > 150 and not (r["long_sig"] & r["short_sig"]).any()
    assert {x.utcoffset().total_seconds() for x in ny[ev]} == {-4 * 3600.0}
    d = pd.Index(ny[ev].strftime("%Y-%m-%d"))
    assert d.is_unique and {4, 5, 6, 7, 8, 9, 10} <= set(ny[ev].month)
    ok = M.clock(df)[2]
    wolne = {"2021-04-02", "2021-05-31", "2021-07-05", "2021-09-06", "2022-06-20", "2022-07-04", "2023-06-19", "2023-07-03"}
    assert not ok[np.asarray(pd.Index(ny.strftime("%Y-%m-%d")).isin(list(wolne)))].any()
    assert ok[np.asarray(ny.strftime("%Y-%m-%d") == "2021-06-18")].all()         # Juneteenth dopiero od 2022
    end = np.asarray(ny.hour * 60 + ny.minute + 30)
    assert end[ev].min() >= 600 and end[ev].max() <= 900
    for i in np.flatnonzero(ev):
        j = i + 1 + int(np.argmax(r["exit_long"][i + 1:]))
        assert end[j] == 960 and ny[j].date() == ny[i].date()


def test_caly_rok_zgodny_z_zima_i_latem(df):
    ny = _ny(df)
    zima, lato, rok = _ev(Z.strategy(df)), _ev(M.strategy(df)), _ev(M.strategy(df, sezon=2))
    assert zima.sum() > 50 and not (zima & lato).any()
    poza = np.asarray(ny.month.isin([1, 2, 5, 6, 7, 8, 9, 10])) & np.asarray(ny >= pd.Timestamp("2021-01-01", tz=ny.tz))
    assert np.array_equal((zima | lato)[poza], rok[poza])      # różnice tylko po zmianie czasu, gdy wzorzec się buduje
    assert rok.sum() > zima.sum() + lato.sum()


def test_dziura_w_sesji_kasuje_dzien(df):
    ny, full = _ny(df), M.strategy(df, powrot=0)
    i = int(next(k for k in np.flatnonzero(_ev(full)) if ny[k].hour >= 11))
    d = df.drop(index=i - 2).reset_index(drop=True)            # brakuje jednego baru przed sygnałem
    assert _ev(full)[i] and not _ev(M.strategy(d, powrot=0))[i - 1]


@pytest.mark.parametrize("p", [dict(), dict(sezon=2, powrot=0, vm=1.5), dict(pora=0)])
def test_przyszlosc_bez_wplywu(df, p):
    full = M.strategy(df, **p)
    i = np.flatnonzero(_ev(full))
    for c in [len(df) // 2] + [int(j) + k for j in i[-4:] for k in (0, 1, 2)]:
        part = M.strategy(df.iloc[:c].reset_index(drop=True), **p)
        for k in KEYS:
            assert np.array_equal(full[k][:c], part[k], equal_nan=True)
