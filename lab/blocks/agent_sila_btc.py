"""Filtr siły względnej wobec BTC (agent południowy, 2026-12-16).

Porównuje zwrot handlowanej monety ze zwrotem BTC między zamknięciami DOKŁADNIE tych samych barów (dopasowanie po czasie,
nigdy po indeksie). Gdy BTC nie ma baru o tym samym czasie, filtr nie daje zgody na wejście.

- Na samym BTC różnica zwrotów jest zawsze zerowa, więc filtr nie wpuszcza żadnej transakcji (BTC jako rynek kontrolny
  dla altcoina po prostu odpada z c6). Dlatego auto=False: generator traciłby próby na przebiegi BTC bez transakcji.
- BTC jest czytany bez okresu HOLDOUT, więc od 2025-01-01 filtr nie wpuszcza transakcji (także w teście w przód)."""
import numpy as np
from .. import config as C, engine as E
from . import block
from .extra import bar_ms

REF = "BTCUSDT"


def ref_close(df, ref=REF):
    """Zamknięcie baru `ref` o tym samym czasie co bar df (NaN, gdy takiego baru nie ma)."""
    ts = df.ts.values.astype(np.int64)
    step = bar_ms(df)
    if not len(ts) or not E.available(ref):
        return np.full(len(ts), np.nan)
    if step == C.DAY:             # doba UTC: pierwszy bar 5m dnia może się różnić między monetami
        p, key = E.bars(ref, "D"), ts // C.DAY
        pk = p.ts.values.astype(np.int64) // C.DAY
    else:                         # ta sama siatka barów, także po przesunięciu o pół interwału (testy pogłębione)
        p, key = E.bars(ref, step // 60000, offset_min=int(-ts[0] % step) // 60000), ts
        pk = p.ts.values.astype(np.int64)
    j = np.minimum(np.searchsorted(pk, key), len(pk) - 1)
    return np.where(pk[j] == key, p.c.values[j], np.nan)


def rel_return(c, r, n):
    """Zwrot monety minus zwrot BTC z n ostatnich barów; pierwsze n barów = NaN."""
    out = np.full(len(c), np.nan)
    if len(c) > n:
        out[n:] = c[n:] / c[:-n] - r[n:] / r[:-n]
    return out


@block("rel_strength_btc", "filter", {"n": [10, 20, 50, 100]},
       "Siła wobec BTC: long tylko, gdy moneta w ostatnich n barach zyskała więcej niż BTC, short tylko, gdy wypadła "
       "gorzej niż BTC.", groups=("crypto",), tags=("trend",), auto=False)
def rel_strength_btc(df, n=20):
    d = rel_return(df.c.values.astype(float), ref_close(df), int(n))
    return d > 0, d < 0           # NaN daje False w obie strony
