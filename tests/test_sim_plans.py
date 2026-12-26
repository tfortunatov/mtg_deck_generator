"""Plans of real combo decks: replacements, free order, waiting, unlimited mana. Do not edit."""
import pytest

from deckgen.sim import AGGRESSIVE, MODERATE, MulliganRule, SimCard, Step, run_game, simulate
from sim_cards import ANY, FOREST, KEEP_ANY, X

AXE = SimCard("Axe", "core", cost="{2}{G}")
FREED = SimCard("Freed", "core", cost="{2}{W}")
ALCHEMIST = SimCard("Alchemist", "core", cost="{3}{W}")
WALL = SimCard("Wall", "mana_creature", cost="{1}{G}", colors="G")
INVOKER = SimCard("Invoker", "core", cost="{8}{W}{W}")
SEEK = SimCard("Seek", "tutor", cost="{4}{W}", finds=frozenset({"Invoker"}))
WHISPER = SimCard("Whisper", "selection", cost="{1}{G}", draws=2)
STAMPEDE = SimCard("Stampede", "selection", cost="{1}{G}", finds=frozenset({"Axe", "Freed", "Alchemist"}), looks=5, takes=2)

WALLS = (Step(3, "Axe"), Step(4, ("Freed", "Alchemist"), wait=True, unlimited=True), Step(4, "Invoker"))


def order(hand, draws, plan):
    names = {n for s in plan for n in ((s.card,) if isinstance(s.card, str) else s.card)}
    tail = [c for c in (AXE, FREED, ALCHEMIST, WALL, INVOKER) if c.name in names]
    cards = [*hand, *draws]
    return cards + [X] * (60 - len(cards) - len(tail)) + tail


def play(hand, draws=(), plan=WALLS, rule=KEEP_ANY, **kw):
    assert len(hand) == 7
    return run_game([order(hand, draws, plan)] * 4, plan, rule, **kw)


def names(result):
    return [n for _, n in result.log if n != "Any Land"]


# ---------------------------------------------------------------- replacements

def test_either_card_completes_the_step():
    for second in (FREED, ALCHEMIST):
        assert play([ANY, ANY, ANY, ANY, AXE, second, INVOKER]).on_time


def test_cheapest_replacement_is_cast():
    assert names(play([ANY, ANY, ANY, ANY, AXE, ALCHEMIST, FREED], [INVOKER])) == ["Axe", "Freed", "Invoker"]


def test_missing_reason_lists_all_replacements():
    assert play([ANY, ANY, ANY, ANY, AXE, INVOKER, X]).failure == "missing:Freed|Alchemist"


def test_replacement_absent_from_the_deck_is_ignored():
    plan = (Step(3, ("Axe", "Not In This Deck")),)
    assert play([ANY, ANY, ANY, AXE, X, X, X], plan=plan).on_time


def test_two_steps_with_the_same_replacements_need_two_cards():
    pair = ("Freed", "Alchemist")
    plan = (Step(3, pair), Step(4, pair))
    assert play([ANY, ANY, ANY, ANY, FREED, ALCHEMIST, X], plan=plan).on_time
    assert play([ANY, ANY, ANY, ANY, FREED, X, X], plan=plan).failure == "missing:Freed|Alchemist"


# ------------------------------------------------------------------ free order

def test_steps_without_needs_are_cast_in_any_order():
    plan = (Step(4, "Axe"), Step(4, "Freed", needs=()))
    r = play([ANY, ANY, ANY, ANY, FREED, X, X], [X, X, AXE], plan=plan)
    assert r.on_time and names(r) == ["Freed", "Axe"]         # not blocked by the missing Axe
    r = play([ANY, ANY, ANY, ANY, FREED, X, X], [X, AXE, X], plan=plan)
    assert r.on_time and names(r) == ["Axe", "Freed"]         # plan order when both are ready


def test_step_waits_only_for_the_steps_it_needs():
    plan = (Step(3, "Axe"), Step(4, "Freed", needs=()), Step(5, "Invoker", needs=(0,)))
    r = play([ANY, ANY, ANY, ANY, FREED, INVOKER, X], [X] * 6, plan=plan, horizon=6)
    assert "Freed" in names(r) and "Invoker" not in names(r) and r.failure == "missing:Axe"


# ---------------------------------------------------------- waiting, free mana

def test_wait_means_an_earlier_turn():
    # Six mana on turn 4: without waiting both would be cast at once.
    hand, draws = [ANY, ANY, ANY, WALL, WALL, FREED, X], [ANY, X, AXE]
    now = (Step(4, "Axe"), Step(4, "Freed"))
    later = (Step(4, "Axe"), Step(4, "Freed", wait=True))
    assert play(hand, draws, plan=now).completed_turn == 4
    r = play(hand, draws, plan=later, horizon=6)
    assert r.completed_turn == 5 and r.failure == "wait"


def test_unlimited_mana_pays_for_everything():
    r = play([ANY, ANY, ANY, ANY, AXE, FREED, INVOKER])
    assert r.on_time and r.log[-2:] == ((4, "Freed"), (4, "Invoker"))


def test_unlimited_mana_pays_for_the_search_too():
    r = play([ANY, ANY, ANY, ANY, AXE, FREED, SEEK])
    assert r.on_time and names(r) == ["Axe", "Freed", "Seek", "Invoker"]


def test_combo_without_a_finisher_is_not_finished():
    r = play([ANY, ANY, ANY, ANY, AXE, FREED, X])
    assert not r.on_time and r.failure == "missing:Invoker"


# --------------------------------------------------------- drawing, taking more

def test_draw_spell_draws():
    r = play([ANY, ANY, ANY, ANY, WHISPER, X, X], [X, AXE, FREED, INVOKER])
    assert names(r) == ["Whisper", "Axe", "Freed", "Invoker"] and r.on_time


def test_draw_spell_waits_until_something_is_missing():
    r = play([ANY, ANY, ANY, AXE, FREED, INVOKER, WHISPER], [ANY, X, X])
    assert "Whisper" not in names(r)


def test_selection_can_take_two_cards():
    r = play([ANY, ANY, ANY, ANY, STAMPEDE, INVOKER, X], [X, X, FREED, X, AXE, X, X, X])
    assert names(r) == ["Stampede", "Axe", "Freed", "Invoker"] and r.on_time


def test_selection_takes_one_card_by_default():
    one = SimCard("One", "selection", cost="{1}{G}", finds=frozenset({"Axe", "Freed"}), looks=5)
    r = play([ANY, ANY, ANY, ANY, one, INVOKER, X], [X, X, FREED, X, AXE, X, X, X])
    assert r.failure == "missing:Freed|Alchemist"


# ------------------------------------------------------------------- mulligans

@pytest.mark.parametrize("hand,mulligans", [
    ([ANY, ANY, ANY, WALL, X, X, X], 1),        # a mana creature named by the plan is not a piece
    ([ANY, ANY, ANY, ALCHEMIST, X, X, X], 0),   # a replacement is
])
def test_piece_is_a_core_card(hand, mulligans):
    plan = (Step(2, "Wall"), Step(4, ("Freed", "Alchemist"), needs=()))
    good = [ANY, ANY, ANY, FREED, WALL, X, X]
    assert run_game([order(hand, (), plan), order(good, (), plan)], plan, MODERATE).mulligans == mulligans


def test_finder_is_in_time_when_the_rest_is_free():
    # Invoker needs the unlimited step, so it costs nothing in the schedule. A 1-mana finder fits on turn 1.
    cheap = SimCard("Cheap", "tutor", cost="{W}", finds=frozenset({"Invoker"}))
    dear = SimCard("Dear", "tutor", cost="{2}{W}", finds=frozenset({"Invoker"}))
    good = [ANY, ANY, ANY, AXE, X, X, X]
    for finder, mulligans in ((cheap, 0), (dear, 1)):
        hand = [ANY, ANY, ANY, finder, X, X, X]
        assert run_game([order(hand, (), WALLS), order(good, (), WALLS)], WALLS, MODERATE).mulligans == mulligans


def test_extra_replacements_go_to_the_bottom_first():
    rule = MulliganRule(max_mulligans=1)
    plan = (Step(3, "Axe"), Step(4, ("Freed", "Alchemist")))
    first, second = [X] * 7, [ANY, ANY, ANY, AXE, FREED, ALCHEMIST, WALL]
    r = run_game([order(first, (), plan), order(second, (), plan)], plan, rule)
    assert r.mulligans == 1 and r.on_time and "Alchemist" not in names(r) and "Wall" in names(r)


# --------------------------------------------------------------------- errors

@pytest.mark.parametrize("plan", [
    (Step(3, "Axe", needs=(0,)),),
    (Step(3, "Axe"), Step(4, "Freed", needs=(1,))),
    (Step(3, "Axe"), Step(4, "Freed", needs=(-1,))),
    (Step(3, ()),),
    (Step(3, ("Freed", "Alchemist")), Step(4, ("Freed", "Axe"))),   # partly shared cards
    (Step(3, "Nobody"),),
])
def test_bad_plans_are_errors(plan):
    with pytest.raises(ValueError):
        run_game([[ANY] * 30 + [AXE, FREED, ALCHEMIST] * 10], plan)


# ------------------------------------------------------------------ statistics

def test_replacements_work_like_extra_copies():
    same_cost = SimCard("Freed Two", "core", cost="{2}{W}")
    rest = [ANY] * 17 + [AXE] * 4
    one = rest + [FREED] * 8 + [X] * 31
    two = rest + [FREED] * 4 + [same_cost] * 4 + [X] * 31
    a = simulate(one, (Step(3, "Axe"), Step(4, "Freed")), games=20000, seed=1)["on_time"]
    b = simulate(two, (Step(3, "Axe"), Step(4, ("Freed", "Freed Two"))), games=20000, seed=2)["on_time"]
    assert abs(a - b) < 0.02


def test_walls_like_deck():
    deck = ([FOREST] * 5 + [ANY] * 10 + [WALL] * 8 + [AXE] * 4 + [FREED] * 2 + [ALCHEMIST] * 2 + [INVOKER] * 2
            + [STAMPEDE] * 8 + [WHISPER] * 4 + [X] * 15)
    r = simulate(deck, WALLS, AGGRESSIVE, games=20000, seed=1, horizon=8)
    assert abs(r["on_time"] - EXPECTED[0]) < 0.015 and abs(r["by_turn"][6] - EXPECTED[1]) < 0.02


EXPECTED = (0.051, 0.209)  # a reference run of 200,000 games
