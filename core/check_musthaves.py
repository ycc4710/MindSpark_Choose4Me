"""Must-have check: the core of decision support.

For each must-have in the brief -> met / not_met / not_stated, with an exact
quote from the page. The model proposes; code verifies the quote appears on
the page. A failed quote is downgraded to not_stated.

TODO (owner: must-have check):
- handle numeric must-haves (e.g. "under 2 lbs") against extracted specs
- add a second pass for long pages (chunking)
"""
from __future__ import annotations

import re
import logging
import os

logger = logging.getLogger(__name__)


def _debug_enabled() -> bool:
    return os.getenv("C4M_DEBUG_EVIDENCE", "0") == "1"


def _debug(message, *args):
    if _debug_enabled():
        logger.warning("C4M EVIDENCE: " + message, *args)

from . import llm, prompts
from .evidence import quote_in_text
from .schemas import Brief, MustHaveCheck, Product

MAX_PAGE_CHARS = 30000  # pasted store pages are long; gpt-4o-mini handles this cheaply


def _format_must_haves(brief: Brief) -> str:
    return "\n".join(f"- {m.id}: {m.text}" for m in brief.must_haves)


def _observable_feature(text: str) -> bool:
    text = re.sub(r"[\s-]+", " ", text.strip().lower()).rstrip(".?!")
    return bool(re.fullmatch(
        r"(?:(?:has|have|with|must have|must include) (?:a |an |the )?)?"
        r"(?:hood|hooded|long sleeves?|short sleeves?|sleeveless|visible pockets?|pockets?|"
        r"front pockets?|zipper|zip closure|zip front|button closure|buttons?|"
        r"crew neck|v neck|round neck|collar|collared)", text))


# Defense in depth: reject known nonvisual requirements even if the model
# incorrectly labels them visual. This is a denylist, not a language whitelist.
_NONVISUAL = re.compile(
    r"\b(?:wash\w*|launder\w*|dry[\s-]*clean\w*|water[\s-]*(?:proof|resistant|repellent)\w*|"
    r"wind[\s-]*(?:proof|resistant)\w*|breathab\w*|comfort\w*|warm\w*|insulat\w*|"
    r"durab\w*|adjustab\w*|detachab\w*|removab\w*|"
    r"cotton|wool|cashmere|silk|polyester|nylon|leather|linen|fabric content|material|organic|vegan|"
    r"hypoallergenic|non[\s-]*toxic|certif\w*|sustainab\w*|recycl\w*|"
    r"weight|weigh\w*|temperature|capacity|dimensions?|measurements?|"
    r"battery|charging|wireless|compatible|compatibility|laptop|"
    r"price|budget|cost|affordable|warranty|performance|traction|supportive|"
    r"stretch\w*|shrink\w*|stain[\s-]*resistan\w*|odor[\s-]*resistan\w*)\b|"
    r"\d\s*(?:%|kg\b|g\b|lb\b|lbs\b|cm\b|mm\b|inch\w*\b|°)", re.I)


def _visual_allowed(text: str, check: MustHaveCheck, observations: str) -> bool:
    if _NONVISUAL.search(text):
        return False
    if check.requirement_type not in ("subjective", "observable"):
        return False
    return bool(check.note.strip() and quote_in_text(check.visual_evidence, observations))


def check_must_haves(brief: Brief, product: Product) -> list[MustHaveCheck]:
    raw = llm.call_json(
        prompts.MUST_HAVE_SYSTEM + """\nWhen visual observations are supplied, subjective style, color, visual suitability for dress codes or occasions (including complete natural-language descriptions such as an elegant style suitable for business casual outfits), and directly observable physical features (e.g. a clearly visible hood, sleeves, pockets, buttons or zipper) may be assessed using basis="visual", evidence=null and a specific note grounded in the observations. For style or visual occasion fit, actively evaluate the visual observations even when the page never mentions the requested style. A tailored silhouette and restrained design may support a business casual assessment; describe the actual observed features, not just the requested words. A visible hood supports Has a hood, even if the text does not mention it. For mixed requirements containing any non-observable condition, do not mark the whole requirement met on visual evidence alone. Do not infer absence from an obscured or incomplete view. Adjustable or detachable features, hidden material, washability, comfort, waterproofing, performance, price and other non-observable specifications require basis="text" and exact evidence. Prefer explicit relevant text over visual impressions. If unsure use not_stated.""",
        prompts.MUST_HAVE_USER.format(
            must_haves=_format_must_haves(brief),
            page_text=product.page_text[:MAX_PAGE_CHARS],
        )
        + "\n\nVISUAL OBSERVATIONS:\n" + product.visual_description + "\nINTENDED USE:\n" + brief.intended_use,
        task="check_must_haves",
    )
    _debug("visual observations=%r", product.visual_description[:2000])
    proposed = {}
    if raw and isinstance(raw.get("checks"), list):
        for item in raw["checks"]:
            try:
                c = MustHaveCheck(**item)
                proposed[c.must_have_id] = c
            except Exception as exc:
                _debug("invalid model check id=%r error=%s", item.get("must_have_id") if isinstance(item, dict) else None, type(exc).__name__)
                continue

    results = []
    for m in brief.must_haves:
        c = proposed.get(m.id)
        if c is None:
            _debug("id=%s requirement=%r rejected=no_model_check", m.id, m.text[:300])
            results.append(MustHaveCheck(must_have_id=m.id, status="not_stated",
                                         note="The available information does not confirm this requirement."))
            continue
        _debug("id=%s requirement=%r proposed_status=%s type=%s basis=%s visual_evidence=%r text_evidence=%r note=%r",
               m.id, m.text[:300], c.status, c.requirement_type, c.basis,
               (c.visual_evidence or "")[:500], (c.evidence or "")[:500], c.note[:500])
        if c.basis == "visual" and _visual_allowed(m.text, c, product.visual_description):
            if (c.requirement_type == "observable" or _observable_feature(m.text)) and c.status == "not_met":
                # A missing feature may simply be out of view; require text for rejection.
                c = c.model_copy(update={"status": "not_stated", "note": "The available views do not confirm this feature."})
            _debug("id=%s accepted_visual final_status=%s", m.id, c.status)
            results.append(c.model_copy(update={"evidence": None}))
            continue
        if c.basis in ("visual", "calculated"):
            reason = ("unexpected_calculated_basis" if c.basis == "calculated" else
                      "nonvisual_guard" if _NONVISUAL.search(m.text) else
                      "invalid_visual_category" if c.requirement_type not in ("subjective", "observable") else
                      "missing_note" if not c.note.strip() else "visual_quote_not_found")
            _debug("id=%s rejected=%s", m.id, reason)
            c = c.model_copy(update={"basis": "text", "status": "not_stated", "evidence": None, "visual_evidence": None, "note": "The available information does not confirm this requirement."})
        if c.status in ("met", "not_met") and not quote_in_text(c.evidence, product.page_text):
            _debug("id=%s rejected=text_quote_not_found", m.id)
            results.append(MustHaveCheck(
                must_have_id=m.id, status="not_stated", evidence=None,
                note="The available information does not confirm this requirement.",
            ))
            continue
        if c.status == "not_stated":
            c = c.model_copy(update={"evidence": None})
        _debug("id=%s final_status=%s basis=%s", m.id, c.status, c.basis)
        results.append(c)
    return results
