"""EUR/USD i USD/JPY na koniec miesiąca: zabezpieczenia walutowe funduszy po ruchu giełdy w USA (1D).

Gdy akcje w USA wzrosły w ciągu miesiąca, zagraniczny fundusz z zabezpieczeniem walutowym ma za mało sprzedanych dolarów
i przed końcem miesiąca musi sprzedać ich więcej. Po spadku giełdy odwrotnie. Gramy więc przeciw dolarowi po wzroście
US500 i za dolarem po spadku, od zamknięcia na `w` dni roboczych przed końcem miesiąca do zamknięcia ostatniego dnia.
Źródło: Melvin, Prins, "Equity hedging and exchange rates at the London 4 p.m. fix" (Journal of Financial Markets 2015).

- k: |ruch US500 od końca poprzedniego miesiąca| >= k x typowy ruch z tylu sesji (odchylenie z 60 sesji);
- przes: przesunięcie okna o tyle dni roboczych wcześniej (0 = koniec miesiąca; 10 = próba kontrolna w środku miesiąca).
US500 kończy sesję przed zamknięciem doby walutowej, więc jest już znany. Liczy się tylko data, nie godzina. US500 jest
czytany bez okresu HOLDOUT, więc od 2025-01-01 moduł nie daje sygnałów."""
import numpy as np, pandas as pd
from .. import engine as E, ind as I

TFS = ("D",)
SPACE = {"w": [1, 2, 3], "k": [0.0, 0.5, 1.0], "sl_atr": [1.5, 3.0], "przes": [0]}
USD_SIGN = {"EURUSD": 1, "USDJPY": -1}          # +1: słabszy dolar = wzrost kursu


def month_move(date):
    """Ruch US500 od ostatniego zamknięcia poprzedniego miesiąca w typowych ruchach; ostatnia sesja z datą <= date."""
    p = E.bars("US500", "D")
    d, lc = pd.DatetimeIndex(p["date"]), np.log(p.c.values.astype(float))
    ym = d.year.values * 12 + d.month.values
    prev = np.searchsorted(ym, ym, side="left") - 1             # ostatnia sesja poprzedniego miesiąca
    sd = pd.Series(lc).diff().rolling(60).std().values
    ok = prev >= 0
    z = np.full(len(p), np.nan)
    nb = np.arange(len(p)) - prev
    z[ok] = (lc[ok] - lc[prev[ok]]) / (sd[prev[ok]] * np.sqrt(nb[ok]))
    x = pd.DatetimeIndex(date)
    j = np.searchsorted(d.values, x.values, side="right") - 1
    jj = np.maximum(j, 0)
    good = (j >= 0) & (ym[jj] == x.year.values * 12 + x.month.values) & ((x.values - d.values[jj]) <= np.timedelta64(4, "D"))
    return np.where(good, z[jj], np.nan)


def strategy(df, w=2, k=0.5, sl_atr=3.0, przes=0):
    n, sgn = len(df), USD_SIGN.get(df.attrs.get("sym"))
    none = np.zeros(n, bool)
    sl = float(sl_atr) * I.atr(df, 14)
    if sgn is None or "tdl" not in df or not E.available("US500"):
        return dict(long_sig=none, short_sig=none.copy(), sl=sl, max_hold_bars=int(w))
    left = df["tdl"].values - int(przes)
    z = np.nan_to_num(month_move(df["date"].values)) * sgn
    ev = (left == int(w)) & (np.abs(z) >= float(k))
    out = left <= 0
    return dict(long_sig=ev & (z > 0), short_sig=ev & (z < 0), exit_long=out, exit_short=out, sl=sl, max_hold_bars=int(w) + 1)
