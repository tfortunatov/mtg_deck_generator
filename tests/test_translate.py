"""Real cards become simulator cards. The card texts are in card_sample.jsonl. Do not edit."""
from pathlib import Path

import pytest

from deckgen.sim import SimCard, Step, run_game
from deckgen.sim.translate import translate
from deckgen.snapshot import load_snapshot

SAMPLE = Path(__file__).with_name("card_sample.jsonl")
BASE = {"Forest": 8, "Island": 4, "Swamp": 4, "Goblin Matron": 1, "Putrid Goblin": 4, "Skirk Prospector": 4,
        "Presence of Gond": 4, "Midnight Guard": 4, "Freed from the Real": 2, "Lightning Bolt": 4, "Mind Stone": 1}
PLAN = (Step(3, ("Putrid Goblin",)), Step(4, ("Presence of Gond", "Freed from the Real")))


@pytest.fixture(scope="module")
def snapshot(tmp_path_factory):
    d = tmp_path_factory.mktemp("sample")
    (d / "cards.jsonl").write_bytes(SAMPLE.read_bytes())
    (d / "combos.jsonl").write_text("", encoding="utf-8")
    return load_snapshot(d)


@pytest.fixture(scope="module")
def one(snapshot):
    """Translate one card inside a small deck and return (SimCard, Translation)."""
    def run(name, extra=None, plan=PLAN, **kw):
        t = translate({**BASE, name: 1, **(extra or {})}, plan, snapshot, **kw)
        full = snapshot.find_card(name)["name"]
        return next(c for c in t.deck if c.name == full), t
    return run


# ----------------------------------------------------------------------- lands

@pytest.mark.parametrize("name,colors,tapped", [
    ("Forest", "G", False), ("Vault of Whispers", "B", False), ("Bojuka Bog", "B", True),
    ("Drossforge Bridge", "BR", True), ("Rakdos Carnarium", "BR", True), ("Ash Barrens", "C", False),
    ("Radiant Fountain", "C", False),
    ("Unknown Shores", "C", False),      # the colored ability costs mana, so it does not count
    ("Evolving Wilds", "UBG", True),     # any basic land of this deck
    ("Twisted Landscape", "BG", True),   # Swamp, Mountain or Forest; this deck has no Mountain
])
def test_lands(one, name, colors, tapped):
    card, _ = one(name)
    assert card == SimCard(name, "land", colors=colors, tapped=tapped)


def test_land_that_finds_nothing_uses_its_own_mana(snapshot):
    deck = {"Island": 10, "Twisted Landscape": 1, "Midnight Guard": 4}
    t = translate(deck, (Step(3, "Midnight Guard"),), snapshot)
    assert SimCard("Twisted Landscape", "land", colors="C") in t.deck


def test_chosen_color_is_the_one_the_deck_needs_most(one):
    # Colored symbols of the nonland cards: red 9, white 4, black 4, green 4, blue 2.
    card, _ = one("Thriving Heath")
    assert card.colors == "WR" and card.tapped


def test_land_without_usable_mana_is_reported(one):
    card, t = one("Command Tower")
    assert card.kind == "blank" and "Command Tower" in t.ignored


def test_notes_on_lands(one):
    assert "Rakdos Carnarium" in one("Rakdos Carnarium")[1].approximated      # makes two mana, counted as one
    assert "Evolving Wilds" in one("Evolving Wilds")[1].approximated
    assert "Vault of Whispers" not in one("Vault of Whispers")[1].approximated


# -------------------------------------------------------------- mana creatures

@pytest.mark.parametrize("name,cost,colors", [
    ("Llanowar Elves", "{G}", "G"), ("Overgrown Battlement", "{1}{G}", "G"), ("Priest of Titania", "{1}{G}", "G"),
    ("Axebane Guardian", "{2}{G}", "WUBRG"), ("Mind Stone", "{2}", "C"),
])
def test_mana_creatures(one, name, cost, colors):
    assert one(name)[0] == SimCard(name, "mana_creature", cost=cost, colors=colors)


@pytest.mark.parametrize("name", ["Wall of Roots", "Lotus Petal", "Skirk Prospector", "Birchlore Rangers"])
def test_other_mana_is_ignored_and_reported(one, name):
    plan = (Step(3, "Midnight Guard"),)
    card, t = one(name, plan=plan)
    assert card.kind == "blank" and name in t.ignored


def test_creature_that_taps_another_one_needs_company(one):
    few, t = one("Saruli Caretaker")                                     # 13 other creatures
    assert few.kind == "blank" and "Saruli Caretaker" in t.ignored
    many, t = one("Saruli Caretaker", {"Grizzly Bears": 2})              # 15 other creatures
    assert many == SimCard("Saruli Caretaker", "mana_creature", cost="{G}", colors="WUBRG")
    assert "Saruli Caretaker" in t.approximated


# ------------------------------------------------------------------ plan cards

def test_plan_cards_are_core(snapshot):
    t = translate(BASE, PLAN, snapshot)
    kinds = t.kinds
    assert kinds["Putrid Goblin"] == kinds["Presence of Gond"] == kinds["Freed from the Real"] == "core"
    assert kinds["Midnight Guard"] == "blank" and "Midnight Guard" not in t.ignored
    assert SimCard("Presence of Gond", "core", cost="{2}{G}") in t.deck and len(t.deck) == sum(BASE.values())


def test_plan_card_that_makes_mana_keeps_its_colors(one):
    plan = (Step(3, "Axebane Guardian"), Step(4, "Freed from the Real", wait=True, unlimited=True))
    card, _ = one("Axebane Guardian", plan=plan)
    assert card == SimCard("Axebane Guardian", "core", cost="{2}{G}", colors="WUBRG")


def test_core_card_with_colors_makes_mana_from_the_next_turn():
    forest = SimCard("Forest", "land", colors="G")
    axe = SimCard("Axe", "core", cost="{2}{G}", colors="WUBRG")
    freed = SimCard("Freed", "core", cost="{2}{U}")
    order = [forest] * 4 + [axe, freed] + [SimCard("X", "blank")] * 54
    r = run_game([order], (Step(3, "Axe"), Step(4, "Freed")))
    assert r.on_time and r.completed_turn == 4                           # blue comes only from Axe


def test_support_step_keeps_the_natural_kind(one):
    plan = (Step(2, ("Overgrown Battlement", "Tuktuk Rubblefort")), Step(4, "Presence of Gond"))
    extra = {"Tuktuk Rubblefort": 1}
    _, t = one("Overgrown Battlement", extra, plan=plan, support=(0,))
    assert t.kinds["Overgrown Battlement"] == "mana_creature" and t.kinds["Tuktuk Rubblefort"] == "core"
    _, t = one("Overgrown Battlement", extra, plan=plan)
    assert t.kinds["Overgrown Battlement"] == "core"


def test_names_are_resolved(snapshot):
    t = translate({"forest": 5, "Forest": 5, "midnight guard": 4}, (Step(3, "MIDNIGHT GUARD"),), snapshot)
    assert t.kinds == {"Forest": "land", "Midnight Guard": "core"} and len(t.deck) == 14
    assert t.plan == (Step(3, "Midnight Guard"),)


def test_unknown_card_is_an_error(snapshot):
    with pytest.raises(ValueError, match="Blorbo"):
        translate({"Forest": 10, "Blorbo": 1, "Midnight Guard": 4}, (Step(3, "Midnight Guard"),), snapshot)


# --------------------------------------------------------------------- tutors

@pytest.mark.parametrize("name,cost,finds", [
    ("Goblin Matron", "{2}{R}", {"Goblin Matron", "Putrid Goblin", "Skirk Prospector"}),
    ("Heliod's Pilgrim", "{2}{W}", {"Presence of Gond", "Freed from the Real"}),
    # Transmute: its own cost, and cards with the same mana value.
    ("Drift of Phantasms", "{1}{U}{U}", {"Drift of Phantasms", "Goblin Matron", "Presence of Gond", "Midnight Guard",
                                        "Freed from the Real"}),
    ("Shred Memory", "{1}{B}{B}", {"Shred Memory", "Putrid Goblin", "Mind Stone"}),
])
def test_tutors(one, name, cost, finds):
    assert one(name)[0] == SimCard(name, "tutor", cost=cost, finds=frozenset(finds))


@pytest.mark.parametrize("name,plan_card,expected", [
    ("Trinket Mage", "Mind Stone", "blank"), ("Merchant Scroll", "Lightning Bolt", "blank"),
    ("Merchant Scroll", "Inside Out", "tutor"), ("Shield-Wall Sentinel", "Axebane Guardian", "tutor"),
    ("Shield-Wall Sentinel", "Midnight Guard", "blank"),
])
def test_filters(one, name, plan_card, expected):
    card, t = one(name, {plan_card: 4}, plan=(Step(4, plan_card),))
    assert card.kind == expected and (name in t.ignored) == (expected == "blank")


@pytest.mark.parametrize("name", ["Land Grant", "Generous Ent", "Squadron Hawk"])
def test_searches_that_do_not_help_the_plan(one, name):
    assert one(name)[0].kind == "blank"


# ------------------------------------------------------------------ selection

CREATURES = {"Goblin Matron", "Putrid Goblin", "Skirk Prospector", "Midnight Guard"}
ENCHANTMENTS = {"Presence of Gond", "Freed from the Real"}
LANDS = {"Forest", "Island", "Swamp"}


@pytest.mark.parametrize("name,cost,looks,takes,draws,finds", [
    ("Impulse", "{1}{U}", 4, 1, 0, None),
    ("Ponder", "{U}", 3, 1, 0, None),
    ("Preordain", "{U}", 3, 1, 0, None),                                  # scry 2, then one card
    ("Read the Bones", "{2}{B}", 4, 2, 0, None),
    ("Commune with the Gods", "{1}{G}", 5, 1, 0, CREATURES | ENCHANTMENTS),
    ("Scout the Borders", "{2}{G}", 5, 1, 0, CREATURES | LANDS),
    ("Relentless Pursuit", "{2}{G}", 4, 2, 0, CREATURES | LANDS),
    ("Lead the Stampede", "{2}{G}", 5, 5, 0, CREATURES),
    ("Winding Way", "{1}{G}", 4, 4, 0, CREATURES),
    ("Night's Whisper", "{1}{B}", 0, 1, 2, ()), ("Sign in Blood", "{B}{B}", 0, 1, 2, ()),
    ("Faithless Looting", "{R}", 0, 1, 2, ()), ("Deep Analysis", "{3}{U}", 0, 1, 2, ()),
    ("Mulldrifter", "{4}{U}", 0, 1, 2, ()), ("Elvish Visionary", "{1}{G}", 0, 1, 1, ()),
    ("Ichor Wellspring", "{2}", 0, 1, 1, ()),
])
def test_selection(one, name, cost, looks, takes, draws, finds):
    expected = SimCard(name, "selection", cost=cost, looks=looks, takes=takes, draws=draws,
                       finds=None if finds is None else frozenset(finds))
    assert one(name)[0] == expected


@pytest.mark.parametrize("name", ["Relentless Pursuit", "Winding Way", "Faithless Looting", "Read the Bones"])
def test_simplified_selection_is_reported(one, name):
    assert name in one(name)[1].approximated


@pytest.mark.parametrize("name", [
    "Fanatical Offering",        # additional cost
    "Unearth", "Crimson Wisps",  # need a target
    "Magma Jet", "Brainstorm",   # wordings that are not in the list
])
def test_cards_the_model_does_not_understand(one, name):
    card, t = one(name)
    assert card.kind == "blank" and name in t.ignored


@pytest.mark.parametrize("name", ["Grizzly Bears", "Lightning Bolt", "Tireless Tribe", "Makeshift Munitions"])
def test_ordinary_cards_are_not_reported(one, name):
    card, t = one(name)
    assert card.kind == "blank" and name not in t.ignored and name not in t.approximated
