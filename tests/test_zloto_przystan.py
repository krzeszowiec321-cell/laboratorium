"""Testy modułu zloto_przystan: partner wyrównany po czasie zamknięcia, sygnał tylko po zamkniętej świecy US500, kontrola."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.custom import zloto_przystan as Z
from lab.custom.rotacja_zloto_btc import close_times


def _need():
    if not (E.available("XAUUSD") and E.available("US500")):
        pytest.skip("brak danych")


@pytest.mark.parametrize("tf", ["D", 240])
def test_partner_tylko_zamkniete_swiece(tf):
    _need()
    df, p = E.bars("XAUUSD", tf), E.bars("US500", tf)
    own_ct, p_ct = close_times("XAUUSD", df), close_times("US500", p)
    j = np.searchsorted(p_ct, own_ct, side="right") - 1
    ok = j >= 0
    assert (p_ct[j[ok]] <= own_ct[ok]).all()                      # świeca US500 zamknięta nie później niż nasza
    zs = Z.partner_z("XAUUSD", df, tf, 1)
    f = np.isfinite(zs)
    assert len(zs) == len(df) and f[np.argmax(f):].mean() > 0.9     # złoto ma dłuższą historię niż US500


@pytest.mark.parametrize("tf", ["D", 240])
def test_sygnaly_i_kontrola(tf):
    _need()
    df = E.bars("XAUUSD", tf)
    r = Z.strategy(df, n=1, z0=2.0, hold=10, ref=0)
    k = Z.strategy(df, n=1, z0=2.0, hold=10, ref=1)
    ls, lk = np.asarray(r["long_sig"], bool), np.asarray(k["long_sig"], bool)
    assert ls.sum() > 20 and lk.sum() > 20
    assert not (ls & lk).any()                                     # spadek i wzrost akcji wykluczają się
    assert not (ls[1:] & ls[:-1]).any()                            # tylko pierwszy bar stanu
    assert not np.asarray(r["short_sig"], bool).any()
    zs = Z.partner_z("XAUUSD", df, tf, 1)
    assert (zs[ls] < -2.0).all()


def test_brak_sygnalow_w_holdout():
    _need()
    df = E.bars("XAUUSD", "D")
    r = Z.strategy(df, n=1, z0=1.5, hold=5)
    d = np.asarray(df["date"]).astype("datetime64[D]")
    assert not np.asarray(r["long_sig"], bool)[d >= np.datetime64("2025-01-01")].any()
