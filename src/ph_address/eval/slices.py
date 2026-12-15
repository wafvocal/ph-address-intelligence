"""The standard slice table: one field's headline metrics broken down by case attributes.

Aggregates hide where a resolver fails. Every report shows the same slices so results can be
compared across versions: layout style, urban or rural site, whether a ZIP and a province were
written, how many towns the text allows, each kind of content noise, and region.
"""

from __future__ import annotations

import json

import pandas as pd

from ph_address.eval.aggregate import metric_table

SLICES = (
    "style",
    "profile",
    "zip_written",
    "province_written",
    "town_candidates",
    "noise",
    "region",
)


def _written(spans: str, slot: str) -> str:
    return "written" if any(item[2] == slot for item in json.loads(spans)) else "not written"


def _candidates(count: int) -> str:
    if count <= 1:
        return str(count)
    return "2-3" if count <= 3 else "4 or more"


def slice_attributes(cases: pd.DataFrame) -> pd.DataFrame:
    """One row per case with the slice dimensions as text columns."""
    return pd.DataFrame(
        {
            "case_id": cases["case_id"],
            "style": cases["style"],
            "profile": cases["profile"],
            "zip_written": cases["spans"].map(lambda spans: _written(spans, "zip")),
            "province_written": cases["spans"].map(lambda spans: _written(spans, "province")),
            "town_candidates": cases["town_candidates"].map(_candidates),
            "noise": cases["content_noise"].replace("", "none"),
            "region": cases["truth_region"],
        }
    )


def slice_table(
    cases: pd.DataFrame,
    table: pd.DataFrame,
    field: str = "town",
    dimensions: tuple[str, ...] = SLICES,
) -> pd.DataFrame:
    """Long table: dimension, value, metric, rate with Wilson bounds and n, for one field."""
    attributes = slice_attributes(cases)
    columns = ["case_id", "field", "outcome", "expectation"]
    field_table = table.loc[table["field"] == field, columns].merge(attributes, on="case_id")
    frames = []
    for dimension in dimensions:
        frame = field_table
        if dimension == "noise":  # a case can carry several noise operators
            frame = field_table.assign(noise=field_table["noise"].str.split("|")).explode("noise")
        metrics = metric_table(frame, by=[dimension]).rename(columns={dimension: "value"})
        frames.append(metrics.assign(dimension=dimension))
    columns = ["dimension", "value", "metric", "rate", "low", "high", "count", "n"]
    return pd.concat(frames, ignore_index=True)[columns]
