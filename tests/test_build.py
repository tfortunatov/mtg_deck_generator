import csv
import json

import pytest

from conftest import CARDS, TAGS, VARIANTS, read_jsonl, write_raw
from deckgen.build import build
from deckgen.snapshot import load_snapshot


def test_pool_has_only_pauper_legal_cards(snap_dir):
    names = {c["name"] for c in read_jsonl(snap_dir / "cards.jsonl")}
    assert "Midnight Guard" in names
    assert not names & {"Banned Thing", "Rare Thing"}


def test_combos(snap_dir):
    combos = {c["id"]: c for c in read_jsonl(snap_dir / "combos.jsonl")}
    assert set(combos) == {"1-2", "1-6"}
    full = combos["1-2"]
    assert [c["name"] for c in full["cards"]] == ["Midnight Guard", "Presence of Gond"]
    assert full["cards"][0] == {"oracle_id": "c-guard", "name": "Midnight Guard", "quantity": 1, "zones": ["B"]}
    assert full["results"] == ["Infinite creature tokens"] and full["complete"] is True
    # A combo with an "any card of this kind" template stays but is marked incomplete.
    assert combos["1-6"]["complete"] is False
    assert combos["1-6"]["templates"][0]["name"] == "Creature Token Maker"


def test_report(snap_dir):
    r = json.loads((snap_dir / "report.json").read_text(encoding="utf-8"))
    assert r["cards"]["input"] == 9 and r["cards"]["pool"] == 7 and r["cards"]["banned"] == ["Banned Thing"]
    assert r["roles"]["by_tag"] == 2      # Pilgrim, Elves
    assert r["roles"]["by_rule_only"] == 1  # Midnight Guard
    assert r["roles"]["nonland_without_role"] == 3  # Presence of Gond, Traveler's Map, Plain Bear
    assert "mana-rock" in r["roles"]["unknown_slugs"] and "tutor" not in r["roles"]["unknown_slugs"]
    c = r["combos"]
    assert c["input"] == 5 and c["kept"] == 2 and c["complete"] == 1
    assert c["dropped"] == {"status": 1, "not_pauper": 1, "card_not_in_pool": 1, "commander_only": 0}
    assert c["cards_not_in_pool"] == ["Banned Thing"]


def test_build_is_byte_identical(raw_dir, tmp_path, roles_path):
    build(raw_dir, tmp_path / "a", roles_path)
    build(raw_dir, tmp_path / "b", roles_path)
    names = sorted(p.name for p in (tmp_path / "a").iterdir())
    assert names == ["cards.jsonl", "combos.jsonl", "manifest.json", "report.json", "report.md", "review_sample.csv"]
    for n in names:
        assert (tmp_path / "a" / n).read_bytes() == (tmp_path / "b" / n).read_bytes(), n


def test_input_order_does_not_matter(raw_dir, tmp_path, roles_path):
    other = write_raw(tmp_path / "other", CARDS[::-1], TAGS[::-1], VARIANTS[::-1])
    build(raw_dir, tmp_path / "a", roles_path)
    build(other, tmp_path / "b", roles_path)
    for n in ("cards.jsonl", "combos.jsonl", "report.json"):
        assert (tmp_path / "a" / n).read_bytes() == (tmp_path / "b" / n).read_bytes(), n


def test_damaged_raw_file_is_rejected(raw_dir, tmp_path, roles_path):
    p = raw_dir / "oracle_tags.jsonl.gz"
    p.write_bytes(p.read_bytes()[:-5])
    with pytest.raises(ValueError, match="oracle_tags"):
        build(raw_dir, tmp_path / "s", roles_path)
    assert not (tmp_path / "s").exists()


def test_missing_pauper_key_is_a_clear_error(tmp_path, roles_path):
    v = json.loads(json.dumps(VARIANTS[0]))
    del v["legalities"]["pauper"]
    raw = write_raw(tmp_path / "r", CARDS, TAGS, [v])
    with pytest.raises(ValueError, match="pauper"):
        build(raw, tmp_path / "s", roles_path)


def test_snapshot_lookup(snap_dir):
    s = load_snapshot(snap_dir)
    assert s.find_card("midnight guard")["oracle_id"] == "c-guard"
    assert s.find_card("No Such Card") is None
    assert s.cards["c-gond"]["name"] == "Presence of Gond"
    assert [c["id"] for c in s.combos if c["complete"]] == ["1-2"]


def test_output_is_in_english(snap_dir):
    for path in snap_dir.iterdir():
        text = path.read_text(encoding="utf-8-sig")
        assert not any("\u0400" <= ch <= "\u04ff" for ch in text), path.name
    with open(snap_dir / "review_sample.csv", encoding="utf-8-sig", newline="") as f:
        header = next(csv.reader(f))
    assert header == ["name", "type_line", "text", "roles", "sources", "correct", "comment"]
