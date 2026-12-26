"""Real cards from the snapshot become simulator cards (docs/TASK-4.md).

Never overestimate: a card that does not match a wording listed in the task is a blank.
"""
import re
from dataclasses import dataclass, replace

from ..cards import NUMBER_WORDS, strip_reminders
from .mana import parse_cost
from .model import SimCard

WUBRG = "WUBRG"
BASIC_TYPES = {"Plains": "W", "Island": "U", "Swamp": "B", "Mountain": "R", "Forest": "G"}
# Subtypes that all_creature_types does not include.
NOT_CREATURE_TYPES = {"Aura", "Equipment", "Shrine", "Lesson", "Arcane", "Wastes", *BASIC_TYPES}
CARD_TYPES = {"artifact", "battle", "creature", "enchantment", "instant", "kindred", "land",
              "planeswalker", "sorcery"}
COLOR_WORDS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
REPORTED_ROLES = {"mana_creature", "mana_rock", "ramp", "tutor", "selection", "draw"}


@dataclass(frozen=True)
class Translation:
    deck: list
    plan: tuple
    kinds: dict
    approximated: dict
    ignored: dict


# --------------------------------------------------------------------- reading

def _lines(card):
    """Abilities of the front face, without reminder text; the card's own name is "this card"."""
    face = card["faces"][0]
    text = strip_reminders(face["oracle_text"])
    names = {card["name"], face["name"], face["name"].split(",")[0]}
    for name in sorted(names, key=lambda n: (-len(n), n)):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "this card", text)
    return [line.strip() for line in text.split("\n") if line.strip()]


_ENTERS = re.compile(r"When this (?:creature|artifact|enchantment|card) enters(?: or [^,]+)?, (.+)")


def _is_spell(card):
    return bool({"Instant", "Sorcery"} & set(card["types"]))


def _effects(card):
    """What a tutor or selection wording can stand in: spell text, or "enters" abilities."""
    lines = _lines(card)
    if _is_spell(card):
        return lines
    return [match.group(1) for match in map(_ENTERS.fullmatch, lines) if match]


def _cost_ok(cost):
    if not cost:
        return False
    try:
        parse_cost(cost)
    except ValueError:
        return False
    return True


def _ordered(colors):
    return "".join(c for c in "WUBRGC" if c in colors)


# -------------------------------------------------------------- mana abilities

_SYMBOLS = re.compile(r"\{[WUBRGC]\}(?:(?:, or |, | or )?\{[WUBRGC]\})*")
_FOR_EACH = re.compile(r"\{([WUBRGC])\} for each .+")
_COMBINATION = re.compile(r"(?:X|two|three) mana (?:in any combination of colors|of any one color)\b.*")
_CHOSEN = re.compile(r"(?:\{([WUBRGC])\} or )?one mana of the chosen color")
_RESTRICTED = re.compile(r"spend this mana only|activate only|can't be spent", re.IGNORECASE)


def _chosen_color(other, symbols):
    """The color, other than `other`, with the most symbols in the deck; ties in WUBRG order."""
    return max((c for c in WUBRG if c != other), key=lambda c: symbols[c])


def _mana(card, symbols):
    """(colors, simplified) of the card's "{T}: Add" lines; colors is "" if there are none."""
    colors, simplified = set(), False
    for line in _lines(card):
        if not line.startswith("{T}: Add ") or _RESTRICTED.search(line):
            continue
        added = line[len("{T}: Add "):].split(".")[0]
        if _SYMBOLS.fullmatch(added):
            colors.update(re.findall(r"\{(.)\}", added))
            simplified |= bool(re.search(r"\}\{", added))
        elif match := _FOR_EACH.fullmatch(added):
            colors.add(match.group(1))
            simplified = True
        elif added == "one mana of any color":
            colors.update(WUBRG)
        elif _COMBINATION.fullmatch(added):
            colors.update(WUBRG)
            simplified = True
        elif match := _CHOSEN.fullmatch(added):
            other = match.group(1)
            colors.add(_chosen_color(other, symbols))
            colors.update(other or "")
    return _ordered(colors), simplified


_TAP_ANOTHER = "{T}, Tap an untapped creature you control: Add one mana of any color."


class _Deck:
    """What a card's reading depends on: the other cards of the deck."""

    def __init__(self, entries, plan_names):
        self.entries = entries  # [(snapshot card, count)]
        self.plan_names = plan_names
        self.symbols = dict.fromkeys(WUBRG, 0)
        for card, count in entries:
            if not card["is_land"]:
                for symbol in re.findall(r"\{([^}]*)\}", card["faces"][0]["mana_cost"]):
                    for color in set(symbol) & set(WUBRG):
                        self.symbols[color] += count

    def mana_ability(self, card):
        """(colors, reasons to call it approximated) for a creature or artifact."""
        if not {"Creature", "Artifact"} & set(card["types"]):
            return "", []
        colors, simplified = _mana(card, self.symbols)
        reasons = ["makes more than one mana, counted as one"] if simplified else []
        if _TAP_ANOTHER in _lines(card):
            others = sum(count for other, count in self.entries
                         if other["name"] != card["name"] and "Creature" in other["types"])
            if others >= 15:
                colors = WUBRG
                reasons.append("needs another untapped creature, assumed to be there")
        if colors and "Creature" not in card["types"]:
            reasons.append("works a turn later than the real card")
        return colors, reasons

    # ------------------------------------------------------------------- lands

    def fetched_colors(self, card):
        """Colors of the basic lands of this deck that a land can sacrifice itself for."""
        colors = set()
        for line in _lines(card):
            match = _FETCH.match(line)
            if not match:
                continue
            wanted = match.group(1)
            if wanted != "land" and not _BASIC_LIST.fullmatch(wanted):
                continue
            types = set(re.findall("|".join(BASIC_TYPES), wanted))
            for other, _ in self.entries:
                if (other["is_land"] and "Basic" in other["supertypes"]
                        and (wanted == "land" or types & set(other["subtypes"]))):
                    colors.update(self.own_colors(other)[0])
        return _ordered(colors)

    def own_colors(self, land):
        """(colors, simplified) a land makes by itself."""
        colors, simplified = _mana(land, self.symbols)
        types = {BASIC_TYPES[t] for t in land["subtypes"] if t in BASIC_TYPES}
        return _ordered(types | set(colors)), simplified

    def land(self, card):
        """(SimCard, reasons to call it approximated); kind is blank if it gives no mana."""
        name = card["name"]
        fetched = self.fetched_colors(card)
        if fetched:
            return (SimCard(name, "land", colors=fetched, tapped=True),
                    ["searches for a basic land, played as a tapped land"])
        colors, simplified = self.own_colors(card)
        if not colors:
            return SimCard(name, "blank"), []
        reasons = ["makes more than one mana, counted as one"] if simplified else []
        if card["enters_tapped"] == "conditional":
            reasons.append("enters tapped only sometimes, always played tapped")
        return SimCard(name, "land", colors=colors, tapped=card["enters_tapped"] != "never"), reasons

    # ------------------------------------------------------------------ tutors

    def matching(self, wanted):
        """Names of the deck's cards a filter matches, or None if the filter is not understood."""
        test = _filter(wanted)
        if test is None:
            return None
        return frozenset(card["name"] for card, _ in self.entries if test(card))

    def tutor(self, card):
        """(cost, finds) or None."""
        for line in _lines(card):
            match = re.fullmatch(r"Transmute ((?:\{[^}]*\})+)", line)
            if match:
                value = card["mana_value"]
                return match.group(1), frozenset(
                    other["name"] for other, _ in self.entries if other["mana_value"] == value)
        if _never_a_finder(card):
            return None
        for line in _effects(card):
            match = _SEARCH.fullmatch(line)
            if match:
                finds = self.matching(match.group(1))
                if finds is not None:
                    return card["faces"][0]["mana_cost"], finds
        return None

    # --------------------------------------------------------------- selection

    def selection(self, card):
        """(SimCard fields, reasons to call it approximated) or None."""
        if _never_a_finder(card):
            return None
        lines, effects = _lines(card), _effects(card)
        found = None
        for line in effects:
            result = self.selection_line(line, lines)
            if result is None and _LOOKS.match(line):
                return None  # looks at the top cards in a way that is not listed
            found = found or result
        return found

    def selection_line(self, line, lines):
        def fields(looks=0, takes=1, draws=0, finds=None):
            return {"looks": looks, "takes": takes, "draws": draws, "finds": finds}

        if (match := _ONE_OF.match(line)) and (n := _number(match.group(1))) is not None:
            return fields(n), []

        match = _CHOOSE.match(line)
        if match and _CHOSEN_TYPE in line and (n := _number(match.group(1))) is not None:
            return fields(n, n, finds=self.matching("creature card")), ["always chooses creature"]

        match = _TWO_FILTERS.match(line)
        if match and (n := _number(match.group(1))) is not None:
            first, second = self.matching(match.group(2)), self.matching(match.group(3))
            if first is not None and second is not None:
                return fields(n, 2, finds=first | second), ["may take two cards of one kind"]

        match = _ONE_FILTER.match(line)
        if match and (n := _number(match.group(1))) is not None:
            finds = self.matching(match.group(2))
            if finds is not None:
                return fields(n, finds=finds), []

        match = _ANY_NUMBER.match(line)
        if match and (n := _number(match.group(1))) is not None:
            finds = self.matching(match.group(2))
            if finds is not None:
                return fields(n, n, finds=finds), []

        match = _REORDER.match(line)
        if match and (n := _number(match.group(1))) is not None:
            if any(other != line and other.startswith("Draw a card.") for other in lines):
                return fields(n), []

        match = _SCRY.match(line)
        if match:
            n, k = _number(match.group(1)), _number(match.group(2))
            if n is not None and k is not None:
                return fields(n + k, k), ["scry and draw, played as choosing from the top cards"]

        match = _DRAW.match(line)
        if match and (k := _number(match.group(1))) is not None:
            reasons = ["draws without discarding"] if "discard" in line.lower() else []
            return fields(draws=k, finds=frozenset()), reasons
        return None


# -------------------------------------------------------------------- wordings

_FETCH = re.compile(
    r"(?:\{T\}, Sacrifice this (?:land|card): |When this (?:land|card) enters, sacrifice it\. When you do, )"
    r"[Ss]earch your library for a basic (.+?) card, put it onto the battlefield tapped, then shuffle")
_BASIC = "(?:Plains|Island|Swamp|Mountain|Forest)"
_BASIC_LIST = re.compile(rf"{_BASIC}(?:(?:, or |, | or ){_BASIC})*")

_SEARCH = re.compile(
    r"(?:[Yy]ou may )?[Ss]earch your library for an? (.+? cards?(?: with [^,.]+)?), "
    r"(?:reveal (?:it|that card), )?put (?:it|that card) into your hand, then shuffle\.")

_N = r"(\w+)"
_TOP = rf"(?:(?:[Yy]ou may )?(?:[Ll]ook at|[Rr]eveal) )the top {_N} cards?\b"
_LOOKS = re.compile(r"(?:you may )?(?:look at|reveal) (?:the top|cards from the top)", re.IGNORECASE)
# The sentence that looks at the cards, then the one that takes from them.
_TAKE = _TOP + r"[^.]*\. You may (?:reveal|put) "
_INTO_HAND = r" from among them (?:and put (?:it|them) )?into your hand\."
_ONE_OF = re.compile(_TOP + r"(?: of your library)?\. Put one of them into your hand and (?:the rest|the other)\b")
_CHOOSE = re.compile(rf"Choose creature or land\. Reveal the top {_N} cards?\b")
_CHOSEN_TYPE = "Put all cards of the chosen type revealed this way into your hand"
_TWO_FILTERS = re.compile(_TAKE + r"an? (.+? card) and/or an? (.+? card(?: with [^.]+?)?)" + _INTO_HAND)
_ONE_FILTER = re.compile(_TAKE + r"an? (.+?)" + _INTO_HAND)
_ANY_NUMBER = re.compile(
    _TOP + r"[^.]*\. You may reveal any number of (.+?) from among them "
    r"and put the revealed cards into your hand\.")
_REORDER = re.compile(_TOP + r"[^.]*, then put them back in any order\.")
_SCRY = re.compile(rf"(?:Scry|Surveil) {_N}, then draw {_N} cards?\.")
_DRAW = re.compile(
    rf"(?:(?:You may|You|Target player) )?[Dd]raws? {_N} cards?(?:\.|(?:, then discard| and )[^.]*\.)")


def _number(word):
    word = word.lower()
    if word == "a":
        return 1
    if word.isdigit():
        return int(word)
    return NUMBER_WORDS.get(word)


def _never_a_finder(card):
    lines = _lines(card)
    if any(line.startswith(("As an additional cost", "Enchant ")) for line in lines):
        return True
    other_target = re.compile(r"\btarget(?! (?:player|opponent)s?\b)", re.IGNORECASE)
    return _is_spell(card) and any(other_target.search(line) for line in lines)


# --------------------------------------------------------------------- filters

def _filter(text):
    """A test for "<alternatives> card(s)[ with <condition>]", or None if a word is unknown."""
    match = re.fullmatch(r"(.+?) cards?(?: with (.+))?", text)
    if not match:
        return None
    alternatives = []
    for alternative in re.split(r", or |, | or ", match.group(1)):
        words = [_word(word) for word in alternative.split()]
        if not words or None in words:
            return None
        alternatives.append(words)
    condition = lambda card: True
    if match.group(2) is not None:
        condition = _condition(match.group(2))
        if condition is None:
            return None
    return lambda card: condition(card) and any(all(word(card) for word in words) for words in alternatives)


def _word(word):
    if word in CARD_TYPES:
        return lambda card: word.title() in card["types"]
    if word == "permanent":
        return lambda card: not _is_spell(card)
    if word in ("basic", "legendary", "snow"):
        return lambda card: word.title() in card["supertypes"]
    if word in COLOR_WORDS:
        return lambda card: COLOR_WORDS[word] in _colors(card)
    if re.fullmatch(r"[A-Z][A-Za-z'-]+", word):
        return lambda card: word in card["subtypes"] or (
            card["all_creature_types"] and word not in NOT_CREATURE_TYPES)
    return None


def _colors(card):
    """Colors of the front face: a split card also lists those of its other half."""
    if card["layout"] == "split":
        return set(card["faces"][0]["mana_cost"]) & set(WUBRG)
    return set(card["colors"])


def _condition(text):
    match = re.fullmatch(r"mana value (\d+)(?: or (less|greater))?", text)
    if match:
        value, side = int(match.group(1)), match.group(2)
        if side == "less":
            return lambda card: card["mana_value"] <= value
        if side == "greater":
            return lambda card: card["mana_value"] >= value
        return lambda card: card["mana_value"] == value
    if not re.fullmatch(r"[a-z]+(?: strike)?", text):
        return None

    def has_keyword(card):
        if text not in (keyword.casefold() for keyword in card["keywords"]):
            return False
        # Keywords are listed for the whole card: the other face must not count.
        return len(card["faces"]) == 1 or any(
            re.match(rf"(?:[^.]*, )?{text}\b", line, re.IGNORECASE) for line in _lines(card))

    return has_keyword


# ----------------------------------------------------------------- translation

def _translate_card(deck, card, core, support):
    """(SimCard, approximated reasons) for one card."""
    name, cost = card["name"], card["faces"][0]["mana_cost"]
    if card["is_land"]:
        return deck.land(card)

    colors, reasons = deck.mana_ability(card)
    if name in core or (name in support and not colors):
        if not _cost_ok(cost):
            raise ValueError(f"plan card {name!r} has no supported mana cost: {cost!r}")
        return SimCard(name, "core", cost=cost, colors=colors), reasons
    blank = SimCard(name, "blank", cost=cost if _cost_ok(cost) else "")
    if colors:
        if not _cost_ok(cost):
            if name in support:
                raise ValueError(f"plan card {name!r} has no supported mana cost: {cost!r}")
            return blank, []
        return SimCard(name, "mana_creature", cost=cost, colors=colors), reasons

    tutor = deck.tutor(card)
    if tutor:
        found_cost, finds = tutor
        if _cost_ok(found_cost) and finds & deck.plan_names:
            return SimCard(name, "tutor", cost=found_cost, finds=finds), []
        return blank, []
    selection = deck.selection(card)
    if selection and _cost_ok(cost):
        fields, reasons = selection
        result = SimCard(name, "selection", cost=cost, **fields)
        if result.covers(deck.plan_names):
            return result, reasons
    return blank, []


def _has_reported_role(card):
    return any(entry["role"] in REPORTED_ROLES for entry in card["roles"])


def _ignored_reason(deck, card, sim):
    """Why a blank could matter to the plan, or None if it could not."""
    if card["is_land"]:
        return "land without usable mana"
    if not _cost_ok(card["faces"][0]["mana_cost"]):
        found = deck.tutor(card) or deck.selection(card)
        if found or _has_reported_role(card):
            return "mana cost is not supported"
        return None
    if deck.tutor(card) or deck.selection(card):
        return "finds no card of the plan"
    if _has_reported_role(card):
        return "wording is not supported"
    return None


def translate(deck, plan, snapshot, support=()):
    counts, cards = {}, {}
    for written, count in deck.items():
        card = snapshot.find_card(written)
        if card is None:
            raise ValueError(f"unknown card {written!r}")
        cards[card["name"]] = card
        counts[card["name"]] = counts.get(card["name"], 0) + count

    def full(written):
        card = snapshot.find_card(written)
        return written if card is None else card["name"]

    steps = tuple(replace(step, card=full(step.card) if isinstance(step.card, str)
                          else tuple(map(full, step.card))) for step in plan)
    core, supporting = set(), set()
    for i, step in enumerate(steps):
        (supporting if i in support else core).update(
            (step.card,) if isinstance(step.card, str) else step.card)

    context = _Deck([(cards[name], counts[name]) for name in counts], frozenset(core | supporting))
    sim_deck, kinds, approximated, ignored = [], {}, {}, {}
    for name, count in counts.items():
        sim, reasons = _translate_card(context, cards[name], core, supporting)
        sim_deck.extend([sim] * count)
        kinds[name] = sim.kind
        if sim.kind == "blank":
            reason = _ignored_reason(context, cards[name], sim)
            if reason:
                ignored[name] = reason
        elif reasons:
            approximated[name] = "; ".join(reasons)
    return Translation(sim_deck, steps, kinds, approximated, ignored)
