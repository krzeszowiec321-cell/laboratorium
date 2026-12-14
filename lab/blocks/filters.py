"""Klocki filtrów: (allow_long, allow_short) — stan rynku, w którym wolno wejść. Bez zaglądania w przyszłość."""
import numpy as np
from .. import ind as I
from . import block


def _b(x):
    return np.nan_to_num(np.asarray(x, float), nan=0.0).astype(bool)


@block("trend_sma", "filter", {"n": [50, 100, 200]},
       "Trend: long tylko nad SMA(n), short tylko pod SMA(n).", tags=("trend",))
def trend_sma(df, n=200):
    m = I.sma(df.c.values, n)
    c = df.c.values
    return _b(c > m), _b(c < m)


@block("sma_slope", "filter", {"n": [50, 100, 200], "k": [10]},
       "Nachylenie: long gdy SMA(n) rośnie względem k barów wstecz, short gdy spada.", tags=("trend",))
def sma_slope(df, n=100, k=10):
    m = I.sma(df.c.values, n)
    return _b(m > I.shift(m, k)), _b(m < I.shift(m, k))


@block("trend_htf", "filter", {"mult": [4, 6], "n": [20, 50]},
       "Trend z wyższego interwału: bar wyższy = mult barów strategii; long gdy zamknięcie wyższego baru > jego SMA(n).",
       tfs=(60, 240), tags=("trend",))
def trend_htf(df, mult=4, n=20):
    ts = df.ts.values.astype(np.int64)
    step = int(np.median(np.diff(ts[:1000]))) if len(ts) > 1 else 3600000
    bucket = ts // (step * mult)
    # bar wyższego interwału jest zamknięty na barze k, jeśli kolejny bar strategii (wg zegara) należy już do nowego kubełka
    closed = ((ts + step) // (step * mult)) != bucket
    last_rows = np.flatnonzero(closed)
    hc = df.c.values[last_rows]
    hm = I.sma(hc, n)
    pos = np.searchsorted(last_rows, np.arange(len(df)), side="right") - 1
    vc, vm = np.full(len(df), np.nan), np.full(len(df), np.nan)
    ok = pos >= 0
    vc[ok], vm[ok] = hc[pos[ok]], hm[pos[ok]]
    return _b(vc > vm), _b(vc < vm)


@block("vol_regime", "filter", {"band": ["niska", "srednia", "wysoka"], "n": [250]},
       "Reżim zmienności: ranga ATR%/cena w oknie n barów — niska (<0,33), średnia (0,33-0,67) albo wysoka (>0,67).",
       tags=("zmiennosc",))
def vol_regime(df, band="wysoka", n=250):
    a = I.atr(df, 14) / df.c.values
    r = I.pct_rank(a, n)
    lo, hi = {"niska": (0.0, 0.33), "srednia": (0.33, 0.67), "wysoka": (0.67, 1.01)}[band]
    ok = _b((r >= lo) & (r < hi))
    return ok, ok.copy()


@block("adx_trend", "filter", {"th": [20, 25, 30]},
       "Siła trendu: ADX(14) co najmniej th.", tags=("trend",))
def adx_trend(df, th=25):
    a, _, _ = I.adx(df, 14)
    ok = _b(a >= th)
    return ok, ok.copy()


@block("adx_range", "filter", {"th": [15, 20, 25]},
       "Rynek bez trendu: ADX(14) poniżej th (pod rewersję).", tags=("rewersja",))
def adx_range(df, th=20):
    a, _, _ = I.adx(df, 14)
    ok = _b(a < th)
    return ok, ok.copy()


@block("near_high", "filter", {"n": [100, 250], "pct": [0.05, 0.10, 0.20]},
       "Blisko szczytu: long gdy zamknięcie w odległości pct od najwyższego szczytu z n barów (short: blisko dołka).",
       tags=("trend",))
def near_high(df, n=250, pct=0.1):
    c = df.c.values
    hh, ll = I.roll_max(df.h.values, n), I.roll_min(df.l.values, n)
    return _b(c >= (1 - pct) * hh), _b(c <= (1 + pct) * ll)


@block("er_trend", "filter", {"n": [10, 20], "th": [0.3, 0.5]},
       "Wydajność ruchu Kaufmana: ER(n) co najmniej th (rynek idzie, a nie szarpie).", tags=("trend",))
def er_trend(df, n=10, th=0.3):
    ok = _b(I.efficiency_ratio(df.c.values, n) >= th)
    return ok, ok.copy()


@block("rsi_zone", "filter", {"n": [14], "mid": [50]},
       "Strefa RSI: long gdy RSI(n) > mid, short gdy < mid.", tags=("momentum",))
def rsi_zone(df, n=14, mid=50):
    r = I.rsi(df.c.values, n)
    return _b(r > mid), _b(r < mid)


@block("weekday_skip", "filter", {"day": [0, 1, 2, 3, 4, 5, 6]},
       "Pomija wejścia w wybrany dzień tygodnia (0 = poniedziałek). Kalendarz — wymaga ostrożności.",
       tags=("kalendarz",), auto=False)
def weekday_skip(df, day=0):
    ok = df.dow.values != day
    return ok, ok.copy()
