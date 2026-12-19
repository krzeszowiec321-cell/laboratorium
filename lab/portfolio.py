"""Portfel: łączy najlepsze, słabo skorelowane strategie z rankingu i szacuje wynik miesięczny przy obsunięciu 20%.
UWAGA: to szacunek W PRÓBIE (TRAIN+VALID). Ranking jest wybrany spośród wielu prób, więc rzeczywistość będzie gorsza.
"""
import json
import numpy as np, pandas as pd
from . import config as C, engine as E, spec as SP, compose, store
from .holdout import find_spec, TFMAP

PF = __import__("os").path.join(C.RESULTS, "portfolio.json")
MAX_MEMBERS = 8
MAX_CORR = 0.5


def spread_R(t):
    """R rozłożone równo na dni trzymania pozycji (przybliżenie wyceny dziennej) — do korelacji między strategiami."""
    if len(t) == 0:
        return pd.Series(dtype=float)
    e = pd.to_datetime(t.ets, unit="ms").dt.floor("D").values
    x = pd.to_datetime(t.xts, unit="ms").dt.floor("D").values
    d0 = e.min()
    days = pd.date_range(d0, x.max(), freq="D")
    acc = np.zeros(len(days))
    ei = ((e - d0) / np.timedelta64(1, "D")).astype(int)
    xi = ((x - d0) / np.timedelta64(1, "D")).astype(int)
    for a, b, r in zip(ei, xi, t.R.values):
        acc[a:b + 1] += r / (b - a + 1)
    return pd.Series(acc, index=days)


def daily_series(r, spread=False):
    s = find_spec(r["spec_id"])
    if s is None or not E.available(r["market"]):
        return None
    tf = TFMAP[r["tf"]]
    df = E.bars(r["market"], tf)
    kw = compose.build(df, s, r["best"]["params"])
    t = E.run(r["market"], tf, b=E.load(r["market"], **C.koszt_wykonania(r["market"])), bars_df=df, **kw)
    t = t[t.ets < C.VALID_END]
    return spread_R(t) if spread else E.daily_R(t)


def build():
    lb = [r for r in store.leaderboard() + store.leaderboard_nov() if r.get("verdict") in ("mocny kandydat", "kandydat")]
    lb.sort(key=lambda r: (r["verdict"] == "mocny kandydat", r["best"].get("score") or 0), reverse=True)
    chosen, series, spreads, groups = [], {}, {}, set()
    for r in lb:
        g = (r["market"], r["tf"], r["structure"].split(" ")[0])
        if g in groups:
            continue
        d = daily_series(r)
        if d is None or len(d) < 30:
            continue
        dsp = daily_series(r, spread=True)
        ok = True
        cmax = 0.0
        for k, d2 in spreads.items():
            j = pd.concat([dsp, d2], axis=1).fillna(0.0)
            c = float(j.corr().iloc[0, 1]) if j.std().min() > 0 else 0.0
            cmax = max(cmax, c)
            if c > MAX_CORR:
                ok = False
                break
        if not ok:
            continue
        series[r["run_id"]] = d
        spreads[r["run_id"]] = dsp
        groups.add(g)
        chosen.append((r, cmax))
        if len(chosen) >= MAX_MEMBERS:
            break
    if not chosen:
        store.dump(PF, {})
        return {}
    M = pd.DataFrame(series).sort_index()
    full = pd.date_range(M.index.min(), M.index.max(), freq="D")
    M = M.reindex(full).fillna(0.0)
    tot = M.sum(1).values                      # suma R na dzień przy 1 jednostce ryzyka na strategię
    cum = np.cumsum(tot)
    dd_R = float(np.max(np.maximum.accumulate(np.r_[0, cum]) - np.r_[0, cum]))
    risk = min(C.TARGET_DD / max(dd_R, 1.0), 0.05)
    pct = tot * risk * 100
    mon = pd.Series(pct, index=full).resample("ME").sum()
    eq = pd.Series(np.cumsum(pct), index=full).resample("ME").last()
    S = pd.DataFrame(spreads).sort_index().fillna(0.0)
    corr = S.corr().round(2).fillna(0.0).values.tolist()
    out = dict(updated=store.now(), risk_budget_dd=C.TARGET_DD,
               note="Szacunek w próbie (TRAIN+VALID, koszty MEXC), bez procentu składanego. To nie jest prognoza: "
                    "strategie wybrano spośród wielu prób, więc w przyszłości wynik będzie zwykle wyraźnie słabszy.",
               members=[dict(run_id=r["run_id"], title=r["title"], market=r["market"], tf=r["tf"], verdict=r["verdict"],
                             weight_risk_pct=round(100 * risk, 2), Rtr=r["best"].get("tv_Rtr"), corr_max=round(c, 2))
                        for r, c in chosen],
               est=dict(monthly_pct=round(float(mon.mean()), 2), max_dd_pct=round(100 * C.TARGET_DD, 1),
                        sharpe_ann=round(float(pct.mean() / pct.std() * np.sqrt(365)), 2) if pct.std() > 0 else None,
                        worst_month_pct=round(float(mon.min()), 2), pos_months_frac=round(float((mon > 0).mean()), 2),
                        risk_per_trade_pct=round(100 * risk, 2)),
               corr=corr, equity=[[k.strftime("%Y-%m"), round(float(v), 1)] for k, v in eq.items()])
    store.dump(PF, out, indent=1)
    return out


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=1)[:2000])
