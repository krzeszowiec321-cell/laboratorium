"""Luka weekendowa na walutach: gramy przeciw ruchowi kursu między zamknięciem w piątek a pierwszymi barami tygodnia.

Mechanizm: w niedzielę wieczorem (otwarcie Sydney/Wellington) płynność jest bardzo mała. Wiadomości z weekendu wyceniają
pierwsze, pilne zlecenia i nieliczni animatorzy z szerokim kwotowaniem, więc kurs przesuwa się dalej, niż uzasadnia
informacja. Gdy wraca płynność Tokio, a potem Londynu, część ruchu powinna się cofnąć. Short po dużej luce w górę, long po
dużej luce w dół. Ta sama idea co `luka_otwarcia` na indeksach, ale na rynku 24/5 z jedną przerwą w tygodniu.

- k: |luka| >= k x średnia |luka| z 20 poprzednich otwarć tygodnia (NaN przy krótszej historii = brak wejścia);
- trzymaj: wyjście po tylu minutach od wejścia;
- sl_luka: stop jako wielokrotność wielkości luki;
- cel: 1 = zysk przy powrocie do piątkowego zamknięcia, 0 = tylko czas i stop;
- opoz: wejście o tyle minut po pierwszym barze tygodnia (0 = na zamknięciu pierwszego baru; duże wartości tylko w
  próbie kontrolnej).
Otwarcie tygodnia rozpoznajemy bez zegara: pierwszy bar po przerwie dłuższej niż 24 h (weekend albo zamknięte święto, np.
Boże Narodzenie). Dzięki temu wynik nie zależy od przesunięć czasu w danych HistData. Luka: kurs w chwili wejścia wobec
ostatniego zamknięcia przed przerwą. Wejście tylko, jeśli od pierwszego baru do baru wejścia nie ma kolejnej dziury (> 2 h).
"""
import numpy as np, pandas as pd
from .eia_reakcja import _tf_min

TFS = (30, 60)
SPACE = {"k": [1.0, 1.5, 2.0], "trzymaj": [240, 720, 1440], "sl_luka": [1.0, 2.0], "cel": [0, 1], "opoz": [0]}
NWEEK, BREAK_MS, HOLE_MS = 20, 24 * 3600 * 1000, 2 * 3600 * 1000


def week_opens(ts):
    """Indeksy pierwszych barów po przerwie dłuższej niż 24 h."""
    d = np.diff(np.asarray(ts, dtype=np.int64))
    return np.flatnonzero(d > BREAK_MS) + 1


def strategy(df, k=1.5, trzymaj=720, sl_luka=1.0, cel=1, opoz=0):
    n, tf = len(df), _tf_min(df)
    ls, ss, sl, tp = np.zeros(n, bool), np.zeros(n, bool), np.full(n, np.nan), np.zeros(n)
    out = dict(long_sig=ls, short_sig=ss, sl=sl, tp=tp, max_hold_bars=int(trzymaj) / tf + 1e-6)
    if n < 3 or tf > 240:
        return out
    ts = df.ts.values.astype(np.int64)
    c = df.c.values.astype(float)
    o = week_opens(ts)
    e = o + int(opoz) // tf                                   # bar wejścia (sygnał na jego zamknięciu)
    keep = e < n
    o, e = o[keep], e[keep]
    if len(o) == 0:
        return out
    gap = c[e] - c[o - 1]
    base = c[o - 1]
    usual = pd.Series(np.abs(gap) / base).rolling(NWEEK).mean().shift(1).values * base
    # ciągłość od otwarcia do wejścia: bez kolejnej dziury w notowaniach
    span_ok = (ts[e] - ts[o]) <= int(opoz) * 60000 + HOLE_MS
    with np.errstate(invalid="ignore"):
        ev = (np.abs(gap) >= float(k) * usual) & (gap != 0) & span_ok
    e, gap = e[ev], gap[ev]
    ls[e], ss[e] = gap < 0, gap > 0
    sl[e] = float(sl_luka) * np.abs(gap)
    if int(cel):
        tp[e] = np.abs(gap)
    return out
