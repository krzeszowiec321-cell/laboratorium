"""Kryteria protokołu (c1..c11) i testy: plateau, PBO, losowe wejścia, deflowany Sharpe, szacunek miesięczny.

c1  liczba transakcji: TRAIN >= 60 i VALID >= 30 (świece dzienne: 25/20)
c2  R/transakcję >= 0,05 w TRAIN i w VALID (koszty bazowe)
c3  co najmniej 60% lat (TRAIN+VALID) na plusie
c4  plateau: mediana wyniku sąsiednich zestawów > 0 i >= 60% sąsiadów na plusie (krypto: 70%)
c5  koszty x2: R/transakcję > 0 w TRAIN i VALID
c6  niezależność: co najmniej połowa rynków kontrolnych (>= 30 transakcji; dzienne 20) na plusie; bez danych: 4/4 podokresy
c7  PBO rodziny (CSCV, <= 200 zestawów) <= 0,3
c8  istotność: statystyka t (TRAIN+VALID) >= 2 i suma R w VALID >= 8 R/rok (dzienne: 4 R/rok)
c9  losowe wejścia (ta sama strona, czas trzymania, ryzyko): p <= 0,05
c10 koszty wykonania: R/transakcję > 0 w TRAIN i VALID (krypto w USDT: MEXC taker 0,04%; pary krypto: MEXC ×2, dwie nogi; FX, surowce, indeksy: koszty rynku ×2)
c11 deflowany Sharpe (Bailey, López de Prado) >= 0,95; liczba prób = efektywna liczba niezależnych zestawów
    w całym laboratorium (suma po przebiegach, z korelacji dziennych wyników), wariancja = ze wszystkich zestawów
"""
import itertools, math
import numpy as np, pandas as pd
from scipy.stats import norm
from . import config as C, engine as E

CRITERIA = {
    "c1": "liczba transakcji",
    "c2": "R/transakcję w TRAIN i VALID",
    "c3": "lata na plusie",
    "c4": "plateau parametrów",
    "c5": "koszty x2",
    "c6": "rynek kontrolny",
    "c7": "PBO",
    "c8": "istotność",
    "c9": "losowe wejścia",
    "c10": "koszty wykonania",
    "c11": "deflowany Sharpe",
}


def pre(ev, tfk):
    """c1..c3 dla jednego wiersza wyników."""
    c1 = ev["train_n"] >= C.CRIT["min_train_n"][tfk] and ev["valid_n"] >= C.CRIT["min_valid_n"][tfk]
    tr, va = ev["train_Rtr"], ev["valid_Rtr"]
    c2 = (not pd.isna(tr)) and (not pd.isna(va)) and tr >= C.CRIT["min_rtr"] and va >= C.CRIT["min_rtr"]
    c3 = ev["years"] > 0 and ev["years_pos"] >= math.ceil(C.CRIT["years_frac"] * ev["years"])
    return bool(c1), bool(c2), bool(c3)


def score(ev):
    """Ranking: min(R/tr TRAIN, VALID) x sqrt(min(transakcji/rok TRAIN, VALID))."""
    try:
        m = min(ev["train_Rtr"], ev["valid_Rtr"])
        f = min(ev["train_per_year"], ev["valid_per_year"])
        if pd.isna(m) or f <= 0:
            return -9.0
        return float(m * math.sqrt(f))
    except Exception:
        return -9.0


def plateau(results, pl, p, neighbors_fn):
    vals = []
    for q in neighbors_fn(pl, p):
        r = results.get(_k(q))
        if r is not None and not pd.isna(r["tv_Rtr"]):
            vals.append(r["tv_Rtr"])
    if not vals:
        return float("nan"), float("nan"), 0
    v = np.array(vals)
    return float(np.median(v)), float((v > 0).mean()), len(v)


def _k(p):
    import json
    return json.dumps(p, sort_keys=True, default=str)


def pbo(M, S=10):
    """Prawdopodobieństwo przeuczenia (CSCV). M: DataFrame dni x zestawy (dzienny R)."""
    M = M.fillna(0.0).values
    T, N = M.shape
    if N < 4 or T < S * 20:
        return float("nan")
    edges = np.linspace(0, T, S + 1).astype(int)
    B = np.array([M[edges[k]:edges[k + 1]].sum(0) for k in range(S)])
    Q = np.array([(M[edges[k]:edges[k + 1]] ** 2).sum(0) for k in range(S)])
    L = np.diff(edges)
    lam = []
    for isb in itertools.combinations(range(S), S // 2):
        isb = list(isb)
        osb = [k for k in range(S) if k not in isb]

        def sharpe(ix):
            n = L[ix].sum(); s = B[ix].sum(0); q = Q[ix].sum(0)
            mu = s / n
            return mu / np.sqrt(np.maximum(q / n - mu ** 2, 1e-12))
        si, so = sharpe(isb), sharpe(osb)
        best = int(np.argmax(si))
        w = (so < so[best]).mean() + 0.5 * (so == so[best]).mean() - 0.5 / N
        w = min(max(w, 1e-6), 1 - 1e-6)
        lam.append(math.log(w / (1 - w)))
    return float((np.array(lam) <= 0).mean())


def daily_matrix(series_by_key):
    M = pd.DataFrame(series_by_key).sort_index()
    if M.empty:
        return M
    full = pd.date_range(M.index.min(), M.index.max(), freq="D")
    return M.reindex(full).fillna(0.0)


def random_entry_test(t, sym, tf, n_sims=300, seed=7):
    """Czy moment wejścia daje coś ponad dryf rynku? Losowe wejścia na zamknięciach barów strategii z tego samego roku,
    ta sama strona, ten sam czas trzymania (bary 5m) i ryzyko w % ceny; wyjście po czasie; koszty jak w silniku.
    Zwraca (p, mediana średniego R losowych wejść). p = odsetek symulacji ze średnim R >= strategii."""
    tv = t[t.ets < C.VALID_END]
    if len(tv) < 10:
        return float("nan"), float("nan")
    b = E.load(sym)
    df = E.bars(sym, tf)
    n = b["n"]
    cand = df.nxt.values[df.nxt.values < n]
    cy = pd.to_datetime(b["ts"][cand], unit="ms").year.values
    cfg = b["cfg"]
    H = (tv.xi - tv.ei).values.astype(np.int64)
    side = tv.side.values
    riskf = (tv.risk / tv.ep).values
    ty = pd.to_datetime(tv.ets, unit="ms").dt.year.values
    o, ao, ts = b["o"], b["ao"], b["ts"]
    comm, slip = cfg["comm"], cfg["slip"]
    rng = np.random.default_rng(seed)
    E_idx = np.empty((n_sims, len(tv)), np.int64)
    for y in np.unique(ty):
        m = np.flatnonzero(ty == y)
        pool = cand[cy == y]
        if len(pool) == 0:
            pool = cand
        E_idx[:, m] = pool[rng.integers(0, len(pool), size=(n_sims, len(m)))]
    X_idx = np.minimum(E_idx + H[None, :], n - 1)
    days = (ts[X_idx] - ts[E_idx]) / C.DAY
    epL = ao[E_idx] * (1 + comm + slip); xpL = o[X_idx] * (1 - comm - slip)
    epS = o[E_idx] * (1 - comm - slip); xpS = ao[X_idx] * (1 + comm + slip)
    pnlL = (xpL - epL) / epL - cfg["fin_l"] * days
    pnlS = (epS - xpS) / epS - cfg["fin_s"] * days
    pnl = np.where(side[None, :] == 1, pnlL, pnlS)
    means = (pnl / riskf[None, :]).mean(1)
    return float((means >= tv.R.mean()).mean()), float(np.median(means))


def daily_sr(t):
    """Dzienny Sharpe (bez annualizacji) z dziennego R w TRAIN+VALID (dni bez transakcji = 0)."""
    tv = t[t.ets < C.VALID_END]
    if len(tv) < 5:
        return float("nan"), 0, 0.0, 3.0
    d = E.daily_R(tv)
    full = pd.date_range(d.index.min(), d.index.max(), freq="D")
    x = d.reindex(full).fillna(0.0).values
    sd = x.std(ddof=1)
    if sd <= 0:
        return float("nan"), len(x), 0.0, 3.0
    sr = x.mean() / sd
    z = (x - x.mean()) / sd
    return float(sr), len(x), float((z ** 3).mean()), float((z ** 4).mean())


def dsr(sr, T, skew, kurt, n_trials, var_sr):
    """Deflowany Sharpe: P(prawdziwy SR > oczekiwane maksimum z n_trials prób przy wariancji var_sr)."""
    if pd.isna(sr) or T < 30:
        return float("nan")
    g = 0.5772156649
    N = max(int(n_trials), 2)
    sr0 = math.sqrt(max(var_sr, 1e-12)) * ((1 - g) * norm.ppf(1 - 1.0 / N) + g * norm.ppf(1 - 1.0 / (N * math.e)))
    den = 1 - skew * sr + (kurt - 1) / 4.0 * sr ** 2
    if den <= 0:
        return float("nan")
    return float(norm.cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(den)))


def subperiods(t, sym, k=4):
    tv = t[t.ets < C.VALID_END]
    t0 = pd.Timestamp(C.MARKETS[sym]["start"]).value // 10**6
    edges = np.linspace(t0, C.VALID_END, k + 1)
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        out.append(float(tv[(tv.ets >= a) & (tv.ets < b)].R.sum()))
    return out


def monthly_estimate(t, sym):
    """Szacunek (w próbie, TRAIN+VALID): ryzyko na transakcję dobrane tak, by historyczne obsunięcie = 20%.
    Bez procentu składanego. Zwraca dict(risk_pct, monthly_pct, dd_R, R_per_year, monthly_at_1pct)."""
    tv = t[t.ets < C.VALID_END]
    if len(tv) == 0:
        return {}
    r = tv.R.values[np.argsort(tv.xts.values, kind="stable")]
    cum = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.r_[0, cum]) - np.r_[0, cum]))
    sp = E.spans(sym)
    yrs = sp["train"] + sp["valid"]
    rpy = float(r.sum() / yrs)
    risk = min(C.TARGET_DD / max(dd, 1.0), 0.05)
    return dict(risk_pct=round(100 * risk, 2), monthly_pct=round(100 * rpy * risk / 12, 2), dd_R=round(dd, 1),
                R_per_year=round(rpy, 1), monthly_at_1pct=round(rpy / 12, 2), dd_at_1pct=round(dd, 1))


def equity_monthly(t):
    """Skumulowane R na koniec każdego miesiąca (TRAIN+VALID) — do wykresu w panelu."""
    tv = t[t.ets < C.VALID_END]
    if len(tv) == 0:
        return []
    m = pd.to_datetime(tv.xts, unit="ms").dt.to_period("M")
    s = tv.groupby(m.values).R.sum().sort_index()
    full = pd.period_range(s.index.min(), s.index.max(), freq="M")
    s = s.reindex(full).fillna(0.0).cumsum()
    return [[str(k), round(float(v), 2)] for k, v in s.items()]


def effective_trials(M):
    """Efektywna liczba niezależnych prób w jednej rodzinie zestawów (współczynnik udziału wartości własnych macierzy
    korelacji dziennych wyników) oraz dzienne Sharpe wszystkich zestawów (do wariancji w deflowanym Sharpe)."""
    if M is None or M.empty:
        return 1.0, []
    X = M.values
    sd = X.std(0, ddof=1)
    srs = [float(X[:, j].mean() / sd[j]) if sd[j] > 0 else None for j in range(X.shape[1])]
    ok = sd > 0
    if ok.sum() < 2:
        return 1.0, srs
    Cm = np.corrcoef(X[:, ok], rowvar=False)
    Cm = np.nan_to_num(Cm, nan=0.0)
    lam = np.clip(np.linalg.eigvalsh(Cm), 0, None)
    n_eff = float(lam.sum() ** 2 / max((lam ** 2).sum(), 1e-12))
    return max(1.0, min(n_eff, float(ok.sum()))), srs
