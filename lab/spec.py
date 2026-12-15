"""Hipotezy (specyfikacje) i siatki parametrów.

Format pliku queue/*.yaml (przykład):

    id: donchian_btc_1d               # unikalny identyfikator (litery, cyfry, _)
    title: Wybicie Donchiana na BTC 1D z filtrem trendu
    author: koordynator               # kto dodał: koordynator | agent-analityk | generator | uzytkownik
    source: raport 26.11, punkt 1     # skąd pomysł
    priority: 3                       # 1 = najpilniejsze ... 9
    markets: [BTCUSDT]
    tfs: [D]                          # 60, 240, D
    side: long                        # long | short | both
    entry: {block: donchian_breakout, params: {n: [20, 55, 100]}}     # params opcjonalne (domyślnie siatka klocka)
    filters:
      - {block: trend_sma, params: {n: [100, 200]}}
    exit:
      sl_atr: [2, 3, 4]               # SL w ATR(14) baru strategii   (albo sl_pct: [0.02, 0.05])
      tp_r: [0, 3]                    # TP w wielokrotnościach ryzyka (0 = bez TP)
      trail_atr: [0, 4]               # stop podążający w ATR (0 = brak)
      hold: [0]                       # limit czasu w barach strategii (0 = brak)
      be_r: [0]                       # przesunięcie SL na wejście po be_r R (0 = brak)
      signal: {block: ma_exit, params: {n: [20]}}   # opcjonalne wyjście sygnałem
    notes: dowolny komentarz

Alternatywnie strategia własna (gdy klocki nie wystarczą):

    custom: {module: nazwa_pliku_w_lab_custom, params: {a: [1, 2], b: [3]}}

    gdzie lab/custom/<module>.py ma funkcję strategy(df, **params) -> dict argumentów engine.run
    (long_sig, short_sig, sl, tp, exit_long, exit_short, trail, max_hold_bars, be_r, pend_long, ...).
"""
import glob, hashlib, itertools, json, os, re
import numpy as np
import yaml
from . import config as C
from .blocks import get as get_block

DEFAULT_EXIT = {"sl_atr": [1.5, 2.5, 4.0], "tp_r": [0, 2, 4], "trail_atr": [0, 3], "hold": [0], "be_r": [0]}
DEFAULT_EXIT_STATE = {"sl_atr": [2.0, 4.0], "tp_r": [0], "trail_atr": [0], "hold": [0], "be_r": [0]}
EXIT_KEYS = ("sl_atr", "sl_pct", "tp_r", "trail_atr", "hold", "be_r")


class SpecError(ValueError):
    pass


def _as_list(v):
    return list(v) if isinstance(v, (list, tuple)) else [v]


def normalize(raw, path=None):
    """Sprawdza i uzupełnia specyfikację. Zwraca dict z kluczami: id, title, markets, tfs, side, entry, filters, exit, ..."""
    s = dict(raw)
    if not s.get("id") or not re.fullmatch(r"[A-Za-z0-9_\-]+", str(s["id"])):
        raise SpecError(f"brak poprawnego 'id' ({path})")
    s["id"] = str(s["id"])
    s.setdefault("title", s["id"])
    s.setdefault("author", "nieznany")
    s.setdefault("source", "")
    s["priority"] = int(s.get("priority", 5))
    # ścieżka: "glowny" (dotychczasowe laboratorium) albo "nowosci" (dział nowości: inne rynki i mechanizmy)
    s["track"] = "nowosci" if (str(s.get("track", "")) == "nowosci" or (path and "/nowosci/" in str(path).replace("\\", "/"))) else "glowny"
    s["markets"] = [m for m in _as_list(s.get("markets", ["BTCUSDT"]))]
    for m in s["markets"]:
        if m not in C.MARKETS:
            raise SpecError(f"nieznany rynek {m} w {s['id']}")
    s["tfs"] = [C.tf_key(t) for t in _as_list(s.get("tfs", [240]))]
    s["side"] = s.get("side", "both")
    if s["side"] not in ("long", "short", "both"):
        raise SpecError(f"side musi być long/short/both ({s['id']})")
    if "custom" in s:
        cu = dict(s["custom"])
        if not cu.get("module"):
            raise SpecError("custom.module wymagane")
        import importlib
        try:
            mod = importlib.import_module(f"lab.custom.{cu['module']}")
        except ImportError as e:
            raise SpecError(f"nie ma modułu lab/custom/{cu['module']}.py ({e})")
        if not hasattr(mod, "strategy"):
            raise SpecError(f"lab/custom/{cu['module']}.py nie ma funkcji strategy()")
        cu["params"] = {k: _as_list(v) for k, v in (cu.get("params") or getattr(mod, "SPACE", {})).items()}
        s["custom"] = cu
        return s
    if "entry" not in s:
        raise SpecError(f"brak 'entry' albo 'custom' ({s['id']})")
    e = dict(s["entry"])
    eb = get_block(e["block"])
    if eb.kind != "entry":
        raise SpecError(f"{e['block']} nie jest klockiem wejścia")
    e["params"] = {k: _as_list(v) for k, v in (e.get("params") or eb.space).items()}
    s["entry"] = e
    fl = []
    for f in s.get("filters") or []:
        f = dict(f)
        fb = get_block(f["block"])
        if fb.kind != "filter":
            raise SpecError(f"{f['block']} nie jest filtrem")
        f["params"] = {k: _as_list(v) for k, v in (f.get("params") or fb.space).items()}
        fl.append(f)
    s["filters"] = fl
    x = dict(s.get("exit") or {})
    base = DEFAULT_EXIT_STATE if eb.mode == "state" else DEFAULT_EXIT
    ex = {}
    has_sl = ("sl_atr" in x) or ("sl_pct" in x)
    for k in EXIT_KEYS:
        if k in x:
            ex[k] = _as_list(x[k])
        elif k in base and not (k == "sl_atr" and has_sl):
            ex[k] = list(base[k])
    if "signal" in x and x["signal"]:
        sg = dict(x["signal"])
        sb = get_block(sg["block"])
        if sb.kind != "exit":
            raise SpecError(f"{sg['block']} nie jest klockiem wyjścia")
        sg["params"] = {k: _as_list(v) for k, v in (sg.get("params") or sb.space).items()}
        ex["signal"] = sg
    s["exit"] = ex
    return s


def param_lists(s):
    """Uporządkowane listy parametrów z prefiksami: e.<p>, f<i>.<p>, x.<p>, xs.<p>, c.<p> (custom)."""
    pl = {}
    if "custom" in s:
        for k, v in s["custom"]["params"].items():
            pl[f"c.{k}"] = v
        return pl
    for k, v in s["entry"]["params"].items():
        pl[f"e.{k}"] = v
    for i, f in enumerate(s["filters"]):
        for k, v in f["params"].items():
            pl[f"f{i}.{k}"] = v
    for k in EXIT_KEYS:
        if k in s["exit"]:
            pl[f"x.{k}"] = s["exit"][k]
    if "signal" in s["exit"]:
        for k, v in s["exit"]["signal"]["params"].items():
            pl[f"xs.{k}"] = v
    return pl


def grid_size(pl):
    return int(np.prod([len(v) for v in pl.values()])) if pl else 1


def has_exit(p, s=None):
    """Czy zestaw ma jakiekolwiek wyjście oprócz SL? Wejście-zdarzenie bez TP, trailingu, limitu czasu i wyjścia
    sygnałem trzymałoby pozycję latami, do trafienia SL — takie zestawy pomijamy."""
    if s is not None:
        if "custom" in s or "signal" in s.get("exit", {}):
            return True
        if get_block(s["entry"]["block"]).mode == "state":
            return True
    elif not any(k.startswith("x.") for k in p):
        return True
    return any(float(p.get(k, 0) or 0) > 0 for k in ("x.tp_r", "x.trail_atr", "x.hold")) or any(k.startswith("xs.") for k in p)


def expand(pl, max_n, seed=0, s=None):
    """Wszystkie poprawne zestawy albo losowa próbka max_n (stała dla danego seed)."""
    keys = list(pl)
    total = grid_size(pl)
    if total <= max_n * 3:
        allc = [dict(zip(keys, vals)) for vals in itertools.product(*[pl[k] for k in keys])]
        allc = [p for p in allc if has_exit(p, s)]
        if len(allc) <= max_n:
            return allc
        rng = np.random.default_rng(seed)
        return [allc[i] for i in sorted(rng.choice(len(allc), max_n, replace=False))]
    rng = np.random.default_rng(seed)
    pick, tries = set(), 0
    while len(pick) < max_n and tries < max_n * 50:
        tries += 1
        ix = tuple(int(rng.integers(0, len(pl[k]))) for k in keys)
        if has_exit({k: pl[k][j] for k, j in zip(keys, ix)}, s):
            pick.add(ix)
    return [{k: pl[k][j] for k, j in zip(keys, ix)} for ix in sorted(pick)]


def valid_grid_size(pl, s=None):
    total = grid_size(pl)
    if total > 200000:
        return total
    keys = list(pl)
    return sum(1 for vals in itertools.product(*[pl[k] for k in keys]) if has_exit(dict(zip(keys, vals)), s))


def neighbors(pl, p, s=None):
    """Zestawy różniące się o jeden krok w jednym parametrze (tylko poprawne)."""
    out = []
    for k, lst in pl.items():
        if len(lst) < 2:
            continue
        try:
            j = lst.index(p[k])
        except ValueError:
            continue
        for jj in (j - 1, j + 1):
            if 0 <= jj < len(lst):
                q = dict(p); q[k] = lst[jj]
                if has_exit(q, s):
                    out.append(q)
    return out


def pkey(p):
    return json.dumps(p, sort_keys=True, default=str)


def structure_hash(s, sym, tf):
    """Odcisk struktury hipotezy (bez wartości parametrów) — do wykrywania powtórek."""
    if "custom" in s:
        core = {"custom": s["custom"]["module"], "params": s["custom"]["params"]}
    else:
        core = {"entry": s["entry"], "filters": s["filters"], "exit": s["exit"]}
    core.update(sym=sym, tf=str(tf), side=s["side"])
    return hashlib.sha1(json.dumps(core, sort_keys=True, default=str).encode()).hexdigest()[:12]


def strategy_hash(s, sym, tf, p):
    """Odcisk konkretnej strategii (struktura + wartości parametrów) — do HOLDOUT i finalistów."""
    return hashlib.sha1((structure_hash(s, sym, tf) + pkey(p)).encode()).hexdigest()[:12]


def load_queue(qdir=None):
    """Wszystkie specyfikacje z queue/ (rekurencyjnie). Zwraca (lista spec, lista błędów)."""
    qdir = qdir or C.QUEUE
    specs, errs, seen = [], [], {}
    paths = glob.glob(os.path.join(qdir, "**", "*.yaml"), recursive=True) + \
        glob.glob(os.path.join(qdir, "**", "*.jsonl"), recursive=True)
    for path in sorted(paths):
        try:
            with open(path, encoding="utf-8") as f:
                if path.endswith(".jsonl"):
                    docs = [json.loads(ln) for ln in f if ln.strip()]
                else:
                    raw = yaml.safe_load(f)
                    docs = raw if isinstance(raw, list) else [raw]
            for d in docs:
                try:
                    s = normalize(d, path)
                except Exception as e:
                    errs.append((os.path.relpath(path, C.ROOT) + f" [{(d or {}).get('id', '?')}]", str(e)[:300]))
                    continue
                if s["id"] in seen:
                    errs.append((os.path.relpath(path, C.ROOT) + f" [{s['id']}]", f"zduplikowane id (pierwsze w {seen[s['id']]})"))
                    continue
                s["_path"] = os.path.relpath(path, C.ROOT)
                seen[s["id"]] = s["_path"]
                specs.append(s)
        except Exception as e:
            errs.append((os.path.relpath(path, C.ROOT), str(e)[:300]))
    return specs, errs


def describe(s):
    """Krótki opis struktury po polsku (do panelu)."""
    if "custom" in s:
        return f"strategia własna: {s['custom']['module']}"
    parts = [s["entry"]["block"]]
    parts += [f"+ {f['block']}" for f in s["filters"]]
    x = s["exit"]
    ex = []
    if "sl_atr" in x:
        ex.append("SL ATR")
    if "sl_pct" in x:
        ex.append("SL %")
    if any(v for v in x.get("tp_r", [0])):
        ex.append("TP R")
    if any(v for v in x.get("trail_atr", [0])):
        ex.append("trailing")
    if any(v for v in x.get("hold", [0])):
        ex.append("czas")
    if "signal" in x:
        ex.append(x["signal"]["block"])
    return " ".join(parts) + (" | wyjście: " + ", ".join(ex) if ex else "")
