"""opoznienie_btc na prawdziwym altcoinie: brak zaglądania w przyszłość, poprawna strona i brak sygnałów na BTC."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.blocks.agent_sila_btc import ref_close
from lab.custom import opoznienie_btc as M

ALT = next((s for s in ("LINKUSDT", "ETHUSDT") if E.available(s)), None)


@pytest.mark.skipif(ALT is None or not E.available("BTCUSDT"), reason="brak danych")
def test_przyczynowosc_i_strona():
    df = E.bars(ALT, 60).iloc[-4000:].reset_index(drop=True)
    full = M.strategy(df, k=1.5, q=0.3)
    i = np.flatnonzero(full["long_sig"] | full["short_sig"])
    assert len(i) > 5
    r = ref_close(df)
    assert all(r[j] > r[j - 1] for j in np.flatnonzero(full["long_sig"]))
    assert all(r[j] < r[j - 1] for j in np.flatnonzero(full["short_sig"]))
    for c in [1500, 2700] + [int(j) + 1 for j in i[-5:]]:
        part = M.strategy(df.iloc[:c].reset_index(drop=True), k=1.5, q=0.3)
        for s in ("long_sig", "short_sig"):
            assert np.array_equal(full[s][:c], part[s])


@pytest.mark.skipif(not E.available("BTCUSDT"), reason="brak danych")
def test_btc_bez_sygnalow():
    s = M.strategy(E.bars("BTCUSDT", 60), k=1.5, q=0.3)
    assert not s["long_sig"].any() and not s["short_sig"].any()
