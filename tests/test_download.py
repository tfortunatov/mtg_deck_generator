import gzip
import json

import pytest

from deckgen.download import download

INDEX = "https://api.scryfall.com/bulk-data"
COMBOS = "https://json.commanderspellbook.com/variants.json.gz"


def make_fetch(broken=()):
    entry = lambda t: {"object": "bulk_data", "type": t, "updated_at": "2026-12-25T10:00:00+00:00",
                       "jsonl_download_uri": f"https://data.test/{t}-20261225.jsonl.gz"}
    pages = {
        INDEX: json.dumps({"object": "list", "data": [entry("rulings"), entry("oracle_cards"),
                                                      entry("oracle_tags")]}).encode(),
        "https://data.test/oracle_cards-20261225.jsonl.gz": gzip.compress(b'{"object":"card"}\n'),
        "https://data.test/oracle_tags-20261225.jsonl.gz": gzip.compress(b'{"object":"tag"}\n'),
        COMBOS: gzip.compress(b'{"variants":[]}'),
    }
    calls = []

    def fetch(url):
        calls.append(url)
        if url in broken:
            raise OSError("network down")
        return pages[url]
    return fetch, calls


def test_download_takes_links_from_index(tmp_path):
    fetch, calls = make_fetch()
    download(tmp_path / "raw", fetch=fetch)
    assert calls[0] == INDEX and COMBOS in calls and len(calls) == 4
    assert sorted(p.name for p in (tmp_path / "raw").iterdir()) == [
        "oracle_cards.jsonl.gz", "oracle_tags.jsonl.gz", "sources.json", "variants.json.gz"]
    s = json.loads((tmp_path / "raw" / "sources.json").read_text(encoding="utf-8"))
    assert s["oracle_cards.jsonl.gz"]["url"].endswith("oracle_cards-20261225.jsonl.gz")
    assert s["oracle_cards.jsonl.gz"]["updated_at"].startswith("2026-12-25") and len(
        s["variants.json.gz"]["sha256"]) == 64


def test_failed_download_does_not_look_finished(tmp_path):
    fetch, _ = make_fetch(broken={COMBOS})
    with pytest.raises(OSError):
        download(tmp_path / "raw", fetch=fetch)
    assert not (tmp_path / "raw" / "sources.json").exists()


def test_missing_bulk_type_is_named(tmp_path):
    def fetch(url):
        return json.dumps({"data": []}).encode()
    with pytest.raises(ValueError, match="oracle_cards"):
        download(tmp_path / "raw", fetch=fetch)
