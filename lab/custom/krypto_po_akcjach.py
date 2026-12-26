"""Krypto po wyprzedaży akcji: long na BTC/ETH, gdy spadły razem z gwałtownym spadkiem US100 (wymuszona sprzedaż).

Mechanizm (Brunnermeier, Pedersen 2009, „Market Liquidity and Funding Liquidity”; Nagel 2012, „Evaporating Liquidity”):
gdy akcje gwałtownie tanieją, inwestorzy z lewarem dostają wezwania do dopłaty i sprzedają to, co da się sprzedać od
razu, także krypto. Ta sprzedaż nie wynika z wiadomości o samym krypto, więc cena powinna częściej wracać w ciągu kilku
świec, a ten, kto kupuje od zmuszonych do sprzedaży, dostaje premię za płynność.

Reguła (tylko long, bary zamknięte):
- zo = z-score zmiany własnej z n barów, zp = to samo dla US100 (okno WIN barów, świece tego samego interwału);
- zp jest brany z ostatniej świecy US100 zamkniętej nie później niż nasza świeca (wyrównanie po czasie zamknięcia,
  nigdy po indeksie); starszy niż STALE[tf] = brak (weekend przerywa stan na 4h);
- ref=0: wejście, gdy zo < -z1 i jednocześnie zp < -z0 (krypto spadło razem z wyprzedażą akcji);
- ref=1: próba kontrolna — ten sam spadek krypto (zo < -z1), ale akcje spokojne albo rosną (zp > -0,5). Jeśli
  kontrola zarabia tyle samo, to zwykły powrót po spadku krypto, a nie efekt wymuszonej sprzedaży;
- sygnał tylko w pierwszym barze stanu; wyjście po hold barach albo na SL (sl_atr x ATR 14).

Brak danych US100 = błąd. Dla samego US100 partnerem jest US500 (żeby test zaglądania w przyszłość miał sens).
Dane partnera są czytane bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np
from .. import config as C, engine as E, ind as I
from .rotacja_zloto_btc import close_times

TFS = ("D", 240)
SPACE = {"n": [1, 3], "z0": [1.5, 2.0], "z1": [1.0], "hold": [3, 6, 12], "sl_atr": [3.0], "ref": [0]}
WIN = 250
STALE = {"D": 4 * C.DAY, 240: C.DAY}
CALM = -0.5


def partner_z(sym, df, tf, n, partner="US100"):
    """z-score zmiany partnera z n barów, przypisany do świec df po czasie zamknięcia (tylko świece już zamknięte)."""
    p = E.bars(partner, tf)
    zp = I.zscore(I.roc(p.c.values.astype(float), int(n)), WIN)
    p_ct, own_ct = close_times(partner, p), close_times(sym, df)
    j = np.searchsorted(p_ct, own_ct, side="right") - 1
    ok = (j >= 0) & (own_ct - p_ct[np.maximum(j, 0)] <= STALE.get(tf, C.DAY))
    return np.where(ok, zp[np.maximum(j, 0)], np.nan)


def strategy(df, n=1, z0=2.0, z1=1.0, hold=6, sl_atr=3.0, ref=0):
    sym, tf = df.attrs.get("sym"), df.attrs.get("tf", "D")
    partner = "US500" if sym == "US100" else "US100"
    if not E.available(partner):
        raise RuntimeError(f"brak danych {partner}: test nieważny, zgłosić ponownie pod nowym id")
    zp = partner_z(sym, df, tf, n, partner)
    zo = np.nan_to_num(I.zscore(I.roc(df.c.values.astype(float), int(n)), WIN), nan=0.0)
    own_drop = zo < -float(z1)
    if int(ref):
        lo = own_drop & np.isfinite(zp) & (np.nan_to_num(zp, nan=0.0) > CALM)
    else:
        lo = own_drop & (np.nan_to_num(zp, nan=0.0) < -float(z0))
    none = np.zeros(len(df), bool)
    return dict(long_sig=lo & ~I.bshift(lo, 1), short_sig=none, exit_long=none, exit_short=none,
                sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=int(hold))
