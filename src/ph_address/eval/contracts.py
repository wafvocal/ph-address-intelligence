"""The predictions contract: what a resolver must hand to the evaluation.

A predictions table has one row per case with these columns, all text or blank:

| column | value |
|---|---|
| `case_id` | an id from the cases file, each exactly once |
| `pred_city_code` | a 10-digit PSGC town code (Manila's districts at city level), or blank |
| `pred_barangay_code` | a 10-digit PSGC barangay code, or blank |
| `pred_province` | a province name spelled as in PSGC, or blank (Metro Manila has none) |

Anything else is an error, raised before scoring: a scorer that silently treats a missing
column, a missing case or a number-typed code as a blank would publish wrong numbers.
"""

from __future__ import annotations

import re
from collections.abc import Collection

import pandas as pd

PREDICTION_COLUMNS = ("pred_city_code", "pred_barangay_code", "pred_province")
_CODE = re.compile(r"^\d{10}$")
_EXAMPLES = 3


class PredictionError(ValueError):
    """Predictions that break the contract."""


def _examples(values: Collection[object]) -> str:
    return ", ".join(repr(value) for value in list(values)[:_EXAMPLES])


def _normalized(column: pd.Series, name: str) -> pd.Series:
    """Text values stripped, every kind of blank as None; anything non-text is an error."""
    values: list[str | None] = []
    for value in column.astype(object):
        if value is None or (not isinstance(value, str) and pd.isna(value)):
            values.append(None)
        elif isinstance(value, str):
            values.append(value.strip() or None)
        else:
            raise PredictionError(
                f"{name} must hold text, found {type(value).__name__} {value!r}; PSGC codes are "
                "10-digit strings and lose their leading zero when stored as numbers"
            )
    return pd.Series(values, index=column.index, dtype=object)


def validate_predictions(
    cases: pd.DataFrame,
    predictions: pd.DataFrame,
    provinces: Collection[str] | None = None,
    allow_partial: bool = False,
) -> pd.DataFrame:
    """Check predictions against the contract and return them with blanks normalized."""
    missing_columns = [
        col for col in ("case_id", *PREDICTION_COLUMNS) if col not in predictions.columns
    ]
    if missing_columns:
        raise PredictionError(f"predictions lack the columns {', '.join(missing_columns)}")
    ids = predictions["case_id"].astype(str)
    duplicated = ids[ids.duplicated()].unique()
    if len(duplicated):
        raise PredictionError(
            f"{len(duplicated)} case_ids appear more than once, e.g. {_examples(duplicated)}"
        )
    expected = set(cases["case_id"].astype(str))
    unknown = sorted(set(ids) - expected)
    if unknown:
        raise PredictionError(
            f"{len(unknown)} case_ids aren't in the cases file, e.g. "
            f"{_examples(unknown)}; were the predictions made for other data?"
        )
    absent = sorted(expected - set(ids))
    if absent and not allow_partial:
        raise PredictionError(
            f"{len(absent)} of {len(expected)} cases have no prediction, e.g. "
            f"{_examples(absent)}; pass allow_partial to score them as blank"
        )
    checked = pd.DataFrame({"case_id": pd.Series(ids.to_numpy(), dtype=object)})
    for column in PREDICTION_COLUMNS:
        # an object Series keeps None; a NumPy array would be re-inferred as text with NaN
        checked[column] = _normalized(predictions[column], column).reset_index(drop=True)
    for column in ("pred_city_code", "pred_barangay_code"):
        bad = [code for code in checked[column].dropna() if not _CODE.match(code)]
        if bad:
            raise PredictionError(f"{column} must be 10-digit PSGC codes, found {_examples(bad)}")
    if provinces is not None:
        known = set(provinces)
        bad = sorted({name for name in checked["pred_province"].dropna() if name not in known})
        if bad:
            raise PredictionError(
                f"pred_province must be spelled as in PSGC, found {_examples(bad)}"
            )
    return checked
