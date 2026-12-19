"""Konfiguracja laboratorium: rynki, koszty, okresy i progi kryteriów.

Okresy (ustalone na stałe, nie zmieniamy ich pod wyniki):
- TRAIN:   od początku danych rynku do 2020-12-31
- VALID:   2021-01-01 .. 2024-12-31
- HOLDOUT: od 2025-01-01. Zablokowany. Liczony tylko przez workflow "holdout" (ręcznie, raz na strategię)
           i przez test w przód (shadow) dla zamrożonych finalistów. Silnik odmawia allow_holdout bez LAB_HOLDOUT=1.
"""
import os
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.environ.get("LAB_DATA", os.path.join(ROOT, "data"))
RESULTS = os.environ.get("LAB_RESULTS", os.path.join(ROOT, "results"))
DOCS_DATA = os.environ.get("LAB_DOCS_DATA", os.path.join(ROOT, "docs", "data"))
QUEUE = os.path.join(ROOT, "queue")

TRAIN_END = pd.Timestamp("2021-01-01").value // 10**6
VALID_END = pd.Timestamp("2025-01-01").value // 10**6   # początek HOLDOUT
DAY = 86400000

# Koszty: comm/comm_tp/slip = ułamek ceny na stronę; fin_l/fin_s = koszt finansowania na dobę (ułamek ceny).
# spread: None (krypto: koszt w prowizji), ("pts", x) stały spread w punktach, ("bp", x) w punktach bazowych.
# day: definicja świecy dziennej: "utc" (krypto), "fx" (doba kończona 16:55 NY), "ny_cash" (9:30-15:55 NY), "de_cash" (9:00-17:25 Frankfurt)
MARKETS = {
    "BTCUSDT": dict(start="2017-09-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.00005, fin_l=0.0003, fin_s=0.0,
                    group="crypto", day="utc", controls=["ETHUSDT", "SOLUSDT"], source="binance"),
    "ETHUSDT": dict(start="2017-09-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.00005, fin_l=0.0003, fin_s=0.0,
                    group="crypto", day="utc", controls=["BTCUSDT", "SOLUSDT"], source="binance"),
    "SOLUSDT": dict(start="2020-09-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0001, fin_l=0.0003, fin_s=0.0,
                    group="crypto", day="utc", controls=["BTCUSDT", "ETHUSDT"], source="binance"),
    # monety z bota użytkownika (dodane 15.12): poślizg 0,01–0,02%, bo płytsze rynki
    "BNBUSDT":  dict(start="2017-12-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0001, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "XRPUSDT":  dict(start="2018-06-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0001, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "ADAUSDT":  dict(start="2018-05-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0001, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "LINKUSDT": dict(start="2019-02-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0001, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "DOGEUSDT": dict(start="2019-08-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0001, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "AAVEUSDT": dict(start="2020-11-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0002, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "INJUSDT":  dict(start="2020-11-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0002, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "OPUSDT":   dict(start="2022-07-01", spread=None, comm=0.0002, comm_tp=0.0, slip=0.0002, fin_l=0.0003, fin_s=0.0,
                     group="crypto", day="utc", controls=[], source="binance"),
    "XAUUSD":  dict(start="2010-01-01", spread=("bp", 1.2), comm=0.000015, comm_tp=0.000015, slip=0.00002, fin_l=0.0001, fin_s=0.0001,
                    group="metal", day="fx", controls=["XAGUSD"], source="dukascopy", duka="xauusd"),
    "XAGUSD":  dict(start="2012-01-02", spread=("bp", 6.0), comm=0.000015, comm_tp=0.000015, slip=0.00002, fin_l=0.0001, fin_s=0.0001,
                    group="metal", day="fx", controls=["XAUUSD"], source="dukascopy", duka="xagusd"),
    "US100":   dict(start="2013-06-01", spread=("pts", 1.5), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00015, fin_s=0.00005,
                    group="index", day="ny_cash", controls=["GER40"], source="dukascopy", duka="usatechidxusd"),
    "US500":   dict(start="2013-06-01", spread=("pts", 0.5), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00015, fin_s=0.00005,
                    group="index", day="ny_cash", controls=["GER40"], source="dukascopy", duka="usa500idxusd"),
    "GER40":   dict(start="2013-10-01", spread=("pts", 1.5), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00015, fin_s=0.00005,
                    group="index", day="de_cash", controls=["US500"], source="dukascopy", duka="deuidxeur"),
}
# rynki dopisane przez dział nowości (lab/markets_extra.py) — błędny plik nie może zatrzymać laboratorium
EXTRA_MAIN = []
try:
    from .markets_extra import EXTRA as _EXTRA
    for _k, _v in dict(_EXTRA).items():
        if _k in MARKETS or not isinstance(_v, dict):
            continue
        _need = {"start", "spread", "comm", "comm_tp", "slip", "fin_l", "fin_s", "group", "day", "source"}
        if _need <= set(_v) and _v["day"] in ("utc", "fx", "ny_cash", "de_cash") and _v["source"] in ("binance", "dukascopy"):
            _v = dict(_v)
            _v.setdefault("controls", [])
            MARKETS[_k] = _v
            EXTRA_MAIN.append(_k)
except Exception as _e:  # pragma: no cover
    import sys as _sys
    print(f"UWAGA: pomijam lab/markets_extra.py ({_e})", file=_sys.stderr)

# rynki, na których generator szuka (kontrolne służą do sprawdzania)
MAIN = ["BTCUSDT", "ETHUSDT", "XAUUSD", "US100", "US500", "BNBUSDT", "XRPUSDT", "ADAUSDT", "LINKUSDT", "DOGEUSDT"]
TFS = [60, 240, "D"]

# dział nowości szuka na wszystkich rynkach głównych i na nowo dopisanych
NOV_MAIN = MAIN + [m for m in EXTRA_MAIN if m not in MAIN]

# Rynki kontrolne krypto: wszystkie pozostałe monety z wystarczającą historią (kryterium c6: większość z nich na plusie)
CRYPTO_CONTROLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "ADAUSDT", "LINKUSDT", "DOGEUSDT"]
for _m, _v in MARKETS.items():
    if _v["group"] == "crypto":
        _v["controls"] = [x for x in CRYPTO_CONTROLS if x != _m]

# Koszty MEXC (kryterium c10): standardowa stawka bazowa futures wg mexc.com/zero-fee (stan 12.2026): maker 0%, taker 0,04%;
# plus poślizg 0,005%. Promocje (np. BTC 0%/0,01%, pary „0 Fee Fest”) celowo pomijamy — mogą się skończyć.
MEXC_COST = dict(comm=0.0004, comm_tp=0.0, slip=0.00005)
# Wersje danych niezależne od pliku z danymi (np. zmiana kosztów c10 dla par krypto 2026-12-19): przebiegi zakończone
# wcześniej są nieaktualne i liczą się od nowa. Wersje z przebudowy danych są w data/manifest.json (lab/data.py).
WERSJE = {"ETHBTC": "2026-12-19T12:50:00Z", "BNBBTC": "2026-12-19T12:50:00Z"}


def koszt_wykonania(sym):
    """Koszty wykonania do c10, HOLDOUT, obserwacji i portfela (od 2026-12-19, zależnie od rynku):
    - krypto w USDT: MEXC (taker 0,04% + poślizg),
    - pary krypto (np. ETH/BTC, BNB/BTC): na MEXC to dwie nogi w USDT, więc podwójna prowizja i poślizg,
    - pozostałe (FX, surowce, indeksy): własny model kosztów rynku ×2 (spread, prowizja, poślizg, finansowanie)."""
    m = MARKETS[sym]
    if m["source"] == "binance":
        if sym.endswith("USDT"):
            return dict(cost=MEXC_COST, stress=1.0)
        return dict(cost={k: 2 * v for k, v in MEXC_COST.items()}, stress=1.0)
    return dict(cost=None, stress=2.0)


def opis_kosztu(sym):
    m = MARKETS[sym]
    if m["source"] == "binance":
        return "koszty MEXC" if sym.endswith("USDT") else "koszty MEXC ×2 (dwie nogi)"
    return "koszty rynku ×2"

# Progi kryteriów (protokół, wersja z 2026-12-14). Klucz "D" = świece dzienne.
CRIT = {
    "min_train_n": {30: 60, 60: 60, 240: 60, "D": 25},   # 1D: TRAIN krypto trwa tylko 3,3 roku (od 09.2017)
    "min_valid_n": {30: 30, 60: 30, 240: 30, "D": 20},
    "min_rtr": 0.05,          # c2: R/transakcję w TRAIN i VALID
    "years_frac": 0.6,        # c3: odsetek lat na plusie
    "plateau_frac": 0.6,      # c4: odsetek sąsiadów na plusie (krypto: 0.7)
    "plateau_frac_crypto": 0.7,
    "pbo_max": 0.3,           # c7
    "valid_R_per_year": {30: 8.0, 60: 8.0, 240: 8.0, "D": 4.0},   # c8: suma R rocznie w VALID
    "t_min": 2.0,             # c8: statystyka t średniego R (TRAIN+VALID)
    "rand_p": 0.05,           # c9: test losowych wejść
    "dsr_min": 0.95,          # c11: deflowany Sharpe przy globalnej liczbie prób
    "control_min_n": {30: 30, 60: 30, 240: 30, "D": 20},
}
MAX_COMBOS = 200              # maks. zestawów na hipotezę (plus sąsiedzi najlepszych)
MAX_FULL_CHECKS = 4           # ilu najlepszych zestawów przechodzi pełne kontrole c4..c11

# Szacunek miesięczny: ryzyko na transakcję dobierane tak, żeby historyczne obsunięcie (TRAIN+VALID) = 20%
TARGET_DD = 0.20


def tf_key(tf):
    return "D" if tf in ("D", "1D", 1440) else int(tf)


def tf_label(tf):
    k = tf_key(tf)
    return {30: "30m", 60: "1h", 240: "4h", "D": "1D"}.get(k, f"{k}m")


TF_FROM_LABEL = {"30m": 30, "1h": 60, "4h": 240, "1D": "D"}
