"""Świece 1-minutowe z HistData (czas Nowego Jorku z czasem letnim → UTC, jak w lab/data.py) do testów wymagających
dokładnej kolejności ruchów (np. siatki/hedge). Tylko 2013–2024 (HOLDOUT nietknięty). Zapis: <para>_1m.f64 = [t,o,h,l,c]."""
import os, sys, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from lab.data import fetch_histdata_period

def main(para, out):
    os.makedirs(out, exist_ok=True)
    czesci = []
    for y in range(2013, 2025):
        a = fetch_histdata_period(para, y)
        print(y, 0 if a is None else len(a), flush=True)
        if a is not None and len(a):
            czesci.append(np.asarray(a, dtype="f8")[:, :5])
        time.sleep(1.0)
    a = np.concatenate(czesci)
    a = a[np.argsort(a[:, 0], kind="stable")]
    a = a[(a[:, 0] < 1735689600000) & np.r_[True, np.diff(a[:, 0]) > 0]]
    a.astype("<f8").tofile(os.path.join(out, f"{para}_1m.f64"))
    print("zapisano", len(a), "minut", flush=True)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "historia")
