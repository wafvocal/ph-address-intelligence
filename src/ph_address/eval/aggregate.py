"""Shape outcome tables into the tidy frames that charts and tables consume."""

from __future__ import annotations

import math
from collections.abc import Sequence

import pandas as pd

from ph_address.eval.intervals import clustered_high, wilson

# Outcome groups in reading order: what the resolver got right first, its errors last.
OUTCOME_GROUPS = {
    "Correct fill": ["right"],
    "Correct blank": ["right_blank", "acceptable_blank", "right_empty"],
    "Missed": ["missed"],
    "Wrong or guessed": ["wrong", "lucky_guess"],
}
FILLED = ("right", "wrong", "lucky_guess")


def outcome_shares(table: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Long frame: one row per `by` combination and outcome group, with its share (sums to 1)."""
    group_of = {outcome: group for group, items in OUTCOME_GROUPS.items() for outcome in items}
    counts = (
        table.assign(group=table["outcome"].map(group_of))
        .groupby([*by, "group"])
        .size()
        .rename("count")
        .reset_index()
    )
    counts["share"] = counts["count"] / counts.groupby(list(by))["count"].transform("sum")
    counts["group"] = pd.Categorical(counts["group"], categories=list(OUTCOME_GROUPS))
    return counts.sort_values([*by, "group"], ignore_index=True)


def rate_table(
    table: pd.DataFrame, by: str, hits: Sequence[str], among: Sequence[str] | None = None
) -> pd.DataFrame:
    """Rate of `hits` outcomes per group with Wilson 95% bounds, highest rate first.

    `among` restricts the denominator, e.g. to filled outcomes for a false-fill rate.
    """
    rows = []
    for key, group in table.groupby(by, sort=False):
        pool = group if among is None else group[group["outcome"].isin(among)]
        count, total = int(pool["outcome"].isin(hits).sum()), len(pool)
        interval = wilson(count, total)
        rows.append(
            {
                by: key,
                "count": count,
                "n": total,
                "rate": interval.estimate,
                "low": interval.low,
                "high": interval.high,
            }
        )
    return pd.DataFrame(rows).sort_values("rate", ascending=False, ignore_index=True)


def metric_table(table: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Long frame of the headline metrics per `by` group, each with Wilson 95% bounds and, where
    the table says which town each case is in, an upper bound that resamples whole towns.

    "Precision on fill cases" leaves out `either` cases, where a blank would also have been
    accepted, so a resolver can't raise it by filling easy optional values; "Either coverage" is
    the share of `either` cases filled right."""
    rows = []
    # unique labels, so the subsets below align even if the caller's index repeats
    for keys, group in table.reset_index(drop=True).groupby(list(by), sort=True):
        key_values = keys if isinstance(keys, tuple) else (keys,)
        filled = group["outcome"].isin(FILLED)
        on_fill = group[group["expectation"] == "fill"]
        on_abstain = group[group["expectation"] == "abstain"]
        on_either = group[group["expectation"] == "either"]
        fill_filled = on_fill["outcome"].isin(FILLED)
        for metric, hit, base in (
            ("Precision", group["outcome"] == "right", filled),
            ("Precision on fill cases", on_fill["outcome"] == "right", fill_filled),
            ("False-fill rate", group["outcome"] == "wrong", filled),
            (
                "Recall",
                on_fill["outcome"].isin(["right", "right_empty"]),
                on_fill["outcome"].notna(),
            ),
            ("Either coverage", on_either["outcome"] == "right", on_either["outcome"].notna()),
            (
                "Guess rate",
                on_abstain["outcome"].isin(["wrong", "lucky_guess"]),
                on_abstain["outcome"].notna(),
            ),
        ):
            count, total = int(hit.sum()), int(base.sum())
            interval = wilson(count, total)
            high_clustered = math.nan
            if "cluster" in group and total:
                high_clustered = clustered_high(
                    hit[base].tolist(), group.loc[base[base].index, "cluster"].tolist()
                )
            rows.append(
                {
                    **dict(zip(by, key_values, strict=True)),
                    "metric": metric,
                    "count": count,
                    "n": total,
                    "rate": interval.estimate,
                    "low": interval.low,
                    "high": interval.high,
                    "high_clustered": high_clustered,
                }
            )
    return pd.DataFrame(rows)
