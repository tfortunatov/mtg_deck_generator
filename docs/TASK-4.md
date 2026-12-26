# Task 4. Real cards and the goldfish command

So far the simulator plays invented cards. This task turns real cards from the snapshot into simulator cards and adds a
command that takes a deck list with a plan and tells how often the plan works.

**Done when** `python -m pytest` passes on Windows and Linux and both decks in `tests/decks/` run on a real snapshot.

The rules of work from TASK-1.md to TASK-3.md still apply. Hidden tests translate the whole Pauper pool, so follow the
wordings below rather than the examples in the tests.

**The main principle: never overestimate.** A generator will later search for decks with the best numbers, and it will
find every place where the model is too kind. If a card does not match a wording listed here, it is a `blank` and is
reported as ignored. Do not add wordings of your own; suggest them in `NOTES.md`.

## Step 0. Combo pieces can make mana

A `SimCard` of kind `core` may have `colors`. Once cast, it is a mana source from the next turn, exactly like a mana
creature. Everything else about it stays `core`. Axebane Guardian needs this: it makes the blue mana that pays for
Freed from the Real. A core card without colors plays as before.

## API

```python
# deckgen/sim/translate.py
translate(deck, plan, snapshot, support=()) -> Translation

# deckgen/goldfish.py
load_deck(path) -> DeckFile
check_deck(deck_file, snapshot) -> list[str]
goldfish(deck_file, snapshot, games=20000, seed=1) -> dict
```

`deck` maps card names to counts, `plan` is a sequence of `Step`, `support` holds indices of steps. `Translation` has:

| Field | Content |
| --- | --- |
| `deck` | list of `SimCard`, one per copy |
| `plan` | tuple of steps with the full card names |
| `kinds` | `{name: kind}` for every card of the deck |
| `approximated` | `{name: reason}`: used, but simpler than the real card |
| `ignored` | `{name: reason}`: could matter to the plan, but is a blank |

Names are looked up with `snapshot.find_card`, in the deck and in the plan, and replaced by the full name. Different
spellings of one card add up. A deck name that is not found is a `ValueError` with that name. A plan name that is not
found stays as it is.

## Reading a card

Use only the front face. Remove text in parentheses. The card's own name, and the part of it before a comma, mean
"this card". Every line is one ability. Below, "enters" stands for a line that starts with "When this creature /
artifact / enchantment enters, " or "... enters or <anything without a comma>, ".

The kind is decided in this order:

1. **Land**: see below.
2. **Core**: the card belongs to a plan step that is not in `support`. Its colors are its mana ability, if it is a
   creature or artifact that has one.
3. **Mana creature**: a creature or artifact with a mana ability.
4. **Core**: the card belongs to a `support` step only.
5. **Tutor** or **selection**: an instant or sorcery, or a permanent whose "enters" ability does it.
6. **Blank**.

The cost is the mana cost of the front face, unless said otherwise. If the cost is empty or uses a symbol that
`parse_cost` does not support, a plan card is a `ValueError` and any other card is a blank.

### Mana abilities

Only lines that start with `{T}: Add `. The part up to the first period must be one of:

| Wording | Colors |
| --- | --- |
| symbols, alone, joined, or separated by commas and "or": `{G}`, `{B}{R}`, `{B} or {R}`, `{G}, {W}, or {U}` | those |
| `{G} for each ...` | that one |
| `one mana of any color` | all five |
| `X / two / three mana in any combination of colors ...` or `... of any one color ...` | all five |
| `one mana of the chosen color`, `{W} or one mana of the chosen color` | the chosen color, plus the symbol |

- Ignore the line if the rest of it says "spend this mana only", "activate only" or "can't be spent".
- Several such lines add up. One card always makes one mana. If the wording makes more, that is `approximated`.
- **The chosen color** is the one, other than the symbol next to it, with the most colored symbols in the mana costs of
  the nonland cards of the deck, counting copies. A hybrid symbol counts for both colors. Ties go in the order WUBRG.
- A creature or artifact with the line `{T}, Tap an untapped creature you control: Add one mana of any color.` makes all
  five colors if the deck has at least 15 other creature cards, counting copies of cards with other names. This is
  `approximated`.
- An artifact that is not a creature is `approximated`: here it works a turn later than the real card.

`colors` is always written in the order WUBRGC.

### Lands

1. **Finds a basic land.** The line starts with `{T}, Sacrifice this land: ` or with `When this land enters, sacrifice
   it. When you do, `, and goes on `search your library for a basic <X> card, put it onto the battlefield tapped, then
   shuffle`. `<X>` is `land` or a list of basic land types. The card is a tapped land with the colors of the matching
   basic lands in the deck, `approximated`. If the deck has none, go on to 2.
2. **Makes mana.** Its mana abilities, plus the colors of its basic land types. `tapped` is true unless `enters_tapped`
   is `never`; `conditional` is `approximated`.
3. Otherwise it is a blank, always reported in `ignored`.

### Tutors

- **Transmute.** A line `Transmute <cost>`. The cost is the transmute cost. It finds the cards of the deck with the same
  mana value as this card.
- **Search.** The whole line is `[You may ]search your library for a/an <filter>, [reveal it/that card, ]put it/that
  card into your hand, then shuffle.`

### Selection

Checked in this order. `N` and `K` are numbers written as words or digits, `a` is 1.

| Wording at the start of the line | Result |
| --- | --- |
| `[You may ]look at / reveal the top N cards of your library. Put one of them into your hand and the rest / other` | looks N, any card |
| `Choose creature or land. Reveal the top N ...`, later `Put all cards of the chosen type revealed this way into your hand` | looks N, takes N, creature cards; `approximated` |
| `... the top N ... . You may reveal / put a <filter> and/or a <filter> from among them [and put it / them ]into your hand.` | looks N, takes 2, either filter; `approximated` |
| `... the top N ... . You may reveal / put a <filter> from among them [and put it ]into your hand.` | looks N, that filter |
| `... the top N ... . You may reveal any number of <filter> from among them and put the revealed cards into your hand.` | looks N, takes N, that filter |
| `... the top N ... , then put them back in any order.`, and another ability starts with `Draw a card.` | looks N, any card |
| `Scry / Surveil N, then draw K card(s).` | looks N + K, takes K, any card; `approximated` |
| `[You / You may / Target player ]draw(s) K card(s)`, then a period, or `, then discard ...` or ` and ...` up to a period | draws K; `approximated` if it discards |

If the line starts with looking at or revealing the top cards but fits none of these, the card is a blank. "Any card" is
`finds=None`. A card that only draws has `finds=frozenset()`.

These cards are blanks even if a wording fits, except for transmute:

- a line starts with `As an additional cost`;
- a line starts with `Enchant `;
- an instant or sorcery that says `target` anything other than `target player` or `target opponent`.

A tutor or selection card that covers no step of the plan is a blank and is reported in `ignored`.

### Filters

`<alternatives> card(s)[ with <condition>]`. Alternatives are separated by "or" and commas; inside one alternative all
words must hold:

- a card type in lower case; `permanent` means neither instant nor sorcery;
- `basic`, `legendary`, `snow`; a color;
- a capitalized word is a subtype. A card with `all_creature_types` has every creature type, but not Aura, Equipment,
  Shrine, Lesson, Arcane or the basic land types.

The condition is `mana value N`, `mana value N or less / greater`, or one lower-case keyword such as `defender`. If any
word fits none of this, the card is a blank. `finds` holds the full names of the deck's cards that match, front face
only; the card itself may be among them.

### What to report

`approximated` as marked above, only for cards that are not blank. `ignored`: every blank land, and every blank nonland
card that has one of the roles `mana_creature`, `mana_rock`, `ramp`, `tutor`, `selection`, `draw` in the snapshot. The
reasons are short English phrases of your choice.

## Deck files

TOML, see `tests/decks/`:

```toml
name = "Gond"

[main]
"Forest" = 9
"Midnight Guard" = 4

[[plan]]
turn = 3
cards = ["Midnight Guard"]

[[plan]]
turn = 4
cards = ["Presence of Gond"]
wait = true          # optional: needs, wait, unlimited as in Step; support = true
```

`DeckFile` has `name`, `main` (a dict), `plan` (tuple of `Step`, `card` always a tuple) and `support` (tuple of step
indices). A `ValueError` for: unknown or missing keys, a count that is not a positive integer, a step without `turn` or
`cards`.

`check_deck` returns one message per problem, empty if the deck is fine:

- fewer than 60 cards (say how many there are);
- a name that is not in the snapshot: not legal in Pauper, or unknown;
- more copies than `max_copies`, different spellings added up;
- a plan step with no card in the deck.

## The goldfish result

`name` and `problems` always. With problems, nothing is simulated. Otherwise also:

- `moderate`, `aggressive`: the result of `simulate` with that mulligan rule, `first="both"`, `horizon` three turns after
  the last step;
- `best_rule`: the one with the higher `on_time`, `moderate` on a tie;
- `kinds`, `approximated`, `ignored` from the translation.

```
python -m deckgen goldfish tests/decks/walls.toml --snapshot data/snapshot [--games 20000] [--seed 1] [--json]
```

`--snapshot` defaults to `data/snapshot`. `--json` prints the result as JSON. Otherwise print a short readable report for a
player: the name, the best mulligan rule, the chance by turn in percent, the main reasons of failure, what was simplified
and what was ignored. The exit code is 1 if there are problems, and they are printed to standard output.

## Hand in

Push to `main`, check that CI is green, add the command to `README.md`. In a "Task 4" section of `NOTES.md` write your
decisions and doubts, and the reports of both example decks on real data.
