"""Powrót kursu po fixingu WM/Refinitiv o 16:00 czasu Londynu.

Fundusze i firmy muszą wymienić walutę po kursie z fixingu, więc ich zlecenia wypychają kurs tuż przed 16:00. Gdy presja
mija, część ruchu powinna się cofnąć. Gramy przeciw ruchowi z ostatnich m barów przed 16:00, jeśli przekroczył k x ATR(14)
sprzed tego ruchu. dni: tylko ostatnie tyle dni roboczych miesiąca (31 = wszystkie dni). Wyjście po hold barach albo na SL.
Źródło: Krohn, Mueller, Whelan, "Foreign Exchange Fixings and Returns Around the Clock"; Evans (MPRA 60171).

TYLKO CZAS ZIMOWY W NOWYM JORKU: 2026-12-16 znaleziono w historii z HistData przesunięcie o +1 h w czasie letnim USA.
Zimą godziny są poprawne i przed naprawą danych, i po niej. Po naprawie można dodać nowy moduł na cały rok (nowe id)."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min

TFS = (30, 60)
SPACE = {"m": [1, 2], "k": [0.5, 1.0, 1.5], "dni": [3, 31], "hold": [2, 4, 8], "sl_atr": [1.5, 3.0]}
FIX_MIN = 16 * 60


def fix_bar(df, dni=31):
    """Bar zamykany o 16:00 Londynu, przy czasie zimowym w NY, w ostatnich `dni` dniach roboczych miesiąca (kalendarz z góry)."""
    tf = _tf_min(df)
    if tf > 60 or len(df) == 0:
        return np.zeros(len(df), bool)
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True))
    ln, ny = t.tz_convert("Europe/London"), t.tz_convert("America/New_York")
    winter = np.asarray((t.tz_localize(None) - ny.tz_localize(None)) == pd.Timedelta(hours=5))
    day = ln.tz_localize(None).normalize()
    d = day.values.astype("datetime64[D]")
    mend = (day + pd.offsets.MonthEnd(0)).values.astype("datetime64[D]")
    left = np.busday_count(d, mend + np.timedelta64(1, "D"))      # 1 = ostatni dzień roboczy miesiąca
    return np.asarray(ln.hour * 60 + ln.minute + tf == FIX_MIN) & np.asarray(ln.dayofweek < 5) & winter & (left <= dni)


def strategy(df, m=2, k=1.0, dni=31, hold=4, sl_atr=3.0):
    a, m = I.atr(df, 14), int(m)
    move = df.c.values - I.shift(df.o.values, m - 1)
    big = np.nan_to_num(np.abs(move) >= k * I.shift(a, m), nan=0).astype(bool)
    ev = fix_bar(df, int(dni)) & big
    return dict(long_sig=ev & (move < 0), short_sig=ev & (move > 0), sl=sl_atr * a, max_hold_bars=int(hold))
