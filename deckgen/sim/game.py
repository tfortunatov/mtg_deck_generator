"""One game: mulligans, then turns until the plan is complete or the horizon is passed."""
from dataclasses import dataclass

from .mana import can_pay, parse_cost, pay
from .model import FINDERS, MODERATE
from .mulligan import bottom_card, in_time, keep


@dataclass(frozen=True)
class GameResult:
    on_time: bool
    completed_turn: int | None
    mulligans: int
    failure: str | None
    log: tuple


class Plan:
    """A checked plan together with everything that does not change between games."""

    def __init__(self, deck, steps, horizon):
        self.steps = tuple(steps)
        if not self.steps:
            raise ValueError("the plan is empty")
        if len(deck) < 7:
            raise ValueError("the deck has fewer than 7 cards")
        self.cards = {}
        for card in deck:
            if self.cards.setdefault(card.name, card) != card:
                raise ValueError(f"two different cards are named {card.name!r}")
        self.need = {}  # name -> indices of the steps that cast it
        previous = 1
        for i, step in enumerate(self.steps):
            if step.turn < previous:
                raise ValueError("plan turns must start at 1 or later and must not decrease")
            previous = step.turn
            card = self.cards.get(step.card)
            if card is None:
                raise ValueError(f"plan card {step.card!r} is not in the deck")
            if card.kind in ("land", "blank"):
                raise ValueError(f"plan card {step.card!r} is a {card.kind}, which is never cast")
            self.need.setdefault(step.card, []).append(i)
        self.horizon = previous if horizon is None else horizon
        if self.horizon < previous:
            raise ValueError("horizon is before the turn of the last step")
        self._in_time = {}

    def in_time(self, finder):
        result = self._in_time.get(finder.name)
        if result is None:
            result = self._in_time[finder.name] = in_time(finder, self.steps, self.cards)
        return result


def _cheapest(card):
    return card.mv, card.kind != "tutor", card.name


class _Game:
    def __init__(self, plan, hand, library, reshuffle):
        self.plan, self.hand, self.library, self.reshuffle = plan, hand, library, reshuffle
        self.board = []       # lands and mana creatures in the order they came into play
        self.available = []   # colors of the unused sources, in the same order
        self.working = []     # colors of all sources that could work this turn
        self.done = 0         # plan steps cast
        self.turn = 0
        self.land_played = False
        self.log = []

    def start_turn(self, turn, draw):
        self.turn, self.land_played = turn, False
        self.working = [card.colors for card in self.board]
        self.available = list(self.working)
        if draw and self.library:
            self.hand.append(self.library.pop(0))

    def complete(self):
        return self.done == len(self.plan.steps)

    def next_step(self):
        """The index in hand of the next step's card, or None."""
        name = self.plan.steps[self.done].card
        for i, card in enumerate(self.hand):
            if card.name == name:
                return i
        return None

    def missing(self):
        """Step cards not in hand, in plan order; two steps need two copies."""
        held = {}
        for card in self.hand:
            held[card.name] = held.get(card.name, 0) + 1
        missing = []
        for step in self.plan.steps[self.done:]:
            if held.get(step.card):
                held[step.card] -= 1
            else:
                missing.append(step.card)
        return missing

    def payable(self, card):
        return card.mv <= len(self.available) and can_pay(card.cost, self.available)

    # ------------------------------------------------------------- the rules

    def act(self):
        """Apply the first rule that applies. False when none does."""
        if not self.land_played and self.play_land():
            return True
        index = self.next_step()
        ready = index is not None and self.payable(self.hand[index])
        if ready and self.plan.steps[self.done].turn <= self.turn:
            return self.cast(index)
        if self.turn <= 2 and self.cast_cheapest(lambda c: c.kind == "mana_creature"):
            return True
        if any(c.kind in FINDERS for c in self.hand):
            missing = self.missing()
            if missing and self.cast_cheapest(
                    lambda c: c.kind in FINDERS and any(c.can_find(name) for name in missing)):
                return True
        if ready:
            return self.cast(index)
        return self.cast_cheapest(lambda c: c.kind == "mana_creature")

    def cast_cheapest(self, wanted):
        fitting = [i for i, c in enumerate(self.hand) if wanted(c) and self.payable(c)]
        if not fitting:
            return False
        return self.cast(min(fitting, key=lambda i: _cheapest(self.hand[i])))

    def play_land(self):
        lands = [i for i, c in enumerate(self.hand) if c.kind == "land"]
        if not lands:
            return False
        if len(lands) > 1:
            index = self.choose_land(lands)
        else:
            index = lands[0]
        card = self.hand.pop(index)
        self.board.append(card)
        if not card.tapped:
            self.working.append(card.colors)
            self.available.append(card.colors)
        self.land_played = True
        self.log.append((self.turn, card.name))
        return True

    def choose_land(self, lands):
        spells = [c for c in self.hand if c.kind not in ("land", "blank")]
        stuck = [c for c in spells if not can_pay(c.cost, self.available)]

        def helps(land):
            return not land.tapped and any(can_pay(c.cost, self.available + [land.colors]) for c in stuck)

        choice = ([i for i in lands if helps(self.hand[i])]
                  or [i for i in lands if self.hand[i].tapped]
                  or lands)
        in_play = set().union(*(set(c.colors) for c in self.board))
        missing = set()
        for card in [self.plan.cards[s.card] for s in self.plan.steps[self.done:]] + spells:
            for pip in parse_cost(card.cost)[1]:
                if pip != "C" and not in_play.intersection(pip):
                    missing.update(pip)

        def preference(i):
            land = self.hand[i]
            return -len(missing.intersection(land.colors)), -land.color_count, land.name

        return min(choice, key=preference)

    def cast(self, index):
        card = self.hand.pop(index)
        for i in reversed(pay(card.cost, self.available)):
            del self.available[i]
        self.log.append((self.turn, card.name))
        if card.name == self.plan.steps[self.done].card:
            self.done += 1
        if card.kind == "mana_creature":
            self.board.append(card)
        elif card.kind == "tutor":
            self.search(card)
        elif card.kind == "selection":
            self.select(card)
        return True

    def take(self, cards, wanted):
        """Move the topmost wanted card of `cards` to the hand."""
        for i, card in enumerate(cards):
            if wanted(card):
                self.hand.append(cards.pop(i))
                return True
        return False

    def search(self, tutor):
        for name in self.missing():
            if tutor.can_find(name) and self.take(self.library, lambda c: c.name == name):
                break
        self.reshuffle(self.library)

    def select(self, selection):
        top = self.library[:selection.looks]
        del self.library[:selection.looks]
        missing = self.missing()
        allowed = lambda c: selection.can_find(c.name)
        found = any(selection.can_find(name) and self.take(top, lambda c: c.name == name) for name in missing)
        if not found:
            found = self.take(top, lambda c: c.kind == "tutor" and allowed(c)
                              and any(c.can_find(name) for name in missing))
        if not found and not any(c.kind == "land" for c in self.hand):
            self.take(top, lambda c: c.kind == "land" and allowed(c))
        self.library.extend(top)

    def failure_reason(self):
        card = self.plan.cards[self.plan.steps[self.done].card]
        if self.next_step() is None:
            return f"missing:{card.name}"
        if len(self.working) < card.mv:
            return "mana"
        if not can_pay(card.cost, self.working):
            return "color"
        return "tempo"


def play_game(plan, next_order, rule, on_the_play, reshuffle):
    """`next_order()` gives a new deck order, top card first, as a list this function may change."""
    mulligans = 0
    while True:
        order = next_order()
        hand, library = order[:7], order[7:]
        if keep(hand, mulligans, rule, plan):
            break
        mulligans += 1
    for _ in range(min(mulligans, len(hand))):
        library.append(hand.pop(bottom_card(hand, plan)))

    game = _Game(plan, hand, library, reshuffle)
    completed, failure = None, None
    for turn in range(1, plan.horizon + 1):
        game.start_turn(turn, draw=turn > 1 or not on_the_play)
        while not game.complete() and game.act():
            pass
        if game.complete():
            completed = turn
            break
        if failure is None and plan.steps[game.done].turn <= turn:
            failure = game.failure_reason()
    return GameResult(failure is None, completed, mulligans, failure, tuple(game.log))


def run_game(orders, plan, rule=MODERATE, on_the_play=True, horizon=None, reshuffle=lambda library: None):
    """Play one game with the given deck orders, one per hand."""
    orders = iter(orders)

    def next_order():
        order = next(orders, None)
        if order is None:
            raise ValueError("no deck order left for the next hand")
        return list(order)

    first = next_order()
    prepared = Plan(first, plan, horizon)
    pending = [first]
    return play_game(prepared, lambda: pending.pop() if pending else next_order(), rule, on_the_play, reshuffle)
