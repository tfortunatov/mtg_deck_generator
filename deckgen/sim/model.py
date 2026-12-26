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
    takes: int = 1
    draws: int = 0

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"card {self.name!r}: unknown kind {self.kind!r}")
        if set(self.colors) - set("WUBRGC"):
            raise ValueError(f"card {self.name!r}: unknown colors {self.colors!r}")
        for field in ("looks", "takes", "draws"):
            if getattr(self, field) < 0:
                raise ValueError(f"card {self.name!r}: negative {field}")
        if self.finds is not None:
            object.__setattr__(self, "finds", frozenset(self.finds))
        # Derived values, computed once: the game loop asks for them all the time.
        object.__setattr__(self, "mv", mana_value(self.cost))
        object.__setattr__(self, "color_count", color_count(self.colors))

    def can_find(self, name):
        return self.finds is None or name in self.finds

    def covers(self, names):
        """Can this finder help with a step that names these cards?"""
        if self.finds is None or (self.kind == "selection" and self.draws):
            return True
        return not self.finds.isdisjoint(names)


@dataclass(frozen=True)
class Step:
    turn: int
    card: str | tuple           # names that can replace each other
    needs: tuple | None = None  # indices of earlier steps; None means all of them
    wait: bool = False          # the needed steps must be cast on an earlier turn
    unlimited: bool = False     # once cast, every cost can be paid

    def __post_init__(self):
        if not isinstance(self.card, str):
            object.__setattr__(self, "card", tuple(self.card))
        if self.needs is not None:
            object.__setattr__(self, "needs", tuple(self.needs))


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
