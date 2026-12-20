"""Test zaglądania w przyszłość dla strategii własnych (lab/custom/*.py): wynik na danych uciętych w punkcie c musi być
identyczny z wynikiem na pełnych danych dla wszystkich barów przed c."""
import glob, importlib, os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E

MODS = sorted(os.path.basename(p)[:-3] for p in glob.glob(os.path.join(os.path.dirname(__file__), "..", "lab", "custom", "*.py"))
              if not p.endswith("__init__.py"))
KEYS = ("long_sig", "short_sig", "exit_long", "exit_short", "sl", "tp", "trail", "pend_long", "pend_short")


def _eq(a, b):
    a, b = np.asarray(a), np.asarray(b)
    if a.dtype == bool or b.dtype == bool:
        return np.array_equal(a.astype(bool), b.astype(bool))
    return np.array_equal(a.astype(float), b.astype(float), equal_nan=True)


def _params(space, which):
    return {k: (v[0] if which == 0 else v[-1] if which == 2 else v[len(v) // 2]) for k, v in space.items()}


@pytest.mark.parametrize("mod", MODS)
@pytest.mark.parametrize("tfi", [0, 1])
@pytest.mark.parametrize("which", [0, 2])
def test_custom_causal(mod, tfi, which):
    if not E.available("BTCUSDT"):
        pytest.skip("brak danych BTC")
    m = importlib.import_module(f"lab.custom.{mod}")
    tfs = list(getattr(m, "TFS", ("D", 240)))
    if tfi >= len(tfs):
        pytest.skip("moduł ma jeden interwał")
    tf = tfs[tfi]
    df = E.bars("BTCUSDT", tf)
    if tf != "D":
        df = df.iloc[-4000:].reset_index(drop=True)
    p = _params(getattr(m, "SPACE", {}), which)
    try:
        full = m.strategy(df, **p)
    except RuntimeError as e:
        if "brak danych" not in str(e):
            raise
        pytest.skip(str(e))
    rng = np.random.default_rng(11)
    sig = np.flatnonzero(np.asarray(full.get("long_sig") if full.get("long_sig") is not None else np.zeros(len(df)), bool))
    cuts = list(rng.integers(len(df) // 3, len(df), 6)) + [int(i) + d for i in sig[-4:] for d in (1, 2, 3) if i + d < len(df)]
    for c in cuts:
        part = m.strategy(df.iloc[:c].reset_index(drop=True), **p)
        for k in KEYS:
            if full.get(k) is None or np.ndim(full[k]) == 0:
                continue
            assert _eq(np.asarray(full[k])[:c], np.asarray(part[k])[:c]), f"{mod} {tf} {p}: '{k}' różni się przy cięciu {c}"
