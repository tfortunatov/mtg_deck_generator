"""Many games with shuffled decks."""
import math
import random

from .game import Plan, play_game
from .model import MODERATE

FIRST = ("play", "draw", "both")


def _card_key(card):
    finds = (0, ()) if card.finds is None else (1, tuple(sorted(card.finds)))
    return card.name, card.kind, card.cost, card.colors, card.tapped, finds, card.looks, card.takes, card.draws


def simulate(deck, plan, rule=MODERATE, games=20000, seed=1, first="both", horizon=None):
    if games < 1:
        raise ValueError("games must be at least 1")
    if first not in FIRST:
        raise ValueError(f"first must be one of {FIRST}, not {first!r}")
    base = sorted(deck, key=_card_key)  # the order of the input must not matter
    prepared = Plan(base, plan, horizon)
    rng = random.Random(seed)

    def next_order():
        order = base.copy()
        rng.shuffle(order)
        return order

    on_time = 0
    completed = [0] * (prepared.horizon + 1)
    mulligans = [0] * (rule.max_mulligans + 1)
    failures = {}
    for game in range(games):
        on_the_play = first == "play" or (first == "both" and game % 2 == 0)
        result = play_game(prepared, next_order, rule, on_the_play, rng.shuffle)
        on_time += result.on_time
        mulligans[result.mulligans] += 1
        if result.completed_turn is not None:
            completed[result.completed_turn] += 1
        if result.failure is not None:
            failures[result.failure] = failures.get(result.failure, 0) + 1

    share = on_time / games
    by_turn, total = {}, 0
    for turn in range(1, prepared.horizon + 1):
        total += completed[turn]
        by_turn[turn] = total / games
    return {
        "games": games,
        "on_time": share,
        "stderr": math.sqrt(share * (1 - share) / games),
        "by_turn": by_turn,
        "mulligans": {k: n / games for k, n in enumerate(mulligans)},
        "failures": {reason: n / games for reason, n in sorted(failures.items(), key=lambda f: (-f[1], f[0]))},
    }
