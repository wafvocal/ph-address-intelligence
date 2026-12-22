"""The predictions contract: what a resolver must hand to the evaluation.

A predictions table has one row per case with these columns, all text or blank:

| column | value |
|---|---|
| `case_id` | an id from the cases file, each exactly once |
| `pred_city_code` | a 10-digit PSGC town code (Manila's districts at city level), or blank |
| `pred_barangay_code` | a 10-digit PSGC barangay code, or blank |
| `pred_province` | a province name spelled as in PSGC, or blank (Metro Manila has none) |

Any other departure from these columns is an error, raised before scoring: a scorer that
silently treats a missing column, a missing case or a number-typed code as a blank would publish
wrong numbers. Extra columns are allowed and not scored, such as R1's `evidence` and
`review_city_code` (a town withheld for review, never a fill).
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass

import pandas as pd

PREDICTION_COLUMNS = ("pred_city_code", "pred_barangay_code", "pred_province")
_CODE = re.compile(r"[0-9]{10}")  # ASCII digits only: "\d" also matches other scripts' digits


@dataclass(frozen=True, slots=True)
class PsgcReference:
    """What a valid prediction may contain: province names, town codes (each mapped to the
    city-level code the truth uses, so a Manila district counts as the City of Manila) and
    barangay codes."""

    provinces: frozenset[str]
    city_of: Mapping[str, str]
    barangays: frozenset[str]

    @classmethod
    def from_gazetteer(cls, gaz: object) -> PsgcReference:
        towns = gaz.towns  # type: ignore[attr-defined]
        manila = next((t.code for t in towns.values() if t.name == "City of Manila"), None)
        city_of = {
            code: (manila if town.is_manila_district and manila else code)
            for code, town in towns.items()
        }
        return cls(
            provinces=frozenset(gaz.towns_by_province),  # type: ignore[attr-defined]
            city_of=city_of,
            barangays=frozenset(gaz.barangays),  # type: ignore[attr-defined]
        )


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


def _ids(column: pd.Series, what: str) -> pd.Series:
    """case_ids as text; a blank id is an error, not a value."""
    blank = column.isna() | (column.astype(object).map(lambda v: str(v).strip()) == "")
    if blank.any():
        raise PredictionError(f"{int(blank.sum())} rows of the {what} have no case_id")
    return column.astype(object).map(str)


def validate_predictions(
    cases: pd.DataFrame,
    predictions: pd.DataFrame,
    provinces: Collection[str] | None = None,
    allow_partial: bool = False,
    reference: PsgcReference | None = None,
) -> pd.DataFrame:
    """Check predictions against the contract and return them with blanks normalized. With a
    `reference`, codes must exist in PSGC and town codes are mapped to city level."""
    missing_columns = [
        col for col in ("case_id", *PREDICTION_COLUMNS) if col not in predictions.columns
    ]
    if missing_columns:
        raise PredictionError(f"predictions lack the columns {', '.join(missing_columns)}")
    case_ids = _ids(cases["case_id"], "cases file")
    if case_ids.duplicated().any():
        repeated = case_ids[case_ids.duplicated()].unique()
        raise PredictionError(f"the cases file repeats case_ids, e.g. {_examples(repeated)}")
    ids = _ids(predictions["case_id"], "predictions")
    duplicated = ids[ids.duplicated()].unique()
    if len(duplicated):
        raise PredictionError(
            f"{len(duplicated)} case_ids appear more than once, e.g. {_examples(duplicated)}"
        )
    expected = set(case_ids)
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
            f"{_examples(absent)}; to score them as blank, allow partial predictions "
            "(`--allow-partial` in `ph-address evaluate`)"
        )
    checked = pd.DataFrame({"case_id": pd.Series(ids.to_numpy(), dtype=object)})
    for column in PREDICTION_COLUMNS:
        # an object Series keeps None; a NumPy array would be re-inferred as text with NaN
        checked[column] = _normalized(predictions[column], column).reset_index(drop=True)
    for column in ("pred_city_code", "pred_barangay_code"):
        bad = [code for code in checked[column].dropna() if not _CODE.fullmatch(code)]
        if bad:
            raise PredictionError(f"{column} must be 10-digit PSGC codes, found {_examples(bad)}")
    if reference is not None:
        provinces = reference.provinces
        unknown_towns = sorted(
            {c for c in checked["pred_city_code"].dropna() if c not in reference.city_of}
        )
        if unknown_towns:
            raise PredictionError(
                "pred_city_code holds codes that aren't PSGC towns, e.g. "
                f"{_examples(unknown_towns)}"
            )
        checked["pred_city_code"] = (
            checked["pred_city_code"]
            .map(lambda code: None if code is None else reference.city_of[code])
            .astype(object)
        )
        unknown_bgys = sorted(
            {c for c in checked["pred_barangay_code"].dropna() if c not in reference.barangays}
        )
        if unknown_bgys:
            raise PredictionError(
                "pred_barangay_code holds codes that aren't PSGC barangays, e.g. "
                f"{_examples(unknown_bgys)}"
            )
    if provinces is not None:
        known = set(provinces)
        bad = sorted({name for name in checked["pred_province"].dropna() if name not in known})
        if bad:
            raise PredictionError(
                f"pred_province must be spelled as in PSGC, found {_examples(bad)}"
            )
    return checked
