# Module 1 notes

All tests in `tests/` pass unchanged. `config/roles.toml` is used as is. No
third-party code was copied; `ijson` and `pytest` are ordinary dependencies.

## Results on real data (downloaded 2026-12-25)

From `report.json`:

| Number | Value |
| --- | --- |
| Card records in the input (tokens, art series etc. included) | 39,415 |
| Pauper pool | 10,987 |
| Banned in Pauper | 76 |
| Cards with at least one role from a tag | 4,994 (45.5% of the pool) |
| Cards with roles from text rules only | 36 (0.3%) |
| Nonland cards without a role | 5,716 (52.0% of the pool) |
| Combos in the input | 136,985 |
| Combos kept / of them complete | 168 / 139 |
| Dropped: `status` / `not_pauper` | 2,653 / 134,164 |
| Dropped: `commander_only` / `card_not_in_pool` | 0 / 0 |
| Unknown tag names / unknown weights | none / none |

| Role | counterspell | draw | mana_creature | mana_rock | protection | ramp | recursion | removal | sacrifice_outlet | selection | tutor | untap |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Cards | 181 | 1232 | 172 | 122 | 297 | 314 | 371 | 2022 | 332 | 492 | 64 | 225 |

- Peak memory of a build: about 155 MB on real data, about 370 MB on a
  synthetic file where all 120,000 combos are kept (limit: 500 MB).
- A build on Linux (WSL, Python 3.14) and one on Windows (Python 3.12) from the
  same input files gave byte-identical snapshots.

## Surprises

- More than half of the pool is nonland cards with no role.
- `tutor` is small: 64 cards. Excluding the `tutor-to` branch removes land
  search, as intended. Compared with the previous `roles.toml`, 153 cards lost
  the role; I found no non-land tutor among them.
- Brainstorm gets `draw` but not `selection`: neither the listed tags nor the
  text rule cover "draw three, then put two back".
- The combo count is 168; `ARCHITECTURE.md` mentions 171.
- `oracle_cards` has no `reversible_card` entries and no repeated `oracle_id`,
  so that branch is tested on made-up data only.
- Tags have no `null` lists and no `null` `oracle_id`. The `weak` weight does
  not occur and `strong` occurs once.
- Combo statuses are only `OK` and `E`.
- `commander_only` and `card_not_in_pool` are zero because such combos are
  already dropped by `status` or `not_pauper`.

Nothing in the real data contradicted the task in a way that would stop a build.

## Decisions I made

Text rules:

- "Target player draws" and "each player draws" count as `draw`. "Opponent
  draws" and "its controller draws" do not.
- `-N/-0` is not `removal`: toughness has to go down.
- Mass destruction and "fights target creature" are `removal`. Forcing the
  opponent to sacrifice and returning to hand are not.
- Exile with a return to the battlefield (blink) is not `removal`. Exile
  "until ... leaves" is.
- `protection` granted by a card only to itself does not count.
- "Reveal cards from the top of your library until" counts as `selection`.
- `sacrifice_outlet` covers abilities only, not additional costs of spells.
  Sacrificing only a land or an enchantment does not count.
- For `mana_creature` and `mana_rock`, any sacrifice in the cost disqualifies
  the ability.
- "When this creature dies, return it to the battlefield" counts as
  `recursion`, also when granted to another creature.
- Text in parentheses is removed, as the task says, so the rules do not see
  cycling, typecycling, unearth and the like.
- `enters_tapped` looks only at sentences about the land itself.

Other:

- If a tag name matches aliases of several tags, all of them are used.
- `build` refuses to replace a non-empty `--out` directory that has no
  `manifest.json`, so it cannot wipe unrelated files.
- Two normal cards with one `oracle_id`, a non-integer `cmc` and a repeated
  combo or tag `id` stop the build.
- `build` has an optional `--roles` argument, `config/roles.toml` by default.

## Doubts

- Some tags are wider than the role definitions in the task, and tag roles are
  always assigned: cards with cycling get `draw`, bounce gets `removal`.
- The `ramp` text rule skips cards whose front face is a land: Evolving Wilds
  replaces itself and adds no mana. A tag can still give such a land the role.
- Regex rules fail on complex wording. I read samples of the disagreements with
  tags and fixed what I found, but I did not measure precision.
- The `correct` and `comment` columns of `review_sample.csv` are empty: the
  manual review has not been done.

# Module 2 notes

The simulator is in `deckgen/sim`, standard library only. All tests pass
unchanged.

## Decisions

The task left these open:

- `horizon` earlier than the turn of the last step is a `ValueError`: a game
  could be lost without a failure reason.
- A plan step that names a land or a blank is a `ValueError`. A step may name a
  tutor, selection card or mana creature; casting it has the usual effect.
- Any cast of the next step's card completes that step, whichever rule cast it.
  A cast of a later step's card completes nothing.
- Also `ValueError`: two different cards with one name, unknown colors, negative
  `looks`, a deck under 7 cards, plan turns below 1, `max_mulligans` outside
  0..7, `games` below 1, an unknown `first`, `run_game` running out of orders.
- `C` is not a color: it does not count in "most" or "fewest colors", and `{C}`
  is never a missing color.
- When selection sees several candidates of one group (two tutors, two lands),
  it takes the topmost.
- A finder is cast when `finds` covers a missing card, even if the library no
  longer holds that card: the player is not assumed to know.
- On the bottom, the n copies of a core card in hand serve the first n steps
  with that name; "needed last" compares the n-th of those steps.

## Doubts

- Rules 3, 4 and 6 also cast a mana creature or finder that a later plan step
  names. The card is then gone and the step reports `missing`. Holding such
  cards back would be better play, but the task does not say so.
- A tapped land is preferred whenever no land helps, even if the mana would be
  needed later in the same turn after a draw from selection. This follows the
  land rule as written.
- "Finder is in time" ignores lands, colors and mana creatures, as specified,
  so it keeps some hands that cannot work.

## Speed

On one core (Windows 11, Python 3.12), 20,000 games of a 60-card deck with
tutors and mana creatures run at 8,000 to 11,000 games per second, selection
cards included. The target is 3,000. Payment checks are cached.

# Task 3 notes

All tests pass unchanged, standard library only.

## Decisions

The task left these open:

- The new piece rule applies to every plan. A mana creature, tutor or selection
  card that a step names is no longer a piece just for being named (a finder
  still is when it is in time). So a task 2 plan that names such a card can
  mulligan differently than before, although the task says old plans play
  exactly as before. Plans whose steps name only core cards are unchanged.
- Names missing from the deck are dropped first. The "same or disjoint" check
  and `covers` see only names that are in the deck. The `missing:<names>` reason
  prints the step as written, absent names included.
- A step that names a land or a blank among its replacements is a `ValueError`,
  as in task 2.
- `needs` may repeat an index. Negative `takes` or `draws` is a `ValueError`;
  `takes=0` is allowed.
- `takes` and `draws` work on selection cards only; a tutor ignores them.
- Cards drawn by a selection card come after the rest went to the bottom, so a
  short library can give them back.
- While mana is unlimited, a step that is overdue can only fail as `missing`,
  `wait` or `tempo`.

## How "in time" is checked

With free order, casting every step as early as possible is no longer enough:
independent steps compete for the mana of one turn. `_fits` searches the turns of
all steps, remembers dead ends, and the answer is cached per finder for a whole
`simulate` call. On 4,000 random small plans it agreed with brute force.

## Doubts

- Mana creatures and finders that a later step names are still cast by rules 3,
  4 and 6 before that step is open, and are then gone. More likely now that
  steps wait for each other.
- A step's colors for the land choice come from its cheapest card only, even if
  only a more expensive replacement is in hand.

## Speed

On one core (Windows 11, Python 3.12), 20,000 games of a 60-card deck with
tutors, selection cards and mana creatures run at about 5,500 games per second
with a task 2 plan and 4,600 with a Walls plan. The target is 3,000.

# Task 4 notes

All tests pass, standard library only. The translator is `deckgen/sim/translate.py`,
deck files and the result are in `deckgen/goldfish.py`.

## Decisions

The task left these open:

- "When this card enters" (the card named itself, after the replacement) counts
  as "enters", like "When this creature enters".
- A blank keeps its mana cost if it parses. It only affects which blank goes to
  the bottom first.
- A tutor or selection wording: the first line that fits wins. A line that looks
  at or reveals the top of the library and fits no row makes the card a blank,
  even if another line draws.
- A search for just "a card" has no filter, so the card is a blank.
- "target opponent or planeswalker" counts as `target opponent`.
- Multi-face cards: filters use the colors and keywords of the front face, so
  the other face never widens `finds`. Mana value is the one in the snapshot,
  which is the real rules value (both halves of a split card).
- `all_creature_types` excludes the subtypes the task lists, and `Wastes` with
  the basic land types. Other noncreature subtypes (Food, Gate, Vehicle) still
  match, as the task lists the exceptions.
- A plan step that names a land stops with an error from the simulator, as in
  tasks 2 and 3. `check_deck` does not list it.

## Doubts

The wordings are followed as written, but these read too kindly:

- Everflowing Chalice ("`{C}` for each charge counter") is a mana source even
  when cast for `{0}`. Powerstone Shard is similar.
- A card like Sphinx's Approach or Tragic Lesson draws without any of its
  drawbacks. Discards are reported, other costs are not.
- "When this creature / artifact enters" leaves out Auras, Equipment and
  Vehicles. This errs on the safe side.

## Suggested wordings

Not added; each would need a rule in a task:

- `As an additional cost ... sacrifice` with a draw (Fanatical Offering,
  Eviscerator's Insight): needs a model of what is sacrificed.
- Cycling and landcycling: now invisible, they are in reminder text.
- "Draw three cards, then put two cards from your hand on top" (Brainstorm).
- Sacrifice mana (Skirk Prospector) and "{1}: Add one mana" filters (Shire
  Scarecrow).
- "Untap" effects, so that a support step is not needed to describe the combo.

## Example decks on real data

Snapshot of 2026-12-25, 20,000 games, seed 1.

```
Walls Combo

Best mulligan rule: moderate (keep hands by their lands, look for a combo piece in the first one)
Plan on time: 8.0% (+/- 0.2%, 20000 games)

Plan complete by turn:
  turn 1: 0.0%
  turn 2: 0.0%
  turn 3: 0.2%
  turn 4: 8.0%
  turn 5: 20.8%
  turn 6: 31.4%
  turn 7: 39.8%

Main reasons of failure (share of all games):
  35.9%  no card in hand: Axebane Guardian
  24.3%  no card in hand: Freed from the Real
  17.6%  the mana was spent elsewhere
  7.4%  not enough mana
  3.3%  no card in hand: Valakut Invoker

Simplified:
  Axebane Guardian: makes more than one mana, counted as one
  Overgrown Battlement: makes more than one mana, counted as one
  Saruli Caretaker: needs another untapped creature, assumed to be there
  Winding Way: always chooses creature

Ignored:
  Beastrider Vanguard: wording is not supported
```

```
Moggwarts

Best mulligan rule: aggressive (keep hands by their lands, look for a combo piece in the first two)
Plan on time: 10.9% (+/- 0.2%, 20000 games)

Plan complete by turn:
  turn 1: 0.0%
  turn 2: 0.0%
  turn 3: 0.6%
  turn 4: 3.4%
  turn 5: 12.6%
  turn 6: 19.3%
  turn 7: 26.0%
  turn 8: 32.4%

Main reasons of failure (share of all games):
  24.7%  no card in hand: Skirk Prospector
  20.7%  no card in hand: Putrid Goblin
  17.8%  no card in hand: First Day of Class
  9.7%  the mana was spent elsewhere
  8.2%  no card in hand: Makeshift Munitions or Dark-Dweller Oracle

Simplified:
  Rakdos Carnarium: makes more than one mana, counted as one

Ignored:
  Eviscerator's Insight: wording is not supported
  Fanatical Offering: wording is not supported
  Stormshriek Feral // Flush Out: wording is not supported
  Toxin Analysis: wording is not supported
  Unearth: wording is not supported
```

The numbers are lower bounds. Walls ignores Quirion Ranger, the mana of Wall of
Roots and Shire Scarecrow and the discount of Sunscape Familiar. Moggwarts
ignores Unearth, the additional-cost draw spells and the mana of Skirk
Prospector.

## Speed

On one core (Windows 11, Python 3.12) both example decks run at about 5,000
games per second with the moderate rule. The target is 3,000.
