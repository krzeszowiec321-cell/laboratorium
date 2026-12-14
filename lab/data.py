"""Pobieranie i aktualizacja danych rynkowych (bary 5m) do data/<SYM>_5m.npy.

Format pliku: tablica float64 (n, 6): ts (ms UTC, otwarcie baru), open, high, low, close, volume — ceny bid.

Źródła (wszystkie publiczne, bez kluczy):
- krypto: Binance (data.binance.vision, miesięczne i dzienne archiwa 5m), zapasowo Coinbase Exchange API (świece 5m)
- złoto, srebro, indeksy: Dukascopy (pliki bi5 ze świecami 1m, agregowane do 5m, bez świec bez ticków)
- funding BTC/ETH (opcjonalnie): Binance USD-M fundingRate -> data/<SYM>_funding.npy (ts, stawka)

Użycie:
  python -m lab.data update                 # wszystkie rynki, przyrostowo (pierwszy raz: cała historia)
  python -m lab.data update --markets XAUUSD US500
  python -m lab.data info
"""
import argparse, concurrent.futures as cf, datetime as dt, io, json, lzma, os, struct, sys, time, urllib.request, zipfile
import numpy as np, pandas as pd
from . import config as C

UA = {"User-Agent": "laboratorium-strategii/1.0 (github actions; research)"}


def _get(url, timeout=60, tries=4, ok404=False):
    last = None
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404 and ok404:
                return None
            last = e
            if e.code in (403, 451):
                raise
        except Exception as e:  # sieć, timeout
            last = e
        time.sleep(1.5 * (k + 1))
    raise last


def path(sym):
    return os.path.join(C.DATA, f"{sym}_5m.npy")


def load_existing(sym):
    p = path(sym)
    return np.load(p) if os.path.exists(p) else np.zeros((0, 6))


def merge_save(sym, old, new):
    a = np.vstack([old, new]) if len(old) else new
    if len(a) == 0:
        return a
    a = a[np.argsort(a[:, 0], kind="stable")]
    # duplikaty: zostaw ostatni (nowsze dane nadpisują)
    keep = np.r_[a[1:, 0] != a[:-1, 0], True]
    a = a[keep]
    a = a[np.all(np.isfinite(a[:, :5]), axis=1) & (a[:, 4] > 0)]
    os.makedirs(C.DATA, exist_ok=True)
    np.save(path(sym), a)
    return a


def to5m(ts, o, h, l, c, v):
    ts = np.asarray(ts, np.int64)
    b = ts // 300000
    order = np.argsort(ts, kind="stable")
    ts, o, h, l, c, v, b = ts[order], o[order], h[order], l[order], c[order], v[order], b[order]
    st = np.flatnonzero(np.r_[True, b[1:] != b[:-1]])
    en = np.r_[st[1:] - 1, len(ts) - 1]
    return np.column_stack([b[st] * 300000, o[st], np.maximum.reduceat(h, st), np.minimum.reduceat(l, st), c[en],
                            np.add.reduceat(v, st)]).astype(np.float64)


# ----------------------------------------------------------------------------- Binance
def _binance_csv(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    txt = z.read(z.namelist()[0]).decode()
    lines = [ln for ln in txt.splitlines() if ln and ln[0].isdigit()]
    if not lines:
        return np.zeros((0, 6))
    a = np.loadtxt(lines, delimiter=",", usecols=(0, 1, 2, 3, 4, 5), ndmin=2)
    ts = a[:, 0]
    ts = np.where(ts > 1e14, ts // 1000, ts)  # od 2025 spot ma mikrosekundy
    a[:, 0] = ts
    return a


def fetch_binance(sym, start_ms, kind="spot"):
    base = "https://data.binance.vision/data/spot" if kind == "spot" else "https://data.binance.vision/data/futures/um"
    start = pd.Timestamp(start_ms, unit="ms").to_period("M")
    today = pd.Timestamp.utcnow().tz_localize(None).normalize()
    cur_month = today.to_period("M")
    parts = []
    months = pd.period_range(start, cur_month - 1, freq="M") if start <= cur_month - 1 else []

    def one_month(m):
        url = f"{base}/monthly/klines/{sym}/5m/{sym}-5m-{m.year}-{m.month:02d}.zip"
        raw = _get(url, ok404=True)
        return _binance_csv(raw) if raw else None

    with cf.ThreadPoolExecutor(6) as ex:
        for a in ex.map(one_month, months):
            if a is not None:
                parts.append(a)
    # bieżący miesiąc (i ewentualnie poprzedni, jeśli archiwum miesięczne jeszcze nie powstało): pliki dzienne
    last_ts = max([p[-1, 0] for p in parts if len(p)], default=start_ms)
    d0 = max(pd.Timestamp(last_ts, unit="ms").normalize(), pd.Timestamp(start_ms, unit="ms").normalize())
    days = pd.date_range(d0, today - pd.Timedelta(days=1), freq="D")

    def one_day(d):
        url = f"{base}/daily/klines/{sym}/5m/{sym}-5m-{d:%Y-%m-%d}.zip"
        raw = _get(url, ok404=True)
        return _binance_csv(raw) if raw else None

    with cf.ThreadPoolExecutor(6) as ex:
        for a in ex.map(one_day, days):
            if a is not None:
                parts.append(a)
    if not parts:
        return np.zeros((0, 6))
    a = np.vstack(parts)
    return a[a[:, 0] >= start_ms]


def fetch_binance_funding(sym, start_ms):
    start = pd.Timestamp(max(start_ms, pd.Timestamp("2020-01-01").value // 10**6), unit="ms").to_period("M")
    cur = pd.Timestamp.utcnow().tz_localize(None).to_period("M")
    rows = []
    for m in pd.period_range(start, cur - 1, freq="M"):
        url = f"https://data.binance.vision/data/futures/um/monthly/fundingRate/{sym}/{sym}-fundingRate-{m.year}-{m.month:02d}.zip"
        raw = _get(url, ok404=True)
        if not raw:
            continue
        z = zipfile.ZipFile(io.BytesIO(raw))
        for ln in z.read(z.namelist()[0]).decode().splitlines():
            p = ln.split(",")
            if p and p[0][:1].isdigit():
                rows.append((float(p[0]), float(p[-1])))
    return np.array(rows, float) if rows else np.zeros((0, 2))


# ----------------------------------------------------------------------------- Coinbase (zapas dla krypto)
def fetch_coinbase(sym, start_ms):
    prod = {"BTCUSDT": "BTC-USD", "ETHUSDT": "ETH-USD", "SOLUSDT": "SOL-USD"}[sym]
    end = pd.Timestamp.utcnow().tz_localize(None).floor("5min")
    t = pd.Timestamp(start_ms, unit="ms")
    rows = []
    step = pd.Timedelta(minutes=5 * 300)
    while t < end:
        t2 = min(t + step, end)
        url = (f"https://api.exchange.coinbase.com/products/{prod}/candles?granularity=300"
               f"&start={t.isoformat()}Z&end={t2.isoformat()}Z")
        raw = _get(url, timeout=30)
        for r in json.loads(raw):
            rows.append((r[0] * 1000.0, r[3], r[2], r[1], r[4], r[5]))  # time, open, high, low, close, volume
        t = t2
        time.sleep(0.15)
    if not rows:
        return np.zeros((0, 6))
    return np.array(rows, float)


# ----------------------------------------------------------------------------- Dukascopy
EXPECT = {"xauusd": (200, 20000), "xagusd": (3, 300), "usa500idxusd": (500, 20000), "usatechidxusd": (1000, 60000),
          "deuidxeur": (2000, 60000)}


def _duka_day(instr, d):
    url = f"https://datafeed.dukascopy.com/datafeed/{instr.upper()}/{d.year}/{d.month - 1:02d}/{d.day:02d}/BID_candles_min_1.bi5"
    raw = _get(url, timeout=40, ok404=True)
    if not raw:
        return None
    try:
        buf = lzma.decompress(raw)
    except lzma.LZMAError:
        return None
    n = len(buf) // 24
    if n == 0:
        return None
    rec = np.frombuffer(buf[:n * 24], dtype=np.dtype([("t", ">u4"), ("o", ">u4"), ("c", ">u4"), ("l", ">u4"),
                                                       ("h", ">u4"), ("v", ">f4")]))
    day_ms = int(pd.Timestamp(d).value // 10**6)
    m = rec["v"] > 0  # bez świec bez ticków (rynek zamknięty)
    if not m.any():
        return None
    rec = rec[m]
    return np.column_stack([day_ms + rec["t"].astype(np.int64) * 1000, rec["o"], rec["h"], rec["l"], rec["c"],
                            rec["v"].astype(np.float64)]).astype(np.float64)


def fetch_dukascopy(instr, start_ms, workers=8):
    d0 = pd.Timestamp(start_ms, unit="ms").normalize()
    d1 = pd.Timestamp.utcnow().tz_localize(None).normalize() - pd.Timedelta(days=1)
    days = [d for d in pd.date_range(d0, d1, freq="D") if d.dayofweek != 5]  # sobota zawsze pusta
    parts = []
    with cf.ThreadPoolExecutor(workers) as ex:
        for k, a in enumerate(ex.map(lambda d: _duka_day(instr, d), days)):
            if a is not None:
                parts.append(a)
            if k % 500 == 0:
                print(f"    {instr}: {k}/{len(days)} dni", flush=True)
    if not parts:
        return np.zeros((0, 6))
    a = np.vstack(parts)
    # skala cen (punkty -> cena): dobór czynnika tak, żeby mediana mieściła się w oczekiwanym zakresie
    med = np.median(a[:, 4])
    lo, hi = EXPECT.get(instr, (0, 1e12))
    for f in (1000.0, 100.0, 10.0, 10000.0, 100000.0, 1.0):
        if lo <= med / f <= hi:
            break
    a[:, 1:5] /= f
    return to5m(a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5])


# ----------------------------------------------------------------------------- aktualizacja
def update(sym, log=print):
    cfg = C.MARKETS[sym]
    old = load_existing(sym)
    start_ms = pd.Timestamp(cfg["start"]).value // 10**6 - 40 * C.DAY  # zapas na rozgrzewkę wskaźników
    if len(old):
        start_ms = int(old[-1, 0]) - 2 * C.DAY  # nakładka 2 dni
    t0 = time.time()
    src = cfg["source"]
    new = np.zeros((0, 6))
    if src == "binance":
        try:
            new = fetch_binance(sym, start_ms)
            used = "binance"
        except Exception as e:
            log(f"  {sym}: Binance niedostępny ({e}); próbuję Coinbase")
            new = fetch_coinbase(sym, start_ms)
            used = "coinbase"
    else:
        new = fetch_dukascopy(cfg["duka"], start_ms)
        used = "dukascopy"
    a = merge_save(sym, old, new) if len(new) else old
    log(f"  {sym}: +{len(new)} barów ({used}), razem {len(a)}, do {pd.Timestamp(a[-1, 0], unit='ms') if len(a) else '-'}"
        f" [{time.time() - t0:.0f} s]")
    if src == "binance" and sym in ("BTCUSDT", "ETHUSDT"):
        try:
            fp = os.path.join(C.DATA, f"{sym}_funding.npy")
            f_old = np.load(fp) if os.path.exists(fp) else np.zeros((0, 2))
            f_start = int(f_old[-1, 0]) - 40 * C.DAY if len(f_old) else start_ms
            f_new = fetch_binance_funding(sym, f_start)
            if len(f_new):
                f = np.vstack([f_old, f_new]) if len(f_old) else f_new
                f = f[np.argsort(f[:, 0], kind="stable")]
                f = f[np.r_[f[1:, 0] != f[:-1, 0], True]]
                np.save(fp, f)
                log(f"  {sym}: funding {len(f)} rekordów")
        except Exception as e:
            log(f"  {sym}: funding pominięty ({e})")
    return a


def info():
    out = {}
    for sym in C.MARKETS:
        p = path(sym)
        if not os.path.exists(p):
            out[sym] = None
            continue
        a = np.load(p, mmap_mode="r")
        out[sym] = dict(bars=int(len(a)), first=pd.Timestamp(a[0, 0], unit="ms").isoformat(),
                        last=pd.Timestamp(a[-1, 0], unit="ms").isoformat())
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["update", "info"])
    ap.add_argument("--markets", nargs="*", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "info":
        print(json.dumps(info(), indent=1))
        return
    syms = a.markets or list(C.MARKETS)
    fails = []
    for sym in syms:
        try:
            update(sym)
        except Exception as e:
            print(f"  {sym}: BŁĄD {type(e).__name__}: {e}", flush=True)
            fails.append(sym)
    man = dict(updated=pd.Timestamp.utcnow().isoformat(), markets=info(), failed=fails)
    with open(os.path.join(C.DATA, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1)
    print(json.dumps(man, indent=1))
    if len(fails) == len(syms):
        sys.exit(1)


if __name__ == "__main__":
    main()
