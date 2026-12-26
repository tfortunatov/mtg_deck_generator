"""Which hands to keep and which cards to put on the bottom."""
from .model import FINDERS


def in_time(finder, steps, cards):
    """Can the finder find some step and the whole plan still be on time on a perfect curve?"""
    return any(
        finder.can_find(step.card) and any(
            _fits(finder.mv, turn, found, steps, cards) for turn in range(max(1, finder.mv), step.turn + 1))
        for found, step in enumerate(steps))


def _fits(finder_cost, finder_turn, found, steps, cards):
    """Turn t gives t mana. Every step is placed as early as possible, which is optimal."""
    turn, spent = 1, 0
    for i, step in enumerate(steps):
        if i == found and turn < finder_turn:
            turn, spent = finder_turn, 0
        cost = cards[step.card].mv
        while turn <= step.turn and spent + cost > turn - (finder_cost if turn == finder_turn else 0):
            turn, spent = turn + 1, 0
        if turn > step.turn:
            return False
        spent += cost
    return True


def keep(hand, taken, rule, game):
    """`taken` is the number of mulligans so far; `game` is the prepared plan."""
    if taken == rule.max_mulligans:
        return True
    lands = sum(c.kind == "land" for c in hand)
    creatures = sum(c.kind == "mana_creature" for c in hand)
    if not (rule.min_lands <= lands <= rule.max_lands or (lands == 1 and creatures >= 2)):
        return False
    if taken > rule.need_piece_until:
        return True
    return any(c.name in game.need or (c.kind in FINDERS and game.in_time(c)) for c in hand)


def _by_cost(card):
    return -card.mv, card.name


def _land_order(card):
    return card.color_count, not card.tapped, card.name


def bottom_card(hand, game):
    """Index of the card that goes to the bottom next."""
    kinds = {}
    for i, card in enumerate(hand):
        kinds.setdefault(card.kind, []).append(i)

    def best(indices, key=_by_cost):
        return min(indices, key=lambda i: key(hand[i]))

    blanks, cores = kinds.get("blank", []), kinds.get("core", [])
    tutors, lands = kinds.get("tutor", []), kinds.get("land", [])
    creatures, selections = kinds.get("mana_creature", []), kinds.get("selection", [])
    if blanks:
        return best(blanks)
    copies = {}
    for i in cores:
        copies[hand[i].name] = copies.get(hand[i].name, 0) + 1
    surplus = [i for i in cores if copies[hand[i].name] > len(game.need.get(hand[i].name, ()))]
    if surplus:
        return best(surplus)
    if len(tutors) >= 2:
        return best(tutors)
    if len(lands) > 3:
        return best(lands, _land_order)
    if len(creatures) >= 2:
        return best(creatures)
    if len(selections) >= 2:
        return best(selections)
    for group in (creatures, tutors, selections):
        if group:
            return best(group)
    if len(lands) > 2:
        return best(lands, _land_order)
    if cores:
        # The n copies of a name serve its first n steps; drop the one whose step is latest.
        return max(cores, key=lambda i: game.need[hand[i].name][copies[hand[i].name] - 1])
    return best(lands, _land_order)
