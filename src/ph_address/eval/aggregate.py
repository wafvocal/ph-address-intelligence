"""Shape outcome tables into the tidy frames that charts and tables consume."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd

from ph_address.eval.intervals import wilson

# Outcome groups in reading order: what the resolver got right first, its errors last.
OUTCOME_GROUPS = {
    "Correct fill": ["right"],
    "Correct blank": ["right_blank", "acceptable_blank", "right_empty"],
    "Missed": ["missed"],
    "Wrong or guessed": ["wrong", "lucky_guess"],
}
FILLED = ("right", "wrong", "lucky_guess")
UNSCORABLE = "conflict"  # the text reads as another place: left out of every rate


def scorable(table: pd.DataFrame) -> pd.DataFrame:
    return table[table["outcome"] != UNSCORABLE]


def outcome_shares(table: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Long frame: one row per `by` combination and outcome group, with its share (sums to 1)."""
    group_of = {outcome: group for group, items in OUTCOME_GROUPS.items() for outcome in items}
    table = scorable(table)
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
    for key, group in scorable(table).groupby(by, sort=False):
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
    """Long frame of the headline metrics per `by` group, each with Wilson 95% bounds."""
    rows = []
    for keys, group in scorable(table).groupby(list(by), sort=True):
        key_values = keys if isinstance(keys, tuple) else (keys,)
        filled = group["outcome"].isin(FILLED)
        on_fill = group[group["expectation"] == "fill"]
        on_abstain = group[group["expectation"] == "abstain"]
        for metric, count, total in (
            ("Precision", int((group["outcome"] == "right").sum()), int(filled.sum())),
            ("False-fill rate", int((group["outcome"] == "wrong").sum()), int(filled.sum())),
            ("Recall", int(on_fill["outcome"].isin(["right", "right_empty"]).sum()), len(on_fill)),
            (
                "Guess rate",
                int(on_abstain["outcome"].isin(["wrong", "lucky_guess"]).sum()),
                len(on_abstain),
            ),
        ):
            interval = wilson(count, total)
            rows.append(
                {
                    **dict(zip(by, key_values, strict=True)),
                    "metric": metric,
                    "count": count,
                    "n": total,
                    "rate": interval.estimate,
                    "low": interval.low,
                    "high": interval.high,
                }
            )
    return pd.DataFrame(rows)
