"""Silnik symulacji laboratorium (port silnika z badań 11.2026, te same reguły wykonania).

Zasady:
- Dane bazowe: bary 5m (bid). Ask = bid + spread z modelu kosztów rynku (config.MARKETS).
- Bary strategii (60m, 240m) budowane z 5m, wyrównane do UTC. Świece dzienne ("D") wg definicji dnia rynku.
- Sygnał liczony na ZAMKNIĘCIU baru strategii, wykonanie na otwarciu następnego baru 5m.
- SL/TP/stop podążający sprawdzane na barach 5m; gdy SL i TP w jednym barze 5m -> SL (konserwatywnie).
- Wynik w R: R = (zysk ceny po kosztach - finansowanie) / |cena wejścia z kosztami - SL początkowy|.
- HOLDOUT (od 2025-01-01) jest ucinany przy wczytaniu. allow_holdout=True działa tylko z LAB_HOLDOUT=1.
"""
import ctypes, os, subprocess
import numpy as np, pandas as pd
from . import config as C

HERE = os.path.dirname(os.path.abspath(__file__))


def _lib():
    src, so = os.path.join(HERE, "sim.c"), os.path.join(HERE, "_sim.so")
    if not os.path.exists(so) or os.path.getmtime(so) < os.path.getmtime(src):
        subprocess.check_call(["gcc", "-O3", "-march=native", "-shared", "-fPIC", "-o", so, src, "-lm"])
    lib = ctypes.CDLL(so)
    d = np.ctypeslib.ndpointer(dtype=np.float64, flags="C_CONTIGUOUS")
    i8 = np.ctypeslib.ndpointer(dtype=np.int8, flags="C_CONTIGUOUS")
    i32 = np.ctypeslib.ndpointer(dtype=np.int32, flags="C_CONTIGUOUS")
    lib.simulate.restype = ctypes.c_int
    lib.simulate.argtypes = [ctypes.c_int, d, d, d, d, d, d, d, d, d, i8, d, d, d, d, i32, ctypes.c_int,
                             i8, i8, i8, d, ctypes.c_int, ctypes.c_double, ctypes.c_double,
                             ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double, ctypes.c_double,
                             ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    return lib


_LIB = None
TRADE_DT = np.dtype([("ei", "<i4"), ("xi", "<i4"), ("side", "<i4"), ("why", "<i4"), ("ep", "<f8"), ("xp", "<f8"),
                     ("risk", "<f8"), ("R", "<f8"), ("sl0", "<f8"), ("mfe", "<f8"), ("mae", "<f8")])
_RAW, _BASE, _BARS = {}, {}, {}


def clear_cache():
    _RAW.clear(); _BASE.clear(); _BARS.clear()


def _guard(allow_holdout):
    if allow_holdout and os.environ.get("LAB_HOLDOUT") != "1":
        raise PermissionError("HOLDOUT jest zablokowany. Liczy go tylko workflow 'holdout' lub test w przód (LAB_HOLDOUT=1).")


MAX_MISSING_DAYS = 20   # rynek z większą liczbą brakujących dni jest w kwarantannie (dane w trakcie uzupełniania)


def available(sym):
    if not os.path.exists(os.path.join(C.DATA, f"{sym}_5m.npy")):
        return False
    import json
    mp = os.path.join(C.DATA, f"{sym}_missing.json")
    try:
        if os.path.exists(mp):
            with open(mp) as f:
                return len(json.load(f)) <= MAX_MISSING_DAYS
        with open(os.path.join(C.DATA, "manifest.json")) as f:
            m = (json.load(f).get("markets") or {}).get(sym) or {}
        return int(m.get("missing_days", 0) or 0) <= MAX_MISSING_DAYS
    except (FileNotFoundError, ValueError):
        return True


def _raw(sym):
    if sym not in _RAW:
        _RAW[sym] = np.load(os.path.join(C.DATA, f"{sym}_5m.npy"), mmap_mode="r")
    return _RAW[sym]


def load(sym, allow_holdout=False, stress=1.0, cost=None):
    """Bary bazowe 5m jako dict: ts, o,h,l,c (bid), ao,ah,al,ac (ask), v, n, cfg.
    stress: mnożnik kosztów (2.0 = koszty x2). cost: nadpisanie comm/comm_tp/slip (np. config.MEXC_COST)."""
    _guard(allow_holdout)
    key = (sym, allow_holdout, stress, None if cost is None else tuple(sorted(cost.items())))
    if key in _BASE:
        return _BASE[key]
    a = _raw(sym)
    cfg = dict(C.MARKETS[sym])
    if cost:
        cfg.update(cost)
    t0 = pd.Timestamp(cfg["start"]).value // 10**6
    ts_all = a[:, 0]
    lo = int(np.searchsorted(ts_all, t0))
    hi = len(ts_all) if allow_holdout else int(np.searchsorted(ts_all, C.VALID_END))
    a = np.asarray(a[lo:hi])
    ts = np.ascontiguousarray(a[:, 0])
    bo, bh, bl, bc, v = (np.ascontiguousarray(a[:, k]) for k in (1, 2, 3, 4, 5))
    sp = cfg["spread"]
    if sp is None:
        ao, ah, al, ac = bo, bh, bl, bc
    else:
        kind, x = sp
        s = (x * stress) if kind == "pts" else (bc * x * 1e-4 * stress)
        ao, ah, al, ac = (np.ascontiguousarray(z + s) for z in (bo, bh, bl, bc))
    out = dict(sym=sym, ts=ts, o=bo, h=bh, l=bl, c=bc, ao=ao, ah=ah, al=al, ac=ac, v=v, n=len(ts),
               stress=stress, cfg=cfg, allow_holdout=allow_holdout)
    _BASE[key] = out
    return out


def _time_cols(df):
    dt = pd.to_datetime(df.ts, unit="ms", utc=True)
    df["hour"] = dt.dt.hour.values
    df["minute"] = dt.dt.minute.values
    df["dow"] = dt.dt.dayofweek.values
    df["year"] = dt.dt.year.values
    df["month"] = dt.dt.month.values
    ny = dt.dt.tz_convert("America/New_York")
    df["ny_hour"] = ny.dt.hour.values
    return df


def bars(sym, tf, offset_min=0, allow_holdout=False):
    """Bary strategii. tf: minuty (60, 240) albo "D". Kolumny: ts (otwarcie, ms UTC), o,h,l,c,v, first, last,
    nxt (indeks pierwszego baru 5m po zamknięciu = moment wykonania), hour, minute, dow, year, month, ny_hour;
    dla "D" dodatkowo: date, dom, tdom (dzień handlowy miesiąca od 1), tdl (dni handlowe do końca miesiąca; 0 = ostatni)."""
    if C.tf_key(tf) == "D":
        return dbars(sym, allow_holdout)
    key = (sym, int(tf), offset_min, allow_holdout)
    if key in _BARS:
        return _BARS[key]
    b = load(sym, allow_holdout)
    ts = b["ts"]
    tf = int(tf)
    bucket = ((ts.astype(np.int64) + offset_min * 60000) // (tf * 60000)).astype(np.int64)
    chg = np.r_[True, bucket[1:] != bucket[:-1]]
    starts = np.flatnonzero(chg)
    ends = np.r_[starts[1:] - 1, len(ts) - 1]
    df = pd.DataFrame(dict(ts=bucket[starts] * tf * 60000 - offset_min * 60000, o=b["o"][starts],
                           h=np.maximum.reduceat(b["h"], starts), l=np.minimum.reduceat(b["l"], starts),
                           c=b["c"][ends], v=np.add.reduceat(b["v"], starts), first=starts, last=ends, nxt=ends + 1))
    df = _time_cols(df)
    df.attrs["sym"], df.attrs["tf"] = sym, tf
    _BARS[key] = df
    return df


_SESS = {  # strefa, otwarcie (min), zamknięcie (min) — None = cała doba kończona o 'zamknięciu'
    "utc": ("UTC", None, 24 * 60),
    "fx": ("America/New_York", None, 16 * 60 + 55),
    "ny_cash": ("America/New_York", 9 * 60 + 30, 15 * 60 + 55),
    "de_cash": ("Europe/Berlin", 9 * 60, 17 * 60 + 25),
}


def dbars(sym, allow_holdout=False):
    key = (sym, "D", 0, allow_holdout)
    if key in _BARS:
        return _BARS[key]
    b = load(sym, allow_holdout)
    tz, op, cl = _SESS[C.MARKETS[sym]["day"]]
    dt = pd.to_datetime(b["ts"], unit="ms", utc=True).tz_convert(tz)
    mins = (dt.hour * 60 + dt.minute).values.astype(np.int64)
    if op is not None:
        sel = (mins >= op) & (mins < cl)
        kd_all = dt.tz_localize(None).normalize().values
    else:
        sel = np.ones(len(mins), bool)
        kd_all = (dt + pd.Timedelta(minutes=24 * 60 - cl)).tz_localize(None).normalize().values
    idx = np.flatnonzero(sel)
    kd = kd_all[idx]
    chg = np.r_[True, kd[1:] != kd[:-1]]
    ps = np.flatnonzero(chg)
    pe = np.r_[ps[1:] - 1, len(idx) - 1]
    first, last = idx[ps], idx[pe]
    df = pd.DataFrame(dict(ts=b["ts"][first].astype(np.int64), o=b["o"][first],
                           h=np.maximum.reduceat(b["h"][idx], ps), l=np.minimum.reduceat(b["l"][idx], ps),
                           c=b["c"][last], v=np.add.reduceat(b["v"][idx], ps),
                           first=first, last=last, nxt=last + 1, nbars=pe - ps + 1))
    df["date"] = kd[ps]
    gap = (cl - 5 - mins[last]) % (24 * 60)
    ok = (df.nbars.values >= 0.6 * np.median(df.nbars.values)) & (gap <= 15)
    df = df[ok].reset_index(drop=True)
    df = _time_cols(df)
    d = pd.to_datetime(df["date"])
    df["dow"] = d.dt.dayofweek.values
    df["year"] = d.dt.year.values
    df["month"] = d.dt.month.values
    df["dom"] = d.dt.day.values
    ym = pd.Series(df.year.values * 100 + df.month.values)
    df["tdom"] = ym.groupby(ym).cumcount().values + 1          # tylko z przeszłości
    # tdl z kalendarza (znany z góry): krypto = dni do końca miesiąca, reszta = dni robocze pn-pt do końca miesiąca
    dd = d.values.astype("datetime64[D]")
    mend = (d + pd.offsets.MonthEnd(0)).values.astype("datetime64[D]")
    if C.MARKETS[sym]["day"] == "utc":
        df["tdl"] = (mend - dd).astype(np.int64)
    else:
        df["tdl"] = np.busday_count(dd + np.timedelta64(1, "D"), mend + np.timedelta64(1, "D"))
    df.attrs["sym"], df.attrs["tf"] = sym, "D"
    _BARS[key] = df
    return df


def tf_minutes(sym, tf, allow_holdout=False):
    """Długość baru strategii w minutach (dla "D": typowa liczba barów 5m między zamknięciami x 5)."""
    if C.tf_key(tf) == "D":
        df = dbars(sym, allow_holdout)
        return int(np.median(np.diff(df.nxt.values)) * 5)
    return int(tf)


def to_base(n, idx, vals, dtype):
    out = np.zeros(n, dtype=dtype)
    idx = np.asarray(idx)
    ok = idx < n
    out[idx[ok]] = np.asarray(vals)[ok]
    return out


def run(sym, tf, long_sig=None, short_sig=None, sl=None, tp=None, exit_long=None, exit_short=None,
        trail=None, max_hold_bars=0, be_r=0.0, be_off=0.0, reverse=False, pend_long=None, pend_short=None,
        pend_valid_bars=1, pend_kind="stop", stress=1.0, allow_holdout=False, b=None, bars_df=None,
        tp_maker=True, cost=None):
    """Symulacja. Tablice sygnałów mają długość liczby barów strategii. sl/tp/trail: odległości w cenie (tp<=0 = brak).
    Zwraca DataFrame transakcji (ei, xi, side, why, ep, xp, risk, R, sl0, mfe, mae, ets, xts)."""
    global _LIB
    if _LIB is None:
        _LIB = _lib()
    if b is None:
        b = load(sym, allow_holdout, stress, cost)
    df = bars_df if bars_df is not None else bars(sym, tf, allow_holdout=allow_holdout)
    n = b["n"]
    nxt = df["nxt"].values
    K = len(df)
    z = np.zeros(K, bool)
    as_bool = lambda x: z if x is None else np.nan_to_num(np.asarray(x, float)).astype(bool)
    ls, ss = as_bool(long_sig), as_bool(short_sig)
    sig_tf = ls.astype(np.int8) - ss.astype(np.int8)
    sl_tf = np.full(K, np.nan) if sl is None else np.broadcast_to(np.asarray(sl, float), (K,))
    tp_tf = np.zeros(K) if tp is None else np.nan_to_num(np.broadcast_to(np.asarray(tp, float), (K,)), nan=0.0)
    sig = to_base(n, nxt, sig_tf, np.int8)
    sl_d = to_base(n, nxt, np.nan_to_num(sl_tf, nan=0.0), np.float64)
    tp_d = to_base(n, nxt, tp_tf, np.float64)
    xl = to_base(n, nxt, as_bool(exit_long).astype(np.int8), np.int8)
    xs = to_base(n, nxt, as_bool(exit_short).astype(np.int8), np.int8)
    tfu = to_base(n, nxt, np.ones(K, np.int8), np.int8)
    tr_tf = np.zeros(K) if trail is None else np.nan_to_num(np.broadcast_to(np.asarray(trail, float), (K,)), nan=0.0)
    tr = to_base(n, nxt, tr_tf, np.float64)
    pl = np.full(n, np.nan); ps = np.full(n, np.nan); pv = np.zeros(n, np.int32)
    if pend_long is not None or pend_short is not None:
        plv = np.full(K, np.nan) if pend_long is None else np.asarray(pend_long, float)
        psv = np.full(K, np.nan) if pend_short is None else np.asarray(pend_short, float)
        ok = nxt < n
        pl[nxt[ok]] = plv[ok]; ps[nxt[ok]] = psv[ok]
        last_valid = np.minimum(np.r_[df["last"].values[pend_valid_bars:], np.full(pend_valid_bars, n - 1)], n - 1)
        pv[nxt[ok]] = last_valid[ok].astype(np.int32)
    max_hold = 0
    if max_hold_bars and max_hold_bars > 0:
        max_hold = int(max_hold_bars * tf_minutes(sym, tf, b["allow_holdout"]) / 5)
    cfg = b["cfg"]
    s = b["stress"]
    comm, comm_tp, slip = cfg["comm"] * s, (cfg["comm_tp"] if tp_maker else cfg["comm"]) * s, cfg["slip"] * s
    out = np.zeros(max(16, n // 4), dtype=TRADE_DT)
    nt = _LIB.simulate(n, b["ts"], b["o"], b["h"], b["l"], b["c"], b["ao"], b["ah"], b["al"], b["ac"],
                       sig, sl_d, tp_d, pl, ps, pv, 0 if pend_kind == "stop" else 1, xl, xs, tfu, tr,
                       int(max_hold), float(be_r), float(be_off), float(comm), float(comm_tp), float(slip),
                       float(cfg["fin_l"]) * s, float(cfg["fin_s"]) * s, int(bool(reverse)), 0,
                       out.ctypes.data, len(out))
    t = pd.DataFrame(out[:min(nt, len(out))])
    t["ets"] = b["ts"][t.ei.values].astype(np.int64)
    t["xts"] = b["ts"][t.xi.values].astype(np.int64)
    return t


# ----------------------------------------------------------------------------- ocena
def period_of(ets):
    ets = np.asarray(ets)
    return np.where(ets < C.TRAIN_END, "train", np.where(ets < C.VALID_END, "valid", "holdout"))


def stats(t, years=None):
    if len(t) == 0:
        return dict(n=0, Rtr=np.nan, sumR=0.0, pf=np.nan, wr=np.nan, dd=0.0, per_year=0.0)
    r = t.R.values
    cum = np.cumsum(r[np.argsort(t.xts.values, kind="stable")])
    dd = float(np.max(np.maximum.accumulate(np.r_[0, cum]) - np.r_[0, cum]))
    gp, gl = r[r > 0].sum(), -r[r < 0].sum()
    yrs = years if years else max((t.xts.max() - t.ets.min()) / (365.25 * C.DAY), 0.25)
    return dict(n=int(len(r)), Rtr=float(r.mean()), sumR=float(r.sum()), pf=float(gp / gl) if gl > 0 else float("inf"),
                wr=float((r > 0).mean()), dd=dd, per_year=float(len(r) / yrs))


def spans(sym):
    t0 = pd.Timestamp(C.MARKETS[sym]["start"]).value // 10**6
    return {"train": (C.TRAIN_END - t0) / (365.25 * C.DAY), "valid": (C.VALID_END - C.TRAIN_END) / (365.25 * C.DAY)}


def evaluate(t, sym):
    """Wynik w podziale TRAIN/VALID + lata dodatnie + statystyka t (bez HOLDOUT)."""
    out = {}
    per = period_of(t.ets.values) if len(t) else np.array([])
    sp = spans(sym)
    for p in ("train", "valid"):
        s = stats(t[per == p], sp[p]) if len(t) else stats(t)
        for k, v in s.items():
            out[f"{p}_{k}"] = v
    tv = t[per != "holdout"] if len(t) else t
    if len(tv):
        yr = pd.to_datetime(tv.ets, unit="ms").dt.year.values
        ys = tv.groupby(yr).R.sum()
        r = tv.R.values
        out["years"], out["years_pos"] = int(len(ys)), int((ys > 0).sum())
        out["tv_n"], out["tv_Rtr"] = int(len(tv)), float(r.mean())
        out["tv_t"] = float(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))) if len(r) > 2 and r.std() > 0 else 0.0
        out["yearly_R"] = {int(k): round(float(v), 2) for k, v in ys.items()}
    else:
        out.update(years=0, years_pos=0, tv_n=0, tv_Rtr=np.nan, tv_t=0.0, yearly_R={})
    return out


def daily_R(t):
    """Suma R na dzień (wg daty wyjścia)."""
    if len(t) == 0:
        return pd.Series(dtype=float)
    d = pd.to_datetime(t.xts, unit="ms").dt.floor("D")
    return t.groupby(d.values).R.sum()
