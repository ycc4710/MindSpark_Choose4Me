"""Multi-product polls: rank the products and say which fits best.

Each product gets its own decision (core.pipeline.run_decision) with the votes for that product.
Rules, in order: a better outcome wins (buy > check first > don't buy now), then more must-haves
met, then more "buy it" votes. A product with a must-have not met, or over budget, is ruled out.
"""
from __future__ import annotations

from .schemas import DecisionResult, Product

OUTCOME_RANK = {"buy": 0, "check_first": 1, "do_not_buy_now": 2}


def met(result: DecisionResult) -> int:
    return sum(c.status == "met" for c in result.checks)


def ruled_out(result: DecisionResult) -> bool:
    return result.outcome == "do_not_buy_now"


def ranking(results: list[DecisionResult]) -> list[int]:
    """Product indexes, best first."""
    return sorted(range(len(results)), key=lambda i: (OUTCOME_RANK[results[i].outcome], -met(results[i]),
                                                       -results[i].vote_counts.get("support", 0), -results[i].vote_counts.get("preference", 0), i))


def short_name(product: Product, i: int, limit: int = 40) -> str:
    name = (product.title or "").strip() or f"Product {i + 1}"
    return name if len(name) <= limit else name[: limit - 1].rstrip() + "…"


def best_fit(products: list[Product], results: list[DecisionResult]) -> str:
    """Why the top-ranked product fits (the page shows its name above this line)."""
    order = ranking(results)
    best = order[0]
    r = results[best]
    if ruled_out(r):
        return "None of them fits yet: each is ruled out by a hard requirement or friend opposition."
    n = len(r.checks)
    if r.outcome == "buy" and not n:
        why = "friends support buying, and no hard requirements were set"
    elif r.outcome == "buy":
        why = "it meets every must-have" if n != 1 else "it meets your must-have"
    else:
        unknown = sum(c.status == "not_stated" for c in r.checks)
        why = (f"nothing rules it out, but check {unknown} must-have{'s' if unknown != 1 else ''} first"
               if unknown else "nothing rules it out, but there is no clear purchase recommendation yet")
    total = sum(r.vote_counts.get(v, 0) for v in ("support", "against", "not_sure"))
    votes = f" {r.vote_counts.get('support', 0)} of {total} friends said buy it." if total else ""
    preferences = r.vote_counts.get("preference", 0)
    if preferences:
        votes += f" {preferences} friends picked it as their favorite."
    return f"{why[0].upper() + why[1:]}.{votes}"
