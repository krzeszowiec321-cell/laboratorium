"""Luka na otwarciu giełdy: gramy przeciw dużemu ruchowi z nocy, od otwarcia sesji kasowej (30 min).

Między zamknięciem a otwarciem giełdy płynność jest mała, więc pilne zlecenia przesuwają kurs dalej, niż uzasadnia to
informacja. Gdy wraca pełna płynność, część ruchu powinna się cofnąć. Short po dużej luce w górę, long po dużej luce w dół.

- k: |luka| >= k x średnia |luka| z 20 poprzednich sesji;
- trzymaj: wyjście po tylu minutach od wejścia;
- sl_luka: stop jako wielokrotność wielkości luki;
- cel: 1 = zysk także po powrocie do poprzedniego zamknięcia, 0 = tylko czas i stop;
- opoz: wejście o tyle minut po otwarciu (0 = na otwarciu; większe tylko w próbie kontrolnej).
Luka: kurs w chwili wejścia wobec zamknięcia poprzedniej sesji. Sesja: GER40 9:00-17:30 w Berlinie, reszta 9:30-16:00 w
Nowym Jorku, z czasem letnim (dane naprawione 2026-12-19). Pomijamy święta i skrócone sesje w USA oraz 24-31.12 i 1.01."""
import numpy as np, pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, GoodFriday, Holiday, USLaborDay, USMartinLutherKingJr,
                                    USMemorialDay, USPresidentsDay, USThanksgivingDay, nearest_workday)
from .eia_reakcja import _tf_min

TFS = (30,)
SPACE = {"k": [0.5, 1.0, 1.5], "trzymaj": [60, 150, 360], "sl_luka": [1.0, 2.0], "cel": [0, 1], "opoz": [0]}
NSESS, MAX_GAP = 20, 5


class _Nyse(AbstractHolidayCalendar):
    rules = [USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay, USLaborDay, USThanksgivingDay,
             Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("4 lipca", month=7, day=4, observance=nearest_workday)]


def clock(df):
    """(dzień lokalny, minuta zamknięcia baru, zwykła sesja?, otwarcie, zamknięcie)."""
    de = df.attrs.get("sym") == "GER40"
    zone, op, cl = ("Europe/Berlin", 540, 1050) if de else ("America/New_York", 570, 960)
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)).tz_convert(zone).tz_localize(None)
    day, one = t.normalize(), pd.Timedelta(days=1)
    md = np.asarray(day.month * 100 + day.day)
    off = (md >= 1224) | (md == 101)
    if de:
        hol = GoodFriday.dates(day[0] - 10 * one, day[-1] + 10 * one)
        off |= np.asarray(day.isin(hol) | day.isin(hol + 3 * one)) | (md == 501)
    else:
        hol = _Nyse().holidays(day[0] - 10 * one, day[-1] + 10 * one)
        off |= np.asarray(day.isin(hol) | (day - one).isin(hol[hol.month == 11])) | (md == 703)
    return day.values, np.asarray(t.hour * 60 + t.minute) + _tf_min(df), np.asarray(day.dayofweek < 5) & ~off, op, cl


def strategy(df, k=1.0, trzymaj=150, sl_luka=2.0, cel=0, opoz=0):
    n, tf = len(df), _tf_min(df)
    ls, ss, sl, tp = np.zeros(n, bool), np.zeros(n, bool), np.full(n, np.nan), np.zeros(n)
    out = dict(long_sig=ls, short_sig=ss, sl=sl, tp=tp, max_hold_bars=int(trzymaj) / tf + 1e-6)
    if n == 0 or tf > 30:
        return out
    day, end, ok, op, cl = clock(df)
    c = df.c.values.astype(float)
    i, j = np.flatnonzero(ok & (end == op + int(opoz))), np.flatnonzero(ok & (end == cl))
    p = np.searchsorted(j, i) - 1                              # ostatnie zamknięcie sesji przed tym otwarciem
    i, p = i[p >= 0], p[p >= 0]
    fresh = (day[i] - day[j[p]]) / np.timedelta64(1, "D") <= MAX_GAP
    i, p = i[fresh], p[fresh]
    gap = c[i] - c[j[p]]
    usual = pd.Series(np.abs(gap) / c[j[p]]).rolling(NSESS).mean().shift(1).values * c[j[p]]
    with np.errstate(invalid="ignore"):
        ev = (np.abs(gap) >= float(k) * usual) & (gap != 0)    # NaN (za mało sesji) = brak wejścia
    i, gap = i[ev], gap[ev]
    ls[i], ss[i] = gap < 0, gap > 0
    sl[i] = float(sl_luka) * np.abs(gap)
    if int(cel):
        tp[i] = np.abs(gap)
    return out
