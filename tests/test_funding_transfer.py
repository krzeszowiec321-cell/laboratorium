"""Transfer strategii z filtrem fundingu trafia tylko na rynki, które mają plik z fundingiem."""
import os
import numpy as np
from lab import generator as G, config as C, store


def test_transfer_funding_tylko_na_rynki_z_danymi(monkeypatch, tmp_path):
    base = {"run_id": "r1", "spec_id": "s1", "verdict": "kandydat", "market": "BTCUSDT", "tf": "1h", "title": "x"}
    spec = {"id": "s1", "entry": {"block": "ema_pullback", "params": {}},
            "filters": [{"block": "funding_filter", "params": {}}], "markets": ["BTCUSDT"], "tfs": [60]}
    monkeypatch.setattr(store, "leaderboard", lambda: [base])
    monkeypatch.setattr(G, "_find", lambda sid: spec)
    monkeypatch.setattr(G, "_raw_from", lambda s0: dict(s0))
    monkeypatch.setattr(G.E, "available", lambda m: True)
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    np.save(os.path.join(tmp_path, "ETHUSDT_funding.npy"), np.zeros((1, 2)))
    for seed in range(20):
        s = G.transfer_spec({}, np.random.default_rng(seed))
        assert s is None or s["markets"] == ["ETHUSDT"]


def test_transfer_bez_fundingu_bez_ograniczen(monkeypatch, tmp_path):
    base = {"run_id": "r1", "spec_id": "s1", "verdict": "kandydat", "market": "BTCUSDT", "tf": "1h", "title": "x"}
    spec = {"id": "s1", "entry": {"block": "ema_pullback", "params": {}}, "markets": ["BTCUSDT"], "tfs": [60]}
    monkeypatch.setattr(store, "leaderboard", lambda: [base])
    monkeypatch.setattr(G, "_find", lambda sid: spec)
    monkeypatch.setattr(G, "_raw_from", lambda s0: dict(s0))
    monkeypatch.setattr(G.E, "available", lambda m: True)
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    rynki = {G.transfer_spec({}, np.random.default_rng(seed))["markets"][0] for seed in range(40)}
    assert len(rynki) > 1
