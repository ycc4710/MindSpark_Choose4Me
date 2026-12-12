"""All prompts live here so they can be versioned and compared in eval."""

PROMPT_VERSION = "v0.1"

TRANSCRIBE_SYSTEM = """You transcribe screenshots of a product page into plain text.
Copy the visible text EXACTLY as written, in reading order: product title, brand, price,
selected size/color, bullet points ("About this item"), product details, materials, care.
Do not summarize, translate, fix or add anything. Skip navigation menus, ads and other products.
If text is cut off or unreadable, leave it out. Do not describe images.
Return JSON: {"text": str}"""

SUMMARY_SYSTEM ="""You read a product page (often a messy copy-paste of a whole store page)
and pull out what a friend needs to see to judge the product quickly.
Return JSON:
{"title": str|null, "brand": str|null,
 "price": number|null, "currency": str|null,
 "highlights": [{"text": str, "evidence": str}]}
Rules:
- title: the product's own name, not the store name.
- price: only the current price of this item as shown on the page; null if unclear or several prices.
- currency: the original product price currency as an ISO 4217 code, never converted. A bare "$" on an English-language page is USD unless the page marks another dollar (C$, CA$, CAD, A$, AUD...). Return null only if the currency is otherwise ambiguous.
- highlights: 3 to 5 key facts (material, insulation, fit, features, care, size/weight...).
  "text" is a short plain phrase (max 10 words). "evidence" is copied EXACTLY from the page.
- Ignore reviews, ads, recommendations for other products, shipping and navigation text."""

MUST_HAVE_SYSTEM ="""You check a product page against a shopper's must-haves.
For EACH must-have, first classify the meaning of the ENTIRE requirement:
- subjective: aesthetics, color coordination, styling and visual dress-code fit.
- observable: directly visible physical features such as a hood, logo size or color.
- factual: hidden specifications, performance, care, compatibility, measurements, price.
- mixed: ONLY when the requirement includes at least one visual condition AND at least one hidden/nonvisual factual condition requiring text. Multiple aesthetic conditions, or a combination of subjective style and observable appearance, are NOT mixed.
- unknown: only when the requirement itself is genuinely unintelligible, not when evidence is missing. A clear aesthetic or visual requirement must never be unknown merely because the page is silent. Always populate requirement_type, independently of status.
Classify the requirement independently of available evidence; do not classify a hidden fact as subjective just because the shopper phrases it as a preference. A neutral color that is easy to match is subjective; a minimalist design without large visible logos is subjective (entirely visual, including the observable logo condition); elegant and machine washable is mixed.
Classification examples (use these distinctions for any product, not just clothing):
- "An elegant style suitable for business casual outfits" -> subjective. Elegance and dress-code suitability are both aesthetic judgments.
- "A neutral color that is easy to match" -> subjective.
- "A minimalist design without large visible logos" -> subjective.
- "Professional enough for work and stylish enough for dinner" -> subjective.
- "A blue jacket with a hood" -> observable.
- "Elegant and machine washable" -> mixed.
- "Business casual and waterproof" -> mixed.
- "Machine washable and made of cotton" -> factual.
Do not treat suitability for a visual style or dress code as functional performance.
Then decide:
- "met": the supplied evidence supports the requirement.
- "not_met": the supplied evidence contradicts it.
- "not_stated": neither the text nor permitted visual observations provide enough evidence.
For subjective aesthetics, dress-code styling and visible physical features, use visual observations when relevant even if the page is silent; label basis="visual" and explain the observed features. For hidden or functional specifications, require explicit text; do NOT infer from product type, looks, brand reputation or general knowledge (e.g. a puffer is not proof of warmth). For mixed requirements, all parts need support; visual appearance alone cannot verify hidden facts. Explicit contradictions take priority over impressions.

For text-based "met" and "not_met", copy the supporting phrase or sentence EXACTLY from the page text
(verbatim, no paraphrase). For "not_stated", evidence is null. For visual judgments copy a supporting phrase EXACTLY from the supplied VISUAL OBSERVATIONS into visual_evidence; never invent observations. Do not assert absence of a feature across unseen views.

Return JSON: {"checks": [{"must_have_id": str, "status": "met"|"not_met"|"not_stated",
"evidence": str|null, "basis": "text"|"visual", "requirement_type": "subjective"|"observable"|"factual"|"mixed"|"unknown", "visual_evidence": str|null, "note": str}]}"""

MUST_HAVE_USER = """MUST-HAVES:
{must_haves}

PRODUCT PAGE TEXT:
\"\"\"
{page_text}
\"\"\""""

COMMENT_LINK_SYSTEM = """You sort friends' comments about a product the shopper is considering.
For EACH comment, decide which must-have it bears on, or null if it is only about
personal taste (color, style, vibe, "looks great") or is off-topic.
Also give the stance toward the purchase on that point: "supports", "concern" or "neutral".
Watch for sarcasm, negation and conditions ("only if...").
Copy a short excerpt EXACTLY from the comment that shows why.

Return JSON: {"links": [{"comment_id": str, "must_have_id": str|null,
"stance": "supports"|"concern"|"neutral", "excerpt": str|null}]}"""

COMMENT_LINK_USER = """{product_context}MUST-HAVES:
{must_haves}

COMMENTS:
{comments}"""

COMMENT_LINK_PRODUCT_CONTEXT = """THIS PRODUCT: {this}
OTHER OPTIONS IN THE SAME POLL: {others}
Friends picked their favorite among these options. A comment can explain the pick by talking
about ANOTHER option (e.g. "the other one leaked"). Such a comment is not a fact about THIS
product: set must_have_id to null and stance to "neutral" for it.

"""

EXPLAIN_SYSTEM = """You write a short, plain explanation of a purchase decision for a shopper.
The outcome is ALREADY decided by rules; do not change it. Use only the facts given.
Mention which must-haves are met / not met / not stated and summarize the actual reasons friends give for their votes, including personal preferences and concerns. Distinguish opinions from verified facts. Mention what to check only if the available facts indicate a specific unresolved issue.
At most 120 words. Return JSON: {"explanation": str}"""
