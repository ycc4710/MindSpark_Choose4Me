"""Decision pipeline with optional, session-scoped stage caching."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from copy import deepcopy

from . import llm
from .check_musthaves import check_must_haves
from .decide import decide
from .feedback import link_comments, vote_counts
from .schemas import Brief, Comment, DecisionResult, Product


def _key(stage: str, *values) -> str:
    data = json.dumps([stage, llm.mode(), llm.model_name(), *values],
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def decision_cache_key(brief: Brief, products: list[Product], comments: list[Comment]) -> str:
    fx_day = datetime.now(timezone.utc).date().isoformat() if brief.budget is not None and any(p.currency and p.currency.upper() != brief.currency.upper() for p in products) else None
    return _key("result-social-v8", fx_day, brief.model_dump(), [p.model_dump() for p in products],
                [c.model_dump() for c in comments])


def _cached(cache, key, compute, valid=lambda value: True):
    if cache is None:
        return compute()
    if key in cache:
        return deepcopy(cache[key])
    value = compute()
    if valid(value):
        cache[key] = deepcopy(value)
        while len(cache) > 128:
            del cache[next(iter(cache))]
    return value


def run_decision(brief: Brief, product: Product, comments: list[Comment],
                 *, cache: dict | None = None, other_products: list[Product] | tuple = ()) -> DecisionResult:
    requirements = [m.model_dump() for m in brief.must_haves]
    check_key = _key("checks-semantic-schema-v7", requirements, product.page_text, product.visual_description, brief.intended_use)
    checks = _cached(cache, check_key, lambda: check_must_haves(brief, product) if requirements else [],
                     lambda rows: all(c.note != "no model answer for this must-have" for c in rows))
    others = list(other_products)
    names = [[p.brand, p.title] for p in [product, *others]] if others else []
    links = _cached(cache, _key("links", requirements, brief.budget, brief.currency, [c.model_dump() for c in comments], names),
                    lambda: link_comments(brief, comments, product if others else None, others))
    votes = vote_counts(comments)
    fx_needed = brief.budget is not None and product.price is not None and product.currency and product.currency.upper() != brief.currency.upper()
    # Re-evaluate FX decisions rather than caching a failed lookup in the stage cache.
    return _cached(None if fx_needed else cache, _key("decision-social-v8", brief.model_dump(), product.price, product.currency,
                               [c.model_dump() for c in checks],
                               [l.model_dump() for l in links], votes, [c.model_dump() for c in comments]),
                   lambda: decide(brief, product, checks, links, votes, comments))
