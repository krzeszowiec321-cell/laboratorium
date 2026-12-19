"""Giełda w USA przed decyzją Fed: kupno dzień lub dwa przed ogłoszeniem stóp, sprzedaż tuż przed nim (tylko long).

Mechanizm: inwestorzy żądają premii za niepewność przed decyzją i dostają ją, zanim decyzja zapadnie.
Źródła: Lucca, Moench, "The Pre-FOMC Announcement Drift" (Journal of Finance 2015, dane do 03.2011); Kurov, Wolfe, Gilbert,
"The Disappearing Pre-FOMC Announcement Drift" (Finance Research Letters 2021: po 2015 roku efekt prawie znika);
raport 26.11, nr 11. Daty posiedzeń: federalreserve.gov. Tylko posiedzenia planowane, znane z góry.

- start: wejście tyle dni roboczych przed dniem decyzji (1 albo 2);
- zapas: na 1h wyjście tyle minut przed ogłoszeniem o 14:00 NY (0 albo 60); na 1D bez znaczenia;
- sl_atr: stop w ATR(14) barów strategii;
- przes: całe okno o tyle dni roboczych wcześniej (0 = przed Fed; 10 = próba kontrolna między posiedzeniami).

Na 1h: wejście na zamknięciu pierwszego baru między 14:00 a 16:00 NY, wyjście przed ogłoszeniem. W danych sprzed przebudowy
z 2026-12-19 godziny są latem o 1 h za późne, więc pozycja zamyka się wtedy godzinę wcześniej, nigdy po ogłoszeniu. Na 1D: od zamknięcia do zamknięcia, więc wynik obejmuje też reakcję na decyzję."""
import numpy as np, pandas as pd
from .. import ind as I
from .eia_reakcja import _tf_min

TFS = (60, "D")
SPACE = {"start": [1, 2], "zapas": [0, 60], "sl_atr": [2.0, 4.0, 6.0], "przes": [0]}
ANN_MIN, LAST_ENTRY = 14 * 60, 16 * 60

# Dzień decyzji (ostatni dzień posiedzenia). Bez spotkań nadzwyczajnych, bez odwołanego 17-18.03.2020
# i bez 26-27.10.2027 (posiedzenie o strategii, bez zwykłej decyzji). Daty na 2027 rok są wstępne.
FOMC = pd.DatetimeIndex("""
2013-01-30 2013-03-20 2013-05-01 2013-06-19 2013-07-31 2013-09-18 2013-10-30 2013-12-18
2014-01-29 2014-03-19 2014-04-30 2014-06-18 2014-07-30 2014-09-17 2014-10-29 2014-12-17
2015-01-28 2015-03-18 2015-04-29 2015-06-17 2015-07-29 2015-09-17 2015-10-28 2015-12-16
2016-01-27 2016-03-16 2016-04-27 2016-06-15 2016-07-27 2016-09-21 2016-11-02 2016-12-14
2017-02-01 2017-03-15 2017-05-03 2017-06-14 2017-07-26 2017-09-20 2017-11-01 2017-12-13
2018-01-31 2018-03-21 2018-05-02 2018-06-13 2018-08-01 2018-09-26 2018-11-08 2018-12-19
2019-01-30 2019-03-20 2019-05-01 2019-06-19 2019-07-31 2019-09-18 2019-10-30 2019-12-11
2020-01-29 2020-04-29 2020-06-10 2020-07-29 2020-09-16 2020-11-05 2020-12-16
2021-01-27 2021-03-17 2021-04-28 2021-06-16 2021-07-28 2021-09-22 2021-11-03 2021-12-15
2022-01-26 2022-03-16 2022-05-04 2022-06-15 2022-07-27 2022-09-21 2022-11-02 2022-12-14
2023-02-01 2023-03-22 2023-05-03 2023-06-14 2023-07-26 2023-09-20 2023-11-01 2023-12-13
2024-01-31 2024-03-20 2024-05-01 2024-06-12 2024-07-31 2024-09-18 2024-11-07 2024-12-18
2025-01-29 2025-03-19 2025-05-07 2025-06-18 2025-07-30 2025-09-17 2025-10-29 2025-12-10
2026-01-28 2026-03-18 2026-04-29 2026-06-17 2026-07-29 2026-09-16 2026-10-28 2026-12-09
2027-01-27 2027-03-17 2027-04-28 2027-06-09 2027-07-28 2027-09-15 2027-11-17
""".split())


def days_left(day, przes=0):
    """Dni robocze od dnia baru do najbliższego dnia decyzji (0 = dziś). Zależy tylko od kalendarza. Brak daty: 999."""
    d = np.asarray(day).astype("datetime64[D]")
    f = np.busday_offset(FOMC.values.astype("datetime64[D]"), -int(przes), roll="backward")
    j = np.searchsorted(f, d, side="left")
    ok = j < len(f)
    out = np.full(len(d), 999, np.int64)
    out[ok] = np.busday_count(d[ok], f[j[ok]])
    return out


def strategy(df, start=1, zapas=0, sl_atr=4.0, przes=0):
    n, none = len(df), np.zeros(len(df), bool)
    sl = float(sl_atr) * I.atr(df, 14)
    if "date" in df:                                           # świece dzienne: od zamknięcia do zamknięcia
        left = days_left(df["date"].values, przes)
        ev, out, hold = left == int(start), (left < 1) | (left > int(start)), int(start)
        return dict(long_sig=ev, short_sig=none, exit_long=out, sl=sl, max_hold_bars=hold)
    tf = _tf_min(df) if n else 60
    if n == 0 or tf > 60:
        return dict(long_sig=none, short_sig=none.copy(), sl=sl, max_hold_bars=48)
    ny = pd.DatetimeIndex(pd.to_datetime(df.ts.values, unit="ms", utc=True)).tz_convert("America/New_York").tz_localize(None)
    day, end = ny.normalize().values, np.asarray(ny.hour * 60 + ny.minute) + tf
    work = np.asarray(ny.dayofweek < 5)
    left = np.where(work, days_left(day, przes), 999)
    ok = np.flatnonzero((left == int(start)) & (end >= ANN_MIN) & (end < LAST_ENTRY))
    ev = none.copy()
    if len(ok):
        ev[ok[np.unique(day[ok], return_index=True)[1]]] = True    # pierwszy taki bar danego dnia
    # wyjście: w dniu decyzji od ustalonej godziny; także gdy ten dzień już minął (dziura w danych)
    # (end + tf: ostatni bar, który kończy się przed tą godziną, także przy przesuniętej siatce barów)
    out = ((left == 0) & (end + tf > ANN_MIN - int(zapas))) | (work & (left > int(start)))
    return dict(long_sig=ev, short_sig=none.copy(), exit_long=out, sl=sl, max_hold_bars=24 * (int(start) + 2))
