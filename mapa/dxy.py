"""Indeks dolara (DXY, HistData UDXUSD) 2017–2024 → świece 1h/4h/1d w UTC, ten sam format co historia BTC:
<tf>.f64 = float64 [t, o, h, l, c, v, tb] (v = 0, tb = NaN). Tylko do 2024-12-31 (HOLDOUT nietknięty)."""
import os, sys, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from lab.data import fetch_histdata_period

def main(out):
    os.makedirs(out, exist_ok=True)
    czesci = []
    for y in range(2017, 2025):
        a = fetch_histdata_period("udxusd", y)
        print(y, 0 if a is None else len(a), "min", flush=True)
        if a is not None and len(a):
            czesci.append(np.asarray(a, dtype="f8"))
        time.sleep(1.0)
    a = np.concatenate(czesci)
    a = a[np.argsort(a[:, 0], kind="stable")]
    a = a[a[:, 0] < 1735689600000]                       # < 2025-01-01
    for tf, ms in (("1h", 3600000), ("4h", 14400000), ("1d", 86400000)):
        k = (a[:, 0] // ms).astype(np.int64)
        gr = np.r_[0, np.flatnonzero(np.diff(k)) + 1, len(a)]
        rows = np.array([[k[s] * ms, a[s, 1], a[s:e, 2].max(), a[s:e, 3].min(), a[e - 1, 4], 0.0, np.nan]
                         for s, e in zip(gr[:-1], gr[1:])], dtype="<f8")
        rows.tofile(os.path.join(out, f"dxy_{tf}.f64"))
        print(tf, len(rows), "świec", flush=True)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "historia")
