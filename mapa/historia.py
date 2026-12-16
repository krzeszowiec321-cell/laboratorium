"""Historia BTCUSDT do statystyk mapy: świece 15m/1h/4h/1d z archiwum Binance (z wolumenem kupujących „taker buy”).
Tylko do 2024-12 (HOLDOUT laboratorium zostaje nietknięty). Zapis: <tf>.f64 = float64, wiersze [t_ms, o, h, l, c, v, tb]."""
import io, json, os, sys, time, zipfile, urllib.request, urllib.error
import numpy as np

BASE = "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/{tf}/BTCUSDT-{tf}-{y}-{m:02d}.zip"
BASE_KONTRAKTY = "https://data.binance.vision/data/futures/um/monthly/klines/BTCUSDT/{tf}/BTCUSDT-{tf}-{y}-{m:02d}.zip"
TFS = ["15m", "1h", "4h", "1d"]

def months(start=(2017, 8)):
    y, m = start
    while (y, m) <= (2024, 12):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)

def get(url, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:
            if k == tries - 1:
                raise
            time.sleep(2 + 3 * k)

def main(out, kontrakty=False):
    os.makedirs(out, exist_ok=True)
    meta = {}
    base, start, pref = (BASE_KONTRAKTY, (2019, 9), "perp_") if kontrakty else (BASE, (2017, 8), "")
    for tf in TFS:
        rows = []
        brak = []
        for y, m in months(start):
            try:
                dane = get(base.format(tf=tf, y=y, m=m))
            except urllib.error.HTTPError as e:
                if e.code == 404:                      # archiwum nie ma tego miesiąca (np. początek kontraktów)
                    brak.append(f"{y}-{m:02d}")
                    continue
                raise
            z = zipfile.ZipFile(io.BytesIO(dane))
            txt = z.read(z.namelist()[0]).decode()
            for line in txt.splitlines():
                p = line.split(",")
                if not p[0].isdigit():
                    continue
                rows.append((float(p[0]), float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5]), float(p[9])))
        a = np.array(rows, dtype="<f8")
        a = a[np.argsort(a[:, 0], kind="stable")]
        a = a[np.r_[True, np.diff(a[:, 0]) > 0]]
        a.tofile(os.path.join(out, f"{pref}{tf}.f64"))
        meta[pref + tf] = dict(n=int(len(a)), od=int(a[0, 0]), do=int(a[-1, 0]), kolumny=["t", "o", "h", "l", "c", "v", "tb"], brak_miesiecy=brak)
        print(pref + tf, meta[pref + tf], flush=True)
    json.dump(meta, open(os.path.join(out, "historia_kontrakty.json" if kontrakty else "historia.json"), "w"), indent=1)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "historia", kontrakty="--kontrakty" in sys.argv)
