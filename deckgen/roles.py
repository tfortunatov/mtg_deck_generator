"""Card roles: from Scryfall tags and from rules text."""
import re
import tomllib

from .cards import parse_type_line, replace_self_names, strip_reminders
from .sources import iter_jsonl

WEIGHTS = ("weak", "median", "strong", "very_strong")

I = re.IGNORECASE
NUMBER = r"(?:\d+|X|one|two|three|four|five|six|seven|eight|nine|ten)"
MANY = r"(?:[2-9]|\d\d+|X|two|three|four|five|six|seven|eight|nine|ten|twenty|that many)"

# ---------------------------------------------------------------- text rules

LAND_WORDS = {"land", "lands", "forest", "forests", "plains", "island", "islands", "swamp", "swamps",
              "mountain", "mountains", "gate", "gates", "desert", "deserts", "cave", "caves",
              "locus", "lair", "town", "sphere", "urza's", "mine", "power-plant", "tower"}
FILLER = {"a", "an", "up", "to", "one", "two", "three", "four", "five", "x", "that", "many", "basic",
          "snow", "nonbasic", "card", "cards", "or", "and", "and/or", "any", "number", "of"}

SEARCH = re.compile(
    r"\bsearch your (?:(?:graveyard|hand)(?:,| and/or| and| or)+ )*library"
    r"(?:(?:,| and/or| and| or)+ (?:your )?(?:graveyard|hand))* for ([^.]*)", I)


def _search_kinds(obj):
    """What is searched for: (any lands among it, any non-lands among it)."""
    obj = re.split(r"(?:,| and| then)\s+(?:reveals?|puts?|exiles?|then|shuffles?)\b"
                   r"|\s+(?:with|named|that)\b(?! many)", obj, flags=I)[0]
    words = [w for w in re.findall(r"[\w'/-]+", obj.lower()) if w not in FILLER and not w.isdigit()]
    land = any(w in LAND_WORDS for w in words)
    return land, not words or any(w not in LAND_WORDS for w in words)


def _ramp(lines):
    for line in lines:
        for m in SEARCH.finditer(line):
            if _search_kinds(m.group(1))[0] and re.search(r"onto the battlefield", line[m.start():], I):
                return True
    return False


def _tutor(lines):
    return any(_search_kinds(m.group(1))[1] for line in lines for m in SEARCH.finditer(line))


def _mana_ability(lines):
    for line in lines:
        cost, colon, effect = re.sub(r'"[^"]*"', "", line).partition(":")
        if (colon and "{T}" in cost and not re.search(r"\bsacrifice\b", cost, I)
                and re.search(r"\badd\b[^.]*(?:mana\b|\{[WUBRGCS0-9X]\})", effect, I)):
            return True
    return False


def _selection(lines):
    patterns = (
        rf"\b(?:scry|scries|surveil|surveils) {NUMBER}\b",
        rf"\b(?:look at|reveal) the top {MANY} cards of your library",
        r"\breveal cards from the top of your library until",
        r"\blook at the top X cards",
    )
    return any(re.search(p, line, I) for line in lines for p in patterns)


DRAW = re.compile(
    rf"\bdraw(s?) (?:(?:up to )?(?:a|an additional|that many|{NUMBER})(?: additional)? cards?\b"
    r"|cards equal\b)", I)


def _draw(lines):
    for line in lines:
        for sentence in re.split(r"(?<=\.)\s+", line):
            for m in DRAW.finditer(sentence):
                before = sentence[:m.start()]
                if re.search(r"\b(?:whenever|when|if|as) (?:you|a player|an opponent) (?:would )?$", before, I):
                    continue
                if m.group(1):  # "draws": someone named in the sentence draws
                    who = re.findall(r"\b(each player|target player|you|opponents?|that player|"
                                     r"controller|owner)\b", before, I)
                    if who and who[-1].lower() in ("each player", "target player", "you"):
                        return True
                elif not re.search(r"\b(?:opponents?|that player|controller|owner|they) (?:may )?$", before, I):
                    return True
    return False


def _yours(phrase):
    return bool(re.search(r"\byou (?:both )?(?:own and )?control\b|\byou own\b", phrase, I))


def _removal(lines):
    for line in lines:
        blink = re.search(r"\breturn (?:it|them|that card|those cards|the exiled cards?) to the battlefield", line, I)
        for m in re.finditer(r"\b(destroy|exile)s? ((?:(?:up to \w+|any number of|another|other) )*"
                             r"(?:target|all|each)\b[^.]*)", line, I):
            verb, obj = m.group(1).lower(), m.group(2)
            obj = re.split(r",? then |\band (?:you|its|gain|draw|create|return)\b|\buntil\b|\bunless\b",
                           obj, flags=I)[0]
            if _yours(obj) or re.search(r"\b(?:cards?|graveyards?|spells?|library|libraries|hand)\b", obj, I):
                continue
            if verb == "exile" and blink and not re.search(r"\buntil\b", line, I):
                continue
            return True
        for m in re.finditer(
                r"(?<!would )\bdeals? [^.]*?damage[^.]*? (?:to|among) (?:each of )?"
                r"(any target|(?:(?:up to \w+|another|other|one or two|one, two, or three|any number of) )*"
                r"(?:targets?\b|each\b|all\b)[^.]*)", line, I):
            target = m.group(1)
            if target.lower() == "any target":
                return True
            if re.search(r"\bcreatures?\b|^(?:(?!target \w)[^.])*\btargets\b|any other target", target, I) \
                    and not _yours(target):
                return True
        if re.search(r"\btarget creature(?! you control)[^.]*?\bdeals damage to itself\b", line, I):
            return True
        if re.search(r"\bfights? (?:(?:up to one|another) )*target creature(?! you control)", line, I):
            return True
        for m in re.finditer(
                r"\b((?:target|enchanted|all|each) [^.]*?creatures?|creatures)\b([^.]*?) gets? "
                r"(?:an additional )?-(?:\d+|X)/-(?:[1-9]\d*|X)", line, I):
            if not _yours(m.group(1) + m.group(2)):
                return True
    return False


def _counterspell(lines):
    return any(re.search(r"\bcounter (?:up to one )?(?:other )?target [^.]*?\b(?:spell|ability)", line, I)
               for line in lines)


def _protection(lines):
    pattern = re.compile(
        r"\b(target [^.]*?(?:creature|permanent)s?|(?:creatures?|permanents?|(?!unless\b)\w{3,}s) you control|"
        r"enchanted (?:creature|permanent)|equipped creature|that creature|it|they)\b"
        r"([^.]*?)\b(?:gains?|has|have|gets?)\b[^.]*?\b(?:hexproof|shroud|indestructible|protection from)\b", I)
    for line in lines:
        for m in pattern.finditer(line):
            if re.search(r"opponents? controls?|you don't control", m.group(1) + m.group(2), I):
                continue
            # "it gains" with no earlier target refers to the card itself.
            if m.group(1).lower() in ("it", "they") and not re.search(
                    r"\b(?:target|enchanted|equipped|you control)\b", line[:m.start()], I):
                continue
            return True
    return False


def _sacrifice_outlet(lines):
    for line in lines:
        cost, colon, _ = re.sub(r'"[^"]*"', "", line).partition(":")
        if not colon:
            continue
        for part in re.split(r",| and |—", cost):
            m = re.match(r"\s*sacrifice (?!(?:this|it)\b)(.+)", part, I)
            if m and not re.fullmatch(
                    r"(?:a|an|another|\w+) (?:lands?|forests?|islands?|swamps?|mountains?|plains|"
                    r"enchantments?|auras?)\s*", m.group(1), I):
                return True
    return False


def _recursion(lines):
    destination = r"(?:to your hand|(?:to|onto) the battlefield|to its owner's hand)"
    for line in lines:
        if re.search(rf"\b(?:return|put)s?\b[^.]*?\bfrom (?:your|a) graveyard\b[^.]*?\b{destination}", line, I):
            return True
        if re.search(r"\b(?:choose|target)\b[^.]*?\bcards? (?:in|from) your graveyard\b", line, I) and re.search(
                rf"\b(?:return|put) (?:it|them|that card|those cards)\b[^.]*?{destination}", line, I):
            return True
        if re.search(rf"\bwhen this creature dies, (?:you may )?return (?:it|this card) {destination}", line, I):
            return True
    return False


def _untap(lines):
    pattern = re.compile(
        r"(?<!n't )(?<!not to )\buntaps? (?:this (?:creature|artifact|permanent|land)|it\b|them\b|those\b|that\b|"
        r"target\b|all\b|each\b|up to\b|another\b|enchanted\b|equipped\b|(?:one or two|two|X) target\b|"
        r"(?:a|an) )", I)
    return any(pattern.search(line) for line in lines)


TEXT_RULES = {
    "ramp": _ramp, "tutor": _tutor, "selection": _selection, "draw": _draw, "removal": _removal,
    "counterspell": _counterspell, "protection": _protection, "sacrifice_outlet": _sacrifice_outlet,
    "recursion": _recursion, "untap": _untap,
}


def rule_roles(card):
    found = set()
    if "Transmute" in card["keywords"]:
        found.add("tutor")
    front_is_land = "Land" in parse_type_line(card["faces"][0]["type_line"])[1]
    for face in card["faces"]:
        lines = replace_self_names(strip_reminders(face["oracle_text"]), card).split("\n")
        found |= {role for role, rule in TEXT_RULES.items() if rule(lines)}
        types = parse_type_line(face["type_line"])[1]
        if "Land" not in types and _mana_ability(lines):
            if "Creature" in types:
                found.add("mana_creature")
            elif "Artifact" in types:
                found.add("mana_rock")
    if front_is_land:  # a land that fetches a land replaces itself and adds no mana
        found.discard("ramp")
    return found


# ---------------------------------------------------------------- tags


class Tags:
    """Scryfall tags with the hierarchy expanded."""

    def __init__(self, rows):
        self.tags = {}
        for row in rows:
            for key in ("id", "slug", "label"):
                if row.get(key) is None:
                    raise ValueError(f"oracle_tags: no field {key!r} on tag {row.get('slug') or row.get('id')!r}")
            if row["id"] in self.tags:
                raise ValueError(f"oracle_tags: tag {row['slug']!r} appears twice")
            self.tags[row["id"]] = row
        # A link counts if either side states it.
        self.children = {tag_id: set() for tag_id in self.tags}
        for tag_id, tag in self.tags.items():
            for child in tag.get("child_ids") or []:
                if child in self.tags:
                    self.children[tag_id].add(child)
            for parent in tag.get("parent_ids") or []:
                if parent in self.tags:
                    self.children[parent].add(tag_id)
        self.by_slug, self.by_alias = {}, {}
        for tag_id, tag in self.tags.items():
            self.by_slug.setdefault(tag["slug"], set()).add(tag_id)
            for alias in tag.get("aliases") or []:
                self.by_alias.setdefault(alias, set()).add(tag_id)

    @classmethod
    def load(cls, path):
        return cls(iter_jsonl(path))

    def find(self, name):
        """Tags by name: slugs first, then aliases."""
        return self.by_slug.get(name) or self.by_alias.get(name) or set()

    def descendants(self, ids):
        """The tags and all their descendants; cycles are harmless."""
        seen, stack = set(), list(ids)
        while stack:
            tag_id = stack.pop()
            if tag_id not in seen:
                seen.add(tag_id)
                stack.extend(self.children[tag_id])
        return seen

    def card_weights(self, pool):
        """oracle_id -> {tag_id: weight} for pool cards, plus the unknown weights."""
        cards, unknown = {}, set()
        for tag_id, tag in self.tags.items():
            for tagging in tag.get("taggings") or []:
                weight = tagging.get("weight")
                if weight not in WEIGHTS:
                    unknown.add(str(weight))
                oracle_id = tagging.get("oracle_id")
                if oracle_id in pool:
                    weights = cards.setdefault(oracle_id, {})
                    weights[tag_id] = strongest([weights.get(tag_id, str(weight)), str(weight)])
        return cards, sorted(unknown)


def strongest(weights):
    """The strongest weight; an unknown one is weakest."""
    return max(weights, key=lambda w: (WEIGHTS.index(w) if w in WEIGHTS else -1, w))


def load_config(path):
    with open(path, "rb") as f:
        config = tomllib.load(f)
    for role, spec in config.items():
        if spec.get("rule") not in ("always", "fallback"):
            raise ValueError(f"{path.name}: role {role!r}: rule must be 'always' or 'fallback'")
        if role not in TEXT_RULES and role not in ("mana_creature", "mana_rock"):
            raise ValueError(f"{path.name}: no text rule for role {role!r}")
    return config


def role_tag_sets(config, tags):
    """Role -> set of tags (include with descendants minus exclude with descendants), plus unknown names."""
    sets, unknown = {}, set()

    def expand(names):
        ids = set()
        for name in names:
            found = tags.find(name)
            if not found:
                unknown.add(name)
            ids |= found
        return tags.descendants(ids)

    for role, spec in config.items():
        sets[role] = expand(spec.get("include", [])) - expand(spec.get("exclude", []))
    return sets, sorted(unknown)


def assign_roles(card, weights, config, tag_sets, tags):
    """Return the role entries, the roles from tags and the roles found by rules."""
    from_tags = {}
    for role, ids in tag_sets.items():
        hit = ids & weights.keys()
        if hit:
            from_tags[role] = {
                "role": role, "source": "tag", "weight": strongest([weights[t] for t in hit]),
                "tags": sorted(tags.tags[t]["slug"] for t in hit),
            }
    from_rules = rule_roles(card) & config.keys()
    entries = dict(from_tags)
    for role in from_rules:
        if role not in entries and (config[role]["rule"] == "always" or not from_tags):
            entries[role] = {"role": role, "source": "rule", "weight": None, "tags": []}
    return [entries[r] for r in sorted(entries)], set(from_tags), from_rules
