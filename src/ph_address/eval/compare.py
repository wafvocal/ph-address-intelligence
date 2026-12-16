"""Paired comparison of two resolvers on the same cases.

Two resolvers scored on the same cases aren't independent samples, so comparing their
intervals understates the evidence. McNemar's test uses only the cases where they disagree:
`b` cases where A erred and B didn't, `c` where B erred and A didn't. Several comparisons at
once inflate false alarms, so p-values are adjusted with Holm's step-down method.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import pandas as pd

BAD_FILL = ("wrong", "lucky_guess")
RECALLED = ("right", "right_empty")
EXACT_LIMIT = 2_000  # discordant pairs up to this use the exact binomial test


def mcnemar(b: int, c: int) -> float:
    """Two-sided McNemar p-value: exact binomial for small counts, else the continuity-corrected
    normal approximation."""
    n = b + c
    if n == 0:
        return 1.0
    if n <= EXACT_LIMIT:
        tail = sum(math.comb(n, i) for i in range(min(b, c) + 1))
        return min(1.0, (2 * tail) / (1 << n))  # integer division: no float overflow
    z = max(0, abs(b - c) - 1) / math.sqrt(n)  # equal counts give p = 1, never above
    return math.erfc(z / math.sqrt(2))


def holm(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni adjusted p-values, in the input order."""
    m = len(p_values)
    order = sorted(range(m), key=lambda index: p_values[index])
    adjusted = [0.0] * m
    running = 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def _paired(a: pd.Series, b: pd.Series) -> tuple[int, int]:
    return int((a & ~b).sum()), int((~a & b).sum())


def paired_comparison(table_a: pd.DataFrame, table_b: pd.DataFrame) -> pd.DataFrame:
    """Compare two outcome tables (from `metrics.outcomes`) case by case, per field.

    Two events per field: a bad fill (wrong or guessed) on any case, and a miss on a case the
    text settles. `a_only` counts cases where only A has the event; a positive `difference`
    means B has the event less often. P-values are Holm-adjusted across all rows.
    """
    merged = table_a.merge(
        table_b, on=["case_id", "field"], suffixes=("_a", "_b"), validate="one_to_one"
    )
    rows = []
    for field, group in merged.groupby("field", sort=True):
        settled = group[group["expectation_a"] == "fill"]
        for event, frame, outcomes_with_event in (
            ("bad fill (wrong or guessed)", group, set(BAD_FILL)),
            ("miss on a settled case", settled, None),
        ):
            if outcomes_with_event is None:  # a miss: anything but a correct answer
                event_a = ~frame["outcome_a"].isin(RECALLED)
                event_b = ~frame["outcome_b"].isin(RECALLED)
            else:
                event_a = frame["outcome_a"].isin(outcomes_with_event)
                event_b = frame["outcome_b"].isin(outcomes_with_event)
            a_only, b_only = _paired(event_a, event_b)
            rows.append(
                {
                    "field": field,
                    "event": event,
                    "cases": len(frame),
                    "rate_a": float(event_a.mean()) if len(frame) else math.nan,
                    "rate_b": float(event_b.mean()) if len(frame) else math.nan,
                    "a_only": a_only,
                    "b_only": b_only,
                    "difference": (a_only - b_only) / len(frame) if len(frame) else math.nan,
                    "p_value": mcnemar(a_only, b_only),
                }
            )
    result = pd.DataFrame(rows)
    result["p_holm"] = holm(result["p_value"].tolist()) if len(result) else []
    return result
