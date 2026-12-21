"""Generator hipotez: gdy w kolejce nie ma nic od ludzi ani agentów, tworzy nową hipotezę sam.

Tryby:
- losowa   — nowe połączenie klocków (wejście + 0-1 filtr + styl wyjścia), preferuje klocki i rynki sprawdzane rzadziej
- mutacja  — wariant obiecującej hipotezy z rankingu (inny filtr, inne wyjście, sąsiedni interwał, druga strona)
- transfer — najlepsza hipoteza na innym rynku albo interwale (czy pomysł działa poza miejscem, gdzie go znaleziono)

Wygenerowane hipotezy są dopisywane do queue/auto/RRRR-MM.jsonl (jedna linia = jedna hipoteza), więc wszystko jest jawne.
"""
import copy, datetime as dt, json, os
import numpy as np
from . import config as C, engine as E, spec as SP, store
from .blocks import by_kind

MAX_MUTATIONS = 3   # ile wariantów generator robi z jednego przebiegu (resztę zostawia agentom)
MAX_TRANSFERS = 3   # ile przeniesień na inne rynki z jednego przebiegu

EXIT_STYLES = {
    "trend":    {"sl_atr": [2.0, 3.0, 4.0], "tp_r": [0], "trail_atr": [0, 3, 5], "hold": [0]},
    "cel":      {"sl_atr": [1.5, 2.5], "tp_r": [1.5, 3.0], "trail_atr": [0], "hold": [0]},
    "czas":     {"sl_atr": [2.0, 3.0], "tp_r": [0], "trail_atr": [0], "hold": [5, 10, 20]},
    "mieszane": {"sl_atr": [1.5, 2.5, 4.0], "tp_r": [0, 2, 4], "trail_atr": [0, 3], "hold": [0]},
    "stan":     {"sl_atr": [2.0, 4.0], "tp_r": [0], "trail_atr": [0, 4], "hold": [0]},
}


def _rng():
    return np.random.default_rng(int(dt.datetime.now().timestamp() * 1000) % (2**32))


def _w(xs):
    xs = np.asarray(xs, float)
    return xs / xs.sum()


def _markets():
    return [m for m in C.MAIN if E.available(m)]


def _exit_for(b, rng):
    if b.mode == "state":
        return copy.deepcopy(EXIT_STYLES["stan"]), "stan"
    if "rewersja" in b.tags:
        style = rng.choice(["czas", "cel", "mieszane"], p=[0.45, 0.35, 0.2])
    elif set(b.tags) & {"trend", "wybicie", "momentum"}:
        style = rng.choice(["trend", "mieszane", "cel"], p=[0.5, 0.35, 0.15])
    else:
        style = rng.choice(list(EXIT_STYLES)[:4])
    ex = copy.deepcopy(EXIT_STYLES[str(style)])
    if "rewersja" in b.tags and rng.random() < 0.35:
        xb = [x for x in by_kind("exit").values() if x.name in ("rsi_exit", "revert_exit", "ma_exit")]
        if xb:
            ex["signal"] = {"block": xb[int(rng.integers(len(xb)))].name}
    return ex, str(style)


def _tf_ok(b, tf):
    return tf in b.tfs


def random_spec(lg, rng):
    mk = _markets()
    if not mk:
        return None
    runs_m = lg.get("by_market", {})
    sym = mk[int(rng.choice(len(mk), p=_w([1 / np.sqrt(1 + runs_m.get(m, {}).get("runs", 0)) for m in mk])))]
    grp = C.MARKETS[sym]["group"]
    ents = [b for b in by_kind("entry").values() if b.auto and grp in b.groups]
    if not ents:
        return None
    w = [1 / np.sqrt(1 + lg["by_block"].get(b.name, {}).get("runs", 0)) for b in ents]
    eb = ents[int(rng.choice(len(ents), p=_w(w)))]
    tfs = [t for t in C.TFS if _tf_ok(eb, C.tf_key(t))]
    tf = tfs[int(rng.integers(len(tfs)))]
    if eb.sides == ("long",):
        side = "long"
    elif grp in ("crypto", "index"):
        side = "long" if rng.random() < 0.45 else "both"
    else:
        side = "both"
    filters = []
    if rng.random() < 0.6:
        fl = [f for f in by_kind("filter").values() if f.auto and grp in f.groups and _tf_ok(f, C.tf_key(tf))
              and not (set(f.needs) and not all(os.path.exists(os.path.join(C.DATA, f"{sym}_{n}.npy")) for n in f.needs))]
        if fl:
            fw = [1 / np.sqrt(1 + lg["by_block"].get(f.name, {}).get("runs", 0)) for f in fl]
            filters.append({"block": fl[int(rng.choice(len(fl), p=_w(fw)))].name})
    ex, style = _exit_for(eb, rng)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    fnames = "+".join(f["block"] for f in filters)
    s = dict(id=f"g{stamp}_{eb.name}_{sym}_{C.tf_label(tf)}", author="generator",
             title=f"{eb.name}{' + ' + fnames if fnames else ''} na {sym} {C.tf_label(tf)} (wyjście: {style})",
             source="generator: losowe połączenie klocków", priority=9, markets=[sym], tfs=[tf], side=side,
             entry={"block": eb.name}, filters=filters, exit=ex, mode="losowa")
    return s


def _short(title, n=70):
    """Tytuł bazowy bez narastających prefiksów i dopisków mutacji."""
    t = title
    changed = True
    while changed:
        changed = False
        for pre in ("Wariant: ", "Transfer: ", "Nowość — ", "Nowość: "):
            if t.startswith(pre):
                t, changed = t[len(pre):], True
    t = t.split(" — ")[0].split(" → ")[0]
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def _find(spec_id):
    specs, _ = SP.load_queue()
    for s in specs:
        if s["id"] == spec_id:
            return s
    return None


def _raw_from(s):
    r = {k: copy.deepcopy(v) for k, v in s.items() if not k.startswith("_")}
    return r


def mutate_spec(lg, rng, source=None):
    used = lg.setdefault("mutated", {})
    src = source if source is not None else store.leaderboard()
    lb = [r for r in src if r.get("verdict") in ("mocny kandydat", "kandydat", "obiecująca", "słaba")
          and used.get(r["run_id"], 0) < MAX_MUTATIONS]
    if not lb:
        return None
    w = [{"mocny kandydat": 4, "kandydat": 3, "obiecująca": 2, "słaba": 1}[r["verdict"]] for r in lb]
    base = lb[int(rng.choice(len(lb), p=_w(w)))]
    s0 = _find(base["spec_id"])
    if s0 is None or "custom" in s0:
        return None
    s = _raw_from(s0)
    s["markets"], s["tfs"] = [base["market"]], [C.TF_FROM_LABEL[base["tf"]]]
    kind = str(rng.choice(["filtr", "wyjscie", "interwal", "strona"], p=[0.4, 0.3, 0.2, 0.1]))
    grp = C.MARKETS[base["market"]]["group"]
    tfk = s["tfs"][0]
    if kind == "filtr":
        fl = [f for f in by_kind("filter").values() if f.auto and grp in f.groups and _tf_ok(f, tfk) and not f.needs
              and f.name not in [x["block"] for x in s.get("filters", [])]]
        if not fl:
            return None
        s["filters"] = [{"block": fl[int(rng.integers(len(fl)))].name}]
        what = f"filtr {s['filters'][0]['block']}"
    elif kind == "wyjscie":
        eb = by_kind("entry")[s["entry"]["block"]]
        s["exit"], style = _exit_for(eb, rng)
        what = f"wyjście {style}"
    elif kind == "interwal":
        eb = by_kind("entry")[s["entry"]["block"]]
        opts = [t for t in C.TFS if C.tf_key(t) != tfk and _tf_ok(eb, C.tf_key(t))]
        if not opts:
            return None
        s["tfs"] = [opts[int(rng.integers(len(opts)))]]
        what = f"interwał {C.tf_label(s['tfs'][0])}"
    else:
        eb = by_kind("entry")[s["entry"]["block"]]
        if eb.sides == ("long",):
            return None
        s["side"] = "both" if s["side"] != "both" else "long"
        what = f"strona {s['side']}"
    used[base["run_id"]] = used.get(base["run_id"], 0) + 1
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    s.update(id=f"m{stamp}_{s['entry']['block']}_{base['market']}_{C.tf_label(s['tfs'][0])}", author="generator",
             priority=9, mode="mutacja",
             title=f"Wariant: {_short(base['title'])} — {what}", source=f"mutacja {base['run_id']}")
    return s


def transfer_spec(lg, rng):
    used = lg.setdefault("transferred", {})
    lb = [r for r in store.leaderboard() if r.get("verdict") in ("mocny kandydat", "kandydat", "obiecująca")
          and used.get(r["run_id"], 0) < MAX_TRANSFERS]
    if not lb:
        return None
    base = lb[int(rng.integers(len(lb)))]
    s0 = _find(base["spec_id"])
    if s0 is None:
        return None
    s = _raw_from(s0)
    mk = [m for m in C.MAIN if E.available(m) and m != base["market"]]   # SOL/srebro/GER40 to rynki kontrolne
    if "funding" in json.dumps(s, ensure_ascii=False):   # filtr fundingu działa tylko tam, gdzie są dane o fundingu
        mk = [m for m in mk if os.path.exists(os.path.join(C.DATA, f"{m}_funding.npy"))]
    if not mk:
        return None
    sym = mk[int(rng.integers(len(mk)))]
    tfk = C.TF_FROM_LABEL.get(base["tf"], 240)
    s["markets"], s["tfs"] = [sym], [tfk]
    used[base["run_id"]] = used.get(base["run_id"], 0) + 1
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    blk = s["custom"]["module"] if "custom" in s else s["entry"]["block"]
    s.update(id=f"t{stamp}_{blk}_{sym}_{C.tf_label(tfk)}", author="generator", priority=9, mode="transfer",
             title=f"Transfer: {_short(base['title'])} → {sym}", source=f"transfer {base['run_id']}")
    return s


def _has_signals(s):
    """Szybki test jednego zestawu: czy połączenie w ogóle daje wejścia (min. 10 w historii)."""
    try:
        from . import compose
        sym, tf = s["markets"][0], s["tfs"][0]
        if not E.available(sym):
            return True
        df = E.bars(sym, tf)
        p = SP.expand(SP.param_lists(s), 1, 0, s)[0]
        kw = compose.build(df, s, p)
        n = 0
        for k in ("long_sig", "short_sig"):
            if kw.get(k) is not None:
                n += int(np.sum(kw[k]))
        for k in ("pend_long", "pend_short"):
            if kw.get(k) is not None:
                n += int(np.sum(~np.isnan(np.asarray(kw[k], float))))
        return n >= 10
    except Exception:
        return True


def _coverage():
    """Ile wyników „obiecująca” i lepszych mamy na grupę rynków i na mechanizm (pierwszy tag wejścia)."""
    from .blocks import load_all
    reg = load_all()
    by_group, by_tag = {}, {}
    for r in store.leaderboard() + store.leaderboard_nov():
        if r.get("verdict") not in ("mocny kandydat", "kandydat", "obiecująca"):
            continue
        g = C.MARKETS.get(r["market"], {}).get("group", "?")
        by_group[g] = by_group.get(g, 0) + 1
        blk = (r.get("structure") or "").split(" ")[0]
        b = reg.get(blk)
        tag = b.tags[0] if b is not None and b.tags else "inne"
        by_tag[tag] = by_tag.get(tag, 0) + 1
    return by_group, by_tag


def novelty_spec(lg, rng):
    """Dział nowości: losowanie z premią za to, czego w rankingach jeszcze nie ma (rynek, mechanizm)."""
    mk = [m for m in C.NOV_MAIN if E.available(m)]
    if not mk:
        return None
    by_group, by_tag = _coverage()
    runs_m = lg.get("by_market", {})
    wm = [1.0 / (1 + by_group.get(C.MARKETS[m]["group"], 0)) ** 2 / np.sqrt(1 + runs_m.get(m, {}).get("runs", 0)) for m in mk]
    sym = mk[int(rng.choice(len(mk), p=_w(wm)))]
    grp = C.MARKETS[sym]["group"]
    ents = [b for b in by_kind("entry").values() if b.auto and grp in b.groups]
    if not ents:
        return None
    we = []
    for b in ents:
        tag = b.tags[0] if b.tags else "inne"
        w = 1.0 / (1 + by_tag.get(tag, 0)) ** 2 / np.sqrt(1 + lg["by_block"].get(b.name, {}).get("runs", 0))
        if grp == "crypto" and "trend" in b.tags:
            w *= 0.2          # trend na krypto to główna ścieżka — tu szukamy czegoś innego
        we.append(w)
    eb = ents[int(rng.choice(len(ents), p=_w(we)))]
    tfs = [t for t in C.TFS if _tf_ok(eb, C.tf_key(t))]
    tf = tfs[int(rng.integers(len(tfs)))]
    side = "long" if eb.sides == ("long",) else ("both" if rng.random() < 0.6 else "long")
    filters = []
    if rng.random() < 0.5:
        fl = [f for f in by_kind("filter").values() if f.auto and grp in f.groups and _tf_ok(f, C.tf_key(tf)) and not f.needs]
        if fl:
            filters.append({"block": fl[int(rng.integers(len(fl)))].name})
    ex, style = _exit_for(eb, rng)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M%S")
    fnames = "+".join(f["block"] for f in filters)
    return dict(id=f"n{stamp}_{eb.name}_{sym}_{C.tf_label(tf)}", author="generator", track="nowosci",
                title=f"Nowość: {eb.name}{' + ' + fnames if fnames else ''} na {sym} {C.tf_label(tf)} (wyjście: {style})",
                source="dział nowości: losowanie z premią za brakujące rynki i mechanizmy", priority=9,
                markets=[sym], tfs=[tf], side=side, entry={"block": eb.name}, filters=filters, exit=ex, mode="nowość")


def make(lg, max_tries=40, track="glowny"):
    rng = _rng()
    if track == "nowosci":
        return _make_nov(lg, rng, max_tries)
    lb = store.leaderboard()
    has_prom = any(r.get("verdict") in ("mocny kandydat", "kandydat", "obiecująca") for r in lb)
    has_any = any(r.get("verdict") == "słaba" for r in lb) or has_prom
    p = [0.5, 0.3 if has_any else 0.0, 0.2 if has_prom else 0.0]
    modes = ["losowa", "mutacja", "transfer"]
    for _ in range(max_tries):
        mode = modes[int(rng.choice(3, p=_w(p)))]
        raw = {"losowa": random_spec, "mutacja": mutate_spec, "transfer": transfer_spec}[mode](lg, rng)
        if raw is None:
            continue
        try:
            s = SP.normalize(raw)
        except Exception:
            continue
        hs = [SP.structure_hash(s, m, t) for m in s["markets"] for t in s["tfs"]]
        if all(h in lg["struct_hashes"] for h in hs):
            continue
        if not _has_signals(s):   # sprzeczne połączenie (np. wyprzedanie + filtr RSI > 50) — nie marnujemy przebiegu
            continue
        month = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")
        path = os.path.join(C.QUEUE, "auto", f"{month}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(raw, ensure_ascii=False, default=str) + "\n")
        s["_path"] = os.path.relpath(path, C.ROOT)
        store.log("generator", f"Generator ({mode}): {s['title']}", spec_id=s["id"])
        return s
    return None


def _make_nov(lg, rng, max_tries=40):
    has_good = any(r.get("verdict") in ("mocny kandydat", "kandydat", "obiecująca", "słaba") for r in store.leaderboard_nov())
    for _ in range(max_tries):
        if has_good and rng.random() < 0.3:
            raw = mutate_spec(lg, rng, source=store.leaderboard_nov())
            if raw is not None:
                raw["track"] = "nowosci"
                raw["title"] = "Nowość — " + raw["title"]
        else:
            raw = novelty_spec(lg, rng)
        if raw is None:
            continue
        try:
            s = SP.normalize(raw)
        except Exception:
            continue
        hs = [SP.structure_hash(s, m, t) for m in s["markets"] for t in s["tfs"]]
        if all(h in lg["struct_hashes"] for h in hs) or not _has_signals(s):
            continue
        month = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m")
        path = os.path.join(C.QUEUE, "auto", f"{month}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(raw, ensure_ascii=False, default=str) + "\n")
        s["_path"] = os.path.relpath(path, C.ROOT)
        store.log("generator", f"Dział nowości ({raw.get('mode', 'nowość')}): {s['title']}", spec_id=s["id"])
        return s
    return None
