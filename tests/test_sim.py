"""Zgodność symulatora C z wolną implementacją w Pythonie (te same reguły), na losowych sygnałach."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E


def py_sim(b, sig, sl_d, tp_d, pl, ps, pv, pend_kind, xl, xs, tfu, trd, max_hold, be_r, be_off, comm, comm_tp, slip, fl, fs, reverse):
    n = b["n"]; ts = b["ts"]; bo, bh, bl, bc = b["o"], b["h"], b["l"], b["c"]; ao, ah, al, ac = b["ao"], b["ah"], b["al"], b["ac"]
    tr = []; pos = 0; pend = False
    st = {}
    def close(xp, why, xi):
        nonlocal pos
        days = (ts[xi] - ts[st["ei"]]) / 86400000.0
        fin = (fl if pos == 1 else fs) * days * st["epr"]
        R = (pos * (xp - st["ep"]) - fin) / st["risk"]
        tr.append((st["ei"], xi, pos, why, R))
        pos = 0
    for i in range(n):
        if pos != 0:
            why = 0
            if (pos == 1 and xl[i]) or (pos == -1 and xs[i]): why = 3
            elif max_hold > 0 and i - st["ei"] >= max_hold: why = 4
            elif reverse and sig[i] == -pos: why = 5
            if why:
                xp = bo[i] * (1 - slip) * (1 - comm) if pos == 1 else ao[i] * (1 + slip) * (1 + comm)
                close(xp, why, i)
        if pos == 0 and sig[i] != 0 and sl_d[i] > 0:
            pos = int(sig[i]); pend = False
            epr = ao[i] * (1 + slip) if pos == 1 else bo[i] * (1 - slip)
            ep = epr * (1 + comm) if pos == 1 else epr * (1 - comm)
            sl = epr - pos * sl_d[i]
            st = dict(ei=i, epr=epr, ep=ep, sl=sl, sl0=sl, tp=(epr + pos * tp_d[i]) if tp_d[i] > 0 else np.nan, risk=abs(ep - sl), ext=epr, be=False)
        elif pos == 0 and sl_d[i] > 0 and (not np.isnan(pl[i]) or not np.isnan(ps[i])):
            pend = True; P = dict(pl=pl[i], ps=ps[i], sl=sl_d[i], tp=tp_d[i], pv=pv[i])
        if pend and pos == 0 and i > P["pv"]: pend = False
        if pos != 0 and tfu[i] and trd[i] > 0 and i > st["ei"]:
            if pos == 1: st["sl"] = max(st["sl"], st["ext"] - trd[i])
            else: st["sl"] = min(st["sl"], st["ext"] + trd[i])
        if pos == 0 and pend:
            side = 0
            if pend_kind == 0:
                hl = (not np.isnan(P["pl"])) and ah[i] >= P["pl"]; hs = (not np.isnan(P["ps"])) and bl[i] <= P["ps"]
                if hl and hs:
                    if abs(ao[i] - P["pl"]) <= abs(bo[i] - P["ps"]): hs = False
                    else: hl = False
                if hl: side, fill = 1, max(ao[i], P["pl"]) * (1 + slip)
                elif hs: side, fill = -1, min(bo[i], P["ps"]) * (1 - slip)
            else:
                hl = (not np.isnan(P["pl"])) and al[i] <= P["pl"]; hs = (not np.isnan(P["ps"])) and bh[i] >= P["ps"]
                if hl and hs: hs = False
                if hl: side, fill = 1, min(ao[i], P["pl"])
                elif hs: side, fill = -1, max(bo[i], P["ps"])
            if side:
                pos = side; pend = False
                ep = fill * (1 + comm) if pos == 1 else fill * (1 - comm)
                ref = (fill if np.isnan(P["pl"]) else P["pl"]) if pos == 1 else (fill if np.isnan(P["ps"]) else P["ps"])
                sl = ref - pos * P["sl"]
                st = dict(ei=i, epr=fill, ep=ep, sl=sl, sl0=sl, tp=(ref + pos * P["tp"]) if P["tp"] > 0 else np.nan, risk=abs(ep - sl), ext=fill, be=False)
        if pos == 1:
            if bl[i] <= st["sl"]: close(min(bo[i], st["sl"]) * (1 - slip) * (1 - comm), 1, i)
            elif not np.isnan(st["tp"]) and bh[i] >= st["tp"]: close(max(bo[i], st["tp"]) * (1 - comm_tp), 2, i)
            else:
                st["ext"] = max(st["ext"], bh[i])
                if be_r > 0 and not st["be"] and bh[i] >= st["epr"] + be_r * (st["epr"] - st["sl0"]):
                    st["sl"] = max(st["sl"], st["epr"] + be_off * (st["epr"] - st["sl0"])); st["be"] = True
        elif pos == -1:
            if ah[i] >= st["sl"]: close(max(ao[i], st["sl"]) * (1 + slip) * (1 + comm), 1, i)
            elif not np.isnan(st["tp"]) and al[i] <= st["tp"]: close(min(ao[i], st["tp"]) * (1 + comm_tp), 2, i)
            else:
                st["ext"] = min(st["ext"], al[i])
                if be_r > 0 and not st["be"] and al[i] <= st["epr"] - be_r * (st["sl0"] - st["epr"]):
                    st["sl"] = min(st["sl"], st["epr"] - be_off * (st["sl0"] - st["epr"])); st["be"] = True
    if pos != 0:
        close(bc[n - 1] * (1 - comm) if pos == 1 else ac[n - 1] * (1 + comm), 6, n - 1)
    return pd.DataFrame(tr, columns=["ei", "xi", "side", "why", "R"])



def compare(sym, tf, seed, **kw):
    rng = np.random.default_rng(seed)
    b0 = E.load(sym)
    m = 60000
    b = {k: (v[:m] if isinstance(v, np.ndarray) else v) for k, v in b0.items()}
    b["n"] = m
    df = E.bars(sym, tf)
    df = df[df["last"] < m - 1].reset_index(drop=True)
    K = len(df)
    a = __import__("lab.ind", fromlist=["atr"]).atr(df, 14)
    ls = rng.random(K) < 0.04
    ss = (rng.random(K) < 0.04) & ~ls
    sl = a * rng.uniform(0.5, 3, K)
    tp = np.where(rng.random(K) < 0.5, a * rng.uniform(0.5, 4, K), 0)
    xl_ = rng.random(K) < 0.02
    xs_ = rng.random(K) < 0.02
    trail = np.where(kw.get("trail", False), a * 3, 0) * np.ones(K)
    pend = kw.get("pend", False)
    args = dict(long_sig=None if pend else ls, short_sig=None if pend else ss, sl=sl, tp=tp, exit_long=xl_, exit_short=xs_,
                trail=trail, max_hold_bars=kw.get("mh", 0), be_r=kw.get("be", 0.0), be_off=0.1, reverse=kw.get("rev", False),
                pend_long=np.where(ls, df.h.values + a * 0.2, np.nan) if pend else None,
                pend_short=np.where(ss, df.l.values - a * 0.2, np.nan) if pend else None, pend_valid_bars=3,
                pend_kind=kw.get("kind", "stop"), b=b, bars_df=df)
    tc = E.run(sym, tf, **args)
    n = m
    nxt = df.nxt.values
    sig = E.to_base(n, nxt, (ls.astype(np.int8) - ss.astype(np.int8)) if not pend else np.zeros(K, np.int8), np.int8)
    sl_d = E.to_base(n, nxt, np.nan_to_num(sl), np.float64)
    tp_d = E.to_base(n, nxt, tp, np.float64)
    xl = E.to_base(n, nxt, xl_.astype(np.int8), np.int8)
    xs = E.to_base(n, nxt, xs_.astype(np.int8), np.int8)
    tfu = E.to_base(n, nxt, np.ones(K, np.int8), np.int8)
    trd = E.to_base(n, nxt, np.nan_to_num(trail), np.float64)
    pl = np.full(n, np.nan); ps = np.full(n, np.nan); pv = np.zeros(n, np.int32)
    if pend:
        ok = nxt < n
        pl[nxt[ok]] = np.where(ls, df.h.values + a * 0.2, np.nan)[ok]
        ps[nxt[ok]] = np.where(ss, df.l.values - a * 0.2, np.nan)[ok]
        lv = np.minimum(np.r_[df["last"].values[3:], np.full(3, n - 1)], n - 1)
        pv[nxt[ok]] = lv[ok]
    cfg = b["cfg"]
    mh = int(kw.get("mh", 0) * tf / 5)
    tp_ = py_sim(b, sig, sl_d, tp_d, pl, ps, pv, 0 if kw.get("kind", "stop") == "stop" else 1, xl, xs, tfu, trd, mh,
                 kw.get("be", 0.0), 0.1, cfg["comm"], cfg["comm_tp"], cfg["slip"], cfg["fin_l"], cfg["fin_s"], kw.get("rev", False))
    return (len(tc) == len(tp_) and np.array_equal(tc.ei.values, tp_.ei.values) and np.array_equal(tc.xi.values, tp_.xi.values)
            and np.array_equal(tc.why.values, tp_.why.values) and np.allclose(tc.R.values, tp_.R.values, atol=1e-9)), len(tc)


CASES = [
    (60, 1, {}), (60, 2, dict(trail=True, be=1.0)), (240, 3, dict(mh=12, rev=True)), (60, 4, dict(pend=True)),
    (240, 5, dict(pend=True, kind="limit", trail=True)), (60, 6, dict(be=0.5, mh=30)),
]


@pytest.mark.parametrize("sym", [s for s in ("BTCUSDT", "XAUUSD", "US100") if E.available(s)] or ["BTCUSDT"])
@pytest.mark.parametrize("tf,seed,kw", CASES)
def test_c_matches_python(sym, tf, seed, kw):
    if not E.available(sym):
        pytest.skip("brak danych")
    same, n = compare(sym, tf, seed, **kw)
    assert n > 0
    assert same
