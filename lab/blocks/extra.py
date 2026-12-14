"""Klocki dodatkowe (wejścia, filtry, wyjścia). Zasada jak wszędzie: wartość dla baru k korzysta tylko z danych do
zamknięcia baru k (sprawdza to tests/test_lookahead.py). Wskaźniki pomocnicze są w lab/ind2.py."""
import os
import numpy as np
from .. import config as C, ind as I, ind2 as I2
from . import block

_b = I2.b_


def _cross_up(a, b):
    return _b(I.cross_up(a, b))


def _cross_dn(a, b):
    return _b(I.cross_dn(a, b))


# ============================================================================= WEJŚCIA
@block("rsi2_connors", "entry", {"th": [5, 10, 15]},
       "RSI(2) Connorsa: long w pierwszym barze, w którym RSI(2) spada poniżej progu th (short: gdy pierwszy raz "
       "rośnie powyżej 100-th).", tags=("rewersja",))
def rsi2_connors(df, th=10):
    r = I.rsi(df.c.values, 2)
    return _cross_dn(r, th), _cross_up(r, 100 - th)


@block("zscore_revert", "entry", {"n": [20, 50], "z": [1.5, 2.0, 2.5]},
       "Odchylenie od średniej: long, gdy z-score zamknięcia względem SMA(n) (odległość w odchyleniach "
       "standardowych z n barów) pierwszy raz spada poniżej -z (short: rośnie powyżej +z).", tags=("rewersja",))
def zscore_revert(df, n=20, z=2.0):
    zz = I.zscore(df.c.values, n)
    return _cross_dn(zz, -z), _cross_up(zz, z)


@block("stoch_cross", "entry", {"k": [14], "lo": [20, 30]},
       "Stochastyk: linia %K(k) przecina %D od dołu, gdy obie są poniżej progu lo (short: od góry, gdy obie są "
       "powyżej 100-lo).", tags=("rewersja", "momentum"))
def stoch_cross(df, k=14, lo=20):
    kk, dd = I.stoch(df, k, 3, 3)
    long_ = _cross_up(kk, dd) & _b((kk < lo) & (dd < lo))
    short_ = _cross_dn(kk, dd) & _b((kk > 100 - lo) & (dd > 100 - lo))
    return long_, short_


@block("cci_revert", "entry", {"n": [14, 20], "th": [100, 150]},
       "Powrót CCI: CCI(n) wraca powyżej -th ze strefy wyprzedania (short: wraca poniżej +th ze strefy wykupienia).",
       tags=("rewersja",))
def cci_revert(df, n=20, th=100):
    x = I2.cci(df, n)
    return _cross_up(x, -th), _cross_dn(x, th)


@block("williams_r", "entry", {"n": [10, 14], "th": [10, 20]},
       "Williams %R: wskaźnik wraca powyżej -100+th ze strefy wyprzedania (short: spada poniżej -th ze strefy "
       "wykupienia).", tags=("rewersja",))
def williams_r(df, n=14, th=20):
    w = I2.williams_r(df, n)
    return _cross_up(w, -100 + th), _cross_dn(w, -th)


@block("di_cross", "entry", {"n": [14, 20]},
       "Linie kierunkowe DMI: stan long, gdy +DI(n) jest nad -DI(n) — wejście przy przecięciu od dołu, wyjście przy "
       "przecięciu odwrotnym (short odwrotnie).", mode="state", tags=("trend",))
def di_cross(df, n=14):
    _, pdi, mdi = I.adx(df, n)
    return _b(pdi > mdi), _b(pdi < mdi)


@block("ichimoku_cloud", "entry", {"tenkan": [9], "kijun": [26], "senkou": [52]},
       "Ichimoku: stan long, gdy zamknięcie jest nad chmurą obowiązującą dla bieżącego baru (senkou policzone kijun "
       "barów wcześniej) i tenkan jest nad kijun (short: pod chmurą i tenkan pod kijun).",
       mode="state", tags=("trend",))
def ichimoku_cloud(df, tenkan=9, kijun=26, senkou=52):
    top, bot, t, k = I2.ichimoku_cloud(df, tenkan, kijun, senkou, displacement=kijun)
    c = df.c.values
    return _b((c > top) & (t > k)), _b((c < bot) & (t < k))


@block("kama_cross", "entry", {"n": [10, 20]},
       "Średnia adaptacyjna Kaufmana: zamknięcie przecina KAMA(n, 2, 30) od dołu (short: od góry).", tags=("trend",))
def kama_cross(df, n=10, fast=2, slow=30):
    k = I2.kama(df.c.values, n, fast, slow)
    c = df.c.values
    return _cross_up(c, k), _cross_dn(c, k)


@block("hma_turn", "entry", {"n": [20, 50, 100]},
       "Zwrot średniej Hulla: HMA(n) zaczyna rosnąć po spadku lub płaskim barze (short: zaczyna spadać po wzroście).",
       tags=("trend", "momentum"))
def hma_turn(df, n=50):
    h = I.hma(df.c.values, n)
    h1, h2 = I.shift(h, 1), I.shift(h, 2)
    return _b((h > h1) & (h1 <= h2)), _b((h < h1) & (h1 >= h2))


@block("squeeze_release", "entry", {"mult": [1.5, 2.0], "m": [3, 6]},
       "Ściśnięcie TTM: po co najmniej m barach, w których wstęgi Bollingera(20, 2) mieszczą się w kanale "
       "Keltnera(20, mult), pierwszy bar poza ściśnięciem daje long, gdy zamknięcie jest nad średnią z 20 barów "
       "(short: pod nią).", tags=("zmiennosc", "wybicie"))
def squeeze_release(df, mult=1.5, m=3):
    c = df.c.values
    mid, bu, bl = I.bollinger(c, 20, 2.0)
    _, ku, kl = I.keltner(df, 20, mult)
    sq = _b((bu < ku) & (bl > kl))
    prev_run = I.shift(I2.run_length(sq), 1)
    rel = ~sq & _b(prev_run >= m)
    return rel & _b(c > mid), rel & _b(c < mid)


@block("vol_breakout", "entry", {"k": [0.3, 0.5, 0.8]},
       "Wybicie zmienności (Larry Williams): zlecenia stop ważne przez następny bar w odległości k x zakres bieżącej "
       "świecy od zamknięcia — powyżej dla long, poniżej dla short.", tags=("zmiennosc", "wybicie"))
def vol_breakout(df, k=0.5):
    c = df.c.values
    rng = df.h.values - df.l.values
    ok = rng > 0
    return dict(pend_long=np.where(ok, c + k * rng, np.nan), pend_short=np.where(ok, c - k * rng, np.nan),
                pend_kind="stop", pend_valid=1)


@block("engulfing", "entry", {"r": [1.0, 1.5, 2.0]},
       "Objęcie: po świecy spadkowej świeca wzrostowa zamyka się nad otwarciem poprzedniej, a jej korpus jest co "
       "najmniej r razy większy (long; short: objęcie bessy po świecy wzrostowej).", tags=("formacja", "rewersja"))
def engulfing(df, r=1.0):
    o, c = df.o.values, df.c.values
    o1, c1 = I.shift(o, 1), I.shift(c, 1)
    # na rynkach 24/7 otwarcie ~ poprzednie zamknięcie (różnica to szum ticków), stąd tolerancja 0,1 ATR na otwarciu
    tol = 0.1 * I.atr(df, 14)
    bull = (c1 < o1) & (c > o) & (c > o1) & (o <= c1 + tol) & ((c - o) >= r * (o1 - c1))
    bear = (c1 > o1) & (c < o) & (c < o1) & (o >= c1 - tol) & ((o - c) >= r * (c1 - o1))
    return _b(bull), _b(bear)


@block("pivot_breakout", "entry", {"r": [2, 3, 5]},
       "Wybicie potwierdzonego szczytu: pierwsze zamknięcie nad ostatnim szczytem fraktalnym (r barów z każdej "
       "strony, znanym dopiero r barów po szczycie) daje long (short: pod ostatnim potwierdzonym dołkiem).",
       tags=("wybicie", "formacja"))
def pivot_breakout(df, r=3):
    c = df.c.values
    ph, ph_lvl = I2.pivot_high(df.h.values, r, r)
    pl, pl_lvl = I2.pivot_low(df.l.values, r, r)
    up_lvl, dn_lvl = I2.ffill(ph_lvl), I2.ffill(pl_lvl)
    # każdy potwierdzony pivot otwiera nowy odcinek; sygnał tylko przy pierwszym przebiciu w odcinku
    long_ = I2.first_in_segment(_b(c > up_lvl), np.cumsum(ph))
    short_ = I2.first_in_segment(_b(c < dn_lvl), np.cumsum(pl))
    return long_, short_


DON_ENS = (20, 40, 80, 160, 320)


@block("donchian_ens", "entry", {"m": [2, 3, 4]},
       "Zespół trendów Donchiana: stan long, gdy co najmniej m z 5 kanałów (20, 40, 80, 160, 320 barów) jest w trendzie "
       "wzrostowym (włączony po wybiciu szczytu kanału, wyłączony po zamknięciu pod jego środkiem).",
       mode="state", sides=("long",), tags=("trend", "wybicie"))
def donchian_ens(df, m=3):
    cnt = np.zeros(len(df), int)
    for n in DON_ENS:
        cnt += I2.donchian_state(df, n)
    return cnt >= m, np.zeros(len(df), bool)


@block("obv_cross", "entry", {"n": [20, 50]},
       "On-Balance Volume: OBV przecina swoją średnią EMA(n) od dołu (short: od góry).", tags=("wolumen", "momentum"),
       groups=("crypto",))
def obv_cross(df, n=20):
    x = I2.obv(df.c.values, df.v.values)
    e = I.ema(x, n)
    return _cross_up(x, e), _cross_dn(x, e)


@block("mfi_revert", "entry", {"n": [14], "lo": [20, 30]},
       "Money Flow Index: MFI(n) wraca powyżej progu lo ze strefy wyprzedania (short: spada poniżej 100-lo ze strefy "
       "wykupienia).", tags=("wolumen", "rewersja"), groups=("crypto",))
def mfi_revert(df, n=14, lo=20):
    x = I2.mfi(df, n)
    return _cross_up(x, lo), _cross_dn(x, 100 - lo)


@block("close_streak", "entry", {"k": [3, 4, 5]},
       "Seria zamknięć: long w barze, w którym k-te z rzędu zamknięcie jest niższe od poprzedniego (short: k-te z rzędu "
       "wyższe).", tags=("rewersja",))
def close_streak(df, k=3):
    d = np.diff(df.c.values, prepend=np.nan)
    return I2.run_length(d < 0) == k, I2.run_length(d > 0) == k


@block("atr_breakout", "entry", {"n": [20, 50], "k": [1.0, 2.0]},
       "Wybicie ATR: zamknięcie przecina od dołu poziom SMA(n) + k x ATR(n) (short: od góry poziom SMA(n) - k x ATR(n)).",
       tags=("trend", "wybicie", "zmiennosc"))
def atr_breakout(df, n=20, k=1.0):
    c = df.c.values
    m, a = I.sma(c, n), I.atr(df, n)
    return _cross_up(c, m + k * a), _cross_dn(c, m - k * a)


@block("chop_trend_start", "entry", {"n": [14], "th": [38.2, 45]},
       "Początek trendu: Choppiness Index(n) spada poniżej progu th, a kierunek wyznacza zamknięcie względem EMA(n) "
       "(nad nią long, pod nią short).", tags=("trend", "zmiennosc"))
def chop_trend_start(df, n=14, th=38.2):
    c = df.c.values
    start = _cross_dn(I2.chop(df, n), th)
    e = I.ema(c, n)
    return start & _b(c > e), start & _b(c < e)


@block("ema_pullback", "entry", {"fast": [20, 50], "slow": [100, 200]},
       "Cofnięcie do EMA w trendzie: gdy EMA(fast) jest nad EMA(slow), a dołek świecy dotyka EMA(fast) i zamknięcie jest "
       "nad nią — long (short odwrotnie: szczyt dotyka EMA(fast) w trendzie spadkowym, zamknięcie pod nią).",
       tags=("trend", "cofniecie"))
def ema_pullback(df, fast=20, slow=100):
    c, h, l = df.c.values, df.h.values, df.l.values
    ef, es = I.ema(c, fast), I.ema(c, slow)
    return _b((ef > es) & (l <= ef) & (c > ef)), _b((ef < es) & (h >= ef) & (c < ef))


# ============================================================================= FILTRY
_FUND = {}


def _funding_path(sym):
    return os.path.join(C.DATA, f"{sym}_funding.npy")


def load_funding(sym):
    """Printy fundingu Binance USD-M: (ts ms, stawka), posortowane, bez duplikatów. Pamięć podręczna wg ścieżki i mtime."""
    p = _funding_path(sym)
    if not os.path.exists(p):
        raise FileNotFoundError(f"Brak danych o fundingu dla {sym}: nie ma pliku {p} "
                                f"(pobierz go: python -m lab.data update --markets {sym}).")
    key = (p, os.path.getmtime(p))
    if key not in _FUND:
        a = np.asarray(np.load(p), float).reshape(-1, 2)
        a = a[np.isfinite(a).all(axis=1)]
        a = a[np.argsort(a[:, 0], kind="stable")]
        a = a[np.r_[a[1:, 0] != a[:-1, 0], True]] if len(a) else a
        _FUND.clear()
        _FUND[key] = (a[:, 0].astype(np.int64), a[:, 1].copy())
    return _FUND[key]


def bar_ms(df):
    """Długość baru strategii w ms: z df.attrs["tf"] (ustawia engine.bars), a bez tego z mediany różnic df.ts."""
    tf = df.attrs.get("tf")
    if tf is not None:
        k = C.tf_key(tf)
        return C.DAY if k == "D" else int(k) * 60000
    ts = df.ts.values.astype(np.int64)
    return int(np.median(np.diff(ts[:1000]))) if len(ts) > 1 else 3600000


FUNDING_MAX_AGE = C.DAY   # ostatni print starszy niż doba = brak aktualnych danych -> filtr nie pozwala wejść


@block("funding_filter", "filter", {"m": [3, 9], "th_long": [0.0001, 0.0003]},
       "Finansowanie kontraktów wieczystych: long tylko, gdy średnia z ostatnich m stawek fundingu znanych na zamknięciu "
       "baru jest nie wyższa niż th_long (longi nie są przegrzane), short tylko, gdy jest nie niższa niż -th_long.",
       needs=("funding",), groups=("crypto",), tags=("rewersja",))
def funding_filter(df, m=3, th_long=0.0001):
    fts, rate = load_funding(df.attrs.get("sym", "BTCUSDT"))
    val = np.full(len(df), np.nan)                       # brak printów / za stare printy -> NaN -> brak zgody
    if len(fts):
        close = df.ts.values.astype(np.int64) + bar_ms(df)
        fm = I.sma(rate, m)                                  # średnia z m kolejnych printów (po printach, nie barach)
        idx = np.searchsorted(fts, close, side="right") - 1  # ostatni print z ts <= zamknięcie baru
        ok = idx >= 0
        ok[ok] = (close[ok] - fts[idx[ok]]) <= FUNDING_MAX_AGE
        val[ok] = fm[idx[ok]]
    return _b(val <= th_long), _b(val >= -th_long)


@block("range_compression", "filter", {"pct": [0.6, 0.8]},
       "Ściśnięcie zakresu: wejście tylko, gdy ATR(5) / ATR(50) jest poniżej pct (zmienność wyraźnie niższa niż zwykle).",
       tags=("zmiennosc",))
def range_compression(df, pct=0.8):
    with np.errstate(divide="ignore", invalid="ignore"):
        x = I.atr(df, 5) / I.atr(df, 50)
    ok = _b(x < pct)
    return ok, ok.copy()


@block("ema_stack", "filter", {"f": [20], "m": [50], "s": [200]},
       "Ułożenie średnich: long tylko, gdy EMA(f) > EMA(m) > EMA(s), short tylko przy odwrotnym ułożeniu.",
       tags=("trend",))
def ema_stack(df, f=20, m=50, s=200):
    c = df.c.values
    ef, em, es = I.ema(c, f), I.ema(c, m), I.ema(c, s)
    return _b((ef > em) & (em > es)), _b((ef < em) & (em < es))


@block("bear_filter", "filter", {"n": [150, 200], "k": [20]},
       "Filtr bessy: long tylko, gdy zamknięcie jest nad SMA(n), a SMA(n) jest wyżej niż k barów temu (short tylko, gdy "
       "zamknięcie jest pod SMA(n), a SMA(n) niżej niż k barów temu).", tags=("trend",))
def bear_filter(df, n=200, k=20):
    c = df.c.values
    m = I.sma(c, n)
    m0 = I.shift(m, k)
    return _b((c > m) & (m > m0)), _b((c < m) & (m < m0))


@block("session_hours", "filter", {"start": [0, 7, 13], "end": [8, 16, 22]},
       "Godziny handlu: wejścia tylko, gdy godzina zamknięcia baru (UTC) jest w przedziale od start do end (bez end); "
       "przy start >= end filtr blokuje wszystko.", tfs=(60,), tags=("kalendarz",), auto=False)
def session_hours(df, start=7, end=16):
    if start >= end:
        z = np.zeros(len(df), bool)
        return z, z.copy()
    ch = (df.hour.values + 1) % 24          # bar 60m otwarty o godzinie h zamyka się o h+1
    ok = (ch >= start) & (ch < end)
    return ok, ok.copy()


@block("dd_from_high", "filter", {"n": [50, 100], "x": [0.1, 0.2, 0.3]},
       "Obsunięcie od szczytu: long tylko, gdy zamknięcie jest najwyżej o ułamek x poniżej najwyższego zamknięcia z n "
       "barów (short: najwyżej o x powyżej najniższego zamknięcia).", tags=("trend",))
def dd_from_high(df, n=100, x=0.2):
    c = df.c.values
    return _b(c >= (1 - x) * I.roll_max(c, n)), _b(c <= (1 + x) * I.roll_min(c, n))


# ============================================================================= WYJŚCIA
@block("revert_exit", "exit", {"n": [3, 5, 10]},
       "Wyjście na sile (Connors): long zamykany, gdy zamknięcie jest nad SMA(n), short — gdy jest pod SMA(n).",
       tags=("rewersja",))
def revert_exit(df, n=5):
    c = df.c.values
    m = I.sma(c, n)
    return _b(c > m), _b(c < m)


@block("stoch_exit", "exit", {"th": [70, 80]},
       "Wyjście stochastykiem: long zamykany, gdy %K(14) jest powyżej th, short — gdy %K(14) jest poniżej 100-th.",
       tags=("rewersja",))
def stoch_exit(df, th=80):
    kk, _ = I.stoch(df, 14, 3, 3)
    return _b(kk > th), _b(kk < 100 - th)


@block("atr_stall_exit", "exit", {"k": [3, 5]},
       "Wyjście przy utknięciu ruchu: long zamykany, gdy zamknięcie jest niżej niż k barów temu (short: wyżej).",
       tags=("momentum",))
def atr_stall_exit(df, k=3):
    c = df.c.values
    ck = I.shift(c, k)
    return _b(c < ck), _b(c > ck)
