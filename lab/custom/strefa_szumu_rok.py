"""Strefa szumu latem albo przez cały rok: gramy dopiero, gdy indeks odejdzie od otwarcia dalej niż zwykle o tej porze.

Moduł strefa_szumu gra tylko zimą, bo historia z HistData miała latem przesunięte godziny. Po naprawie danych z 2026-12-19
lato można sprawdzić po raz pierwszy. Reguła wejścia, wyjścia i stopu jest ta sama (wspólny kod), zmienia się tylko kalendarz.

- sezon: 1 = tylko czas letni w Nowym Jorku (okres niewidziany przez strefa_szumu), 2 = cały rok;
- vm, powrot, do, sl_atr, pora: jak w strefa_szumu (pora 0 = jedna szerokość na cały dzień, tylko próba kontrolna).
Przy sezon=1 pierwsze 14 sesji każdego lata służy do zbudowania wzorca, tak jak zimą. Pomijamy święta giełdowe i 3 lipca
(sesja bywa skrócona). Dzień liczy się tylko wtedy, gdy są wszystkie bary sesji od 9:30 do sygnału: od lutego do lipca
2023 w danych indeksów brakuje wielu godzin i pierwsze wyjście ze strefy po dziurze byłoby fałszywe."""
import numpy as np, pandas as pd
from . import strefa_szumu as S
from .eia_reakcja import _tf_min
from .luka_otwarcia import _Nyse
from .ostatnie_pol_godziny import CLOSE_MIN, OPEN_MIN, ny_clock

TFS = (30,)
SPACE = {"sezon": [1], **S.SPACE}


def clock(df, sezon=1):
    """(dzień NY, minuta otwarcia baru w NY, czy zwykła sesja w wybranej porze roku)."""
    day, m, winter_ok = ny_clock(df)
    t = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True))
    summer = np.asarray((t.tz_localize(None) - t.tz_convert("America/New_York").tz_localize(None)) == pd.Timedelta(hours=4))
    d = pd.DatetimeIndex(day)
    hol = _Nyse().holidays(d[0] - pd.Timedelta(days=10), d[-1] + pd.Timedelta(days=10))
    off = np.asarray(d.isin(hol) | ((d.month == 7) & (d.day == 3)))
    ok = summer & np.asarray(d.dayofweek < 5) & ~off
    return day, m, ok | winter_ok if int(sezon) == 2 else ok


def strategy(df, sezon=1, vm=1.0, powrot=1, do=900, sl_atr=4.0, pora=1):
    out = S.strategy(df, vm, powrot, do, sl_atr, pora, zegar=lambda x: clock(x, sezon))
    i = np.flatnonzero(out["long_sig"] | out["short_sig"])
    if len(i) == 0:
        return out
    tf = _tf_min(df)
    day, m, ok = clock(df, sezon)
    ses = ok & (m >= OPEN_MIN) & (m + tf <= CLOSE_MIN)
    cum, first = np.cumsum(ses), np.searchsorted(day, day[i])  # dni rosną, więc first = pierwszy bar tego dnia
    nb = cum[i] - cum[first] + ses[first]                      # bary sesji od początku dnia do sygnału włącznie
    bad = i[nb != (m[i] + tf - OPEN_MIN) // tf]
    out["long_sig"][bad] = out["short_sig"][bad] = False
    return out
