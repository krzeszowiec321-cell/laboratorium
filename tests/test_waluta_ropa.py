"""waluta_ropa: strona sygnału, brak sygnału po pełnej reakcji i przyczynowość (dane sztuczne)."""
import os, sys
import numpy as np
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab.custom import waluta_ropa as wr


def _ceny(beta, reakcja, n=400):
    rng = np.random.default_rng(7)
    ro = rng.normal(0, 0.01, n)
    rc = beta * ro + rng.normal(0, 0.001, n)
    ro[-1], rc[-1] = 0.05, beta * 0.05 * reakcja          # ostatnia sesja: duży wzrost ropy
    return np.exp(np.cumsum(rc)), 70 * np.exp(np.cumsum(ro))


@pytest.mark.parametrize("beta", [0.2, -0.2])
def test_strona(beta):
    up, dn = wr.signals(*_ceny(beta, 0.0), 1, 2.0)
    assert bool(up[-1]) == (beta > 0) and bool(dn[-1]) == (beta < 0)
    up, dn = wr.signals(*_ceny(beta, 1.0), 1, 2.0)
    assert not up[-1] and not dn[-1]


@pytest.mark.parametrize("n", [1, 3])
def test_przyczynowosc(n):
    c, o = _ceny(-0.2, 0.0)
    full = wr.signals(c, o, n, 1.0)
    assert full[0].sum() + full[1].sum() > 5
    for k in (200, 300, 399):
        for a, b in zip(full, wr.signals(c[:k], o[:k], n, 1.0)):
            assert np.array_equal(a[:k], b)
