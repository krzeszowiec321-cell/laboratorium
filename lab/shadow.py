"""Test w przód (shadow): finaliści po zaliczonym HOLDOUT są liczeni na zupełnie nowych danych, od dnia zamrożenia.
To jedyny test, którego nie da się dopasować — rozstrzyga, czy strategia trafia do bota.
Uruchamiane codziennie po aktualizacji danych: LAB_HOLDOUT=1 python -m lab.shadow
"""
import os
import numpy as np, pandas as pd
from . import config as C, engine as E, store
from .holdout import FIN, find_spec, strategy_trades, summarize, TFMAP

SHADOW = os.path.join(C.RESULTS, "shadow.json")


def main():
    if os.environ.get("LAB_HOLDOUT") != "1":
        raise SystemExit("Test w przód wymaga LAB_HOLDOUT=1.")
    fin = store.load(FIN, [])
    tracked = {f.get("run_id") for f in fin}
    # obserwacja: każdy mocny kandydat od chwili odkrycia (zegar na nowych danych startuje od razu, HOLDOUT nietknięty)
    obs = []
    for r in store.leaderboard() + store.leaderboard_nov():
        if r.get("verdict") == "mocny kandydat" and r["run_id"] not in tracked and r.get("best"):
            obs.append(dict(strategy_hash=r.get("strategy_hash"), run_id=r["run_id"], title=r["title"] + " (obserwacja)",
                            market=r["market"], tf=r["tf"], params=r["best"]["params"], spec_id=r["spec_id"],
                            status="w teście w przód", shadow_from=r["finished"], kind="obserwacja",
                            holdout={"mexc_Rtr": ((r.get("checks") or {}).get("mexc") or {}).get("valid")}))
    obs = obs[:20]
    out = []
    from .holdout import find_run
    for f in fin + obs:
        if f.get("status") not in ("w teście w przód",) or not f.get("shadow_from"):
            continue
        if f.get("kind") != "obserwacja" and store.nieaktualny(find_run(f["run_id"]) or {}):
            continue                                     # finalista policzony na starszej wersji danych
        s = find_spec(f["spec_id"])
        if s is None or not E.available(f["market"]):
            continue
        since = pd.Timestamp(f["shadow_from"]).tz_localize(None) if pd.Timestamp(f["shadow_from"]).tzinfo else pd.Timestamp(f["shadow_from"])
        since_ms = since.value // 10**6
        t = strategy_trades(s, f["market"], TFMAP[f["tf"]], f["params"], **C.koszt_wykonania(f["market"]))
        sh = t[t.ets >= since_ms]
        closed = sh[sh.why != 6]
        open_ = sh[sh.why == 6]
        st = summarize(closed)
        trades = [dict(ets=pd.Timestamp(r.ets, unit="ms").isoformat() + "Z", xts=pd.Timestamp(r.xts, unit="ms").isoformat() + "Z",
                       side=int(r.side), R=round(float(r.R), 3)) for r in closed.itertuples()]
        op = None
        if len(open_):
            r = open_.iloc[-1]
            op = dict(side=int(r.side), ets=pd.Timestamp(r.ets, unit="ms").isoformat() + "Z", ep=float(r.ep))
        out.append(dict(strategy_hash=f["strategy_hash"], kind=f.get("kind", "finalista"), run_id=f.get("run_id"),
                        title=f["title"], market=f["market"], tf=f["tf"],
                        since=f["shadow_from"], n=st["n"], sumR=st["sumR"], Rtr=st["Rtr"],
                        expected_Rtr=(f.get("holdout") or {}).get("mexc_Rtr"), trades=trades[-200:], open=op,
                        updated=store.now()))
    store.dump(SHADOW, out, indent=1)
    print(f"test w przód: {len(out)} strategii")


if __name__ == "__main__":
    main()
