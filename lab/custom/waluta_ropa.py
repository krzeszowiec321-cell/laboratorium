"""Waluta nadgania ropę: kurs, który nie zdążył zareagować na duży ruch ropy WTI (1D).

Waluta kraju, który żyje z eksportu ropy, powinna iść za jej ceną. Gdy ropa mocno ruszyła w ciągu n sesji, a kurs przeszedł
mniej niż połowę drogi wynikającej ze zwykłej zależności, gramy w stronę brakującego ruchu. Pomysł: Ferraro, Rogoff, Rossi,
"Can Oil Prices Forecast Exchange Rates?" (NBER 17998). Próg i warunek połowy drogi to nasze uproszczenie, nie reguła autorów.

- n: długość ruchu w sesjach; z0: próg ruchu ropy w typowych ruchach tej długości (odchylenie z WIN sesji przed ruchem);
- hold: wyjście po tylu sesjach albo na SL.
Zależność (beta, korelacja) jest liczona z WIN sesji zakończonych przed ruchem. Słabsza niż KOR = brak sygnału, a kierunek
wynika z jej znaku. Ropa: bar dzienny z tej samej lub wcześniejszej daty (obie doby kończą się o 16:55 w Nowym Jorku).
Ropa jest czytana bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np, pandas as pd
from .. import engine as E, ind as I
from .metal_reszta import partner_close

TFS = ("D",)
SPACE = {"n": [1, 2, 3], "z0": [0.5, 1.0, 1.5], "hold": [2, 5, 10], "sl_atr": [2.0, 4.0]}
WIN, KOR = 120, 0.2


def signals(c, oil, n, z0):
    x, y = pd.Series(np.log(c)), pd.Series(np.log(oil))
    dx, dy = x.diff(), y.diff()
    rho = dx.rolling(WIN).corr(dy).shift(n)
    sy = dy.rolling(WIN).std().shift(n)
    need = rho * dx.rolling(WIN).std().shift(n) / sy * y.diff(n)            # ruch kursu wynikający z ruchu ropy
    sgn = np.sign(need)
    ev = (rho.abs() >= KOR) & ((y.diff(n) / (sy * np.sqrt(n))).abs() >= float(z0)) & (x.diff(n) * sgn < 0.5 * need.abs())
    return (ev & (sgn > 0)).values, (ev & (sgn < 0)).values


def strategy(df, n=2, z0=1.5, hold=5, sl_atr=4.0):
    none = np.zeros(len(df), bool)
    sl = float(sl_atr) * I.atr(df, 14)
    if not E.available("WTIUSD"):                                           # bez ropy nie ma sygnałów
        return dict(long_sig=none, short_sig=none.copy(), sl=sl, max_hold_bars=int(hold))
    up, dn = signals(df.c.values.astype(float), partner_close(df, "WTIUSD", df.attrs.get("tf", "D")), int(n), z0)
    return dict(long_sig=up, short_sig=dn, sl=sl, max_hold_bars=int(hold))
