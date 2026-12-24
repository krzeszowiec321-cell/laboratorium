"""Waluta nadgania złoto: kurs, który nie zdążył zareagować na duży ruch złota (1D).

Australia jest jednym z największych producentów złota, więc dolar australijski zwykle rośnie razem z ceną złota (Chen,
Rogoff, "Commodity currencies", J. Int. Econ. 2003). Gdy złoto mocno ruszyło w ciągu n sesji, a kurs przeszedł mniej niż
połowę drogi wynikającej ze zwykłej zależności, gramy w stronę brakującego ruchu. Reguła jak w waluta_ropa (ten sam kod
sygnału), tylko partnerem jest XAUUSD zamiast WTIUSD.

- n: długość ruchu w sesjach; z0: próg ruchu złota w typowych ruchach tej długości; hold: wyjście po tylu sesjach albo na SL.
Zależność (beta, korelacja) liczona z sesji zakończonych przed ruchem; słabsza niż KOR = brak sygnału. Złoto i waluty mają
dobę kończącą się o 17:00 w Nowym Jorku; brany jest bar dzienny złota z tej samej lub wcześniejszej daty.
Złoto jest czytane bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
from .. import engine as E, ind as I
from .metal_reszta import partner_close
from .waluta_ropa import signals

TFS = ("D",)
SPACE = {"n": [1, 2, 3], "z0": [0.5, 1.0, 1.5], "hold": [2, 5, 10], "sl_atr": [2.0, 4.0]}


def strategy(df, n=2, z0=1.5, hold=5, sl_atr=4.0):
    sl = float(sl_atr) * I.atr(df, 14)
    if not E.available("XAUUSD"):       # błąd zamiast cichych 0 transakcji
        raise RuntimeError("brak danych XAUUSD: test nieważny, zgłosić ponownie pod nowym id")
    up, dn = signals(df.c.values.astype(float), partner_close(df, "XAUUSD", df.attrs.get("tf", "D")), int(n), z0)
    return dict(long_sig=up, short_sig=dn, sl=sl, max_hold_bars=int(hold))
