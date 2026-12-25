"""Cards and helpers shared by the simulator tests. Do not edit."""
from deckgen.sim import MulliganRule, SimCard, Step, run_game

KEEP_ANY = MulliganRule(max_mulligans=0)

FOREST = SimCard("Forest", "land", colors="G")
PLAINS = SimCard("Plains", "land", colors="W")
DUAL = SimCard("Tapped Dual", "land", colors="GW", tapped=True)
ANY = SimCard("Any Land", "land", colors="GW")
ELF = SimCard("Elf", "mana_creature", cost="{G}", colors="G")
GUARD = SimCard("Guard", "core", cost="{2}{W}")
GOND = SimCard("Gond", "core", cost="{2}{G}")
PILGRIM = SimCard("Pilgrim", "tutor", cost="{2}{W}", finds=frozenset({"Gond"}))
COMMUNE = SimCard("Commune", "selection", cost="{1}{G}", finds=frozenset({"Guard", "Gond"}), looks=5)
PONDER = SimCard("Ponder", "selection", cost="{G}", finds=None, looks=3)
X = SimCard("Blank", "blank")

PLAN_34 = (Step(3, "Guard"), Step(4, "Gond"))
PLAN_45 = (Step(4, "Guard"), Step(5, "Gond"))


def order(hand, draws=()):
    """A 60-card deck order: opening hand, then draws, then blanks, with one copy of each plan card at the end."""
    cards = [*hand, *draws]
    return cards + [X] * (58 - len(cards)) + [GUARD, GOND]


def play(hand, draws=(), plan=PLAN_34, rule=KEEP_ANY, on_the_play=True, **kw):
    assert len(hand) == 7
    return run_game([order(hand, draws)], plan, rule, on_the_play=on_the_play, **kw)
