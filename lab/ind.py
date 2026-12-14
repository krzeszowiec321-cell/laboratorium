"""Wskaźniki (zgodne z TradingView tam, gdzie to ma znaczenie). Wszystkie są przyczynowe:
wartość dla baru k zależy tylko od danych do zamknięcia baru k."""
import numpy as np, pandas as pd
import scipy.signal as ss


def _a(x):
    return np.asarray(x, float)


def _first_valid(x):
    m = ~np.isnan(x)
    return int(np.argmax(m)) if m.any() else len(x)


def shift(x, k=1):
    x = _a(x)
    out = np.full(len(x), np.nan)
    if k > 0:
        out[k:] = x[:-k]
    elif k < 0:
        out[:k] = x[-k:]
    else:
        out[:] = x
    return out


def bshift(x, k=1):
    """Przesunięcie tablicy bool (brak = False)."""
    x = np.asarray(x, bool)
    out = np.zeros(len(x), bool)
    if k > 0:
        out[k:] = x[:-k]
    return out


def sma(x, n):
    return pd.Series(_a(x)).rolling(n, min_periods=n).mean().values


def _iir(x, n, a):
    x = _a(x)
    out = np.full(len(x), np.nan)
    f = _first_valid(x)
    if len(x) - f < n:
        return out
    out[f + n - 1] = np.mean(x[f:f + n])
    if len(x) > f + n:
        y, _ = ss.lfilter([a], [1, -(1 - a)], x[f + n:], zi=[out[f + n - 1] * (1 - a)])
        out[f + n:] = y
    return out


def ema(x, n):
    return _iir(x, n, 2.0 / (n + 1))


def rma(x, n):
    """Wilder / SMMA (ta.rma)."""
    return _iir(x, n, 1.0 / n)


smma = rma


def wma(x, n):
    x = _a(x)
    w = np.arange(1, n + 1, dtype=float)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = np.convolve(x, w[::-1], mode="valid") / w.sum()
    return out


def hma(x, n):
    return wma(2 * wma(x, max(n // 2, 1)) - wma(x, n), max(int(np.sqrt(n)), 1))


def stdev(x, n):
    return pd.Series(_a(x)).rolling(n, min_periods=n).std(ddof=0).values


def roll_max(x, n):
    return pd.Series(_a(x)).rolling(n, min_periods=n).max().values


def roll_min(x, n):
    return pd.Series(_a(x)).rolling(n, min_periods=n).min().values


def roll_sum(x, n):
    return pd.Series(_a(x)).rolling(n, min_periods=n).sum().values


def pct_rank(x, n):
    """Ranga procentowa bieżącej wartości w oknie n barów (0..1)."""
    return pd.Series(_a(x)).rolling(n, min_periods=n).rank(pct=True).values


def zscore(x, n):
    m, s = sma(x, n), stdev(x, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (_a(x) - m) / s


def roc(c, n):
    c = _a(c)
    return c / shift(c, n) - 1.0


def true_range(h, l, c):
    h, l, c = _a(h), _a(l), _a(c)
    pc = shift(c, 1)
    tr = np.fmax(h - l, np.fmax(np.abs(h - pc), np.abs(l - pc)))
    tr[0] = h[0] - l[0]
    return tr


def atr(df, n=14):
    return rma(true_range(df.h.values, df.l.values, df.c.values), n)


def rsi(c, n=14):
    d = np.diff(_a(c), prepend=np.nan)
    up = rma(np.nan_to_num(np.maximum(d, 0)), n)
    dn = rma(np.nan_to_num(np.maximum(-d, 0)), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = 100 - 100 / (1 + up / dn)
    r[(dn == 0) & ~np.isnan(up)] = 100
    return r


def macd(c, fast=12, slow=26, sig=9):
    m = ema(c, fast) - ema(c, slow)
    s = ema(m, sig)
    return m, s, m - s


def stoch(df, k=14, d=3, smooth=3):
    hh, ll = roll_max(df.h.values, k), roll_min(df.l.values, k)
    with np.errstate(divide="ignore", invalid="ignore"):
        raw = 100 * (df.c.values - ll) / (hh - ll)
    kk = sma(raw, smooth)
    return kk, sma(kk, d)


def adx(df, n=14):
    h, l, c = df.h.values, df.l.values, df.c.values
    up, dn = np.diff(h, prepend=np.nan), -np.diff(l, prepend=np.nan)
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    trr = rma(true_range(h, l, c), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * rma(pdm, n) / trr
        mdi = 100 * rma(mdm, n) / trr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    f = _first_valid(dx)
    dx[f:] = np.nan_to_num(dx[f:], nan=0.0)
    return rma(dx, n), pdi, mdi


def bollinger(c, n=20, k=2.0):
    m, s = sma(c, n), stdev(c, n)
    return m, m + k * s, m - k * s


def keltner(df, n=20, mult=2.0):
    m = ema(df.c.values, n)
    a = atr(df, n)
    return m, m + mult * a, m - mult * a


def donchian(df, n):
    """Kanał z n barów WŁĄCZNIE z bieżącym (do wybicia używaj shift(...,1))."""
    return roll_max(df.h.values, n), roll_min(df.l.values, n)


def supertrend(df, n=10, mult=3.0):
    """Zwraca (linia, kierunek) — kierunek 1 = wzrost, -1 = spadek (jak ta.supertrend z odwrotnym znakiem)."""
    h, l, c = df.h.values, df.l.values, df.c.values
    a = atr(df, n)
    hl2 = (h + l) / 2
    up, dn = hl2 - mult * a, hl2 + mult * a
    K = len(c)
    fu, fd = np.full(K, np.nan), np.full(K, np.nan)
    d = np.zeros(K, np.int8)
    line = np.full(K, np.nan)
    for i in range(K):
        if np.isnan(a[i]):
            continue
        if i == 0 or np.isnan(fu[i - 1]):
            fu[i], fd[i], d[i] = up[i], dn[i], 1
        else:
            fu[i] = max(up[i], fu[i - 1]) if c[i - 1] > fu[i - 1] else up[i]
            fd[i] = min(dn[i], fd[i - 1]) if c[i - 1] < fd[i - 1] else dn[i]
            if d[i - 1] == -1 and c[i] > fd[i - 1]:
                d[i] = 1
            elif d[i - 1] == 1 and c[i] < fu[i - 1]:
                d[i] = -1
            else:
                d[i] = d[i - 1]
        line[i] = fu[i] if d[i] == 1 else fd[i]
    return line, d


def efficiency_ratio(c, n=10):
    c = _a(c)
    ch = np.abs(c - shift(c, n))
    vol = roll_sum(np.abs(np.diff(c, prepend=np.nan)), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return ch / vol


def cross_up(a, b):
    a = _a(a)
    b = np.broadcast_to(_a(b), a.shape)
    return (a > b) & (shift(a) <= shift(b))


def cross_dn(a, b):
    a = _a(a)
    b = np.broadcast_to(_a(b), a.shape)
    return (a < b) & (shift(a) >= shift(b))


def htf_map(df, values_htf, htf_last_idx):
    """Pomocnik do wyższego interwału: wartości policzone na barach wyższego interwału są dostępne dla baru k
    dopiero, gdy bar wyższego interwału się zamknął (jego ostatni bar 5m <= ostatni bar 5m baru k)."""
    last = df["last"].values
    pos = np.searchsorted(htf_last_idx, last, side="right") - 1
    out = np.full(len(df), np.nan)
    ok = pos >= 0
    out[ok] = np.asarray(values_htf, float)[pos[ok]]
    return out
