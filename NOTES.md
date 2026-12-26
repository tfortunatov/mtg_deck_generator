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
