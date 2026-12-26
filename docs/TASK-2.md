# Task 2. Goldfish simulator

Write `deckgen/sim`: a deterministic simulator that plays opening turns without an opponent and tells how often a
combo plan is ready on time. It works on simplified cards. Turning real cards into them is the next task.

**Done when** `python -m pytest` passes on Windows and Linux and the fixes from step 0 are in.

The rules of TASK-1.md still apply: do not edit `tests/`, do not fit the code to the tests, standard library only
(plus `ijson`), errors instead of guesses. Hidden tests compare whole game logs move by move, so follow the order of
rules below exactly. If something is ambiguous, choose, and write it down in `NOTES.md`.

## Step 0. Fixes in module 1

The tests have new cases for items 1 to 3.

1. `max_copies`: only "a deck can have any number of cards named" lifts the limit. Legion Conquistador and other cards
   that *search* for any number of copies are limited to 4.
2. The `ramp` text rule never applies when the front face is a land. Evolving Wilds replaces itself and adds no mana.
   Tags may still give the role.
3. All output is in English: `report.md`, and the last two columns of `review_sample.csv` are now `correct` and
   `comment`.
4. The whole repository is in English. Translate the comments in `config/roles.toml` without touching the values,
   and `docs/ARCHITECTURE.md` and `docs/TASK-1.md` with the same structure, numbers and links. Update `docs/TASK-1.md` for
   item 3. Fix the lines in `README.md` and `NOTES.md` that mention Russian text.

## API

Everything is importable from `deckgen.sim`.

```python
SimCard(name, kind, cost="", colors="", tapped=False, finds=frozenset(), looks=0)   # frozen dataclass
Step(turn, card)                                                                    # frozen dataclass
MulliganRule(min_lands=2, max_lands=5, max_mulligans=2, need_piece_until=0)         # frozen dataclass
MODERATE = MulliganRule()
AGGRESSIVE = MulliganRule(need_piece_until=1)

mana_value(cost) -> int
can_pay(cost, sources) -> bool
pay(cost, sources) -> tuple[int, ...] | None

run_game(orders, plan, rule=MODERATE, on_the_play=True, horizon=None, reshuffle=<do nothing>) -> GameResult
simulate(deck, plan, rule=MODERATE, games=20000, seed=1, first="both", horizon=None) -> dict
```

`GameResult` has `on_time`, `completed_turn` (or `None`), `mulligans`, `failure` (or `None`) and
`log`, a tuple of `(turn, card name)` for every land played and spell cast, in order.

### SimCard

| kind | Meaning |
| --- | --- |
| `land` | makes one mana of any color in `colors`; `tapped` lands work from the next turn |
| `mana_creature` | costs `cost`, makes one mana of any color in `colors` from the turn after it is cast |
| `core` | a combo piece; plan steps name these cards |
| `tutor` | puts one card named in `finds` from the library into the hand |
| `selection` | looks at the top `looks` cards and takes one card named in `finds`; `finds=None` means any card |
| `blank` | everything else, never cast |

`colors` is a string such as `"G"`, `"GW"`, or `"C"` for colorless. Colorless is not a color: a `"C"` source has zero
colors wherever sources or lands are ordered by their number of colors, and `{C}` is never a missing color. An unknown `kind` is a `ValueError`.

### Costs

Support `{N}`, `{W} {U} {B} {R} {G} {C}` and two-color hybrids such as `{G/W}`. Anything else, including `{X}` and
Phyrexian mana, is a `ValueError`. An empty string costs nothing.

`sources` is a list of color strings, one mana each. `pay` returns the sorted indices of the sources to use, or `None`.
Go through the sources from fewest colors to most, ties by index, and take a source if the full cost can still be paid
exactly by the sources taken so far, this one, and later ones.

### Plan

A sequence of steps such as `(Step(3, "Midnight Guard"), Step(4, "Presence of Gond"))`: the card must be cast on that
turn or earlier. Steps are cast in order, several may be cast in one turn. An empty plan, decreasing turns, or a card
missing from the deck is a `ValueError`. `horizon` is the last turn to play, by default the turn of the last step.

## Mulligans

`orders` yields deck orders; every hand takes a new one. The first 7 cards are the hand, the rest is the library, top
card first. With `k` mulligans taken so far, keep the hand if `k == max_mulligans`, or if both hold:

- **Mana:** `min_lands <= lands <= max_lands`, or exactly one land and at least two mana creatures.
- **Piece**, checked only while `k <= need_piece_until`: the hand has a plan card, or a tutor or selection card that
  is *in time*.

A finder is in time if, for at least one plan step it can find, all of this fits a perfect curve: turn `t` gives `t`
mana, no mana creatures; every step is cast in order and no later than its turn; the finder is cast before the step
it finds, the same turn is fine; the mana values of the spells cast on one turn add up to at most `t`. For
example, a 3-mana tutor for the second of two 3-mana steps is in time for turns 4 and 5, but not for turns 3 and 4.

After keeping, put `k` cards from the hand on the bottom of the library, one at a time. Each time take a card from
the first group that applies:

1. blanks;
2. core cards, for names with more copies in hand than the plan needs;
3. tutors, if there are at least 2;
4. lands, if there are more than 3;
5. mana creatures, if there are at least 2;
6. selection cards, if there are at least 2;
7. mana creatures;
8. tutors;
9. selection cards;
10. lands, if there are more than 2;
11. core cards, the one the plan needs last;
12. lands.

Inside a group: the highest mana value first, then by name. For lands: fewest colors first, then tapped before
untapped, then by name.

## A turn

Draw a card, except on turn 1 on the play. Then repeat: take the first rule that applies, do it, start again from
rule 1. The turn ends when no rule applies, the game ends when the plan is complete or after `horizon`.

A step card is **missing** if it is not in hand. Go through the steps not cast yet in order and count copies: two
steps with the same card need two copies.

1. **Land.** If no land was played this turn, play one (see below).
2. **Due step.** Cast the next step if its turn has come, it is in hand and can be paid.
3. **Early mana.** On turns 1 and 2, cast a mana creature.
4. **Find.** If any step card is missing, cast a finder whose `finds` covers a missing card.
5. **Next step early.** Cast the next step if it is in hand and can be paid.
6. **Late mana.** Cast a mana creature.

When several cards fit rules 3, 4 or 6, take the lowest mana value; in rule 4 a tie goes to the tutor; then by name.

**Which land to play.** A land helps now if it is untapped and some nonland, nonblank card in hand can be paid with it
but not without it, using the mana left this turn. If any land helps, choose among those. Otherwise choose among
tapped lands, and if there are none, among all lands. Then prefer, in order: the most *missing colors*, the most colors,
the name. A color is missing if a colored symbol, in the cost of a step not cast yet or of any nonland, nonblank card
in hand, cannot be paid by any land or mana creature already in play. A hybrid symbol adds both of its colors.

**Tutor.** Go through the missing cards in plan order. Take the first one that the tutor finds and the library has;
remove the copy closest to the top. Then call `reshuffle(library)` even if nothing was found. It changes the list in
place.

**Selection.** Look at the top `looks` cards and take the first available of these, only cards allowed by `finds`:

1. a missing step card, in plan order;
2. a tutor that finds a missing card;
3. a land, if there is no land in hand.

Put the rest on the bottom in the same order. The library is not reshuffled.

## Result of a game

`completed_turn` is the turn when the last step was cast. `on_time` is true if every step was cast by its turn.
`failure` is set once, at the end of the first turn when a step is overdue. Look at the first step not cast yet:

- `missing:<card>`: not in hand;
- `mana`: fewer mana sources that could work this turn than its mana value;
- `color`: enough sources, but their colors cannot pay for it;
- `tempo`: it could be paid, but the mana went elsewhere.

Sources that could work this turn include the ones already used. A tapped land or a mana creature that came this turn
does not count.

## simulate

Plays `games` games with one `random.Random(seed)`, used both for shuffling and for `reshuffle`. `first` is `"play"`,
`"draw"` or `"both"`; with `"both"` games alternate and the first one is on the play. The order of cards in `deck`
must not change the result. Returns:

```
games      number of games
on_time    share of games where on_time is true
stderr     sqrt(p * (1 - p) / games)
by_turn    {turn: share of games completed by this turn}, turns 1..horizon
mulligans  {0..max_mulligans: share}
failures   {reason: share}, largest first, ties by name
```

**Speed:** at least 3,000 games per second on one core for a 60-card deck with tutors and mana creatures. Caching
payment checks is enough. Do not add numpy, numba or multiprocessing.

## Hand in

Push to `main`, check that CI is green, add a "Module 2" section to `NOTES.md`: decisions, doubts, measured speed.
