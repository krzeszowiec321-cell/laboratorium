"""Jen po panice na akcjach: long USD/JPY po gwałtownym umocnieniu jena, ale tylko gdy w tym samym czasie spadał US500.

Mechanizm: gdy na giełdach w USA robi się nerwowo, fundusze i japońscy inwestorzy indywidualni zamykają pozycje „carry”
(pożyczony jen zamieniony na wyżej oprocentowane waluty). To zamykanie jest wymuszone (stop-lossy, wezwania do dopłaty),
więc jen umacnia się mocniej, niż uzasadnia sama wiadomość. Po wygaśnięciu przymusowej sprzedaży różnica stóp znów
działa na korzyść dolara i część ruchu wraca. Traci ten, kto musiał zamknąć pozycję w najgorszym momencie.

Reguła (tylko long, bary zamknięte):
- zj = z-score zmiany USD/JPY z n barów (okno WIN); warunek zj < -z0 (jen mocno zyskał);
- zs = z-score zmiany US500 z n barów; warunek zs < -q (akcje w tym samym czasie spadały);
- ref=1: próba kontrolna bez warunku na akcje (zwykły powrót po mocnym jenie);
- wyjście, gdy zj wróci do zera, po hold barach albo na SL (sl_atr x ATR 14).

Brak danych US500 = błąd. Rynek inny niż USDJPY (np. BTC w teście zaglądania w przyszłość): partner zastępczy XAUUSD.
Dane partnera są czytane bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np
from .. import engine as E, ind as I
from .metal_reszta import partner_close, WIN

TFS = ("D", 240)
SPACE = {"n": [2, 3, 5], "z0": [1.5, 2.0], "q": [0.5, 1.0], "hold": [5, 10], "sl_atr": [2.0, 3.0], "ref": [0]}


def strategy(df, n=3, z0=2.0, q=1.0, hold=10, sl_atr=3.0, ref=0):
    sym, tf = df.attrs.get("sym"), df.attrs.get("tf", "D")
    partner = "US500" if sym == "USDJPY" else "XAUUSD"
    if not E.available(partner):
        raise RuntimeError(f"brak danych {partner}: test nieważny, zgłosić ponownie pod nowym id")
    zj = I.zscore(I.roc(df.c.values.astype(float), int(n)), WIN)
    zs = I.zscore(I.roc(partner_close(df, partner, tf), int(n)), WIN)
    lo = np.nan_to_num(zj) < -float(z0)
    if not int(ref):
        lo &= np.nan_to_num(zs) < -float(q)
    none = np.zeros(len(df), bool)
    return dict(long_sig=lo & ~I.bshift(lo, 1), short_sig=none,
                exit_long=np.nan_to_num(zj, nan=-1.0) >= 0, exit_short=none,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=int(hold))
