# Task 3. Plans of real combo decks

The simulator from [TASK-2.md](TASK-2.md) knows plans like "card A on turn 3, then card B on turn 4". Real decks need
more. Walls plays Freed from the Real *or* Galvanic Alchemist. Moggwarts casts its goblins in any order. Unlimited
mana wins nothing without a card that spends it. This task extends plans and selection cards to cover that.

**Done when** `python -m pytest` passes on Windows and Linux. All tests of task 2 pass unchanged: a plan that uses none
of the new fields plays exactly as before. One exception: a mana creature that a step names no longer counts as a piece
for mulligans.

Everything in TASK-2.md stays in force, including the rules of work. This file lists only what changes. Hidden tests
again compare random games move by move. If something is ambiguous, choose, and write it down in `NOTES.md`.

## New fields

```python
Step(turn, card, needs=None, wait=False, unlimited=False)
SimCard(..., finds=frozenset(), looks=0, takes=1, draws=0)
```

| Field | Meaning |
| --- | --- |
| `Step.card` | a card name, or a tuple of names that can replace each other |
| `Step.needs` | indices of earlier steps that must be cast first; `None` means all earlier steps, `()` means none |
| `Step.wait` | the needed steps must have been cast on an earlier turn, for example because a creature has to untap |
| `Step.unlimited` | once this step is cast, every cost can be paid and no source is used, for the rest of the game |
| `SimCard.takes` | how many cards a selection card may take from the ones it looks at |
| `SimCard.draws` | how many cards a selection card draws after that |

A card *belongs* to a step if the step names it. These plans are a `ValueError`:

- a step with no names, or with no name that is in the deck (names missing from the deck are otherwise ignored);
- an index in `needs` that is not an earlier step;
- two steps that share some names but not all. Steps must name exactly the same cards or have none in common.

An empty plan and decreasing turns stay errors.

## Terms

- A step is **open** if it is not cast yet and the steps it needs are cast, on an earlier turn if `wait` is set.
- A step is **missing** if no card in hand is left for it. Go through the steps not cast yet in plan order; each takes
  one card that belongs to it out of the count. This includes steps that are not open.
- The **cheapest card** of a step is the one with the lowest mana value among its names in the deck, then by name.
- A tutor **covers** a step if its `finds` contains one of the names. A selection card also covers every step if it has
  `draws`. `finds=None` covers everything, as before.

Any cast of a card, by whichever rule, completes the first open step it belongs to. If there is none, it completes
nothing.

## Changes to the turn

The six rules and their order stay. Rules 2, 4 and 5 become:

2. **Due step.** Go through the open steps in plan order whose turn has come. For the first one that has a payable card
   in hand, cast that card.
4. **Find.** If any step is missing, cast a finder that covers a missing step.
5. **Next step early.** As rule 2, for all open steps.

If several cards in hand belong to the step, cast the payable one with the lowest mana value, then by name.

**Which land to play.** For steps not cast yet, count the colored symbols of the step's cheapest card. While mana is
unlimited, no land helps and no color is missing.

**Tutor.** Go through the missing steps in plan order. Take the first step for which the library has a card that the
tutor finds. Of those cards choose the lowest mana value, then by name; take its copy closest to the top. Then
reshuffle, as before.

**Selection.** Look at the top `looks` cards, then up to `takes` times take the first available of these, only cards
allowed by `finds`, and work out what is missing again after each one:

1. the topmost card that belongs to a missing step, steps in plan order;
2. the topmost tutor that covers a missing step;
3. the topmost land, if there is no land in hand.

Stop when nothing fits. Put the rest on the bottom in the same order, then draw `draws` cards.

The game ends when all steps are cast.

## Changes to mulligans

**Piece.** A hand has a piece if it holds a card of kind `core` that belongs to a step, or a finder that is in time. A
mana creature named by a step is not a piece.

**In time.** A finder is in time if, for at least one step it covers, turns can be chosen for all steps and for the
finder so that:

- every step is on its turn or earlier, and not on turn 0;
- every step is on the same turn as the steps it needs or later, strictly later if `wait` is set;
- the finder is on the same turn as the step it finds or earlier;
- the mana values of everything placed on turn `t` add up to at most `t`.

A step counts with the mana value of its cheapest card. A step that needs an `unlimited` step, directly or through other
steps, counts as 0. The finder always counts in full.

**To the bottom.** Cards of steps with the same names count together:

- group 2: core cards that belong to no step, and core cards of a set of names when the hand has more of them than
  the plan has steps for that set;
- group 11: `n` core cards of one set serve its first `n` steps. Take the set whose `n`-th step is the latest in the
  plan, and from it the highest mana value, then by name.

## Changes to the result

`failure` is set at the end of the first turn when some step is overdue. Take the first overdue step in plan order. The
first line that fits is the reason:

- `missing:<names>`: no card in hand belongs to it. Names are joined with `|` in the order of the plan, including
  names that are not in the deck;
- `wait`: the step is not open;
- `mana`: fewer sources that could work this turn than the lowest mana value among its cards in hand;
- `color`: those sources can pay for none of its cards in hand;
- `tempo`: otherwise.

`simulate` returns the same fields as before.

## Example

Walls: Axebane Guardian, a turn later something that untaps it, then a card that spends the mana.

```python
(Step(3, "Axebane Guardian"),
 Step(4, ("Freed from the Real", "Galvanic Alchemist"), wait=True, unlimited=True),
 Step(4, ("Valakut Invoker", "Secret Door")))
```

Moggwarts: the goblins in any order, First Day of Class after both.

```python
(Step(3, "Skirk Prospector"),
 Step(4, "Putrid Goblin", needs=()),
 Step(4, "First Day of Class", unlimited=True),
 Step(4, ("Makeshift Munitions", "Flamewave Invoker")))
```

## Hand in

Push to `main`, check that CI is green, add a "Task 3" section to `NOTES.md`: decisions, doubts, measured speed. The
speed limit of task 2 stays: at least 3,000 games per second.
