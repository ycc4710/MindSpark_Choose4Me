"""Data shapes shared by every module.

Keep these stable: the UI, the pipeline, the CLI and the eval scripts all
read and write these objects. If you need a new field, add it with a default
so old scenario files still load.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

# met: the page says the product satisfies the must-have
# not_met: the page says it does not
# not_stated: the page does not say either way (or the evidence failed the check)
MustHaveStatus = Literal["met", "not_met", "not_stated"]

# buy: hard constraints pass (or none set) and social votes support buying, or verified constraints pass with no direct votes
# do_not_buy_now: a hard constraint fails, or a majority of direct votes oppose buying
# check_first: a hard constraint is unknown, votes lack consensus, or no decision evidence exists
Outcome = Literal["buy", "do_not_buy_now", "check_first"]

Vote = Literal["support", "against", "not_sure", "preference"]


class MustHave(BaseModel):
    id: str  # short stable id, e.g. "m1"
    text: str  # what the user wrote, e.g. "keeps me warm on a NYC winter commute"


class Brief(BaseModel):
    """The purchase brief. Written by the user BEFORE looking closely at the page."""

    intended_use: str
    budget: Optional[float] = None
    currency: str = "USD"
    must_haves: list[MustHave] = Field(default_factory=list)
    owned_items: str = ""
    main_uncertainty: str = ""
    shopper_name: str = ""  # shown to friends: "Should <name> buy this?"


BUDGET_ID = "__budget__"


def result_requirements(brief: Brief) -> list[MustHave]:
    return ([*brief.must_haves, MustHave(id=BUDGET_ID, text=f"Within budget ({brief.budget:,.2f} {brief.currency})")]
            if brief.budget is not None else list(brief.must_haves))


class Product(BaseModel):
    url: Optional[str] = None
    title: Optional[str] = None
    brand: Optional[str] = None
    price: Optional[float] = None  # None = unknown. Never guess a price.
    currency: Optional[str] = None
    image: Optional[str] = None  # image URL, or a data: URL for an uploaded photo
    images: list[str] = Field(default_factory=list)
    visual_description: str = ""
    highlights: list[str] = Field(default_factory=list)  # key facts shown to friends; each verified on the page
    # where page_text came from: "page" (fetched), "pasted" (user copy-paste),
    # "screenshot" (model transcription of the user's screenshots: weaker evidence)
    source: str = "pasted"
    page_text: str = ""  # cleaned visible text; all evidence quotes must come from here
    snapshot_path: Optional[str] = None  # where the raw HTML/text was saved


class MustHaveCheck(BaseModel):
    must_have_id: str
    status: MustHaveStatus
    evidence: Optional[str] = None  # exact quote from product.page_text
    basis: Literal["text", "visual", "calculated"] = "text"
    requirement_type: Literal["subjective", "observable", "factual", "mixed", "unknown"] = "unknown"
    visual_evidence: Optional[str] = None
    note: str = ""  # short explanation, or why evidence was rejected


class Comment(BaseModel):
    id: str  # e.g. "c1"
    author: str = "friend"
    vote: Vote = "not_sure"
    text: str = ""
    requirement_ids: list[str] = Field(default_factory=list)
    over_budget: bool = False
    product_index: int = 0  # which product of a multi-product poll this vote is for


class CommentLink(BaseModel):
    """Which must-have a friend comment bears on, or 'taste' if none."""

    comment_id: str
    must_have_id: Optional[str] = None  # None means taste / personal preference
    stance: Literal["supports", "concern", "neutral"] = "neutral"
    excerpt: Optional[str] = None  # exact quote from the comment


class DecisionResult(BaseModel):
    outcome: Outcome
    checks: list[MustHaveCheck]
    comment_links: list[CommentLink]
    vote_counts: dict[str, int]
    questions: list[str] = Field(default_factory=list)  # focused questions for the user
    explanation: str = ""
    budget_note: str = ""
    friend_feedback: list[Comment] = Field(default_factory=list)
