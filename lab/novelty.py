"""Nowość wyniku: jak bardzo jego dzienne wyniki są NIEpowiązane z tym, co laboratorium już ma.
score = 1 - max(0, najwyższa korelacja z czołówką obu rankingów). 1 = zupełnie nowe źródło zysku, 0 = kopia czegoś znanego.
Korelacja liczona na R rozłożonym na dni trzymania pozycji (TRAIN+VALID)."""
import numpy as np, pandas as pd
from . import config as C, store

_CACHE = {}
TOP_N = 15


def _ref_series(r):
    if r["run_id"] in _CACHE:
        return _CACHE[r["run_id"]]
    from .portfolio import daily_series
    try:
        d = daily_series(r, spread=True)
    except Exception:
        d = None
    _CACHE[r["run_id"]] = d
    return d


def score(t, run_id):
    from .portfolio import spread_R
    me = spread_R(t[t.ets < C.VALID_END])
    if len(me) < 30:
        return dict(score=None, max_corr=None, with_run=None, n_ref=0)
    refs = []
    for lb in (store.leaderboard(), store.leaderboard_nov()):
        refs += [r for r in lb if r.get("verdict") in ("mocny kandydat", "kandydat", "obiecująca") and r["run_id"] != run_id][:TOP_N]
    best, best_id, n = None, None, 0
    for r in refs:
        d = _ref_series(r)
        if d is None or len(d) < 30:
            continue
        j = pd.concat([me, d], axis=1).fillna(0.0)
        if j.std().min() <= 0:
            continue
        c = float(j.corr().iloc[0, 1])
        n += 1
        if best is None or c > best:
            best, best_id = c, r["run_id"]
    if best is None:
        return dict(score=1.0, max_corr=None, with_run=None, n_ref=0)
    return dict(score=round(1 - max(0.0, best), 3), max_corr=round(best, 3), with_run=best_id, n_ref=n)
