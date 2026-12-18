"""EUR/USD: waluta słabnie w godzinach pracy własnego kraju (30 min).

Instytucje z danego regionu w godzinach swojej pracy kupują netto waluty obce, czyli sprzedają własną. Euro powinno więc
słabnąć w dzień w Europie, a rosnąć po południu, gdy handlują głównie Stany. Źródło: Breedon, Ranaldo, "Intraday patterns
in FX returns and order flow" (SNB Working Paper 2011-04; dane 1997-2007).

- faza 0: short od `start` do `koniec` (godziny Europy); faza 1: long od `start` do `koniec` (godziny USA);
- start, koniec: minuty doby UTC (zimą = czas w Londynie); sl_atr: stop w ATR(14).
Wejście na zamknięciu baru o godzinie `start`, najwyżej raz dziennie, bez pozycji przez noc. Dni 24-26.12 i 31.12-1.01 pomijamy.

TYLKO CZAS ZIMOWY W NOWYM JORKU: historia z HistData ma latem przesunięcie o +1 h (digest 2026-12-16)."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min

TFS = (30,)
SPACE = {"faza": [0], "start": [420, 480, 540], "koniec": [720, 780], "sl_atr": [2.0, 4.0, 6.0]}


def strategy(df, faza=0, start=420, koniec=780, sl_atr=4.0):
    n, tf = len(df), _tf_min(df)
    none = np.zeros(n, bool)
    if n == 0 or tf > 30:
        return dict(long_sig=none, short_sig=none.copy(), sl=np.full(n, np.nan), max_hold_bars=1)
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True))
    winter = np.asarray((t.tz_localize(None) - t.tz_convert("America/New_York").tz_localize(None)) == pd.Timedelta(hours=5))
    end = t.tz_localize(None) + pd.Timedelta(minutes=tf)                    # zamknięcie baru, UTC
    m, md = np.asarray(end.hour * 60 + end.minute), np.asarray(end.month * 100 + end.day)
    ok = winter & np.asarray(end.dayofweek < 5) & ~np.isin(md, [1224, 1225, 1226, 1231, 101])
    ev = ok & (m == int(start))
    out = (m >= int(koniec)) | (m < int(start))        # wyjście także po luce w danych: pierwszy bar poza oknem
    short = int(faza) == 0
    return dict(long_sig=none if short else ev, short_sig=ev if short else none, exit_long=out, exit_short=out,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=(int(koniec) - int(start)) / tf + 1e-6)
