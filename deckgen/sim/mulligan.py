"""Which hands to keep and which cards to put on the bottom."""
from .model import FINDERS


def in_time(finder, plan):
    """Can the finder find some step and the whole plan still be on time on a perfect curve?

    `plan` is the prepared plan. Turn t gives t mana.
    """
    costs, behind = [], []  # per step: the mana it counts with; is it behind an unlimited step
    for i, card in enumerate(plan.cheapest):
        behind.append(any(plan.steps[j].unlimited or behind[j] for j in plan.needs[i]))
        costs.append(0 if behind[i] else card.mv)
    return any(
        finder.covers(names) and any(
            _fits(plan, costs, finder.mv, turn, found)
            for turn in range(max(1, finder.mv), plan.steps[found].turn + 1))
        for found, names in enumerate(plan.names))


def _fits(plan, costs, finder_cost, finder_turn, found):
    """Search for turns for all steps, given the finder's turn and the step it finds."""
    steps = plan.steps
    free = list(range(steps[-1].turn + 1))  # mana left on each turn
    free[finder_turn] -= finder_cost
    turns, failed = [], set()

    def earliest(k):
        """The first turn step k can have, as far as the steps already placed say."""
        first = max([1] + [turns[j] + steps[k].wait for j in plan.needs[k] if j < len(turns)])
        return max(first, finder_turn) if k == found else first

    def place():
        i = len(turns)
        if i == len(steps):
            return True
        state = tuple(free), tuple(earliest(k) for k in range(i, len(steps)))
        if state in failed:
            return False
        for turn in range(earliest(i), steps[i].turn + 1):
            if costs[i] <= free[turn]:
                free[turn] -= costs[i]
                turns.append(turn)
                fits = place()
                turns.pop()
                free[turn] += costs[i]
                if fits:
                    return True
                if not costs[i]:
                    break  # a step that costs nothing is best placed as early as possible
        failed.add(state)
        return False

    return place()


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
    return any((c.kind == "core" and c.name in game.owner) or (c.kind in FINDERS and game.in_time(c))
               for c in hand)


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
    copies = {}  # first step of a set of names -> core cards of that set in hand
    for i in cores:
        steps = game.owner.get(hand[i].name)
        if steps:
            copies[steps[0]] = copies.get(steps[0], 0) + 1
    surplus = [i for i in cores
               if hand[i].name not in game.owner
               or copies[game.owner[hand[i].name][0]] > len(game.owner[hand[i].name])]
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
        # The n cards of a set serve its first n steps; take the set whose n-th step is latest.
        def last_step(i):
            steps = game.owner[hand[i].name]
            return steps[copies[steps[0]] - 1]

        latest = max(map(last_step, cores))
        return best([i for i in cores if last_step(i) == latest])
    return best(lands, _land_order)
