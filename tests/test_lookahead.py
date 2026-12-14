"""Test zaglądania w przyszłość (look-ahead) dla WSZYSTKICH klocków z rejestru lab/blocks (wejścia, filtry, wyjścia).

Dla każdego klocka, każdego interwału z block.tfs (BTCUSDT) i 2-3 zestawów parametrów (pierwsze / środkowe / ostatnie
wartości list z block.space) liczymy wynik na wycinku danych (full) i na jego prefiksach df.iloc[:c] (part).
Wiersze [0, c) muszą być identyczne: tablice bool równe, liczby równe co do bitu (NaN == NaN), w wyniku-dict
pend_long/pend_short jak liczby, a pend_kind/pend_valid równe. Punkty cięcia: 8 losowych (stały seed na przypadek)
oraz gęste — 1, 2 i 3 bary po (maks.) 5 barach, w których pełny wynik daje sygnał; właśnie tam wychodzą
niepotwierdzone pivoty, okna centrowane i przesunięcia w przód. Statystyki z całej próby wychodzą na cięciach losowych.

test_harness_catches_leaks sprawdza, że sam test wykrywa celowo „przeciekające” klocki (inaczej zielony wynik
nic by nie znaczył). Klocki z needs=("funding",) są pomijane, gdy brak data/BTCUSDT_funding.npy, ale ich logika
jest sprawdzana na syntetycznych printach fundingu (test_lookahead_funding_synthetic, test_funding_alignment).

Uruchomienie: python -m pytest tests/test_lookahead.py -q
"""
import os, sys, zlib
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import config as C, engine as E
import lab.blocks as B

SYM = "BTCUSDT"
ROWS = {60: 6000, 240: 3000, "D": None}       # ostatnie N wierszy (None = wszystkie)
N_RANDOM = 8                                   # losowe punkty cięcia
N_SIG = 5                                      # ile barów z sygnałem dostaje gęste cięcia
DENSE = (1, 2, 3)                              # c = j + d: bar sygnału j jest ostatnim / przedostatnim / ... barem prefiksu
OUT_NAMES = {"entry": ("long", "short"), "filter": ("allow_long", "allow_short"), "exit": ("exit_long", "exit_short")}

HAVE_DATA = E.available(SYM)
REG = B.load_all()


# ----------------------------------------------------------------------------- przypadki
def param_sets(space):
    """Pierwsze, środkowe i ostatnie wartości każdej listy (bez powtórzeń)."""
    out = []
    for which in (0, 1, 2):
        p = {}
        for k, v in space.items():
            v = list(v)
            p[k] = v[0] if which == 0 else v[-1] if which == 2 else v[len(v) // 2]
        if p not in out:
            out.append(p)
    return out


def _case_id(name, tf, p):
    return f"{name}-{C.tf_label(tf)}-" + ",".join(f"{k}={v}" for k, v in p.items())


def _cases(names):
    out = []
    for name in sorted(names):
        b = REG[name]
        for tf in b.tfs:
            for p in param_sets(b.space):
                out.append(pytest.param(name, C.tf_key(tf), p, id=_case_id(name, tf, p)))
    return out


_DF = {}


def bars(tf):
    """Wycinek barów strategii (ostatnie ROWS[tf] wierszy, indeks od 0); trzymany w pamięci między testami."""
    k = C.tf_key(tf)
    if k not in _DF:
        df = E.bars(SYM, k)
        if ROWS.get(k):
            df = df.iloc[-ROWS[k]:]
        _DF[k] = df.reset_index(drop=True)
    return _DF[k]


def missing_needs(b):
    return [os.path.join(C.DATA, f"{SYM}_{n}.npy") for n in b.needs
            if not os.path.exists(os.path.join(C.DATA, f"{SYM}_{n}.npy"))]


# ----------------------------------------------------------------------------- porównanie
def as_outputs(out, kind, label):
    """Wynik klocka -> dict {nazwa: tablica albo skalar}."""
    if isinstance(out, dict):
        assert kind == "entry", f"{label}: wynik-dict (zlecenia oczekujące) jest dozwolony tylko dla wejść"
        assert "pend_long" in out or "pend_short" in out, f"{label}: dict bez pend_long/pend_short"
        return dict(out)
    assert isinstance(out, (tuple, list)) and len(out) == 2, \
        f"{label}: oczekiwano pary tablic {OUT_NAMES[kind]}, jest {type(out).__name__}"
    return dict(zip(OUT_NAMES[kind], out))


def _is_array(v):
    return v is not None and np.ndim(v) > 0


def first_mismatch(a, b):
    """Indeks pierwszego różniącego się wiersza albo None (liczby: bitowo, NaN == NaN)."""
    a, b = np.asarray(a), np.asarray(b)
    if a.dtype.kind in "fc" or b.dtype.kind in "fc":
        a, b = a.astype(float), b.astype(float)
        bad = ~((a == b) | (np.isnan(a) & np.isnan(b)))
    else:
        bad = a != b
    idx = np.flatnonzero(bad)
    return int(idx[0]) if len(idx) else None


def _ts(df, r):
    try:
        return pd.Timestamp(int(df.ts.iloc[r]), unit="ms").strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "?"


def compare(full, part, c, df, label):
    assert set(full) == set(part), f"{label}: przy cięciu c={c} inne klucze wyniku: {sorted(full)} vs {sorted(part)}"
    for key, fv in full.items():
        pv = part[key]
        if not _is_array(fv):
            assert (fv is None and pv is None) or (fv is not None and pv is not None and fv == pv), \
                f"{label}: '{key}' = {fv!r} na pełnych danych, a {pv!r} na prefiksie c={c}"
            continue
        assert _is_array(pv), f"{label}: '{key}' nie jest tablicą na prefiksie c={c}"
        pa = np.asarray(pv)
        assert len(pa) == c, f"{label}: '{key}' ma długość {len(pa)} na prefiksie o długości {c}"
        r = first_mismatch(np.asarray(fv)[:c], pa)
        assert r is None, (f"{label}: '{key}' różni się od wiersza {r} ({_ts(df, r)} UTC) przy cięciu c={c}: "
                           f"pełne={np.asarray(fv)[r]!r}, prefiks={pa[r]!r} — wartość baru zależy od barów >= {c}")


def signal_rows(outs, n=N_SIG, both_edges=False):
    """Do n barów z sygnałem, rozłożonych równo po próbie i na zmianę z każdego wyjścia.
    Sygnał: bool — bar włączenia (False -> True), a przy both_edges (stany, filtry) także bar wyłączenia;
    liczby (poziomy zleceń) — każdy bar z wartością."""
    per = []
    for v in outs.values():
        if not _is_array(v):
            continue
        a = np.asarray(v)
        if a.dtype.kind == "f":
            rows = np.flatnonzero(~np.isnan(a))
        else:
            on = a.astype(bool)
            prev = np.r_[False, on[:-1]]
            rows = np.flatnonzero((on != prev) if both_edges else (on & ~prev))
        if len(rows):
            pick = np.unique(np.linspace(0, len(rows) - 1, min(n, len(rows))).round().astype(int))
            per.append(list(rows[pick]))
    out = []
    while per and len(out) < n:
        for lst in per:
            if lst and len(out) < n:
                j = int(lst.pop(0))
                if j not in out:
                    out.append(j)
        per = [lst for lst in per if lst]
    return sorted(out)


def check_causal(fn, kind, df, params, label, seed, both_edges=False):
    """Główna procedura: zwraca listę sprawdzonych punktów cięcia; AssertionError z opisem przy pierwszej różnicy."""
    K = len(df)
    full = as_outputs(fn(df.copy(), **params), kind, label)
    for key, v in full.items():
        if _is_array(v):
            assert len(v) == K, f"{label}: '{key}' ma długość {len(v)}, a barów jest {K}"
    rng = np.random.default_rng(seed)
    cuts = {int(x) for x in rng.integers(1, K, N_RANDOM)}
    sig = signal_rows(full, both_edges=both_edges)
    cuts |= {j + d for j in sig for d in DENSE if j + d < K}
    for c in sorted(cuts):
        try:
            out = fn(df.iloc[:c].reset_index(drop=True), **params)
        except Exception as e:
            raise AssertionError(f"{label}: wyjątek na prefiksie c={c}: {type(e).__name__}: {e}") from e
        compare(full, as_outputs(out, kind, label), c, df, label)
    return sorted(cuts), sig


# ----------------------------------------------------------------------------- testy
pytestmark = pytest.mark.skipif(not HAVE_DATA, reason=f"brak data/{SYM}_5m.npy")


def test_all_block_files_load():
    broken = getattr(B, "BROKEN", {})
    assert not broken, f"pliki klocków nie wczytały się: {broken}"
    assert REG, "pusty rejestr klocków"


@pytest.mark.parametrize("name,tf,params", _cases(REG))
def test_lookahead(name, tf, params):
    b = REG[name]
    miss = missing_needs(b)
    if miss:
        pytest.skip(f"brak danych: {', '.join(miss)}")
    label = f"{name} [{C.tf_label(tf)}] {params}"
    check_causal(b.fn, b.kind, bars(tf), params, label, zlib.crc32(label.encode()),
                 both_edges=(b.kind == "filter" or b.mode == "state"))


@pytest.mark.parametrize("name", sorted(REG))
def test_output_contract(name):
    """Kształt wyniku (pierwsze parametry, pierwszy interwał): tablice bool długości K albo dict zleceń; df bez zmian."""
    b = REG[name]
    if missing_needs(b):
        pytest.skip("brak danych dodatkowych")
    tf = C.tf_key(b.tfs[0])
    base = bars(tf)
    df = base.copy(deep=True)
    p = param_sets(b.space)[0]
    out = b.fn(df, **p)
    assert df.equals(base) and list(df.columns) == list(base.columns), f"{name}: klocek modyfikuje przekazany df"
    K = len(df)
    if isinstance(out, dict):
        assert b.kind == "entry"
        for k in ("pend_long", "pend_short"):
            if out.get(k) is not None:
                a = np.asarray(out[k])
                assert a.shape == (K,) and a.dtype.kind == "f", f"{name}: {k} musi być tablicą float długości {K}"
        assert out.get("pend_kind", "stop") in ("stop", "limit"), f"{name}: pend_kind {out.get('pend_kind')!r}"
        pv = out.get("pend_valid", 1)
        assert int(pv) == pv and pv >= 1, f"{name}: pend_valid {pv!r}"
        return
    assert isinstance(out, (tuple, list)) and len(out) == 2, f"{name}: oczekiwano pary tablic"
    for k, a in zip(OUT_NAMES[b.kind], out):
        if a is None and b.kind == "entry":
            continue
        a = np.asarray(a)
        # compose robi np.asarray(x, bool): NaN w tablicy float byłby wtedy True
        assert a.shape == (K,) and a.dtype == bool, f"{name}: '{k}' musi być tablicą bool długości {K} (jest {a.dtype}, {a.shape})"


# ----------------------------------------------------------------------------- czy test w ogóle łapie przecieki
def _leak_future(df):
    """Jutrzejsze zamknięcie znane dziś."""
    c = df.c.values
    up = np.r_[c[1:] > c[:-1], False]
    return up, np.zeros(len(df), bool)


def _leak_unconfirmed_pivot(df, r=3):
    """Pułapka pivotów: szczyt z oknem centrowanym (r barów w prawo) użyty już na barze szczytu, a nie r barów później."""
    h, c = df.h.values, df.c.values
    win = pd.Series(h).rolling(2 * r + 1, center=True, min_periods=1).max().values
    lvl = pd.Series(np.where(h >= win, h, np.nan)).ffill().values
    above = c > lvl
    return above & ~np.r_[False, above[:-1]], np.zeros(len(df), bool)


def _leak_global_norm(df):
    """Normalizacja średnią i odchyleniem z całej próby."""
    c = df.c.values
    with np.errstate(divide="ignore", invalid="ignore"):
        z = (c - c.mean()) / c.std()
    return z < -1, z > 1


@pytest.mark.parametrize("leak", [_leak_future, _leak_unconfirmed_pivot, _leak_global_norm], ids=lambda f: f.__name__)
@pytest.mark.parametrize("tf", [60, "D"])
def test_harness_catches_leaks(leak, tf):
    with pytest.raises(AssertionError, match="różni się"):
        check_causal(leak, "entry", bars(tf), {}, f"{leak.__name__} [{tf}]", 1)


# ----------------------------------------------------------------------------- funding na danych syntetycznych
FUND_NAMES = sorted(n for n, b in REG.items() if "funding" in b.needs)
H8 = 8 * 3600000


def _write_synthetic_funding(path, df, seed=7):
    """Printy co 8 h (z kilkoma ms opóźnienia jak w Binance) z 3-dniową luką w środku wycinka."""
    t0 = (int(df.ts.iloc[0]) // H8 - 30) * H8
    t1 = int(df.ts.iloc[-1]) + 3 * C.DAY
    fts = np.arange(t0, t1, H8, dtype=np.int64)
    rng = np.random.default_rng(seed)
    mid = int(df.ts.iloc[len(df) // 2])
    keep = (fts < mid) | (fts > mid + 3 * C.DAY)
    fts = fts[keep] + rng.integers(0, 5, keep.sum())
    rate = rng.normal(1e-4, 2e-4, len(fts))
    np.save(path, np.column_stack([fts.astype(float), rate]))


@pytest.mark.parametrize("name,tf,params", _cases(FUND_NAMES))
def test_lookahead_funding_synthetic(name, tf, params, tmp_path, monkeypatch):
    b = REG[name]
    df = bars(tf)                                   # bary wczytane przed podmianą katalogu danych
    _write_synthetic_funding(tmp_path / f"{SYM}_funding.npy", df)
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    label = f"{name} [{C.tf_label(tf)}] {params} (funding syntetyczny)"
    check_causal(b.fn, b.kind, df, params, label, zlib.crc32(label.encode()), both_edges=True)


@pytest.mark.skipif("funding_filter" not in REG, reason="brak klocka funding_filter")
def test_funding_alignment(tmp_path, monkeypatch):
    """Print z ts == zamknięcie baru jest użyty dla tego baru, print 1 ms po zamknięciu — dopiero dla następnego;
    print starszy niż doba nie daje zgody."""
    df = bars(60).iloc[:60].reset_index(drop=True)
    close = df.ts.values.astype(np.int64) + 3600000
    p1, p2 = int(close[10]), int(close[20]) + 1               # print równo na zamknięciu baru 10 i 1 ms po barze 20
    np.save(tmp_path / f"{SYM}_funding.npy", np.array([[p1, 0.001], [p2, -0.001]], float))
    monkeypatch.setattr(C, "DATA", str(tmp_path))
    al, as_ = REG["funding_filter"].fn(df, m=1, th_long=0.0001)
    use1 = (close >= p1) & (close < p2)                       # funding +0,1%: longi przegrzane, short dozwolony
    use2 = (close >= p2) & (close - p2 <= C.DAY)              # funding -0,1%: long dozwolony; starszy niż doba -> nic
    assert use1[10] and not use1[9] and use1[20] and use2[21]
    assert (as_ == use1).all() and (al == use2).all()
    assert not al[:10].any() and not as_[:10].any()            # przed pierwszym printem: brak zgody
    assert not (al | as_)[~(use1 | use2)].any()
