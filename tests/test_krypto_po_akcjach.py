"""Testy modułu krypto_po_akcjach: US100 wyrównany po czasie zamknięcia, weekend przerywa stan na 4h, kontrola rozłączna."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.custom import krypto_po_akcjach as K
from lab.custom.rotacja_zloto_btc import close_times


def _need():
    if not (E.available("BTCUSDT") and E.available("US100")):
        pytest.skip("brak danych")


@pytest.mark.parametrize("tf", ["D", 240])
def test_partner_tylko_zamkniete_swiece(tf):
    _need()
    df, p = E.bars("BTCUSDT", tf), E.bars("US100", tf)
    own_ct, p_ct = close_times("BTCUSDT", df), close_times("US100", p)
    j = np.searchsorted(p_ct, own_ct, side="right") - 1
    ok = j >= 0
    assert (p_ct[j[ok]] <= own_ct[ok]).all()
    zp = K.partner_z("BTCUSDT", df, tf, 1)
    assert len(zp) == len(df) and np.isfinite(zp).sum() > 300


def test_weekend_bez_wartosci_na_4h():
    _need()
    df = E.bars("BTCUSDT", 240)
    zp = K.partner_z("BTCUSDT", df, 240, 1)
    own_ct = close_times("BTCUSDT", df)
    dow = ((own_ct // 86400000) + 3) % 7                    # 0 = poniedziałek
    hrs = (own_ct // 3600000) % 24
    sunday_midday = (dow == 6) & (hrs == 12)
    assert sunday_midday.sum() > 50
    assert np.isnan(zp[sunday_midday]).mean() > 0.95        # w niedzielę w południe US100 nie ma świeżej świecy


@pytest.mark.parametrize("tf", ["D", 240])
def test_sygnaly_i_kontrola(tf):
    _need()
    df = E.bars("BTCUSDT", tf)
    r = K.strategy(df, n=1, z0=1.5, z1=1.0, hold=6, ref=0)
    k = K.strategy(df, n=1, z0=1.5, z1=1.0, hold=6, ref=1)
    ls, lk = np.asarray(r["long_sig"], bool), np.asarray(k["long_sig"], bool)
    assert ls.sum() > 10 and lk.sum() > 10
    assert not (ls & lk).any()                              # akcje w panice i akcje spokojne wykluczają się
    assert not (ls[1:] & ls[:-1]).any()
    assert not np.asarray(r["short_sig"], bool).any()
    zp = K.partner_z("BTCUSDT", df, tf, 1)
    assert (zp[ls] < -1.5).all() and (zp[lk] > K.CALM).all()


def test_brak_sygnalow_w_holdout():
    _need()
    df = E.bars("BTCUSDT", "D")
    r = K.strategy(df, n=1, z0=1.5, hold=3)
    d = np.asarray(df["date"]).astype("datetime64[D]")
    assert not np.asarray(r["long_sig"], bool)[d >= np.datetime64("2025-01-01")].any()
