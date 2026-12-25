"""Read the downloaded files: gzip is detected by the first bytes, not by the name."""
import gzip
import hashlib
import json

CARDS_FILE = "oracle_cards.jsonl.gz"
TAGS_FILE = "oracle_tags.jsonl.gz"
COMBOS_FILE = "variants.json.gz"
SOURCES_FILE = "sources.json"


def open_maybe_gzip(path):
    with open(path, "rb") as f:
        magic = f.read(2)
    return gzip.open(path, "rb") if magic == b"\x1f\x8b" else open(path, "rb")


def iter_jsonl(path):
    """Objects from a one-JSON-per-line file."""
    try:
        with open_maybe_gzip(path) as f:
            for number, line in enumerate(f, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError(f"line {number} is not an object")
                yield row
    except (ValueError, EOFError, gzip.BadGzipFile) as e:
        raise ValueError(f"{path.name}: {e}") from e


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()
