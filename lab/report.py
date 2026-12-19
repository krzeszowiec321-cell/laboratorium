"""Zapis danych dla panelu (docs/data/*.json). Wywoływane na końcu każdego cyklu."""
import datetime as dt, glob, json, os
import numpy as np, pandas as pd
from . import config as C, store, spec as SP
from .blocks import load_all

SLIM_DROP = ("equity", "checks", "path")


def _slim(r):
    return {k: v for k, v in r.items() if k not in SLIM_DROP}


def next_cycle(minute=17):
    now = dt.datetime.now(dt.timezone.utc)
    nxt = now.replace(minute=minute, second=0, microsecond=0)
    if nxt <= now:
        nxt += dt.timedelta(hours=1)
    return nxt.isoformat().replace("+00:00", "Z")


def data_info():
    man = store.load(os.path.join(C.DATA, "manifest.json"), None)
    if man:
        return man
    out = {}
    for sym in C.MARKETS:
        p = os.path.join(C.DATA, f"{sym}_5m.npy")
        if os.path.exists(p):
            a = np.load(p, mmap_mode="r")
            out[sym] = dict(bars=int(len(a)), first=pd.Timestamp(a[0, 0], unit="ms").isoformat(),
                            last=pd.Timestamp(a[-1, 0], unit="ms").isoformat())
        else:
            out[sym] = None
    return dict(updated=None, markets=out, failed=[])


def digests(n=14):
    out = []
    for p in sorted(glob.glob(os.path.join(C.ROOT, "digest", "20*.md")), reverse=True)[:n]:
        with open(p, encoding="utf-8") as f:
            out.append(dict(name=os.path.basename(p)[:-3], text=f.read()))
    return out


def write_all(lg, run_info=None):
    os.makedirs(C.DOCS_DATA, exist_ok=True)
    specs, errs = SP.load_queue()
    queue = [dict(id=s["id"], title=s["title"], author=s["author"], priority=s["priority"], markets=s["markets"], track=s.get("track", "glowny"),
                  tfs=[C.tf_label(t) for t in s["tfs"]], side=s["side"], structure=SP.describe(s), source=s.get("source", ""),
                  path=s.get("_path")) for s in specs if s["id"] not in lg["done"]]
    queue.sort(key=lambda q: (q["priority"], q["path"] or ""))
    runs = [r for r in store.recent_runs(400) if not store.nieaktualny(r)]
    lb = store.leaderboard()
    verdicts = {}
    for r in store.all_runs(aktualne=True):
        verdicts[r["verdict"]] = verdicts.get(r["verdict"], 0) + 1
    regs = load_all()
    blocks = [dict(name=b.name, kind=b.kind, desc=b.desc, mode=b.mode, tags=list(b.tags), auto=b.auto,
                   tfs=[C.tf_label(t) for t in b.tfs], space=b.space,
                   runs=lg["by_block"].get(b.name, {}).get("runs", 0),
                   best_score=lg["by_block"].get(b.name, {}).get("best_score"),
                   verdicts=lg["by_block"].get(b.name, {}).get("verdicts", {})) for b in regs.values()]
    prev = store.load(os.path.join(C.DOCS_DATA, "status.json"), {})
    status = dict(
        updated=store.now(), next_cycle=next_cycle(), last_cycle=run_info or prev.get("last_cycle"),
        counters=dict(hypotheses=lg["hypotheses"], runs=lg["runs"], configs=lg["configs"], queue=len(queue),
                      candidates=verdicts.get("kandydat", 0) + verdicts.get("mocny kandydat", 0),
                      strong=verdicts.get("mocny kandydat", 0), promising=verdicts.get("obiecująca", 0),
                      verdicts=verdicts, holdout_used=lg.get("holdout_used", 0), blocks=len(blocks)),
        started_at=lg.get("started_at"), data=data_info(), queue_errors=[dict(path=p, error=e) for p, e in errs],
        protocol=dict(train="do 2020-12-31", valid="2021-01-01 – 2024-12-31", holdout="od 2025-01-01 (zablokowany)",
                      mexc_cost=C.MEXC_COST, max_combos=C.MAX_COMBOS),
    )
    store.dump(os.path.join(C.DOCS_DATA, "status.json"), status, indent=1)
    store.dump(os.path.join(C.DOCS_DATA, "runs.json"), [_slim(r) for r in runs])
    store.dump(os.path.join(C.DOCS_DATA, "leaderboard.json"), lb)
    store.dump(os.path.join(C.DOCS_DATA, "nowosci.json"), store.leaderboard_nov())
    store.dump(os.path.join(C.DOCS_DATA, "queue.json"), queue)
    store.dump(os.path.join(C.DOCS_DATA, "activity.json"), store.activity(300))
    store.dump(os.path.join(C.DOCS_DATA, "blocks.json"), blocks)
    store.dump(os.path.join(C.DOCS_DATA, "digest.json"), digests())
    for name in ("finalists", "shadow", "portfolio"):
        src = os.path.join(C.RESULTS, f"{name}.json")
        store.dump(os.path.join(C.DOCS_DATA, f"{name}.json"), store.load(src, [] if name != "portfolio" else {}))


if __name__ == "__main__":
    write_all(store.ledger())
