"""USD/JPY w dni gotobi: zakup dolarów przez japońskich importerów pod fixing w Tokio o 9:55.

Japońskie firmy rozliczają rachunki w dni podzielne przez 5 (5., 10., 15., 20., 25., 30.). Gdy taki dzień jest wolny,
rozliczenie przechodzi na poprzedni dzień roboczy. Banki zbierają na ten cel dolary przed fixingiem o 9:55 czasu Tokio.
Źródło: "Forex Trading Strategy That Might Be Executed Due to the Popularity of Gotobi Anomaly" (arXiv 2301.13204).

- faza 0: long od godziny `start` (minuty czasu Tokio) do 9:55; faza 1: short od 10:00 do 12:00 (presja minęła);
- ruch: 1 = faza 1 tylko wtedy, gdy kurs wzrósł od 3:00 do 9:00 (jak w publikacji), 0 = bez warunku;
- gotobi: 1 = dni gotobi, 0 = pozostałe dni (tylko próba kontrolna);
- sl_atr: stop w ATR(14).
Tylko wtorek-piątek (w poniedziałek o 3:00 w Tokio rynek jeszcze nie działa). Japonia nie ma czasu letniego.

TYLKO CZAS ZIMOWY W NOWYM JORKU: historia z HistData ma latem przesunięcie o +1 h (digest 2026-12-16). Święta japońskie
liczymy z reguł znanych z góry, tylko dla listopada-marca."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min

TFS = (30,)
SPACE = {"start": [180, 300, 420, 480], "sl_atr": [2.0, 4.0, 6.0], "faza": [0], "ruch": [0], "gotobi": [1]}
FIX, AFTER, END = 9 * 60 + 55, 10 * 60, 12 * 60


def jp_off(y):
    """Dni wolne banków w Japonii w roku y, od listopada do połowy marca (z poniedziałkiem zastępczym za niedzielę)."""
    f = [(1, 1), (2, 11), (11, 3), (11, 23)] + ([(12, 23)] if y <= 2018 else []) + ([(2, 23)] if y >= 2020 else [])
    d = {pd.Timestamp(y, a, b) for a, b in f}
    d |= {x + pd.Timedelta(days=1) for x in d if x.dayofweek == 6}
    d.add(pd.date_range(f"{y}-01-01", periods=31).to_series().loc[lambda s: s.dt.dayofweek == 0].iloc[1])   # 2. poniedziałek
    return d | {pd.Timestamp(y, 1, 2), pd.Timestamp(y, 1, 3), pd.Timestamp(y, 12, 31)}


def calendar(y0, y1):
    """(dni wolne, dni gotobi po przesunięciu na poprzedni dzień roboczy) dla lat y0..y1."""
    off = set().union(*(jp_off(y) for y in range(y0 - 1, y1 + 2)))
    days = pd.date_range(f"{y0}-01-01", f"{y1 + 1}-01-31")
    g = set()
    for d in days[(days.day % 5 == 0)]:
        while d.dayofweek >= 5 or d in off:
            d -= pd.Timedelta(days=1)
        g.add(d)
    return off, g


def strategy(df, start=180, sl_atr=4.0, faza=0, ruch=0, gotobi=1):
    n, tf = len(df), _tf_min(df)
    ls, ss = np.zeros(n, bool), np.zeros(n, bool)
    if n == 0 or tf > 30:
        return dict(long_sig=ls, short_sig=ss, sl=np.full(n, np.nan), max_hold_bars=1)
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True))
    winter = np.asarray((t.tz_localize(None) - t.tz_convert("America/New_York").tz_localize(None)) == pd.Timedelta(hours=5))
    end = t.tz_convert("Asia/Tokyo").tz_localize(None) + pd.Timedelta(minutes=tf)        # zamknięcie baru w Tokio
    m, day = np.asarray(end.hour * 60 + end.minute), end.normalize()
    off, g = calendar(int(day[0].year), int(day[-1].year))
    ok = winter & np.asarray((day.dayofweek >= 1) & (day.dayofweek <= 4)) & ~np.asarray(day.isin(list(off)))
    ok &= np.asarray(day.isin(list(g))) == bool(gotobi)
    if int(faza) == 0:
        ls, mins = ok & (m == int(start)), FIX - int(start)
    else:
        ss, mins = ok & (m == AFTER), END - AFTER
        if int(ruch):
            c = pd.Series(df.c.values.astype(float))
            p0, p1 = c.where(m == 180).groupby(day.values).ffill(), c.where(m == 540).groupby(day.values).ffill()
            ss &= np.asarray(p1 > p0)                           # NaN (brak baru) = brak wejścia
    # silnik liczy limit czasu w barach 5m: mins / 5 (mały dodatek chroni przed zaokrągleniem w dół)
    return dict(long_sig=ls, short_sig=ss, sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=mins / tf + 1e-6)
