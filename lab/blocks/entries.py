"""Klocki wejścia. Każdy zwraca (long, short) albo dict ze zleceniami oczekującymi. Bez zaglądania w przyszłość."""
import numpy as np
from .. import ind as I
from . import block


def _nan_false(x):
    return np.nan_to_num(np.asarray(x, float), nan=0.0).astype(bool)


@block("donchian_breakout", "entry", {"n": [20, 55, 100]},
       "Wybicie kanału Donchiana: zamknięcie powyżej najwyższego szczytu z n poprzednich barów (short: poniżej dołka).",
       tags=("trend", "wybicie"))
def donchian_breakout(df, n=20):
    hh = I.shift(I.roll_max(df.h.values, n), 1)
    ll = I.shift(I.roll_min(df.l.values, n), 1)
    c = df.c.values
    return _nan_false(c > hh), _nan_false(c < ll)


@block("donchian_trend", "entry", {"n": [20, 55, 100, 200]},
       "Trend Donchiana: stan long od wybicia szczytu z n barów do zamknięcia poniżej środka kanału (stop na środku kanału).",
       mode="state", tags=("trend", "wybicie"))
def donchian_trend(df, n=55):
    hh = I.shift(I.roll_max(df.h.values, n), 1)
    ll = I.shift(I.roll_min(df.l.values, n), 1)
    mid = (hh + ll) / 2
    c = df.c.values
    K = len(c)
    L = np.zeros(K, bool); S = np.zeros(K, bool)
    sl = ss = False
    for i in range(K):
        if np.isnan(hh[i]):
            continue
        if sl and c[i] < mid[i]:
            sl = False
        elif not sl and c[i] > hh[i]:
            sl = True
        if ss and c[i] > mid[i]:
            ss = False
        elif not ss and c[i] < ll[i]:
            ss = True
        L[i], S[i] = sl, ss
    return L, S


@block("ma_cross", "entry", {"fast": [10, 20, 50], "slow": [100, 200]},
       "Przecięcie średnich EMA: szybka przecina wolną od dołu (short: od góry).", tags=("trend",))
def ma_cross(df, fast=20, slow=100):
    f, s = I.ema(df.c.values, fast), I.ema(df.c.values, slow)
    return _nan_false(I.cross_up(f, s)), _nan_false(I.cross_dn(f, s))


@block("tsmom", "entry", {"n": [10, 20, 40, 80, 160]},
       "Momentum szeregu czasowego: stan long, gdy cena jest wyżej niż n barów temu (short: niżej).",
       mode="state", tags=("trend", "momentum"))
def tsmom(df, n=20):
    r = I.roc(df.c.values, n)
    return _nan_false(r > 0), _nan_false(r < 0)


@block("rsi_revert", "entry", {"n": [2, 7, 14], "lo": [10, 20, 30]},
       "Powrót RSI: RSI wraca powyżej progu lo z wyprzedania (short: spada poniżej 100-lo z wykupienia).",
       tags=("rewersja",))
def rsi_revert(df, n=14, lo=30):
    r = I.rsi(df.c.values, n)
    return _nan_false(I.cross_up(r, lo)), _nan_false(I.cross_dn(r, 100 - lo))


@block("bb_revert", "entry", {"n": [20, 50], "k": [2.0, 2.5, 3.0]},
       "Rewersja od wstęgi Bollingera: zamknięcie poniżej dolnej wstęgi (short: powyżej górnej).", tags=("rewersja",))
def bb_revert(df, n=20, k=2.0):
    m, up, lo = I.bollinger(df.c.values, n, k)
    c = df.c.values
    return _nan_false(c < lo), _nan_false(c > up)


@block("bb_breakout", "entry", {"n": [20, 50], "k": [1.5, 2.0, 2.5]},
       "Wybicie wstęgi Bollingera z ruchem: zamknięcie powyżej górnej wstęgi (short: poniżej dolnej).", tags=("trend", "wybicie"))
def bb_breakout(df, n=20, k=2.0):
    m, up, lo = I.bollinger(df.c.values, n, k)
    c = df.c.values
    return _nan_false(I.cross_up(c, up)), _nan_false(I.cross_dn(c, lo))


@block("nr_breakout", "entry", {"n": [4, 7, 10]},
       "Wąska świeca NR-n: najwęższy zakres z n barów -> zlecenia stop na jej szczycie i dołku na następny bar.",
       tags=("zmiennosc", "wybicie"))
def nr_breakout(df, n=7):
    rng = (df.h - df.l).values
    nr = rng <= I.roll_min(rng, n)
    nr = _nan_false(nr) & ~np.isnan(I.roll_min(rng, n))
    return dict(pend_long=np.where(nr, df.h.values, np.nan), pend_short=np.where(nr, df.l.values, np.nan),
                pend_kind="stop", pend_valid=1)


@block("inside_bar", "entry", {"m": [1, 2]},
       "Świeca wewnętrzna: zakres w zakresie poprzedniej -> zlecenia stop na szczycie i dołku świecy matki (ważne m barów).",
       tags=("wybicie",))
def inside_bar(df, m=1):
    h, l = df.h.values, df.l.values
    ib = (h <= I.shift(h, 1)) & (l >= I.shift(l, 1))
    ib = _nan_false(ib)
    return dict(pend_long=np.where(ib, I.shift(h, 1), np.nan), pend_short=np.where(ib, I.shift(l, 1), np.nan),
                pend_kind="stop", pend_valid=int(m))


@block("smma_bands", "entry", {"fast": [21, 33, 55], "slow": [144, 233]},
       "Wstęgi HTS: trend gdy wstęga SMMA(fast) z low/high jest cała nad wstęgą SMMA(slow); wejście po cofnięciu do "
       "szybkiej wstęgi i zamknięciu nad nią (short odwrotnie).", tags=("trend", "cofniecie"))
def smma_bands(df, fast=33, slow=144):
    h, l, c = df.h.values, df.l.values, df.c.values
    fh, fl = I.smma(h, fast), I.smma(l, fast)
    sh, sl = I.smma(h, slow), I.smma(l, slow)
    up = fl > sh
    dn = fh < sl
    long_ = up & (l <= fh) & (c > fh)
    short_ = dn & (h >= fl) & (c < fl)
    return _nan_false(long_), _nan_false(short_)


@block("dip_buy", "entry", {"n": [3, 5, 10]},
       "Kupno spadku: zamknięcie najniższe z n barów (short: najwyższe).", tags=("rewersja",))
def dip_buy(df, n=5):
    c = df.c.values
    return _nan_false(c <= I.roll_min(c, n)), _nan_false(c >= I.roll_max(c, n))


@block("ibs_revert", "entry", {"th": [0.1, 0.2, 0.3]},
       "IBS: zamknięcie przy dołku świecy ((c-l)/(h-l) < th) -> long; przy szczycie (> 1-th) -> short.",
       tags=("rewersja",), tfs=("D",))
def ibs_revert(df, th=0.2):
    rng = (df.h - df.l).values
    with np.errstate(divide="ignore", invalid="ignore"):
        ibs = (df.c.values - df.l.values) / rng
    return _nan_false(ibs < th), _nan_false(ibs > 1 - th)


@block("supertrend_flip", "entry", {"n": [10, 14], "mult": [2.0, 3.0, 4.0]},
       "Supertrend: stan long przy kierunku wzrostowym (short: spadkowym).", mode="state", tags=("trend",))
def supertrend_flip(df, n=10, mult=3.0):
    line, d = I.supertrend(df, n, mult)
    return d == 1, d == -1


@block("macd_cross", "entry", {"fast": [8, 12], "slow": [26, 34], "sig": [9]},
       "MACD: linia MACD przecina sygnałową od dołu (short: od góry).", tags=("trend", "momentum"))
def macd_cross(df, fast=12, slow=26, sig=9):
    m, s, _ = I.macd(df.c.values, fast, slow, sig)
    return _nan_false(I.cross_up(m, s)), _nan_false(I.cross_dn(m, s))


@block("keltner_breakout", "entry", {"n": [20, 50], "mult": [1.5, 2.0, 2.5]},
       "Wybicie kanału Keltnera: zamknięcie przecina górną linię (short: dolną).", tags=("trend", "wybicie"))
def keltner_breakout(df, n=20, mult=2.0):
    m, up, lo = I.keltner(df, n, mult)
    c = df.c.values
    return _nan_false(I.cross_up(c, up)), _nan_false(I.cross_dn(c, lo))


@block("hour_entry", "entry", {"hour": [13, 14, 20, 21, 22]},
       "Wejście o stałej godzinie UTC (bar zamykający się o tej godzinie); wyjście zwykle po czasie.",
       tfs=(60,), tags=("kalendarz",), auto=False)
def hour_entry(df, hour=21):
    close_hour = (df.hour.values + 1) % 24
    ev = close_hour == hour
    return ev, ev.copy()


@block("turn_of_month", "entry", {"k": [1, 2, 3, 4]},
       "Przełom miesiąca: wejście k dni handlowych przed końcem miesiąca (wyjście po czasie).",
       tfs=("D",), tags=("kalendarz",), sides=("long",), auto=False)
def turn_of_month(df, k=2):
    ev = df.tdl.values == k
    return ev, np.zeros(len(df), bool)
