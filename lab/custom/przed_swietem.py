"""Indeksy przed dniem wolnym od handlu: long na zamknięciu k sesji przed ostatnią sesją przed świętem, wyjście na jej
zamknięciu (1D).

Efekt przedświąteczny: w ostatniej sesji przed zamknięciem giełdy indeksy rosną średnio kilka razy mocniej niż w zwykły
dzień. Mechanizm: kto ma krótką pozycję albo zabezpieczenie, nie chce trzymać jej przez dni, w których nie może reagować,
więc ją zamyka (odkupuje), a nowe krótkie pozycje są odkładane na po święcie. Płaci ten, kto chce być „płaski” przez
przerwę. Źródła: Ariel, "High Stock Returns before Holidays" (JF 1990); Kim, Park, "Holiday Effects and Stock Returns:
Further Evidence" (JFQA 1994, USA, Wielka Brytania, Japonia); Meneu, Pardo (2004). Część prac widzi słabnięcie efektu
po latach 90., więc test ma kontrolę.

Kalendarz świąt jest znany z góry (bez nadzwyczajnych zamknięć, np. huragan Sandy). Kalendarz wybiera rynek:
US500/US100 (i każdy inny rynek, np. BTC w teście zaglądania w przyszłość) = NYSE, GER40 = Xetra, UK100 = Londyn.
Sesja przed świętem, która jest sesją skróconą (24.12, 31.12 w Londynie, 3.07 w USA), jest pomijana, bo silnik odrzuca
skrócone świece dzienne.

- k: wejście na zamknięciu k sesji przed ostatnią sesją przed świętem (k = 1: trzymamy tylko tę ostatnią sesję);
- sl_atr: stop w ATR(14) świec dziennych;
- tom: 1 = pomijamy okna, które mogą dotykać przełomu miesiąca (sesja przed świętem w ostatnich 3 dniach kalendarzowych
  miesiąca albo w pierwszych 3 + k), żeby nie liczyć efektu przełomu miesiąca drugi raz; 0 = wszystkie;
- przes: okno o tyle dni roboczych wcześniej (7 = próba kontrolna, zwykłe dni bez święta)."""
import numpy as np, pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, EasterMonday, GoodFriday, Holiday, USLaborDay,
                                    USMartinLutherKingJr, USMemorialDay, USPresidentsDay, USThanksgivingDay,
                                    nearest_workday, sunday_to_monday, next_monday, next_monday_or_tuesday)
from pandas.tseries.offsets import DateOffset
from dateutil.relativedelta import MO
from .. import ind as I

TFS = ("D",)
SPACE = {"k": [1, 2, 3], "sl_atr": [2.0, 4.0], "tom": [0, 1], "przes": [0]}


class _Nyse(AbstractHolidayCalendar):
    rules = [Holiday("Nowy Rok", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay,
             GoodFriday, USMemorialDay,
             Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday),
             Holiday("4 lipca", month=7, day=4, observance=nearest_workday), USLaborDay, USThanksgivingDay,
             Holiday("Boże Narodzenie", month=12, day=25, observance=nearest_workday)]


class _Xetra(AbstractHolidayCalendar):
    rules = [Holiday("Nowy Rok", month=1, day=1), GoodFriday, EasterMonday, Holiday("1 maja", month=5, day=1),
             Holiday("Wigilia", month=12, day=24), Holiday("Boże Narodzenie", month=12, day=25),
             Holiday("Drugi dzień świąt", month=12, day=26), Holiday("Sylwester", month=12, day=31)]


class _Lse(AbstractHolidayCalendar):
    rules = [Holiday("Nowy Rok", month=1, day=1, observance=next_monday), GoodFriday, EasterMonday,
             Holiday("Majowy", month=5, day=1, offset=DateOffset(weekday=MO(1))),        # pierwszy poniedziałek maja
             Holiday("Wiosenny", month=5, day=31, offset=DateOffset(weekday=MO(-1))),     # ostatni poniedziałek maja
             Holiday("Letni", month=8, day=31, offset=DateOffset(weekday=MO(-1))),        # ostatni poniedziałek sierpnia
             Holiday("Boże Narodzenie", month=12, day=25, observance=next_monday),
             Holiday("Drugi dzień świąt", month=12, day=26, observance=next_monday_or_tuesday)]


def holidays(sym, a, b):
    """Dni bez sesji (pn-pt) między a i b dla kalendarza rynku."""
    a, b = pd.Timestamp(a).normalize(), pd.Timestamp(b).normalize()
    if sym == "GER40":
        return _Xetra().holidays(a, b)
    if sym == "UK100":
        return _Lse().holidays(a, b)
    return _Nyse().holidays(a, b)


def _short_day(sym, d):
    """Sesja skrócona (silnik i tak odrzuca jej świecę dzienną)."""
    md = d.month * 100 + d.day
    if sym == "GER40":
        return np.zeros(len(d), bool)
    if sym == "UK100":
        return np.asarray((md == 1224) | (md == 1231))
    return np.asarray((md == 1224) | (md == 703))


def days_to_holiday(sym, date):
    """Dla każdej daty: liczba dni roboczych (pn-pt, bez świąt) ściśle między nią a najbliższym świętem po niej, oraz
    data ostatniej sesji przed tym świętem."""
    d = pd.DatetimeIndex(pd.to_datetime(date)).normalize()
    hol = holidays(sym, d.min() - pd.Timedelta(days=10), d.max() + pd.Timedelta(days=400))
    hv = hol.values.astype("datetime64[D]")
    dv = d.values.astype("datetime64[D]")
    j = np.searchsorted(hv, dv, side="right")
    nxt = hv[np.minimum(j, len(hv) - 1)]
    left = np.busday_count(dv + np.timedelta64(1, "D"), nxt, holidays=hv).astype(np.int64)
    left[j >= len(hv)] = 10 ** 6
    pre = np.busday_offset(nxt, -1, roll="forward", holidays=hv)
    return left, pre


def strategy(df, k=1, sl_atr=2.0, tom=0, przes=0):
    n, k, przes = len(df), int(k), int(przes)
    sl = float(sl_atr) * I.atr(df, 14) if n else np.zeros(0)
    none = np.zeros(n, bool)
    if n == 0 or "date" not in df:
        return dict(long_sig=none, short_sig=none.copy(), sl=sl, max_hold_bars=k)
    sym = df.attrs.get("sym")
    left, pre = days_to_holiday(sym, df["date"].values)
    pre_ts = pd.DatetimeIndex(pre.astype("datetime64[ns]"))
    bad = _short_day(sym, pre_ts)
    if int(tom):
        md, me = pre_ts.day, (pre_ts + pd.offsets.MonthEnd(0)).day
        bad |= np.asarray(md <= 3 + k) | np.asarray(me - md <= 3)                 # okno dotyka przełomu miesiąca
    ev = (left == przes + k) & ~bad
    out = (left <= przes) | (left > przes + k)                                     # także gdy brakuje świecy dnia wyjścia
    return dict(long_sig=ev, short_sig=none.copy(), exit_long=out, sl=sl, max_hold_bars=k)
