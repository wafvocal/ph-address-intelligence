"""Field metrics that keep *abstaining* separate from *being wrong*.

For each case and field the prediction is compared with the truth and the expectation
(fill / either / abstain, see `ph_address.synth.expectations`):

| predicted | truth matches | expectation        | outcome          |
|-----------|---------------|--------------------|------------------|
| a value   | yes           | fill / either      | right            |
| a value   | yes           | abstain            | lucky_guess      |
| a value   | no            | any                | wrong            |
| blank     | -             | fill               | missed           |
| blank     | -             | either             | acceptable_blank |
| blank     | -             | abstain            | right_blank      |

Headline metrics: precision = right / filled; false-fill rate = wrong / filled;
guess rate = lucky_guess / filled; recall = right / expected fills; abstention = blank / all.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from ph_address.eval.intervals import wilson

FIELDS = {  # field -> (truth column, prediction column, expectation column)
    "town": ("truth_city_code", "pred_city_code", "expect_town"),
    "barangay": ("truth_barangay_code", "pred_barangay_code", "expect_barangay"),
    "province": ("truth_province", "pred_province", "expect_province"),
}


def _blank(value: object) -> bool:
    return value is None or (isinstance(value, float) and pd.isna(value)) or value == ""


def outcome(predicted: object, truth: object, expectation: str) -> str:
    if _blank(predicted):
        return {"fill": "missed", "either": "acceptable_blank"}.get(expectation, "right_blank")
    if _blank(truth) or predicted != truth:
        return "wrong"
    return "lucky_guess" if expectation == "abstain" else "right"


def outcomes(cases: pd.DataFrame, predictions: pd.DataFrame) -> pd.DataFrame:
    """Long table: one row per (case, field) with its outcome."""
    merged = cases.merge(predictions, on="case_id", how="left", validate="one_to_one")
    frames = []
    for field, (truth_col, pred_col, expect_col) in FIELDS.items():
        if pred_col not in merged:
            continue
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
    for keys, group in table.groupby(list(by), sort=True):
        counts = group["outcome"].value_counts()
        right, wrong, lucky = (
            int(counts.get(name, 0)) for name in ("right", "wrong", "lucky_guess")
        )
        filled = right + wrong + lucky
        expected = int((group["expectation"] == "fill").sum())
        right_on_fill = int(
            ((group["outcome"] == "right") & (group["expectation"] == "fill")).sum()
        )
        blanks = len(group) - filled
        key_values = keys if isinstance(keys, tuple) else (keys,)
        rows.append(
            {
                **dict(zip(by, key_values, strict=True)),
                "cases": len(group),
                "filled": filled,
                "precision": str(wilson(right, filled)),
                "false_fill_rate": str(wilson(wrong, filled)),
                "guess_rate": str(wilson(lucky, filled)),
                "recall": str(wilson(right_on_fill, expected)),
                "abstention": str(wilson(blanks, len(group))),
                "wrong": wrong,
                "missed": int(counts.get("missed", 0)),
            }
        )
    return pd.DataFrame(rows)
