"""Costs and payment. A source is a string of the colors it can make one mana of."""
import re
from functools import lru_cache

_SYMBOL = re.compile(r"\{(\d+|[WUBRGC]|[WUBRG]/[WUBRG])\}")


@lru_cache(maxsize=None)
def parse_cost(cost):
    """(mana value, pips). A pip is a string of the colors that can pay for it."""
    generic, pips, end = 0, [], 0
    for match in _SYMBOL.finditer(cost):
        if match.start() != end:
            break
        end = match.end()
        symbol = match.group(1)
        if symbol.isdigit():
            generic += int(symbol)
        elif len(symbol) == 3 and symbol[0] == symbol[2]:
            raise ValueError(f"unsupported mana cost {cost!r}")
        else:
            pips.append(symbol.replace("/", ""))
    if end != len(cost):
        raise ValueError(f"unsupported mana cost {cost!r}")
    return generic + len(pips), tuple(pips)


def mana_value(cost):
    return parse_cost(cost)[0]


def color_count(source):
    """How many colors a source makes; colorless is not a color."""
    return len(set(source) - {"C"})


def _matched(pips, sources):
    """For each source in order: does it get a pip of its own? (augmenting paths)"""
    owner = [None] * len(pips)

    def assign(source, seen):
        for i, pip in enumerate(pips):
            if i not in seen and any(color in sources[source] for color in pip):
                seen.add(i)
                if owner[i] is None or assign(owner[i], seen):
                    owner[i] = source
                    return True
        return False

    return [assign(source, set()) for source in range(len(sources))]


@lru_cache(maxsize=1 << 16)
def _can_pay(cost, sources):
    value, pips = parse_cost(cost)
    return len(sources) >= value and sum(_matched(pips, sources)) == len(pips)


def can_pay(cost, sources):
    return _can_pay(cost, tuple(sources))


@lru_cache(maxsize=1 << 16)
def _pay(cost, sources):
    if not _can_pay(cost, sources):
        return None
    value, pips = parse_cost(cost)
    order = sorted(range(len(sources)), key=lambda i: (color_count(sources[i]), i))
    taken = []
    for position, index in enumerate(order):
        if len(taken) == value:
            break
        forced = [sources[i] for i in taken] + [sources[index]]
        later = [sources[i] for i in order[position + 1:]]
        if len(forced) + len(later) < value:
            continue
        # The forced sources are matched first, so as many of them as possible hold a pip.
        matched = _matched(pips, forced + later)
        generic_left = value - len(pips) - (len(forced) - sum(matched[:len(forced)]))
        if sum(matched) == len(pips) and generic_left >= 0:
            taken.append(index)
    return tuple(sorted(taken))


def pay(cost, sources):
    """Sorted indices of the sources to use, or None."""
    return _pay(cost, tuple(sources))
