import matplotlib

matplotlib.use("Agg")

import pandas as pd
import pytest

from ph_address.eval.plots import outcome_mix, outcome_shares, rate_bars, rate_table


@pytest.fixture
def table() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "field": ["town"] * 4 + ["barangay"] * 2,
            "outcome": ["right", "wrong", "missed", "right_blank", "right", "lucky_guess"],
        }
    )


def test_outcome_shares_rows_sum_to_one(table: pd.DataFrame) -> None:
    shares = outcome_shares(table, by=["field"])
    assert shares.sum(axis=1).round(9).eq(1).all()
    assert shares.loc["barangay", "Wrong or guessed"] == pytest.approx(0.5)


def test_rate_table_uses_the_restricted_denominator(table: pd.DataFrame) -> None:
    rates = rate_table(table, "field", hits=["wrong"], among=["right", "wrong", "lucky_guess"])
    town = rates.set_index("field").loc["town"]
    assert (town["count"], town["n"]) == (1, 2)
    assert town["low"] <= town["rate"] <= town["high"]


def test_charts_render(table: pd.DataFrame) -> None:
    assert outcome_mix(outcome_shares(table, by=["field"]), "mix") is not None
    rates = rate_table(table, "field", hits=["right"])
    assert rate_bars(rates, "field", "rates", "share") is not None
