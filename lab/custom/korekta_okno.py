"""Perełka z GitHuba nr 5 (backtrader-pullback-window-xauusd) razem z xau-traderbot: okno wejścia po korekcie w trendzie.

Po polsku: w trendzie czekamy, aż cena cofnie się o kilka świec, a potem wchodzimy dopiero wtedy, gdy w ciągu kilku
następnych świec przebije szczyt tej korekty (long; short odwrotnie). To inna reguła niż klocek ema_pullback, który
wchodzi przy samym dotknięciu EMA, bez potwierdzenia końca korekty.

- trend long: EMA(szybka) nad EMA(wolna) i zamknięcie nad EMA(wolna) (short odwrotnie);
- korekta: co najmniej `k` kolejnych zamknięć niżej od poprzedniego (long) w trendzie; zapamiętujemy szczyt i dołek korekty;
- okno: pierwsze zamknięcie wyżej od poprzedniego kończy korektę i otwiera okno na `okno` świec (licząc tę świecę);
  wejście, gdy zamknięcie przebije szczyt korekty; okno gaśnie po czasie, po zejściu pod dołek korekty, przy nowej
  korekcie albo gdy trend zniknie;
- dotyk=1: korekta musi dotknąć EMA(szybka) (dołek korekty <= EMA szybka), jak w xau-traderbot; dotyk=0 bez warunku;
- SL: pod dołkiem korekty minus `buf` ATR(14), co najmniej 0,5 ATR; TP: `tp_r` × odległość SL.
Wszystko liczone na zamknięciu świecy, pętla idzie tylko do przodu (bez zaglądania w przyszłość)."""
import numpy as np
from .. import ind as I

TFS = (240, 60)
SPACE = {"k": [2, 3], "okno": [3, 6], "tp_r": [1.5, 2.5], "buf": [0.5], "fast": [20], "slow": [100], "dotyk": [1, 0]}


def _scan(c, h, l, ef, up, k, okno, dotyk):
    """Jedna strona (long; short liczymy na cenach odbitych). Zwraca (sygnał, dołek korekty)."""
    n = len(c)
    sig = np.zeros(n, bool)
    lvl_stop = np.full(n, np.nan)
    cnt, ph, pl, touch = 0, -np.inf, np.inf, False
    armed, level, stop, left = False, 0.0, 0.0, 0
    for i in range(1, n):
        if not up[i]:
            cnt, armed = 0, False
            continue
        down = c[i] < c[i - 1]
        if down:
            if cnt == 0:
                ph, pl, touch = -np.inf, np.inf, False
            cnt += 1
            ph, pl = max(ph, h[i]), min(pl, l[i])
            touch = touch or (l[i] <= ef[i])
            armed = False
            continue
        if cnt > 0:                                   # pierwsza świeca w górę po korekcie
            if cnt >= k and (touch or not dotyk):
                armed, level, stop, left = True, ph, pl, okno
            cnt = 0
        if armed:
            if l[i] < stop:
                armed = False
            elif c[i] > level:
                sig[i], lvl_stop[i] = True, stop
                armed = False
            else:
                left -= 1
                if left <= 0:
                    armed = False
    return sig, lvl_stop


def strategy(df, k=2, okno=3, tp_r=2.0, buf=0.5, fast=20, slow=100, dotyk=1):
    c, h, l = (df[x].values.astype(float) for x in ("c", "h", "l"))
    n = len(c)
    ef, es = I.ema(c, int(fast)), I.ema(c, int(slow))
    warm = np.arange(n) >= int(slow)
    up = warm & (ef > es) & (c > es)
    dn = warm & (ef < es) & (c < es)
    k, okno, dotyk = int(k), int(okno), bool(int(dotyk))
    ls, lst = _scan(c, h, l, ef, up, k, okno, dotyk)
    ss, sst = _scan(-c, -l, -h, -ef, dn, k, okno, dotyk)          # short = long na cenach odbitych
    a = I.atr(df, 14)
    sl = np.full(n, np.nan)
    sl[ls] = c[ls] - lst[ls] + float(buf) * a[ls]
    sl[ss] = (-sst[ss]) - c[ss] + float(buf) * a[ss]
    sl = np.maximum(sl, 0.5 * a)
    return dict(long_sig=ls, short_sig=ss, sl=sl, tp=float(tp_r) * sl)
