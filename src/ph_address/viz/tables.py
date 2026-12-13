"""Results tables with great_tables.

GitHub strips a table's CSS when it shows a notebook, so tables meant for the README or a
GitHub-rendered report are also saved as PNG with `save_png`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ph_address.viz.theme import font_family

METRIC_ORDER = ["Precision", "False-fill rate", "Recall", "Guess rate"]
ALERT = "#b3261e"  # dark red text for cells that miss a target


def results_table(
    metrics: pd.DataFrame,
    *,
    title: str,
    subtitle: str,
    source: str,
    group: str = "suite",
    row: str = "field",
    alert: dict[str, float] | None = None,
) -> Any:
    """Metrics from `aggregate.metric_table`, one row per field and one column per metric.

    Each cell reads `rate [low, high]`.

    `alert` maps a metric to a ceiling: cells whose upper bound is above it are set in dark
    red bold, so the eye goes to targets that are missed.
    """
    from great_tables import GT, loc, md, style

    cells = metrics.assign(
        cell=lambda frame: [
            f"{rate:.1%} [{low:.1%}, {high:.1%}]"
            for rate, low, high in zip(frame["rate"], frame["low"], frame["high"], strict=True)
        ]
    )
    wide = cells.pivot_table(index=[group, row], columns="metric", values="cell", aggfunc="first")
    wide = wide[[name for name in METRIC_ORDER if name in wide.columns]].reset_index()
    table = (
        GT(wide, rowname_col=row, groupname_col=group)
        .tab_header(title=md(f"**{title}**"), subtitle=subtitle)
        .tab_source_note(source)
        .opt_table_font(font=[font_family(), "sans-serif"])
        .opt_stylize(style=1, color="gray")
        .opt_align_table_header(align="left")
    )
    highs = metrics.pivot_table(
        index=[group, row], columns="metric", values="high", aggfunc="first"
    ).reset_index()
    for metric, ceiling in (alert or {}).items():
        if metric not in wide.columns:
            continue
        missed = [index for index, high in enumerate(highs[metric]) if high > ceiling]
        if missed:
            table = table.tab_style(
                style=style.text(color=ALERT, weight="bold"),
                locations=loc.body(columns=metric, rows=missed),
            )
    return table


def save_png(table: Any, path: str | Path) -> Path:
    """Save a great_tables table as a PNG for places that strip CSS, such as GitHub."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    table.gtsave(str(target))
    return target
