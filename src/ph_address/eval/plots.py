"""Static charts for benchmark reports (matplotlib, installed with the `report` extra).

Colours come from a fixed categorical order that was checked for colour-vision deficiency.
Two of them sit below 3:1 contrast on white, so every chart is paired with a table of the same
numbers in the report, and wide segments carry direct labels.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import pandas as pd

from ph_address.eval.intervals import wilson

if TYPE_CHECKING:
    from matplotlib.axes import Axes
    from matplotlib.figure import Figure

INK, INK_SECONDARY, GRID, BASELINE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, AQUA, YELLOW, RED = "#257de0", "#00b894", "#f2a600", "#ec4647"

# Outcome groups in reading order: what the resolver got right first, its errors last.
OUTCOME_GROUPS = {
    "Correct fill": ["right"],
    "Correct blank": ["right_blank", "acceptable_blank", "right_empty"],
    "Missed": ["missed"],
    "Wrong or guessed": ["wrong", "lucky_guess"],
}
OUTCOME_COLOURS = {
    "Correct fill": BLUE,
    "Correct blank": AQUA,
    "Missed": YELLOW,
    "Wrong or guessed": RED,
}
LABEL_MIN_SHARE = 0.06  # segments narrower than this get no inside label


def apply_style() -> None:
    """Recessive axes and grid, system sans, white surface."""
    import matplotlib as mpl

    mpl.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "font.family": ["Segoe UI", "DejaVu Sans", "sans-serif"],
            "font.size": 10,
            "axes.edgecolor": BASELINE,
            "axes.labelcolor": INK_SECONDARY,
            "axes.titlecolor": INK,
            "axes.titlesize": 12,
            "axes.titleweight": "semibold",
            "axes.titlelocation": "left",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.color": INK_SECONDARY,
            "ytick.color": INK_SECONDARY,
            "axes.grid": False,
            "grid.color": GRID,
            "grid.linewidth": 0.8,
            "legend.frameon": False,
            "figure.dpi": 110,
            "savefig.dpi": 160,
        }
    )


def outcome_shares(table: pd.DataFrame, by: Sequence[str]) -> pd.DataFrame:
    """Share of each outcome group per `by` combination (rows sum to 1)."""
    group_of = {outcome: group for group, items in OUTCOME_GROUPS.items() for outcome in items}
    counts = (
        table.assign(group=table["outcome"].map(group_of))
        .groupby([*by, "group"])
        .size()
        .unstack("group", fill_value=0)
    )
    counts = counts.reindex(columns=list(OUTCOME_GROUPS), fill_value=0)
    return counts.div(counts.sum(axis=1), axis=0)


def outcome_mix(shares: pd.DataFrame, title: str, ax: Axes | None = None) -> Figure:
    """Horizontal 100% bars of outcome groups, one bar per row of `shares`."""
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(9, 0.55 * len(shares) + 1.6))
    labels = [
        " · ".join(map(str, idx)) if isinstance(idx, tuple) else str(idx) for idx in shares.index
    ]
    positions = range(len(shares))
    left = [0.0] * len(shares)
    for group in shares.columns:
        widths = shares[group].tolist()
        ax.barh(
            positions,
            widths,
            left=left,
            height=0.6,
            color=OUTCOME_COLOURS[group],
            edgecolor="white",
            linewidth=2,
            label=group,
        )
        for pos, (start, width) in enumerate(zip(left, widths, strict=True)):
            if width >= LABEL_MIN_SHARE:
                ink = "#0b0b0b" if group == "Missed" else "white"
                ax.text(
                    start + width / 2,
                    pos,
                    f"{width:.0%}",
                    ha="center",
                    va="center",
                    color=ink,
                    fontsize=9,
                )
        left = [start + width for start, width in zip(left, widths, strict=True)]
    ax.set_yticks(list(positions), labels)
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(lambda value, _pos: f"{value:.0%}")
    ax.set_title(title, pad=28)
    ax.legend(
        ncols=len(shares.columns),
        loc="lower left",
        bbox_to_anchor=(0, 1.0),
        fontsize=9,
        handlelength=1,
        columnspacing=1.2,
    )
    return ax.figure  # type: ignore[return-value]


def rate_table(
    table: pd.DataFrame, by: str, hits: Sequence[str], among: Sequence[str] | None = None
) -> pd.DataFrame:
    """Rate of `hits` outcomes per group with Wilson 95% bounds.

    `among` restricts the denominator (e.g. filled outcomes for a false-fill rate).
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


def rate_bars(
    rates: pd.DataFrame, label: str, title: str, xlabel: str, ax: Axes | None = None
) -> Figure:
    """One series of rates as horizontal bars with Wilson 95% whiskers and end labels."""
    import matplotlib.pyplot as plt

    if ax is None:
        _, ax = plt.subplots(figsize=(9, 0.5 * len(rates) + 1.4))
    positions = list(range(len(rates)))
    ax.barh(positions, rates["rate"], height=0.55, color=BLUE, edgecolor="white", linewidth=2)
    errors = [rates["rate"] - rates["low"], rates["high"] - rates["rate"]]
    ax.errorbar(
        rates["rate"],
        positions,
        xerr=errors,
        fmt="none",
        ecolor=INK_SECONDARY,
        elinewidth=1,
        capsize=3,
    )
    for pos, (rate, high, count) in enumerate(
        zip(rates["rate"], rates["high"], rates["n"], strict=True)
    ):
        ax.text(high + 0.01, pos, f"{rate:.1%}  (n={count:,})", va="center", fontsize=9, color=INK)
    ax.set_yticks(positions, [str(value) for value in rates[label]])
    ax.invert_yaxis()
    ax.set_xlim(0, min(1.0, float(rates["high"].max()) + 0.18))
    ax.xaxis.set_major_formatter(lambda value, _pos: f"{value:.0%}")
    ax.grid(axis="x")
    ax.set_axisbelow(True)
    ax.set_xlabel(xlabel)
    ax.set_title(title)
    return ax.figure  # type: ignore[return-value]
