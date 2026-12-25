"""Маленькие поддельные источники в настоящем формате. Файл не менять."""
import gzip
import hashlib
import json
from pathlib import Path

import pytest

ROLES = Path(__file__).resolve().parent.parent / "config" / "roles.toml"


def card(oid, name, type_line, text="", cost="", cmc=0, pauper="legal", **extra):
    raw = {
        "object": "card", "oracle_id": oid, "name": name, "layout": "normal",
        "mana_cost": cost, "cmc": float(cmc), "type_line": type_line,
        "oracle_text": text, "colors": [], "color_identity": [], "keywords": [],
        "legalities": {"pauper": pauper, "commander": "legal"},
    }
    raw.update(extra)
    return raw


def tag(tid, slug, cards=(), parents=None, children=None, aliases=None, weight="median"):
    return {
        "object": "tag", "id": tid, "type": "oracle", "slug": slug, "label": slug,
        "description": None, "parent_ids": parents, "child_ids": children, "aliases": aliases,
        "taggings": [{"oracle_id": c, "weight": weight} for c in cards],
    }


def use(oid, name, zones=("B",), quantity=1, commander=False):
    return {
        "card": {"id": 1, "name": name, "oracleId": oid, "typeLine": ""},
        "zoneLocations": list(zones), "quantity": quantity, "mustBeCommander": commander,
        "usedFace": None,
    }


def variant(vid, uses, pauper=True, status="OK", requires=(), produces=("Infinite creature tokens",)):
    return {
        "id": vid, "status": status, "uses": list(uses), "requires": list(requires),
        "produces": [{"feature": {"id": 1, "name": p, "uncountable": True, "status": "S"}, "quantity": 1}
                     for p in produces],
        "of": [], "includes": [], "identity": "GW", "manaNeeded": "", "manaValueNeeded": 0,
        "easyPrerequisites": "", "notablePrerequisites": "", "description": "Шаги.", "notes": "",
        "popularity": 10, "spoiler": False, "bracketTag": "S",
        "legalities": {"commander": True, "pauper": pauper}, "prices": {}, "variantCount": 1,
    }


def write_raw(raw_dir, cards, tags, variants):
    """Кладёт на диск ровно то, что должен оставить загрузчик."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    jsonl = lambda rows: "\n".join(json.dumps(r, ensure_ascii=False) for r in rows).encode() + b"\n"
    files = {
        "oracle_cards.jsonl.gz": jsonl(cards),
        "oracle_tags.jsonl.gz": jsonl(tags),
        "variants.json.gz": json.dumps({
            "timestamp": "2026-12-25T00:00:00+00:00", "version": "test",
            "variants": variants, "aliases": [{"id": "old", "variant": "new"}],
        }).encode(),
    }
    sources = {}
    for name, body in files.items():
        blob = gzip.compress(body, mtime=0)
        (raw_dir / name).write_bytes(blob)
        sources[name] = {"url": "https://example.test/" + name, "updated_at": "2026-12-25",
                         "sha256": hashlib.sha256(blob).hexdigest()}
    (raw_dir / "sources.json").write_text(json.dumps(sources), encoding="utf-8")
    return raw_dir


CARDS = [
    card("c-guard", "Midnight Guard", "Creature — Human Soldier",
         "Whenever another creature enters, untap this creature.", "{2}{W}", 3,
         colors=["W"], color_identity=["W"]),
    card("c-gond", "Presence of Gond", "Enchantment — Aura",
         'Enchant creature\nEnchanted creature has "{T}: Create a 1/1 green Elf Warrior creature token."',
         "{2}{G}", 3, colors=["G"], color_identity=["G"], keywords=["Enchant"]),
    card("c-pilgrim", "Heliod's Pilgrim", "Creature — Human Cleric",
         "When this creature enters, you may search your library for an Aura card, reveal it, "
         "put it into your hand, then shuffle.", "{2}{W}", 3, colors=["W"], color_identity=["W"]),
    card("c-elves", "Llanowar Elves", "Creature — Elf Druid", "{T}: Add {G}.", "{G}", 1,
         colors=["G"], color_identity=["G"], produced_mana=["G"]),
    card("c-forest", "Forest", "Basic Land — Forest", "({T}: Add {G}.)",
         color_identity=["G"], produced_mana=["G"]),
    card("c-map", "Traveler's Map", "Artifact",
         "{2}, {T}, Sacrifice this artifact: Search your library for a land card, reveal it, "
         "put it into your hand, then shuffle.", "{1}", 1),
    card("c-bear", "Plain Bear", "Creature — Bear", "", "{1}{G}", 2, colors=["G"], color_identity=["G"]),
    card("c-ban", "Banned Thing", "Artifact", "", "{0}", 0, pauper="banned"),
    card("c-rare", "Rare Thing", "Artifact", "", "{3}", 3, pauper="not_legal"),
]

TAGS = [
    # У родителя своих карт нет, вся роль приходит снизу.
    tag("t-tutor", "tutor", children=["t-aura", "t-tland"]),
    tag("t-aura", "tutor-enchantment", ["c-pilgrim", "c-ban"], parents=["t-tutor"], weight="strong"),
    tag("t-tland", "tutor-land", ["c-map"], parents=["t-tutor"]),
    tag("t-dork", "mana-dork", ["c-elves"], parents=["t-ramp"]),
    tag("t-ramp", "ramp", aliases=["mana-ramp"]),
]

VARIANTS = [
    variant("1-2", [use("c-guard", "Midnight Guard"), use("c-gond", "Presence of Gond")]),
    variant("1-3", [use("c-guard", "Midnight Guard"), use("c-rare", "Rare Thing")], pauper=False),
    variant("1-4", [use("c-guard", "Midnight Guard"), use("c-ban", "Banned Thing")]),
    variant("1-5", [use("c-guard", "Midnight Guard"), use("c-gond", "Presence of Gond")], status="E"),
    variant("1-6", [use("c-guard", "Midnight Guard")], requires=[
        {"template": {"id": 7, "name": "Creature Token Maker", "scryfallQuery": "o:token",
                      "scryfallApi": None},
         "zoneLocations": ["B"], "quantity": 1, "mustBeCommander": False}]),
]


@pytest.fixture
def roles_path():
    return ROLES


@pytest.fixture
def raw_dir(tmp_path):
    return write_raw(tmp_path / "raw", CARDS, TAGS, VARIANTS)


@pytest.fixture
def snap_dir(raw_dir, tmp_path, roles_path):
    from deckgen.build import build
    out = tmp_path / "snap"
    build(raw_dir, out, roles_path)
    return out


def read_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
