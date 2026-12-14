"""Dodatkowe wskaźniki dla klocków z lab/blocks/extra.py (uzupełnienie lab/ind.py).

Wszystkie są przyczynowe: wartość dla baru k zależy tylko od danych do zamknięcia baru k — bez okien centrowanych,
bez przesunięć w przód (shift z k < 0), bez statystyk z całej próby. Okna liczone są sekwencyjnie (pandas rolling,
cumsum, pętle po opóźnieniach), więc wynik na prefiksie danych jest bit w bit taki sam jak na pełnych danych
(sprawdza to tests/test_lookahead.py).
"""
import numpy as np, pandas as pd
from .ind import (_a, _first_valid, shift, sma, ema, roll_max, roll_min, roll_sum, true_range,  # noqa: F401
                  efficiency_ratio)


def b_(x):
    """Tablica bool (NaN = False)."""
    return np.nan_to_num(np.asarray(x, float), nan=0.0).astype(bool)


# ----------------------------------------------------------------------------- narzędzia
def run_length(b):
    """Długość serii kolejnych True kończącej się na barze k (0, gdy b[k] = False)."""
    b = np.asarray(b, bool)
    idx = np.arange(len(b))
    last_false = np.maximum.accumulate(np.where(b, -1, idx)) if len(b) else idx
    return idx - last_false


def ffill(x):
    """Przeniesienie ostatniej znanej wartości do przodu (tylko z przeszłości)."""
    x = _a(x)
    idx = np.where(np.isnan(x), -1, np.arange(len(x)))
    if len(idx):
        np.maximum.accumulate(idx, out=idx)
    out = np.full(len(x), np.nan)
    ok = idx >= 0
    out[ok] = x[idx[ok]]
    return out


def latch(on, off):
    """Stan z histerezą: włącza się na barze z on, wyłącza na barze z off, w pozostałych barach trwa.
    on i off nie powinny wystąpić w tym samym barze (gdy wystąpią, wygrywa on)."""
    on, off = b_(on), b_(off)
    x = np.where(on, 1.0, np.where(off, 0.0, np.nan))
    return ffill(x) == 1.0


def first_in_segment(cond, seg):
    """True tylko w pierwszym barze z cond=True w każdym odcinku seg (seg = niemalejący numer odcinka)."""
    cond = np.asarray(cond, bool)
    if not len(cond):
        return cond.copy()
    cs = pd.Series(cond.astype(np.int64)).groupby(np.asarray(seg)).cumsum().values
    return cond & (cs == 1)


# ----------------------------------------------------------------------------- oscylatory
def typical_price(df):
    return (df.h.values + df.l.values + df.c.values) / 3.0


def mean_dev(x, n):
    """Średnie odchylenie bezwzględne od średniej okna n barów (ta.dev z TradingView)."""
    x = _a(x)
    m = sma(x, n)
    acc = np.zeros(len(x))
    for j in range(n):
        acc += np.abs(shift(x, j) - m)
    return acc / n


def cci(df, n=20):
    """Commodity Channel Index (jak ta.cci): (TP - SMA(TP)) / (0,015 * średnie odchylenie)."""
    tp = typical_price(df)
    with np.errstate(divide="ignore", invalid="ignore"):
        return (tp - sma(tp, n)) / (0.015 * mean_dev(tp, n))


def williams_r(df, n=14):
    """Williams %R w zakresie -100..0 (okno n barów włącznie z bieżącym)."""
    hh, ll = roll_max(df.h.values, n), roll_min(df.l.values, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return -100.0 * (hh - df.c.values) / (hh - ll)


def mfi(df, n=14):
    """Money Flow Index (jak ta.mfi): przepływ dodatni/ujemny = TP x wolumen przy wzroście/spadku TP."""
    tp = typical_price(df)
    d = np.diff(tp, prepend=np.nan)
    flow = tp * np.nan_to_num(_a(df.v.values))
    pos = np.where(d > 0, flow, 0.0)
    neg = np.where(d < 0, flow, 0.0)
    pos[np.isnan(d)] = np.nan
    neg[np.isnan(d)] = np.nan
    ps, ns = roll_sum(pos, n), roll_sum(neg, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100.0 - 100.0 / (1.0 + ps / ns)


def obv(c, v):
    """On-Balance Volume: suma narastająca wolumenu ze znakiem zmiany zamknięcia (od początku danych)."""
    d = np.diff(_a(c), prepend=np.nan)
    return np.cumsum(np.sign(np.nan_to_num(d)) * np.nan_to_num(_a(v)))


def chop(df, n=14):
    """Choppiness Index: 100 * log10(suma TR z n barów / (max high - min low z n barów)) / log10(n)."""
    h, l, c = df.h.values, df.l.values, df.c.values
    s = roll_sum(true_range(h, l, c), n)
    rng = roll_max(h, n) - roll_min(l, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100.0 * np.log10(s / rng) / np.log10(n)


# ----------------------------------------------------------------------------- średnie i trend
def kama(c, n=10, fast=2, slow=30):
    """Adaptacyjna średnia Kaufmana. Start: zamknięcie z baru przed pierwszym ważnym ER (to ziarno nie jest zwracane).
    Rekurencja idzie od początku danych, więc wartość dla baru k zależy tylko od barów <= k."""
    c = _a(c)
    K = len(c)
    out = np.full(K, np.nan)
    er = efficiency_ratio(c, n)
    f = _first_valid(er)
    if f >= K or f < 1:
        return out
    er = np.nan_to_num(er, nan=0.0)          # po starcie: płaska cena (0/0) -> ER = 0 (najwolniejsze wygładzanie)
    fs, sl = 2.0 / (fast + 1), 2.0 / (slow + 1)
    sc = ((er * (fs - sl) + sl) ** 2).tolist()
    cl = c.tolist()
    res = [np.nan] * K
    k = cl[f - 1]
    for i in range(f, K):
        k = k + sc[i] * (cl[i] - k)
        res[i] = k
    return np.asarray(res, float)


def ichimoku(df, tenkan=9, kijun=26, senkou=52):
    """Linie Ichimoku policzone na barze k (bez przesunięcia): tenkan, kijun, senkou A, senkou B.
    Chikou (zamknięcie rysowane wstecz) celowo pominięte — porównywanie go z bieżącą ceną patrzy w przyszłość."""
    h, l = df.h.values, df.l.values
    t = (roll_max(h, tenkan) + roll_min(l, tenkan)) / 2.0
    k = (roll_max(h, kijun) + roll_min(l, kijun)) / 2.0
    a = (t + k) / 2.0
    b = (roll_max(h, senkou) + roll_min(l, senkou)) / 2.0
    return t, k, a, b


def ichimoku_cloud(df, tenkan=9, kijun=26, senkou=52, displacement=None):
    """Chmura obowiązująca dla baru k: senkou A i B policzone `displacement` barów wcześniej (shift w PRZESZŁOŚĆ).
    Zwraca (górna krawędź, dolna krawędź, tenkan, kijun)."""
    d = int(kijun if displacement is None else displacement)
    t, k, a, b = ichimoku(df, tenkan, kijun, senkou)
    a_now, b_now = shift(a, d), shift(b, d)
    return np.fmax(a_now, b_now), np.fmin(a_now, b_now), t, k


def donchian_state(df, n):
    """Stan trendu Donchiana jak w donchian_trend: włączony od zamknięcia nad maksimum z n POPRZEDNICH barów
    do zamknięcia pod środkiem tego kanału."""
    hh = shift(roll_max(df.h.values, n), 1)
    ll = shift(roll_min(df.l.values, n), 1)
    mid = (hh + ll) / 2.0
    c = df.c.values
    return latch(c > hh, c < mid)


# ----------------------------------------------------------------------------- pivoty (fraktale) z potwierdzeniem
def pivot_high(h, left, right):
    """Szczyt fraktalny na barze j: h[j] > max(h[j-left..j-1]) oraz h[j] >= max(h[j+1..j+right]).
    Szczyt jest znany dopiero na zamknięciu baru j+right, więc wynik jest podany na barze POTWIERDZENIA k = j+right:
    (flaga potwierdzenia na barze k, poziom h[j] na barze k albo NaN)."""
    h = _a(h)
    cand = shift(h, right)                         # h[j] widziane na barze k
    lmax = shift(roll_max(h, left), right + 1)     # max(h[j-left..j-1]) widziane na barze k
    rmax = roll_max(h, right)                      # max(h[k-right+1..k]) = max(h[j+1..j+right])
    flag = b_((cand > lmax) & (cand >= rmax))
    return flag, np.where(flag, cand, np.nan)


def pivot_low(l, left, right):
    """Dołek fraktalny (lustrzanie do pivot_high), podany na barze potwierdzenia j+right."""
    l = _a(l)
    cand = shift(l, right)
    lmin = shift(roll_min(l, left), right + 1)
    rmin = roll_min(l, right)
    flag = b_((cand < lmin) & (cand <= rmin))
    return flag, np.where(flag, cand, np.nan)
