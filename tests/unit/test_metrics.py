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
        (None, None, "fill", "missed"),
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
