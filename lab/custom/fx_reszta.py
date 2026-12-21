"""Peso względem randa: powrót odchylenia jednej waluty rynków wschodzących od drugiej (pozycja tylko na handlowanej parze).

USD/MXN i USD/ZAR mają wspólny czynnik (apetyt na ryzyko i transakcje „carry”). Z ruchu handlowanej pary z n barów odejmujemy
część wyjaśnioną ruchem partnera (beta z ostatnich WIN barów, jak w metal_reszta). Resztę zamieniamy na z-score. Long, gdy
kurs został w tyle (z < -z0), short, gdy uciekł do przodu (z > z0). Wyjście, gdy reszta wróci do zera, po hold barach albo na SL.

- ref=0: partner ekonomiczny (USDMXN <-> USDZAR);
- ref=1: próba kontrolna, partner bez wspólnego czynnika ryzyka (EURGBP). Tu reszta to prawie cały ruch kursu, więc wynik
  pokazuje, ile daje zwykły powrót do średniej bez drugiego rynku.

Drugi rynek: bar zamknięty nie później niż bar handlowany (partner_close z metal_reszta). Brak danych partnera = błąd,
nie ciche 0 transakcji. Rynek spoza listy (np. BTC w teście zaglądania w przyszłość): partner zastępczy USDMXN, o ile są dane.
Dane partnera są czytane bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np
from .. import engine as E, ind as I
from .metal_reszta import partner_close, residual_z

TFS = ("D", 240)
SPACE = {"n": [3, 5, 10], "z0": [1.5, 2.0, 2.5], "hold": [5, 10], "sl_atr": [2.0, 3.0], "ref": [0]}
PARTNER = {0: {"USDMXN": "USDZAR", "USDZAR": "USDMXN"}, 1: {"USDMXN": "EURGBP", "USDZAR": "EURGBP"}}


def strategy(df, n=5, z0=2.0, hold=10, sl_atr=3.0, ref=0):
    sym, tf = df.attrs.get("sym"), df.attrs.get("tf", "D")
    partner = PARTNER[int(ref)].get(sym, "USDMXN")
    if not E.available(partner):
        raise RuntimeError(f"brak danych {partner}: test nieważny, zgłosić ponownie pod nowym id")
    z = residual_z(df.c.values.astype(float), partner_close(df, partner, tf), int(n))
    lo, hi = np.nan_to_num(z) < -z0, np.nan_to_num(z) > z0
    return dict(long_sig=lo & ~I.bshift(lo, 1), short_sig=hi & ~I.bshift(hi, 1),
                exit_long=np.nan_to_num(z, nan=-1.0) >= 0, exit_short=np.nan_to_num(z, nan=1.0) <= 0,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=int(hold))
