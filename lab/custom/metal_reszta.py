"""Srebro względem złota: powrót odchylenia do zera (pozycja tylko na handlowanym metalu).

Z ruchu handlowanego rynku z n barów odejmujemy część wyjaśnioną ruchem partnera (beta z ostatnich WIN barów). Resztę
zamieniamy na z-score z WIN barów. Long, gdy rynek został w tyle (z spada poniżej -z0), short, gdy uciekł do przodu.
Wyjście, gdy reszta wróci do zera, po hold barach albo na SL.

Drugi rynek: zawsze bar zamknięty nie później niż bar handlowany. Dane partnera są czytane bez okresu HOLDOUT, więc od
2025-01-01 moduł nie daje sygnałów (test w przód i HOLDOUT wymagałyby świadomej zmiany przez człowieka)."""
import numpy as np, pandas as pd
from .. import config as C, engine as E, ind as I

TFS = ("D", 240)
SPACE = {"n": [3, 5, 10], "z0": [1.5, 2.0, 2.5], "hold": [5, 10], "sl_atr": [2.0, 3.0, 4.0]}
PARTNER = {"XAGUSD": "XAUUSD", "XAUUSD": "XAGUSD"}
WIN = 120


def partner_close(df, sym, tf):
    """Zamknięcie partnera wyrównane do barów df (tylko bary już zamknięte; starsze niż 4 doby = brak)."""
    p = E.bars(sym, tf)
    if C.tf_key(tf) == "D":
        key, pk = df["date"].values.astype("datetime64[ms]").astype(np.int64), p["date"].values.astype("datetime64[ms]").astype(np.int64)
    else:
        key, pk = df.ts.values.astype(np.int64), p.ts.values.astype(np.int64)
    j = np.searchsorted(pk, key, side="right") - 1
    ok = (j >= 0) & (key - pk[np.maximum(j, 0)] <= 4 * C.DAY)
    return np.where(ok, p.c.values[np.maximum(j, 0)], np.nan)


def residual_z(c, g, n):
    r1, g1 = pd.Series(I.roc(c, 1)), pd.Series(I.roc(g, 1))
    beta = (r1.rolling(WIN).cov(g1) / g1.rolling(WIN).var()).values
    return I.zscore(I.roc(c, n) - beta * I.roc(g, n), WIN)


def strategy(df, n=5, z0=2.0, hold=10, sl_atr=3.0):
    K = len(df)
    sym, tf = df.attrs.get("sym"), df.attrs.get("tf", "D")
    partner = PARTNER.get(sym)
    if partner is None:            # rynek bez partnera (np. BTC w testach): para zastępcza ze złotem, o ile są dane
        partner = "XAUUSD" if E.available("XAUUSD") else None
    if partner is None:
        z = np.full(K, np.nan)
    else:
        z = residual_z(df.c.values, partner_close(df, partner, tf), n)
    lo, hi = np.nan_to_num(z) < -z0, np.nan_to_num(z) > z0
    return dict(long_sig=lo & ~I.bshift(lo, 1), short_sig=hi & ~I.bshift(hi, 1),
                exit_long=np.nan_to_num(z, nan=-1.0) >= 0, exit_short=np.nan_to_num(z, nan=1.0) <= 0,
                sl=sl_atr * I.atr(df, 14), max_hold_bars=int(hold))
