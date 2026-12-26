"""Deck files and how often their plan works (docs/TASK-4.md)."""
import tomllib
from dataclasses import dataclass

from .sim import AGGRESSIVE, MODERATE, Step, simulate
from .sim.translate import translate

MIN_DECK = 60


@dataclass(frozen=True)
class DeckFile:
    name: str
    main: dict
    plan: tuple
    support: tuple


def _check_keys(table, where, required, optional=()):
    if not isinstance(table, dict):
        raise ValueError(f"{where} must be a table")
    missing = [k for k in required if k not in table]
    unknown = [k for k in table if k not in required and k not in optional]
    if missing:
        raise ValueError(f"{where}: missing key {missing[0]!r}")
    if unknown:
        raise ValueError(f"{where}: unknown key {unknown[0]!r}")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def load_deck(path):
    with open(path, "rb") as f:
        data = tomllib.load(f)
    _check_keys(data, "deck file", ("name", "main", "plan"))
    if not isinstance(data["name"], str):
        raise ValueError("name must be a string")
    if not isinstance(data["main"], dict):
        raise ValueError("main must be a table")
    for name, count in data["main"].items():
        if not _is_int(count) or count < 1:
            raise ValueError(f"count of {name!r} must be a positive integer, not {count!r}")
    if not isinstance(data["plan"], list) or not data["plan"]:
        raise ValueError("plan must be a list of steps")

    plan, support = [], []
    for i, step in enumerate(data["plan"]):
        where = f"plan step {i}"
        _check_keys(step, where, ("turn", "cards"), ("needs", "wait", "unlimited", "support"))
        cards, needs = step["cards"], step.get("needs")
        if not _is_int(step["turn"]):
            raise ValueError(f"{where}: turn must be an integer")
        if not isinstance(cards, list) or not cards or not all(isinstance(c, str) for c in cards):
            raise ValueError(f"{where}: cards must be a list of names")
        if needs is not None and (not isinstance(needs, list) or not all(map(_is_int, needs))):
            raise ValueError(f"{where}: needs must be a list of step indices")
        for key in ("wait", "unlimited", "support"):
            if not isinstance(step.get(key, False), bool):
                raise ValueError(f"{where}: {key} must be true or false")
        plan.append(Step(step["turn"], tuple(cards), needs=needs, wait=step.get("wait", False),
                         unlimited=step.get("unlimited", False)))
        if step.get("support", False):
            support.append(i)
    return DeckFile(data["name"], dict(data["main"]), tuple(plan), tuple(support))


def check_deck(deck_file, snapshot):
    """One message per problem."""
    problems = []
    total = sum(deck_file.main.values())
    if total < MIN_DECK:
        problems.append(f"the deck has {total} cards, at least {MIN_DECK} are needed")
    counts, cards = {}, {}
    for written, count in deck_file.main.items():
        card = snapshot.find_card(written)
        if card is None:
            problems.append(f"{written!r} is not legal in Pauper, or unknown")
            continue
        cards[card["name"]] = card
        counts[card["name"]] = counts.get(card["name"], 0) + count
    for name, count in counts.items():
        limit = cards[name]["max_copies"]
        if limit is not None and count > limit:
            problems.append(f"{count} copies of {name!r}, at most {limit} are allowed")
    for i, step in enumerate(deck_file.plan, 1):
        found = (snapshot.find_card(written) for written in step.card)
        if not any(card is not None and card["name"] in counts for card in found):
            problems.append(f"plan step {i}: none of its cards ({', '.join(step.card)}) is in the deck")
    return problems


def goldfish(deck_file, snapshot, games=20000, seed=1):
    problems = check_deck(deck_file, snapshot)
    result = {"name": deck_file.name, "problems": problems}
    if problems:
        return result
    translation = translate(deck_file.main, deck_file.plan, snapshot, support=deck_file.support)
    horizon = translation.plan[-1].turn + 3
    for key, rule in (("moderate", MODERATE), ("aggressive", AGGRESSIVE)):
        result[key] = simulate(translation.deck, translation.plan, rule, games=games, seed=seed,
                               first="both", horizon=horizon)
    result["best_rule"] = ("aggressive" if result["aggressive"]["on_time"] > result["moderate"]["on_time"]
                           else "moderate")
    for key in ("kinds", "approximated", "ignored"):
        result[key] = getattr(translation, key)
    return result


_RULES = {
    "moderate": "keep hands by their lands, look for a combo piece in the first one",
    "aggressive": "keep hands by their lands, look for a combo piece in the first two",
}


def _reason(reason):
    kind, _, names = reason.partition(":")
    if kind == "missing":
        return "no card in hand: " + names.replace("|", " or ")
    return {"wait": "a needed step was cast too late", "mana": "not enough mana",
            "color": "wrong colors of mana", "tempo": "the mana was spent elsewhere"}[kind]


def format_report(result):
    best = result[result["best_rule"]]
    lines = [result["name"], "",
             f"Best mulligan rule: {result['best_rule']} ({_RULES[result['best_rule']]})",
             f"Plan on time: {best['on_time']:.1%} (+/- {best['stderr']:.1%}, {best['games']} games)",
             "", "Plan complete by turn:"]
    lines += [f"  turn {turn}: {share:.1%}" for turn, share in best["by_turn"].items()]
    lines += ["", "Main reasons of failure (share of all games):"]
    lines += [f"  {share:.1%}  {_reason(reason)}" for reason, share in list(best["failures"].items())[:5]]
    for key, title in (("approximated", "Simplified:"), ("ignored", "Ignored:")):
        lines += ["", title]
        lines += [f"  {name}: {reason}" for name, reason in sorted(result[key].items())] or ["  nothing"]
    return "\n".join(lines)
