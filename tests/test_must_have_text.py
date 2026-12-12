from core.must_have_text import split_must_haves


def test_semicolons_split():
    text = "Has active noise cancellation; Sweat-resistant enough to wear at the gym; Works normally with my Android phone"
    assert split_must_haves(text) == [
        "Has active noise cancellation",
        "Sweat-resistant enough to wear at the gym",
        "Works normally with my Android phone",
    ]


def test_periods_and_chinese_punctuation_split():
    assert split_must_haves("Leak-proof. Keeps cold 12 hours. Dishwasher safe.") == [
        "Leak-proof", "Keeps cold 12 hours", "Dishwasher safe"]
    assert split_must_haves("防水；有帽子。能机洗") == ["防水", "有帽子", "能机洗"]


def test_existing_separators_still_work():
    assert split_must_haves("Warm\nHas a hood, Machine washable") == ["Warm", "Has a hood", "Machine washable"]


def test_numbers_and_abbreviations_stay_whole():
    assert split_must_haves("Under $1,000; Rated 4.5 stars or more") == ["Under $1,000", "Rated 4.5 stars or more"]
    assert split_must_haves("Ships to the U.S. within a week") == ["Ships to the U.S. within a week"]


def test_empty_input():
    assert split_must_haves("") == []
    assert split_must_haves(" ;  . \n") == []
