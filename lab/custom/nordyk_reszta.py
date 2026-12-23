"""Korona szwedzka względem norweskiej: powrót odchylenia jednego kursu od bliźniaka (pozycja tylko na handlowanym).

EUR/SEK i EUR/NOK to dwie małe waluty skandynawskie, które fundusze makro i banki handlują jednym koszykiem („Scandies”):
obie słabną, gdy na świecie rośnie strach, i obie zyskują przy dobrej koniunkturze w Europie. Odjazd jednej od drugiej to
zwykle lokalny, jednorazowy przepływ (zakupy walut przez Norges Bank dla funduszu naftowego, zabezpieczenia szwedzkich
funduszy emerytalnych, wypowiedź jednego banku centralnego). Część różnicy wynika z ropy (NOK), ale ją w dużej mierze
łapie beta z ostatnich WIN barów.

Reguła jak w ce_reszta i blizniak_reszta (te same funkcje partner_close i residual_z z metal_reszta): z ruchu handlowanego
rynku z n barów odejmujemy część wyjaśnioną ruchem bliźniaka, resztę zamieniamy na z-score. Long, gdy rynek został w tyle
(z < -z0), short, gdy uciekł do przodu (z > z0). Wyjście, gdy reszta wróci do zera, po hold barach albo na SL.

- ref=0: bliźniak (EURSEK <-> EURNOK);
- ref=1: próba kontrolna, partner bez wspólnego czynnika (USDJPY): wynik pokazuje, ile daje zwykły powrót do średniej.

Brak danych partnera = błąd, nie ciche 0 transakcji. Rynek spoza listy (np. BTC w teście zaglądania w przyszłość):
partner zastępczy XAUUSD. Dane partnera są czytane bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np
from .. import engine as E, ind as I
from .metal_reszta import partner_close, residual_z

TFS = ("D", 240)
SPACE = {"n": [3, 5, 10], "z0": [1.5, 2.0, 2.5], "hold": [5, 10], "sl_atr": [2.0, 3.0], "ref": [0]}
PARTNER = {0: {"EURSEK": "EURNOK", "EURNOK": "EURSEK"},
           1: {"EURSEK": "USDJPY", "EURNOK": "USDJPY"}}


def strategy(df, n=5, z0=2.0, hold=10, sl_atr=3.0, ref=0):
    sym, tf = df.attrs.get("sym"), df.attrs.get("tf", "D")
    partner = PARTNER[int(ref)].get(sym, "XAUUSD")
    if not E.available(partner):
        raise RuntimeError(f"brak danych {partner}: test nieważny, zgłosić ponownie pod nowym id")
    z = residual_z(df.c.values.astype(float), partner_close(df, partner, tf), int(n))
    lo, hi = np.nan_to_num(z) < -z0, np.nan_to_num(z) > z0
    return dict(long_sig=lo & ~I.bshift(lo, 1), short_sig=hi & ~I.bshift(hi, 1),
                exit_long=np.nan_to_num(z, nan=-1.0) >= 0, exit_short=np.nan_to_num(z, nan=1.0) <= 0,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=int(hold))
