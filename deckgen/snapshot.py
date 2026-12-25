"""Read a finished snapshot."""
import json
from pathlib import Path


class Snapshot:
    def __init__(self, cards, combos):
        self.cards = cards
        self.combos = combos
        self._by_name, by_front = {}, {}
        for oracle_id in sorted(cards):
            card = cards[oracle_id]
            self._by_name.setdefault(card["name"].casefold(), card)
            by_front.setdefault(card["faces"][0]["name"].casefold(), card)
        # A full name beats a front-face name.
        for name, card in by_front.items():
            self._by_name.setdefault(name, card)

    def find_card(self, name):
        return self._by_name.get(name.casefold())


def _read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_snapshot(out_dir):
    out_dir = Path(out_dir)
    cards = {c["oracle_id"]: c for c in _read_jsonl(out_dir / "cards.jsonl")}
    return Snapshot(cards, _read_jsonl(out_dir / "combos.jsonl"))
