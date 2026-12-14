"""Rejestr klocków strategii.

Klocek = funkcja fn(df, **params) na barach strategii (df z engine.bars). ZASADA: wartość dla baru k może korzystać
tylko z danych do zamknięcia baru k (test look-ahead w tests/test_lookahead.py sprawdza to automatycznie).

Rodzaje:
- entry  -> (long, short): tablice bool; True = wejście na otwarciu następnego baru 5m po zamknięciu baru k.
            mode="event": zdarzenie (np. wybicie). mode="state": stan (np. trend w górę) — wejście przy włączeniu stanu,
            wyjście, gdy stan się wyłączy.
            Zamiast (long, short) może zwrócić dict(pend_long=poziomy, pend_short=poziomy, pend_kind="stop"|"limit",
            pend_valid=liczba barów) — zlecenia oczekujące (NaN = brak).
- filter -> (allow_long, allow_short): tablice bool — stan rynku, w którym wolno wejść.
- exit   -> (exit_long, exit_short): tablice bool — wyjście na otwarciu następnego baru 5m.

Każdy klocek ma domyślną siatkę parametrów `space` (uporządkowane listy — kolejność ma znaczenie dla testu plateau)
i opis po polsku. Dodając klocek, dopisz go w odpowiednim pliku i uruchom: python -m pytest tests/test_lookahead.py
"""
from dataclasses import dataclass, field

ALL_GROUPS = ("crypto", "metal", "index")


@dataclass
class Block:
    name: str
    kind: str                     # entry | filter | exit
    fn: object
    space: dict                   # parametr -> lista wartości (od najmniejszej do największej)
    desc: str                     # jedno zdanie po polsku
    mode: str = "event"           # tylko entry: event | state
    tfs: tuple = (60, 240, "D")   # interwały, na których klocek ma sens
    groups: tuple = ALL_GROUPS    # grupy rynków
    sides: tuple = ("long", "short")
    needs: tuple = ()             # dodatkowe dane (np. "funding")
    tags: tuple = ()              # np. "trend", "rewersja", "kalendarz", "zmiennosc"
    auto: bool = True             # czy generator może go losować


REG = {}
BROKEN = {}


def block(name, kind, space, desc, **kw):
    def deco(fn):
        if name in REG:
            raise ValueError(f"klocek {name} już istnieje")
        REG[name] = Block(name=name, kind=kind, fn=fn, space=space, desc=desc, **kw)
        return fn
    return deco


def get(name):
    load_all()
    if name not in REG:
        raise KeyError(f"nieznany klocek: {name}")
    return REG[name]


_LOADED = False


def load_all():
    global _LOADED
    if _LOADED:
        return REG
    import importlib, pkgutil
    from . import entries, filters, exits  # noqa: F401
    # każdy inny plik w lab/blocks/ (np. extra.py, agent_*.py) jest wczytywany automatycznie
    for m in sorted(pkgutil.iter_modules(__path__), key=lambda x: x.name):
        if m.name not in ("entries", "filters", "exits"):
            try:
                importlib.import_module(f"{__name__}.{m.name}")
            except Exception as e:  # zepsuty plik nie może zatrzymać laboratorium
                BROKEN[m.name] = f"{type(e).__name__}: {e}"
                import sys
                print(f"UWAGA: pomijam lab/blocks/{m.name}.py ({BROKEN[m.name]})", file=sys.stderr)
    _LOADED = True
    return REG


def by_kind(kind):
    load_all()
    return {k: b for k, b in REG.items() if b.kind == kind}
