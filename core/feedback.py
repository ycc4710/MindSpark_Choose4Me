"""Attach each friend comment to the must-have it bears on, or mark it as taste.

With 5-10 comments, grouping them by must-have IS the summary (per Ciro's
11/30 feedback), so there is no separate 'themes' step.

TODO (owner: comments & decision):
- test sarcasm / negation / conditional comments from the eval set
"""
from __future__ import annotations

import re
from collections import Counter

from . import llm, prompts
from .evidence import quote_in_text
from .schemas import Brief, Comment, CommentLink, Product, BUDGET_ID, result_requirements


def vote_counts(comments: list[Comment]) -> dict[str, int]:
    counts = Counter(c.vote for c in comments)
    result = {v: counts.get(v, 0) for v in ("support", "against", "not_sure")}
    if counts.get("preference"):
        result["preference"] = counts["preference"]
    return result


def _name(product: Product) -> str:
    return " ".join(x for x in (product.brand, product.title) if x) or "this product"


def _name_tokens(product: Product) -> set[str]:
    """Words that identify a product in a comment: its brand and the first word of its title."""
    words = [product.brand or ""] + (product.title or "").split()[:1]
    return {w.lower() for w in words if len(w) >= 3}


def _mentions(text: str, tokens: set[str]) -> bool:
    low = text.lower()
    return any(re.search(rf"\b{re.escape(t)}\b", low) for t in tokens)


def about_other_product(text: str, product: Product | None, others: list[Product]) -> bool:
    """True when the comment names another option in the poll and not this one."""
    if product is None or not others:
        return False
    other_tokens = set().union(*(_name_tokens(o) for o in others)) - _name_tokens(product)
    return _mentions(text, other_tokens) and not _mentions(text, _name_tokens(product))


def link_comments(brief: Brief, comments: list[Comment], product: Product | None = None,
                  other_products: list[Product] | tuple = ()) -> list[CommentLink]:
    if not comments:
        return []
    others = list(other_products)
    context = (prompts.COMMENT_LINK_PRODUCT_CONTEXT.format(
        this=_name(product), others="; ".join(_name(o) for o in others))
        if product is not None and others else "")
    requirements = result_requirements(brief)
    valid_ids = {m.id for m in requirements}
    by_id = {c.id: c for c in comments}

    free_text = [c for c in comments if c.text.strip()]
    raw = llm.call_json(
        prompts.COMMENT_LINK_SYSTEM,
        prompts.COMMENT_LINK_USER.format(
            product_context=context,
            must_haves="\n".join(f"- {m.id}: {m.text}" for m in requirements),
            comments="\n".join(f"- {c.id} (vote: {c.vote}): {c.text}" for c in free_text),
        ),
        task="link_comments",
    ) if free_text else None
    proposed = {}
    if raw and isinstance(raw.get("links"), list):
        for item in raw["links"]:
            try:
                link = CommentLink(**item)
                proposed[link.comment_id] = link
            except Exception:
                continue

    links = []
    for c in comments:
        for mid in dict.fromkeys(c.requirement_ids):
            if mid in valid_ids:
                links.append(CommentLink(comment_id=c.id, must_have_id=mid, stance="concern", excerpt=next(m.text for m in brief.must_haves if m.id == mid)))
        if c.over_budget and brief.budget is not None:
            links.append(CommentLink(comment_id=c.id, must_have_id=BUDGET_ID, stance="concern", excerpt="Over budget"))
        if not c.text.strip() and (c.requirement_ids or c.over_budget):
            continue
        if about_other_product(c.text, product, others):
            links.append(CommentLink(comment_id=c.id))  # about another option: not evidence here
            continue
        link = proposed.get(c.id)
        if link is None:
            links.append(CommentLink(comment_id=c.id))  # default: taste
            continue
        # Unknown must-have id -> treat as taste.
        if link.must_have_id not in valid_ids:
            link = link.model_copy(update={"must_have_id": None})
        # Excerpt must really come from this comment; otherwise drop the link.
        if link.must_have_id and not quote_in_text(link.excerpt, by_id[c.id].text, min_len=2):
            link = CommentLink(comment_id=c.id)
        links.append(link)
    return links
