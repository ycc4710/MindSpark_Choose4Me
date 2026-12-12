"""Look and feel: colorful cards on a light, clean background.

All user / page / model text that goes into HTML here passes through `esc()`.
"""
from __future__ import annotations

import html

import streamlit as st

INK = "#16161D"
BG = "#F5F4FA"
PURPLE = "#CDB4F6"
LIME = "#E3F36B"
BLUE = "#3E4FE0"
ORANGE = "#F26A3D"
PINK = "#F6C1DA"
CARD_COLORS = [PURPLE, LIME, BLUE, ORANGE, PINK]

# accent color, icon, label (cards are white; the color marks the status)
GREEN = "#3E9B2F"
STATUS_STYLE = {
    "met": (GREEN, "✓", "Met"),
    "not_met": (ORANGE, "✕", "Not met"),
    "not_stated": (BLUE, "?", "Not stated on the page"),
}
OUTCOME_STYLE = {
    "buy": (LIME, INK, "Buy it", "Every must-have is backed by the page."),
    "do_not_buy_now": (ORANGE, "#FFFFFF", "Don't buy now", "Something you need is missing or over budget."),
    "check_first": (PURPLE, INK, "Check first", "Nothing rules it out, but something important is unknown."),
}

CSS = f"""
<style>
.stApp {{ background: {BG}; }}
.block-container {{ max-width: 720px; padding-top: 2.6rem; }}
[data-testid="stHeader"] {{ display: none; }}
h1, h2, h3 {{ letter-spacing: -0.02em; color: {INK}; }}
#MainMenu, footer, [data-testid="stToolbar"] {{ visibility: hidden; }}

.st-key-card_thin {{ background: {LIME} !important; }}
[class*="st-key-card_"], [data-testid="stForm"] {{
  background: #FFFFFF; border: none !important; border-radius: 28px !important;
  box-shadow: 0 6px 24px rgba(22,22,29,.06); padding: 22px 22px 18px !important;
}}
.stButton button, .stFormSubmitButton button, .stLinkButton a {{
  border-radius: 999px !important; font-weight: 600; padding: .55rem 1.4rem;
}}
.stButton button[kind="primary"], .stFormSubmitButton button[kind="primaryFormSubmit"] {{
  background: {INK}; border-color: {INK}; color: #fff;
}}
.stTextInput input, .stTextArea textarea, .stNumberInput input {{ border-radius: 14px !important; }}
.stTextInput input::placeholder, .stTextArea textarea::placeholder {{ color: #A3A2AE !important; font-style: italic; }}

.c4m-hero {{ font-size: 2.6rem; font-weight: 800; letter-spacing: -0.04em; color: {INK}; line-height: 1.15; }}
.c4m-sub {{ color: #6B6B78; margin: .4rem 0 1.4rem; }}
.c4m-step {{ display:flex; align-items:center; gap:.6rem; font-weight:700; font-size:1.15rem; margin:.2rem 0 .6rem; color:{INK}; }}
.c4m-step span {{ display:inline-flex; width:30px; height:30px; border-radius:50%; align-items:center;
  justify-content:center; font-size:.9rem; }}
.c4m-card {{ background:#FFFFFF; color:{INK}; border-radius: 22px; padding: 18px 22px; margin: 0 0 12px;
  border-left: 8px solid; box-shadow: 0 6px 24px rgba(22,22,29,.06); }}
.c4m-card h4 {{ margin: .3rem 0 .35rem; font-size: 1.2rem; font-weight: 700; letter-spacing: -0.02em; color:{INK}; }}
.c4m-status {{ display:flex; align-items:center; gap:.45rem; font-size:.85rem; font-weight:700; }}
.c4m-status span {{ display:inline-flex; width:22px; height:22px; border-radius:50%; align-items:center;
  justify-content:center; color:#fff; font-size:.8rem; }}
.c4m-said {{ font-size:.75rem; font-weight:700; text-transform:uppercase; letter-spacing:.06em; color:#6B6B78;
  margin-top:.8rem; }}
.c4m-steplabel {{ font-size:.875rem; color:{INK}; margin-right:4px; }}
.st-key-stepctl {{ background:#F0F0F5; border-radius:999px; padding:3px; }}
.st-key-stepctl .stButton button {{ width:28px; height:28px; min-height:28px; padding:0 !important; border-radius:50% !important;
  background:#FFFFFF; border:none; color:{INK}; box-shadow:0 1px 2px rgba(22,22,29,.08); }}
.st-key-stepctl .stButton button:hover, .st-key-stepctl .stButton button:focus {{ background:#FFFFFF; color:{INK};
  box-shadow:0 1px 4px rgba(22,22,29,.18); }}
.st-key-stepper [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}
.st-key-stepctl .stButton button:disabled {{ background:transparent; color:#C4C3CC; box-shadow:none; }}
.st-key-stepctl .stButton button > div {{ height:28px; display:flex; align-items:center; justify-content:center; }}
.st-key-stepctl .stButton button p {{ font-size:16px; font-weight:600; line-height:28px; height:28px; margin:0; }}
.c4m-num {{ min-width:30px; text-align:center; font-size:.95rem; font-weight:600; color:{INK}; line-height:28px; }}
.c4m-mini {{ background:#FFFFFF; border-radius:22px; overflow:hidden; box-shadow:0 6px 24px rgba(22,22,29,.06);
  color:{INK}; border:2px solid transparent; transition:box-shadow .15s, border-color .15s, transform .15s; }}
.c4m-mini .im {{ height:120px; background-size:cover; background-position:center; display:flex; align-items:center;
  justify-content:center; font-size:34px; font-weight:800; }}
.c4m-mini .bd {{ padding:12px 14px 14px; height:172px; overflow:hidden; }}
.c4m-mini .t {{ font-weight:700; line-height:1.25; max-height:2.5em; overflow:hidden; display:-webkit-box;
  -webkit-line-clamp:2; -webkit-box-orient:vertical; }}
.c4m-mini .p {{ color:#6B6B78; font-size:.85rem; margin:.2rem 0 .45rem; white-space:nowrap; overflow:hidden;
  text-overflow:ellipsis; }}
.c4m-mini .c4m-kw {{ display:block; width:fit-content; max-width:100%; box-sizing:border-box; white-space:nowrap;
  overflow:hidden; text-overflow:ellipsis; font-size:.72rem; line-height:1.4; padding:1px 9px; margin:0 0 4px;
  border:1px solid {INK}; border-radius:999px; background:#FFFFFF; color:{INK}; }}
[class*="st-key-pickrow_"], [class*="st-key-preview_row_"] {{ margin-bottom:.4rem; flex-wrap:wrap; }}
[class*="st-key-pickrow_"] > div, [class*="st-key-preview_row_"] > div {{ flex:0 0 calc((100% - 2rem) / 3) !important; width:calc((100% - 2rem) / 3) !important;
  min-width:0 !important; }}
[class*="st-key-pickcard_"] {{ position:relative; width:100% !important; gap:0; }}
[class*="st-key-pickcard_"]:hover .c4m-mini {{ border-color:{INK}; box-shadow:0 10px 28px rgba(22,22,29,.12);
  transform:translateY(-2px); }}
[class*="st-key-pickcard_"] [class*="st-key-pickbtn_"] {{ width:100% !important; }}
[class*="st-key-pickcard_"] [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}
.c4m-cardlink {{ position:relative; z-index:3; font-size:.8rem; padding:6px 4px 0; }}
.c4m-cardlink a {{ color:#6B6B78; }}
@media (max-width: 640px) {{ [class*="st-key-pickrow_"] > div, [class*="st-key-preview_row_"] > div {{ flex-basis:100% !important; width:100% !important; }}
  [class*="st-key-pickcard_"] .c4m-mini .bd {{ height:auto; }}
  [class*="st-key-pickcard_"] .c4m-mini .t {{ height:auto; }} }}
.c4m-votesum {{ background:#FFFFFF; color:{INK}; border-radius:22px; padding:14px 20px 8px; margin:0 0 12px; }}
.c4m-voterow {{ display:flex; justify-content:space-between; gap:12px; padding:8px 0; border-top:1px solid #F2F1F7;
  font-size:.95rem; }}
.c4m-voterow:first-of-type {{ border-top:none; }}
.c4m-voterow .v {{ white-space:nowrap; color:#6B6B78; display:inline-flex; align-items:center; gap:6px; }}
.c4m-voterow .v i {{ width:10px; height:10px; border-radius:50%; display:inline-block; }}
.c4m-compare {{ width:100%; border-collapse:collapse; background:#FFFFFF; border-radius:18px; overflow:hidden;
  margin:0 0 18px; font-size:.92rem; color:{INK}; box-shadow:0 6px 24px rgba(22,22,29,.06); }}
.c4m-compare th {{ text-align:left; font-size:.75rem; text-transform:uppercase; letter-spacing:.05em; color:#6B6B78;
  padding:10px 14px; border-bottom:1px solid #ECEBF2; }}
.c4m-compare td {{ padding:10px 14px; border-bottom:1px solid #F2F1F7; vertical-align:top; }}
.c4m-compare tr:last-child td {{ border-bottom:none; }}
.c4m-tag {{ display:inline-block; background:{ORANGE}; color:#fff; border-radius:999px; padding:1px 8px;
  font-size:.7rem; font-weight:700; margin-left:6px; }}
.c4m-headline {{ font-size: 1.3rem; font-weight: 700; line-height: 1.3; margin: .7rem 0 .9rem; }}
.c4m-pill {{ display:inline-block; border:1.5px solid currentColor; border-radius:999px; padding:2px 12px;
  font-size:.8rem; margin:2px 6px 2px 0; opacity:.9; }}
.c4m-quote {{ font-size:.92rem; opacity:.85; margin-top:.5rem; }}
.c4m-comment {{ font-size:.92rem; margin-top:.4rem; }}
.c4m-outcome {{ border-radius: 32px; padding: 28px; margin-bottom: 18px; }}
.c4m-outcome .big {{ font-size: 2.4rem; font-weight: 800; letter-spacing: -0.03em; line-height: 1.05; }}
.c4m-product {{ display:flex; gap:16px; align-items:center; background:#fff; border-radius:24px; padding:14px;
  box-shadow: 0 6px 24px rgba(22,22,29,.06); margin-bottom: 18px; }}
.c4m-product img {{ width:84px; height:84px; object-fit:cover; border-radius:18px; }}
.c4m-product .ph {{ width:84px; height:84px; border-radius:18px; display:flex; align-items:center;
  justify-content:center; font-size:2rem; font-weight:800; }}
.c4m-votebox {{ background:#FFFFFF; border-radius:16px; padding:10px 14px 8px; }}
.c4m-votes {{ display:flex; gap:3px; height:12px; border-radius:999px; overflow:hidden; margin:.1rem 0 .3rem; background:#E6E5EE; }}
.c4m-link {{ background:{INK}; color:#fff; border-radius:20px; padding:14px 18px; word-break:break-all;
  font-family: ui-monospace, Menlo, monospace; font-size:.9rem; }}
</style>
"""


def esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def step(n: int, title: str, color: str) -> None:
    fg = "#fff" if color in (BLUE, ORANGE) else INK
    st.markdown(f'<div class="c4m-step"><span style="background:{color};color:{fg}">{n}</span>{esc(title)}</div>',
                unsafe_allow_html=True)


def price_text(price, currency) -> str:
    if price is None:
        return "Price unknown"
    if not currency:
        return f"{price:,.2f} (currency unknown)"
    sym = "$" if currency.upper() == "USD" else f"{currency} "
    return f"{sym}{price:,.2f}"


def over_budget(product, brief) -> bool:
    return (brief is not None and brief.budget is not None and product.price is not None
            and product.currency is not None and product.currency.upper() == brief.currency.upper()
            and product.price > brief.budget)


def product_strip(product, brief=None) -> None:
    is_over = over_budget(product, brief)
    price_color = "#C62828" if is_over else "#6B6B78"
    price_label = price_text(product.price, product.currency)
    if product.image:
        thumb = f'<img src="{esc(product.image)}" alt="">'
    else:
        thumb = f'<div class="ph" style="background:{PURPLE}">{esc((product.title or "?")[:1])}</div>'
    brand = f'<div style="color:#6B6B78;font-size:.85rem">{esc(product.brand)}</div>' if product.brand else ""
    st.markdown(
        f'<div class="c4m-product">{thumb}<div>{brand}'
        f'<div style="font-weight:700;font-size:1.1rem;color:{INK}">{esc(product.title)}</div>'
        f'<div style="color:{price_color}">{esc(price_label)}</div></div></div>',
        unsafe_allow_html=True)


def mini_card(product, brief, i: int) -> str:
    """Compact card for the side-by-side "pick one" vote."""
    if product.image:
        top = f'<div class="im" style="background-image:url(&quot;{esc(product.image)}&quot;)"></div>'
    else:
        top = f'<div class="im" style="background:{[PURPLE, LIME, PINK][i % 3]}">{esc((product.title or "?")[:1])}</div>'
    price = price_text(product.price, product.currency)
    if brief.budget:
        price += f" · budget {price_text(brief.budget, brief.currency)}"
    pills = "".join(f'<span class="c4m-kw" title="{esc(h)}">{esc(h)}</span>' for h in product.highlights[:3])
    return (f'<div class="c4m-mini">{top}<div class="bd"><div class="t">{esc(product.title or f"Product {i + 1}")}</div>'
            f'<div class="p" style="color:{("#C62828" if over_budget(product, brief) else "#6B6B78")}">{esc(price)}</div>{pills}</div></div>')


def image_preview(product, key: str) -> None:
    images = product.images or ([product.image] if product.image else [])
    if images:
        with st.popover("View full images", use_container_width=True):
            import base64
            for image in images:
                if image.startswith("data:image/"):
                    st.image(base64.b64decode(image.split(",", 1)[1]), use_container_width=True)
                else:
                    st.image(image, use_container_width=True)
