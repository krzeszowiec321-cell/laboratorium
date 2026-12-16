"""Zwiadowca GitHub: co tydzień szuka publicznych repozytoriów ze strategiami na wszystkich rynkach
(krypto, forex, złoto, ropa, indeksy, surowce), czyta README i ocenia rygor.

Ocena (prosta, jawna):
  2 pkt: test na danych spoza okresu dopasowania, ocena krocząca, holdout, test w przód / papierowy albo konto na żywo
  2 pkt: opublikowane liczby (Sharpe, CAGR, PF, trafność, obsunięcie)
  1 pkt: koszty (spread, prowizja, poślizg)
  2 pkt: wyniki z prawdziwego konta (myfxbook, fxblue, „live track record”)
  + log10(gwiazdki+1), +1 gdy zmiany w ostatnich 6 miesiącach, −5 dla list typu „awesome”

Wyjście: ideas/github_kandydaci.json (wszystko, z datą pierwszego wykrycia) i ideas/github_nowe.md
(do 15 najlepszych NOWYCH kandydatur dla agenta-odkrywcy). Uruchamiane w .github/workflows/zwiadowca.yml.
"""
import json, math, os, re, subprocess, sys, time, urllib.parse, urllib.request
import concurrent.futures as cf
from datetime import date, timedelta

ZAPYTANIA = [
    # forex
    "forex strategy backtest", "forex trading strategy out-of-sample", "EURUSD strategy backtest",
    "expert advisor backtest", "myfxbook", "topic:forex-trading",
    # złoto, ropa, surowce
    "gold trading strategy backtest", "XAUUSD strategy", "crude oil trading strategy backtest",
    "commodity futures trend following", "commodities carry strategy",
    # indeksy i kontrakty
    "trend following futures backtest", "time series momentum backtest", "SPY strategy walk-forward",
    "S&P 500 trading strategy out-of-sample", "NASDAQ futures strategy backtest", "DAX trading strategy",
    # krypto
    "bitcoin strategy backtest out-of-sample", "crypto trading strategy walk-forward",
    # ogólne i laboratoria AI
    "systematic trading strategy live results", "trading strategy live track record",
    "quant strategy paper trading results", "mean reversion pairs trading backtest",
    "volatility risk premium strategy backtest", "seasonality trading strategy backtest",
    "autoresearch trading", '"strategy lab" trading', "autonomous quant research",
]
WZORY = dict(
    rygor=r"out[- ]of[- ]sample|\bOOS\b|hold[- ]?out|walk[- ]forward|deflated|forward[- ]test|paper[- ]trad|live (account|trading|results)|track record",
    na_zywo=r"myfxbook|fxblue|live (account|trading results|track record)|verified (track|results|account)|real money",
    liczby=r"sharpe[^\n]{0,40}\d|\bcagr\b[^\n]{0,40}\d|profit factor[^\n]{0,30}\d|win rate[^\n]{0,30}\d|max(imum)? drawdown[^\n]{0,30}\d|annual(ized)? return[^\n]{0,30}\d",
    koszty=r"\bspread|commission|slippage|\bfees?\b|\bswap\b|transaction cost",
    lista=r"curated list|\bawesome\b",
)
RYNKI = dict(
    krypto=r"\bbtc\b|bitcoin|crypto|binance", forex=r"\bforex\b|\bFX\b|EUR/?USD|GBP/?USD|USD/?JPY|AUD/?USD|currency pair",
    zloto=r"\bgold\b|XAU", ropa=r"crude|\bWTI\b|brent|\boil\b",
    indeksy=r"S&P|\bSPX\b|\bSPY\b|NASDAQ|\bQQQ\b|\bDAX\b|GER40|US100|US500|index futures", surowce=r"commodit|futures",
)
TU = os.path.dirname(os.path.abspath(__file__))
PLIK_JSON = os.path.join(TU, "..", "ideas", "github_kandydaci.json")
PLIK_MD = os.path.join(TU, "..", "ideas", "github_nowe.md")


def api(sciezka):
    """GitHub REST: z tokenem GITHUB_TOKEN (Actions) albo przez `gh api` (lokalnie)."""
    tok = os.environ.get("GITHUB_TOKEN")
    if tok:
        req = urllib.request.Request("https://api.github.com" + sciezka, headers={
            "Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "User-Agent": "laboratorium-zwiadowca"})
        for proba in range(3):
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return json.load(r)
            except Exception as e:
                if proba == 2:
                    print("  błąd API:", e, flush=True)
                    return {}
                time.sleep(20)
    r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", sciezka], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else {}


def readme(nazwa):
    for plik in ("README.md", "readme.md", "Readme.md", "README.MD", "README.rst", "README"):
        try:
            with urllib.request.urlopen(f"https://raw.githubusercontent.com/{nazwa}/HEAD/{plik}", timeout=20) as r:
                return r.read(400_000).decode("utf-8", "ignore")
        except Exception:
            continue
    return ""


def ocen(info, tekst, dzis):
    t = tekst + " " + info["opis"]
    f = {k: bool(re.search(w, t, re.I)) for k, w in WZORY.items()}
    rynki = [k for k, w in RYNKI.items() if re.search(w, t, re.I)]
    pol_roku = (dzis - timedelta(days=183)).isoformat()
    wynik = (2 * f["rygor"] + 2 * f["liczby"] + f["koszty"] + 2 * f["na_zywo"] + math.log10(info["gwiazdki"] + 1)
             + (info["zmiana"] >= pol_roku) - 5 * f["lista"])
    return dict(f, rynki=rynki, wynik=round(wynik, 2), readme=len(tekst))


PLIK_PERELKI = os.path.join(TU, "..", "ideas", "github_perelki.md")


def dobre(v):
    return v["rygor"] and v["liczby"] and v["koszty"] and not v["lista"]


def zapisz_liste(znane, przejrzano, nowe, dzis):
    """Kolejka dla odkrywcy: najlepsze NIEPRZEJRZANE kandydatury (nieobecne w github_perelki.md), nowe oznaczone."""
    przejrzane = set()
    if os.path.exists(PLIK_PERELKI):
        przejrzane = set(re.findall(r"github\.com/([\w.-]+/[\w.-]+)", open(PLIK_PERELKI).read()))
    wszystkie = [(n, v) for n, v in znane.items() if dobre(v)]
    kolejka = sorted([(n, v) for n, v in wszystkie if n not in przejrzane], key=lambda x: -x[1]["wynik"])
    linie = [f"# Kandydatury z GitHuba do przejrzenia ({dzis.isoformat()})", "",
             f"Przejrzano {przejrzano} repozytoriów. W bazie z rygorem, liczbami i kosztami: {len(wszystkie)}, "
             f"z tego nieprzejrzanych: {len(kolejka)}, nowych w tym przeglądzie: {len(nowe)}. Poniżej 15 najlepszych nieprzejrzanych.",
             "Odkrywca: przeczytaj README, sprawdź, czy reguły są jawne i dają się przetestować u nas, i wpisz decyzję w `ideas/github_perelki.md` "
             "(wtedy pozycja znika z tej listy).", "",
             "| Ocena | Gwiazdki | Rynki | Repozytorium | Opis | Na żywo | Nowe |", "|---|---|---|---|---|---|---|"]
    for n, v in kolejka[:15]:
        linie.append(f"| {v['wynik']} | {v['gwiazdki']} | {', '.join(v['rynki']) or '—'} | [{n}]({v['url']}) | "
                     f"{v['opis'].replace('|', '/')[:90]} | {'tak' if v['na_zywo'] else ''} | {'tak' if n in nowe else ''} |")
    open(PLIK_MD, "w").write("\n".join(linie) + "\n")


def main():
    dzis = date.today()
    znane = json.load(open(PLIK_JSON)) if os.path.exists(PLIK_JSON) else {}
    repo = {}
    for q in ZAPYTANIA:
        for sort, n in (("stars", 100), ("updated", 50)):
            d = api(f"/search/repositories?q={urllib.parse.quote(q)}&sort={sort}&order=desc&per_page={n}")
            time.sleep(2.2)                                   # limit wyszukiwarki: 30 zapytań na minutę
            for i in d.get("items", []):
                if i.get("fork") or i.get("archived"):
                    continue
                repo[i["full_name"]] = dict(gwiazdki=i["stargazers_count"], zmiana=i["pushed_at"][:10],
                                            opis=(i.get("description") or "")[:140], url=i["html_url"])
    print(f"znaleziono {len(repo)} repozytoriów (bez forków i archiwów)", flush=True)
    with cf.ThreadPoolExecutor(10) as ex:
        teksty = dict(zip(repo, ex.map(readme, repo)))
    nowe = []
    for nazwa, info in repo.items():
        info.update(ocen(info, teksty[nazwa], dzis))
        stare = znane.get(nazwa)
        info["pierwszy_raz"] = stare["pierwszy_raz"] if stare else dzis.isoformat()
        if dobre(info) and (not stare or info["wynik"] >= stare.get("wynik", 0) + 1):   # nowe albo wyraźnie lepiej opisane
            nowe.append((nazwa, info, bool(stare)))
        znane[nazwa] = info
    json.dump(znane, open(PLIK_JSON, "w"), ensure_ascii=False, indent=0, sort_keys=True)
    zapisz_liste(znane, len(repo), {n for n, _, _ in nowe}, dzis)
    print(f"nowych albo lepiej opisanych: {len(nowe)}; zapisano {os.path.relpath(PLIK_MD)}", flush=True)


if __name__ == "__main__":
    if "--lista" in sys.argv:                                  # tylko odśwież kolejkę z zapisanej bazy, bez szukania
        baza = json.load(open(PLIK_JSON))
        zapisz_liste(baza, len(baza), set(), date.today())
        print("odświeżono", os.path.relpath(PLIK_MD))
    else:
        sys.exit(main())
