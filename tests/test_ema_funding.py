"""ema_funding: filtr fundingu na printach syntetycznych (wyrównanie po czasie zamknięcia, okno 180 dni, brak danych)."""
import os, sys
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import config as C
from lab.blocks import extra as X
from lab.custom import ema_funding as M

H = 3600000


def _df(n=3000, seed=3):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
    ts = pd.Timestamp("2021-01-01").value // 10**6 + np.arange(n, dtype=np.int64) * H
    df = pd.DataFrame({"ts": ts, "o": c, "h": c * 1.003, "l": c * 0.997, "c": c, "v": 1.0})
    df.attrs["sym"], df.attrs["tf"] = "TESTUSDT", 60
    return df


def _fund(tmp_path, monkeypatch, arr):
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    X._FUND.clear()
    np.save(tmp_path / "TESTUSDT_funding.npy", np.asarray(arr, float))


def test_pozycja_wyrownana_po_zamknieciu(tmp_path, monkeypatch):
    df = _df()
    t0 = int(df.ts.iloc[100])
    # trzy printy: niski, wysoki, środkowy; pozycja w zakresie: 0.5 (jeden print), 1.0, 0.5
    _fund(tmp_path, monkeypatch, [[t0, 0.0001], [t0 + 8 * H, 0.0005], [t0 + 16 * H, 0.0003]])
    pos = M.funding_pozycja(df)
    close = df.ts.values + H
    assert np.isnan(pos[close < t0]).all()                         # przed pierwszym printem nic nie wiadomo
    i1 = np.flatnonzero((close >= t0 + 8 * H) & (close < t0 + 16 * H))
    assert np.allclose(pos[i1], 1.0)                               # print o 8 h znany dopiero od baru zamkniętego po nim
    assert pos[np.flatnonzero(close == t0 + 8 * H - H)[0]] == 0.5  # bar zamknięty godzinę wcześniej widzi stary print
    i2 = np.flatnonzero((close >= t0 + 16 * H) & (close - (t0 + 16 * H) <= C.DAY))
    assert np.allclose(pos[i2], 0.5)
    assert np.isnan(pos[close - (t0 + 16 * H) > C.DAY]).all()      # print starszy niż doba = brak danych


def test_filtr_blokuje_tylko_wejscia(tmp_path, monkeypatch):
    df = _df()
    ts = df.ts.values
    # stawka rośnie przez cały okres -> zawsze w górze zakresu -> filtr blokuje każde wejście (gdy dane są)
    _fund(tmp_path, monkeypatch, np.c_[ts[::8], np.linspace(0, 1e-3, len(ts[::8]))])
    bez = M.strategy(df, n=300, fund=0)
    z = M.strategy(df, n=300, fund=1, brak=1)
    assert bez["long_sig"].sum() > 0
    assert z["long_sig"].sum() == 0
    assert np.array_equal(bez["exit_long"], z["exit_long"])        # wyjście nie zależy od fundingu
    assert not z["short_sig"].any()


def test_brak_danych(tmp_path, monkeypatch):
    df = _df()
    _fund(tmp_path, monkeypatch, np.zeros((0, 2)))
    bez = M.strategy(df, n=300, fund=0)
    assert np.array_equal(M.strategy(df, n=300, fund=1, brak=1)["long_sig"], bez["long_sig"])
    assert M.strategy(df, n=300, fund=1, brak=0)["long_sig"].sum() == 0


def test_przyczynowosc(tmp_path, monkeypatch):
    df = _df()
    ts = df.ts.values
    rng = np.random.default_rng(5)
    _fund(tmp_path, monkeypatch, np.c_[ts[::8] + 1234, rng.normal(1e-4, 1e-4, len(ts[::8]))])
    full = M.strategy(df, n=300)
    assert full["long_sig"].sum() > 0
    for cut in (900, 1700, 2500):
        part = M.strategy(df.iloc[:cut].reset_index(drop=True), n=300)
        for k in ("long_sig", "exit_long", "sl"):
            assert np.array_equal(np.asarray(full[k][:cut], float), np.asarray(part[k], float), equal_nan=True), (k, cut)
