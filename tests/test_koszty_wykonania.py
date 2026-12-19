from lab import config as C


def test_koszty_wykonania_wg_rynku():
    k = C.koszt_wykonania("BTCUSDT")
    assert k["cost"] == C.MEXC_COST and k["stress"] == 1.0
    if "ETHBTC" in C.MARKETS:
        k = C.koszt_wykonania("ETHBTC")
        assert abs(k["cost"]["comm"] - 2 * C.MEXC_COST["comm"]) < 1e-12 and k["stress"] == 1.0
    k = C.koszt_wykonania("XAUUSD")
    assert k["cost"] is None and k["stress"] == 2.0
    assert C.opis_kosztu("XAUUSD") == "koszty rynku ×2"
