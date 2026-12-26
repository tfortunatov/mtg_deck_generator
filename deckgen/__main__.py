"""Commands: download, build, tags, goldfish."""
import argparse
import json
import sys
from pathlib import Path

from .build import build, load_cards
from .download import download
from .goldfish import format_report, goldfish, load_deck
from .roles import Tags
from .snapshot import load_snapshot
from .sources import CARDS_FILE, TAGS_FILE

DEFAULT_ROLES = Path(__file__).resolve().parent.parent / "config" / "roles.toml"


def search_tags(raw_dir, query):
    """(pool card count, slug, label) for every tag that matches the substring."""
    raw_dir, query = Path(raw_dir), query.casefold()
    pool, _ = load_cards(raw_dir / CARDS_FILE)
    tags = Tags.load(raw_dir / TAGS_FILE)
    weights, _ = tags.card_weights(pool.keys())
    cards_of = {}
    for oracle_id, card_tags in weights.items():
        for tag_id in card_tags:
            cards_of.setdefault(tag_id, set()).add(oracle_id)
    found = []
    for tag_id, tag in tags.tags.items():
        names = [tag["slug"], tag["label"], *(tag.get("aliases") or [])]
        if any(query in n.casefold() for n in names):
            covered = set().union(*(cards_of.get(t, set()) for t in tags.descendants([tag_id])))
            found.append((len(covered), tag["slug"], tag["label"]))
    return sorted(found, key=lambda row: (-row[0], row[1]))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="python -m deckgen")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("download", "build", "tags"):
        command = commands.add_parser(name)
        command.add_argument("--raw", required=True, help="directory with the source files")
        if name == "build":
            command.add_argument("--out", required=True, help="snapshot directory")
            command.add_argument("--roles", default=DEFAULT_ROLES, help="roles file")
        if name == "tags":
            command.add_argument("query", help="substring of slug, label or aliases")
    command = commands.add_parser("goldfish")
    command.add_argument("deck", help="deck file with a plan (TOML)")
    command.add_argument("--snapshot", default="data/snapshot", help="snapshot directory")
    command.add_argument("--games", type=int, default=20000)
    command.add_argument("--seed", type=int, default=1)
    command.add_argument("--json", action="store_true", help="print the result as JSON")
    args = parser.parse_args(argv)

    try:
        if args.command == "download":
            download(args.raw)
            print(f"Downloaded to {args.raw}")
        elif args.command == "build":
            report = build(args.raw, args.out, args.roles)
            print(f"Snapshot in {args.out}: {report['cards']['pool']} cards, {report['combos']['kept']} combos")
            unknown = report["roles"]["unknown_slugs"]
            if unknown:
                print("Unknown tag names: " + ", ".join(unknown))
        elif args.command == "goldfish":
            result = goldfish(load_deck(args.deck), load_snapshot(args.snapshot), args.games, args.seed)
            if args.json:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            elif result["problems"]:
                print("\n".join([result["name"], *result["problems"]]))
            else:
                print(format_report(result))
            return 1 if result["problems"] else 0
        else:
            for count, slug, label in search_tags(args.raw, args.query):
                print(f"{count:6}  {slug}  ({label})")
    except (ValueError, OSError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
