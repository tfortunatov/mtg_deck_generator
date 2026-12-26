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
