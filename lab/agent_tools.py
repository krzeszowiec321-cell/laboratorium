"""Narzędzia dla agentów AI (oszczędzają czas i tokeny).

  python -m lab.agent_tools fetch-data [SYM ...]      # pobiera bary 5m z wydania "dane" (publiczne repo, bez logowania)
  python -m lab.agent_tools summary [--since RRRR-MM-DD]
  python -m lab.agent_tools review "<run_id>"        # wszystko o jednym przebiegu: hipoteza, kryteria, testy, kod klocków
  python -m lab.agent_tools dry-run queue/agent/plik.yaml   # tylko sprawdzenie: czas, liczba transakcji, błędy (bez wyników R)
"""
import argparse, datetime as dt, inspect, json, os, subprocess, sys, time, urllib.request
import numpy as np, pandas as pd
from . import config as C, store, spec as SP


def _repo_slug():
    url = subprocess.run(["git", "-C", C.ROOT, "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    url = url.replace("git@github.com:", "https://github.com/").removesuffix(".git")
    parts = url.rstrip("/").split("/")
    return parts[-2], parts[-1]


def fetch_data(syms):
    owner, repo = _repo_slug()
    os.makedirs(C.DATA, exist_ok=True)
    syms = syms or list(C.MARKETS)
    for s in syms + ["manifest"]:
        name = "manifest.json" if s == "manifest" else f"{s}_5m.npy"
        url = f"https://github.com/{owner}/{repo}/releases/download/dane/{name}"
        t0 = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "lab-agent"}), timeout=300) as r:
                data = r.read()
            with open(os.path.join(C.DATA, name), "wb") as f:
                f.write(data)
            print(f"{name}: {len(data) / 1e6:.1f} MB ({time.time() - t0:.0f} s)")
        except Exception as e:
            print(f"{name}: brak ({e})")


def _f(x, d=2):
    return "—" if x is None else f"{x:+.{d}f}"


def summary(since=None, track=None):
    runs = store.all_runs(aktualne=True)
    if since:
        runs = [r for r in runs if r.get("finished", "") >= since]
    if track:
        runs = [r for r in runs if r.get("track", "glowny") == track]
    lg = store.ledger()
    print(f"Rejestr: {lg['hypotheses']} hipotez, {lg['runs']} przebiegów, {lg['configs']} zestawów; HOLDOUT użyty {lg.get('holdout_used', 0)}×")
    print(f"Przebiegi od {since or 'początku'}: {len(runs)}")
    vc = {}
    for r in runs:
        vc[r["verdict"]] = vc.get(r["verdict"], 0) + 1
    print("Werdykty:", ", ".join(f"{k}: {v}" for k, v in sorted(vc.items(), key=lambda x: -x[1])))
    good = [r for r in runs if r["verdict"] in ("mocny kandydat", "kandydat", "obiecująca")]
    good.sort(key=lambda r: (store.VERDICT_RANK[r["verdict"]], (r.get("best") or {}).get("score") or 0), reverse=True)
    print("\nNajlepsze (kandydaci i obiecujące):")
    for r in good[:15]:
        b = r.get("best") or {}
        print(f"- [{r['verdict']}] {r['run_id']} | {r['title'][:70]} | R/tr TRAIN {_f(b.get('train_Rtr'))} VALID {_f(b.get('valid_Rtr'))}"
              f" | n {b.get('train_n')}/{b.get('valid_n')} | {r.get('reason', '')[:120]}")
    lb = {x["run_id"]: x for x in store.leaderboard()}
    deep = [x for x in lb.values() if x.get("deep") and x.get("deep", {}).get("ok")]
    if deep:
        print("\nPogłębione testy (ranking):")
        for x in deep[:12]:
            ok = x["deep"]["ok"]
            print(f"- {x['run_id']}: opóźnienie {'✓' if ok['delay1'] else '✗'}, przesunięcie {'✓' if ok['offset'] else '✗'}, "
                  f"walk-forward {'✓' if ok['wf'] else '✗'}")
    bad = [r for r in runs if r["verdict"] == "błąd"]
    if bad:
        print("\nBłędy:")
        for r in bad[:10]:
            print(f"- {r['run_id']}: {r.get('reason')}")
    specs, errs = SP.load_queue()
    if errs:
        print("\nBłędy w kolejce:")
        for p, m in errs:
            print(f"- {p}: {m}")
    from .blocks import BROKEN, load_all
    load_all()
    if BROKEN:
        print("\nZepsute pliki klocków:", BROKEN)
    pend = [s for s in specs if s["id"] not in lg["done"]]
    print(f"\nW kolejce czeka: {len(pend)}")
    fin = store.load(os.path.join(C.RESULTS, "finalists.json"), [])
    if fin:
        print("Finaliści:", "; ".join(f"{x['run_id']} [{x['status']}]" for x in fin))


def review(run_id):
    rec = None
    for r in store.all_runs():
        if r.get("run_id") == run_id:
            rec = r
    if rec is None:
        print("Nie znaleziono", run_id)
        return
    lbr = {x["run_id"]: x for x in store.leaderboard()}.get(run_id, {})
    out = {k: v for k, v in rec.items() if k not in ("equity",)}
    if lbr.get("deep"):
        out["deep"] = lbr["deep"]
    print(json.dumps(out, ensure_ascii=False, indent=1))
    specs, _ = SP.load_queue()
    s = next((x for x in specs if x["id"] == rec["spec_id"]), None)
    if s is None:
        print("\n(nie znaleziono specyfikacji w queue/)")
        return
    print("\nSpecyfikacja:", json.dumps({k: v for k, v in s.items() if not k.startswith("_")}, ensure_ascii=False, default=str))
    from .blocks import get as gb
    names = []
    if "custom" in s:
        import importlib
        m = importlib.import_module(f"lab.custom.{s['custom']['module']}")
        print(f"\n--- kod: lab/custom/{s['custom']['module']}.py ---\n" + inspect.getsource(m))
        return
    names = [s["entry"]["block"]] + [f["block"] for f in s["filters"]] + ([s["exit"]["signal"]["block"]] if "signal" in s["exit"] else [])
    for n in names:
        b = gb(n)
        print(f"\n--- kod klocka {n} ({inspect.getsourcefile(b.fn).split('lab/')[-1]}) ---\n" + inspect.getsource(b.fn))


def dry_run(path):
    from . import compose, engine as E
    specs, errs = SP.load_queue(os.path.dirname(os.path.abspath(path)))
    specs = [s for s in specs if os.path.abspath(os.path.join(C.ROOT, s["_path"])) == os.path.abspath(path)]
    for p, m in errs:
        print("BŁĄD:", p, m)
    lg = store.ledger()
    for s in specs:
        dup = " (UWAGA: id już użyte — ta hipoteza nie zostanie uruchomiona)" if s["id"] in lg["done"] else ""
        pl = SP.param_lists(s)
        combos = SP.expand(pl, 3, 0, s)
        print(f"{s['id']}{dup}: siatka {SP.valid_grid_size(pl, s)} poprawnych zestawów")
        for sym in s["markets"]:
            for tf in s["tfs"]:
                if not E.available(sym):
                    print(f"  {sym} {C.tf_label(tf)}: brak danych lokalnie (pobierz: python -m lab.agent_tools fetch-data {sym})")
                    continue
                h = SP.structure_hash(s, sym, tf)
                rep = " — taka struktura była już testowana" if h in lg["struct_hashes"] else ""
                df = E.bars(sym, tf)
                t0 = time.time()
                ns = []
                try:
                    for p in combos:
                        t = E.run(sym, tf, bars_df=df, **compose.build(df, s, p))
                        ns.append(len(t))
                    print(f"  {sym} {C.tf_label(tf)}: transakcji (TRAIN+VALID) w 3 próbnych zestawach: {ns}, "
                          f"{(time.time() - t0) / len(combos):.2f} s/zestaw{rep}")
                except Exception as e:
                    print(f"  {sym} {C.tf_label(tf)}: BŁĄD {type(e).__name__}: {e}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("fetch-data"); a1.add_argument("syms", nargs="*")
    a2 = sub.add_parser("summary"); a2.add_argument("--since", default=None); a2.add_argument("--track", default=None)
    a3 = sub.add_parser("review"); a3.add_argument("run_id")
    a4 = sub.add_parser("dry-run"); a4.add_argument("path")
    a = ap.parse_args(argv)
    if a.cmd == "fetch-data":
        fetch_data(a.syms)
    elif a.cmd == "summary":
        summary(a.since, a.track)
    elif a.cmd == "review":
        review(a.run_id)
    else:
        dry_run(a.path)


if __name__ == "__main__":
    main()
