import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))

from result_headline import headline  # noqa: E402

from core.schemas import DecisionResult, MustHaveCheck  # noqa: E402


def result(statuses, votes):
    checks = [MustHaveCheck(must_have_id=f"m{i}", status=s) for i, s in enumerate(statuses)]
    return DecisionResult(outcome="check_first", checks=checks, comment_links=[], vote_counts=votes)


def test_friends_say_buy_but_page_is_silent():
    r = result(["met", "not_stated", "met"], {"support": 4, "not_sure": 1, "against": 0})
    assert headline(r) == "4 of 5 friends say buy it, but 1 of your 3 must-haves isn't on the page."


def test_not_met_wins_over_not_stated():
    r = result(["not_met", "not_stated"], {"support": 3, "against": 1})
    assert headline(r) == "3 of 4 friends say buy it, but 1 of your 2 must-haves is not met."


def test_friends_against_but_page_backs_everything():
    r = result(["met", "met"], {"support": 1, "against": 3})
    assert headline(r) == "3 of 4 friends say not to buy, and all specified requirements are met."


def test_no_votes_yet():
    r = result(["not_stated"], {})
    assert headline(r) == "No friends have voted yet, and your must-have isn't on the page."


def test_page_silent_on_everything():
    r = result(["not_stated", "not_stated", "not_stated"], {"support": 4, "not_sure": 1})
    assert headline(r) == "4 of 5 friends say buy it, but none of your 3 must-haves are confirmed."


def test_social_headline_without_hard_requirements():
    assert headline(result([], {"support": 3, "against": 1})) == "3 of 4 friends say buy it; no hard requirements were set."
    assert headline(result([], {})) == "No friends have voted yet, and no hard requirements were set."
    assert "no clear majority" in headline(result(["met"], {"support": 1, "not_sure": 1}))
