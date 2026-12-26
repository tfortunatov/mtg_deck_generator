"""Build a snapshot from the downloaded files."""
import csv
import hashlib
import io
import json
import os
import shutil
from pathlib import Path

import ijson

from .cards import normalize_card, oracle_id_of
from .roles import Tags, assign_roles, load_config, role_tag_sets
from .sources import (CARDS_FILE, COMBOS_FILE, SOURCES_FILE, TAGS_FILE, iter_jsonl, open_maybe_gzip,
                      sha256_file)

SCHEMA_VERSION = 1
SAMPLE_SEED = "deckgen-review-v1"
SAMPLE_SIZES = (50, 25, 25)
DROP_REASONS = ("status", "not_pauper", "commander_only", "card_not_in_pool")


def build(raw_dir, out_dir, roles_path):
    raw_dir, out_dir, roles_path = Path(raw_dir), Path(out_dir), Path(roles_path)
    # Never wipe an unrelated non-empty directory: only a previous snapshot is replaced.
    if out_dir.exists() and not (out_dir / "manifest.json").is_file() and (
            not out_dir.is_dir() or any(out_dir.iterdir())):
        raise ValueError(f"{out_dir} exists and does not look like a snapshot: no manifest.json")

    sources = verify_sources(raw_dir)
    config = load_config(roles_path)
    cards, cards_report = load_cards(raw_dir / CARDS_FILE)
    roles_report = add_roles(cards, Tags.load(raw_dir / TAGS_FILE), config)
    combos, combos_report = load_combos(raw_dir / COMBOS_FILE, cards)

    report = {"cards": cards_report, "roles": roles_report, "combos": combos_report}
    manifest = {"schema_version": SCHEMA_VERSION, "sources": sources, "roles_sha256": sha256_file(roles_path)}
    ordered = [cards[k] for k in sorted(cards)]
    files = {
        "cards.jsonl": jsonl(ordered),
        "combos.jsonl": combos,
        "manifest.json": pretty_json(manifest),
        "report.json": pretty_json(report),
        "report.md": report_markdown(report).encode("utf-8"),
        "review_sample.csv": review_sample(ordered),
    }
    write_atomically(out_dir, files)
    return report


def verify_sources(raw_dir):
    path = raw_dir / SOURCES_FILE
    if not path.is_file():
        raise ValueError(f"missing file {path}: the download is not finished")
    sources = json.loads(path.read_text(encoding="utf-8"))
    for name in (CARDS_FILE, TAGS_FILE, COMBOS_FILE):
        if name not in sources:
            raise ValueError(f"{SOURCES_FILE}: no entry for {name}")
        if not (raw_dir / name).is_file():
            raise ValueError(f"missing file {name} in {raw_dir}")
        if sha256_file(raw_dir / name) != sources[name].get("sha256"):
            raise ValueError(f"{name} does not match the sha256 in {SOURCES_FILE}")
    return sources


# ---------------------------------------------------------------- cards and roles


def load_cards(path):
    """Pauper pool: oracle_id -> normalized card."""
    pool, total, banned = {}, 0, set()
    for raw in iter_jsonl(path):
        total += 1
        name = raw.get("name", "?")
        legality = (raw.get("legalities") or {}).get("pauper")
        if legality is None:
            raise ValueError(f"missing required field 'legalities.pauper' on card {name!r}")
        if legality == "banned":
            banned.add(name)
        if legality != "legal":
            continue
        card = normalize_card(raw)
        other = pool.get(card["oracle_id"])
        pool[card["oracle_id"]] = card if other is None else prefer(other, card)
    return pool, {"input": total, "pool": len(pool), "banned": sorted(banned)}


def prefer(a, b):
    """Of two records with one oracle_id, a normal card beats a reversible_card."""
    a_rev, b_rev = a["layout"] == "reversible_card", b["layout"] == "reversible_card"
    if a_rev != b_rev:
        return b if a_rev else a
    if a_rev:  # two reversible reprints: the choice must not depend on line order
        return min(a, b, key=lambda c: json.dumps(c, sort_keys=True))
    raise ValueError(f"oracle_id {a['oracle_id']} appears twice: card {a['name']!r}")


def add_roles(cards, tags, config):
    weights, unknown_weights = tags.card_weights(cards.keys())
    tag_sets, unknown_slugs = role_tag_sets(config, tags)
    by_tag = by_rule_only = without_role = 0
    per_role = {role: 0 for role in config}
    tag_vs_rule = {role: {"both": 0, "tag_only": 0, "rule_only": 0} for role in config}
    for oracle_id, card in cards.items():
        entries, from_tags, from_rules = assign_roles(
            card, weights.get(oracle_id, {}), config, tag_sets, tags)
        card["roles"] = entries
        for entry in entries:
            per_role[entry["role"]] += 1
        if from_tags:
            by_tag += 1
            for role in from_tags | from_rules:
                key = "both" if role in from_tags and role in from_rules else (
                    "tag_only" if role in from_tags else "rule_only")
                tag_vs_rule[role][key] += 1
        elif entries:
            by_rule_only += 1
        if not entries and not card["is_land"]:
            without_role += 1
    return {
        "by_tag": by_tag, "by_rule_only": by_rule_only, "nonland_without_role": without_role,
        "per_role": per_role, "tag_vs_rule": tag_vs_rule,
        "unknown_slugs": unknown_slugs, "unknown_weights": unknown_weights,
    }


# ---------------------------------------------------------------- combos


def load_combos(path, pool):
    """Lines of combos.jsonl and statistics. Kept combos are stored as bytes to save memory."""
    kept, total, complete, dropped = {}, 0, 0, dict.fromkeys(DROP_REASONS, 0)
    missing = set()
    for variant in iter_variants(path):
        total += 1
        try:
            reason = drop_reason(variant, pool, missing)
            if reason:
                dropped[reason] += 1
                continue
            record = combo_record(variant)
        except (KeyError, TypeError) as e:
            ident = variant.get("id") if isinstance(variant, dict) else None
            raise ValueError(f"{path.name}: combo {ident!r} is not in the expected format, field {e}") from e
        if record["id"] in kept:
            raise ValueError(f"{path.name}: combo {record['id']!r} appears twice")
        kept[record["id"]] = jsonl([record])
        complete += record["complete"]
    lines = [kept[k] for k in sorted(kept)]  # not joined: an extra copy would not fit the memory limit
    return lines, {
        "input": total, "kept": len(kept), "complete": complete,
        "dropped": dropped, "cards_not_in_pool": sorted(missing),
    }


def iter_variants(path):
    """Stream the combos: the whole file does not fit in memory."""
    empty = True
    try:
        with open_maybe_gzip(path) as f:
            for variant in ijson.items(f, "variants.item", use_float=True):
                empty = False
                yield variant
        if empty:
            with open_maybe_gzip(path) as f:
                if not any(p == "variants" and e == "start_array" for p, e, _ in ijson.parse(f)):
                    raise ValueError("no variants array")
    except (ijson.JSONError, ValueError, EOFError, OSError) as e:
        raise ValueError(f"{path.name}: {e}") from e


def drop_reason(variant, pool, missing):
    if variant["status"] != "OK":
        return "status"
    legalities = variant.get("legalities") or {}
    if "pauper" not in legalities:
        raise ValueError(f"combo {variant.get('id')!r} has no legalities.pauper key")
    if not legalities["pauper"]:
        return "not_pauper"
    if any(item["mustBeCommander"] or item["zoneLocations"] == ["C"]
           for item in variant["uses"] + variant["requires"]):
        return "commander_only"
    absent = [use["card"] for use in variant["uses"] if use["card"]["oracleId"] not in pool]
    if absent:
        missing.update(card["name"] for card in absent)
        return "card_not_in_pool"
    return None


def combo_record(variant):
    templates = [{
        "name": item["template"]["name"], "scryfall_query": item["template"]["scryfallQuery"],
        "quantity": item["quantity"], "zones": item["zoneLocations"],
    } for item in variant["requires"]]
    return {
        "id": variant["id"],
        "cards": [{
            "oracle_id": use["card"]["oracleId"], "name": use["card"]["name"],
            "quantity": use["quantity"], "zones": use["zoneLocations"],
        } for use in variant["uses"]],
        "templates": templates,
        "results": [p["feature"]["name"] for p in variant["produces"]],
        "complete": not templates,
        "identity": variant["identity"],
        "mana_needed": variant["manaNeeded"],
        "mana_value_needed": variant["manaValueNeeded"],
        "easy_prerequisites": variant["easyPrerequisites"],
        "notable_prerequisites": variant["notablePrerequisites"],
        "description": variant["description"],
        "popularity": variant["popularity"],
    }


# ---------------------------------------------------------------- snapshot files


def jsonl(rows):
    lines = (json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows)
    # Escape Unicode line separators so that one record stays on one line.
    return "".join(
        line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029").replace("\x85", "\\u0085") + "\n"
        for line in lines).encode("utf-8")


def pretty_json(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def percent(part, whole):
    return f"{100 * part / whole:.1f}%" if whole else "—"


def report_markdown(report):
    cards, roles, combos = report["cards"], report["roles"], report["combos"]
    pool = cards["pool"]
    names = lambda values: ", ".join(values) if values else "none"
    out = [
        "# Build report", "", "## Cards", "",
        f"- Input: {cards['input']}",
        f"- In the Pauper pool: {pool} ({percent(pool, cards['input'])} of the input)",
        f"- Banned ({len(cards['banned'])}): {names(cards['banned'])}",
        "", "## Roles", "",
        f"- At least one role from a tag: {roles['by_tag']} ({percent(roles['by_tag'], pool)} of the pool)",
        f"- All roles from rules only: {roles['by_rule_only']} ({percent(roles['by_rule_only'], pool)} of the pool)",
        f"- Nonland cards without a role: {roles['nonland_without_role']} "
        f"({percent(roles['nonland_without_role'], pool)} of the pool)",
        "", "| Role | Cards | Share of the pool | Tag and rule | Tag only | Rule only |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for role in sorted(roles["per_role"]):
        count, versus = roles["per_role"][role], roles["tag_vs_rule"][role]
        total = sum(versus.values())
        out.append(f"| {role} | {count} | {percent(count, pool)} | " + " | ".join(
            f"{versus[k]} ({percent(versus[k], total)})" for k in ("both", "tag_only", "rule_only")) + " |")
    out += [
        "", "The last three columns count only cards that have a role from a tag.",
        "", f"- Unknown tag names: {names(roles['unknown_slugs'])}",
        f"- Unknown weights: {names(roles['unknown_weights'])}",
        "", "## Combos", "",
        f"- Input: {combos['input']}",
        f"- Kept: {combos['kept']} ({percent(combos['kept'], combos['input'])} of the input)",
        f"- Of them complete (no templates): {combos['complete']} ({percent(combos['complete'], combos['kept'])})",
        "", "| Drop reason | Combos | Share of the input |", "| --- | --- | --- |",
    ]
    labels = {"status": "status is not OK", "not_pauper": "not Pauper", "commander_only": "Commander only",
              "card_not_in_pool": "card is not in the pool"}
    out += [f"| {labels[r]} | {combos['dropped'][r]} | {percent(combos['dropped'][r], combos['input'])} |"
            for r in DROP_REASONS]
    out += ["", f"Cards that are not in the pool: {names(combos['cards_not_in_pool'])}", ""]
    return "\n".join(out)


def review_sample(cards):
    """Up to 100 cards for manual review; a random choice that is the same on every machine."""
    def source_set(card):
        return {r["source"] for r in card["roles"]}

    groups = (
        [c for c in cards if "tag" in source_set(c)],
        [c for c in cards if source_set(c) == {"rule"}],
        [c for c in cards if not c["roles"] and not c["is_land"]],
    )
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["name", "type_line", "text", "roles", "sources", "correct", "comment"])
    for group, size in zip(groups, SAMPLE_SIZES):
        order = sorted(group, key=lambda c: hashlib.sha256(
            f"{SAMPLE_SEED}:{c['oracle_id']}".encode()).hexdigest())
        for card in order[:size]:
            writer.writerow([
                card["name"],
                " // ".join(f["type_line"] for f in card["faces"]),
                "\n//\n".join(f["oracle_text"] for f in card["faces"]),
                "; ".join(r["role"] for r in card["roles"]),
                "; ".join(r["source"] for r in card["roles"]),
                "", "",
            ])
    return buffer.getvalue().encode("utf-8-sig")


def write_atomically(out_dir, files):
    """Write to a temporary directory and rename; on failure the previous snapshot survives."""
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_dir.parent / f".{out_dir.name}.tmp-{os.getpid()}"
    old = out_dir.parent / f".{out_dir.name}.old-{os.getpid()}"
    tmp.mkdir()
    try:
        for name, body in files.items():
            with open(tmp / name, "wb") as f:
                f.writelines([body] if isinstance(body, bytes) else body)
        if out_dir.exists():
            out_dir.rename(old)
        try:
            tmp.rename(out_dir)
        except BaseException:
            if old.exists():
                old.rename(out_dir)
            raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)
