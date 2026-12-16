"""Field metrics that keep *abstaining* separate from *being wrong*.

For each case and field the prediction is compared with the truth and the expectation
(fill / either / abstain, see `ph_address.synth.expectations`):

| predicted | truth                  | expectation   | outcome          |
|-----------|------------------------|---------------|------------------|
| a value   | equal                  | fill / either | right            |
| a value   | equal                  | abstain       | lucky_guess      |
| a value   | different or no value  | any           | wrong            |
| blank     | no value (e.g. NCR province) | any     | right_empty      |
| blank     | a value                | fill          | missed           |
| blank     | a value                | either        | acceptable_blank |
| blank     | a value                | abstain       | right_blank      |
| anything  | any                    | conflict      | conflict         |

Metrics: precision = right / filled; false-fill rate = wrong / filled; recall = (right +
right_empty) on `fill` cases / `fill` cases; either coverage = (right + right_empty) on
`either` cases / `either` cases; guess rate = filled `abstain` cases / `abstain` cases (any fill
where the text settles nothing is a guess, right or wrong); abstention = blank / all.

`conflict` cases, where the text reads as one place that isn't the true one, are left out of
every rate: no answer can be scored as right or wrong there. Their number is reported.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable

import pandas as pd

from ph_address.eval.contracts import PsgcReference, validate_predictions
from ph_address.eval.intervals import wilson

FIELDS = {  # field -> (truth column, prediction column, expectation column)
    "town": ("truth_city_code", "pred_city_code", "expect_town"),
    "barangay": ("truth_barangay_code", "pred_barangay_code", "expect_barangay"),
    "province": ("truth_province", "pred_province", "expect_province"),
}


def _blank(value: object) -> bool:
    """None, any pandas missing value (NaN, pd.NA) or an empty string."""
    if value is None:
        return True
    if isinstance(value, str):
        return value == ""
    return bool(pd.isna(value))


def outcome(predicted: object, truth: object, expectation: str) -> str:
    if expectation == "conflict":
        return "conflict"
    if _blank(predicted):
        if _blank(truth):
            return "right_empty"
        return {"fill": "missed", "either": "acceptable_blank"}.get(expectation, "right_blank")
    if _blank(truth) or predicted != truth:
        return "wrong"
    return "lucky_guess" if expectation == "abstain" else "right"


def outcomes(
    cases: pd.DataFrame,
    predictions: pd.DataFrame,
    provinces: Collection[str] | None = None,
    allow_partial: bool = False,
    reference: PsgcReference | None = None,
) -> pd.DataFrame:
    """Long table: one row per (case, field) with its outcome.

    Predictions are checked against the contract in `ph_address.eval.contracts` first; pass
    `provinces` (PSGC names) to also check province spelling.
    """
    checked = validate_predictions(cases, predictions, provinces, allow_partial, reference)
    merged = cases.assign(case_id=cases["case_id"].astype(str)).merge(
        checked, on="case_id", how="left", validate="one_to_one"
    )
    frames = []
    for field, (truth_col, pred_col, expect_col) in FIELDS.items():
        frames.append(
            pd.DataFrame(
                {
                    "case_id": merged["case_id"],
                    "field": field,
                    "outcome": [
                        outcome(pred, truth, exp)
                        for pred, truth, exp in zip(
                            merged[pred_col], merged[truth_col], merged[expect_col], strict=True
                        )
                    ],
                    "expectation": merged[expect_col],
                    "style": merged["style"],
                    "risky": merged["risky_town"] | merged["risky_barangay"],
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def summarize(table: pd.DataFrame, by: Iterable[str] = ("field",)) -> pd.DataFrame:
    rows = []
    for keys, everything in table.groupby(list(by), sort=True):
        group = everything[everything["outcome"] != "conflict"]  # unscorable, counted apart
        counts = group["outcome"].value_counts()
        right, wrong, lucky = (
            int(counts.get(name, 0)) for name in ("right", "wrong", "lucky_guess")
        )
        filled = right + wrong + lucky
        on_fill = group[group["expectation"] == "fill"]
        on_either = group[group["expectation"] == "either"]
        on_abstain = group[group["expectation"] == "abstain"]
        recalled = int(on_fill["outcome"].isin(["right", "right_empty"]).sum())
        either_right = int(on_either["outcome"].isin(["right", "right_empty"]).sum())
        guessed = int(on_abstain["outcome"].isin(["wrong", "lucky_guess"]).sum())
        blanks = len(group) - filled
        key_values = keys if isinstance(keys, tuple) else (keys,)
        rows.append(
            {
                **dict(zip(by, key_values, strict=True)),
                "cases": len(group),
                "filled": filled,
                "precision": str(wilson(right, filled)),
                "false_fill_rate": str(wilson(wrong, filled)),
                "recall": str(wilson(recalled, len(on_fill))),
                "either_coverage": str(wilson(either_right, len(on_either))),
                "guess_rate": str(wilson(guessed, len(on_abstain))),
                "abstention": str(wilson(blanks, len(group))),
                "wrong": wrong,
                "missed": int(counts.get("missed", 0)),
                "conflict": len(everything) - len(group),
            }
        )
    return pd.DataFrame(rows)
