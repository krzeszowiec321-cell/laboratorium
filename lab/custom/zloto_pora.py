"""Złoto o różnych porach doby: spadki w godzinach Londynu, wzrosty w godzinach Azji (30 min, bez pozycji przez noc lokalną).

Na Wschodzie (Chiny, Indie) dominują kupujący fizyczny metal. Na Zachodzie w czasie notowań londyńskich sprzedają m.in.
kopalnie i pośrednicy, a część zleceń jest rozliczana po kursie z fixingu (10:30 i 15:00 w Londynie). Złoto powinno więc
rosnąć w dzień w Azji i słabnąć przed popołudniowym fixingiem.
Źródło: Donati, Jung, "Gold Price Dynamics Around the Clock" (CBS 2019); godziny wybraliśmy sami, przed testem.

- faza 0: short od `start` do `koniec`, minuty doby w Londynie; faza 1: long od `start` do `koniec`, minuty doby w Szanghaju;
- sl_atr: stop w ATR(14).
Wejście na zamknięciu baru o godzinie `start`, najwyżej raz dziennie, pon-pt. Pomijamy 24-26.12 i 31.12-1.01.
Czas letni jest uwzględniony (dane naprawione 2026-12-19)."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min

TFS = (30,)
SPACE = {"faza": [0], "start": [480, 540, 630], "koniec": [870, 900], "sl_atr": [2.0, 4.0, 6.0]}
ZONE = {0: "Europe/London", 1: "Asia/Shanghai"}


def strategy(df, faza=0, start=480, koniec=900, sl_atr=4.0):
    n, tf = len(df), _tf_min(df)
    none = np.zeros(n, bool)
    if n == 0 or tf > 30:
        return dict(long_sig=none, short_sig=none.copy(), sl=np.full(n, np.nan), max_hold_bars=1)
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)) + pd.Timedelta(minutes=tf)   # zamknięcie baru
    end = t.tz_convert(ZONE[int(faza)])
    m, md = np.asarray(end.hour * 60 + end.minute), np.asarray(end.month * 100 + end.day)
    ev = np.asarray(end.dayofweek < 5) & ~np.isin(md, [1224, 1225, 1226, 1231, 101]) & (m == int(start))
    out = (m >= int(koniec)) | (m < int(start))        # wyjście także po luce w danych
    short = int(faza) == 0
    return dict(long_sig=none if short else ev, short_sig=ev if short else none, exit_long=out, exit_short=out,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=(int(koniec) - int(start)) / tf + 1e-6)
