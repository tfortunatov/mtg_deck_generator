import pytest

from conftest import card
from deckgen.cards import normalize_card


def test_simple_card():
    c = normalize_card(card("x", "Llanowar Elves", "Creature — Elf Druid", "{T}: Add {G}.", "{G}", 1,
                            colors=["G"], color_identity=["G"], produced_mana=["G"]))
    assert c["oracle_id"] == "x" and c["name"] == "Llanowar Elves"
    assert c["mana_cost"] == "{G}" and c["mana_value"] == 1 and isinstance(c["mana_value"], int)
    assert c["types"] == ["Creature"] and c["subtypes"] == ["Elf", "Druid"] and c["supertypes"] == []
    assert c["is_land"] is False and c["max_copies"] == 4
    assert c["produced_mana"] == ["G"] and c["enters_tapped"] is None
    assert len(c["faces"]) == 1


def test_two_faced_card_takes_cost_and_types_from_front():
    # Two-faced cards keep mana_cost, oracle_text and colors only in card_faces.
    raw = card("d", "Delver of Secrets // Insectile Aberration", "Creature — Human Wizard // Creature — Human Insect",
               layout="transform", cmc=1, card_faces=[
                   {"name": "Delver of Secrets", "mana_cost": "{U}", "type_line": "Creature — Human Wizard",
                    "oracle_text": "At the beginning of your upkeep, look at the top card of your library.",
                    "colors": ["U"]},
                   {"name": "Insectile Aberration", "mana_cost": "", "type_line": "Creature — Human Insect",
                    "oracle_text": "Flying", "colors": ["U"]}])
    for key in ("mana_cost", "oracle_text", "colors"):
        del raw[key]
    c = normalize_card(raw)
    assert c["mana_cost"] == "{U}" and c["colors"] == ["U"]
    assert c["subtypes"] == ["Human", "Wizard"]
    assert [f["name"] for f in c["faces"]] == ["Delver of Secrets", "Insectile Aberration"]


@pytest.mark.parametrize("type_line,text,copies", [
    ("Basic Land — Forest", "({T}: Add {G}.)", None),
    ("Basic Snow Land — Island", "({T}: Add {U}.)", None),
    ("Creature — Rat", "A deck can have any number of cards named Relentless Rats.", None),
    ("Creature — Dwarf", "A deck can have up to seven cards named Seven Dwarves.", 7),
    ("Creature — Bear", "", 4),
    # Searching for any number of copies does not lift the deck limit.
    ("Creature — Vampire Soldier", "When this creature enters, you may search your library for any number of "
     "cards named Legion Conquistador, reveal them, put them into your hand, then shuffle.", 4),
])
def test_copy_limit(type_line, text, copies):
    assert normalize_card(card("x", "X", type_line, text))["max_copies"] == copies


@pytest.mark.parametrize("text,expected", [
    ("This land enters tapped.\n{T}: Add {G} or {W}.", "always"),
    ("This land enters tapped unless you control two or more other lands.\n{T}: Add {G}.", "conditional"),
    ("As this land enters, you may pay 2 life. If you don't, it enters tapped.\n{T}: Add {G}.", "conditional"),
    ("{T}: Add {C}.", "never"),
])
def test_enters_tapped(text, expected):
    assert normalize_card(card("x", "X", "Land", text))["enters_tapped"] == expected


def test_changeling_has_every_creature_type():
    c = normalize_card(card("x", "X", "Creature — Shapeshifter", "Changeling", keywords=["Changeling"]))
    assert c["all_creature_types"] is True


def test_missing_required_field_names_field_and_card():
    raw = card("x", "Broken Card", "Creature")
    del raw["legalities"]
    with pytest.raises(ValueError, match="(?s)(?=.*legalities)(?=.*Broken Card)"):
        normalize_card(raw)
