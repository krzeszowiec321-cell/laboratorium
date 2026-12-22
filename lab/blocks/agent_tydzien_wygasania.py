"""Tydzień wygasania opcji na indeksach USA (agent poranny, 2026-12-22, backlog pkt 11).

Opcje na indeksy USA wygasają w trzeci piątek miesiąca. Stivers i Sun opisali, że akcje dużych spółek rosną zwykle
w tygodniu wygasania (od poniedziałku do trzeciego piątku). Sygnał pada na zamknięciu drugiego piątku miesiąca
(dzień 8–14), więc wejście jest na otwarciu poniedziałku tygodnia wygasania, a wyjście ustala `hold` (5 świec).

- tryb 0: drugi piątek miesiąca (hipoteza),
- tryb 1: każdy inny piątek (próba kontrolna — ten sam tydzień trzymania w zwykłe tygodnie).

Data świecy dziennej pochodzi z kalendarza rynku (`date`), więc sygnał jest znany z góry i nie zagląda w przyszłość.
Gdy drugi piątek jest dniem wolnym (np. Wielki Piątek), w tym miesiącu sygnału nie ma — świadome uproszczenie."""
import numpy as np
from . import block


def _friday_flags(df):
    dow = df.dow.values
    dom = df.dom.values if "dom" in df else np.zeros(len(df), int)
    fri = dow == 4
    second = fri & (dom >= 8) & (dom <= 14)
    return fri, second


@block("tydzien_wygasania", "entry", {"tryb": [0, 1]},
       "Tydzień wygasania opcji: wejście po zamknięciu drugiego piątku miesiąca, czyli na cały tydzień, w którym "
       "w trzeci piątek wygasają opcje na indeksy (tryb 1: zwykłe piątki jako kontrola).",
       tfs=("D",), groups=("index",), tags=("kalendarz",), auto=False)
def tydzien_wygasania(df, tryb=0):
    fri, second = _friday_flags(df)
    ev = second if int(tryb) == 0 else (fri & ~second)
    return ev, ev.copy()
