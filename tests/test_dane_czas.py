"""Poprawka 2026-12-19: czas HistData (Nowy Jork z czasem letnim), wyrównanie tygodni, dziury w środku historii."""
import json
import numpy as np, pandas as pd
import pytest
from lab import config as C, data as D


def _ms(s):
    return pd.Timestamp(s).value // 10**6


def test_konwersja_lato_zima():
    txt = "20240715 093000;1;2;0.5;1.5;0\n20240115 093000;1;2;0.5;1.5;0\n"
    a = D._parse_histdata(txt)
    assert list(a[:, 0]) == [_ms("2024-07-15 13:30"), _ms("2024-01-15 14:30")]      # EDT = UTC−4, EST = UTC−5
    b = D._parse_histdata(txt, stary=True)
    assert list(b[:, 0]) == [_ms("2024-07-15 14:30"), _ms("2024-01-15 14:30")]      # dawna metoda: zawsze UTC−5


def _tydzien_fx(niedziela_ny):
    """Bary 5m od niedzieli 17:00 do piątku 17:00 czasu NY (rynek walutowy)."""
    st = pd.Timestamp(niedziela_ny + " 17:00").tz_localize(D.NY).tz_convert("UTC").tz_localize(None)
    t = pd.date_range(st, st + pd.Timedelta(days=5), freq="5min", inclusive="left")
    ts = t.values.astype("datetime64[ms]").astype(np.int64)
    c = 1.1 + 0.001 * np.sin(np.arange(len(ts)) / 50)
    return np.column_stack([ts, c, c + 0.0002, c - 0.0002, c, np.ones(len(ts))])


@pytest.mark.skipif("EURUSD" not in C.MARKETS, reason="brak rynku EURUSD w konfiguracji")
def test_wyrownanie_tygodni_fx():
    tyg = [_tydzien_fx(d) for d in ("2023-06-04", "2023-06-11", "2023-06-18", "2023-06-25", "2023-07-09")]
    tyg[1][:, 0] += 3600000          # tydzień przesunięty o +1 h (jak błąd HistData)
    tyg[3][:, 0] -= 3600000          # i o −1 h
    a = np.vstack(tyg)
    pt = D.przesuniecia_tygodni("EURUSD", a)
    assert sorted(pt.przes.dropna().astype(int).tolist()) == [-1, 0, 0, 0, 1]
    b, zle = D.wyrownaj_czas("EURUSD", a, log=lambda *x: None)
    assert zle == []
    assert set(D.przesuniecia_tygodni("EURUSD", b).przes.astype(int)) == {0}


def _tydzien_cme(poniedzialek):
    """Bary 5m pon–pt z codzienną przerwą 17:00–18:00 czasu NY (jak metale i indeksy na CME)."""
    out = []
    for d in pd.date_range(poniedzialek, periods=5, freq="D"):
        st = pd.Timestamp(d - pd.Timedelta(days=1)).strftime("%Y-%m-%d") + " 18:00"
        st = pd.Timestamp(st).tz_localize(D.NY).tz_convert("UTC").tz_localize(None)
        t = pd.date_range(st, st + pd.Timedelta(hours=23), freq="5min", inclusive="left")
        out.append(t.values.astype("datetime64[ms]").astype(np.int64))
    ts = np.concatenate(out)
    c = 2000 + np.sin(np.arange(len(ts)) / 40)
    return np.column_stack([ts, c, c + 0.5, c - 0.5, c, np.ones(len(ts))])


def test_wyrownanie_tygodni_przerwa():
    tyg = [_tydzien_cme(d) for d in ("2022-01-10", "2022-01-17", "2022-01-24", "2022-07-11", "2022-07-18")]
    tyg[2][:, 0] += 3600000
    tyg[4][:, 0] += 3600000
    a = np.vstack(tyg)
    assert D.kotwica("XAUUSD") == "przerwa"
    b, zle = D.wyrownaj_czas("XAUUSD", a, log=lambda *x: None)
    pt = D.przesuniecia_tygodni("XAUUSD", b)
    assert set(pt.przes.dropna().astype(int)) == {0} and len(pt) == 5 and zle == []


def test_luki_w_srodku_historii(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    monkeypatch.setitem(C.MARKETS["XAUUSD"], "start", "2022-12-19")
    a = np.vstack([_tydzien_cme("2022-12-19"), _tydzien_cme("2023-01-02")])
    a = a[pd.to_datetime(a[:, 0], unit="ms").normalize() != pd.Timestamp("2023-01-04")]   # brak środy
    dz = D.luki("XAUUSD", a, do=pd.Timestamp("2023-01-06"))
    # 25.12 (pon) i 1.01 to święta; brakują: 26–30.12 (tydzień bez danych) i środa 4.01
    assert pd.Timestamp("2023-01-04") in dz and pd.Timestamp("2022-12-26") in dz
    assert pd.Timestamp("2022-12-25") not in dz and pd.Timestamp("2023-01-02") not in dz
    D._zapisz_dni("XAUUSD", "puste", [pd.Timestamp("2022-12-26")])                       # potwierdzone święto
    assert pd.Timestamp("2022-12-26") not in D.luki("XAUUSD", a, do=pd.Timestamp("2023-01-06"))


def test_skala_dukascopy_w_srodku_historii():
    stare = np.column_stack([np.arange(0, 3000) * 300000.0 + _ms("2017-01-02"), *[np.full(3000, 2300.0)] * 4, np.ones(3000)])
    nowe_tail = np.column_stack([np.arange(0, 300) * 300000.0 + _ms("2026-01-05"), *[np.full(300, 6000.0)] * 4, np.ones(300)])
    old = np.vstack([stare, nowe_tail])
    luka = np.column_stack([np.arange(0, 300) * 300000.0 + _ms("2017-01-13"), *[np.full(300, 2.31)] * 4, np.ones(300)])
    out = D.match_scale(luka, old)                       # Dukascopy w innej skali (÷1000), a obok ceny ok. 2300
    assert out is not None and abs(np.median(out[:, 4]) - 2310.0) < 1e-6
