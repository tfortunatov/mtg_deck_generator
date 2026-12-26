# MTG deck generator: architecture for review

25 Dec 2026

## In short

The system builds a Magic: The Gathering deck from two independent parts: a neural network proposes cards and a win plan, and deterministic code computes how realistic the plan is. If the check fails, the network gets the reason and changes the cards.

- This is an architecture draft: there is no code yet. The goal of the MVP is to learn whether such a generator can build decks that are playable in practice.
- First version: Pauper, known combos, roles from Scryfall tags and a check with mulligans. The LLM proposes the core and the support cards, an algorithm picks the quantities.
- There are only 171 known combo variants for Pauper, so an algorithm can try all of them without an LLM. This is the main baseline: the LLM has to produce a better result.
- Among the open projects studied there is no complete counterpart. The closest ones are mtg-skills and Deep MTG 2.
- The main risk: a check that confidently praises bad decks.

Marks in the text show what a statement rests on:

- **\[code\]** read in the source code, nothing was run;
- **\[source\]** as told by the project itself or its author;
- **\[calculation\]** computed for this report;
- **\[estimate\]** a judgement that needs checking.

## Requirements and decisions

### Set by the owner

- Input parameters: format, color, creature types, wincon, desired winning turn.
- Card source: Scryfall or Forge. Official formats and ban lists are respected.
- The check is separate from the neural network, deterministic and based on mathematics.
- Building follows a human train of thought: from the win plan to the cards.
- If there is no good deck for the request, the system says so honestly.
- Novelty is not a goal. The task is to study existing solutions and make our own version based on them.
- Non-obvious links between cards from different years are useful. Example: Leveler (2003) exiles the whole library, and Laboratory Maniac (2011) turns an empty library into a win.
- The owner watches the current metagame on their own.
- Start with Pauper and only with combo decks. Aggro and control decks are added later.

A choice of format will appear in later versions. The trial has two steps: first locally, then the selected decks play in a club against live opponents.

### Proposed but not approved

- Take 3–5 decks chosen by the owner for comparison.
- Start with a ready-made LLM rather than an own model.
- Numeric thresholds at which a deck counts as good enough.

## Architecture

The network returns not only a card list but also a turn-by-turn win plan. Without a plan there is nothing to check.

```
Request (color, types, wincon, turn)
   |
   v
Pre-check (code) ---> Impossible
   |
   v
LLM: core, plan, list of support cards
   |        <--- Base: Scryfall + roles + combos
   v
Fitting (code): copy counts, lands
   |   calls the Check inside,
   |   while the result improves
   v
Threshold passed?
   |-- yes -----------> Deck + report
   |-- no ------------> main reason -> LLM
   |-- attempt limit -> Not found
```

### Components

| Component | What it does | Uses an LLM |
| --- | --- | --- |
| Base | Stores dated snapshots: Scryfall cards and tags, known combos | No |
| Pre-check | Before calling the LLM catches an empty pool and a lack of slots in 60 cards | No |
| Generator | Chooses the core, writes the plan and proposes 15–30 support cards by role | Yes |
| Filter | Checks that the proposed cards are legal, fit the color and really have the claimed role | No |
| Fitting | Searches for the best quantities and lands within the list, calling the check at every step | No |
| Check | Computes probabilities, mana and the curve of the whole deck, names the main reason of failure | No |
| Critic | For a combo that is not in the base, looks for why it does not work under the rules | Yes, a separate call |
| Journal | Keeps data versions, attempts, replacements and their effect | No |

### Build order

1. The LLM chooses a core of 2–8 cards and lays out the plan from the winning turn backwards.
2. The LLM proposes a list of support cards: which tutors, card draw, protection and removal go well with the core.
3. The code derives from the plan and card costs how much mana and which colors are needed by each turn.
4. The LLM adds only what cannot be seen from the plan, for example a required land subtype.
5. The algorithm picks quantities and lands while the result improves. For one core this is one run.
6. If the threshold is not passed, the main reason goes to the LLM, and it changes the core, the plan or the support list.

### Rejected options

- **Guarantee a win by turn N.** The card order is random, so the goal is set as a probability threshold.
- **Train an own model right away.** Card databases have no decks, hence no signal of what a good deck is.
- **Trust the roles named by the generator.** It would get past any threshold by renaming cards.
- **Pick support only by tags.** An algorithm does not see that a tutor searches for a different kind of card.
- **Look for links by text similarity.** That finds similar cards, while complementary ones are needed.
- **Treat a combo that is not in the base as a reject.** It gets the status "not confirmed".
- **Filter out combos by searching for words in the text.** A check like "there is an untap or a return" would miss other mechanics. It gives a warning, not a rejection.
- **Treat a tutor as a direct copy of the card.** It spends mana and often a whole turn.
- **Remove creature types from the request.** It is the owner's requirement, and the filter is cheap.
- **Fork mtg-skills.** The code is large and tied to Claude Code. It is easier to take separate parts.

## Data contracts

The generator and the check exchange three structures, so either side can be replaced separately. Field names and thresholds here are drafts.

### Request

```yaml
format: pauper
colors: [G, W]
creature_types:
  elf: {min_share: 0.4}   # share among creatures
wincon: infinite_tokens
win_turn: 5
thresholds:
  plan_probability: 0.35
  min_interaction: 6
```

### Candidate

```yaml
core: [Midnight Guard, Presence of Gond]        # from the LLM
plan:                                           # from the LLM
  - {turn: 3, cast: Midnight Guard}
  - {turn: 4, cast: Presence of Gond}
  - {turn: 5, win: attack_with_tokens}
support:                                        # from the LLM, 15–30 cards
  tutor: [Heliod's Pilgrim]
  selection: [Commune with the Gods]
land_needs: {}       # only special conditions, for example required_subtypes
cards: {Midnight Guard: 4, Presence of Gond: 4} # from the fitting, 60 in total
```

### Report

```yaml
status: failed
combo: confirmed          # confirmed | unconfirmed
critic_notes: []          # the critic's remarks for unconfirmed
main_reason: Presence of Gond rarely arrives by turn 4
needed_roles: [tutor, selection]
log_only:                 # to the journal, not passed to the generator
  plan_probability: 0.16
  mulligan_rule: moderate
  early_play: null        # chance to play a card by turn 2
  stuck_cards: null       # chance to get stuck with uncastable cards
```

If there is no deck, the first version gives one of two answers:

- **Impossible:** the pre-check proved it before calling the LLM. There are only two possible reasons: an empty card pool or a lack of slots.
- **Not found:** the number of attempts, the best result against the threshold and the main reason are stated.

The answer "there is something close", which suggests which condition to relax, needs a separate search and will appear later.

## The check

The check proves the consistency of the plan, but not the strength of the deck against live opponents.

| What we check | Method | Source of card information | Stage |
| --- | --- | --- | --- |
| Legality, color, copy count, types | Hard rules | Scryfall fields | First version |
| The combo is known | Comparison with the base, otherwise "not confirmed" and the critic's remarks | Combo base, texts and rulings | First version |
| The plan can be paid by the required turn | Mana calculation by color with tapped lands and mana creatures | Cost, produced mana | First version |
| The plan is assembled by turn N | Seeded simulation of draws with mulligans, tutors and card selection | Core and support roles | First version |
| Quality of all 60 cards | Curve and castability of every card | Cost, role tags | First version |
| Early action and stuck cards | The same simulation, only logged at first | Cost | First version |
| The combo works under the rules | An engine repeats the actions of the plan | Full mechanics | Right after the generator |
| Winning turn without an opponent | Seeded simulation | Full mechanics | Later |
| Games against given decks | A rules engine with AI | Full mechanics | Later |

### Calculation example

Card A is needed by turn 3, card B by turn 4, each costs three mana. The deck has 60 cards and 17 lands, first turn, mana colors ignored. **\[calculation\]**

| Copies of A + B, with substitutes | No mulligan | With mulligan | With mulligan and 12 mana creatures |
| --- | --- | --- | --- |
| 4 + 4 | 9.2% | 15.7% | 25.6% |
| 8 + 4 | 15.3% | 24.0% | 37.7% |
| 8 + 8 | 24.4% | 36.4% | 55.5% |

Each number comes from 2 million deals. The column without mulligan matches the exact formula. A mana creature costs one mana and gives mana from the next turn.

The mulligan rule here: keep a hand with 2–5 lands (or with one, if there are two mana creatures), and on seven cards also with A or B. No more than two mulligans. The result depends strongly on the rule, so it is recorded in the report.

### Tutors and card selection

The same 4 + 4 deck with mulligan. A tutor costs three mana and finds B. A selection card costs two mana and looks at the top five cards. **\[calculation\]**

| Added | A by turn 3, B by turn 4 | A by turn 4, B by turn 5 |
| --- | --- | --- |
| Nothing | 15.7% | 21.6% |
| 4 tutors | 15.6% | 29.9% |
| 4 selection cards | 20.0% | 29.0% |
| 4 tutors and 4 selection cards | 19.8% | 36.7% |
| 4 tutors, 4 selection cards and 12 mana creatures | 37.0% | 53.5% |
| For comparison: 8 + 8 direct copies | 36.4% | 46.7% |

A three-mana tutor does not help a turn 4 plan: without acceleration there is no time to cast it. Here a seven-card hand is kept with A, B or a selection card. If hands with only a tutor are kept too, the chance drops to 14.5%: the mulligan rule has to consider whether a card will have time to work.

### How the simulator plays

On every turn the rules are applied in order:

1. Play a land. Play a tapped land when it does not get in the way of rules 2–5.
2. A plan card needed by this turn or earlier, if there is enough mana.
3. On turns 1–2 a cheap mana creature.
4. If a part of the core is missing, the cheapest way to find it.
5. The next plan card ahead of time, if mana is left.

The simulator is accepted if on 20 hand-analyzed deals the outcome matches a player's decision in at least 18.

### Rules of the check

- All thresholds apply at once. Otherwise the system will improve one number and sacrifice, for example, protection.
- The mulligan rule is derived from the plan: we keep a hand with working mana and at least one plan card or a way to find it.
- Every deck is computed under two mulligan rules, moderate and aggressive. The threshold applies to one, chosen in advance.
- The probability threshold is set separately for each winning turn.
- The generator gets only the main reason and the needed roles. The other numbers go to the journal.
- A card without a tag is not considered useless: tags are incomplete.
- The same data and seed always give the same result.

## Existing solutions

Parts of the scheme already exist in various projects. The review is not exhaustive: ten open generators and analyzers and three rules engines.

### Generators and analyzers

| Project | Strengths | Weaknesses | License |
| --- | --- | --- | --- |
| [mtg-skills](https://github.com/dan-blanchard/mtg-skills) | An LLM builds 60-card decks. Code checks legality, mana and combos, computes color shortage exactly **\[code\]** | No Pauper for decks. The simulator does not compute the winning turn, and turning its result into replacements automatically is forbidden **\[code\]** | 0BSD |
| [Deep MTG 2](https://github.com/GilesStrong/deep_mtg_2) | An LLM builds Standard decks step by step from a description, then labels card roles and looks for replacements **\[source\]** | A mathematical check is not mentioned in the README **\[source\]** | Not checked |
| [commander-ai-lab](https://github.com/KoalaTrapLord/commander-ai-lab) | Results of Forge games and fast simulations influence the next deck **\[source\]** | Commander only. The fast simulator has no stack and no instants, no results published **\[source\]** | Not named on the page |
| [perfect-deck](https://github.com/pismy/perfect-deck) | Quickly plays games without an opponent and compares deck versions **\[source\]** | Game and mulligan logic has to be programmed for each deck **\[source\]** | Apache 2.0 |
| [MTG-Deck-Builder](https://github.com/axelkpesto/MTG-Deck-Builder) | Own graph neural network and role limits **\[code\]** | Commander only, the only input is the commander, play is not checked **\[code\]** | MIT |
| [MTGDeckBuilder](https://github.com/Mammal4963/MTGDeckBuilder) | Color and theme are given, every card is explained **\[code\]** | No neural network and no probability calculation, cards only from one's own collection **\[code\]** | No license file |
| [mtg-synergy-graph](https://github.com/gofrolist/mtg-synergy-graph) | Card links from Forge scripts **\[code\]** | Commander only. For granted abilities it stores only the name, so some loops are not visible **\[code\]** | GPL-3.0 |
| [RyanSaxe/mtg](https://github.com/RyanSaxe/mtg) | Step-by-step building by a neural network **\[code\]** | Draft only, the model copies human decisions **\[code\]** | Apache 2.0 |
| [Manafoundry](https://github.com/20q2/mtg-commander-deck-generator) | Roles, curve and Commander themes **\[source\]** | Relies on popularity, combos and simulation are not mentioned **\[source\]** | Not checked |
| [mtg\_ai\_deck\_builder](https://github.com/georgejieh/mtg_ai_deck_builder) | Analysis of Standard archetypes and metagame **\[source\]** | Work in progress, mostly analysis scripts are described **\[source\]** | Not checked |

### Rules engines

|  | [phase-rs](https://github.com/phase-rs/phase) | [XMage](https://github.com/magefree/mage) | [Forge](https://github.com/Card-Forge/forge) |
| --- | --- | --- | --- |
| Cards | 34,300+, mechanics are parsed from the text automatically **\[source\]** | 32,000+ **\[source\]**, each described by code **\[code\]** | A script for every card **\[code\]** |
| Pauper | [95% of cards](https://data.phase-rs.dev/badges/format-pauper.json) **\[source\]** | Share not checked | Share not checked |
| Replaying a plan as a scenario | Yes, the `scenario` module **\[code\]** | Yes, the methods `castSpell`, `activateAbility`, `assertPermanentCount` **\[code\]** | Not checked |
| Loop detection | Yes **\[code\]** | Not found, the search was not deep | Not checked |
| Games with AI | Yes, through mtg-skills without graphics **\[code\]** | Yes, running without graphics not checked **\[source\]** | Yes, without graphics **\[source\]** |
| Weak point | A young project, accuracy not independently checked | Speed not checked | Some combo cards are marked as unfit for AI decks, for example Ghostly Flicker **\[code\]** |
| License | MIT | MIT | GPL-3.0 |

### What phase-rs can already do

- **Confirms loops.** It compares the game state before and after a cycle and names the resource that grows. **\[code\]**
- **Is checked on known combos.** The test set has about 70 rows, among them Midnight Guard + Presence of Gond. **\[code\]**
- **Finds candidate pairs.** From card descriptions it finds pairs that can form a loop. This is a ready starting point for finding non-obvious links. **\[code\]**

The limits are stated in the code itself: the pair search does not see one-shot wins such as Thassa’s Oracle + Demonic Consultation, and the absence of a candidate does not mean there is no combo. We did not run the program.

### Combo base

[Commander Spellbook](https://commanderspellbook.com/metrics/) has 171 combo variants for Pauper against 132,914 for Commander. **\[source\]** Two consequences follow:

- in the first version all known combos can be tried and a deck fitted for each;
- the "not confirmed" status will be frequent as soon as the LLM goes beyond the base.

### Card roles

Roles are taken from [Scryfall tags](https://scryfall.com/docs/api/tags): the file is updated daily and linked to cards by `oracle_id`. **\[source\]**

- Tags are set by the community, so gaps and changes are inevitable.
- The file has only direct labels, the tag hierarchy has to be expanded by ourselves.
- Cards without tags are covered by rules over the text and Scryfall fields, and the rest is labeled by an LLM with the answer saved.
- A sample and the cards that got into final decks are checked manually.

### Why a ready-made LLM

In the [Farseek comparison](https://farseek.ai/blog/best-ai-for-mtg-deck-building), 35 of 50 cards proposed by general chatbots and Farseek itself fit, and 11 of 80 by specialized MTG tools. **\[source\]** The evidence is weak: two Commander decks, one run for each, and the author was also rating their own product.

### What we take and what we write

- **Take:** Scryfall cards and tags, known combos from Commander Spellbook, the mtg-skills approach to color calculation, loop checking from phase-rs.
- **Study before freezing the contracts:** how commander-ai-lab passes simulation results to the LLM, how perfect-deck computes games, how Deep MTG 2 builds a deck.
- **Write:** a request with parameters, a turn-by-turn plan, a check with mulligans and tutors, card fitting, the correction loop, an honest refusal.

## Order of work

The check is built before the generator: if it cannot tell good decks from bad ones, there is nothing to improve against.

1. **Data.** The Pauper pool from Scryfall, role tags, rules for cards without tags, combos from Commander Spellbook. Done when the share of cards with roles is measured and a sample of 50–100 cards is checked manually.
2. **Reference decks.** 10–12 working combo decks of different archetypes, 1–2 lists for each, and 25–30 deliberately broken versions. Thresholds are checked in turns: one archetype is set aside, tuning goes on the rest.
3. **The check.** Done when the set-aside working decks pass, the broken ones do not, and an LLM with the task "build a bad deck that passes" fails.
4. **Search without an LLM.** The fitting builds a deck for every known combo that fits the request. This is the baseline for the next step.
5. **Generator and correction loop.** Five requests on known combos check the quality of support. Five more on combos hidden from the base check the search for card packages. The search, an LLM without corrections, an LLM with picking by tags and an LLM with a support list are compared under one time limit. Cost and the number of checks are recorded alongside.
6. **Rules engine.** First phase-rs is checked on 10 working and 10 "almost" combos. One false confirmation strips it of the judge role. Even a clean result allows up to 26% errors, so combos from final decks are also repeated in XMage.
7. **Trial in the club.** Three decks by the scheme below.
8. **After the MVP.** Links between sets, other deck types, the "there is something close" answer, mass games, other formats.

### Trial in the club

The club tests not only the deck but also the check itself. So the three decks look at different things:

- **high score, known combo:** whether the calculation matches live games;
- **high score, little protection:** how often an opponent breaks the plan;
- **slightly below the threshold:** whether the threshold is chosen correctly.

The pilot sees the decks but does not know their scores until the end of the evening.

After each game the following is recorded:

- whether the plan came together and on which turn;
- how many mulligans there were;
- reason for the loss: mana, cards did not arrive, the opponent interfered, not enough power;
- cards that sat in hand doing nothing.

Over 20 games the win rate error is about ±22 pp, so an evening in the club does not prove the strength of a deck. But the journal shows what the check did not account for. Arena is not suitable for the trial: it has a different format, Historic Pauper, and smoothed starting hands in best-of-one games.

## Risks

The most dangerous errors here are invisible: the system produces a bad deck with convincing numbers.

| Risk | Why it is possible | How to detect |
| --- | --- | --- |
| The check praises weak decks | Consistency of a plan is not strength | Reference decks with hard bad examples |
| The system adapts to the metrics | Only what is measured is optimized | A closed set of decks and a deliberate attempt to fool the check |
| A wrong plan is claimed | The check computes only the named plan | Comparison with the combo base, later a replay in the engine |
| The combo is made up | The "not confirmed" status also lets LLM errors through | Show the status to the user, later check with an engine |
| Errors and gaps in roles | Tags are set by the community | Share of cards with tags and a manual sample |
| The mulligan rule distorts the chance | Different rules give different results | Compute one deck under several rules |
| The model recalls rather than finds | Known decks are in its training data | A test on invented cards or sets newer than the model's training |
| Games understate the strength of combos | AI plays complex plans badly | Do not treat the AI win rate as the main score |
| Forge license | GPL-3.0 may affect a distributed application | Run as a separate program, ask a lawyer before publishing |
| Thresholds are fitted to the references | There are few strong decks: success on 4 of 4 set-aside ones guarantees only about 47% | Set aside each archetype in turn and treat the thresholds as preliminary |
| The LLM is not needed for known combos | There are only 171, a search handles them by itself | Comparison at stage 5 |

### What is not checked

- The share of Pauper cards with role tags.
- How many of the 171 Pauper combos lead to a win and not only to an infinite resource.
- How phase-rs works in practice: the code was read but not run. The meaning of the 95% figure is not clear either.
- The speed of XMage and running it without graphics.
- The code of Deep MTG 2, perfect-deck and mtg\_ai\_deck\_builder: only the READMEs were read.
- Terms of use of sites with decklists.
- The thresholds of 35% and 6 interaction cards: these are examples, not derived values.

## Code acceptance

The architecture is frozen for the MVP. It may be changed if code or a calculation showed an error. Each module is accepted by five rules:

1. **Repeatability.** The same data, request and seed give a byte-identical result.
2. **Exact mathematics.** Without mulligan the simulator matches the formula within 0.2 pp on a million deals.
3. **Unbreakable rules.** Every produced deck is legal, has exactly 60 cards, and respects colors, types and copy counts. Impossible requests are rejected without calling the LLM.
4. **Closed tests.** The implementer does not see some of the examples before acceptance.
5. **One command.** Tests and the stage 5 comparison run with one command.

The implementer does not change the tests. If a test seems wrong, they write why, and the reviewer decides.
