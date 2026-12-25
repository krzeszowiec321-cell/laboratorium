"""fx_luka_weekend: rozpoznanie otwarcia tygodnia, kierunek gry przeciw luce, próg z przeszłości, przyczynowość."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import fx_luka_weekend as W


def _df(gaps, tf=60, seed=3):
    """Tygodnie po 120 barach 1h (pn-pt), między tygodniami przerwa 48 h i zadana luka (w ułamku ceny)."""
    rng = np.random.default_rng(seed)
    ts, c, t, p = [], [], pd.Timestamp("2015-01-04 22:00").value // 10**6, 1.10
    for w, g in enumerate(gaps):
        if w:
            t += 48 * 3600 * 1000
            p *= 1 + g
        for _ in range(120):
            p *= 1 + rng.normal(0, 0.0002)
            ts.append(t); c.append(p)
            t += tf * 60000
    c = np.array(c)
    df = pd.DataFrame(dict(ts=np.array(ts, dtype=np.int64), o=c, h=c * 1.0002, l=c * 0.9998, c=c, v=1.0))
    df.attrs.update(sym="EURUSD", tf=tf)
    return df


def test_otwarcia_tygodnia():
    df = _df([0.0] * 5)
    assert list(W.week_opens(df.ts.values)) == [120, 240, 360, 480]


def test_kierunek_i_prog():
    gaps = [0.0] + [0.001 * (1 if i % 2 else -1) for i in range(24)] + [0.006, -0.006]
    df = _df(gaps)
    s = W.strategy(df, k=2.0, trzymaj=720, sl_luka=1.0, cel=1, opoz=0)
    o = W.week_opens(df.ts.values)
    # pierwsze 20 otwarć bez średniej -> brak wejść
    assert not (s["long_sig"][o[:20]] | s["short_sig"][o[:20]]).any()
    # zwykłe luki (0,1%) poniżej progu 2 x średnia
    assert not (s["long_sig"][o[20:24]] | s["short_sig"][o[20:24]]).any()
    # duża luka w górę -> short, w dół -> long; stop i cel w cenie
    assert s["short_sig"][o[-2]] and not s["long_sig"][o[-2]]
    assert s["long_sig"][o[-1]] and not s["short_sig"][o[-1]]
    g = abs(df.c.values[o[-1]] - df.c.values[o[-1] - 1])
    assert np.isclose(s["sl"][o[-1]], g) and np.isclose(s["tp"][o[-1]], g)
    assert s["max_hold_bars"] > 12 - 1e-9


def test_opoznienie_i_przyczynowosc():
    gaps = [0.0] + [0.001 * (1 if i % 2 else -1) for i in range(24)] + [0.006]
    df = _df(gaps)
    o = W.week_opens(df.ts.values)
    s = W.strategy(df, k=2.0, opoz=240)
    assert s["short_sig"][o[-1] + 4] and not s["short_sig"][o[-1]]
    full = W.strategy(df, k=1.0)
    for cut in (o[-1], o[-1] + 1, o[-3] + 5):
        part = W.strategy(df.iloc[:cut].reset_index(drop=True), k=1.0)
        for key in ("long_sig", "short_sig"):
            assert np.array_equal(full[key][:cut], part[key][:cut])
        assert np.array_equal(full["sl"][:cut], part["sl"][:cut], equal_nan=True)


def test_rynek_bez_przerw():
    c = np.full(500, 100.0)
    df = pd.DataFrame(dict(ts=np.arange(500, dtype=np.int64) * 3600000, o=c, h=c, l=c, c=c, v=1.0))
    df.attrs.update(sym="BTCUSDT", tf=60)
    s = W.strategy(df)
    assert not s["long_sig"].any() and not s["short_sig"].any()
