"""Break a product page down into a card friends can read without opening the link.

The model proposes a title, price and 3-5 highlights; code keeps a highlight only
if its evidence quote is really on the page, and keeps a price only if that number
appears on the page. For screenshots, a verified current price takes priority over
manual price; manual price remains the fallback. Other sources retain their priority.
"""
from __future__ import annotations

import re
import math

from . import llm, prompts
from .evidence import quote_in_text
from .schemas import Product

MAX_PAGE_CHARS = 30000
GENERIC_TITLES = {"amazon.com", "amazon", "home", "shop", "product"}
# "$" alone does not say which dollar. Letters glued in front (C$, CA$, A$, US$) or a
# code right after the number (125 CAD) do, so those are not bare.
_CODE_AFTER = r"\s*(?:[A-Z]{3})\b"


def _bare_dollar_price(price: float, page_text: str) -> bool:
    """True if the page shows this price as a plain "$<price>" with no country marker."""
    text = page_text.replace(",", "")
    candidates = {f"{price:.2f}", f"{price:g}"}
    if price == int(price):
        candidates.add(str(int(price)))
    for c in candidates:
        for m in re.finditer(rf"(?<![A-Za-z])\$\s?{re.escape(c)}(?!\d|\.\d)", text):
            if not re.match(_CODE_AFTER, text[m.end():]):
                return True
    return False


def _price_on_page(price: float, page_text: str) -> bool:
    text = page_text.replace(",", "")
    candidates = {f"{price:.2f}", f"{price:g}"}
    if price == int(price):
        candidates.add(str(int(price)))
    return any(re.search(rf"(?<![\d.]){re.escape(c)}(?![\d])", text) for c in candidates)


def summarize(product: Product, currency_hint: str = "USD") -> Product:
    """currency_hint: the currency to use when the page shows only a bare "$" (default USD)."""
    raw = llm.call_json(prompts.SUMMARY_SYSTEM, product.page_text[:MAX_PAGE_CHARS], task="summarize")
    updates: dict = {}
    if raw:
        title = raw.get("title")
        if title and (not product.title or product.title.strip().lower() in GENERIC_TITLES):
            updates["title"] = title.strip()
        if raw.get("brand") and not product.brand:
            updates["brand"] = str(raw["brand"]).strip()
        if (product.price is None or product.source == "screenshot") and type(raw.get("price")) in (int, float):
            if math.isfinite(raw["price"]) and raw["price"] >= 0 and _price_on_page(float(raw["price"]), product.page_text):
                updates["price"] = float(raw["price"])
                currency = str(raw.get("currency") or "").strip().upper()
                if _bare_dollar_price(float(raw["price"]), product.page_text):
                    currency = (currency_hint or "USD").upper()
                updates["currency"] = currency if re.fullmatch(r"[A-Z]{3}", currency) else (product.currency if product.source == "screenshot" else None)
        highlights = []
        for h in raw.get("highlights") or []:
            if isinstance(h, dict) and h.get("text") and quote_in_text(h.get("evidence"), product.page_text):
                highlights.append(str(h["text"]).strip())
        updates["highlights"] = highlights[:5]

    if not (updates.get("title") or product.title):
        first = next((ln.strip() for ln in product.page_text.splitlines() if ln.strip()), "")
        updates["title"] = first[:80] or "Product"
    return product.model_copy(update=updates)


def too_thin(product: Product, min_highlights: int = 2, min_chars: int = 250) -> bool:
    """True if we found little beyond a name and price, so must-have checks would mostly be 'not stated'."""
    return len(product.highlights) < min_highlights or len(product.page_text) < min_chars
