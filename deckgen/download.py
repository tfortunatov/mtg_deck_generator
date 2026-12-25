"""Download the Scryfall and Commander Spellbook sources."""
import hashlib
import json
import os
import urllib.request
from pathlib import Path

from .sources import CARDS_FILE, COMBOS_FILE, SOURCES_FILE, TAGS_FILE

INDEX_URL = "https://api.scryfall.com/bulk-data"
COMBOS_URL = "https://json.commanderspellbook.com/variants.json.gz"
HEADERS = {"User-Agent": "deckgen/0.1", "Accept": "application/json;q=0.9,*/*;q=0.8"}


def http_fetch(url):
    request = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(request, timeout=600) as response:
        return response.read()


def _write(path, body):
    part = path.with_name(path.name + ".part")
    part.write_bytes(body)
    os.replace(part, path)


def download(raw_dir, fetch=http_fetch):
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    # sources.json marks a finished download, so the old one is removed first.
    (raw_dir / SOURCES_FILE).unlink(missing_ok=True)

    entries = {e.get("type"): e for e in json.loads(fetch(INDEX_URL)).get("data", [])}
    plan = []
    for kind, name in (("oracle_cards", CARDS_FILE), ("oracle_tags", TAGS_FILE)):
        entry = entries.get(kind)
        if not entry or not entry.get("jsonl_download_uri") or not entry.get("updated_at"):
            raise ValueError(f"{INDEX_URL} has no {kind} entry with jsonl_download_uri and updated_at")
        plan.append((name, entry["jsonl_download_uri"], entry["updated_at"]))
    plan.append((COMBOS_FILE, COMBOS_URL, None))

    sources = {}
    for name, url, updated_at in plan:
        body = fetch(url)
        _write(raw_dir / name, body)
        sources[name] = {"url": url, "updated_at": updated_at, "sha256": hashlib.sha256(body).hexdigest()}
    _write(raw_dir / SOURCES_FILE, (json.dumps(sources, indent=2, sort_keys=True) + "\n").encode("utf-8"))
