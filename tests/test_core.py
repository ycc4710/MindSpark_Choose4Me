"""Fast tests that need no API key (run with LLM_MODE=mock).

    LLM_MODE=mock pytest -q
"""
import json
import os
from pathlib import Path

os.environ["LLM_MODE"] = "mock"

from core import check_musthaves, feedback  # noqa: E402
from core.decide import decide  # noqa: E402
from core.evidence import quote_in_text  # noqa: E402
from core.extract import parse_html  # noqa: E402
from core.pipeline import run_decision  # noqa: E402
from core.schemas import Brief, Comment, CommentLink, MustHave, MustHaveCheck, Product  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PAGE = "Shell: 100% nylon. Padding: 100% polyester.\nDetachable hood with adjustable drawcord."


def test_quote_check_accepts_verbatim_and_rejects_invented():
    assert quote_in_text("Detachable hood", PAGE)
    assert quote_in_text("“Detachable  hood”", PAGE)  # smart quotes + spacing
    assert not quote_in_text("rated to -20F", PAGE)
    assert not quote_in_text("", PAGE)


def test_invented_quote_is_downgraded(monkeypatch):
    brief = Brief(intended_use="x", must_haves=[MustHave(id="m1", text="warm below freezing")])
    fake = {"checks": [{"must_have_id": "m1", "status": "met", "evidence": "rated to -20F", "note": ""}]}
    monkeypatch.setattr(check_musthaves.llm, "call_json", lambda *a, **k: fake)
    [c] = check_musthaves.check_must_haves(brief, Product(page_text=PAGE))
    assert c.status == "not_stated"


def test_comment_with_fake_excerpt_becomes_taste(monkeypatch):
    brief = Brief(intended_use="x", must_haves=[MustHave(id="m1", text="warm")])
    comments = [Comment(id="c1", text="love the color")]
    fake = {"links": [{"comment_id": "c1", "must_have_id": "m1", "stance": "concern", "excerpt": "not warm"}]}
    monkeypatch.setattr(feedback.llm, "call_json", lambda *a, **k: fake)
    [link] = feedback.link_comments(brief, comments)
    assert link.must_have_id is None


def test_decision_rules():
    brief = Brief(intended_use="x", budget=150,
                  must_haves=[MustHave(id="m1", text="a"), MustHave(id="m2", text="b")])
    prod = Product(price=100, currency="USD", page_text="")
    met = MustHaveCheck(must_have_id="m1", status="met")
    assert decide(brief, prod, [met, MustHaveCheck(must_have_id="m2", status="met")], [], {}).outcome == "buy"
    assert decide(brief, prod, [met, MustHaveCheck(must_have_id="m2", status="not_stated")], [], {}).outcome == "check_first"
    assert decide(brief, prod, [met, MustHaveCheck(must_have_id="m2", status="not_met")], [], {}).outcome == "do_not_buy_now"
    over = Product(price=200, currency="USD", page_text="")
    assert decide(brief, over, [met, MustHaveCheck(must_have_id="m2", status="met")], [], {}).outcome == "do_not_buy_now"


def test_json_ld_price_is_read():
    html = """<html><head><meta property="og:title" content="Jacket">
    <script type="application/ld+json">{"@type":"Product","name":"Jacket",
    "offers":{"price":"129.00","priceCurrency":"USD"}}</script></head><body>Warm jacket</body></html>"""
    p = parse_html(html)
    assert p.title == "Jacket" and p.price == 129.0 and p.currency == "USD"
    assert "Warm jacket" in p.page_text


def test_example_scenario_runs_end_to_end_in_mock_mode():
    s = json.loads((ROOT / "data/scenarios/s01_winter_jacket.json").read_text())
    r = run_decision(Brief(**s["brief"]), Product(**s["product"]), [Comment(**c) for c in s["comments"]])
    assert r.outcome == "check_first"  # mock mode: nothing can be verified
    assert len(r.checks) == 4 and len(r.comment_links) == 5  # 3 must-haves + the automatic budget check


def test_summary_keeps_only_verified_highlights_and_prices(monkeypatch):
    from core import summarize as sm
    page = "Amazon.com\nCozy Puffer Jacket\n$89.00\nDetachable hood. Polyester fill."
    fake = {"title": "Cozy Puffer Jacket", "price": 89.0, "currency": "USD",
            "highlights": [{"text": "Detachable hood", "evidence": "Detachable hood"},
                           {"text": "Rated to -20F", "evidence": "rated to -20F"}]}
    monkeypatch.setattr(sm.llm, "call_json", lambda *a, **k: fake)
    p = sm.summarize(Product(title="Amazon.com", page_text=page))
    assert p.title == "Cozy Puffer Jacket" and p.price == 89.0
    assert p.highlights == ["Detachable hood"]
    fake["price"] = 79.0  # not on the page -> stays unknown
    assert sm.summarize(Product(page_text=page)).price is None


def test_bare_dollar_defaults_to_usd_unless_user_picks_cad(monkeypatch):
    from core import summarize as sm
    page = "Cloudsurfer 2\n$125.00 (was $160.00)\nBuilt for everyday running."
    fake = {"title": "Cloudsurfer 2", "price": 125.0, "currency": None, "highlights": []}
    monkeypatch.setattr(sm.llm, "call_json", lambda *a, **k: fake)
    assert sm.summarize(Product(page_text=page, source="screenshot")).currency == "USD"
    assert sm.summarize(Product(page_text=page, source="screenshot"), currency_hint="CAD").currency == "CAD"
    fake["currency"] = "USD"  # the user's CAD pick wins over the model's guess for a bare $
    assert sm.summarize(Product(page_text=page, source="screenshot"), currency_hint="CAD").currency == "CAD"


def test_marked_dollar_keeps_page_currency(monkeypatch):
    from core import summarize as sm
    fake = {"title": "Boot", "price": 125.0, "currency": "CAD", "highlights": []}
    monkeypatch.setattr(sm.llm, "call_json", lambda *a, **k: fake)
    for page in ("Boot\nC$125.00", "Boot\nCA$ 125", "Boot\n$125.00 CAD"):
        assert sm.summarize(Product(page_text=page, source="screenshot")).currency == "CAD", page
    fake["currency"] = "EUR"
    assert sm.summarize(Product(page_text="Boot\n€125.00", source="screenshot"), currency_hint="CAD").currency == "EUR"


def test_bot_check_page_is_detected():
    from core.extract import looks_blocked
    blocked = Product(page_text="Amazon.com\nClick the button below to continue shopping\nContinue shopping")
    assert looks_blocked(blocked)
    assert not looks_blocked(Product(page_text="Real product description. " * 40))


def test_known_blockers():
    from core.extract import known_blocker
    assert known_blocker("https://www.amazon.com/dp/B0D2P7M3DL") == "Amazon"
    assert known_blocker("www.amazon.co.uk/x") == "Amazon"
    assert known_blocker("https://shop.example.com/jacket") is None


def test_screenshots_are_transcribed_and_marked(monkeypatch):
    import io
    from PIL import Image
    from core import vision
    from core.extract import from_text
    buf = io.BytesIO(); Image.new("RGB", (2400, 5000), "white").save(buf, "PNG")
    url = vision.to_data_url(buf.getvalue())
    assert url.startswith("data:image/jpeg;base64,")
    monkeypatch.setattr(vision.llm, "call_json", lambda *a, **k: {"text": "Puffer Jacket\n$56.90\nDetachable hood"})
    text = vision.transcribe([url])
    p = from_text(text, source="screenshot")
    assert p.source == "screenshot" and "Detachable hood" in p.page_text
    monkeypatch.setattr(vision.llm, "call_json", lambda *a, **k: None)  # mock mode / failure
    assert vision.transcribe([url]) is None


def test_thin_product_is_flagged():
    from core.summarize import too_thin
    assert too_thin(Product(title="Jacket", price=54.1, page_text="Jacket $54.10"))
    rich = Product(title="Jacket", page_text="x" * 400, highlights=["100% polyester", "Machine wash cold"])
    assert not too_thin(rich)


def test_social_decision_after_constraints():
    for brief, product, checks in [
        (Brief(intended_use="x"), Product(), []),
        (Brief(intended_use="x", budget=100, must_haves=[MustHave(id="m1", text="hood")]),
         Product(price=90, currency="USD"), [MustHaveCheck(must_have_id="m1", status="met")]),
    ]:
        for votes, expected in [
            ({"support": 3, "against": 1}, "buy"),
            ({"support": 1, "against": 3}, "do_not_buy_now"),
            ({"support": 1, "against": 1}, "check_first"),
            ({"support": 1, "not_sure": 3}, "check_first"),
            ({"support": 2, "against": 1, "not_sure": 1}, "check_first"),
        ]:
            assert decide(brief, product, checks, [], votes).outcome == expected
        assert decide(brief, product, checks, [], {"preference": 5}).outcome == ("buy" if checks else "check_first")


def test_friend_votes_cannot_override_hard_constraints():
    brief = Brief(intended_use="x", budget=100, must_haves=[MustHave(id="m1", text="hood")])
    for status, price, expected in [
        ("not_met", 90, "do_not_buy_now"),
        ("met", 120, "do_not_buy_now"),
        ("not_stated", 90, "check_first"),
        ("met", None, "check_first"),
    ]:
        assert decide(brief, Product(price=price, currency="USD"),
                      [MustHaveCheck(must_have_id="m1", status=status)], [],
                      {"support": 10}).outcome == expected
