"""strefa_szumu: granice zgodne z definicją, jedno wejście dziennie, koniec o 16:00, niezależność od przyszłości."""
import os, sys
import numpy as np, pandas as pd
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lab import engine as E
from lab.custom import strefa_szumu as M
from test_ostatnie_pol_godziny import _df, _ny


def test_granice_z_definicji():
    df = _df()
    up, dn, day, end, ses = M.bands(df, vm=1.5)
    t = pd.DataFrame(dict(d=day, e=end, o=df.o, c=df.c, up=up, dn=dn))[ses]
    days = sorted(t.d.unique())
    op, cl = t[t.e == 600].set_index("d").o, t[t.e == 960].set_index("d").c
    chk = 0
    for k in range(20, len(days), 7):
        r = t[(t.d == days[k]) & (t.e == 720)].iloc[0]
        p = days[k - 14:k]
        s = np.mean([abs(t[(t.d == x) & (t.e == 720)].c.iloc[0] / op[x] - 1) for x in p])
        assert r.up == pytest.approx(max(op[days[k]], cl[days[k - 1]]) * (1 + 1.5 * s))
        assert r.dn == pytest.approx(min(op[days[k]], cl[days[k - 1]]) * (1 - 1.5 * s))
        chk += 1
    assert chk > 5
    assert t[t.d.isin(days[:14])].up.isna().all()


@pytest.mark.parametrize("pora", [0, 1])
def test_jedno_wejscie_i_koniec_sesji(pora):
    df = _df()
    r = M.strategy(df, vm=1.0, powrot=0, do=900, pora=pora)
    ev, ny = r["long_sig"] | r["short_sig"], _ny(df)
    assert ev.sum() > 15 and not (r["long_sig"] & r["short_sig"]).any()
    assert pd.Series(ny[ev].strftime("%Y-%m-%d")).is_unique
    end = np.asarray(ny.hour * 60 + ny.minute + 30)
    assert end[ev].min() >= 600 and end[ev].max() <= 900
    for i in np.flatnonzero(ev):                               # pierwszy sygnał wyjścia: bar kończący się o 16:00
        j = i + 1 + int(np.argmax(r["exit_long"][i + 1:]))
        assert end[j] == 960 and ny[j].date() == ny[i].date()
    early = M.strategy(df, vm=1.0, powrot=0, do=720, pora=pora)
    e2 = early["long_sig"] | early["short_sig"]
    assert 0 < e2.sum() < ev.sum() and not (e2 & ~ev).any()


def test_powrot_do_strefy_nie_koliduje_z_wejsciem():
    r = M.strategy(_df(), vm=1.0, powrot=1)
    assert not (r["long_sig"] & r["exit_long"]).any() and not (r["short_sig"] & r["exit_short"]).any()


@pytest.mark.parametrize("p", [dict(vm=1.0, powrot=1), dict(vm=1.5, powrot=0, pora=0)])
def test_przyszlosc_bez_wplywu(p):
    df = E.bars("US500", 30).iloc[-12000:].reset_index(drop=True) if E.available("US500") else _df()
    full = M.strategy(df, **p)
    i = np.flatnonzero(full["long_sig"] | full["short_sig"])
    assert len(i) > 5
    for c in [len(df) // 2] + [int(j) + d for j in i[-6:] for d in (0, 1, 2, 5)]:
        part = M.strategy(df.iloc[:c].reset_index(drop=True), **p)
        for s in ("long_sig", "short_sig", "exit_long", "exit_short"):
            assert np.array_equal(full[s][:c], part[s])
        assert np.array_equal(full["sl"][:c], part["sl"], equal_nan=True)
