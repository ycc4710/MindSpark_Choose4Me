"""Choose4Me Streamlit app.

    streamlit run app/streamlit_app.py

Views, switched by URL query params:
  (default)     shopper: write the brief, add the product, create a poll
  ?preview=<id> read-only friend preview
  ?poll=<id>    friend: swipe the product card to vote, then say why
  ?result=<private token>  shopper: must-have check, comments grouped by must-have, outcome
"""
from __future__ import annotations

import base64
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st  # noqa: E402

# Dev convenience, opt-in: with C4M_DEV_RELOAD=1 in .env, re-import our own modules on every rerun,
# so code changes show up after a browser refresh (no server restart). Off by default: when several
# people use the app at once (e.g. a deployed poll), one rerun can delete a module another is still
# importing, which crashes that page. swipe.py is left alone: it registers a component once.
import os  # noqa: E402

from dotenv import load_dotenv  # noqa: E402

load_dotenv()
if os.getenv("C4M_DEV_RELOAD") == "1":
    for _name in [m for m in sys.modules if m in ("core", "theme") or m.startswith("core.")]:
        del sys.modules[_name]

import ai_settings  # noqa: E402
import focused_questions  # noqa: E402
import result_headline  # noqa: E402
import theme  # noqa: E402
import vote_only_note  # noqa: E402
from swipe import swipe_card
from clipboard_images import image_picker, saved_images  # noqa: E402
from share_qr import qr_png  # noqa: E402
from voter import browser_voter_id  # noqa: E402
from theme import BLUE, CARD_COLORS, INK, LIME, ORANGE, PINK, PURPLE, esc  # noqa: E402

from core import compare, extract, storage, vision
from core.feedback import vote_counts  # noqa: E402
from core.must_have_text import split_must_haves  # noqa: E402
from core.pipeline import run_decision, decision_cache_key  # noqa: E402
from core.schemas import Brief, MustHave, result_requirements  # noqa: E402
from core.summarize import summarize, too_thin  # noqa: E402

st.set_page_config(page_title="Choose4Me", page_icon="🛍️", layout="centered")
theme.apply()

ai_settings.apply()

VOTE_STYLE = {"support": (LIME, INK, "♥ Buy it"), "against": (ORANGE, "#fff", "✕ Not now"),
              "not_sure": (PURPLE, INK, "? Not sure")}
STANCE_ICON = {"supports": "👍", "concern": "⚠️", "neutral": "💬"}


def base_url() -> str:
    try:
        return st.context.url.split("?")[0].rstrip("/") + "/"
    except Exception:
        return "http://localhost:8501/"


def image_to_data_url(upload) -> str | None:
    if upload is None:
        return None
    from PIL import Image

    img = Image.open(upload).convert("RGB")
    img.thumbnail((700, 700))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# ---------------------------------------------------------------- shopper: create
def shopper_view() -> None:
    ai_settings.render()
    if "created_poll" in st.session_state:
        poll_created_view(st.session_state["created_poll"])
        return

    st.markdown('<div class="c4m-hero" style="margin-bottom:1rem">Choose4Me</div>', unsafe_allow_html=True)

    with st.container(key="card_product"):
        theme.step(1, "The product", LIME)
        n = product_count()
        inputs = [product_inputs(i, n) for i in range(n)]

    with st.container(key="card_brief"):
        theme.step(2, "What matters to you? (optional)", PURPLE)
        use = st.text_input("What's it for?", placeholder="e.g. daily commute in a New York winter")
        c1, c2 = st.columns([2, 1])
        budget = c1.number_input("Budget", min_value=0.0, value=0.0, step=10.0, help="Leave at 0 for no budget.")
        currency = c2.selectbox("Currency", ["USD", "EUR", "GBP", "CAD", "CNY", "JPY"])
        mh_text = st.text_area("Must-haves (optional), one per line or separated by commas, semicolons or periods",
                               placeholder="e.g.\nkeeps me warm below freezing\nhas a hood")
        with st.expander("More context (optional)"):
            owned = st.text_input("Similar things you already own",
                                  placeholder="e.g. a light wool coat that isn't warm enough")
            uncertainty = st.text_input("What are you most unsure about?",
                                        placeholder="e.g. is it worth the price?")

    clicked = st.button("Create poll", type="primary", use_container_width=True)
    pending = st.session_state.get("pending_poll")
    if pending and not clicked:
        brief, products, thin = pending
        with st.container(key="card_thin"):
            which = "" if len(products) == 1 else " for " + ", ".join(f"product {i + 1}" for i in thin)
            st.markdown(f"Add a screenshot of the **product details**{which} so we can check your must-haves.")
            if st.button("Continue anyway", use_container_width=True):
                st.session_state.pop("pending_poll")
                st.session_state["created_poll"] = storage.create_poll(brief, products)
                st.rerun()
        return
    if not clicked:
        return
    st.session_state.pop("pending_poll", None)

    must_haves = [MustHave(id=f"m{i + 1}", text=t) for i, t in enumerate(split_must_haves(mh_text))]
    who = st.session_state.get("demo_user", "")
    brief = Brief(intended_use=use, budget=budget or None, currency=currency, must_haves=must_haves,
                  owned_items=owned, main_uncertainty=uncertainty,
                  shopper_name="" if who == "Guest" else who)
    products = []
    for i, inp in enumerate(inputs):
        product = read_product(inp, currency, f"product {i + 1}: " if n > 1 else "")
        if product is None:
            return
        products.append(product)
    thin = []  # image-only products are valid even without page text
    if thin:
        st.session_state["pending_poll"] = (brief, products, thin)
        st.rerun()
    st.session_state["created_poll"] = storage.create_poll(brief, products)
    st.rerun()


MAX_PRODUCTS = 5


def product_count() -> int:
    """'Number of products  (−) 2 (+)' on one line, 1 to MAX_PRODUCTS."""
    n = st.session_state.setdefault("n_products", 1)

    def step(d: int) -> None:
        st.session_state["n_products"] = min(MAX_PRODUCTS, max(1, st.session_state["n_products"] + d))

    with st.container(key="stepper", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown('<div class="c4m-steplabel">Number of products</div>', unsafe_allow_html=True, width="content")
        with st.container(key="stepctl", horizontal=True, vertical_alignment="center", gap=None, width="content"):
            st.button("−", key="n_minus", on_click=step, args=(-1,), disabled=n <= 1)
            st.markdown(f'<div class="c4m-num">{n}</div>', unsafe_allow_html=True, width="content")
            st.button("+", key="n_plus", on_click=step, args=(1,), disabled=n >= MAX_PRODUCTS)
    return n


def product_inputs(i: int, n: int) -> dict:
    """The input boxes for product i (of n). Product 1 looks exactly like the single-product form."""
    if n > 1:
        st.markdown(f"**Product {i + 1}**")
    st.markdown("**Product images or screenshots**")
    image_picker(key=f"paste_{i}")
    st.caption("Include product details if available.")
    with st.expander("Add name or price (optional)"):
        title = st.text_input("Product name", key=f"title_{i}")
        c1, c2 = st.columns([2, 1])
        currency_key = f"price_currency_{i}"
        currencies = ["USD", "EUR", "GBP", "CAD", "CNY", "JPY"]
        if st.session_state.get(currency_key, "USD") not in currencies:
            st.session_state[currency_key] = "USD"
        price_currency = c2.selectbox("Currency", currencies, key=currency_key,
                                      help="If the page only shows $, we use this currency (default USD).")
        symbol = {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "C$", "CNY": "¥", "JPY": "¥"}[price_currency]
        price = c1.number_input(f"Price ({symbol})", min_value=0.0, value=0.0, key=f"price_{i}",
                                help="Leave at 0 for unknown. Used when a current price cannot be confirmed from your images.")
    if i < n - 1:
        st.divider()
    return dict(image_key=f"paste_{i}", title=title, price=price, price_currency=price_currency)


def read_product(inp: dict, currency: str, label: str):
    images = saved_images(inp["image_key"])
    if not images:
        st.error(f"{label}Add at least one product image.")
        return None
    try:
        shot_urls = [vision.to_data_url(raw) for raw in images]
        with st.spinner("Reading product images…"):
            reason = ""
            try:
                details = vision.inspect_images(shot_urls)
            except RuntimeError as e:
                details, reason = None, str(e)[:200]
        if details is None:
            st.warning(f"AI image reading failed{': ' + reason if reason else '.'} "
                       "Your friends can still vote on the photos; unverified details will remain unknown.")
            details = {"text": "", "visual_title": "", "visual_description": ""}
        product = extract.from_text(details["text"], source="screenshot",
                                    title=inp["title"] or None, price=inp["price"] or None,
                                    currency=inp["price_currency"] if inp["price"] and inp["price_currency"] != "Unknown" else None)
        if details["text"].strip():
            try:
                product = summarize(product, currency_hint=inp["price_currency"])
            except RuntimeError:
                st.warning("Product summary is temporarily unavailable. Your images and extracted text are still saved. You can enter missing price details manually before creating another poll.")
        return product.model_copy(update={
            "title": product.title or details["visual_title"] or "Product",
            "image": shot_urls[0], "images": shot_urls,
            "visual_description": details["visual_description"]})
    except Exception as e:
        st.error(f"Could not read product images: {type(e).__name__}. Please try again.")
        return None


def poll_created_view(poll_id: str) -> None:
    loaded = storage.load_products(poll_id)
    if not loaded:
        st.session_state.pop("created_poll", None)
        st.rerun()
    brief, products, _ = loaded
    how = "They swipe or tap to vote." if len(products) == 1 else "They pick their favorite."
    st.markdown('<div class="c4m-hero">Your poll is ready</div>'
                f'<div class="c4m-sub">Send the link to friends. {how}</div>',
                unsafe_allow_html=True)
    for product in products:
        theme.product_strip(product, brief)
    if len(products) == 1 and products[0].highlights:
        st.markdown(" ".join(f'<span class="c4m-pill" style="color:{INK}">{esc(h)}</span>'
                             for h in products[0].highlights), unsafe_allow_html=True)

    poll_url = f"{base_url()}?poll={poll_id}"
    result_token = storage.result_token_for_created_poll(poll_id)
    if not result_token:
        st.error("Poll not found.")
        return
    result_url = f"{base_url()}?result={result_token}"
    with st.container(key="card_share"):
        st.markdown("#### Send this link to friends")
        st.caption("Copy it (button on the right) and paste it in your group chat.")
        st.code(poll_url, language=None)
        qr = qr_png(poll_url)
        with st.container(key="share_qr", horizontal_alignment="center", gap="small"):
            st.image(qr, caption="Or let them scan this", width=180)
            st.download_button("Download QR code", qr, file_name="choose4me-poll-qr.png", mime="image/png",
                               type="tertiary", key=f"qr_dl_{poll_id}")
        st.link_button("Preview what friends see", f"{base_url()}?preview={poll_id}", use_container_width=True)
    st.markdown("#### Your results link (just for you)")
    st.caption("Bookmark it to come back later.")
    st.code(result_url, language=None)
    c2, c3 = st.columns(2)
    c2.link_button("See results", result_url, type="primary", use_container_width=True)
    if c3.button("New poll", use_container_width=True):
        st.session_state.pop("created_poll")
        st.rerun()


# ---------------------------------------------------------------- friend: swipe
def card_data(brief: Brief, product) -> dict:
    """What the swipe card shows for one product."""
    return {
        "title": product.title, "brand": product.brand, "image": product.image, "images": product.images or ([product.image] if product.image else []),
        "price": theme.price_text(product.price, product.currency),
        "budget": theme.price_text(brief.budget, brief.currency) if brief.budget is not None else "",
        "over_budget": theme.over_budget(product, brief),
        "highlights": product.highlights[:4], "use": brief.intended_use,
        "must_haves": [m.text for m in brief.must_haves][:4], "colors": CARD_COLORS,
        "doubt": brief.main_uncertainty,
    }


def rejection_reasons(brief: Brief, key: str) -> list[str]:
    """Optional, explicit rejection reasons; never preselect a friend's opinion."""
    options = [m.id for m in brief.must_haves]
    labels = {m.id: m.text for m in brief.must_haves}
    if brief.budget is not None:
        options.append("__over_budget__")
        labels["__over_budget__"] = "Over budget"
    if not options:
        return []
    return st.pills("What doesn't meet the requirements? (optional)",
                    list(dict.fromkeys(options)), format_func=lambda x: labels[x], selection_mode="multi", key=key) or []


def vote_entry(index, vote, reasons, text):
    return (index, vote, text.strip(), [x for x in reasons if x != "__over_budget__"], "__over_budget__" in reasons)


def voter_id(poll_id):
    import secrets
    return st.session_state.get("_browser_voter_id") or st.session_state.setdefault(f"voter_id_{poll_id}", secrets.token_urlsafe(24))


def comment_text(c, brief=None):
    labels = {m.id: m.text for m in brief.must_haves} if brief else {}
    return "; ".join([*(labels.get(x, x) for x in c.requirement_ids),
                      *(["Over budget"] if c.over_budget else []), c.text]).strip("; ")


def friend_preview_view(poll_id: str) -> None:
    """Read-only mock of the friend page. Never enters the submission flow."""
    loaded = storage.load_products(poll_id, include_comments=False)
    if not loaded:
        st.error("Poll not found.")
        return
    brief, products, _ = loaded
    st.info("Preview only · Voting is disabled. No votes will be recorded.")
    name = esc(brief.shopper_name) or "your friend"
    if len(products) == 1:
        st.markdown(f'<div class="c4m-hero" style="font-size:2rem">Should {name} buy this?</div>', unsafe_allow_html=True)
        swipe_card({**card_data(brief, products[0]), "preview_only": True}, key=f"preview_card_{poll_id}")
        if products[0].url:
            st.caption(f"[Open the product page]({products[0].url})")
        return
    st.markdown(f'<div class="c4m-hero" style="font-size:2rem">Which one should {name} buy?</div>', unsafe_allow_html=True)
    mode = st.segmented_control("Vote by", ["Pick one", "Swipe"], default="Pick one",
                                key=f"preview_mode_{poll_id}", label_visibility="collapsed") or "Pick one"
    if mode == "Pick one":
        st.caption("Tap the one you'd buy.")
        n = len(products)
        rows = {4: [2, 2], 5: [3, 2]}.get(n, [n])
        start = 0
        for r, size in enumerate(rows):
            with st.container(key=f"preview_row_{r}", horizontal=True, horizontal_alignment="center", gap="small"):
                for i in range(start, start + size):
                    product = products[i]
                    with st.container(key=f"preview_pickcard_{i}"):
                        swipe_card({**card_data(brief, product), "gallery_only": True, "pickable": True, "preview_only": True},
                                   key=f"preview_gallery_{poll_id}_{i}")
                        if product.url:
                            st.caption(f"[Open the product page]({product.url})")
            start += size
        st.button("None of these", disabled=True, use_container_width=True, key="preview_none")
    else:
        i = st.selectbox("Preview product", range(len(products)),
                         format_func=lambda j: f"{j + 1} of {len(products)} · {compare.short_name(products[j], j)}",
                         key=f"preview_product_{poll_id}")
        swipe_card({**card_data(brief, products[i]), "preview_only": True}, key=f"preview_swipe_{poll_id}_{i}")
        if products[i].url:
            st.caption(f"[Open the product page]({products[i].url})")


def friend_view(poll_id: str) -> None:
    loaded = storage.load_products(poll_id, include_comments=False)
    if not loaded:
        st.error("Poll not found.")
        return
    brief, products, comments = loaded
    vid = browser_voter_id()
    if vid is None:  # first run: the browser id arrives on the next rerun
        return
    if not st.session_state.get(f"sent_{poll_id}") and storage.has_submitted(poll_id, vid):
        st.markdown(f'<div class="c4m-outcome" style="background:{LIME};color:{INK}">'
                    '<div class="big">You already voted</div>'
                    '<div>Thanks! Each person votes once. Your friend will see your vote.</div></div>',
                    unsafe_allow_html=True)
        return
    if len(products) > 1:
        friend_multi_view(poll_id, brief, products)
        return
    product = products[0]
    vkey, skey = f"vote_{poll_id}", f"sent_{poll_id}"
    rnd = st.session_state.setdefault(f"round_{poll_id}", 0)

    if st.session_state.get(skey):
        bg, fg, label = VOTE_STYLE[st.session_state[skey]]
        st.markdown(f'<div class="c4m-outcome" style="background:{bg};color:{fg}">'
                    f'<div class="big">Thanks!</div><div>You voted {esc(label)}. Your friend will see it.</div></div>',
                    unsafe_allow_html=True)
        return

    vote = st.session_state.get(vkey)
    if vote is None:
        name = esc(brief.shopper_name)
        st.markdown(f'<div class="c4m-hero" style="font-size:2rem">Should {name or "your friend"} buy this?</div>',
                    unsafe_allow_html=True)
        new_vote = swipe_card(card_data(brief, product), key=f"swipe_{poll_id}_{rnd}")
        if new_vote:
            st.session_state[vkey] = new_vote
            st.rerun()
        if product.url:
            st.caption(f"[Open the product page]({product.url})")
        return

    bg, fg, label = VOTE_STYLE[vote]
    st.markdown(f'<div class="c4m-outcome" style="background:{bg};color:{fg}">'
                f'<div style="font-size:.9rem;opacity:.8">Your vote</div><div class="big">{esc(label)}</div></div>',
                unsafe_allow_html=True)
    with st.form("why"):
        name = st.text_input("Your name")
        st.markdown("**Why? (optional)**")
        reasons = []
        if vote == "against":
            reasons = rejection_reasons(brief, f"reject_{poll_id}_{rnd}")
        else:
            st.markdown(" ".join(f'<span class="c4m-pill" style="color:{INK}">{esc(m.text)}</span>'
                                 for m in brief.must_haves), unsafe_allow_html=True)
        text = st.text_area("Anything else? (optional)",
                            placeholder="Share your thoughts…")
        if st.form_submit_button("Send", type="primary", use_container_width=True):
            storage.add_comments(poll_id, name, [vote_entry(0, vote, reasons, text)], voter_id=voter_id(poll_id))
            st.session_state[skey] = vote
            st.rerun()
    if st.button("Change my vote"):
        st.session_state.pop(vkey)
        st.session_state[f"round_{poll_id}"] = rnd + 1
        st.rerun()


def friend_multi_view(poll_id: str, brief: Brief, products: list) -> None:
    """2-3 products: friends pick one side by side, or swipe one card per product."""
    n = len(products)
    rnd = st.session_state.setdefault(f"round_{poll_id}", 0)
    skey, nkey = f"sent_{poll_id}", f"fname_{poll_id}"
    pkey, ikey, vkey = f"pick_{poll_id}_{rnd}", f"swipe_i_{poll_id}_{rnd}", f"swipe_v_{poll_id}_{rnd}"

    if st.session_state.get(skey):
        st.markdown(f'<div class="c4m-outcome" style="background:{LIME};color:{INK}">'
                    '<div class="big">Thanks!</div><div>Your votes are in. Your friend will see them.</div></div>',
                    unsafe_allow_html=True)
        return

    name = esc(brief.shopper_name)
    st.markdown(f'<div class="c4m-hero" style="font-size:2rem">Which one should {name or "your friend"} buy?</div>', unsafe_allow_html=True)
    mode = st.segmented_control("Vote by", ["Pick one", "Swipe"], default="Pick one",
                                key=f"mode_{poll_id}_{rnd}", label_visibility="collapsed") or "Pick one"
    if st.session_state.get(f"lastmode_{poll_id}") != mode:  # switching modes starts the vote over
        for k in (pkey, ikey, vkey):
            st.session_state.pop(k, None)
        st.session_state[f"lastmode_{poll_id}"] = mode

    def send(votes: list[tuple[int, str, str]], author: str) -> None:
        st.session_state[nkey] = author
        storage.add_comments(poll_id, author, votes, voter_id=voter_id(poll_id))
        for k in (pkey, ikey, vkey):
            st.session_state.pop(k, None)
        st.session_state[skey] = True
        st.rerun()

    if mode == "Pick one":
        choice = st.session_state.get(pkey)
        if choice is None:
            st.caption("Tap the one you'd buy.")
            # Same-size cards, rows centered: 2 → 2, 3 → 3, 4 → 2 + 2, 5 → 3 + 2.
            rows = {4: [2, 2], 5: [3, 2]}.get(n, [n])
            start = 0
            for r, size in enumerate(rows):
                with st.container(key=f"pickrow_{r}", horizontal=True, horizontal_alignment="center", gap="small"):
                    for i in range(start, start + size):
                        product = products[i]
                        with st.container(key=f"pickcard_{i}"):
                            if swipe_card({**card_data(brief, product), "gallery_only": True, "pickable": True},
                                          key=f"gallery_{poll_id}_{rnd}_{i}") == "pick":
                                st.session_state[pkey] = i
                                st.rerun()
                            if product.url:
                                st.markdown(f'<div class="c4m-cardlink"><a href="{esc(product.url)}" target="_blank">'
                                            'Open the product page</a></div>', unsafe_allow_html=True)
                start += size
            if st.button("None of these", key=f"pickbtn_{poll_id}_{rnd}_none", use_container_width=True):
                st.session_state[pkey] = -1
                st.rerun()
            return
        picked = compare.short_name(products[choice], choice) if choice >= 0 else "None of these"
        bg, fg = (LIME, INK) if choice >= 0 else (ORANGE, "#fff")
        st.markdown(f'<div class="c4m-outcome" style="background:{bg};color:{fg}">'
                    f'<div style="font-size:.9rem;opacity:.8">Your pick</div><div class="big">{esc(picked)}</div></div>',
                    unsafe_allow_html=True)
        with st.form(f"why_pick_{rnd}"):
            author = st.text_input("Your name", value=st.session_state.get(nkey, ""))
            selected = {}
            for i, product in enumerate(products):
                if choice == -1:
                    st.markdown(f"**{compare.short_name(product, i)}**")
                    selected[i] = rejection_reasons(brief, f"pick_reject_{poll_id}_{rnd}_{choice}_{i}")
            text = st.text_area("Why? (optional)", placeholder="e.g. Warmer, and it has a hood")
            if st.form_submit_button("Send", type="primary", use_container_width=True):
                votes = ([vote_entry(choice, "preference", [], text)] if choice >= 0 else
                         [vote_entry(i, "against", selected.get(i, []), text) for i in range(n)])
                send(votes, author)
        if st.button("Change my pick"):
            st.session_state.pop(pkey)
            st.rerun()
        return

    # Swipe: one card per product, straight to the next; name and reason once at the end.
    votes = st.session_state.setdefault(vkey, [])
    i = len(votes)
    if i < n:
        st.caption(f"{i + 1} of {n}")
        new_vote = swipe_card(card_data(brief, products[i]), key=f"swipe_{poll_id}_{rnd}_{i}")
        if new_vote:
            votes.append((i, new_vote, ""))
            st.rerun()
        if products[i].url:
            st.caption(f"[Open the product page]({products[i].url})")
        return
    rows = "".join(f'<div class="c4m-voterow"><span>{esc(compare.short_name(products[j], j))}</span>'
                   f'<span class="v"><i style="background:{VOTE_STYLE[v][0]}"></i>{esc(VOTE_STYLE[v][2][2:])}</span></div>'
                   for j, v, _ in votes)
    st.markdown(f'<div class="c4m-votesum"><div class="c4m-said" style="margin-top:0">Your votes</div>{rows}</div>',
                unsafe_allow_html=True)
    with st.form(f"why_swipe_{rnd}"):
        author = st.text_input("Your name", value=st.session_state.get(nkey, ""))
        selected = {}
        for j, v, _ in votes:
            if v == "against":
                st.markdown(f"**{compare.short_name(products[j], j)}**")
                selected[j] = rejection_reasons(brief, f"swipe_reject_{poll_id}_{rnd}_{j}")
        text = st.text_area("Why? (optional)", placeholder="e.g. The first one looks warmer, the others are over budget")
        if st.form_submit_button("Send", type="primary", use_container_width=True):
            send([vote_entry(j, v, selected.get(j, []), text) for j, v, _ in votes], author)
    if st.button("Start over"):
        votes.clear()
        st.rerun()


# ---------------------------------------------------------------- shopper: result
def votes_bar_html(counts: dict) -> str:
    total = sum(counts.get(k, 0) for k in ("support", "against", "not_sure", "preference")) or 1
    colors = {k: VOTE_STYLE[k][0] for k in VOTE_STYLE} | {"preference": BLUE}
    segs = "".join(f'<div style="width:{100 * counts.get(k, 0) / total}%;background:{colors[k]}"></div>'
                   for k in ("preference", "support", "not_sure", "against"))
    return (f'<div class="c4m-votebox"><div class="c4m-votes">{segs}</div>'
            f'<div style="font-size:.85rem;color:#6B6B78">♥ {counts.get("support", 0)} buy it · '
            f'? {counts.get("not_sure", 0)} not sure · ✕ {counts.get("against", 0)} not now · ★ {counts.get("preference", 0)} favorite</div></div>')


def show_friend_votes(comments, brief=None):
    st.markdown("### What your friends think")
    st.markdown(votes_bar_html(vote_counts(comments)), unsafe_allow_html=True)
    for c in comments:
        st.markdown(f'<div class="c4m-voterow"><b>{esc(c.author)}</b><span>{esc("★ Favorite" if c.vote == "preference" else VOTE_STYLE[c.vote][2])}</span></div>'
                    f'<div class="c4m-comment">{esc(comment_text(c, brief))}</div>', unsafe_allow_html=True)
    if not comments:
        st.caption("No votes yet.")


def result_view(result_token: str) -> None:
    poll_id = storage.poll_for_result(result_token)
    if poll_id is None:
        st.error("Invalid or expired private results link.")
        return
    loaded = storage.load_products(poll_id)
    if not loaded:
        st.error("Poll not found.")
        return
    brief, products, comments = loaded
    ai_settings.render()
    st.markdown('<div class="c4m-hero" style="font-size:2rem">Your decision</div>', unsafe_allow_html=True)
    if len(products) > 1:
        result_multi_view(poll_id, brief, products, comments)
        return
    product = products[0]
    theme.product_strip(product, brief)
    theme.image_preview(product, key=f"result_preview_{poll_id}")
    st.caption(f"{len(comments)} friend response{'s' if len(comments) != 1 else ''}")

    show_friend_votes(comments, brief)
    rkey = f"result_{poll_id}_{decision_cache_key(brief, products, comments)}"
    if rkey not in st.session_state:
        if not st.button("Analyze", type="primary", use_container_width=True):
            st.code(f"{base_url()}?poll={poll_id}", language=None)
            st.caption("Friend link above. Analyze once a few friends have voted.")
            return
        try:
            with st.spinner("Checking the page against your must-haves…"):
                st.session_state[rkey] = run_decision(brief, product, comments, cache=st.session_state.setdefault("decision_stages", {}))
        except Exception:
            st.error("Analysis could not be completed. Please try again.")
            return
        st.rerun()  # redraw without the Analyze button
    result_detail(brief, product, comments, rkey)


def result_multi_view(poll_id: str, brief: Brief, products: list, comments: list) -> None:
    """2-3 products: a comparison on top, then one tab per product with the usual result."""
    n = len(products)
    per = [[c for c in comments if c.product_index == i] for i in range(n)]
    friends = storage.submission_count(poll_id)
    st.caption(f"{n} products · {friends} friend response{'s' if friends != 1 else ''}")
    rkey = f"result_{poll_id}_{decision_cache_key(brief, products, comments)}"
    keys = [f"{rkey}_{i}" for i in range(n)]
    for i, product in enumerate(products):
        with st.expander(f"Friend votes · {compare.short_name(product, i)}", expanded=True):
            theme.product_strip(product, brief)
            show_friend_votes(per[i], brief)
    if not all(k in st.session_state for k in keys):
        if not st.button("Analyze", type="primary", use_container_width=True):
            st.code(f"{base_url()}?poll={poll_id}", language=None)
            st.caption("Friend link above. Analyze once a few friends have voted.")
            return
        try:
            with st.spinner("Checking each product against your must-haves…"):
                for i, product in enumerate(products):
                    st.session_state[keys[i]] = run_decision(brief, product, per[i], cache=st.session_state.setdefault("decision_stages", {}),
                                                             other_products=[p for j, p in enumerate(products) if j != i])
        except Exception:
            st.error("Analysis could not be completed. Please try again.")
            return
        st.rerun()
    results = [st.session_state[k] for k in keys]

    best = compare.ranking(results)[0]
    fits = not compare.ruled_out(results[best])
    bg, fg = (LIME, INK) if fits else (ORANGE, "#fff")
    st.markdown(f'<div class="c4m-outcome" style="background:{bg};color:{fg}">'
                f'<div style="font-size:.9rem;opacity:.8">{"Best fit" if fits else "None fits yet"}</div>'
                f'<div class="big">{esc(compare.short_name(products[best], best) if fits else "Keep looking")}</div>'
                f'<div class="c4m-headline">{esc(compare.best_fit(products, results))}</div></div>',
                unsafe_allow_html=True)
    rows = []
    for i in compare.ranking(results):
        r = results[i]
        label = theme.OUTCOME_STYLE[r.outcome][2]
        out = ' <span class="c4m-tag">Ruled out</span>' if compare.ruled_out(r) else ""
        total = sum(r.vote_counts.get(v, 0) for v in ("support", "against", "not_sure"))
        rows.append(f'<tr><td><b>{esc(compare.short_name(products[i], i))}</b>{out}</td><td>{esc(label)}</td>'
                    f'<td>{compare.met(r)}/{len(r.checks)} met</td>'
                    f'<td>♥ {r.vote_counts.get("support", 0)} of {total} · ★ {r.vote_counts.get("preference", 0)} favorites</td></tr>')
    st.markdown('<table class="c4m-compare"><tr><th>Product</th><th>Verdict</th><th>Must-haves</th>'
                f'<th>Friends</th></tr>{"".join(rows)}</table>', unsafe_allow_html=True)

    tabs = st.tabs([f"{i + 1}. {compare.short_name(p, i, 24)}" for i, p in enumerate(products)])
    for i, tab in enumerate(tabs):
        with tab:
            theme.product_strip(products[i], brief)
            result_detail(brief, products[i], per[i], keys[i])


def result_detail(brief: Brief, product, comments: list, rkey: str) -> None:
    """The single-product result: outcome card, must-have cards and questions."""
    result = st.session_state[rkey]
    bg, fg, label, tagline = theme.OUTCOME_STYLE[result.outcome]
    st.markdown(f'<div class="c4m-outcome" style="background:{bg};color:{fg}"><div class="big">{label}</div>'
                f'<div class="c4m-headline">{esc(result_headline.headline(result))}</div>'
                f'{votes_bar_html(result.vote_counts)}'
                f'<div style="margin-top:1rem;opacity:.9">{esc(result.explanation)}</div></div>',
                unsafe_allow_html=True)
    vote_only_note.show(comments)

    if result.checks:
        st.markdown("### Your must-haves")
    by_id = {c.id: c for c in comments}
    cards = []
    for m in result_requirements(brief):
        check = next((c for c in result.checks if c.must_have_id == m.id), None)
        if check is None:
            continue
        color, icon, clabel = theme.STATUS_STYLE[check.status]
        if check.basis == "calculated":
            clabel = {"met": "Within budget", "not_met": "Over budget", "not_stated": "Price not confirmed"}[check.status]
        if check.basis == "visual":
            clabel = {"met": "Likely a match · AI visual assessment", "not_met": "Likely not a match · AI visual assessment", "not_stated": "Unclear from image"}[check.status]
        inner = (f'<div class="c4m-status" style="color:{color}"><span style="background:{color}">{icon}</span>'
                 f'{clabel}</div><h4>{esc(m.text)}</h4>')
        if check.evidence:
            where = "In your screenshot" if product.source == "screenshot" else "On the page"
            inner += f'<div class="c4m-quote">{where}: “{esc(check.evidence)}”</div>'
        elif check.note:
            inner += f'<div class="c4m-quote">{esc(check.note)}</div>'
        said = []
        for link in result.comment_links:
            if link.must_have_id == m.id:
                c = by_id[link.comment_id]
                said.append(f'<div class="c4m-comment">{STANCE_ICON[link.stance]} <b>{esc(c.author)}</b>: '
                            f'{esc(comment_text(c, brief))}</div>')
        if said:
            inner += '<div class="c4m-said">Friends said</div>' + "".join(said)
        cards.append(f'<div class="c4m-card" style="border-left-color:{color}">{inner}</div>')
    st.markdown("".join(cards), unsafe_allow_html=True)

    result = focused_questions.render(brief, product, result, rkey)
    if result.questions:
        items = "".join(f"<li>{esc(q)}</li>" for q in result.questions)
        st.markdown(f'<div class="c4m-outcome" style="background:{BLUE};color:#fff;margin-top:18px">'
                    f'<h4 style="margin:0 0 .4rem;color:#fff">Check before buying</h4><ul>{items}</ul></div>',
                    unsafe_allow_html=True)



def valid_email(text: str) -> bool:
    address = text.strip()
    return "@" in address and "." in address.rsplit("@", 1)[-1]


def login_view() -> None:
    logo_path = Path(__file__).resolve().parent / "choose4me-logo.png"
    logo_data = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    st.markdown('''<style>
    .st-key-card_login {max-width:480px;margin:0 auto;}
    .login-brand {display:flex;align-items:center;justify-content:flex-start;gap:14px;margin:0 0 20px;}
    .login-brand img {width:72px;height:auto;border-radius:15px;}
    .login-title {font-size:2.7rem;font-weight:800;line-height:1.05;letter-spacing:-.055em;margin:12px 0;}
    .login-note {color:#6B6B78;font-size:.95rem;line-height:1.6;margin-bottom:24px;}
    </style>''', unsafe_allow_html=True)
    with st.container(key="card_login"):
        st.markdown(f'<div class="login-brand"><img src="data:image/png;base64,{logo_data}" alt="Choose4Me"><span class="c4m-pill" style="background:#CDB4F6;border:0;margin:0">A little clarity, together.</span></div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="login-title">Good choices<br>start here.</div>'
                    '<div class="login-note">Your friends\' take, checked against what you actually need.</div>',
                    unsafe_allow_html=True)
        log_in, sign_up = st.tabs(["Log in", "Sign up"])
        with log_in:
            st.subheader("Welcome back")
            with st.form("login_preview", border=False):
                email = st.text_input("Email address", placeholder="you@example.com")
                st.text_input("Password", type="password", placeholder="Any password works in the preview")
                submitted = st.form_submit_button("Log in →", type="primary", use_container_width=True)
            if submitted:
                if not valid_email(email):
                    st.error("Enter an email address to try the preview, or continue as a guest.")
                else:
                    st.session_state["demo_user"] = email.strip().split("@", 1)[0]
                    st.rerun()
        with sign_up:
            st.subheader("Create your account")
            with st.form("signup_preview", border=False):
                name = st.text_input("Your name", placeholder="Friends will see it")
                new_email = st.text_input("Email address", placeholder="you@example.com", key="signup_email")
                st.text_input("Password", type="password", placeholder="Any password works in the preview",
                              key="signup_password")
                created = st.form_submit_button("Sign up →", type="primary", use_container_width=True)
            if created:
                if not name.strip() or not valid_email(new_email):
                    st.error("Enter your name and an email address, or continue as a guest.")
                else:
                    st.session_state["demo_user"] = name.strip()
                    st.rerun()
        st.caption("Just looking around?")
        if st.button("Continue as a guest", use_container_width=True):
            st.session_state["demo_user"] = "Guest"
            st.rerun()


params = st.query_params
if "preview" in params:
    friend_preview_view(params["preview"])
elif "poll" in params:
    friend_view(params["poll"])
elif "result" in params:
    result_view(params["result"])
else:
    if "demo_user" not in st.session_state:
        login_view()
    else:
        greeting, logout = st.columns([3, 1])
        user = st.session_state["demo_user"]
        greeting.caption("Hi, Guest · Demo session" if user == "Guest" else f"Hi, {user}")
        if logout.button("Log out", use_container_width=True):
            st.session_state.pop("demo_user", None)
            st.session_state.pop("created_poll", None)
            st.session_state.pop("pending_poll", None)
            st.rerun()
        shopper_view()
