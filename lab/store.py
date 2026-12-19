"""Trwały stan laboratorium w repozytorium (results/): rejestr prób, przebiegi, aktywność, ranking."""
import datetime as dt, glob, json, os
import numpy as np
from . import config as C

LEDGER = os.path.join(C.RESULTS, "ledger.json")
LEADER = os.path.join(C.RESULTS, "leaderboard.json")
LEADER_NOV = os.path.join(C.RESULTS, "leaderboard_nowosci.json")
ACTIVITY = os.path.join(C.RESULTS, "activity.jsonl")
RUNS_DIR = os.path.join(C.RESULTS, "runs")

ARCH = os.path.join(C.RESULTS, "archiwum")

# ----------------------------------------------------------------------------- wersje danych (od 2026-12-19)
_MAN = {"mtime": None, "wersje": {}}


def wersja_rynku(sym):
    """Wersja danych rynku: z manifestu danych (przebudowa) albo z config.WERSJE (np. zmiana kosztów c10).
    Przebieg zrobiony na starszej wersji jest nieaktualny i liczy się od nowa."""
    p = os.path.join(C.DATA, "manifest.json")
    try:
        mt = os.path.getmtime(p)
        if mt != _MAN["mtime"]:
            with open(p, encoding="utf-8") as f:
                m = json.load(f).get("markets") or {}
            _MAN.update(mtime=mt, wersje={k: (v or {}).get("wersja") for k, v in m.items()})
    except (FileNotFoundError, ValueError, OSError):
        _MAN.update(mtime=None, wersje={})
    w = [x for x in (_MAN["wersje"].get(sym), getattr(C, "WERSJE", {}).get(sym)) if x]
    return max(w) if w else None


def nieaktualny(rec):
    """Przebieg jest nieaktualny, gdy rynek ma nowszą wersję danych niż ta, na której go policzono. Przebiegi sprzed
    wersjonowania (bez pola dane_wersja) porównujemy czasem zakończenia."""
    w = wersja_rynku((rec or {}).get("market"))
    if not w:
        return False
    if "dane_wersja" in rec:
        return (rec.get("dane_wersja") or "") < w
    return (rec.get("finished") or "") < w


VERDICT_RANK = {"mocny kandydat": 5, "kandydat": 4, "obiecująca": 3, "słaba": 2, "odrzucona": 1, "brak danych": 0, "błąd": 0}


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if (np.isnan(f) or np.isinf(f)) else round(f, 6)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def dump(path, obj, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_clean(obj), f, ensure_ascii=False, indent=indent, separators=(",", ":") if indent is None else None)
    os.replace(tmp, path)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def ledger():
    lg = load(LEDGER, None)
    if lg is None:
        lg = dict(version=1, started_at=now(), configs=0, runs=0, hypotheses=0, done={}, struct_hashes={},
                  srs=[], by_block={}, by_market={}, holdout_used=0, n_eff_total=0.0, sr_n=0, sr_m1=0.0, sr_m2=0.0)
    if "n_eff_total" not in lg:
        # protokół 2026-12-15: przebiegi sprzed zmiany liczone ostrożnie jako 1 efektywna próba na 10 zestawów
        lg["n_eff_total"] = float(lg.get("configs", 0)) / 10.0
        lg.setdefault("sr_n", 0); lg.setdefault("sr_m1", 0.0); lg.setdefault("sr_m2", 0.0)
    return lg


def save_ledger(lg):
    lg["srs"] = lg["srs"][-5000:]
    dump(LEDGER, lg, indent=1)


def add_run(rec):
    os.makedirs(RUNS_DIR, exist_ok=True)
    path = os.path.join(RUNS_DIR, rec["finished"][:7] + ".jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(_clean(rec), ensure_ascii=False, separators=(",", ":")) + "\n")


def recent_runs(n=300):
    out = []
    for path in sorted(glob.glob(os.path.join(RUNS_DIR, "*.jsonl")), reverse=True):
        with open(path, encoding="utf-8") as f:
            lines = f.readlines()
        for ln in reversed(lines):
            try:
                out.append(json.loads(ln))
            except json.JSONDecodeError:
                continue
            if len(out) >= n:
                return out
    return out


def all_runs(aktualne=False):
    """Wszystkie przebiegi. aktualne=True: tylko ostatni przebieg każdego run_id i tylko na aktualnej wersji danych."""
    out = []
    for path in sorted(glob.glob(os.path.join(RUNS_DIR, "*.jsonl"))):
        with open(path, encoding="utf-8") as f:
            for ln in f:
                try:
                    out.append(json.loads(ln))
                except json.JSONDecodeError:
                    pass
    if aktualne:
        ost = {}
        for r in out:
            ost[r.get("run_id")] = r
        out = [r for r in ost.values() if not nieaktualny(r)]
    return out


def log(kind, text, **extra):
    os.makedirs(os.path.dirname(ACTIVITY), exist_ok=True)
    ev = dict(ts=now(), kind=kind, text=text, **extra)
    lines = []
    if os.path.exists(ACTIVITY):
        with open(ACTIVITY, encoding="utf-8") as f:
            lines = f.readlines()[-999:]
    lines.append(json.dumps(_clean(ev), ensure_ascii=False) + "\n")
    with open(ACTIVITY, "w", encoding="utf-8") as f:
        f.writelines(lines)


def activity(n=300):
    if not os.path.exists(ACTIVITY):
        return []
    with open(ACTIVITY, encoding="utf-8") as f:
        lines = f.readlines()[-n:]
    out = []
    for ln in reversed(lines):
        try:
            out.append(json.loads(ln))
        except json.JSONDecodeError:
            pass
    return out


def leaderboard():
    return [r for r in load(LEADER, []) if not nieaktualny(r)]


def leaderboard_nov():
    return [r for r in load(LEADER_NOV, []) if not nieaktualny(r)]


def oczysc_nieaktualne(lg=None):
    """Zdejmuje z rankingów przebiegi policzone na starszej wersji danych (kopie trafiają do results/archiwum/).
    Ich próby zostają w rejestrze do c11, dopóki przebieg nie zostanie przeliczony (wtedy runner.record odejmuje stary
    wkład), więc poprzeczka deflowanego Sharpe'a nie spada chwilowo. Zwraca liczbę zdjętych wpisów."""
    os.makedirs(ARCH, exist_ok=True)
    usun = 0
    for path in (LEADER, LEADER_NOV):
        lb = load(path, [])
        stare = [r for r in lb if nieaktualny(r)]
        if stare:
            with open(os.path.join(ARCH, "rankingi_nieaktualne.jsonl"), "a", encoding="utf-8") as f:
                for r in stare:
                    f.write(json.dumps(_clean(dict(r, archiwum=now())), ensure_ascii=False) + "\n")
            dump(path, [r for r in lb if not nieaktualny(r)])
            usun += len(stare)
    if usun:
        log("dane", f"Nowa wersja danych: z rankingów zdjęto {usun} wpisów policzonych na starych danych "
                    f"(kopie w results/archiwum/). Hipotezy na tych rynkach przeliczą się od nowa.")
    return usun


def odejmij_stary_wklad(lg, stary):
    """Przy przeliczeniu przebiegu na nowej wersji danych: odejmuje wkład starego przebiegu z rejestru prób (raz)."""
    if not stary or not nieaktualny(stary):
        return False
    odj = lg.setdefault("odjete", {})
    klucz = f"{stary.get('run_id')}@{stary.get('finished')}"
    if klucz in odj:
        return False
    ne = float(stary.get("n_eff") or 0.0)
    sm = stary.get("sr_mom") or [0, 0.0, 0.0]
    lg["n_eff_total"] = max(0.0, float(lg.get("n_eff_total", 0.0)) - ne)
    lg["sr_n"] = max(0, int(lg.get("sr_n", 0)) - int(sm[0]))
    lg["sr_m1"] = float(lg.get("sr_m1", 0.0)) - float(sm[1])
    lg["sr_m2"] = max(0.0, float(lg.get("sr_m2", 0.0)) - float(sm[2]))
    odj[klucz] = round(ne, 3)
    return True


def nov_key(r):
    """Ranking działu nowości: werdykt, potem wynik pomnożony przez „nowość” (1 - najwyższa korelacja z resztą)."""
    sc = (r.get("best") or {}).get("score") or -9
    nv = (r.get("novelty") or {}).get("score")
    return (VERDICT_RANK.get(r["verdict"], 0), sc * (nv if nv is not None else 0.5) if sc > 0 else sc)


def update_leaderboard(rec, keep=120):
    if rec.get("track") == "nowosci":
        lb = [r for r in leaderboard_nov() if r.get("run_id") != rec["run_id"]]
        if VERDICT_RANK.get(rec["verdict"], 0) >= 2 and rec.get("best"):
            lb.append(rec)
        lb.sort(key=nov_key, reverse=True)
        dump(LEADER_NOV, lb[:keep])
        return
    lb = [r for r in leaderboard() if r.get("run_id") != rec["run_id"]]
    if VERDICT_RANK.get(rec["verdict"], 0) >= 2 and rec.get("best"):
        lb.append(rec)
    lb.sort(key=lambda r: (VERDICT_RANK.get(r["verdict"], 0), r.get("best", {}).get("score") or -9), reverse=True)
    dump(LEADER, lb[:keep])
