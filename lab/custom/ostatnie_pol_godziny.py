"""Ostatnie pół godziny giełdy w Nowym Jorku: gramy w stronę ruchu z całego dnia.

O 15:30 NY sprawdzamy, dokąd poszedł rynek w tej sesji, i trzymamy pozycję w tę stronę do zamknięcia o 16:00. Mechanizm:
sprzedawcy opcji i fundusze lewarowane muszą tuż przed zamknięciem dostosować pozycje w stronę ruchu dnia.
Źródła: Gao, Han, Li, Zhou, "Market Intraday Momentum" (JFE 2018); Baltussen, Da, Lammers, Martens, "Hedging demand and
market intraday momentum" (JFE 2021); raport 26.11, nr 7.

Parametry:
- start: skąd liczymy ruch; 0 = otwarcie sesji 9:30, 1 = zamknięcie poprzedniej sesji o 16:00;
- zm: rozpiętość sesji do tej pory >= zm x mediana z 20 poprzednich sesji (0 = bez warunku zmienności);
- k: |ruch| >= k x ATR(14) barów 30 min;
- sl_atr: stop w ATR(14); pozycja trwa najwyżej jeden bar (30 min);
- koniec: minuta NY, w której liczymy sygnał (930 = 15:30). Inna godzina służy tylko jako test kontrolny.

TYLKO CZAS ZIMOWY W NOWYM JORKU: historia z HistData ma latem przesunięcie o +1 h (digest 2026-12-16). Zimą godziny są
poprawne przed naprawą danych i po niej. Wszystkie sesje wzorcowe też są zimowe, więc na początku listopada mediana
sięga do marca. Pomijamy święta giełdowe i dni ze skróconą sesją (kalendarz znany z góry)."""
import numpy as np, pandas as pd
from pandas.tseries.holiday import (AbstractHolidayCalendar, Holiday, USMartinLutherKingJr, USPresidentsDay,
                                    USThanksgivingDay, nearest_workday, sunday_to_monday)
from .. import ind as I
from .eia_reakcja import _tf_min

TFS = (30,)
SPACE = {"start": [0, 1], "zm": [0, 1.0, 1.5], "k": [0, 1.0, 2.0], "sl_atr": [1.5, 3.0]}
OPEN_MIN, CLOSE_MIN, NSESS = 9 * 60 + 30, 16 * 60, 20


class _Nyse(AbstractHolidayCalendar):
    """Święta NYSE przypadające w czasie zimowym."""
    rules = [Holiday("Nowy Rok", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay,
             USThanksgivingDay, Holiday("Boże Narodzenie", month=12, day=25, observance=nearest_workday)]


def ny_clock(df):
    """(dzień NY, minuta otwarcia baru w NY, czy zwykła sesja w czasie zimowym)."""
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True))
    ny = t.tz_convert("America/New_York").tz_localize(None)
    winter = np.asarray((t.tz_localize(None) - ny) == pd.Timedelta(hours=5))
    day = ny.normalize()
    hol = _Nyse().holidays(day[0] - pd.Timedelta(days=10), day[-1] + pd.Timedelta(days=10))
    off = day.isin(hol) | (day - pd.Timedelta(days=1)).isin(hol[hol.month == 11])      # dzień po Święcie Dziękczynienia
    off |= (day.month == 12) & (day.day == 24)
    ok = winter & np.asarray(day.dayofweek < 5) & ~np.asarray(off)
    return day.values, np.asarray(ny.hour * 60 + ny.minute), ok


def strategy(df, start=0, zm=1.0, k=1.0, sl_atr=3.0, koniec=930):
    n, tf, koniec = len(df), _tf_min(df), int(koniec)
    z = np.zeros(n, bool)
    if n == 0 or tf > 30:
        return dict(long_sig=z, short_sig=z.copy(), sl=np.full(n, np.nan), max_hold_bars=1)
    day, m, ok = ny_clock(df)
    c, a = df.c.values.astype(float), I.atr(df, 14)
    idx = np.flatnonzero(ok & (m >= OPEN_MIN) & (m + tf <= koniec))
    s = pd.DataFrame(dict(d=day[idx], i=idx, o=df.o.values[idx], h=df.h.values[idx], l=df.l.values[idx]))
    s = s.groupby("d").agg(i=("i", "last"), nb=("i", "size"), o=("o", "first"), h=("h", "max"), l=("l", "min"))
    # tylko pełne sesje: wszystkie bary od 9:30 do godziny sygnału (ostatni zamyka się dokładnie o tej godzinie)
    s = s[s.nb.values == (koniec - OPEN_MIN) // tf]
    i, rng = s.i.values.astype(int), (s.h - s.l).values
    if int(start) == 1:                                        # ostatnie zamknięcie o 16:00 z wcześniejszego dnia
        j = np.flatnonzero(np.asarray(m + tf == CLOSE_MIN) & ok)
        p = np.searchsorted(j, i) - 1
        good = p >= 0
        ref = np.full(len(i), np.nan)
        ref[good] = c[j[p[good]]]
        gap = np.full(len(i), 99.0)
        gap[good] = (day[i[good]] - day[j[p[good]]]) / np.timedelta64(1, "D")
        ref[gap > 5] = np.nan                                  # pierwszy dzień zimy albo dziura w danych
    else:
        ref = s.o.values.astype(float)
    move = c[i] - ref
    med = pd.Series(rng).rolling(NSESS).median().shift(1).values
    with np.errstate(invalid="ignore"):
        ev = np.isfinite(move) & (np.abs(move) >= float(k) * a[i])
        if zm > 0:
            ev &= rng >= float(zm) * med                       # NaN (za mało sesji) = brak wejścia
    ls, ss = z.copy(), z.copy()
    ls[i[ev & (move > 0)]] = True
    ss[i[ev & (move < 0)]] = True
    return dict(long_sig=ls, short_sig=ss, sl=float(sl_atr) * a, max_hold_bars=1)
