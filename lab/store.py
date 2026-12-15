"""Trwały stan laboratorium w repozytorium (results/): rejestr prób, przebiegi, aktywność, ranking."""
import datetime as dt, glob, json, os
import numpy as np
from . import config as C

LEDGER = os.path.join(C.RESULTS, "ledger.json")
LEADER = os.path.join(C.RESULTS, "leaderboard.json")
LEADER_NOV = os.path.join(C.RESULTS, "leaderboard_nowosci.json")
ACTIVITY = os.path.join(C.RESULTS, "activity.jsonl")
RUNS_DIR = os.path.join(C.RESULTS, "runs")

VERDICT_RANK = {"mocny kandydat": 5, "kandydat": 4, "obiecująca": 3, "słaba": 2, "odrzucona": 1, "brak danych": 0, "błąd": 0}


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (np.isnan(f) or np.isinf(f)) else round(f, 6)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def dump(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_clean(obj), f, ensure_ascii=False, indent=indent, separators=(",", ":") if indent is None else None)
    os.replace(tmp, path)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def ledger():
    lg = load(LEDGER, None)
    if lg is None:
        lg = dict(version=1, started_at=now(), configs=0, runs=0, hypotheses=0, done={}, struct_hashes={},
                  srs=[], by_block={}, by_market={}, holdout_used=0, n_eff_total=0.0, sr_n=0, sr_m1=0.0, sr_m2=0.0)
    if "n_eff_total" not in lg:
        # protokół 2026-12-15: przebiegi sprzed zmiany liczone ostrożnie jako 1 efektywna próba na 10 zestawów
        lg["n_eff_total"] = float(lg.get("configs", 0)) / 10.0
        lg.setdefault("sr_n", 0); lg.setdefault("sr_m1", 0.0); lg.setdefault("sr_m2", 0.0)
    return lg


def save_ledger(lg):
    lg["srs"] = lg["srs"][-5000:]
    dump(LEDGER, lg, indent=1)


def add_run(rec):
    os.makedirs(RUNS_DIR, exist_ok=True)
    path = os.path.join(RUNS_DIR, rec["finished"][:7] + ".jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(_clean(rec), ensure_ascii=False, separators=(",", ":")) + "\n")


def recent_runs(n=300):
    out = []
    for path in sorted(glob.glob(os.path.join(RUNS_DIR, "*.jsonl")), reverse=True):
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
        for ln in reversed(lines):
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
            if len(out) >= n:
                return out
    return out


def all_runs():
    out = []
    for path in sorted(glob.glob(os.path.join(RUNS_DIR, "*.jsonl"))):
        with open(path, encoding="utf-8") as f:
            for ln in f:
                try:
                    out.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    return out


def log(kind, text, **extra):
    os.makedirs(os.path.dirname(ACTIVITY), exist_ok=True)
    ev = dict(ts=now(), kind=kind, text=text, **extra)
    lines = []
    if os.path.exists(ACTIVITY):
        with open(ACTIVITY, encoding="utf-8") as f:
            lines = f.readlines()[-999:]
    lines.append(json.dumps(_clean(ev), ensure_ascii=False) + "\n")
    with open(ACTIVITY, "w", encoding="utf-8") as f:
        f.writelines(lines)


def activity(n=300):
    if not os.path.exists(ACTIVITY):
        return []
    with open(ACTIVITY, encoding="utf-8") as f:
        lines = f.readlines()[-n:]
    out = []
    for ln in reversed(lines):
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            pass
    return out


def leaderboard():
    return load(LEADER, [])


def leaderboard_nov():
    return load(LEADER_NOV, [])


def nov_key(r):
    """Ranking działu nowości: werdykt, potem wynik pomnożony przez „nowość” (1 - najwyższa korelacja z resztą)."""
    sc = (r.get("best") or {}).get("score") or -9
    nv = (r.get("novelty") or {}).get("score")
    return (VERDICT_RANK.get(r["verdict"], 0), sc * (nv if nv is not None else 0.5) if sc > 0 else sc)


def update_leaderboard(rec, keep=120):
    if rec.get("track") == "nowosci":
        lb = [r for r in leaderboard_nov() if r.get("run_id") != rec["run_id"]]
        if VERDICT_RANK.get(rec["verdict"], 0) >= 2 and rec.get("best"):
            lb.append(rec)
        lb.sort(key=nov_key, reverse=True)
        dump(LEADER_NOV, lb[:keep])
        return
    lb = [r for r in leaderboard() if r.get("run_id") != rec["run_id"]]
    if VERDICT_RANK.get(rec["verdict"], 0) >= 2 and rec.get("best"):
        lb.append(rec)
    lb.sort(key=lambda r: (VERDICT_RANK.get(r["verdict"], 0), r.get("best", {}).get("score") or -9), reverse=True)
    dump(LEADER, lb[:keep])
