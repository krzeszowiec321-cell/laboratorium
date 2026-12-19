"""Wersje danych (2026-12-19): przebiegi na starszej wersji są nieaktualne i liczą się od nowa."""
import json
from lab import config as C, store, runner, engine as E


def test_nieaktualny(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    monkeypatch.setattr(C, "WERSJE", {"XAUUSD": "2026-12-19T10:00:00Z"})
    (tmp_path / "manifest.json").write_text(json.dumps({"markets": {"US500": {"wersja": "2026-12-19T12:00:00Z"}}}))
    assert store.wersja_rynku("XAUUSD") == "2026-12-19T10:00:00Z"
    assert store.wersja_rynku("US500") == "2026-12-19T12:00:00Z"
    assert store.wersja_rynku("BTCUSDT") is None
    assert store.nieaktualny(dict(market="XAUUSD", dane_wersja=None))
    assert not store.nieaktualny(dict(market="XAUUSD", dane_wersja="2026-12-19T10:00:00Z"))
    assert store.nieaktualny(dict(market="US500", finished="2026-12-19T11:00:00Z"))        # sprzed wersjonowania
    assert not store.nieaktualny(dict(market="US500", finished="2026-12-19T13:00:00Z"))
    assert not store.nieaktualny(dict(market="BTCUSDT", finished="2020-01-01T00:00:00Z"))


def test_pick_next_przelicza_tylko_stare_rynki(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    monkeypatch.setattr(C, "WERSJE", {"XAUUSD": "2026-12-19T10:00:00Z"})
    monkeypatch.setattr(E, "available", lambda m: True)
    s = dict(id="h1", title="t", priority=2, markets=["BTCUSDT", "XAUUSD"], tfs=[60], _path="queue/x.yaml")
    lg = dict(done={"h1": dict(at="2026-12-18T00:00:00Z", runs=["h1|BTCUSDT|1h", "h1|XAUUSD|1h"])})
    got = runner.pick_next([s], lg)
    assert got is not None and got["_tylko"] == ["XAUUSD"]
    lg["done"]["h1"]["wersje"] = {"XAUUSD": "2026-12-19T10:00:00Z"}
    assert runner.pick_next([s], lg) is None


def test_odejmij_stary_wklad_raz(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    monkeypatch.setattr(C, "WERSJE", {"XAUUSD": "2026-12-19T10:00:00Z"})
    lg = dict(n_eff_total=10.0, sr_n=5, sr_m1=1.0, sr_m2=2.0)
    stary = dict(run_id="h|XAUUSD|1h", market="XAUUSD", finished="2026-12-18T00:00:00Z", n_eff=3.0, sr_mom=[2, 0.5, 0.4])
    assert store.odejmij_stary_wklad(lg, stary)
    assert abs(lg["n_eff_total"] - 7.0) < 1e-9 and lg["sr_n"] == 3
    assert not store.odejmij_stary_wklad(lg, stary)              # drugi raz nic nie odejmuje
    assert not store.odejmij_stary_wklad(lg, dict(stary, finished="2026-12-19T11:00:00Z", run_id="h2|XAUUSD|1h"))
