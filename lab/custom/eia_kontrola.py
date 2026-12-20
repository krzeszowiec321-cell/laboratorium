"""Próba kontrolna do eia_reakcja: ta sama gra na ropie o 10:30 w Nowym Jorku, ale w dzień bez raportu o zapasach.

Reguła, próg i wyjścia są identyczne jak w eia_reakcja, zmienia się tylko dzień tygodnia (dzien: 0 = poniedziałek, 1 = wtorek).
Jeśli wynik jest podobny, zarabia zwykły ruch ropy o tej porze, a nie raport. Święta federalne USA są pomijane."""
import numpy as np, pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from .. import ind as I
from .eia_reakcja import RELEASE_MIN, _tf_min

TFS = (30, 60)
SPACE = {"dzien": [1], "k": [0.0, 0.5, 1.0], "hold": [2, 4, 7], "sl_atr": [1.5, 2.5, 4.0]}


def strategy(df, dzien=1, k=0.5, hold=4, sl_atr=2.5):
    a, tf = I.atr(df, 14), _tf_min(df)
    ev = np.zeros(len(df), bool)
    if len(df) and tf <= 60:
        ny = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)).tz_convert("America/New_York")
        m, day = np.asarray(ny.hour * 60 + ny.minute), ny.tz_localize(None).normalize()
        hol = USFederalHolidayCalendar().holidays(day[0] - pd.Timedelta(days=7), day[-1] + pd.Timedelta(days=7))
        ev = np.asarray(ny.dayofweek == int(dzien)) & (m <= RELEASE_MIN) & (RELEASE_MIN < m + tf) & ~np.asarray(day.isin(hol))
    move = df.c.values - df.o.values
    ev = ev & np.nan_to_num(np.abs(move) >= k * I.shift(a, 1), nan=0).astype(bool)
    return dict(long_sig=ev & (move > 0), short_sig=ev & (move < 0), sl=sl_atr * a, max_hold_bars=int(hold))
