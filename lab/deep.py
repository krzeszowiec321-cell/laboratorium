"""Pogłębione testy dla kandydatów (automatycznie, maks. kilka na cykl):
- opóźnienie wejścia o 1 bar strategii (czy przewaga nie wisi na jednym barze),
- przesunięcie początku barów o pół interwału (czy nie zależy od siatki czasu),
- walk-forward: co rok wybór najlepszego zestawu na danych do końca poprzedniego roku i handel nim w kolejnym roku
  (sprawdza cały proces wyboru parametrów, a nie jeden zestaw).
Wynik trafia do rekordu w rankingu jako pole 'deep'.
"""
import json
import numpy as np, pandas as pd
from . import config as C, engine as E, protocol as P, spec as SP, compose, store
from .holdout import find_spec, TFMAP


def _delay(kw):
    kw = dict(kw)
    for k in ("long_sig", "short_sig"):
        if kw.get(k) is not None:
            x = np.asarray(kw[k], bool)
            kw[k] = np.r_[False, x[:-1]]
    for k in ("pend_long", "pend_short"):
        if kw.get(k) is not None:
            x = np.asarray(kw[k], float)
            kw[k] = np.r_[np.nan, x[:-1]]
    return kw


def walk_forward(s, sym, tf, pl, seed):
    combos = SP.expand(pl, C.MAX_COMBOS, seed, s)
    df = E.bars(sym, tf)
    trades = {}
    for p in combos:
        t = E.run(sym, tf, bars_df=df, **compose.build(df, s, p))
        trades[SP.pkey(p)] = t[t.ets < C.VALID_END]
    years = sorted({y for t in trades.values() for y in pd.to_datetime(t.ets, unit="ms").dt.year.unique()})
    oos, picks = [], []
    t0 = pd.Timestamp(C.MARKETS[sym]["start"])
    for y in years:
        if pd.Timestamp(f"{y}-01-01") < t0 + pd.DateOffset(years=3):
            continue
        cut = pd.Timestamp(f"{y}-01-01").value // 10**6
        end = pd.Timestamp(f"{y + 1}-01-01").value // 10**6
        best, bsc = None, -1e9
        for k, t in trades.items():
            ins = t[t.ets < cut]
            if len(ins) < 20:
                continue
            sc = ins.R.mean() * np.sqrt(len(ins))
            if sc > bsc:
                best, bsc = k, sc
        if best is None:
            continue
        o = trades[best]
        o = o[(o.ets >= cut) & (o.ets < end)]
        oos.append(o)
        picks.append(dict(year=int(y), params=json.loads(best), n=int(len(o)), R=round(float(o.R.sum()), 2)))
    if not oos:
        return None
    allo = pd.concat(oos)
    yrs = [p["R"] for p in picks]
    return dict(n=int(len(allo)), Rtr=float(allo.R.mean()) if len(allo) else None, sumR=float(allo.R.sum()),
                years_pos=int(sum(1 for r in yrs if r > 0)), years=len(yrs), picks=picks)


def check(rec):
    s = find_spec(rec["spec_id"])
    if s is None:
        return None
    sym, tf = rec["market"], TFMAP[rec["tf"]]
    p = rec["best"]["params"]
    df = E.bars(sym, tf)
    out = {}
    ev = E.evaluate(E.run(sym, tf, bars_df=df, **_delay(compose.build(df, s, p))), sym)
    out["delay1"] = dict(train=ev["train_Rtr"], valid=ev["valid_Rtr"], n=ev["tv_n"])
    if tf != "D":
        dfo = E.bars(sym, tf, offset_min=int(tf) // 2)
        ev = E.evaluate(E.run(sym, tf, bars_df=dfo, **compose.build(dfo, s, p)), sym)
        out["offset"] = dict(train=ev["train_Rtr"], valid=ev["valid_Rtr"], n=ev["tv_n"])
    seed = int(rec["struct_hash"][:8], 16) % (2**31)
    out["wf"] = walk_forward(s, sym, tf, SP.param_lists(s), seed)
    ok_delay = (out["delay1"]["train"] or -1) > 0 and (out["delay1"]["valid"] or -1) > 0
    ok_off = ("offset" not in out) or ((out["offset"]["train"] or -1) > 0 and (out["offset"]["valid"] or -1) > 0)
    ok_wf = bool(out["wf"]) and (out["wf"]["Rtr"] or -1) > 0 and out["wf"]["years_pos"] >= 0.6 * out["wf"]["years"]
    out["ok"] = dict(delay1=ok_delay, offset=ok_off, wf=ok_wf, all=ok_delay and ok_off and ok_wf)
    out["at"] = store.now()
    return out


def run(max_n=3, max_nov=2):
    """Pogłębione testy: ranking główny (max_n) i dział nowości (max_nov) — od 2026-12-19 oba."""
    done = _plansza(store.leaderboard(), store.LEADER, max_n)
    done += _plansza(store.leaderboard_nov(), store.LEADER_NOV, max_nov)
    return done


def _plansza(lb, sciezka, max_n):
    todo = [r for r in lb if r.get("verdict") in ("mocny kandydat", "kandydat", "obiecująca") and "deep" not in r]
    done = 0
    for r in todo[:max_n]:
        try:
            d = check(r) or dict(error="nie znalazłem specyfikacji hipotezy w queue/")
        except Exception as e:
            d = dict(error=f"{type(e).__name__}: {str(e)[:150]}")
        r["deep"] = d
        done += 1
        if d and d.get("ok"):
            verdict = "zaliczone" if d["ok"]["all"] else "niezaliczone"
            store.log("pogłębione", f"Pogłębione testy {verdict}: {r['title']} — {r['market']} {r['tf']} "
                                   f"(opóźnienie {'✓' if d['ok']['delay1'] else '✗'}, przesunięcie {'✓' if d['ok']['offset'] else '✗'}, "
                                   f"walk-forward {'✓' if d['ok']['wf'] else '✗'}).", run_id=r["run_id"])
    if done:
        store.dump(sciezka, lb)
    return done


if __name__ == "__main__":
    print(run())
