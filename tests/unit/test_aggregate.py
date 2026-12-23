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
    assert set(town.index) == {
        "Precision",
        "Precision on fill cases",
        "False-fill rate",
        "Recall",
        "Either coverage",
        "Guess rate",
    }
    assert town.loc["Recall", "rate"] == pytest.approx(1 / 3)
    assert town.loc["Guess rate", "n"] == 1


def test_the_clustered_bound_is_never_narrower_than_wilson() -> None:
    from ph_address.eval.intervals import clustered_high, wilson

    spread = [i < 10 for i in range(1000)], [str(i % 50) for i in range(1000)]
    lumped = [i < 10 for i in range(1000)], ["a" if i < 20 else str(i % 49) for i in range(1000)]
    assert clustered_high(*spread) >= wilson(10, 1000).high
    assert clustered_high(*lumped) > clustered_high(*spread)
    assert clustered_high([False] * 300, ["a"] * 300) != clustered_high([False] * 300, ["a"] * 300)


def test_metric_table_accepts_repeated_index_labels() -> None:
    import pandas as pd

    table = pd.DataFrame(
        {
            "field": ["town"] * 4,
            "outcome": ["right", "wrong", "missed", "right_blank"],
            "expectation": ["fill", "fill", "fill", "abstain"],
            "cluster": ["a", "b", "c", "d"],
        }
    )
    doubled = pd.concat([table, table])  # labels 0-3 twice
    metrics = metric_table(doubled, by=["field"]).set_index("metric")
    assert metrics.loc["False-fill rate", "count"] == 2
