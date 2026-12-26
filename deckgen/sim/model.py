"""Simplified cards, plan steps and mulligan rules."""
from dataclasses import dataclass

from .mana import color_count, mana_value

KINDS = ("land", "mana_creature", "core", "tutor", "selection", "blank")
FINDERS = ("tutor", "selection")


@dataclass(frozen=True)
class SimCard:
    name: str
    kind: str
    cost: str = ""
    colors: str = ""
    tapped: bool = False
    finds: frozenset | None = frozenset()
    looks: int = 0

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"card {self.name!r}: unknown kind {self.kind!r}")
        if set(self.colors) - set("WUBRGC"):
            raise ValueError(f"card {self.name!r}: unknown colors {self.colors!r}")
        if self.looks < 0:
            raise ValueError(f"card {self.name!r}: negative looks")
        if self.finds is not None:
            object.__setattr__(self, "finds", frozenset(self.finds))
        # Derived values, computed once: the game loop asks for them all the time.
        object.__setattr__(self, "mv", mana_value(self.cost))
        object.__setattr__(self, "color_count", color_count(self.colors))

    def can_find(self, name):
        return self.finds is None or name in self.finds


@dataclass(frozen=True)
class Step:
    turn: int
    card: str


@dataclass(frozen=True)
class MulliganRule:
    min_lands: int = 2
    max_lands: int = 5
    max_mulligans: int = 2
    need_piece_until: int = 0

    def __post_init__(self):
        if not 0 <= self.max_mulligans <= 7:
            raise ValueError("max_mulligans must be between 0 and 7")


MODERATE = MulliganRule()
AGGRESSIVE = MulliganRule(need_piece_until=1)
