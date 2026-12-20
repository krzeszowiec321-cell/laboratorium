"""Indeksy USA w dniu wygasania opcji: short na otwarciu giełdy w trzeci piątek miesiąca, wyjście tego samego dnia (30 min).

Opcje na S&P 500 i Nasdaq 100 rozliczane rano biorą kurs z otwarcia trzeciego piątku. Animatorzy opcji kupują w nocy kontrakty,
żeby zabezpieczyć wygasające pozycje, i pchają kurs w górę. Po otwarciu ten zakup się kończy i kurs wraca do południa.
Źródło: Baltussen, Terstegge, Whelan, "The Derivative Payoff Bias" (2024, dane do 2021; efekt od 2003).

- koniec: wyjście o tej minucie doby w Nowym Jorku (660 = 11:00); sl_atr: stop w ATR(14) barów strategii;
- kontrola: 0 = dzień wygasania, 1 = wszystkie pozostałe piątki (tylko próba kontrolna).
Wejście na zamknięciu baru kończącego się o 9:30, czyli na otwarciu giełdy. Gdy trzeci piątek jest świętem (Wielki Piątek),
opcje wygasają dzień wcześniej. Kalendarz jest znany z góry."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min
from .luka_otwarcia import _Nyse, clock

TFS = (30,)
SPACE = {"koniec": [660, 720, 780], "sl_atr": [2.0, 4.0, 6.0], "kontrola": [0]}


def expiry_days(a, b):
    """Dni wygasania opcji miesięcznych między a i b: trzeci piątek, a gdy to święto, dzień wcześniej."""
    a, b = pd.Timestamp(a).normalize(), pd.Timestamp(b).normalize()
    d = pd.date_range(a - pd.Timedelta(days=31), b + pd.Timedelta(days=31), freq="WOM-3FRI")
    hol = _Nyse().holidays(d[0], d[-1])
    return pd.DatetimeIndex(np.where(d.isin(hol), d - pd.Timedelta(days=1), d))


def strategy(df, koniec=720, sl_atr=4.0, kontrola=0):
    n, tf = len(df), _tf_min(df)
    none = np.zeros(n, bool)
    if n == 0 or tf > 30:
        return dict(long_sig=none, short_sig=none.copy(), sl=np.full(n, np.nan), max_hold_bars=1)
    day, end, ok, op, _ = clock(df)
    d = pd.DatetimeIndex(day)
    exp = np.asarray(d.isin(expiry_days(d[0], d[-1])))
    if int(kontrola):
        exp = np.asarray(d.dayofweek == 4) & ~exp
    ev = ok & exp & (end == op)
    out = (end >= int(koniec)) | (end < op)            # także po dziurze w danych: pierwszy bar poza oknem
    return dict(long_sig=none, short_sig=ev, exit_short=out, sl=float(sl_atr) * I.atr(df, 14),
                max_hold_bars=(int(koniec) - op) / tf + 1e-6)
