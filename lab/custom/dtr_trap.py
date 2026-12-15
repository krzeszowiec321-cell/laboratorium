"""Strategia bota użytkownika (K1): „Trap” z Day Type Radar [BullByte] + filtr połowy kanału AutoFib, wykres 30 min.

Port silnika zdarzeń z wcześniejszej, sprawdzonej względem Pine replikacji (strats.py: dtr_events, backtest.py: run_dtr).
Reguły K1 (jak w workerze bota):
- doba UTC; pierwsze ok. 2 h to zakres otwarcia (IB); „Trap” = wybicie poza IB, które w ciągu trap_min minut
  zamyka się z powrotem w środku → sygnał w przeciwną stronę, maks. 1 Trap na dobę;
- filtr: long tylko, gdy zamknięcie jest nad połową kanału zamknięć z fib_days dni (short: pod);
- stop = odległość od ekstremum wybicia x 1,25; cel = rr x stop; wyjście najpóźniej na otwarciu nowej doby UTC;
- bez wejścia, jeśli następny bar otwiera nową dobę; sygnał przeciwny nie zamyka pozycji; jedna pozycja naraz.
"""
import numpy as np
from .. import ind as I

SPACE = {"trap_min": [30, 40, 50], "fib_days": [30, 44, 60], "rr": [2.0, 3.0, 4.0]}
TFS = (30,)
DAY = 86400000


def _tf_minutes(df):
    tf = df.attrs.get("tf")
    if isinstance(tf, (int, np.integer)):
        return int(tf)
    ts = df.ts.values
    return int(np.median(np.diff(ts[: min(len(ts), 2000)])) // 60000) if len(ts) > 1 else 30


def trap_events(df, tf, accept_min=15, trap_min=40, poke_atr=0.25, buf_atr=0.25, atr_len=14, max_fails=2,
                unlock_atr=1.0, min_risk_atr=0.5):
    o, h, l, c = df.o.values, df.h.values, df.l.values, df.c.values
    ts = df.ts.values.astype(np.int64)
    n = len(c)
    sess = 1440.0
    drv_bars = max(1.0, round(min(30.0, sess * 0.04) / tf))
    drv_min = drv_bars * tf
    ib_bars = min(max(3.0, round(min(120.0, sess * 0.16) / tf)), max(1.0, np.floor(sess * 0.4 / tf)))
    ib_min = max(ib_bars * tf, drv_min + tf)
    trap_ms, accept_ms, ib_ms = trap_min * 60000, accept_min * 60000, int(ib_min * 60000)
    cut_ms = int(sess * 0.92 * 60000)
    tr = I.true_range(h, l, c)
    a_raw = I.rma(tr, atr_len)
    atrv = np.where(np.isnan(a_raw), tr, a_raw)
    day = ts // DAY
    newsess = np.r_[False, day[1:] != day[:-1]]
    tclose = ts + tf * 60000
    sT = np.zeros(n, int)
    kT = np.full(n, np.nan)

    def f_risk(stop_raw, px, a):
        return max(abs(px - stop_raw), min_risk_atr * a)

    armed = False
    startD = 0; ibHi = ibLo = 0.0; ibDone = False
    exSide = 0; exStartT = None; exExt = 0.0; exAcc = False
    fails = 0; churn = False; probeT = None; fired = False
    for i in range(n):
        if newsess[i]:
            armed = True
            startD = ts[i]; ibHi = h[i]; ibLo = l[i]; ibDone = False
            exSide = 0; exStartT = None; exExt = 0.0; exAcc = False
            fails = 0; churn = False; probeT = None; fired = False
        if not armed:
            continue
        s_t = 0
        elapsed = tclose[i] - startD
        if not ibDone:
            ibHi = max(ibHi, h[i]); ibLo = min(ibLo, l[i])
            if elapsed >= ib_ms:
                ibDone = True
        else:
            a = atrv[i]
            ibR = ibHi - ibLo
            buf = min(buf_atr * a, 0.12 * ibR)
            poke = min(poke_atr * a, 0.15 * ibR)
            upC = c[i] > ibHi + buf
            dnC = c[i] < ibLo - buf
            upP = (not upC) and h[i] >= ibHi + poke
            dnP = (not dnC) and l[i] <= ibLo - poke
            if churn and (c[i] > ibHi + unlock_atr * a or c[i] < ibLo - unlock_atr * a):
                churn = False
                fails = 0
            if exSide == 0:
                if not churn:
                    probeOK = probeT is None or tclose[i] - probeT > trap_ms
                    if upC or dnC:
                        exSide = 1 if upC else -1
                        exStartT = tclose[i]
                        exExt = h[i] if upC else l[i]
                        exAcc = False
                    elif (upP and not dnP and probeOK) or (dnP and not upP and probeOK):
                        probeT = tclose[i]       # próba (Probe) — w K1 nie handlujemy, ale blokuje okno jak w Pine
            else:
                exExt = max(exExt, h[i]) if exSide == 1 else min(exExt, l[i])
                beyond = upC if exSide == 1 else dnC
                failed = c[i] <= ibHi if exSide == 1 else c[i] >= ibLo
                if beyond:
                    if (not exAcc) and exStartT is not None and tclose[i] - exStartT >= accept_ms:
                        exAcc = True
                elif failed:
                    if exStartT is not None and tclose[i] - exStartT <= trap_ms:
                        s_t = -exSide
                        kT[i] = f_risk(exExt, c[i], a)
                    fails += 2 if exAcc else 1
                    if fails >= max_fails and not churn:
                        churn = True
                    exSide = 0; exStartT = None; exAcc = False
                    if (not churn) and (upC or dnC):
                        exSide = 1 if upC else -1
                        exStartT = tclose[i]
                        exExt = h[i] if upC else l[i]
                        exAcc = False
                elif not exAcc:
                    exSide = 0; exStartT = None; exAcc = False
        if elapsed >= cut_ms:
            s_t = 0
        if s_t != 0:
            if fired:
                s_t = 0
            else:
                fired = True
        sT[i] = s_t
    return sT, kT


def fib_half(c, L):
    mx, mn = I.roll_max(c, L), I.roll_min(c, L)
    f = np.where(c > mn + 0.5 * (mx - mn), 1, -1)
    f[np.isnan(mx)] = 0
    return f


def strategy(df, trap_min=40, fib_days=44, rr=3.0, risk_mult=1.25):
    tf = _tf_minutes(df)
    if tf >= 720:   # silnik zdarzeń ma sens tylko na barach śróddziennych
        z = np.zeros(len(df), bool)
        return dict(long_sig=z, short_sig=z.copy(), sl=np.full(len(df), np.nan))
    sT, kT = trap_events(df, tf, trap_min=int(trap_min))
    filt = fib_half(df.c.values, int(fib_days * 1440 / tf))
    sig = np.where((sT != 0) & (sT == filt), sT, 0)
    ts = df.ts.values.astype(np.int64)
    last_of_day = ((ts + tf * 60000) % DAY) == 0          # następny bar otwiera nową dobę UTC
    sig = np.where(last_of_day, 0, sig)
    sl = kT * risk_mult
    return dict(long_sig=sig == 1, short_sig=sig == -1, sl=sl, tp=sl * float(rr),
                exit_long=last_of_day, exit_short=last_of_day.copy())
