"""Pobieranie i aktualizacja danych rynkowych (bary 5m) do data/<SYM>_5m.npy.

Format pliku: tablica float64 (n, 6): ts (ms UTC, otwarcie baru), open, high, low, close, volume — ceny bid.

Źródła (wszystkie publiczne, bez kluczy):
- krypto: Binance (data.binance.vision, miesięczne i dzienne archiwa 5m), zapasowo Coinbase Exchange API (świece 5m)
- złoto, srebro, indeksy: Dukascopy (pliki bi5 ze świecami 1m, agregowane do 5m, bez świec bez ticków)
- funding rynków USDT (opcjonalnie): Binance USD-M fundingRate -> data/<SYM>_funding.npy (ts, stawka)

Użycie:
  python -m lab.data update                 # wszystkie rynki, przyrostowo (pierwszy raz: cała historia)
  python -m lab.data update --markets XAUUSD US500
  python -m lab.data info
"""
import argparse, concurrent.futures as cf, datetime as dt, http.cookiejar, io, json, lzma, os, re, struct, sys, time, urllib.parse, urllib.request, zipfile
import numpy as np, pandas as pd
from . import config as C

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) laboratorium-strategii/1.1", "Accept": "*/*"}


def _get(url, timeout=60, tries=4, ok404=False, backoff=(1.5, 3, 6, 12, 24, 40)):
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
        if k < tries - 1:
            time.sleep(backoff[min(k, len(backoff) - 1)])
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


def _duka_url(instr, d):
    return f"https://datafeed.dukascopy.com/datafeed/{instr.upper()}/{d.year}/{d.month - 1:02d}/{d.day:02d}/BID_candles_min_1.bi5"


def _duka_day(instr, d, tries=6):
    raw = _get(_duka_url(instr, d), timeout=40, ok404=True, tries=tries)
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


def probe_dukascopy(instr):
    """Szybka diagnoza dostępu: 3 ostatnie dni robocze, kod odpowiedzi i rozmiar."""
    d = pd.Timestamp.utcnow().tz_localize(None).normalize()
    out = []
    while len(out) < 3:
        d -= pd.Timedelta(days=1)
        if d.dayofweek >= 5:
            continue
        try:
            req = urllib.request.Request(_duka_url(instr, d), headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                out.append(f"{d:%Y-%m-%d}: {r.status}, {len(r.read())} B")
        except urllib.error.HTTPError as e:
            out.append(f"{d:%Y-%m-%d}: HTTP {e.code}")
        except Exception as e:
            out.append(f"{d:%Y-%m-%d}: {type(e).__name__}")
    return out


def fetch_dukascopy(instr, start_ms, batch=4, pause=1.0, days=None):
    """Grzecznie: paczki po `batch` równoległych zapytań z przerwą `pause` s. Pojedyncze nieudane dni nie przerywają
    pobierania — trafiają na listę braków (ponowna próba na końcu i przy następnej aktualizacji).
    Zwraca (bary 5m, lista brakujących dni)."""
    if days is None:
        d0 = pd.Timestamp(start_ms, unit="ms").normalize()
        d1 = pd.Timestamp.utcnow().tz_localize(None).normalize() - pd.Timedelta(days=1)
        days = [d for d in pd.date_range(d0, d1, freq="D") if d.dayofweek != 5]  # sobota zawsze pusta
    parts, failed = [], []

    def one(d):
        try:
            return d, _duka_day(instr, d), None
        except Exception as e:
            return d, None, e

    t0 = time.time()
    with cf.ThreadPoolExecutor(batch) as ex:
        for i in range(0, len(days), batch):
            for d, a, err in ex.map(one, days[i:i + batch]):
                if err is not None:
                    failed.append(d)
                elif a is not None:
                    parts.append(a)
            if i and i % 400 < batch:
                print(f"    {instr}: {i}/{len(days)} dni, braki {len(failed)} [{time.time() - t0:.0f} s]", flush=True)
            if i >= 40 and len(failed) >= i * 0.9:
                raise RuntimeError(f"Dukascopy nie odpowiada ({len(failed)} z {i} dni nieudanych)")
            time.sleep(pause)
    if failed:  # druga próba, spokojnie i po kolei
        print(f"    {instr}: ponawiam {len(failed)} dni", flush=True)
        still = []
        for d in failed:
            dd, a, err = one(d)
            if err is not None:
                still.append(d)
            elif a is not None:
                parts.append(a)
            time.sleep(2.0)
        failed = still
    if not parts:
        return np.zeros((0, 6)), failed
    a = np.vstack(parts)
    # skala cen (punkty -> cena): dobór czynnika tak, żeby mediana mieściła się w oczekiwanym zakresie
    med = np.median(a[:, 4])
    lo, hi = EXPECT.get(instr, (0, 1e12))
    for f in (1000.0, 100.0, 10.0, 10000.0, 100000.0, 1.0):
        if lo <= med / f <= hi:
            break
    a[:, 1:5] /= f
    return to5m(a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5]), failed


# ----------------------------------------------------------------------------- HistData (historia złota i indeksów)
HISTDATA = {"XAUUSD": "xauusd", "XAGUSD": "xagusd", "US500": "spxusd", "US100": "nsxusd", "GER40": "grxeur"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
           "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8", "Accept-Language": "en-US,en;q=0.9"}


NY = "America/New_York"


def _histdata_rows(txt):
    """Linie 'YYYYMMDD HHMMSS;open;high;low;close;vol' -> (czas lokalny bez strefy, ms; tablica o,h,l,c)."""
    rows = [ln.split(";") for ln in txt.splitlines() if ln[:1].isdigit()]
    if not rows:
        return np.zeros(0, np.int64), np.zeros((0, 4))
    loc = pd.to_datetime([r[0] for r in rows], format="%Y%m%d %H%M%S")
    a = np.array([[float(x) for x in r[1:5]] for r in rows])
    return loc.values.astype("datetime64[ms]").astype(np.int64), a


def ny_do_utc(loc_ms):
    """Czas lokalny Nowego Jorku (z czasem letnim USA) -> UTC ms. Godzin nieistniejących/podwójnych (niedziela 2:00)
    rynki nie mają, więc przesunięcie do przodu / NaT to tylko zabezpieczenie."""
    if len(loc_ms) == 0:
        return np.zeros(0, np.int64)
    t = pd.DatetimeIndex(pd.to_datetime(np.asarray(loc_ms), unit="ms")).tz_localize(NY, ambiguous="NaT", nonexistent="shift_forward")
    out = t.tz_convert("UTC").tz_localize(None)
    v = out.values.astype("datetime64[ms]").astype(np.int64)
    v[pd.isna(out)] = np.iinfo(np.int64).min
    return v


def _parse_histdata(txt, stary=False):
    """HistData -> tablica (ts UTC ms, o,h,l,c,v). Od 2026-12-19 czas pliku traktujemy jako czas Nowego Jorku z czasem
    letnim (wcześniej stałe UTC-5, przez co latem dane były o +1 h za późno). stary=True: dawna konwersja (tylko do
    rozpoznania barów zapisanych starą metodą)."""
    loc, a = _histdata_rows(txt)
    if len(loc) == 0:
        return np.zeros((0, 6))
    ts = loc + 5 * 3600000 if stary else ny_do_utc(loc)
    ok = ts != np.iinfo(np.int64).min
    return np.column_stack([ts[ok], a[ok], np.ones(int(ok.sum()))])


def fetch_histdata_period(pair, year, month=None, oba=False):
    """Jeden plik M1 z histdata.com (rok albo miesiąc bieżącego roku). Zwraca tablicę albo None.
    oba=True: para (nowa konwersja czasu, stara konwersja) — do przebudowy danych."""
    base = "https://www.histdata.com/download-free-forex-historical-data/?/ascii/1-minute-bar-quotes/"
    ref = base + (f"{pair}/{year}/{month}" if month else f"{pair}/{year}")
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    html = op.open(urllib.request.Request(ref, headers=BROWSER), timeout=60).read().decode("utf-8", "ignore")
    tag = re.search(r'<input[^>]*id="tk"[^>]*>', html)
    val = re.search(r'value="([^"]+)"', tag.group(0)) if tag else None
    if not val:
        return None
    form = {"tk": val.group(1), "date": str(year), "datemonth": f"{year}{month:02d}" if month else str(year),
            "platform": "ASCII", "timeframe": "M1", "fxpair": pair.upper()}
    req = urllib.request.Request("https://www.histdata.com/get.php", data=urllib.parse.urlencode(form).encode(),
                                 headers={**BROWSER, "Referer": ref, "Origin": "https://www.histdata.com",
                                          "Content-Type": "application/x-www-form-urlencoded"})
    raw = op.open(req, timeout=180).read()
    if not raw or raw[:2] != b"PK":
        return None
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = [n for n in z.namelist() if n.lower().endswith(".csv")]
    if not names:
        return None
    txt = z.read(names[0]).decode("utf-8", "ignore")
    return (_parse_histdata(txt), _parse_histdata(txt, stary=True)) if oba else _parse_histdata(txt)


def fetch_histdata(sym, start_ms, log=print, oba=False):
    """Cała dostępna historia od start_ms: pełne lata jako pliki roczne, bieżący rok miesiącami.
    Zwraca bary 5m po nowej konwersji czasu, wyrównane tydzień po tygodniu (wyrownaj_czas). oba=True: także bary 5m
    po starej konwersji (do rozpoznania w starych danych barów, które pochodziły z HistData)."""
    pair = C.MARKETS[sym].get("histdata") or HISTDATA[sym]
    now = pd.Timestamp.utcnow().tz_localize(None)
    y0 = pd.Timestamp(start_ms, unit="ms").year
    parts, parts_old = [], []
    okresy = [(y, None) for y in range(y0, now.year)] + [(now.year, m) for m in range(1, now.month + 1)]
    for y, m in okresy:
        nazwa = f"{y}" if m is None else f"{y}-{m:02d}"
        try:
            r = fetch_histdata_period(pair, y, m, oba=True)
        except Exception as e:
            r = None
            log(f"    histdata {pair} {nazwa}: {type(e).__name__}: {e}")
        if r is not None and len(r[0]):
            parts.append(r[0]); parts_old.append(r[1])
            log(f"    histdata {pair} {nazwa}: {len(r[0])} min")
        time.sleep(1.0)
    if not parts:
        return (np.zeros((0, 6)), np.zeros((0, 6))) if oba else np.zeros((0, 6))
    def _5m(lst):
        a = np.vstack(lst)
        a = a[a[:, 0] >= start_ms]
        return to5m(a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5])
    nowe, zle_dni = wyrownaj_czas(sym, _5m(parts), log=log)
    if zle_dni:
        _dopisz_braki(sym, zle_dni)
    return (nowe, _5m(parts_old)) if oba else nowe


def match_scale(new, old, fixed=None):
    """Dopasowuje skalę cen Dukascopy do istniejącej historii (różne instrumenty mają różne dzielniki punktów)."""
    if fixed:
        new = new.copy(); new[:, 1:5] *= 1000.0 / float(fixed)   # fetch_dukascopy dzieli domyślnie przez ok. 1000
    if len(old) == 0:
        return new
    # odniesienie: ceny w historii blisko czasu nowych danych (dziury w środku historii), nie ostatni bar
    i = int(np.searchsorted(old[:, 0], new[0, 0]))
    okno = old[max(0, i - 1440):min(len(old), i + 1440), 4]
    ref = float(np.median(okno)) if len(okno) else float(old[-1, 4])
    first = float(np.median(new[: min(len(new), 288), 4]))
    if ref <= 0 or first <= 0:
        return new
    r = first / ref
    if 0.7 < r < 1.43:
        return new
    for f in (10.0, 100.0, 1000.0, 0.1, 0.01, 0.001):
        if 0.7 < r / f < 1.43:
            out = new.copy(); out[:, 1:5] /= f
            return out
    return None


# ----------------------------------------------------------------------------- wyrównanie czasu (tydzień po tygodniu)
def kotwica(sym):
    """Znak rozpoznawczy właściwej godziny na danym rynku:
    otwarcie_de — skok zmienności po otwarciu Xetra o 9:00 czasu Berlina (GER40),
    tydzien_fx — otwarcie tygodnia w niedzielę o 17:00 czasu Nowego Jorku (waluty),
    przerwa — codzienna przerwa 17:00–18:00 czasu Nowego Jorku (metale, ropa, indeksy USA; jak na CME)."""
    if sym == "GER40":
        return "otwarcie_de"
    return "tydzien_fx" if C.MARKETS[sym].get("group") == "fx" else "przerwa"


def _tydzien(ts_ms):
    """Poniedziałek tygodnia handlowego (czas NY; niedzielne popołudnie i wieczór należą do następnego tygodnia)."""
    ny = pd.DatetimeIndex(pd.to_datetime(ts_ms, unit="ms")).tz_localize("UTC").tz_convert(NY)
    sh = (ny + pd.Timedelta(hours=8)).tz_localize(None).normalize()     # niedziela od 16:00 NY = nowy tydzień
    return (sh - pd.to_timedelta(sh.dayofweek, unit="D")).values, ny


def przesuniecia_tygodni(sym, a):
    """Dla każdego tygodnia: przesunięcie czasu w godzinach (dane − prawda) albo None, gdy znak jest niewyraźny.
    Zwraca DataFrame [tydzien, przes, pewne]."""
    if len(a) == 0:
        return pd.DataFrame(columns=["tydzien", "przes", "pewne"])
    tyg, ny = _tydzien(a[:, 0])
    k = kotwica(sym)
    out = []
    if k == "przerwa":
        df = pd.DataFrame({"t": tyg, "h": ny.hour, "wd": ny.dayofweek})
        df = df[df.wd < 4]
        c = df.groupby(["t", "h"]).size().unstack(fill_value=0).reindex(columns=range(24), fill_value=0)
        baza = c[[10, 11, 12, 13]].median(axis=1)
        okno = c[[15, 16, 17, 18, 19, 20]]
        h = okno.idxmin(axis=1)
        mn = okno.min(axis=1)
        for t in c.index:
            pewne = baza[t] >= 20 and mn[t] <= 0.3 * baza[t]
            out.append((t, int(h[t]) - 17 if pewne else None, bool(pewne)))
    elif k == "tydzien_fx":
        gap = np.r_[np.inf, np.diff(a[:, 0])] > 30 * 3600 * 1000
        for t, x in zip(tyg[gap], ny[gap]):
            g = x.hour + x.minute / 60.0
            p = int(round(g - 17.0))
            pewne = abs(g - (17.0 + p)) <= 0.25
            out.append((t, p if pewne else None, bool(pewne)))
    else:
        be = pd.DatetimeIndex(pd.to_datetime(a[:, 0], unit="ms")).tz_localize("UTC").tz_convert("Europe/Berlin")
        rng = a[:, 2] - a[:, 3]
        df = pd.DataFrame({"t": tyg, "d": be.tz_localize(None).normalize(), "h": be.hour, "m": be.minute, "wd": be.dayofweek, "r": rng})
        df = df[df.wd < 5]
        med = df[(df.h >= 7) & (df.h < 17)].groupby("d").r.median()
        df["rn"] = df.r / df.d.map(med)
        x = df[df.m < 15].groupby(["t", "h"]).rn.mean().unstack()
        for t in x.index:
            w = x.loc[t].reindex([8, 9, 10])
            if w.isna().any():
                out.append((t, None, False)); continue
            srt = w.sort_values(ascending=False)
            pewne = srt.iloc[0] >= 1.3 * srt.iloc[1]
            out.append((t, int(srt.index[0]) - 9 if pewne else None, bool(pewne)))
    return pd.DataFrame(out, columns=["tydzien", "przes", "pewne"]).drop_duplicates("tydzien", keep="first")


def wyrownaj_czas(sym, a, log=print):
    """Poprawia tygodnie z wyraźnym przesunięciem o ±1 h (np. HistData w niektórych latach przełączało czas według
    innego kalendarza). Tygodnie z wyraźnym przesunięciem większym niż 1 h są usuwane, a ich dni trafiają na listę
    braków (do uzupełnienia z Dukascopy). Zwraca (tablica, lista dni do pobrania)."""
    if len(a) == 0:
        return a, []
    pt = przesuniecia_tygodni(sym, a)
    tyg, _ = _tydzien(a[:, 0])
    mapa = {t: p for t, p in zip(pt.tydzien, pt.przes) if p is not None}
    przes = np.array([mapa.get(t, 0) or 0 for t in tyg])
    popr = np.isin(przes, [-1, 1])
    zle = np.abs(przes) > 1
    b = a.copy()
    b[popr, 0] -= przes[popr] * 3600000
    zle_dni = sorted({pd.Timestamp(int(x), unit="ms").normalize() for x in a[zle, 0]})
    zle_dni = [d for d in zle_dni if d.dayofweek < 5]
    b = b[~zle]
    b = b[np.argsort(b[:, 0], kind="stable")]
    b = b[np.r_[True, np.diff(b[:, 0]) > 0]]
    n_t = len(mapa)
    log(f"  {sym}: wyrównanie czasu ({kotwica(sym)}): tygodni z wyraźnym znakiem {n_t}, w porządku "
        f"{sum(1 for p in mapa.values() if p == 0)}, poprawionych o ±1 h {sum(1 for p in mapa.values() if abs(p) == 1)}, "
        f"usuniętych (przesunięcie > 1 h) {sum(1 for p in mapa.values() if abs(p) > 1)}; niewyraźnych {int((~pt.pewne).sum())}")
    return b, zle_dni


def diagnoza(sym, a, od=None, do=None):
    """Kontrola po fakcie: odsetek miesięcy, w których przeważają tygodnie z właściwą godziną (przesunięcie 0)."""
    pt = przesuniecia_tygodni(sym, a)
    pt = pt[pt.pewne]
    if od is not None:
        pt = pt[pt.tydzien >= np.datetime64(od)]
    if do is not None:
        pt = pt[pt.tydzien < np.datetime64(do)]
    if pt.empty:
        return dict(miesiecy=0, dobre=None, zle=[])
    pt = pt.assign(m=pd.to_datetime(pt.tydzien).dt.strftime("%Y-%m"))
    m = pt.groupby("m").przes.agg(lambda x: (x == 0).mean())
    return dict(miesiecy=int(len(m)), dobre=round(float((m >= 0.5).mean()), 4), zle=list(m[m < 0.5].index))


# ----------------------------------------------------------------------------- dziury w środku historii
def _plik(sym, rodzaj):
    return os.path.join(C.DATA, f"{sym}_{rodzaj}.json")


def _wczytaj_dni(sym, rodzaj):
    p = _plik(sym, rodzaj)
    return [pd.Timestamp(x) for x in json.load(open(p))] if os.path.exists(p) else []


def _zapisz_dni(sym, rodzaj, dni):
    with open(_plik(sym, rodzaj), "w") as f:
        json.dump(sorted({f"{pd.Timestamp(d):%Y-%m-%d}" for d in dni}), f)


def _dopisz_braki(sym, dni):
    _zapisz_dni(sym, "missing", list(_wczytaj_dni(sym, "missing")) + list(dni))


def luki(sym, a, do=None):
    """Dni robocze (pon–pt, bez 25.12 i 1.01) od startu rynku do wczoraj bez żadnej świecy, z pominięciem dni
    potwierdzonych jako puste (Dukascopy też nie ma danych — święta)."""
    start = pd.Timestamp(C.MARKETS[sym]["start"]).normalize()
    koniec = (do or (pd.Timestamp.utcnow().tz_localize(None).normalize() - pd.Timedelta(days=1)))
    dni = pd.date_range(start, koniec, freq="D")
    dni = dni[(dni.dayofweek < 5) & ~((dni.month == 12) & (dni.day == 25)) & ~((dni.month == 1) & (dni.day == 1))]
    sa = set(pd.DatetimeIndex(pd.to_datetime(np.unique(a[:, 0] // C.DAY) * C.DAY, unit="ms"))) if len(a) else set()
    puste = set(_wczytaj_dni(sym, "puste"))
    return [d for d in dni if d not in sa and d not in puste]


# ----------------------------------------------------------------------------- przebudowa i wersja danych
def zapisz_wersje(sym, powod):
    w = dict(wersja=pd.Timestamp.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), powod=powod)
    with open(_plik(sym, "wersja"), "w") as f:
        json.dump(w, f, ensure_ascii=False)
    return w


def przebuduj(sym, log=print, min_zgodnosc=0.97):
    """Przebudowa historii rynku z HistData nową konwersją czasu. Bary, które w starych danych pochodziły z HistData
    (identyczne z dawną konwersją), są zastępowane nowymi; bary z Dukascopy zostają. Potem kontrola obcych odcinków,
    dziury → lista braków (uzupełni `update` z Dukascopy) i nowa wersja danych."""
    cfg = C.MARKETS[sym]
    if cfg["source"] != "dukascopy" or not (cfg.get("histdata") or sym in HISTDATA):
        log(f"  {sym}: nie pochodzi z HistData — przebudowa niepotrzebna")
        return None
    old = load_existing(sym)
    start_ms = pd.Timestamp(cfg["start"]).value // 10**6 - 40 * C.DAY
    nowe, stare = fetch_histdata(sym, start_ms, log, oba=True)
    if len(nowe) == 0:
        raise RuntimeError("HistData nie zwróciło danych — stare dane bez zmian")
    zostaw = old
    if len(old):
        st = stare[np.argsort(stare[:, 0], kind="stable")]
        i = np.minimum(np.searchsorted(st[:, 0], old[:, 0]), len(st) - 1)
        hit = (st[i, 0] == old[:, 0]) & (np.abs(st[i, 4] - old[:, 4]) <= 1e-9 * np.abs(old[:, 4]) + 1e-12)
        w_zakresie = (old[:, 0] >= st[0, 0]) & (old[:, 0] <= st[-1, 0])
        zg = float(hit[w_zakresie].mean()) if w_zakresie.any() else 1.0
        log(f"  {sym}: stare bary z HistData rozpoznane: {int(hit.sum())} z {int(w_zakresie.sum())} w zakresie HistData "
            f"({100 * zg:.2f}%); zostaje {int((~hit).sum())} barów z innych źródeł (Dukascopy)")
        if sym != "GER40" and zg < min_zgodnosc:
            raise RuntimeError(f"za mała zgodność starych danych z HistData ({100 * zg:.1f}%) — przerywam, dane bez zmian")
        zostaw = old[~hit]
    nowe, zle_obce = sanity_fix(sym, nowe)
    a = merge_save(sym, nowe, zostaw)          # przy tym samym czasie wygrywa Dukascopy (dopisane jako drugie)
    braki = set(_wczytaj_dni(sym, "missing")) | set(luki(sym, a))     # dni z obcego odcinka mają bary z Dukascopy
    _zapisz_dni(sym, "missing", braki)
    w = zapisz_wersje(sym, "przebudowa 2026-12-19: czas HistData jako Nowy Jork z czasem letnim, wyrównanie tygodni, dziury do uzupełnienia")
    d = diagnoza(sym, a)
    log(f"  {sym}: po przebudowie {len(a)} barów; brakujących dni {len(braki)}; miesiące z właściwą godziną: "
        f"{d['dobre']} z {d['miesiecy']}; wersja {w['wersja']}")
    return a


# ----------------------------------------------------------------------------- kontrola jakości
def sanity_fix(sym, a, lo=0.6, hi=1.67):
    """Wykrywa odcinki z cudzym instrumentem (np. HistData GRX/EUR 06.2020–12.2023 to w praktyce Euro Stoxx 50):
    para skoków ceny bar-do-baru w dół (< lo) i w górę (> hi). Usuwa bary z odcinka i zwraca listę dni do ponownego
    pobrania (z Dukascopy). Indeksy i metale nie zmieniają się o 40% w 5 minut, więc taki skok to błąd danych."""
    if len(a) < 3:
        return a, []
    c = a[:, 4]
    r = c[1:] / c[:-1]
    downs = list(np.flatnonzero(r < lo) + 1)
    ups = list(np.flatnonzero(r > hi) + 1)
    bad = np.zeros(len(a), bool)
    for i in downs:
        nxt = [j for j in ups if j > i]
        if nxt:
            bad[i:nxt[0]] = True
    if not bad.any():
        return a, []
    days = sorted({pd.Timestamp(int(x), unit="ms").normalize() for x in a[bad, 0]})
    days = [d for d in days if d.dayofweek != 5]
    print(f"  {sym}: UWAGA — usuwam {int(bad.sum())} barów z obcego odcinka "
          f"{pd.Timestamp(int(a[bad, 0][0]), unit='ms')} – {pd.Timestamp(int(a[bad, 0][-1]), unit='ms')}; "
          f"{len(days)} dni do ponownego pobrania", flush=True)
    return a[~bad], days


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
        budget = float(os.environ.get("LAB_DATA_BUDGET_MIN", "100")) * 60
        deadline = t0 + budget
        a_cur = old
        used = "dukascopy"
        if len(old) == 0 and (cfg.get("histdata") or sym in HISTDATA):
            log(f"  {sym}: pierwsze pobranie z HistData (historia M1)")
            hd = fetch_histdata(sym, start_ms, log)
            if len(hd):
                a_cur = merge_save(sym, a_cur, hd)
                used = "histdata+dukascopy"
                log(f"  {sym}: HistData {len(hd)} barów 5m, do {pd.Timestamp(a_cur[-1, 0], unit='ms')}")
        mpath = os.path.join(C.DATA, f"{sym}_missing.json")
        missing = [pd.Timestamp(x) for x in json.load(open(mpath))] if os.path.exists(mpath) else []
        if len(a_cur) and missing:                       # dni z listy braków, które mają już pełne dane, wypadają
            dz, ile = np.unique(a_cur[:, 0] // C.DAY, return_counts=True)
            pelne = set(pd.DatetimeIndex(pd.to_datetime(dz[ile >= 100] * C.DAY, unit="ms")))
            przed = len(missing)
            missing = [d for d in missing if d not in pelne]
            if len(missing) < przed:
                log(f"  {sym}: {przed - len(missing)} dni z listy braków ma już pełne dane — usuwam z listy")
                with open(mpath, "w") as f:
                    json.dump([f"{d:%Y-%m-%d}" for d in missing], f)
        if len(a_cur):                                   # dziury w środku historii (nie tylko na końcu)
            dz = luki(sym, a_cur, do=pd.Timestamp(int(a_cur[-1, 0]) - 3 * C.DAY, unit="ms").normalize())
            nowe_dz = sorted(set(dz) - set(missing))
            if nowe_dz:
                log(f"  {sym}: dziury w środku historii: {len(nowe_dz)} dni roboczych bez świec (np. {nowe_dz[0]:%Y-%m-%d})")
                missing = sorted(set(missing) | set(nowe_dz))
                with open(mpath, "w") as f:
                    json.dump([f"{d:%Y-%m-%d}" for d in missing], f)
        a_cur, bad_days = sanity_fix(sym, a_cur)
        if bad_days:
            np.save(path(sym), a_cur)
            missing = sorted(set(missing) | set(bad_days))
            with open(mpath, "w") as f:
                json.dump([f"{d:%Y-%m-%d}" for d in missing], f)
        log(f"  {sym}: test dostępu Dukascopy: " + "; ".join(probe_dukascopy(cfg["duka"])))
        s_ms = int(a_cur[-1, 0]) - 2 * C.DAY if len(a_cur) else start_ms
        d0 = pd.Timestamp(s_ms, unit="ms").normalize()
        d1 = pd.Timestamp.utcnow().tz_localize(None).normalize() - pd.Timedelta(days=1)
        tail = [d for d in pd.date_range(d0, d1, freq="D") if d.dayofweek != 5 and d not in set(missing)]
        todo = list(missing) + tail
        failed_all, done_days = [], 0
        for i in range(0, len(todo), 60):
            if time.time() > deadline:
                log(f"  {sym}: koniec budżetu czasu; zostało {len(todo) - i} dni na następną aktualizację")
                break
            porcja = todo[i:i + 60]
            got, failed = fetch_dukascopy(cfg["duka"], None, days=porcja)
            failed_all += failed
            done_days += len(porcja)
            z_danymi = set(pd.DatetimeIndex(pd.to_datetime(np.unique(got[:, 0] // C.DAY) * C.DAY, unit="ms"))) if len(got) else set()
            puste = [d for d in porcja if d not in set(failed) and d not in z_danymi and d.dayofweek < 5]
            if puste:                                    # Dukascopy też nic nie ma (święto) — nie pytamy ponownie
                _zapisz_dni(sym, "puste", _wczytaj_dni(sym, "puste") + puste)
            if len(got):
                got = match_scale(got, a_cur, cfg.get("duka_scale"))
                if got is None:
                    log(f"  {sym}: skala cen Dukascopy nie pasuje do historii — pomijam tę porcję")
                    continue
                a_cur = merge_save(sym, a_cur, got)
            left = [d for d in missing if d not in set(todo[:i + 60])]   # z listy braków jeszcze nieruszone
            with open(mpath, "w") as f:
                json.dump(sorted({f"{d:%Y-%m-%d}" for d in list(failed_all) + left}), f)
            print(f"    {sym}: Dukascopy {done_days}/{len(todo)} dni, braki {len(failed_all)} [{time.time() - t0:.0f} s]", flush=True)
        new = np.zeros((0, 6))
        log(f"  {sym}: razem {len(a_cur)} barów, do {pd.Timestamp(a_cur[-1, 0], unit='ms') if len(a_cur) else '-'} ({used})")
        return a_cur
    a = merge_save(sym, old, new) if len(new) else old
    log(f"  {sym}: +{len(new)} barów ({used}), razem {len(a)}, do {pd.Timestamp(a[-1, 0], unit='ms') if len(a) else '-'}"
        f" [{time.time() - t0:.0f} s]")
    if src == "binance" and sym.endswith("USDT"):   # funding dla każdego rynku USDT z kontraktem wieczystym (filtr funding_filter)
        try:
            fp = os.path.join(C.DATA, f"{sym}_funding.npy")
            f_old = np.load(fp) if os.path.exists(fp) else np.zeros((0, 2))
            # nowy plik: cała historia od startu rynku (start_ms przy aktualizacji to tylko ostatnie 2 dni)
            f_start = (int(f_old[-1, 0]) - 40 * C.DAY if len(f_old)
                       else pd.Timestamp(cfg["start"]).value // 10**6)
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


def write_manifest(failed=()):
    man = dict(updated=pd.Timestamp.utcnow().isoformat(), markets=info(), failed=list(failed))
    for sym in C.MARKETS:
        mp = os.path.join(C.DATA, f"{sym}_missing.json")
        if os.path.exists(mp) and man["markets"].get(sym):
            man["markets"][sym]["missing_days"] = len(json.load(open(mp)))
        wp = _plik(sym, "wersja")
        if os.path.exists(wp) and man["markets"].get(sym):
            man["markets"][sym]["wersja"] = json.load(open(wp)).get("wersja")
    with open(os.path.join(C.DATA, "manifest.json"), "w") as f:
        json.dump(man, f, indent=1)
    return man


def clean(sym):
    """Kontrola jakości istniejących danych: usuwa obce odcinki i dopisuje ich dni do listy braków."""
    a = load_existing(sym)
    a2, bad = sanity_fix(sym, a)
    if bad:
        np.save(path(sym), a2)
        mp = os.path.join(C.DATA, f"{sym}_missing.json")
        old = json.load(open(mp)) if os.path.exists(mp) else []
        with open(mp, "w") as f:
            json.dump(sorted(set(old) | {f"{d:%Y-%m-%d}" for d in bad}), f)
    print(f"{sym}: kontrola jakości — {'usunięto ' + str(len(bad)) + ' dni' if bad else 'bez zastrzeżeń'}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["update", "info", "manifest", "clean", "przebuduj", "diagnoza"])
    ap.add_argument("--markets", nargs="*", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "info":
        print(json.dumps(info(), indent=1))
        return
    if a.cmd == "manifest":
        print(json.dumps(write_manifest(), indent=1))
        return
    if a.cmd == "clean":
        for sym in (a.markets or list(C.MARKETS)):
            if os.path.exists(path(sym)):
                clean(sym)
        return
    if a.cmd == "diagnoza":
        for sym in (a.markets or [m for m, v in C.MARKETS.items() if v["source"] == "dukascopy"]):
            if os.path.exists(path(sym)):
                d = diagnoza(sym, load_existing(sym))
                print(f"{sym}: miesiące z właściwą godziną {d['dobre']} z {d['miesiecy']}; złe: {', '.join(d['zle'][:12])}"
                      f"{' …' if len(d['zle']) > 12 else ''}; dziury: {len(luki(sym, load_existing(sym)))}")
        return
    if a.cmd == "przebuduj":
        fails = []
        for sym in (a.markets or []):
            try:
                przebuduj(sym)
            except Exception as e:
                print(f"  {sym}: przebudowa NIEUDANA {type(e).__name__}: {e}", flush=True)
                fails.append(sym)
        if fails:
            sys.exit(1)
        return
    syms = a.markets or list(C.MARKETS)
    fails = []
    for sym in syms:
        try:
            update(sym)
        except Exception as e:
            print(f"  {sym}: BŁĄD {type(e).__name__}: {e}", flush=True)
            fails.append(sym)
    for sym in syms:
        print(f"{sym}: {'BŁĄD' if sym in fails else 'ok'}")
    if len(fails) == len(syms):
        sys.exit(1)


if __name__ == "__main__":
    main()
