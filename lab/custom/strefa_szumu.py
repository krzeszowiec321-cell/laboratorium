"""Strefa szumu: gramy dopiero, gdy indeks odejdzie od otwarcia dalej niż zwykle o tej samej porze dnia.

Dla każdej półgodziny sesji w Nowym Jorku liczymy średnie |zmiana od otwarcia| z 14 poprzednich sesji. Górna granica to
max(otwarcie, poprzednie zamknięcie) x (1 + vm x średnia), dolna to min(otwarcie, poprzednie zamknięcie) x (1 - vm x średnia).
Pierwsze zamknięcie baru poza strefą otwiera pozycję w stronę wyjścia. Wersja niskoobrotowa: najwyżej jedno wejście
dziennie, a pozycja kończy się najpóźniej o 16:00 NY.
Źródła: Zarattini, Aziz, Barbon, "Beat the Market: An Effective Intraday Momentum Strategy for S&P500 ETF (SPY)" (2024);
raport 26.11, nr 10.

Parametry:
- vm: szerokość strefy jako wielokrotność zwykłego ruchu;
- powrot: 1 = wyjście także po zamknięciu baru z powrotem w strefie, 0 = trzymanie do końca sesji;
- do: ostatnia minuta NY, w której wolno otworzyć pozycję (720 = 12:00, 900 = 15:00);
- sl_atr: stop w ATR(14) barów 30 min;
- pora: 1 = zwykły ruch o tej samej porze dnia; 0 = jedna szerokość na cały dzień (tylko test kontrolny).

TYLKO CZAS ZIMOWY W NOWYM JORKU, jak w ostatnie_pol_godziny (latem godziny w danych są przesunięte). Wzorzec musi pochodzić
z ostatnich 35 dni, więc pierwsze 14 sesji każdej zimy służy tylko do jego zbudowania."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min
from .ostatnie_pol_godziny import CLOSE_MIN, OPEN_MIN, ny_clock

TFS = (30,)
SPACE = {"vm": [1.0, 1.5, 2.0], "powrot": [0, 1], "do": [720, 900], "sl_atr": [2.0, 4.0]}
NSESS, MAX_AGE, MAX_GAP = 14, 35, 5


def bands(df, vm=1.0, pora=1, zegar=ny_clock):
    """(góra, dół, dzień, minuta zamknięcia baru, czy bar sesji). Poza sesją i bez pełnego wzorca: NaN."""
    n, tf = len(df), _tf_min(df)
    up, dn = np.full(n, np.nan), np.full(n, np.nan)
    day, m, ok = zegar(df)
    end = m + tf
    ses = np.asarray(ok & (m >= OPEN_MIN) & (end <= CLOSE_MIN))
    idx = np.flatnonzero(ses)
    if len(idx) == 0:
        return up, dn, day, end, ses
    o, c = df.o.values.astype(float), df.c.values.astype(float)
    ud, di = np.unique(day[idx], return_inverse=True)
    D, slots = len(ud), (CLOSE_MIN - OPEN_MIN) // tf
    sl = (m[idx] - OPEN_MIN) // tf
    op, cl = np.full(D, np.nan), np.full(D, np.nan)
    op[di[sl == 0]] = o[idx[sl == 0]]                          # bez baru 9:30 sesja odpada
    cl[di[sl == slots - 1]] = c[idx[sl == slots - 1]]
    mv = np.full((D, slots), np.nan)
    mv[di, sl] = np.abs(c[idx] / op[di] - 1)
    # tylko wcześniejsze sesje: średnia z okna przesunięta o jeden dzień
    sig = pd.DataFrame(mv).rolling(NSESS, min_periods=NSESS - 2).mean().shift(1).values
    if int(pora) == 0:
        sig = np.repeat(sig.mean(axis=1, keepdims=True), slots, axis=1)
    dd = ud.astype("datetime64[D]").astype(np.int64)
    age, gap, pc = np.full(D, 10**6), np.full(D, 10**6), np.full(D, np.nan)
    age[NSESS:] = dd[NSESS:] - dd[:-NSESS]
    gap[1:], pc[1:] = dd[1:] - dd[:-1], cl[:-1]
    bad = (age > MAX_AGE) | (gap > MAX_GAP)
    hi, lo = np.maximum(op, pc), np.minimum(op, pc)            # NaN, gdy brakuje otwarcia albo poprzedniego zamknięcia
    hi[bad] = lo[bad] = np.nan
    s = sig[di, sl] * float(vm)
    up[idx], dn[idx] = hi[di] * (1 + s), lo[di] * (1 - s)
    return up, dn, day, end, ses


def strategy(df, vm=1.0, powrot=1, do=900, sl_atr=4.0, pora=1, zegar=ny_clock):
    n, tf = len(df), _tf_min(df)
    ls, ss = np.zeros(n, bool), np.zeros(n, bool)
    if n == 0 or tf > 30:
        return dict(long_sig=ls, short_sig=ss, sl=np.full(n, np.nan), max_hold_bars=13)
    up, dn, day, end, ses = bands(df, vm, pora, zegar)
    c = df.c.values.astype(float)
    with np.errstate(invalid="ignore"):
        above, below = c > up, c < dn
    out = np.flatnonzero(above | below)
    if len(out):
        _, first = np.unique(day[out], return_index=True)      # pierwsze wyjście ze strefy danego dnia
        i = out[first]
        i = i[end[i] <= int(do)]
        ls[i], ss[i] = above[i], below[i]
    over = ~ses | (end >= CLOSE_MIN)                           # koniec sesji; poza sesją nigdy nie trzymamy
    xl, xs = over.copy(), over.copy()
    if int(powrot) == 1:
        xl |= ses & ~above
        xs |= ses & ~below
    return dict(long_sig=ls, short_sig=ss, exit_long=xl, exit_short=xs, sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=13)
