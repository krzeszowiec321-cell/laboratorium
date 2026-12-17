"""Pary krypto-krypto: odbicie ETH lub BNB względem BTC po panice na całym rynku (1h i 4h, tylko long).

Panika: w ostatnich 24 h BTC spadł o co najmniej kb, a para o co najmniej kp typowych ruchów dobowych (odchylenie z 60 dób,
liczone do początku spadku). Wejście na pierwszym barze, który zamyka się wyżej niż poprzedni, o ile panika trwała na
poprzednim barze. Wyjście po `godz` godzinach albo na SL.
BTC jest dopasowany po czasie baru i czytany bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np, pandas as pd
from .. import ind as I
from ..blocks.agent_sila_btc import ref_close
from ..blocks.extra import bar_ms

TFS = (240, 60)
SPACE = {"kb": [1.0, 1.5], "kp": [0.5, 1.0, 1.5], "godz": [24, 72, 120], "sl_atr": [2.0, 4.0]}
H = 3600_000


def z24(c, m):
    """Ruch z m barów w typowych ruchach tej długości (60 dób zakończonych przed tym ruchem)."""
    r = pd.Series(np.log(c))
    sd = r.diff().rolling(60 * m, min_periods=30 * m).std().shift(m) * np.sqrt(m)
    return (r.diff(m) / sd).values


def strategy(df, kb=1.0, kp=1.0, godz=72, sl_atr=4.0):
    n, step = len(df), bar_ms(df)
    m, c = max(1, 24 * H // step), df.c.values.astype(float)
    with np.errstate(invalid="ignore"):
        panic = (z24(ref_close(df), m) <= -float(kb)) & (z24(c, m) <= -float(kp))
        up = np.r_[False, c[1:] > c[:-1]]
    return dict(long_sig=up & np.r_[False, panic[:-1]], short_sig=np.zeros(n, bool), sl=float(sl_atr) * I.atr(df, 14),
                max_hold_bars=max(1, int(godz) * H // step))
