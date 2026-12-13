import pandas as pd
import pytest

from ph_address.eval.aggregate import metric_table, outcome_shares, rate_table


@pytest.fixture
def table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "field": ["town"] * 4 + ["barangay"] * 2,
            "outcome": ["right", "wrong", "missed", "right_blank", "right", "lucky_guess"],
            "expectation": ["fill", "fill", "fill", "abstain", "fill", "abstain"],
        }
    )


def test_outcome_shares_sum_to_one_per_group(table: pd.DataFrame) -> None:
    shares = outcome_shares(table, by=["field"])
    assert shares.groupby("field")["share"].sum().round(9).eq(1).all()
    barangay = shares[shares["field"] == "barangay"].set_index("group")["share"]
    assert barangay["Wrong or guessed"] == pytest.approx(0.5)


def test_rate_table_uses_the_restricted_denominator(table: pd.DataFrame) -> None:
    rates = rate_table(table, "field", hits=["wrong"], among=["right", "wrong", "lucky_guess"])
    town = rates.set_index("field").loc["town"]
    assert (town["count"], town["n"]) == (1, 2)
    assert town["low"] <= town["rate"] <= town["high"]


def test_metric_table_reports_all_headline_metrics(table: pd.DataFrame) -> None:
    metrics = metric_table(table, by=["field"])
    town = metrics[metrics["field"] == "town"].set_index("metric")
    assert set(town.index) == {"Precision", "False-fill rate", "Recall", "Guess rate"}
    assert town.loc["Recall", "rate"] == pytest.approx(1 / 3)
    assert town.loc["Guess rate", "n"] == 1
