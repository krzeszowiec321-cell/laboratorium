"""Reakcja ropy na cotygodniowy raport EIA o zapasach (środa 10:30 NY).

Kierunek świecy, w której wychodzi raport (od 10:30 NY), wyznacza pozycję na kolejne godziny: long po wzroście, short po
spadku. Wejście tylko, gdy |zamknięcie - otwarcie| >= k x ATR(14) z poprzedniego baru. Wyjście po hold barach albo na SL.
Źródło: "Intraday Return Predictability in the Crude Oil Market: The Role of EIA Inventory Announcements"
(The Energy Journal 44/5): zwrot z trzeciej połówki godziny dnia raportu przewiduje zwrot z końca sesji.

Tygodnie ze świętem federalnym USA od poniedziałku do środy są pomijane, bo raport wychodzi wtedy później.
Kalendarz świąt i godzina raportu są znane z góry, więc nie ma tu zaglądania w przyszłość."""
import numpy as np, pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar
from .. import config as C, ind as I

TFS = (30, 60)
SPACE = {"k": [0.0, 0.5, 1.0], "hold": [2, 4, 7], "sl_atr": [1.5, 2.5, 4.0]}
RELEASE_MIN = 10 * 60 + 30


def _tf_min(df):
    tf = df.attrs.get("tf")
    if tf is not None:
        return 1440 if C.tf_key(tf) == "D" else int(tf)
    return int(np.median(np.diff(df.ts.values[:1000].astype(np.int64)))) // 60000


def release_bar(df):
    """Bar, w którym wypada 10:30 NY w środę (otwarcie <= 10:30 < zamknięcie), w tygodniu bez święta pn-śr."""
    ny = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)).tz_convert("America/New_York")
    m = np.asarray(ny.hour * 60 + ny.minute)
    day = ny.tz_localize(None).normalize()
    tf = _tf_min(df)
    if tf > 60 or len(df) == 0:
        return np.zeros(len(df), bool)
    hol = USFederalHolidayCalendar().holidays(day[0] - pd.Timedelta(days=7), day[-1] + pd.Timedelta(days=7))
    off = np.zeros(len(df), bool)
    for d in (0, 1, 2):
        off |= np.asarray((day - pd.Timedelta(days=d)).isin(hol))
    return np.asarray(ny.dayofweek == 2) & (m <= RELEASE_MIN) & (RELEASE_MIN < m + tf) & ~off


def strategy(df, k=0.5, hold=4, sl_atr=2.5):
    a = I.atr(df, 14)
    move = df.c.values - df.o.values
    big = np.nan_to_num(np.abs(move) >= k * I.shift(a, 1), nan=0).astype(bool)
    ev = release_bar(df) & big
    return dict(long_sig=ev & (move > 0), short_sig=ev & (move < 0), sl=sl_atr * a, max_hold_bars=int(hold))
