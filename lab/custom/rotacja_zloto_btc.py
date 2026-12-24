"""Rotacja złoto/BTC z momentum absolutnym, decyzja raz w tygodniu (agent południowy, 2026-12-24; backlog „Do sprawdzenia” nr 3).

Raz w tygodniu (zamknięcie pierwszej świecy dziennej nowego tygodnia) liczymy zwrot handlowanego rynku i zwrot drugiego
rynku z ostatnich `tyg` tygodni (okno kalendarzowe, więc 5 świec tygodniowo na złocie i 7 na BTC nie robi różnicy).
- tryb=0 (rotacja): long tylko, gdy własny zwrot > 0 (momentum absolutne) i jest większy niż zwrot drugiego rynku
  (momentum względne). Inaczej gotówka. Para: XAUUSD <-> BTCUSDT.
- tryb=1 (kontrola): samo momentum absolutne, bez drugiego rynku. Różnica tryb 0 – tryb 1 pokazuje, czy porównanie
  z drugim rynkiem cokolwiek dodaje.
Każdy tydzień to osobna transakcja: wyjście na otwarciu po następnej decyzji, ponowne wejście, jeśli warunek trwa
(uczciwie płacimy koszt co tydzień). Tylko long.

Zaglądanie w przyszłość: doba złota kończy się o innej porze niż doba BTC (i latem inaczej), więc drugi rynek NIE jest
dopasowany po dacie. Bierzemy jego ostatnie zamknięcie, które nastąpiło co najmniej 1 dobę (LAG) przed zamknięciem
naszej świecy (czasy zamknięcia z barów 5m: ts ostatniego baru + 5 min). Zamknięcie starsze niż 5 dób = brak.
Rynek spoza pary (np. w teście zaglądania w przyszłość): partner BTCUSDT, a dla BTC złoto.
Dane drugiego rynku są czytane bez okresu HOLDOUT, więc od 2025-01-01 tryb 0 nie daje sygnałów."""
import numpy as np, pandas as pd
from .. import config as C, engine as E, ind as I

TFS = ("D",)
SPACE = {"tyg": [4, 12, 26], "sl_atr": [3.0, 5.0], "tryb": [0]}
PARTNER = {"XAUUSD": "BTCUSDT", "BTCUSDT": "XAUUSD"}
LAG = C.DAY
STALE = 5 * C.DAY
WEEK = 7 * C.DAY


def close_times(sym, df):
    """Czas zamknięcia (ms UTC) każdej świecy df rynku sym: koniec ostatniego baru 5m."""
    ts5 = E.load(sym)["ts"]
    return ts5[df["last"].values].astype(np.int64) + 5 * 60000


def price_at(ct, c, t):
    """Ostatnie zamknięcie z czasem <= t (NaN, gdy brak albo starsze niż STALE)."""
    j = np.searchsorted(ct, t, side="right") - 1
    ok = (j >= 0) & (t - ct[np.maximum(j, 0)] <= STALE)
    return np.where(ok, c[np.maximum(j, 0)], np.nan)


def mom(ct, c, t, span):
    with np.errstate(invalid="ignore", divide="ignore"):
        return price_at(ct, c, t) / price_at(ct, c, t - span) - 1.0


def week_start(df):
    d = pd.to_datetime(df["date"]).values.astype("datetime64[D]").astype(np.int64)   # dni od 1970-01-01 (czwartek)
    wk = (d + 3) // 7                                                                # tydzień od poniedziałku
    return np.r_[True, wk[1:] != wk[:-1]] if len(wk) else np.zeros(0, bool)


def strategy(df, tyg=12, sl_atr=5.0, tryb=0):
    sym = df.attrs.get("sym")
    K = len(df)
    if K == 0:
        return dict(long_sig=np.zeros(0, bool))
    span = int(tyg) * WEEK
    own_ct = close_times(sym, df)
    c = df.c.values.astype(float)
    m_own = mom(own_ct, c, own_ct, span)
    cond = np.nan_to_num(m_own, nan=-1.0) > 0
    if int(tryb) == 0:
        partner = PARTNER.get(sym, "BTCUSDT" if sym != "BTCUSDT" else "XAUUSD")
        if not E.available(partner):
            raise RuntimeError(f"brak danych {partner}: test nieważny, zgłosić ponownie pod nowym id")
        p = E.bars(partner, "D")
        p_ct = close_times(partner, p)
        m_p = mom(p_ct, p.c.values.astype(float), own_ct - LAG, span)
        cond &= ~np.isnan(m_p) & (np.nan_to_num(m_own, nan=-1.0) > np.nan_to_num(m_p, nan=np.inf))
    wk = week_start(df)
    wk[0] = False
    return dict(long_sig=wk & cond, exit_long=wk, sl=float(sl_atr) * I.atr(df, 14), max_hold_bars=10)
