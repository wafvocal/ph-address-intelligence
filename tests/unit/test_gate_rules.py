"""The gate's two rules on hand-built outcome changes, including the trades that the earlier
count-based rules let through or wrongly blocked (16 December review)."""

from ph_address.eval.gate import _field_findings


def _keys(before: list[str], after: list[str], expectations: list[str]) -> list[str]:
    return [finding.key for finding in _field_findings("town", before, after, expectations)]


def test_lucky_guesses_that_turn_wrong_fail() -> None:
    before = ["lucky_guess"] * 100 + ["right"] * 900
    after = ["wrong"] * 100 + ["right"] * 900
    assert "town cost" in _keys(before, after, ["abstain"] * 100 + ["fill"] * 900)


def test_trading_guesses_for_wrong_fills_fails() -> None:
    before = ["lucky_guess"] * 100 + ["missed"] * 99 + ["right"] * 800
    after = ["right_blank"] * 100 + ["wrong"] * 99 + ["right"] * 800
    expectations = ["abstain"] * 100 + ["fill"] * 99 + ["fill"] * 800
    assert "town cost" in _keys(before, after, expectations)


def test_losing_inferred_values_fails() -> None:
    before, after = ["right"] * 500, ["acceptable_blank"] * 500
    assert "town cost" in _keys(before, after, ["either"] * 500)


def test_turning_wrong_fills_into_blanks_passes_even_if_one_answer_is_lost() -> None:
    before = ["wrong"] * 100 + ["right"]
    after = ["missed"] * 100 + ["missed"]
    assert _keys(before, after, ["fill"] * 101) == []


def test_more_guesses_fail_even_when_they_are_right() -> None:
    before, after = ["right_blank"] * 50, ["lucky_guess"] * 50
    assert _keys(before, after, ["abstain"] * 50) == ["town guesses"]


def test_an_unchanged_run_passes() -> None:
    outcomes = ["right", "wrong", "missed", "right_blank", "lucky_guess"]
    assert _keys(outcomes, outcomes, ["fill", "fill", "fill", "abstain", "abstain"]) == []
