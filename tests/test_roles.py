import pytest

from conftest import CARDS, card, read_jsonl, tag, write_raw
from deckgen.build import build
from deckgen.cards import normalize_card
from deckgen.roles import rule_roles


@pytest.mark.parametrize("name,type_line,text,role", [
    ("Llanowar Elves", "Creature — Elf Druid", "{T}: Add {G}.", "mana_creature"),
    ("Mind Stone", "Artifact", "{T}: Add {C}.\n{1}, {T}, Sacrifice this artifact: Draw a card.", "mana_rock"),
    ("Rampant Growth", "Sorcery",
     "Search your library for a basic land card, put that card onto the battlefield tapped, then shuffle.", "ramp"),
    ("Heliod's Pilgrim", "Creature — Human Cleric",
     "When this creature enters, you may search your library for an Aura card, reveal it, "
     "put it into your hand, then shuffle.", "tutor"),
    ("Commune with the Gods", "Sorcery",
     "Reveal the top five cards of your library. You may put a creature or enchantment card from among them "
     "into your hand. Put the rest into your graveyard.", "selection"),
    ("Preordain", "Sorcery", "Scry 2, then draw a card.", "selection"),
    ("Night's Whisper", "Sorcery", "You draw two cards and lose 2 life.", "draw"),
    ("Doom Blade", "Instant", "Destroy target nonblack creature.", "removal"),
    ("Lightning Bolt", "Instant", "Lightning Bolt deals 3 damage to any target.", "removal"),
    ("Counterspell", "Instant", "Counter target spell.", "counterspell"),
    ("Essence Scatter", "Instant", "Counter target creature spell.", "counterspell"),
    ("Ranger's Guile", "Instant", "Target creature you control gets +1/+1 and gains hexproof until end of turn.",
     "protection"),
    ("Carrion Feeder", "Creature — Zombie", "This creature can't block.\nSacrifice a creature: Put a +1/+1 counter "
     "on this creature.", "sacrifice_outlet"),
    ("Gravedigger", "Creature — Zombie",
     "When this creature enters, you may return target creature card from your graveyard to your hand.", "recursion"),
    ("Midnight Guard", "Creature — Human Soldier", "Whenever another creature enters, untap this creature.", "untap"),
])
def test_rule_finds_role(name, type_line, text, role):
    assert role in rule_roles(normalize_card(card("x", name, type_line, text)))


@pytest.mark.parametrize("name,type_line,text,role", [
    ("Forest", "Basic Land — Forest", "({T}: Add {G}.)", "mana_creature"),
    ("Rampant Growth", "Sorcery",
     "Search your library for a basic land card, put that card onto the battlefield tapped, then shuffle.", "tutor"),
    ("Traveler's Map", "Artifact", "{2}, {T}, Sacrifice this artifact: Search your library for a land card, "
     "reveal it, put it into your hand, then shuffle.", "tutor"),
    ("Land Cycler", "Creature — Beast", "Basic landcycling {1} ({1}, Discard this card: Search your library for a "
     "basic land card, reveal it, put it into your hand, then shuffle.)", "tutor"),
    ("Cloudshift", "Instant", "Exile target creature you control, then return that card to the battlefield under "
     "your control.", "removal"),
    ("Draw Watcher", "Creature — Bird", "Whenever you draw a card, this creature gets +1/+1 until end of turn.",
     "draw"),
    ("Heavy Golem", "Artifact Creature — Golem", "This creature doesn't untap during your untap step.", "untap"),
    ("Mind Stone", "Artifact", "{T}: Add {C}.\n{1}, {T}, Sacrifice this artifact: Draw a card.", "sacrifice_outlet"),
    ("Treasure Friend", "Creature — Pirate", "When this creature enters, create a Treasure token. (It's an artifact "
     "with \"{T}, Sacrifice this token: Add one mana of any color.\")", "mana_creature"),
])
def test_rule_does_not_invent_role(name, type_line, text, role):
    assert role not in rule_roles(normalize_card(card("x", name, type_line, text)))


def test_land_that_fetches_a_land_is_not_ramp():
    # It replaces itself with one land, so it adds no mana.
    wilds = card("x", "Evolving Wilds", "Land", "{T}, Sacrifice this land: Search your library for a basic land "
                 "card, put it onto the battlefield tapped, then shuffle.")
    assert rule_roles(normalize_card(wilds)) == set()


def test_transmute_is_a_tutor():
    raw = card("x", "Muddle the Mixture", "Instant", "Counter target instant or sorcery spell.\nTransmute {1}{U}{U}",
               keywords=["Transmute"])
    assert {"tutor", "counterspell"} <= rule_roles(normalize_card(raw))


def roles_of(snap, name):
    (c,) = [c for c in read_jsonl(snap / "cards.jsonl") if c["name"] == name]
    return {r["role"]: r for r in c["roles"]}


def test_parent_tag_collects_children_and_excludes_branch(snap_dir):
    pilgrim = roles_of(snap_dir, "Heliod's Pilgrim")
    assert pilgrim["tutor"]["source"] == "tag" and pilgrim["tutor"]["weight"] == "strong"
    assert pilgrim["tutor"]["tags"] == ["tutor-enchantment"]
    assert "tutor" not in roles_of(snap_dir, "Traveler's Map")


def test_mana_creature_is_not_ramp_when_branch_is_excluded(snap_dir):
    assert set(roles_of(snap_dir, "Llanowar Elves")) == {"mana_creature"}


def test_rule_is_used_when_there_are_no_tags(snap_dir):
    guard = roles_of(snap_dir, "Midnight Guard")
    assert guard["untap"]["source"] == "rule" and guard["untap"]["weight"] is None and guard["untap"]["tags"] == []


def test_excluded_branch_does_not_kill_other_tags(tmp_path, roles_path):
    # The card finds both a land and a creature. The land branch is cut, the tutor role stays.
    tags = [tag("t", "tutor"), tag("l", "tutor-land", ["c-bear"], parents=["t"]),
            tag("k", "tutor-creature", ["c-bear"], parents=["t"])]
    build(write_raw(tmp_path / "r", CARDS, tags, []), tmp_path / "s", roles_path)
    assert roles_of(tmp_path / "s", "Plain Bear")["tutor"]["tags"] == ["tutor-creature"]


def test_cycle_dangling_ids_and_nulls_do_not_break_build(tmp_path, roles_path):
    a = tag("a", "removal", parents=["b"])
    b = tag("b", "removal-odd", ["c-bear"], parents=["a", "no-such-id"])
    b["taggings"].append({"oracle_id": None, "illustration_id": "i", "weight": "median"})
    build(write_raw(tmp_path / "r", CARDS, [a, b], []), tmp_path / "s", roles_path)
    assert "removal" in roles_of(tmp_path / "s", "Plain Bear")


def test_link_given_only_by_parent_side_works(tmp_path, roles_path):
    tags = [tag("p", "removal", children=["q"]), tag("q", "removal-x", ["c-bear"])]
    build(write_raw(tmp_path / "r", CARDS, tags, []), tmp_path / "s", roles_path)
    assert "removal" in roles_of(tmp_path / "s", "Plain Bear")


def test_fallback_rule_is_silent_when_tags_gave_a_role(tmp_path, roles_path):
    # Tags know the card as removal. The rule also sees card draw: that goes to the report, not to the roles.
    spell = card("c-spell", "Odd Spell", "Instant", "Destroy target creature. You draw two cards.")
    report = build(write_raw(tmp_path / "r", CARDS + [spell], [tag("r", "removal", ["c-spell"])], []),
                   tmp_path / "s", roles_path)
    assert set(roles_of(tmp_path / "s", "Odd Spell")) == {"removal"}
    assert report["roles"]["tag_vs_rule"]["removal"] == {"both": 1, "tag_only": 0, "rule_only": 0}
    assert report["roles"]["tag_vs_rule"]["draw"] == {"both": 0, "tag_only": 0, "rule_only": 1}
