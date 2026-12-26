"""Hand-worked games: the order of the deck is fixed, so every answer is known."""
import pytest

from deckgen.sim import AGGRESSIVE, MODERATE, SimCard, Step, run_game
from sim_cards import (ANY, COMMUNE, DUAL, ELF, FOREST, GOND, GUARD, KEEP_ANY, PILGRIM, PLAINS, PLAN_34, PLAN_45,
                       PONDER, X, order, play)


def test_plan_on_curve():
    r = play([ANY, ANY, ANY, GUARD, GOND, X, X])
    assert r.on_time and r.completed_turn == 4 and r.failure is None and r.mulligans == 0
    assert r.log == ((1, "Any Land"), (2, "Any Land"), (3, "Any Land"), (3, "Guard"), (4, "Gond"))


def test_mana_creature_speeds_up_the_plan():
    r = play([ANY, ANY, ANY, GUARD, GOND, ELF, X])
    assert r.completed_turn == 3 and r.log[1] == (1, "Elf")


def test_mana_creature_does_not_make_mana_the_turn_it_is_cast():
    # Turn 1 Elf, turn 2 has 3 mana. Without waiting it would have been possible on turn 1.
    r = play([ANY, ANY, ANY, GUARD, GOND, ELF, X])
    assert (2, "Guard") in r.log


def test_steps_keep_their_order():
    # Gond is castable on turn 3, but Guard is not here yet.
    r = play([ANY, ANY, ANY, GOND, X, X, X], [X, X, GUARD], horizon=5)
    assert not r.on_time and r.failure == "missing:Guard"
    assert [n for _, n in r.log if n in ("Guard", "Gond")] == ["Guard", "Gond"] and r.completed_turn == 5


def test_draw_on_the_first_turn_depends_on_who_starts():
    hand, draws = [ANY, ANY, GUARD, GOND, X, X, X], [X, X, ANY]
    assert play(hand, draws).failure == "mana"
    assert play(hand, draws, on_the_play=False).on_time


@pytest.mark.parametrize("hand,draws,reason", [
    ([ANY, ANY, ANY, GOND, X, X, X], (), "missing:Guard"),
    ([ANY, ANY, GUARD, GOND, X, X, X], (), "mana"),
    ([FOREST, FOREST, FOREST, GUARD, GOND, X, X], (), "color"),
    ([ANY, ANY, ANY, GUARD, X, X, X], (), "missing:Gond"),
])
def test_failure_reason(hand, draws, reason):
    r = play(hand, draws)
    assert not r.on_time and r.completed_turn is None and r.failure == reason


def test_tempo_failure():
    # Turn 4 goes to the tutor, so Gond comes a turn late.
    r = play([ANY, ANY, ANY, ANY, GUARD, PILGRIM, X], horizon=6)
    assert r.failure == "tempo" and not r.on_time and r.completed_turn == 5


def test_tapped_land_is_played_when_it_costs_nothing():
    r = play([DUAL, FOREST, PLAINS, GUARD, GOND, X, X])
    assert r.log[0] == (1, "Tapped Dual") and r.on_time


def test_untapped_land_is_played_when_it_lets_us_cast():
    r = play([DUAL, FOREST, ELF, PLAINS, GUARD, GOND, X])
    assert r.log[:2] == ((1, "Forest"), (1, "Elf"))


def test_land_choice_covers_missing_colors():
    r = play([FOREST, FOREST, FOREST, PLAINS, GUARD, GOND, X])
    assert r.on_time and "Plains" in [n for t, n in r.log if t <= 3]


def test_colorless_land_comes_after_a_colored_one():
    ash = SimCard("Ash", "land", colors="C")
    r = play([ANY, ash, FOREST, GUARD, GOND, X, X])
    assert r.log[:3] == ((1, "Any Land"), (2, "Forest"), (3, "Ash"))


def test_tutor_finds_the_missing_piece():
    r = play([ANY, ANY, ANY, ANY, ANY, GUARD, PILGRIM], plan=PLAN_45)
    assert r.on_time and (3, "Pilgrim") in r.log and (4, "Guard") in r.log and (5, "Gond") in r.log


def test_tutor_is_not_cast_when_nothing_is_missing():
    r = play([ANY, ANY, ANY, ANY, GUARD, GOND, PILGRIM], plan=PLAN_45)
    assert "Pilgrim" not in [n for _, n in r.log] and r.completed_turn == 4


def test_deck_is_reshuffled_after_a_tutor():
    seen = []
    play([ANY, ANY, ANY, ANY, ANY, GUARD, PILGRIM], plan=PLAN_45, reshuffle=lambda lib: seen.append(len(lib)))
    assert seen == [60 - 7 - 2 - 1]


def test_selection_takes_the_first_missing_step():
    r = play([ANY, ANY, ANY, ANY, COMMUNE, X, X], [X, GOND, X, GUARD, X, X, X])
    # Turn 2 sees Gond, X, Guard, X, X after drawing X and takes Guard. Gond goes to the bottom.
    assert (2, "Commune") in r.log and (3, "Guard") in r.log and r.failure == "missing:Gond"


def test_selection_sees_only_its_depth():
    r = play([ANY, ANY, ANY, ANY, COMMUNE, X, X], [X] * 7 + [GUARD])
    assert r.failure == "missing:Guard"


def test_selection_that_takes_anything_can_take_a_land():
    r = play([ANY, PONDER, GUARD, X, X, X, X], [X, ANY, X])
    assert [n for t, n in r.log if t <= 2] == ["Any Land", "Ponder", "Any Land"]


def test_cheapest_finder_goes_first():
    r = play([ANY, ANY, ANY, ANY, GUARD, PILGRIM, COMMUNE], [X] * 9, plan=PLAN_45)
    names = [n for _, n in r.log]
    assert names.index("Commune") < names.index("Pilgrim")


def hands(*seven, tail=(ANY, ANY, ANY, ANY, GUARD, GOND, X)):
    return [order(h) for h in seven] + [order(tail)] * 3


@pytest.mark.parametrize("hand,mulligans", [
    ([ANY, GUARD, GOND, X, X, X, X], 1),                    # one land
    ([ANY, ELF, ELF, GUARD, GOND, X, X], 0),                # one land and two mana creatures
    ([ANY, ANY, ANY, ANY, ANY, ANY, GUARD], 1),             # six lands
    ([ANY, ANY, ANY, X, X, X, X], 1),                       # no piece of the plan
    ([ANY, ANY, ANY, COMMUNE, X, X, X], 0),                 # selection has time to work
    ([ANY, ANY, ANY, PILGRIM, X, X, X], 1),                 # the tutor does not: turns 3 and 4 are taken
])
def test_mulligan_decision(hand, mulligans):
    assert run_game(hands(hand), PLAN_34, MODERATE).mulligans == mulligans


def test_slow_plan_leaves_time_for_the_tutor():
    assert run_game(hands([ANY, ANY, ANY, PILGRIM, X, X, X]), PLAN_45, MODERATE).mulligans == 0


def test_rules_differ_on_the_second_hand():
    no_piece = [ANY, ANY, ANY, X, X, X, X]
    assert run_game(hands(no_piece, no_piece), PLAN_34, MODERATE).mulligans == 1
    assert run_game(hands(no_piece, no_piece), PLAN_34, AGGRESSIVE).mulligans == 2


def test_no_more_than_max_mulligans():
    bad = [X] * 7
    assert run_game([order(bad)] * 5, PLAN_34, MODERATE).mulligans == 2


def test_mulligan_puts_the_least_useful_cards_on_the_bottom():
    second = [ANY, ANY, ANY, ANY, GUARD, GOND, X]
    r = run_game([order([X] * 7), order([X] * 7), order(second)], PLAN_34, MODERATE)
    assert r.mulligans == 2 and r.on_time  # Blank and the fourth land went to the bottom


def test_bad_input_is_an_error():
    with pytest.raises(ValueError):
        run_game([[X] * 60], PLAN_34, KEEP_ANY)         # no plan cards in the deck
    with pytest.raises(ValueError):
        run_game([order([X] * 7)], (), KEEP_ANY)
    with pytest.raises(ValueError):
        run_game([order([X] * 7)], (Step(4, "Guard"), Step(3, "Gond")), KEEP_ANY)
    with pytest.raises(ValueError):
        SimCard("Odd", "planeswalker")
