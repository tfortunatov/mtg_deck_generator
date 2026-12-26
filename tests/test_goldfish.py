"""The deck file and the goldfish command. Do not edit."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from deckgen.goldfish import check_deck, goldfish, load_deck
from deckgen.sim import Step
from test_translate import snapshot  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parent.parent
GOND = '''
name = "Gond"
[main]
"Forest" = 9
"Plains" = 8
"Midnight Guard" = 4
"Presence of Gond" = 4
"Heliod's Pilgrim" = 4
"Commune with the Gods" = 4
"Llanowar Elves" = 4
"Relentless Rats" = 23
[[plan]]
turn = 3
cards = ["Midnight Guard"]
[[plan]]
turn = 4
cards = ["Presence of Gond"]
wait = true
'''


@pytest.fixture
def write(tmp_path):
    def run(text):
        path = tmp_path / "deck.toml"
        path.write_text(text, encoding="utf-8")
        return path
    return run


def test_load(write):
    d = load_deck(write(GOND + 'support = true\nneeds = []\nunlimited = true\n'))
    assert d.name == "Gond" and d.main["Forest"] == 9
    assert d.plan == (Step(3, ("Midnight Guard",)), Step(4, ("Presence of Gond",), needs=(), wait=True, unlimited=True))
    assert d.support == (1,)


@pytest.mark.parametrize("change", [
    ("name =", "nmae ="), ("wait = true", "wiat = true"), ('"Plains" = 8', '"Plains" = 0'),
    ('"Plains" = 8', '"Plains" = "8"'), ("turn = 3\n", ""), ('cards = ["Midnight Guard"]', "cards = []"),
])
def test_bad_files_are_errors(write, change):
    assert change[0] in GOND
    with pytest.raises(ValueError):
        load_deck(write(GOND.replace(*change)))


def test_legal_deck_has_no_problems(write, snapshot):  # noqa: F811
    assert check_deck(load_deck(write(GOND)), snapshot) == []


@pytest.mark.parametrize("change,word", [
    (('"Plains" = 8', '"Plains" = 7'), "59"),
    (('"Midnight Guard" = 4', '"Midnight Guard" = 5'), "Midnight Guard"),
    (('"Midnight Guard" = 4', '"Midnight Guard" = 3\n"midnight guard" = 2'), "Midnight Guard"),
    (('"Plains" = 8', '"Plains" = 7\n"High Tide" = 1'), "High Tide"),
    (('["Presence of Gond"]', '["Freed from the Real"]'), "plan"),
])
def test_problems(write, snapshot, change, word):  # noqa: F811
    deck = load_deck(write(GOND.replace(*change)))
    problems = check_deck(deck, snapshot)
    assert len(problems) == 1 and word in problems[0]
    result = goldfish(deck, snapshot, games=100)
    assert result["problems"] == problems and "moderate" not in result


def test_goldfish(write, snapshot):  # noqa: F811
    r = goldfish(load_deck(write(GOND)), snapshot, games=5000, seed=1)
    assert r["name"] == "Gond" and r["problems"] == [] and list(r["moderate"]["by_turn"]) == list(range(1, 8))
    best = max(("moderate", "aggressive"), key=lambda k: (r[k]["on_time"], k == "moderate"))
    assert r["best_rule"] == best and 0.1 < r[best]["on_time"] < 0.35
    assert r["kinds"]["Heliod's Pilgrim"] == "tutor" and r["approximated"] == {} and r["ignored"] == {}
    assert r == goldfish(load_deck(write(GOND)), snapshot, games=5000, seed=1)


def run_cli(path, folder, *args):
    return subprocess.run([sys.executable, "-m", "deckgen", "goldfish", str(path), "--snapshot", str(folder), *args],
                          capture_output=True, text=True, encoding="utf-8", cwd=ROOT)


def test_command(write, tmp_path):
    folder = tmp_path / "snap"
    folder.mkdir()
    (folder / "cards.jsonl").write_bytes((ROOT / "tests" / "card_sample.jsonl").read_bytes())
    (folder / "combos.jsonl").write_text("", encoding="utf-8")
    p = run_cli(write(GOND), folder, "--games", "500", "--json")
    assert p.returncode == 0, p.stderr
    assert json.loads(p.stdout)["name"] == "Gond"
    p = run_cli(write(GOND), folder, "--games", "500")
    assert p.returncode == 0 and "Gond" in p.stdout and "%" in p.stdout
    p = run_cli(write(GOND.replace('"Plains" = 8', '"Plains" = 7')), folder)
    assert p.returncode == 1 and "59" in p.stdout


@pytest.mark.parametrize("path", sorted((ROOT / "tests" / "decks").glob("*.toml")), ids=lambda p: p.stem)
def test_example_decks_load(path):
    d = load_deck(path)
    assert sum(d.main.values()) == 60 and len(d.plan) >= 2
