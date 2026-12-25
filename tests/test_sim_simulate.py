import pytest

from deckgen.sim import MODERATE, SimCard, simulate
from sim_cards import ANY, COMMUNE, ELF, GOND, GUARD, KEEP_ANY, PILGRIM, PLAN_34, PLAN_45, X

GAMES = 20000


def deck(guard=4, gond=4, tutors=0, selection=0, elves=0, lands=17):
    cards = [ANY] * lands + [GUARD] * guard + [GOND] * gond + [PILGRIM] * tutors + [COMMUNE] * selection + [ELF] * elves
    return cards + [X] * (60 - len(cards))


def exact_no_mulligan(lands, a, b, size=60):
    """Exact chance on the play: a land drop on turns 1-3, A by turn 3, B by turn 4."""
    states = {(0, 0, 0): 1.0}
    for drawn in range(10):
        new = {}
        for (l, x, y), p in states.items():
            left = size - drawn
            for key, n in (((l + 1, x, y), lands - l), ((l, x + 1, y), a - x), ((l, x, y + 1), b - y),
                           ((l, x, y), size - lands - a - b - (drawn - l - x - y))):
                if n > 0:
                    new[key] = new.get(key, 0) + p * n / left
        seen = drawn + 1
        need = {7: 1, 8: 2, 9: 3}.get(seen, 0)
        states = {k: p for k, p in new.items() if k[0] >= need and (seen < 9 or k[1]) and (seen < 10 or k[2])}
    return sum(states.values())


@pytest.mark.parametrize("a,b", [(4, 4), (8, 4), (8, 8)])
def test_matches_the_exact_formula(a, b):
    r = simulate(deck(a, b), PLAN_34, KEEP_ANY, games=GAMES, seed=1, first="play")
    assert abs(r["on_time"] - exact_no_mulligan(17, a, b)) < 4 * r["stderr"]


@pytest.mark.parametrize("cards,plan,expected", [
    (dict(), PLAN_34, 0.157), (dict(guard=8, gond=8), PLAN_34, 0.364),
    (dict(tutors=4), PLAN_34, 0.156), (dict(tutors=4), PLAN_45, 0.294),
])
def test_known_values_with_mulligans(cards, plan, expected):
    r = simulate(deck(**cards), plan, MODERATE, games=GAMES, seed=1, first="play")
    assert abs(r["on_time"] - expected) < 0.015


def test_report_is_consistent():
    r = simulate(deck(selection=4, elves=8), PLAN_34, MODERATE, games=4000, seed=3, horizon=8)
    assert r["games"] == 4000 and list(r["by_turn"]) == list(range(1, 9))
    values = list(r["by_turn"].values())
    assert values == sorted(values) and r["by_turn"][4] >= r["on_time"]
    assert abs(sum(r["mulligans"].values()) - 1) < 1e-9 and set(r["mulligans"]) == {0, 1, 2}
    assert abs(sum(r["failures"].values()) + r["on_time"] - 1) < 1e-9
    shares = list(r["failures"].values())
    assert shares == sorted(shares, reverse=True)


def test_same_seed_same_result():
    args = dict(games=2000, first="both")
    a, b, c = (simulate(deck(tutors=4, elves=4), PLAN_45, MODERATE, seed=s, **args) for s in (5, 5, 6))
    assert a == b and a != c


def test_deck_order_does_not_matter():
    d = deck(tutors=4, elves=4)
    assert simulate(d, PLAN_45, MODERATE, games=1000, seed=5) == simulate(d[::-1], PLAN_45, MODERATE, games=1000, seed=5)


def test_drawing_first_helps():
    play, draw, both = (simulate(deck(8, 8), PLAN_34, MODERATE, games=GAMES, seed=2, first=f)["on_time"]
                        for f in ("play", "draw", "both"))
    assert play < both < draw


def test_color_problems_are_seen():
    forest = SimCard("Forest", "land", colors="G")
    d = [forest] * 15 + [ANY] * 2 + [GUARD] * 8 + [GOND] * 8 + [X] * 27
    r = simulate(d, PLAN_34, MODERATE, games=4000, seed=1)
    assert r["on_time"] < 0.2 and "color" in r["failures"]
