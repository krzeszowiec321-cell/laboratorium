"""USD/JPY w dni gotobi przez cały rok albo tylko w czasie letnim USA (zakup dolarów pod fixing w Tokio o 9:55).

Moduł gotobi gra tylko zimą, bo historia z HistData miała latem przesunięte godziny. Po naprawie danych z 2026-12-19 lato
można sprawdzić po raz pierwszy. Reguła wejścia i wyjścia jest ta sama: long od `start` (minuty czasu Tokio) do 9:55,
wtorek-piątek, stop sl_atr x ATR(14). Źródło mechanizmu: arXiv 2301.13204.

- pora: 1 = tylko czas letni w Nowym Jorku (okres niewidziany przez gotobi), 2 = cały rok;
- gotobi: 1 = dni rozliczeń, 0 = pozostałe dni robocze (próba kontrolna).
Japonia nie ma czasu letniego. Dni wolne banków w Japonii: reguły i jednorazowe zmiany ogłoszone z dużym wyprzedzeniem."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min

TFS = (30,)
SPACE = {"start": [180, 300, 420, 480], "sl_atr": [2.0, 4.0, 6.0], "pora": [1], "gotobi": [1]}
FIX = 9 * 60 + 55


def _nth_mon(y, m, k):
    d = pd.Timestamp(y, m, 1)
    return d + pd.Timedelta(days=(-d.dayofweek) % 7 + 7 * (k - 1))


def jp_off(y):
    """Dni wolne banków w Japonii w roku y (lata 2009-2030), razem z dniami zastępczymi."""
    T = pd.Timestamp
    f = {T(y, 1, 1), T(y, 2, 11), T(y, 4, 29), T(y, 5, 3), T(y, 5, 4), T(y, 5, 5), T(y, 11, 3), T(y, 11, 23),
         _nth_mon(y, 1, 2), _nth_mon(y, 9, 3)}
    # równonoce: wzór przybliżony, poprawny dla lat 1980-2099
    f.add(T(y, 3, int(20.8431 + 0.242194 * (y - 1980)) - (y - 1980) // 4))
    f.add(T(y, 9, int(23.2488 + 0.242194 * (y - 1980)) - (y - 1980) // 4))
    if y <= 2018:
        f.add(T(y, 12, 23))
    if y >= 2020:
        f.add(T(y, 2, 23))
    if y == 2019:                                              # zmiana cesarza
        f |= {T(2019, 4, 30), T(2019, 5, 1), T(2019, 5, 2), T(2019, 10, 22)}
    if y == 2020:                                              # igrzyska
        f |= {T(2020, 7, 23), T(2020, 7, 24), T(2020, 8, 10)}
    elif y == 2021:
        f |= {T(2021, 7, 22), T(2021, 7, 23), T(2021, 8, 8)}
    else:
        f |= {_nth_mon(y, 7, 3), _nth_mon(y, 10, 2)} | ({T(y, 8, 11)} if y >= 2016 else set())
    out, day = set(f), pd.Timedelta(days=1)
    for d in sorted(f):                                        # święto w niedzielę: wolny następny dzień niebędący świętem
        if d.dayofweek == 6:
            while d in out:
                d += day
            out.add(d)
    for d in f:                                                # dzień roboczy między dwoma świętami też jest wolny
        if d + 2 * day in f and d + day not in out and (d + day).dayofweek < 5:
            out.add(d + day)
    return out | {T(y, 1, 2), T(y, 1, 3), T(y, 12, 31)}


def calendar(y0, y1):
    """(dni wolne, dni gotobi po przesunięciu na poprzedni dzień roboczy) dla lat y0..y1."""
    off = set().union(*(jp_off(y) for y in range(y0 - 1, y1 + 2)))
    days, g = pd.date_range(f"{y0}-01-01", f"{y1 + 1}-01-31"), set()
    for d in days[days.day % 5 == 0]:
        while d.dayofweek >= 5 or d in off:
            d -= pd.Timedelta(days=1)
        g.add(d)
    return off, g


def strategy(df, start=180, sl_atr=4.0, pora=1, gotobi=1):
    n, tf = len(df), _tf_min(df)
    z = np.zeros(n, bool)
    if n == 0 or tf > 30:
        return dict(long_sig=z, short_sig=z.copy(), sl=np.full(n, np.nan), max_hold_bars=1)
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True))
    summer = np.asarray((t.tz_localize(None) - t.tz_convert("America/New_York").tz_localize(None)) == pd.Timedelta(hours=4))
    end = t.tz_convert("Asia/Tokyo").tz_localize(None) + pd.Timedelta(minutes=tf)        # zamknięcie baru w Tokio
    m, day = np.asarray(end.hour * 60 + end.minute), end.normalize()
    off, g = calendar(int(day[0].year), int(day[-1].year))
    ok = np.asarray((day.dayofweek >= 1) & (day.dayofweek <= 4)) & ~np.asarray(day.isin(list(off)))
    ok &= np.asarray(day.isin(list(g))) == bool(gotobi)
    if int(pora) == 1:
        ok &= summer
    return dict(long_sig=ok & (m == int(start)), short_sig=z, sl=float(sl_atr) * I.atr(df, 14),
                max_hold_bars=(FIX - int(start)) / tf + 1e-6)
