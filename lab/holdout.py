"""HOLDOUT (dane od 2025-01-01): jednorazowy test finalisty. Uruchamiany WYŁĄCZNIE ręcznie (workflow "holdout")
po decyzji człowieka. Ta sama strategia (odcisk struktury + parametrów) nigdy nie jest liczona drugi raz.

Reguła zaliczenia (ustalona z góry, 2026-12-14):
- co najmniej 10 transakcji w HOLDOUT,
- średni wynik na transakcję przy kosztach MEXC > 0,
- statystyka t >= 1,0 (słaby próg, bo okres jest krótki — dalej rozstrzyga test w przód na nowych danych).

Propozycje finalistów: pliki finalists/*.yaml z polami run_id, reason, proposed_by (agenci lub człowiek).
Użycie: LAB_HOLDOUT=1 python -m lab.holdout --run-id "<spec_id>|<rynek>|<interwał>"   albo   --all-proposed
"""
import argparse, glob, json, math, os, sys
import numpy as np, pandas as pd
import yaml
from . import config as C, engine as E, protocol as P, spec as SP, compose, store

FIN = os.path.join(C.RESULTS, "finalists.json")
HLOG = os.path.join(C.RESULTS, "holdout_log.jsonl")
TFMAP = C.TF_FROM_LABEL


def find_run(run_id):
    best = None
    for r in store.all_runs():
        if r.get("run_id") == run_id:
            best = r
    return best


def find_spec(spec_id):
    specs, _ = SP.load_queue()
    for s in specs:
        if s["id"] == spec_id:
            return s
    return None


def proposals():
    out = []
    for p in sorted(glob.glob(os.path.join(C.ROOT, "finalists", "*.yaml"))):
        try:
            with open(p, encoding="utf-8") as f:
                d = yaml.safe_load(f) or {}
            for x in (d if isinstance(d, list) else [d]):
                if x.get("run_id"):
                    x["_file"] = os.path.relpath(p, C.ROOT)
                    out.append(x)
        except Exception as e:
            print(f"pomijam {p}: {e}")
    return out


def holdout_done():
    done = {}
    if os.path.exists(HLOG):
        with open(HLOG, encoding="utf-8") as f:
            for ln in f:
                try:
                    d = json.loads(ln)
                    done[d["strategy_hash"]] = d
                except Exception:
                    pass
    return done


def strategy_trades(s, sym, tf, params, cost=None, stress=1.0):
    df = E.bars(sym, tf, allow_holdout=True)
    b = E.load(sym, allow_holdout=True, cost=cost, stress=stress)
    kw = compose.build(df, s, params)
    return E.run(sym, tf, b=b, bars_df=df, allow_holdout=True, **kw)


def summarize(t):
    if len(t) == 0:
        return dict(n=0, Rtr=None, sumR=0.0, t=None)
    r = t.R.values
    tt = float(r.mean() / (r.std(ddof=1) / math.sqrt(len(r)))) if len(r) > 2 and r.std() > 0 else None
    return dict(n=int(len(r)), Rtr=float(r.mean()), sumR=float(r.sum()), t=tt, wr=float((r > 0).mean()))


def run_holdout(run_id, proposed=None):
    rec = find_run(run_id)
    if rec is None:
        raise SystemExit(f"Nie znam przebiegu {run_id}")
    if rec["verdict"] not in ("kandydat", "mocny kandydat", "obiecująca"):
        raise SystemExit(f"{run_id} ma werdykt '{rec['verdict']}' — HOLDOUT tylko dla kandydatów (wyjątkowo: obiecujących).")
    s = find_spec(rec["spec_id"])
    if s is None:
        raise SystemExit(f"Nie znalazłem hipotezy {rec['spec_id']} w queue/")
    sym, tf = rec["market"], TFMAP[rec["tf"]]
    params = rec["best"]["params"]
    h = SP.strategy_hash(s, sym, tf, params)
    done = holdout_done()
    if h in done:
        print(f"HOLDOUT tej strategii już był ({done[h]['ran_at']}) — nie liczę ponownie.")
        return done[h]
    t = strategy_trades(s, sym, tf, params)
    tm = strategy_trades(s, sym, tf, params, **C.koszt_wykonania(sym))
    ho = t[t.ets >= C.VALID_END]
    hm = tm[tm.ets >= C.VALID_END]
    base, mexc = summarize(ho), summarize(hm)
    yr = pd.to_datetime(hm.ets, unit="ms").dt.year.values if len(hm) else []
    yearly = {int(k): round(float(v), 2) for k, v in hm.groupby(yr).R.sum().items()} if len(hm) else {}
    m = pd.to_datetime(hm.xts, unit="ms").dt.to_period("M") if len(hm) else None
    eq = []
    if len(hm):
        sm = hm.groupby(m.values).R.sum().sort_index().cumsum()
        eq = [[str(k), round(float(v), 2)] for k, v in sm.items()]
    ok = bool(mexc["n"] >= 10 and (mexc["Rtr"] or -1) > 0 and (mexc["t"] or -9) >= 1.0)
    last = pd.Timestamp(E.load(sym, allow_holdout=True)["ts"][-1], unit="ms")
    out = dict(strategy_hash=h, run_id=run_id, spec_id=rec["spec_id"], title=rec["title"], market=sym, tf=rec["tf"],
               side=rec["side"], params=params, ran_at=store.now(), period=f"2025-01-01 – {last:%Y-%m-%d}",
               n=base["n"], Rtr=base["Rtr"], sumR=base["sumR"], t=base["t"], mexc_Rtr=mexc["Rtr"], mexc_sumR=mexc["sumR"],
               mexc_t=mexc["t"], yearly=yearly, equity=eq, insample_Rtr=rec["best"].get("tv_Rtr"), pass_=ok,
               rule="n>=10, R/tr (MEXC) > 0, t >= 1,0")
    with open(HLOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(store._clean(out), ensure_ascii=False) + "\n")
    lg = store.ledger()
    lg["holdout_used"] = lg.get("holdout_used", 0) + 1
    store.save_ledger(lg)
    fin = store.load(FIN, [])
    fin = [x for x in fin if x.get("strategy_hash") != h]
    fin.append(dict(strategy_hash=h, run_id=run_id, title=rec["title"], market=sym, tf=rec["tf"], side=rec["side"],
                    params=params, spec_id=rec["spec_id"], proposed_at=(proposed or {}).get("proposed_at"),
                    proposed_by=(proposed or {}).get("proposed_by", "człowiek"), reason=(proposed or {}).get("reason", ""),
                    status="w teście w przód" if ok else "holdout niezaliczony",
                    holdout=dict(ran_at=out["ran_at"], period=out["period"], n=out["n"], Rtr=out["Rtr"], sumR=out["sumR"],
                                 mexc_Rtr=out["mexc_Rtr"], t=out["mexc_t"], pass_=ok, yearly=yearly, equity=eq),
                    shadow_from=out["ran_at"] if ok else None))
    store.dump(FIN, fin, indent=1)
    store.log("holdout", f"HOLDOUT {'zaliczony' if ok else 'niezaliczony'}: {rec['title']} — {sym} {rec['tf']}: "
                         f"{mexc['n']} transakcji, {P_fmt(mexc['Rtr'])} R/transakcję przy kosztach MEXC.", run_id=run_id)
    print(json.dumps(store._clean(out), ensure_ascii=False, indent=1))
    return out


def P_fmt(x):
    return "—" if x is None else f"{x:+.2f}".replace(".", ",").replace("-", "−")


def sync_proposals():
    """Dopisuje propozycje z finalists/*.yaml do results/finalists.json ze statusem 'czeka na holdout'."""
    fin = store.load(FIN, [])
    known = {x["run_id"] for x in fin}
    for p in proposals():
        if p["run_id"] in known:
            continue
        rec = find_run(p["run_id"])
        if rec is None or store.nieaktualny(rec):
            continue
        fin.append(dict(strategy_hash=rec.get("strategy_hash"), run_id=p["run_id"], title=rec["title"], market=rec["market"],
                        tf=rec["tf"], side=rec["side"], params=rec["best"]["params"], spec_id=rec["spec_id"],
                        proposed_at=p.get("proposed_at"), proposed_by=p.get("proposed_by", "?"), reason=p.get("reason", ""),
                        status="czeka na holdout", holdout=None, shadow_from=None))
    store.dump(FIN, fin, indent=1)
    return fin


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", action="append", default=[])
    ap.add_argument("--all-proposed", action="store_true")
    ap.add_argument("--sync-only", action="store_true")
    a = ap.parse_args(argv)
    fin = sync_proposals()
    if a.sync_only:
        return
    if os.environ.get("LAB_HOLDOUT") != "1":
        raise SystemExit("HOLDOUT wymaga LAB_HOLDOUT=1 (tylko workflow 'holdout').")
    ids = list(a.run_id)
    props = {p["run_id"]: p for p in proposals()}
    if a.all_proposed:
        ids += [x["run_id"] for x in fin if x.get("status") == "czeka na holdout"]
    for rid in dict.fromkeys(i.strip() for i in ids if i.strip()):
        run_holdout(rid, props.get(rid))


if __name__ == "__main__":
    main()
