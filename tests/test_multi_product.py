"""Multi-product polls: storage keeps old polls working, and the comparison picks the best fit.

    LLM_MODE=mock pytest -q tests/test_multi_product.py
"""
import json

from core import compare, storage
from core.schemas import Brief, DecisionResult, MustHave, MustHaveCheck, Product

BRIEF = Brief(intended_use="x", must_haves=[MustHave(id="m1", text="warm"), MustHave(id="m2", text="hood")])


def product(title):
    return Product(title=title, page_text=title)


def result(outcome, statuses, support=0, against=0):
    checks = [MustHaveCheck(must_have_id=f"m{i + 1}", status=s) for i, s in enumerate(statuses)]
    return DecisionResult(outcome=outcome, checks=checks, comment_links=[],
                          vote_counts={"support": support, "against": against, "not_sure": 0})


def test_poll_with_three_products_and_votes(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "POLLS_DIR", tmp_path)
    pid = storage.create_poll(BRIEF, [product("A"), product("B"), product("C")])
    storage.add_comments(pid, "Amy", [(0, "against", ""), (1, "support", "warmer"), (2, "against", "")])
    brief, products, comments = storage.load_products(pid)
    assert [p.title for p in products] == ["A", "B", "C"]
    assert [(c.product_index, c.vote, c.text) for c in comments] == [
        (0, "against", ""), (1, "support", "warmer"), (2, "against", "")]
    assert storage.load_poll(pid)[1].title == "A"


def test_unknown_poll_returns_none(tmp_path, monkeypatch):
    # Polls moved from JSON files to SQLite; an id that is not in the database loads as None.
    monkeypatch.setattr(storage, "POLLS_DIR", tmp_path)
    assert storage.load_products("missing") is None


def test_ranking_outcome_then_must_haves_then_votes():
    results = [
        result("check_first", ["met", "not_stated"], support=5),
        result("buy", ["met", "met"], support=1),
        result("do_not_buy_now", ["not_met", "met"], support=9),
        result("check_first", ["met", "not_stated"], support=7),
    ]
    assert compare.ranking(results) == [1, 3, 0, 2]
    assert compare.ruled_out(results[2]) and not compare.ruled_out(results[0])


def test_best_fit_sentence():
    products = [product("Puffer A"), product("Parka B")]
    results = [result("check_first", ["met", "not_stated"], support=3, against=1),
               result("buy", ["met", "met"], support=2, against=2)]
    assert compare.best_fit(products, results) == (
        "It meets every must-have. 2 of 4 friends said buy it.")
    none = [result("do_not_buy_now", ["not_met", "met"]), result("do_not_buy_now", ["met", "not_met"])]
    assert compare.best_fit(products, none).startswith("None of them fits yet")


def test_comment_about_other_option_is_not_evidence_for_this_one():
    from core.feedback import about_other_product, link_comments
    from core.schemas import Brief, Comment, MustHave, Product
    owala = Product(title="FreeSip Stainless Steel Insulated Bottle", brand="Owala")
    stanley = Product(title="Stanley 40 oz. Quencher H2.0 FlowState Tumbler", brand="Stanley")
    assert about_other_product("My Stanley leaked in my bag and soaked my laptop.", owala, [stanley])
    assert not about_other_product("The Owala colors are so cute.", owala, [stanley])
    assert not about_other_product("Better than the Stanley, the Owala never leaks.", owala, [stanley])
    assert not about_other_product("My Stanley leaked.", owala, [])  # single-product poll: unchanged

    brief = Brief(intended_use="class", must_haves=[MustHave(id="m1", text="Leak-proof")])
    c = Comment(id="c1", vote="preference", text="My Stanley leaked in my bag and soaked my laptop.")
    links = link_comments(brief, [c], owala, [stanley])
    assert links[0].must_have_id is None


def test_favorites_count_in_headline_and_bar():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
    from result_headline import headline
    from core.schemas import DecisionResult
    r = DecisionResult(outcome="check_first", checks=[], comment_links=[], vote_counts={"support": 0, "against": 0, "not_sure": 0, "preference": 3}, explanation="")
    assert headline(r).startswith("3 friends picked this as their favorite")
