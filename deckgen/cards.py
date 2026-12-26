"""Scryfall card -> snapshot card."""
import re

SUPERTYPES = {"Basic", "Legendary", "Snow", "World", "Ongoing", "Host", "Elite", "Token"}
NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}


def _require(source, key, card_name):
    value = source.get(key)
    if value is None:
        raise ValueError(f"missing required field {key!r} on card {card_name!r}")
    return value


def strip_reminders(text):
    """Remove text in parentheses, nested ones included."""
    count = 1
    while count:
        text, count = re.subn(r"\([^()]*\)", "", text)
    return text


def replace_self_names(text, card):
    """The card's own name in its text means the same as "this creature"."""
    names = {card["name"]}
    for face in card["faces"]:
        names.add(face["name"])
        if "Legendary" in face["type_line"] and "," in face["name"]:
            names.add(face["name"].split(",")[0])
    for name in sorted(names, key=lambda n: (-len(n), n)):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "this creature", text)
    return text


def parse_type_line(type_line):
    left, _, right = type_line.partition(" — ")
    words = left.split()
    return ([w for w in words if w in SUPERTYPES],
            [w for w in words if w not in SUPERTYPES],
            right.split())


def _enters_tapped(card):
    text = replace_self_names(strip_reminders(card["faces"][0]["oracle_text"]), card)
    about_self = re.compile(
        r"\b(?:this land|this creature|this artifact|this permanent|it)\b[^.]*?"
        r"\benters?(?: the battlefield)? tapped", re.IGNORECASE)
    found = [s for s in re.split(r"(?<=\.)\s+|\n", text) if about_self.search(s)]
    if not found:
        return "never"
    if any(re.search(r"\b(unless|if)\b", s, re.IGNORECASE) for s in found):
        return "conditional"
    return "always"


def _max_copies(card, supertypes):
    if "Basic" in supertypes:
        return None
    text = " ".join(f["oracle_text"] for f in card["faces"])
    if re.search(r"a deck can have any number of cards named", text, re.IGNORECASE):
        return None
    limit = re.search(r"deck can have up to (\w+) cards named", text, re.IGNORECASE)
    if not limit:
        return 4
    word = limit.group(1).lower()
    if word.isdigit():
        return int(word)
    if word not in NUMBER_WORDS:
        raise ValueError(f"unknown number {word!r} in field 'oracle_text' on card {card['name']!r}")
    return NUMBER_WORDS[word]


def oracle_id_of(raw):
    """The card's oracle_id; a reversible_card keeps it on its faces."""
    name = raw.get("name", "?")
    if raw.get("oracle_id"):
        return raw["oracle_id"]
    ids = {f.get("oracle_id") for f in raw.get("card_faces") or []}
    if len(ids) > 1:
        raise ValueError(f"faces disagree on field 'oracle_id' on card {name!r}")
    if not ids or None in ids:
        raise ValueError(f"missing required field 'oracle_id' on card {name!r}")
    return ids.pop()


def normalize_card(raw):
    name = _require(raw, "name", raw.get("oracle_id", "?"))
    legalities = _require(raw, "legalities", name)
    _require(legalities, "pauper", name)

    raw_faces = raw.get("card_faces") or [raw]
    front = raw_faces[0]
    faces = [{key: _require(face, key, name) for key in ("name", "mana_cost", "type_line", "oracle_text")}
             for face in raw_faces]

    def top_or_front(key):
        value = raw.get(key)
        return value if value is not None else _require(front, key, name)

    cmc = top_or_front("cmc")
    if cmc != int(cmc):
        raise ValueError(f"non-integer field 'cmc' ({cmc}) on card {name!r}")

    supertypes, types, subtypes = parse_type_line(faces[0]["type_line"])
    keywords = sorted(_require(raw, "keywords", name))
    card = {
        "oracle_id": oracle_id_of(raw),
        "name": name,
        "layout": _require(raw, "layout", name),
        "color_identity": _require(raw, "color_identity", name),
        "faces": faces,
        "mana_cost": faces[0]["mana_cost"],
        "mana_value": int(cmc),
        "colors": top_or_front("colors"),
        "supertypes": supertypes,
        "types": types,
        "subtypes": subtypes,
        "keywords": keywords,
        "all_creature_types": "Changeling" in keywords,
        "is_land": "Land" in types,
        "produced_mana": raw.get("produced_mana") or [],
    }
    card["enters_tapped"] = _enters_tapped(card) if card["is_land"] else None
    card["max_copies"] = _max_copies(card, supertypes)
    return card
