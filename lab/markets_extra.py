"""Rynki dodawane przez dział nowości (agent „odkrywca”). Tylko DOPISUJEMY nowe wpisy — istniejących rynków nie zmieniamy.

Każdy wpis: symbol -> dict jak w config.MARKETS, plus źródło danych:
- krypto z Binance:  source="binance" (symbol musi istnieć na Binance spot, np. "AVAXUSDT")
- CFD/FX/surowce:    source="dukascopy", histdata="<para z lab/histdata_pairs.csv>" (historia M1 z HistData),
                     duka="<kod instrumentu Dukascopy>" (świeże dni), opcjonalnie duka_scale (dzielnik cen Dukascopy)
Pola kosztów: spread ("pts", x) albo ("bp", x), comm, comm_tp, slip, fin_l, fin_s (ułamki ceny; fin = na dobę).
day: "utc" | "fx" | "ny_cash" | "de_cash";  group: "crypto" | "metal" | "index" | "fx" | "energy";  controls: lista rynków.

Przykład (zakomentowany):
    "WTIUSD": dict(start="2012-01-02", spread=("bp", 4.0), comm=0.0, comm_tp=0.0, slip=0.00003, fin_l=0.0002, fin_s=0.0002,
                   group="energy", day="fx", controls=[], source="dukascopy", histdata="wtiusd", duka="lightcmdusd"),
"""
EXTRA = {
    # 2026-12-16 rano. Koszty ostrożne, jak u brokera detalicznego. Rynki kontrolne puste: c6 = 4/4 podokresy na plusie
    # (Brent byłby prawie kopią WTI, więc nie jest niezależnym sprawdzeniem).
    # Uwaga WTI: to CFD na kontrakt terminowy, zmiana serii może dać skok ceny — unikać długiego trzymania pozycji.
    "WTIUSD": dict(start="2011-01-03", spread=("pts", 0.04), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.0002, fin_s=0.0002,
                   group="energy", day="fx", controls=[], source="dukascopy", histdata="wtiusd", duka="lightcmdusd"),
    "EURGBP": dict(start="2010-01-04", spread=("bp", 1.5), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00005, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eurgbp", duka="eurgbp"),
    # 2026-12-17 rano. Pary krypto-krypto: wynik zależy od tego, która moneta wygrywa, a nie od kierunku całego rynku.
    # Kurs z Binance spot. W praktyce to dwie pozycje na kontraktach USDT (long jednej, short drugiej), dlatego prowizja jest
    # podwójna (2 x 0,02%), także przy TP, i podwójny poślizg. Finansowanie obu nóg częściowo się znosi: 0,01% na dobę.
    # Uwaga c10: silnik podstawia koszt MEXC dla jednej nogi, więc przy parze o kosztach rozstrzyga surowsze c5 (koszty x2).
    # group="fx", bo to kurs wymiany: przy "crypto" config.py ustawiłby jako kontrolę monety do USDT, czyli inny rodzaj rynku.
    "ETHBTC": dict(start="2017-09-01", spread=None, comm=0.0004, comm_tp=0.0004, slip=0.0001, fin_l=0.0001, fin_s=0.0001,
                   group="fx", day="utc", controls=["BNBBTC"], source="binance"),
    "BNBBTC": dict(start="2017-12-01", spread=None, comm=0.0004, comm_tp=0.0004, slip=0.0002, fin_l=0.0001, fin_s=0.0001,
                   group="fx", day="utc", controls=["ETHBTC"], source="binance"),
    # 2026-12-18 rano. Dwie najpłynniejsze pary walutowe, bo tu działają zlecenia wykonywane o znanej porze bez względu na cenę
    # (japońscy importerzy w dni gotobi, zabezpieczenia funduszy na koniec miesiąca). Spready jak u brokera detalicznego.
    # Finansowanie ostrożne: na plus nie liczymy żadnej strony; droższa jest ta, która przez większość lat płaciła różnicę stóp
    # (short USD/JPY, long EUR/USD). Uwaga: historia z HistData ma latem przesunięcie o +1 h (digest 2026-12-16).
    "USDJPY": dict(start="2010-01-04", spread=("bp", 1.0), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00005, fin_s=0.00015,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="usdjpy", duka="usdjpy"),
    "EURUSD": dict(start="2010-01-04", spread=("bp", 0.8), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.0001, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eurusd", duka="eurusd"),
    # 2026-12-19 rano. Dwie waluty surowcowe z różnych powodów: AUD/NZD łączy dwie bardzo podobne gospodarki (mniej wspólnego
    # ruchu z dolarem), a USD/CAD zależy od ropy. Spready ostrożne, jak u brokera detalicznego. Finansowanie na minus z obu stron;
    # droższy jest long AUD/NZD, bo przez większość lat stopy w Nowej Zelandii były wyższe. Historia z HistData ma latem
    # przesunięcie o +1 h (digest 2026-12-16), więc na razie tylko interwały i reguły bez pory dnia.
    "AUDNZD": dict(start="2010-01-04", spread=("bp", 2.0), comm=0.0, comm_tp=0.0, slip=0.00003, fin_l=0.0001, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="audnzd", duka="audnzd"),
    "USDCAD": dict(start="2010-01-04", spread=("bp", 1.2), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00007, fin_s=0.00007,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="usdcad", duka="usdcad"),
    # 2026-12-20 rano. Druga waluta kraju, który żyje z ropy, ale bez dolara: niezależne sprawdzenie pomysłu z USD/CAD.
    # Spread przyjęty ostrożnie (korona jest mniej płynna; stawek brokera nie udało się potwierdzić w sieci). Finansowanie na minus
    # z obu stron, takie samo dla long i short: na plus z różnicy stóp nie liczymy.
    "EURNOK": dict(start="2010-01-04", spread=("bp", 6.0), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.0001, fin_s=0.0001,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eurnok", duka="eurnok"),
    # 2026-12-20 wieczór. Indeksy spoza USA (backlog „Nowe kierunki” nr 3): niezależne sprawdzenie pomysłów, które na US500
    # dały słaby, ale dodatni wynik (kupowanie spadków, przełom miesiąca). Kody Dukascopy z listy instrumentów dukascopy-node
    # (gbridxgbp = FTSE 100, jpnidxjpy = Japan 225; świece minutowe od 2011-09). Spready ostrożne, jak u brokera detalicznego
    # (FTSE ok. 1 pkt przy ~7500, Nikkei ok. 10 pkt przy ~35000). Finansowanie jak na US500: long droższy.
    # UK100: sesja kasowa Londynu 8:00-16:30 to 9:00-17:30 w Berlinie, a obie strefy zmieniają czas tego samego dnia, więc
    # „de_cash” daje właściwą świecę dzienną. JPN225: sesja w Tokio mieści się w dobie „fx” (koniec 17:00 NY).
    "UK100": dict(start="2011-10-03", spread=("pts", 1.0), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00015, fin_s=0.00005,
                  group="index", day="de_cash", controls=["GER40"], source="dukascopy", histdata="ukxgbp", duka="gbridxgbp"),
    "JPN225": dict(start="2011-10-03", spread=("pts", 10.0), comm=0.0, comm_tp=0.0, slip=0.00003, fin_l=0.00015, fin_s=0.00005,
                   group="index", day="fx", controls=["US500"], source="dukascopy", histdata="jpxjpy", duka="jpnidxjpy"),
    # 2026-12-21 rano. Waluty rynków wschodzących: peso meksykańskie i rand południowoafrykański (rynek bez kandydatów). Przy
    # nagłej ucieczce od ryzyka fundusze zamykają pozycje „carry” (pożyczka w USD, lokata w MXN/ZAR) i dolar skacze ponad
    # wartość, potem kurs wraca. Spready ostrożne, jak u brokera detalicznego (MXN ok. 4 pb, ZAR ok. 7 pb). Finansowanie:
    # long USD drogi (różnica stóp ok. 5–8 pkt proc. rocznie), short USD liczony na minus, bez dodatniego punktu swap.
    # Historia z HistData od 2010-11 (latem przesunięcie o +1 h, więc tylko interwały 4h/1D bez pory dnia).
    "USDMXN": dict(start="2011-01-03", spread=("bp", 4.0), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.0003, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="usdmxn", duka="usdmxn"),
    "USDZAR": dict(start="2011-01-03", spread=("bp", 7.0), comm=0.0, comm_tp=0.0, slip=0.00008, fin_l=0.00025, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="usdzar", duka="usdzar"),
    # 2026-12-22 rano. Druga ropa i drugi indeks strefy euro, oba jako partnerzy do gry „jeden rynek względem bliźniaka”
    # (backlog „Nowe kierunki” nr 13 i nr 3). Brent: kod Dukascopy BRENT.CMD/USD (jak lightcmdusd dla WTI); Dukascopy robi
    # comiesięczną korektę przy zmianie serii, więc możliwe pojedyncze skoki ceny. Koszty jak na WTI. Rynki kontrolne puste,
    # bo WTI byłby prawie kopią. Euro Stoxx 50: kod EUS.IDX/EUR, spread ostrożny ok. 2 pkt przy ~4500-5000, finansowanie jak
    # na GER40; sesja Eurex jak DAX, więc „de_cash”. Uwaga: GER40 to indeks z dywidendami, Euro Stoxx 50 bez nich.
    "BCOUSD": dict(start="2011-01-03", spread=("pts", 0.04), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.0002, fin_s=0.0002,
                   group="energy", day="fx", controls=[], source="dukascopy", histdata="bcousd", duka="brentcmdusd"),
    "ETXEUR": dict(start="2011-10-03", spread=("pts", 2.0), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00015, fin_s=0.00005,
                   group="index", day="de_cash", controls=["GER40"], source="dukascopy", histdata="etxeur", duka="eusidxeur"),
    # 2026-12-23 rano. Waluty Europy Środkowej (rynek bez kandydatów): złoty i forint, jako para do gry „jeden rynek względem
    # bliźniaka” (moduł ce_reszta). Zagraniczni inwestorzy traktują je jako jeden koszyk, a banki centralne wygładzają
    # jednorazowe skoki. Spready ostrożne, jak u brokera detalicznego (ok. 8 pb; mniej płynne niż EUR/USD). Finansowanie:
    # long EUR (short PLN/HUF) drogi, bo stopy w Polsce i na Węgrzech przez większość lat były wyższe niż w strefie euro
    # (na Węgrzech w 2022–2023 nawet 13%); short EUR liczony na minus, bez dodatniego punktu swap.
    # Rynki kontrolne puste (c6 = 4/4 podokresy na plusie): drugi z pary to partner w regule, nie niezależne sprawdzenie.
    # Historia z HistData od 2010-11, tylko 4h/1D bez pory dnia.
    "EURPLN": dict(start="2011-01-03", spread=("bp", 8.0), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.00015, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eurpln", duka="eurpln"),
    "EURHUF": dict(start="2011-01-03", spread=("bp", 8.0), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.0002, fin_s=0.00005,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eurhuf", duka="eurhuf"),
    # 2026-12-23 wieczór. Korona szwedzka jako bliźniak korony norweskiej (EUR/NOK już jest): dwie małe waluty skandynawskie,
    # które fundusze makro handlują jednym koszykiem („Scandies”). Spread ostrożny jak u brokera detalicznego (ok. 4 pb przy
    # kursie ok. 10–11). Finansowanie na minus z obu stron, takie samo: stopy w Szwecji i strefie euro były zbliżone.
    "EURSEK": dict(start="2010-01-04", spread=("bp", 4.0), comm=0.0, comm_tp=0.0, slip=0.00005, fin_l=0.0001, fin_s=0.0001,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eursek", duka="eursek"),
    # 2026-12-24 rano. Dwie kolejne pary krypto-krypto z Binance spot: LTC/BTC i XRP/BTC. Cel: sprawdzić, czy najlepsze wyniki
    # działu (wybicie ze ściśnięcia, wybicie Donchiana, odbicie po panice na ETH/BTC i BNB/BTC) są cechą kursów „moneta do BTC”
    # w ogóle, czy tylko tych dwóch par. Koszty jak BNB/BTC: dwie nogi na kontraktach USDT, prowizja 2 x 0,02% także przy TP,
    # podwójny poślizg, finansowanie 0,01% na dobę. Start ostrożnie, kilka miesięcy po notowaniu (rzadki obrót na początku).
    # Kontrole wzajemne, tak jak ETH/BTC i BNB/BTC.
    "LTCBTC": dict(start="2017-12-01", spread=None, comm=0.0004, comm_tp=0.0004, slip=0.0002, fin_l=0.0001, fin_s=0.0001,
                   group="fx", day="utc", controls=["XRPBTC"], source="binance"),
    "XRPBTC": dict(start="2018-07-02", spread=None, comm=0.0004, comm_tp=0.0004, slip=0.0002, fin_l=0.0001, fin_s=0.0001,
                   group="fx", day="utc", controls=["LTCBTC"], source="binance"),
    # 2026-12-24 wieczór. Pierwszy rynek dolara australijskiego: AUD/USD (HistData audusd, Dukascopy audusd). Cel: sprawdzić,
    # czy waluta producenta złota nadgania duże ruchy złota (moduł waluta_zloto) i czy wybicie ze ściśnięcia działa poza krypto.
    # Spread ostrożny, jak u brokera detalicznego (ok. 0,9–1 pipsa). Finansowanie: short AUD droższy, bo przez większość lat
    # 2010–2019 stopy w Australii były wyższe niż w USA. Kontrola: EUR/USD (wspólny dolar, ale strefa euro nie żyje ze złota).
    "AUDUSD": dict(start="2010-01-04", spread=("bp", 1.3), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00005, fin_s=0.0001,
                   group="fx", day="fx", controls=["EURUSD"], source="dukascopy", histdata="audusd", duka="audusd"),
    # 2026-12-25 rano. Dwa indeksy Azji i Pacyfiku (rynki bez kandydatów): Hang Seng i ASX 200. Cel: niezależne sprawdzenie
    # powrotu po skrajnym dniu (IBS), który dał serię „obiecujących” na Euro Stoxx 50, na rynkach z inną sesją i innym
    # składem inwestorów. Kody Dukascopy z listy dukascopy-node: hkgidxhkd (HKG.IDX/HKD, świece minutowe od 2013-06) i
    # ausidxaud (AUS.IDX/AUD, od 2014-06); historia z HistData hkxhkd i auxaud od 2010-11. Spready ostrożne, jak u brokera
    # detalicznego (Hang Seng ok. 8 pkt przy ~20 000–28 000, ASX ok. 1,5 pkt przy ~5 000–8 000). Finansowanie jak na US500:
    # long droższy. Sesje kasowe (Hongkong 9:30–16:00, Sydney 10:00–16:00) mieszczą się w dobie „fx” (koniec 17:00 NY).
    # Kontrole wzajemne, jak przy parach krypto-krypto.
    "HK50": dict(start="2011-01-03", spread=("pts", 8.0), comm=0.0, comm_tp=0.0, slip=0.00003, fin_l=0.00015, fin_s=0.00005,
                 group="index", day="fx", controls=["AUS200"], source="dukascopy", histdata="hkxhkd", duka="hkgidxhkd"),
    "AUS200": dict(start="2011-01-03", spread=("pts", 1.5), comm=0.0, comm_tp=0.0, slip=0.00003, fin_l=0.00015, fin_s=0.00005,
                   group="index", day="fx", controls=["HK50"], source="dukascopy", histdata="auxaud", duka="ausidxaud"),
    # 2026-12-26 rano. (1) CAC 40 (HistData frxeur, Dukascopy fraidxeur = FRA.IDX/EUR, kod sprawdzony na liście dukascopy-node):
    # trzeci indeks strefy euro do sprawdzenia krótkiego powrotu na 1D, który na Euro Stoxx 50 i FTSE daje serię „obiecujących”
    # bez istotności (za mało transakcji na jednym rynku). Sesja Euronext 9:00–17:30 jak Xetra, więc „de_cash”. Spread ostrożny
    # ok. 1,5 pkt przy ~4 000–8 000, finansowanie jak na GER40 (long droższy). Kontrola: GER40.
    # (2) EUR/CHF od 2015-03 (po zniesieniu minimalnego kursu 15.01.2015 — wcześniejsze lata to sztuczny reżim z progiem 1,20
    # i krach w jeden dzień, więc ich nie bierzemy). Teza: SNB w latach 2015–2021 kupowała euro przy gwałtownym umocnieniu franka.
    # Spread ostrożny ok. 2 pb (kurs ok. 0,93–1,20). Finansowanie na minus z obu stron (stopy w Szwajcarii i strefie euro
    # były zbliżone, obie ujemne), short trochę droższy. Rynki kontrolne puste (c6 = 4/4 podokresy na plusie).
    "FRXEUR": dict(start="2011-10-03", spread=("pts", 1.5), comm=0.0, comm_tp=0.0, slip=0.00002, fin_l=0.00015, fin_s=0.00005,
                   group="index", day="de_cash", controls=["GER40"], source="dukascopy", histdata="frxeur", duka="fraidxeur"),
    "EURCHF": dict(start="2015-03-02", spread=("bp", 2.0), comm=0.0, comm_tp=0.0, slip=0.00003, fin_l=0.00005, fin_s=0.0001,
                   group="fx", day="fx", controls=[], source="dukascopy", histdata="eurchf", duka="eurchf"),
}
