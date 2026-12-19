"""Cykl laboratorium: bierze kolejne hipotezy z kolejki (queue/) i sprawdza je według protokołu.

Uruchomienie:  python -m lab.runner --budget 12      (minuty pracy; potem zapis wyników i koniec)
               python -m lab.runner --spec queue/001_x.yaml --budget 5   (konkretna hipoteza, np. do testów)
"""
import argparse, json, math, os, sys, time, traceback
import numpy as np, pandas as pd
from . import config as C, engine as E, protocol as P, spec as SP, compose, store

ORDER = ["c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10", "c11"]


def pl_num(x, d=2, sign=True):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "—"
    s = f"{x:+.{d}f}" if sign else f"{x:.{d}f}"
    return s.replace(".", ",").replace("-", "−")


def run_combo(s, sym, tf, df, p, stress=1.0, cost=None):
    kw = compose.build(df, s, p)
    b = E.load(sym, stress=stress, cost=cost)
    return E.run(sym, tf, b=b, bars_df=df, **kw)


def best_of(results, keys):
    return max(keys, key=lambda k: results[k]["score"]) if keys else None


def explain_reject(ev, tfk):
    c1, c2, c3 = P.pre(ev, tfk)
    if not c1:
        return (f"Za mało transakcji: najlepszy zestaw ma {ev['train_n']} w TRAIN i {ev['valid_n']} w VALID "
                f"(potrzeba {C.CRIT['min_train_n'][tfk]} i {C.CRIT['min_valid_n'][tfk]}).")
    if not c2:
        return (f"Brak przewagi po kosztach: najlepszy zestaw ma {pl_num(ev['train_Rtr'])} R/transakcję w TRAIN "
                f"i {pl_num(ev['valid_Rtr'])} w VALID (próg +0,05).")
    if not c3:
        return f"Niestabilne w czasie: tylko {ev['years_pos']} z {ev['years']} lat na plusie."
    return "Nie spełnia kryteriów wstępnych."


def full_check(s, sym, tf, df, p, results, pl, pbo_val, ledger_snapshot, t=None, nb=None):
    """Kryteria c4..c11 dla jednego zestawu. Zwraca (criteria dict, checks dict, trades)."""
    tfk = C.tf_key(tf)
    k = SP.pkey(p)
    ev = results[k]
    if t is None:
        t = run_combo(s, sym, tf, df, p)
    cr, ck = {}, {}
    c1, c2, c3 = P.pre(ev, tfk)
    cr.update(c1=int(c1), c2=int(c2), c3=int(c3))
    med, frac, nn = P.plateau(results, pl, p, nb or SP.neighbors)
    need = C.CRIT["plateau_frac_crypto"] if C.MARKETS[sym]["group"] == "crypto" else C.CRIT["plateau_frac"]
    cr["c4"] = int(nn > 0 and med > 0 and frac >= need)
    ck["plateau"] = dict(median=med, frac=frac, n=nn, need=need)
    ev2 = E.evaluate(run_combo(s, sym, tf, df, p, stress=2.0), sym)
    cr["c5"] = int((ev2["train_Rtr"] or -1) > 0 and (ev2["valid_Rtr"] or -1) > 0) if ev2["train_n"] and ev2["valid_n"] else 0
    ck["stress"] = dict(train=ev2["train_Rtr"], valid=ev2["valid_Rtr"])
    ctl = []
    for cm in C.MARKETS[sym]["controls"]:
        if not E.available(cm):
            continue
        try:
            dfc = E.bars(cm, tf)
            evc = E.evaluate(run_combo(s, cm, tf, dfc, p), cm)
            ctl.append(dict(market=cm, n=evc["tv_n"], Rtr=evc["tv_Rtr"]))
        except Exception as e:  # rynek kontrolny bez danych w tym okresie itp.
            ctl.append(dict(market=cm, n=0, Rtr=None, error=str(e)[:120]))
    sub = P.subperiods(t, sym)
    ck["controls"], ck["subperiods"] = ctl, sub
    qual = [c for c in ctl if (c["n"] or 0) >= C.CRIT["control_min_n"][tfk]]
    if qual:
        pos = sum(1 for c in qual if (c["Rtr"] or -1) > 0)
        cr["c6"] = int(pos >= max(1, (len(qual) + 1) // 2))      # co najmniej połowa rynków kontrolnych na plusie
        ck["controls_pos"] = f"{pos}/{len(qual)}"
    else:
        cr["c6"] = int(all(x > 0 for x in sub))
    ck["pbo"] = pbo_val
    cr["c7"] = int(not pd.isna(pbo_val) and pbo_val <= C.CRIT["pbo_max"])
    vry = ev["valid_sumR"] / 4.0
    cr["c8"] = int(ev["tv_t"] >= C.CRIT["t_min"] and vry >= C.CRIT["valid_R_per_year"][tfk])
    ck["t"], ck["valid_R_per_year"] = ev["tv_t"], vry
    rp, rm = P.random_entry_test(t, sym, tf)
    cr["c9"] = int(not pd.isna(rp) and rp <= C.CRIT["rand_p"])
    ck["rand_p"], ck["rand_mean"] = rp, rm
    evm = E.evaluate(run_combo(s, sym, tf, df, p, **C.koszt_wykonania(sym)), sym)
    cr["c10"] = int((evm["train_Rtr"] or -1) > 0 and (evm["valid_Rtr"] or -1) > 0) if evm["train_n"] and evm["valid_n"] else 0
    ck["mexc"] = dict(train=evm["train_Rtr"], valid=evm["valid_Rtr"], opis=C.opis_kosztu(sym))
    sr, T, sk, ku = P.daily_sr(t)
    n_sr = ledger_snapshot.get("sr_n", 0)
    if n_sr >= 200:
        m1 = ledger_snapshot["sr_m1"] / n_sr
        var_sr = max(ledger_snapshot["sr_m2"] / n_sr - m1 * m1, 1.0 / max(T, 1))
    else:
        srs = ledger_snapshot["srs"]
        var_sr = float(np.var(srs, ddof=1)) if len(srs) >= 10 else (1.0 / max(T, 1))
    n_trials = max(int(round(ledger_snapshot.get("n_eff_total", 0) + ledger_snapshot.get("n_eff_run", 1))),
                   ledger_snapshot["runs"] + 1)
    d = P.dsr(sr, T, sk, ku, n_trials, var_sr)
    cr["c11"] = int(not pd.isna(d) and d >= C.CRIT["dsr_min"])
    ck["dsr"] = dict(value=d, sr_daily=sr, T=T, n_trials=n_trials, var_sr=var_sr)
    return cr, ck, t


def verdict_of(cr):
    core = [cr.get(c, 0) for c in ORDER[:10]]
    if all(core):
        return "mocny kandydat" if cr.get("c11") else "kandydat"
    if cr.get("c1") and cr.get("c2") and cr.get("c3") and cr.get("c4") and cr.get("c5") and sum(core) >= 8:
        return "obiecująca"
    return "słaba"


def explain_partial(cr, ck):
    names = {
        "c4": lambda: f"plateau {int(round(100 * (ck['plateau']['frac'] or 0)))}% sąsiadów na plusie",
        "c5": lambda: f"koszty ×2 (TRAIN {pl_num(ck['stress']['train'])}, VALID {pl_num(ck['stress']['valid'])})",
        "c6": lambda: "rynek kontrolny" if ck["controls"] else "podokresy " + "/".join(pl_num(x, 1) for x in ck["subperiods"]),
        "c7": lambda: f"PBO {pl_num(ck['pbo'], 2, False)}",
        "c8": lambda: f"istotność (t = {pl_num(ck['t'], 1, False)}, VALID {pl_num(ck['valid_R_per_year'], 1)} R/rok)",
        "c9": lambda: f"losowe wejścia (p = {pl_num(ck['rand_p'], 2, False)})",
        "c10": lambda: f"{ck['mexc'].get('opis', 'koszty MEXC')} (VALID {pl_num(ck['mexc']['valid'])})",
        "c11": lambda: f"deflowany Sharpe {pl_num(ck['dsr']['value'], 2, False)}",
    }
    bad = [names[c]() for c in ORDER[3:] if not cr.get(c) and c in names]
    return "Nie przechodzi: " + "; ".join(bad) + "." if bad else "Spełnia wszystkie kryteria."


def run_family(s, sym, tf, lg):
    """Jedna hipoteza na jednym rynku i interwale. Zwraca rekord przebiegu."""
    t0 = time.time()
    tfk = C.tf_key(tf)
    rec = dict(run_id=f"{s['id']}|{sym}|{C.tf_label(tf)}", spec_id=s["id"], title=s["title"], author=s["author"],
               source=s.get("source", ""), market=sym, tf=C.tf_label(tf), side=s["side"], structure=SP.describe(s),
               struct_hash=SP.structure_hash(s, sym, tf), started=store.now(), path=s.get("_path"),
               track=s.get("track", "glowny"), dane_wersja=store.wersja_rynku(sym))
    if not E.available(sym):
        rec.update(verdict="brak danych", reason=f"Brak danych dla {sym}.", finished=store.now(), dur_s=0)
        return rec, 0
    df = E.bars(sym, tf)
    pl = SP.param_lists(s)
    total = SP.valid_grid_size(pl, s)
    seed = int(rec["struct_hash"][:8], 16) % (2**31)
    combos = SP.expand(pl, C.MAX_COMBOS, seed, s)
    if not combos:
        rec.update(verdict="błąd", reason="Żaden zestaw nie ma wyjścia poza SL (dodaj TP, trailing, limit czasu albo wyjście sygnałem).",
                   finished=store.now(), dur_s=0)
        return rec, 0
    nb = lambda pl_, p_: SP.neighbors(pl_, p_, s)
    results, daily = {}, {}

    def ev_one(p):
        k = SP.pkey(p)
        if k in results:
            return
        t = run_combo(s, sym, tf, df, p)
        ev = E.evaluate(t, sym)
        ev["score"] = P.score(ev)
        results[k] = ev
        daily[k] = E.daily_R(t[t.ets < C.VALID_END])

    for p in combos:
        ev_one(p)
    passed = [k for k, ev in results.items() if all(P.pre(ev, tfk))]
    # etap 2: sąsiedzi najlepszych (żeby plateau było policzone na pełnym sąsiedztwie)
    seeds = sorted(passed, key=lambda k: results[k]["score"], reverse=True)[:5]
    for k in seeds:
        for q in nb(pl, json.loads(k)):
            ev_one(q)
    passed = [k for k, ev in results.items() if all(P.pre(ev, tfk))]
    rec["grid_total"], rec["evaluated"] = total, len(results)
    tv = np.array([ev["tv_Rtr"] for ev in results.values() if not pd.isna(ev["tv_Rtr"])])
    rec["dist"] = dict(pos_frac=float((tv > 0).mean()) if len(tv) else None,
                       median_tv_Rtr=float(np.median(tv)) if len(tv) else None,
                       pre_pass=len(passed))
    best_k = best_of(results, list(results))
    M_all = P.daily_matrix(daily)
    n_eff_run, sr_list = P.effective_trials(M_all)
    rec["n_eff"] = round(n_eff_run, 2)
    rec["_sr_list"] = sr_list
    snapshot = dict(runs=lg["runs"], srs=list(lg["srs"]), n_eff_total=lg.get("n_eff_total", 0.0), n_eff_run=n_eff_run,
                    sr_n=lg.get("sr_n", 0), sr_m1=lg.get("sr_m1", 0.0), sr_m2=lg.get("sr_m2", 0.0))
    if not passed:
        ev = results[best_k]
        rec.update(verdict="odrzucona", reason=explain_reject(ev, tfk), best=_best(best_k, ev))
        rec["criteria"] = dict(zip(["c1", "c2", "c3"], map(int, P.pre(ev, tfk))))
    else:
        # plateau dla wszystkich, które przeszły c1..c3 — do pełnej kontroli idą najlepsze z dobrym plateau
        need = C.CRIT["plateau_frac_crypto"] if C.MARKETS[sym]["group"] == "crypto" else C.CRIT["plateau_frac"]
        plat_ok = []
        for k in passed:
            med, frac, nn = P.plateau(results, pl, json.loads(k), nb)
            if nn > 0 and med > 0 and frac >= need:
                plat_ok.append(k)
        cands = sorted(plat_ok or passed, key=lambda k: results[k]["score"], reverse=True)[:C.MAX_FULL_CHECKS]
        M = M_all
        keys = list(M.columns)
        if len(keys) > C.MAX_COMBOS:
            rng = np.random.default_rng(seed)
            keys = [keys[i] for i in sorted(rng.choice(len(keys), C.MAX_COMBOS, replace=False))]
        pbo_val = P.pbo(M[keys]) if len(keys) >= 4 else float("nan")
        checked = []
        for k in cands:
            p = json.loads(k)
            cr, ck, t = full_check(s, sym, tf, df, p, results, pl, pbo_val, snapshot, nb=nb)
            checked.append((sum(cr.values()), results[k]["score"], k, cr, ck, t))
        checked.sort(key=lambda x: (x[0], x[1]), reverse=True)
        _, _, k, cr, ck, t = checked[0]
        v = verdict_of(cr)
        rec.update(verdict=v, best=_best(k, results[k]), criteria=cr, checks=ck,
                   reason=explain_partial(cr, ck) if v != "kandydat" and v != "mocny kandydat"
                   else ("Spełnia c1–c10" + (" i deflowany Sharpe (c11)." if v == "mocny kandydat" else "; deflowany Sharpe jeszcze za niski.")))
        rec["est"] = P.monthly_estimate(t, sym)
        rec["equity"] = P.equity_monthly(t)
        rec["strategy_hash"] = SP.strategy_hash(s, sym, tf, p)
        rec["n_plateau_ok"] = len(plat_ok)
        if store.VERDICT_RANK.get(v, 0) >= 3 or s.get("track") == "nowosci":
            try:
                from . import novelty
                rec["novelty"] = novelty.score(t, rec["run_id"])
            except Exception as e:
                rec["novelty"] = dict(error=f"{type(e).__name__}: {str(e)[:120]}")
    # dzienny Sharpe najlepszego zestawu do rejestru (wariancja do deflowanego Sharpe'a)
    try:
        tb = run_combo(s, sym, tf, df, json.loads(rec["best"]["key"]))
        sr, *_ = P.daily_sr(tb)
        rec["sr_daily"] = sr
    except Exception:
        rec["sr_daily"] = None
    rec["finished"] = store.now()
    rec["dur_s"] = round(time.time() - t0, 1)
    return rec, len(results)


def _best(k, ev):
    keep = ("train_n", "valid_n", "train_Rtr", "valid_Rtr", "train_sumR", "valid_sumR", "train_pf", "valid_pf",
            "train_wr", "valid_wr", "train_dd", "valid_dd", "train_per_year", "valid_per_year", "years", "years_pos",
            "tv_n", "tv_Rtr", "tv_t", "score", "yearly_R")
    d = {x: ev.get(x) for x in keep}
    d["params"] = json.loads(k)
    d["key"] = k
    return d


_POPRZ = {}          # ostatni przebieg każdego run_id (do zastąpienia wkładu przy przeliczeniu na nowych danych)


def record(rec, n_configs, lg, s):
    store.odejmij_stary_wklad(lg, _POPRZ.get(rec["run_id"]))
    _POPRZ[rec["run_id"]] = rec
    lg["configs"] += int(n_configs)
    lg["runs"] += 1
    if rec.get("sr_daily") is not None and not pd.isna(rec["sr_daily"]):
        lg["srs"].append(float(rec["sr_daily"]))
    lg["n_eff_total"] = float(lg.get("n_eff_total", 0.0)) + float(rec.get("n_eff") or 0.0)
    srl = [x for x in (rec.pop("_sr_list", None) or []) if x is not None and np.isfinite(x)]
    rec["sr_mom"] = [len(srl), float(np.sum(srl)) if srl else 0.0, float(np.sum(np.square(srl))) if srl else 0.0]
    lg["sr_n"] = int(lg.get("sr_n", 0)) + len(srl)
    lg["sr_m1"] = float(lg.get("sr_m1", 0.0)) + float(np.sum(srl)) if srl else float(lg.get("sr_m1", 0.0))
    lg["sr_m2"] = float(lg.get("sr_m2", 0.0)) + float(np.sum(np.square(srl))) if srl else float(lg.get("sr_m2", 0.0))
    lg["struct_hashes"][rec["struct_hash"]] = rec["run_id"]
    blk = s["custom"]["module"] if "custom" in s else s["entry"]["block"]
    bb = lg["by_block"].setdefault(blk, dict(runs=0, best_score=None, verdicts={}))
    bb["runs"] += 1
    sc = (rec.get("best") or {}).get("score")
    if sc is not None and (bb["best_score"] is None or sc > bb["best_score"]):
        bb["best_score"] = sc
    bb["verdicts"][rec["verdict"]] = bb["verdicts"].get(rec["verdict"], 0) + 1
    bm = lg["by_market"].setdefault(rec["market"], dict(runs=0, configs=0))
    bm["runs"] += 1
    bm["configs"] += int(n_configs)
    store.add_run(rec)
    store.update_leaderboard(rec)
    v = rec["verdict"]
    kind = "kandydat" if v in ("kandydat", "mocny kandydat") else ("obiecujaca" if v == "obiecująca" else "wynik")
    store.log(kind, f"{v.capitalize()}: {rec['title']} — {rec['market']} {rec['tf']}. {rec.get('reason', '')}",
              run_id=rec["run_id"], verdict=v)


def nieaktualne_rynki(s, lg):
    """Rynki hipotezy, na których ostatni przebieg był liczony na starszej wersji danych (do ponownego przeliczenia)."""
    d = lg["done"].get(s["id"])
    if not d:
        return []
    wers = d.get("wersje") or {}
    out = []
    for sym in s["markets"]:
        w = store.wersja_rynku(sym)
        if not w:
            continue
        if sym in wers:
            if (wers[sym] or "") < w:
                out.append(sym)
        elif (d.get("at") or "") < w:
            out.append(sym)
    return out


def pick_next(specs, lg, wait_days=3, track=None):
    """Następna hipoteza wg priorytetu. Hipoteza czeka na dane (do wait_days dni od pierwszego zauważenia),
    jeśli któregoś z jej rynków jeszcze nie ma — potem idzie z tym, co jest. Hipotezy już zrobione wracają, jeśli
    któryś ich rynek dostał nową wersję danych (wtedy liczone są tylko te rynki: pole _tylko)."""
    import datetime as dt
    todo = []
    for s in specs:
        if track is not None and s.get("track", "glowny") != track:
            continue
        if s["id"] not in lg["done"]:
            todo.append(s)
            continue
        stare = [m for m in nieaktualne_rynki(s, lg) if E.available(m)]
        if stare:
            todo.append(dict(s, _tylko=stare))
    todo.sort(key=lambda s: (s["priority"], s.get("_path", "")))
    seen = lg.setdefault("seen", {})
    now = dt.datetime.now(dt.timezone.utc)
    for s in todo:
        if s.get("_tylko"):
            return s
        avail = [E.available(m) for m in s["markets"]]
        if all(avail):
            return s
        first = seen.setdefault(s["id"], store.now())
        age = now - dt.datetime.fromisoformat(first.replace("Z", "+00:00"))
        if any(avail) and age.days >= wait_days:
            return s
    return None


def process_spec(s, lg, deadline=None):
    tylko = s.get("_tylko")
    rynki = tylko or s["markets"]
    store.log("start", f"{'Przeliczam na nowych danych' if tylko else 'Testuję'}: {s['title']} ({', '.join(rynki)}; "
                       f"{', '.join(C.tf_label(t) for t in s['tfs'])})", spec_id=s["id"])
    recs = []
    for sym in rynki:
        for tf in s["tfs"]:
            try:
                rec, n = run_family(s, sym, tf, lg)
            except Exception as e:
                rec = dict(run_id=f"{s['id']}|{sym}|{C.tf_label(tf)}", spec_id=s["id"], title=s["title"], author=s["author"],
                           market=sym, tf=C.tf_label(tf), side=s["side"], structure=SP.describe(s),
                           struct_hash=SP.structure_hash(s, sym, tf), started=store.now(), finished=store.now(), dur_s=0,
                           verdict="błąd", reason=f"Błąd: {type(e).__name__}: {str(e)[:200]}", path=s.get("_path"))
                traceback.print_exc()
                n = 0
            record(rec, n, lg, s)
            recs.append(rec)
            print(f"  {rec['run_id']}: {rec['verdict']} ({rec.get('dur_s')} s) {rec.get('reason', '')}", flush=True)
            E.clear_cache() if len(E._BASE) > 6 else None
    best = max(recs, key=lambda r: store.VERDICT_RANK.get(r["verdict"], 0)) if recs else None
    if tylko and s["id"] in lg["done"]:
        d = lg["done"][s["id"]]
        nowe = {r["run_id"] for r in recs}
        d["runs"] = [x for x in d.get("runs", []) if x not in nowe] + [r["run_id"] for r in recs]
        wers = d.setdefault("wersje", {})
        for sym in tylko:
            wers[sym] = store.wersja_rynku(sym)
        d["przeliczono"] = store.now()
    else:
        lg["done"][s["id"]] = dict(at=store.now(), runs=[r["run_id"] for r in recs], best_verdict=best["verdict"] if best else None,
                                   title=s["title"], author=s["author"], wersje={m: store.wersja_rynku(m) for m in s["markets"]})
        lg["hypotheses"] += 1
    return recs


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--budget", type=float, default=12.0, help="minuty pracy")
    ap.add_argument("--spec", default=None, help="konkretny plik hipotezy")
    ap.add_argument("--no-generate", action="store_true")
    ap.add_argument("--max-specs", type=int, default=6, help="maks. hipotez głównej ścieżki na cykl")
    ap.add_argument("--max-nov", type=int, default=4, help="maks. hipotez działu nowości na cykl")
    a = ap.parse_args(argv)
    t_end = time.time() + a.budget * 60
    lg = store.ledger()
    try:
        store.oczysc_nieaktualne()
        _POPRZ.clear()
        _POPRZ.update({r.get("run_id"): r for r in store.all_runs()})
    except Exception as e:
        traceback.print_exc()
        store.log("blad", f"czyszczenie nieaktualnych przebiegów: {type(e).__name__}: {str(e)[:200]}")
    n_done = 0
    if a.spec:
        specs, errs = SP.load_queue(os.path.dirname(os.path.abspath(a.spec)))
        specs = [s for s in specs if os.path.abspath(os.path.join(C.ROOT, s["_path"])) == os.path.abspath(a.spec)]
        for s in specs:
            lg["done"].pop(s["id"], None)
            process_spec(s, lg)
            n_done += 1
        store.save_ledger(lg)
    else:
        for track, quota in (("glowny", a.max_specs), ("nowosci", a.max_nov)):
            k = 0
            while time.time() < t_end and k < quota:
                specs, errs = SP.load_queue()
                for path, msg in errs:
                    key = f"err:{path}"
                    if key not in lg["done"]:
                        store.log("blad", f"Niepoprawna hipoteza {path}: {msg}")
                        lg["done"][key] = dict(at=store.now(), error=msg)
                s = pick_next(specs, lg, track=track)
                if s is None:
                    if a.no_generate:
                        break
                    from . import generator
                    s = generator.make(lg, track=track)
                    if s is None:
                        break
                process_spec(s, lg)
                n_done += 1
                k += 1
                store.save_ledger(lg)
        store.save_ledger(lg)
    # po hipotezach: pogłębione testy kandydatów, propozycje finalistów, portfel, dane dla panelu
    from . import deep, holdout, portfolio, report
    for name, fn in (("pogłębione testy", lambda: deep.run(max_n=3)), ("finaliści", holdout.sync_proposals),
                     ("portfel", portfolio.build)):
        try:
            fn()
        except Exception as e:
            traceback.print_exc()
            store.log("blad", f"{name}: {type(e).__name__}: {str(e)[:200]}")
    report.write_all(lg, run_info=dict(finished=store.now(), hypotheses=n_done, budget_min=a.budget))
    print(f"Gotowe: {n_done} hipotez, łącznie {lg['configs']} zestawów w {lg['runs']} przebiegach.")


if __name__ == "__main__":
    main()
