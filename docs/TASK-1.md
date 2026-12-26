# Task 1. Data loading

You are writing the first module of an MTG deck generator: loading Pauper cards, roles and known combos. The overall architecture is in `ARCHITECTURE.md`, it is frozen. This file takes precedence if they differ.

**Done when** `python -m pytest` passes completely and the commands from the "Commands" section work on real data.

## Rules

- Do not change `tests/`. If a test seems wrong, write why in `NOTES.md` and leave it red.
- Do not fit the code to the tests: the reviewer will run others that are not here. Everything they check is described below.
- Do not do what is not here: probabilities, fitting, LLM, database, web interface.
- Python 3.11+. Of libraries only `ijson` and `pytest`, the rest from the standard distribution.
- If real data differs from the description, do not guess. Stop the build with a clear error and record the difference in `NOTES.md`.

## Files

```
deckgen/cards.py      normalize_card(raw: dict) -> dict
deckgen/roles.py      rule_roles(card: dict) -> set[str], work with tags
deckgen/build.py      build(raw_dir, out_dir, roles_path) -> dict (this is also report.json)
deckgen/snapshot.py   load_snapshot(out_dir) -> Snapshot
deckgen/download.py   download(raw_dir, fetch=...) -> None
deckgen/__main__.py   commands
config/roles.toml     already done, the code only reads it
```

## Commands

```
python -m deckgen download --raw data/raw
python -m deckgen build --raw data/raw --out data/snapshot
python -m deckgen tags --raw data/raw untap
```

The third one searches for a substring in the `slug`, `label` and `aliases` of tags. It prints slug, label and the number of Pauper cards including child tags, from larger to smaller. The names in `roles.toml` will be corrected from its output.

## 1. Download

1. Request `https://api.scryfall.com/bulk-data`. In `data[]` find the entries with `type` equal to `oracle_cards` and `oracle_tags`, take `jsonl_download_uri` and `updated_at`. The links contain a date, so do not write them into the code. A needed entry is absent: `ValueError` with its name.
2. Download both files and `https://json.commanderspellbook.com/variants.json.gz`.
3. Save as `oracle_cards.jsonl.gz`, `oracle_tags.jsonl.gz`, `variants.json.gz`, do not change the bytes.
4. Write `sources.json` last: for every file `url`, `updated_at` (`null` for combos) and `sha256`. Delete the old `sources.json` before starting. Its presence means the download is finished.

`fetch(url) -> bytes` is replaced in tests. The real version sends the headers `User-Agent: deckgen/0.1` and `Accept: application/json;q=0.9,*/*;q=0.8`: without them Scryfall answers with an error.

## 2. Source format

**Cards and tags:** gzip, one JSON object per line. The body may also come without gzip, so look at the first two bytes (`1f 8b`), not at the file name. The same for combos.

**Card:** `oracle_id`, `name`, `layout`, `mana_cost`, `cmc`, `type_line`, `oracle_text`, `colors`, `color_identity`, `keywords`, `produced_mana`, `legalities.pauper` (`legal`, `not_legal`, `banned`, `restricted`), `card_faces`. For double-faced cards `mana_cost`, `oracle_text` and `colors` exist only inside `card_faces`. A `layout: reversible_card` has no common `oracle_id`, it is on the faces; `type_line` and `cmc` may also be only there.

**Tag:** `id`, `slug`, `label`, `aliases`, `parent_ids`, `child_ids`, `taggings[]` with the fields `oracle_id` and `weight` (`weak`, `median`, `strong`, `very_strong`). Any of the lists may be `null`, as may `oracle_id` inside `taggings`.

**Combos:** one object `{timestamp, version, variants: [...], aliases: [...]}`. An example of a `variants` element is in `tests/conftest.py`, the function `variant`. The file contains more than a hundred thousand combos, so read it as a stream with `ijson.items(f, "variants.item", use_float=True)`. Memory of the whole build is no more than 500 MB on 120 thousand combos.

## 3. Cards

Only cards with `legalities.pauper == "legal"` go into the pool. If one `oracle_id` occurs twice, a normal card beats a `reversible_card`.

`normalize_card` returns:

| Field | Value |
| --- | --- |
| `oracle_id`, `name`, `layout`, `color_identity` | as in the source |
| `faces` | always a list, at least one face: `name`, `mana_cost`, `type_line`, `oracle_text` |
| `mana_cost` | of the front face |
| `mana_value` | `cmc` as an integer |
| `colors` | the top field, and if it is absent, the colors of the front face |
| `supertypes`, `types`, `subtypes` | parsed from the `type_line` of the front face, separator ` — ` |
| `keywords` | sorted |
| `all_creature_types` | `true` if there is the Changeling keyword |
| `is_land` | the front face is a land |
| `produced_mana` | as in the source, `[]` without the field |
| `enters_tapped` | for a land `always`, `conditional` or `never`, for the rest `null` |
| `max_copies` | 4; `null` for basic lands and «any number of cards named»; a number for «up to seven cards named» |

`conditional` means that the sentence about entering tapped has `unless` or `if`. A required field is absent: `ValueError` with the names of the field and the card.

## 4. Roles

Roles and their tags are listed in `config/roles.toml`.

**Tags.** A card gets a role if it carries any tag from `include` or any of its descendants. Parent tags are often empty, the cards hang on child tags.

- A link counts if it is stated on at least one side: in `parent_ids` or in `child_ids`.
- Branches from `exclude` are cut out entirely, with their descendants, even if there is another path to a descendant. Tags are cut out, not cards: a card with the tags `tutor-land` and `tutor-creature` stays a tutor.
- A name is looked up among `slug`, then among `aliases`. An unknown name goes to the report, the build continues.
- Cycles and links to non-existent tags break nothing.

**Text rules.** `rule_roles` looks at all faces of the card. Before searching, remove the text in parentheses: those are reminders, not abilities. The card's name in its text means the same as «this creature».

| Role | When it is assigned | When not |
| --- | --- | --- |
| `mana_creature` | a creature, not a land, an ability with `{T}` in the cost gives mana | mana only for a sacrifice |
| `mana_rock` | the same for an artifact that is not a creature | |
| `ramp` | searches the library for a land and puts it onto the battlefield | the land goes to hand |
| `tutor` | searches the library for a non-land, or has the Transmute keyword | searches only for a land, including by type name: «a Forest card», «a Plains or Island card» |
| `selection` | looks at or reveals two or more top cards of your library; scry; surveil | looks at one card |
| `draw` | you draw cards | «whenever you draw a card», the opponent draws |
| `removal` | destroys or exiles another player's permanent, deals damage to a creature or any target, gives a creature −X/−X | the target is «you control», a card in a graveyard |
| `counterspell` | «counter target … spell» or «ability» | |
| `protection` | gives your creature or permanent hexproof, shroud, indestructible, protection from | |
| `sacrifice_outlet` | the cost of an ability includes sacrificing another creature, permanent or artifact | sacrifices only itself; triggers on someone else's sacrifice |
| `recursion` | returns a card from your graveyard to hand or to the battlefield | returns an exiled card |
| `untap` | untaps itself, a target or a group | «doesn't untap» |

**Combination.** Roles from tags are always assigned. A rule with `rule = "always"` adds the role to any card. A `"fallback"` rule applies only if tags gave the card no role at all.

A role entry: `{"role", "source": "tag" | "rule", "weight", "tags"}`. For tags `weight` is the strongest of those found, `tags` are the sorted `slug`s the card hangs on directly. For rules `weight` is `null`, `tags` is empty. Roles are sorted by name. An unfamiliar `weight` counts as weaker than all and goes to the report.

## 5. Combos

The checks go in order, there is one drop reason, the first that applies:

1. `status`: the status is not `OK`.
2. `not_pauper`: `legalities.pauper` is false. If the key itself is absent, this is a `ValueError`, not a drop.
3. `commander_only`: any element of `uses` or `requires` has `mustBeCommander`, or its only zone is `C`.
4. `card_not_in_pool`: a card from `uses` is not in our pool by `oracleId`.

Record fields: `id`, `cards` (`oracle_id`, `name`, `quantity`, `zones`), `templates` (`name`, `scryfall_query`, `quantity`, `zones`), `results`, `complete`, `identity`, `mana_needed`, `mana_value_needed`, `easy_prerequisites`, `notable_prerequisites`, `description`, `popularity`.

`templates` are taken from `requires`: this is "any card of such a kind", not a specific one. `complete` is true only if there are no templates.

## 6. Build result

- `cards.jsonl`, sorted by `oracle_id`; the field `roles` is added to the card.
- `combos.jsonl`, sorted by `id`.
- `manifest.json`: schema version (1), the contents of `sources.json`, sha256 of the roles file.
- `report.json` in this form:

```
cards:  input, pool, banned [names]
roles:  by_tag                cards with at least one role from a tag
        by_rule_only          cards where all roles are from rules
        nonland_without_role  nonlands without roles
        per_role              {role: number of cards}
        tag_vs_rule           {role: {both, tag_only, rule_only}}
                              only for cards that have a role from a tag
        unknown_slugs, unknown_weights
combos: input, kept, complete, cards_not_in_pool [names]
        dropped {status, not_pauper, commander_only, card_not_in_pool}
```

- `report.md`: the same for a human, in English, with percentages.
- `review_sample.csv`: up to 100 cards for manual review. 50 with a role from a tag, 25 from rules only, 25 nonlands without a role; if a group is short, there are simply fewer rows. The choice is random with a constant seed. Columns: `name`, `type_line`, `text`, `roles`, `sources`, `correct`, `comment`; the last two are empty. Encoding `utf-8-sig`, so that the file opens in Excel.

General requirements:

- The same input files give a byte-identical result on any machine. There is no run time in the files. The order of lines in a source does not matter.
- Before starting, the `sha256` values from `sources.json` are verified. No match or no file: `ValueError` with the file name.
- The build goes into a temporary folder and is renamed at the end. After an error the previous snapshot is intact and there is no new folder.

## 7. Reading a snapshot

`load_snapshot(path)` gives an object with the fields `cards` (`oracle_id` → card) and `combos` (a list), and the method `find_card(name)`. The search is case-insensitive. It finds a card by its full name and by the name of the front face, the full name takes precedence. Not found: `None`.

## What to hand in

The whole project as an archive or a GitHub link, together with `NOTES.md` and the folder `data/snapshot`. In `NOTES.md` write what you decided yourself, where you had doubts and how real data differed from the description.
