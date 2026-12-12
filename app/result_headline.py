"""Results page: the one line that sets friend votes against the must-have check.

The product's point is that friends often vote on taste while the page may not back what the
shopper needs. This line says that out loud, e.g.
"4 of 5 friends say buy it, but 1 of your 3 must-haves is unconfirmed."
"""
from __future__ import annotations

from core.schemas import DecisionResult


def _all(n: int) -> str:
    return "your must-have" if n == 1 else f"all {n} of your must-haves"


def headline(result: DecisionResult) -> str:
    votes = result.vote_counts
    total = sum(votes.get(k, 0) for k in ("support", "against", "not_sure"))
    yes = votes.get("support", 0)
    n = len(result.checks)
    not_met = sum(c.status == "not_met" for c in result.checks)
    unknown = sum(c.status == "not_stated" for c in result.checks)

    if not_met:
        gap = ("your must-have is not met" if n == 1 else
               f"{not_met} of your {n} must-haves {'is' if not_met == 1 else 'are'} not met")
    elif n and unknown == n:
        gap = "your must-have isn't on the page" if n == 1 else f"none of your {n} must-haves are confirmed"
    elif unknown:
        gap = ("your must-have isn't on the page" if n == 1 else
               f"{unknown} of your {n} must-haves {'isn' if unknown == 1 else 'aren'}'t on the page")
    else:
        gap = ""

    picks = votes.get("preference", 0)
    if total == 0 and picks:
        friends = f"{picks} friend{'s' if picks != 1 else ''} picked this as their favorite"
        if not n:
            return f"{friends}."
        return f"{friends}, but {gap}." if gap else f"{friends}, and the page backs {_all(n)}."
    if total == 0:
        friends = "No friends have voted yet"
        if not n:
            return f"{friends}, and no hard requirements were set."
        return f"{friends}, and {gap}." if gap else f"{friends}. {_all(n).capitalize()} are met."

    friends = f"{yes} of {total} friends say buy it"
    if not gap:
        no = votes.get("against", 0)
        context = "all specified requirements are met" if n else "no hard requirements were set"
        if no * 2 > total:
            return f"{no} of {total} friends say not to buy, and {context}."
        if yes * 2 <= total:
            return f"Friends have no clear majority, and {context}."
        if not n:
            return f"{friends}; no hard requirements were set."
    if gap:
        joiner = "but" if yes * 2 > total else "and"
        return f"{friends}, {joiner} {gap}."
    if yes * 2 > total:
        return f"{friends}, and the available information supports {_all(n)}."
    return f"Only {friends}, but the page backs {_all(n)}."
