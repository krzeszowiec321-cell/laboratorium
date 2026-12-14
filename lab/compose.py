"""Składa hipotezę (klocki + wyjścia) w argumenty engine.run dla jednego zestawu parametrów."""
import importlib
import numpy as np
from . import ind as I
from .blocks import get as get_block


def _sub(p, prefix):
    n = len(prefix)
    return {k[n:]: v for k, v in p.items() if k.startswith(prefix)}


def _norm_entry(out, K):
    if isinstance(out, dict):
        d = dict(out)
        d.setdefault("long", None)
        d.setdefault("short", None)
        return d
    L, S = out
    return {"long": None if L is None else np.asarray(L, bool), "short": None if S is None else np.asarray(S, bool)}


def build(df, s, p):
    """df: bary strategii; s: znormalizowana specyfikacja; p: zestaw parametrów (klucze z prefiksami)."""
    if "custom" in s:
        mod = importlib.import_module(f"lab.custom.{s['custom']['module']}")
        kw = mod.strategy(df, **_sub(p, "c."))
        side = s["side"]
        if side == "long":
            kw["short_sig"] = None; kw["pend_short"] = None
        elif side == "short":
            kw["long_sig"] = None; kw["pend_long"] = None
        return kw
    K = len(df)
    eb = get_block(s["entry"]["block"])
    ent = _norm_entry(eb.fn(df, **_sub(p, "e.")), K)
    allow_l, allow_s = np.ones(K, bool), np.ones(K, bool)
    for i, f in enumerate(s["filters"]):
        al, as_ = get_block(f["block"]).fn(df, **_sub(p, f"f{i}."))
        allow_l &= np.asarray(al, bool)
        allow_s &= np.asarray(as_, bool)
    if s["side"] == "long":
        allow_s[:] = False
    elif s["side"] == "short":
        allow_l[:] = False
    kw = {}
    exit_l = np.zeros(K, bool); exit_s = np.zeros(K, bool)
    if "pend_long" in ent or "pend_short" in ent:
        pl = ent.get("pend_long"); ps = ent.get("pend_short")
        kw["pend_long"] = None if pl is None else np.where(allow_l, pl, np.nan)
        kw["pend_short"] = None if ps is None else np.where(allow_s, ps, np.nan)
        kw["pend_kind"] = ent.get("pend_kind", "stop")
        kw["pend_valid_bars"] = int(ent.get("pend_valid", 1))
    else:
        L = np.zeros(K, bool) if ent["long"] is None else ent["long"].copy()
        S = np.zeros(K, bool) if ent["short"] is None else ent["short"].copy()
        if eb.mode == "state":
            exit_l |= ~L
            exit_s |= ~S
            L = L & ~I.bshift(L, 1)
            S = S & ~I.bshift(S, 1)
        kw["long_sig"] = L & allow_l
        kw["short_sig"] = S & allow_s
    x = _sub(p, "x.")
    a = I.atr(df, 14)
    c = df.c.values
    if "sl_atr" in x:
        sl = float(x["sl_atr"]) * a
    elif "sl_pct" in x:
        sl = float(x["sl_pct"]) * c
    else:
        sl = 2.0 * a
    kw["sl"] = sl
    tp_r = float(x.get("tp_r", 0) or 0)
    kw["tp"] = sl * tp_r if tp_r > 0 else None
    tr = float(x.get("trail_atr", 0) or 0)
    kw["trail"] = a * tr if tr > 0 else None
    kw["max_hold_bars"] = int(x.get("hold", 0) or 0)
    kw["be_r"] = float(x.get("be_r", 0) or 0)
    if "signal" in s["exit"]:
        xl, xs = get_block(s["exit"]["signal"]["block"]).fn(df, **_sub(p, "xs."))
        exit_l |= np.asarray(xl, bool)
        exit_s |= np.asarray(xs, bool)
    kw["exit_long"] = exit_l if exit_l.any() else None
    kw["exit_short"] = exit_s if exit_s.any() else None
    return kw
