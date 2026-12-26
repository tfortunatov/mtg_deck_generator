# MTG deck generator

An early-stage generator of Magic: The Gathering combo decks for the Pauper
format. The planned design has a language model propose cards and a win plan,
and deterministic code check how realistic that plan is.

## Status

Module 1, data loading, builds a snapshot of the Pauper card pool, card roles
and known combos. Module 2, `deckgen.sim`, is a goldfish simulator that tells
how often a combo plan is ready on time. A plan step can name cards that replace
each other, depend on some earlier steps only, and make mana unlimited. The
`goldfish` command turns the real cards of a deck list into simplified ones and
reports how often its plan works. It never overestimates: a card it cannot read
does nothing and is listed as ignored. Deck fitting and the model are not
written yet.

The tasks and the architecture are in [docs/](docs/). Decisions,
results on real data and open doubts are in [NOTES.md](NOTES.md).

## Setup

Python 3.11 or newer.

```
python -m pip install -r requirements.txt
python -m pytest
```

## Commands

```
python -m deckgen download --raw data/raw
python -m deckgen build --raw data/raw --out data/snapshot
python -m deckgen tags --raw data/raw untap
python -m deckgen goldfish tests/decks/walls.toml --snapshot data/snapshot [--games 20000] [--seed 1] [--json]
```

- `download` fetches the Scryfall bulk files and the Commander Spellbook combos.
- `build` writes the snapshot: `cards.jsonl`, `combos.jsonl`, `manifest.json`,
  `report.json`, `report.md` and `review_sample.csv`. The same input files give
  byte-identical output.
- `tags` searches tag names and aliases and counts the Pauper cards under each.
- `goldfish` reads a deck file with a plan (examples in `tests/decks/`, format in
  [docs/TASK-4.md](docs/TASK-4.md)) and prints the best mulligan rule, the chance
  by turn, the main reasons of failure and what was simplified or ignored. It
  exits with 1 if the deck has problems.

Downloaded data and snapshots stay local: `data/` is not committed.

## Data sources

- [Scryfall](https://scryfall.com/): cards and community card tags
  ([bulk data](https://scryfall.com/docs/api/bulk-data)).
- [Commander Spellbook](https://commanderspellbook.com/): known combos.

## Legal

This is an unofficial fan project. It is not endorsed by Wizards of the Coast.

MTG deck generator is unofficial Fan Content permitted under the
[Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy).
Not approved/endorsed by Wizards. Portions of the materials used are property
of Wizards of the Coast. ©Wizards of the Coast LLC.

The code is under the [MIT License](LICENSE). The license does not cover card
data or other material owned by Wizards of the Coast or the data sources.
