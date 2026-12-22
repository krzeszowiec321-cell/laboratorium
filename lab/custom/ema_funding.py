"""Perełka z GitHuba nr 1 (btc-strategy-lab): długa średnia EMA z filtrem fundingu, tylko long.
Wejście: zamknięcie przebija EMA(n) w górę (poprzednie zamknięcie było nie wyżej niż EMA). Wyjście: zamknięcie spada
o więcej niż `spad` pod EMA. Filtr (fund=1): bez nowych wejść, gdy ostatnia stawka fundingu znana na zamknięciu baru
leży w górnej części swojego zakresu z ostatnich 180 dni (pozycja w zakresie min–max powyżej `gora`; autor: górne 45%,
czyli gora=0,55). Gdy fundingu jeszcze nie ma (Binance od 2020) albo ostatni print jest starszy niż doba: brak=1
przepuszcza wejście (filtr wyłączony), brak=0 blokuje. fund=0 to próba kontrolna: ta sama reguła bez filtru.
Stop awaryjny: odległość do poziomu wyjścia (EMA·(1−spad)) plus 1 ATR, nie mniej niż 1 ATR; R liczymy od niego."""
import numpy as np
from .. import ind as I
from .. import config as C
from ..blocks.extra import load_funding, bar_ms, FUNDING_MAX_AGE

TFS = (60, 240)
SPACE = {"n": [300, 600, 900], "spad": [0.01, 0.02, 0.03], "gora": [0.55], "fund": [1], "brak": [1]}
OKNO_DNI = 180


def funding_pozycja(df, dni=OKNO_DNI):
    """Pozycja ostatniej znanej stawki fundingu w jej zakresie min–max z `dni` dni (0..1), NaN gdy brak aktualnego printu.
    Zakres liczony po printach z czasem <= czas printu, więc bez zaglądania w przyszłość."""
    sym = df.attrs.get("sym", "BTCUSDT")
    fts, rate = load_funding(sym)
    out = np.full(len(df), np.nan)
    if not len(fts):
        return out
    lo_i = np.searchsorted(fts, fts - dni * C.DAY, side="left")      # pierwszy print w oknie [t-dni, t]
    pmin = np.empty(len(fts)); pmax = np.empty(len(fts))
    for j in range(len(fts)):                                       # ok. 10 tys. printów, pętla wystarcza
        w = rate[lo_i[j]:j + 1]
        pmin[j], pmax[j] = w.min(), w.max()
    with np.errstate(divide="ignore", invalid="ignore"):
        pos = np.where(pmax > pmin, (rate - pmin) / (pmax - pmin), 0.5)
    close = df.ts.values.astype(np.int64) + bar_ms(df)
    idx = np.searchsorted(fts, close, side="right") - 1
    ok = idx >= 0
    ok[ok] = (close[ok] - fts[idx[ok]]) <= FUNDING_MAX_AGE
    out[ok] = pos[idx[ok]]
    return out


def strategy(df, n=600, spad=0.02, gora=0.55, fund=1, brak=1):
    c = df.c.values.astype(float)
    e = I.ema(c, int(n))
    warm = np.arange(len(c)) >= int(n)
    pe, pc = I.shift(e, 1), I.shift(c, 1)
    cross = warm & (c > e) & (np.nan_to_num(pc, nan=np.inf) <= np.nan_to_num(pe, nan=-np.inf))
    if int(fund):
        try:
            pos = funding_pozycja(df)
        except FileNotFoundError as ex:
            raise RuntimeError(f"brak danych o fundingu: {ex}")
        known = ~np.isnan(pos)
        allow = np.where(known, np.nan_to_num(pos, nan=1.0) <= float(gora), bool(int(brak)))
        cross = cross & allow
    exit_l = warm & (c < e * (1.0 - float(spad)))
    a = I.atr(df, 14)
    sl = np.maximum(c - e * (1.0 - float(spad)) + a, a)
    return dict(long_sig=cross, short_sig=np.zeros(len(c), bool), exit_long=exit_l, sl=sl)
