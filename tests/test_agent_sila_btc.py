"""Filtr rel_strength_btc na altcoinie (ogólny test look-ahead używa BTC, gdzie filtr z definicji nic nie wpuszcza)."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
import lab.blocks as B
from lab.blocks import agent_sila_btc as M

B.load_all()
pytestmark = pytest.mark.skipif(not (E.available("BTCUSDT") and E.available("ETHUSDT")), reason="brak danych BTC/ETH")


def _eth(tf, rows=3000, **kw):
    return E.bars("ETHUSDT", tf, **kw).iloc[-rows:].reset_index(drop=True)


@pytest.mark.parametrize("tf", [60, 240, "D"])
@pytest.mark.parametrize("n", [10, 100])
def test_prefix_equal_and_active(tf, n):
    df = _eth(tf)
    al, as_ = M.rel_strength_btc(df, n)
    assert al.mean() > 0.2 and as_.mean() > 0.2 and not (al & as_).any()
    assert not (al | as_)[:n].any()
    for c in (n + 1, len(df) // 3, len(df) // 2 + 7, len(df) - 1):
        pl, ps = M.rel_strength_btc(df.iloc[:c].reset_index(drop=True), n)
        assert (pl == al[:c]).all() and (ps == as_[:c]).all()


def test_future_btc_does_not_matter(monkeypatch):
    """Zmiana cen BTC po barze k nie zmienia wyniku do baru k włącznie, a po nim już tak."""
    df, k = _eth(60), 1500
    base = M.rel_strength_btc(df, 20)
    orig = E.bars("BTCUSDT", 60)
    fake = orig.copy()
    fake.loc[fake.ts.values > df.ts.iloc[k], "c"] *= 3.0
    monkeypatch.setattr(M.E, "bars", lambda *a, **kw: fake)
    out = M.rel_strength_btc(df, 20)
    assert (out[0][:k + 1] == base[0][:k + 1]).all() and (out[1][:k + 1] == base[1][:k + 1]).all()
    assert (out[0][k + 1:k + 21] != base[0][k + 1:k + 21]).any()


def test_alignment_by_time():
    """Dziura w barach altcoina nie przesuwa BTC; siatka przesunięta o pół interwału też trafia w te same czasy."""
    ref = E.bars("BTCUSDT", 60).set_index("ts").c
    df = _eth(60).drop(index=range(100, 140)).reset_index(drop=True)
    r = M.ref_close(df)
    np.testing.assert_array_equal(r, ref.reindex(df.ts.values).values)
    off = _eth(240, offset_min=120)
    ro = M.ref_close(off)
    want = E.bars("BTCUSDT", 240, offset_min=120).set_index("ts").c.reindex(off.ts.values).values
    assert np.isfinite(ro).mean() > 0.99
    np.testing.assert_array_equal(ro, want)


def test_btc_itself_gives_no_trades():
    al, as_ = M.rel_strength_btc(E.bars("BTCUSDT", 240), 20)
    assert not al.any() and not as_.any()
