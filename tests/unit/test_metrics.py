import pandas as pd
import pytest

from ph_address.eval.metrics import outcome, outcomes, summarize


@pytest.mark.parametrize(
    ("predicted", "truth", "expectation", "expected"),
    [
        ("A", "A", "fill", "right"),
        ("A", "A", "either", "right"),
        ("A", "A", "abstain", "lucky_guess"),
        ("B", "A", "fill", "wrong"),
        ("B", "A", "abstain", "wrong"),
        (None, "A", "fill", "missed"),
        (None, "A", "either", "acceptable_blank"),
        (None, "A", "abstain", "right_blank"),
        ("Pampanga", None, "fill", "wrong"),  # Metro Manila has no province
        (None, None, "fill", "right_empty"),  # a blank is the right answer
        (None, None, "abstain", "right_empty"),
    ],
)
def test_outcome_table(predicted: object, truth: object, expectation: str, expected: str) -> None:
    assert outcome(predicted, truth, expectation) == expected


def test_summary_counts_abstention_separately_from_errors() -> None:
    cases = pd.DataFrame(
        {
            "case_id": ["a", "b", "c"],
            "truth_city_code": ["1", "2", "3"],
            "truth_barangay_code": ["x", "y", "z"],
            "truth_province": ["P", "P", "P"],
            "expect_town": ["fill", "abstain", "fill"],
            "expect_barangay": ["fill"] * 3,
            "expect_province": ["fill"] * 3,
            "style": ["formal"] * 3,
            "risky_town": [False] * 3,
            "risky_barangay": [False] * 3,
        }
    )
    predictions = pd.DataFrame({"case_id": ["a", "b", "c"], "pred_city_code": ["1", None, "9"]})
    table = outcomes(cases, predictions)
    row = summarize(table).iloc[0]
    assert row["filled"] == 2
    assert row["wrong"] == 1
    assert row["precision"].startswith("50.0%")


def test_guess_rate_counts_every_fill_on_an_ambiguous_case() -> None:
    cases = pd.DataFrame(
        {
            "case_id": list("abcd"),
            "truth_city_code": ["1", "2", "3", "4"],
            "truth_barangay_code": list("wxyz"),
            "truth_province": ["P"] * 4,
            "expect_town": ["abstain"] * 4,
            "expect_barangay": ["fill"] * 4,
            "expect_province": ["fill"] * 4,
            "style": ["formal"] * 4,
            "risky_town": [True] * 4,
            "risky_barangay": [False] * 4,
        }
    )
    # one lucky guess, one wrong guess, two correct blanks
    predictions = pd.DataFrame({"case_id": list("abcd"), "pred_city_code": ["1", "9", None, None]})
    row = summarize(outcomes(cases, predictions)).iloc[0]
    assert row["guess_rate"].startswith("50.0%")


def test_recall_counts_a_correct_blank_when_the_truth_has_no_value() -> None:
    cases = pd.DataFrame(
        {
            "case_id": ["ncr"],
            "truth_city_code": ["1"],
            "truth_barangay_code": ["x"],
            "truth_province": [None],
            "expect_town": ["fill"],
            "expect_barangay": ["fill"],
            "expect_province": ["fill"],
            "style": ["formal"],
            "risky_town": [False],
            "risky_barangay": [False],
        }
    )
    predictions = pd.DataFrame({"case_id": ["ncr"], "pred_province": [None]})
    row = summarize(outcomes(cases, predictions)).iloc[0]
    assert row["recall"].startswith("100.0%")
    assert row["filled"] == 0
