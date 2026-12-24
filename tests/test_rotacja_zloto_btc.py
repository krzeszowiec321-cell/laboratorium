"""Testy rotacji złoto/BTC: opóźnienie drugiego rynku o co najmniej dobę, decyzja raz w tygodniu, kontrola bez partnera."""
import os, sys
import numpy as np
import pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import config as C, engine as E
from lab.custom import rotacja_zloto_btc as R


def test_price_at_bierze_tylko_przeszle_zamkniecia():
    ct = np.array([0, 10, 20], np.int64) * C.DAY
    c = np.array([1.0, 2.0, 3.0])
    out = R.price_at(ct, c, np.array([4, 10, 14, 22, 40], np.int64) * C.DAY)
    assert np.array_equal(out[:4], [1.0, 2.0, 2.0, 3.0]) and np.isnan(out[4])   # 40: zamknięcie starsze niż 5 dób


def test_poczatek_tygodnia():
    d = pd.date_range("2024-01-04", periods=10, freq="D")       # czwartek ... sobota tydzień później
    ws = R.week_start(pd.DataFrame({"date": d}))
    assert list(np.flatnonzero(ws)) == [0, 4]                      # pierwszy bar i poniedziałek 2024-01-08


@pytest.mark.parametrize("sym", ["XAUUSD", "BTCUSDT"])
def test_partner_opozniony_i_sygnal_raz_w_tygodniu(sym):
    other = R.PARTNER[sym]
    if not (E.available(sym) and E.available(other)):
        pytest.skip("brak danych")
    df = E.bars(sym, "D")
    p = E.bars(other, "D")
    own_ct, p_ct = R.close_times(sym, df), R.close_times(other, p)
    j = np.searchsorted(p_ct, own_ct - R.LAG, side="right") - 1
    ok = j >= 0
    assert (p_ct[j[ok]] <= own_ct[ok] - C.DAY).all()               # partner zamknięty co najmniej dobę wcześniej
    r = R.strategy(df, tyg=12, sl_atr=5.0, tryb=0)
    ls = np.asarray(r["long_sig"], bool)
    assert ls.sum() > 30 and not (ls & ~np.asarray(r["exit_long"], bool)).any()
    wk = (pd.to_datetime(df["date"][ls]).dt.isocalendar())
    assert not wk.duplicated(subset=["year", "week"]).any()        # najwyżej jedna decyzja w tygodniu
    k = R.strategy(df, tyg=12, sl_atr=5.0, tryb=1)
    assert (ls <= np.asarray(k["long_sig"], bool)).all()           # rotacja = kontrola + dodatkowy warunek
