"""Złoto jako bezpieczna przystań: long na złocie (i srebrze) po gwałtownym spadku US500.

Mechanizm (Baur, Lucey 2010, „Is Gold a Hedge or a Safe Haven?”; Baur, McDermott 2010): przy skrajnych spadkach akcji
inwestorzy przenoszą pieniądze do złota, a ten przepływ (fundusze ETF, banki centralne, zabezpieczenia portfeli) trwa
kilka dni po samym szoku. Autorzy widzą efekt przez ok. 15 sesji, potem złoto oddaje część zysku. Traci ten, kto
sprzedaje złoto po pierwszym ruchu, myśląc, że ucieczka już się skończyła.

Reguła (tylko long, bary zamknięte):
- zs = z-score zmiany US500 z n barów (okno WIN barów US500), liczony na świecach US500 tego samego interwału;
- dla każdej świecy złota bierzemy ostatnią wartość zs ze świecy US500 zamkniętej nie później niż nasza świeca
  (czasy zamknięcia z barów 5m, wyrównanie po czasie, nigdy po indeksie); starsza niż 4 doby = brak;
- ref=0: wejście, gdy zs spadnie poniżej -z0 (pierwszy bar takiego stanu);
- ref=1: próba kontrolna — wejście po równie silnym WZROŚCIE akcji (zs > +z0). Jeśli działa tak samo, to nie jest
  ucieczka do bezpiecznej przystani, tylko zwykły trend złota;
- wyjście po hold barach albo na SL (sl_atr x ATR 14).

Brak danych US500 = błąd. Dla samego US500 partnerem jest US100 (żeby test zaglądania w przyszłość miał sens).
Dane partnera są czytane bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np
from .. import config as C, engine as E, ind as I
from .rotacja_zloto_btc import close_times

TFS = ("D", 240)
SPACE = {"n": [1, 3], "z0": [1.5, 2.0], "hold": [5, 10, 15], "sl_atr": [3.0], "ref": [0]}
WIN = 250
STALE = 4 * C.DAY


def partner_z(sym, df, tf, n, partner="US500"):
    """z-score zmiany partnera z n barów, przypisany do świec df po czasie zamknięcia (tylko świece już zamknięte)."""
    p = E.bars(partner, tf)
    zp = I.zscore(I.roc(p.c.values.astype(float), int(n)), WIN)
    p_ct, own_ct = close_times(partner, p), close_times(sym, df)
    j = np.searchsorted(p_ct, own_ct, side="right") - 1
    ok = (j >= 0) & (own_ct - p_ct[np.maximum(j, 0)] <= STALE)
    return np.where(ok, zp[np.maximum(j, 0)], np.nan)


def strategy(df, n=1, z0=2.0, hold=10, sl_atr=3.0, ref=0):
    sym, tf = df.attrs.get("sym"), df.attrs.get("tf", "D")
    partner = "US100" if sym == "US500" else "US500"
    if not E.available(partner):
        raise RuntimeError(f"brak danych {partner}: test nieważny, zgłosić ponownie pod nowym id")
    zs = partner_z(sym, df, tf, n, partner)
    if int(ref):
        lo = np.nan_to_num(zs, nan=0.0) > float(z0)
    else:
        lo = np.nan_to_num(zs, nan=0.0) < -float(z0)
    none = np.zeros(len(df), bool)
    return dict(long_sig=lo & ~I.bshift(lo, 1), short_sig=none, exit_long=none, exit_short=none,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=int(hold))
