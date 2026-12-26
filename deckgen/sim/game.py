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
        self.names = []     # per step: its names that are in the deck
        self.needs = []     # per step: indices of the steps that must be cast first
        self.cheapest = []  # per step: its card with the lowest mana value, then name
        self.owner = {}     # name -> indices of the steps it belongs to, in plan order
        previous = 1
        for i, step in enumerate(self.steps):
            if step.turn < previous:
                raise ValueError("plan turns must start at 1 or later and must not decrease")
            previous = step.turn
            written = (step.card,) if isinstance(step.card, str) else step.card
            names = frozenset(name for name in written if name in self.cards)
            if not names:
                raise ValueError(f"plan step {i}: none of its cards {written!r} is in the deck")
            if any(names & other and names != other for other in self.names):
                raise ValueError(f"plan step {i} shares only some of its cards with an earlier step")
            for name in sorted(names):
                if self.cards[name].kind in ("land", "blank"):
                    raise ValueError(f"plan card {name!r} is a {self.cards[name].kind}, which is never cast")
                self.owner.setdefault(name, []).append(i)
            needs = tuple(range(i)) if step.needs is None else step.needs
            if any(j not in range(i) for j in needs):
                raise ValueError(f"plan step {i}: needs must list earlier steps, not {step.needs!r}")
            self.names.append(names)
            self.needs.append(needs)
            self.cheapest.append(min((self.cards[n] for n in names), key=lambda c: (c.mv, c.name)))
        self.horizon = previous if horizon is None else horizon
        if self.horizon < previous:
            raise ValueError("horizon is before the turn of the last step")
        self._in_time = {}

    def in_time(self, finder):
        result = self._in_time.get(finder.name)
        if result is None:
            result = self._in_time[finder.name] = in_time(finder, self)
        return result


def _cheapest(card):
    return card.mv, card.kind != "tutor", card.name


class _Game:
    def __init__(self, plan, hand, library, reshuffle):
        self.plan, self.hand, self.library, self.reshuffle = plan, hand, library, reshuffle
        self.board = []       # lands and mana creatures in the order they came into play
        self.available = []   # colors of the unused sources, in the same order
        self.working = []     # colors of all sources that could work this turn
        self.cast_on = [None] * len(plan.steps)  # the turn each step was cast
        self.steps_left = len(plan.steps)
        self.unlimited = False
        self.turn = 0
        self.land_played = False
        self.log = []

    def start_turn(self, turn, draw):
        self.turn, self.land_played = turn, False
        self.working = [card.colors for card in self.board]
        self.available = list(self.working)
        if draw:
            self.draw()

    def draw(self):
        if self.library:
            self.hand.append(self.library.pop(0))

    def complete(self):
        return not self.steps_left

    def is_open(self, i):
        if self.cast_on[i] is not None:
            return False
        latest = self.turn - 1 if self.plan.steps[i].wait else self.turn
        for j in self.plan.needs[i]:
            if self.cast_on[j] is None or self.cast_on[j] > latest:
                return False
        return True

    def next_step_card(self):
        """(step, index in hand) for the first open step with a payable card, or None."""
        for i, names in enumerate(self.plan.names):
            if self.is_open(i):
                fitting = [k for k, c in enumerate(self.hand) if c.name in names and self.payable(c)]
                if fitting:
                    return i, min(fitting, key=lambda k: (self.hand[k].mv, self.hand[k].name))
        return None

    def missing(self):
        """Steps with no card left for them in hand, in plan order."""
        owner = self.plan.owner
        held = {}  # first step of a set of names -> cards of that set in hand
        for card in self.hand:
            steps = owner.get(card.name)
            if steps:
                held[steps[0]] = held.get(steps[0], 0) + 1
        missing = []
        for i, names in enumerate(self.plan.names):
            if self.cast_on[i] is None:
                first = owner[next(iter(names))][0]
                if held.get(first):
                    held[first] -= 1
                else:
                    missing.append(i)
        return missing

    def payable(self, card):
        return self.unlimited or (card.mv <= len(self.available) and can_pay(card.cost, self.available))

    # ------------------------------------------------------------- the rules

    def act(self):
        """Apply the first rule that applies. False when none does."""
        if not self.land_played and self.play_land():
            return True
        # Turns never decrease, so if any open step with a payable card is due, the first one is.
        ready = self.next_step_card()
        if ready and self.plan.steps[ready[0]].turn <= self.turn:
            return self.cast(ready[1])
        if self.turn <= 2 and self.cast_cheapest(lambda c: c.kind == "mana_creature"):
            return True
        if any(c.kind in FINDERS for c in self.hand):
            missing = [self.plan.names[i] for i in self.missing()]
            if missing and self.cast_cheapest(
                    lambda c: c.kind in FINDERS and any(c.covers(names) for names in missing)):
                return True
        if ready:
            return self.cast(ready[1])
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
        stuck = [] if self.unlimited else [c for c in spells if not can_pay(c.cost, self.available)]

        def helps(land):
            return not land.tapped and any(can_pay(c.cost, self.available + [land.colors]) for c in stuck)

        choice = ([i for i in lands if helps(self.hand[i])]
                  or [i for i in lands if self.hand[i].tapped]
                  or lands)
        missing = set()
        if not self.unlimited:
            in_play = set().union(*(set(c.colors) for c in self.board))
            planned = [card for card, turn in zip(self.plan.cheapest, self.cast_on) if turn is None]
            for card in planned + spells:
                for pip in parse_cost(card.cost)[1]:
                    if pip != "C" and not in_play.intersection(pip):
                        missing.update(pip)

        def preference(i):
            land = self.hand[i]
            return -len(missing.intersection(land.colors)), -land.color_count, land.name

        return min(choice, key=preference)

    def cast(self, index):
        card = self.hand.pop(index)
        if not self.unlimited:
            for i in reversed(pay(card.cost, self.available)):
                del self.available[i]
        self.log.append((self.turn, card.name))
        self.complete_step(card.name)
        if card.kind == "mana_creature" or (card.kind == "core" and card.colors):
            self.board.append(card)  # a mana source from the next turn
        elif card.kind == "tutor":
            self.search(card)
        elif card.kind == "selection":
            self.select(card)
        return True

    def complete_step(self, name):
        """A cast completes the first open step the card belongs to, if there is one."""
        for i in self.plan.owner.get(name, ()):
            if self.is_open(i):
                self.cast_on[i] = self.turn
                self.steps_left -= 1
                self.unlimited = self.unlimited or self.plan.steps[i].unlimited
                return

    def take(self, cards, wanted):
        """Move the topmost wanted card of `cards` to the hand."""
        for i, card in enumerate(cards):
            if wanted(card):
                self.hand.append(cards.pop(i))
                return True
        return False

    def search(self, tutor):
        for i in self.missing():
            names = self.plan.names[i]
            found = [c for c in self.library if c.name in names and tutor.can_find(c.name)]
            if found:
                best = min(found, key=lambda c: (c.mv, c.name)).name
                self.take(self.library, lambda c: c.name == best)
                break
        self.reshuffle(self.library)

    def select(self, selection):
        top = self.library[:selection.looks]
        del self.library[:selection.looks]
        for _ in range(selection.takes):
            if not self.select_one(selection, top):
                break
        self.library.extend(top)
        for _ in range(selection.draws):
            self.draw()

    def select_one(self, selection, top):
        """Take one card of `top` to the hand. False if nothing fits."""
        missing = [self.plan.names[i] for i in self.missing()]
        allowed = lambda c: selection.can_find(c.name)
        if any(self.take(top, lambda c: c.name in names and allowed(c)) for names in missing):
            return True
        if self.take(top, lambda c: c.kind == "tutor" and allowed(c)
                     and any(c.covers(names) for names in missing)):
            return True
        if any(c.kind == "land" for c in self.hand):
            return False
        return self.take(top, lambda c: c.kind == "land" and allowed(c))

    def overdue_step(self):
        """The first step in plan order that should have been cast by now, or None."""
        for i, step in enumerate(self.plan.steps):
            if self.cast_on[i] is None and step.turn <= self.turn:
                return i
        return None

    def failure_reason(self, i):
        cards = [c for c in self.hand if c.name in self.plan.names[i]]
        if not cards:
            written = self.plan.steps[i].card
            return "missing:" + (written if isinstance(written, str) else "|".join(written))
        if not self.is_open(i):
            return "wait"
        if not self.unlimited:
            if len(self.working) < min(c.mv for c in cards):
                return "mana"
            if not any(can_pay(c.cost, self.working) for c in cards):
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
        if failure is None:
            overdue = game.overdue_step()
            if overdue is not None:
                failure = game.failure_reason(overdue)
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
