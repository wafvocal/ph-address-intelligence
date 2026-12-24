"""Charts that compare resolvers, for report 02 and later releases.

One question per chart, a title that answers it, the resolver under test in the accent color and
the baselines in gray, targets drawn on the chart, and 95% intervals on every estimate.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from ph_address.viz.theme import ACCENT, CONTEXT, GRID, INK, INK_MUTED, theme_ph

TARGET_COLOR = "#c0392b"
RESOLVER_COLORS = {"B0": "#9a9a9a", "B0\u2032": CONTEXT, "R1": ACCENT}  # B0 prime


def _pct(values: Any) -> list[str]:
    return [f"{v:.0%}" if v >= 0.1 or v == 0 else f"{v:.1%}" for v in values]


def error_rates(table: pd.DataFrame, *, title: str, subtitle: str, source: str) -> Any:
    """Town false-fill and guess rates: a panel per metric (columns) and suite (rows), a row
    per resolver, with 95% intervals and the 2% target. `table`: resolver, suite, metric, rate,
    low, high."""
    from plotnine import (
        aes,
        element_text,
        facet_grid,
        geom_point,
        geom_segment,
        geom_text,
        geom_vline,
        ggplot,
        labs,
        scale_color_manual,
        scale_x_continuous,
        theme,
    )

    data = table.copy()
    data["label"] = [f"{r:.1%}" for r in data["rate"]]
    data["metric"] = pd.Categorical(data["metric"], list(dict.fromkeys(data["metric"])))
    data["suite"] = pd.Categorical(
        data["suite"].str.capitalize(), ["Realistic", "Adversarial", "Shifted"]
    )
    data["resolver"] = pd.Categorical(data["resolver"], list(RESOLVER_COLORS)[::-1])
    top = float(data["high"].max())
    return (
        ggplot(data, aes(y="resolver", x="rate", color="resolver"))
        + geom_vline(xintercept=0.02, color=TARGET_COLOR, linetype="dashed", size=0.5)
        + geom_segment(aes(x="low", xend="high", yend="resolver"), size=2.2)
        + geom_point(size=2.8)
        + geom_text(
            aes(x="high", label="label"), ha="left", nudge_x=top * 0.012, size=7.5, color=INK
        )
        + facet_grid("suite ~ metric", scales="free_x")
        + scale_color_manual(values=RESOLVER_COLORS, guide=None)
        + scale_x_continuous(
            labels=_pct, limits=lambda lims: (0.0, lims[1]), expand=(0.02, 0, 0.2, 0)
        )
        + labs(title=title, subtitle=subtitle, caption=source, x="", y="")
        + theme_ph(5.6)
        + theme(
            strip_text_y=element_text(angle=0, ha="left", weight="bold", color=INK),
            axis_text_y=element_text(color=INK, size=8.5),
        )
    )


def tradeoff(table: pd.DataFrame, *, title: str, subtitle: str, source: str) -> Any:
    """Recall against false-fill rate for every resolver and suite, with the target zone
    (false fills below 2%, recall above 70%) shaded. `table`: resolver, suite, ff, recall."""
    from plotnine import (
        aes,
        annotate,
        element_line,
        geom_point,
        geom_text,
        ggplot,
        labs,
        scale_color_manual,
        scale_x_continuous,
        scale_y_continuous,
        theme,
    )

    data = table.copy()
    data["label"] = data["resolver"] + " · " + data["suite"]
    return (
        ggplot(data, aes(x="ff", y="recall", color="resolver"))
        + annotate("rect", xmin=0, xmax=0.02, ymin=0.70, ymax=1.0, fill="#e8f1fb", alpha=1)
        + annotate(
            "text",
            x=0.003,
            y=0.985,
            label="Target zone: false fills < 2%, recall > 70%",
            ha="left",
            va="top",
            size=8,
            color=ACCENT,
        )
        + geom_point(size=3.4)
        + geom_text(aes(label="label"), ha="left", nudge_x=0.004, size=7.5, color=INK)
        + scale_color_manual(values=RESOLVER_COLORS, guide=None)
        + scale_x_continuous(labels=_pct, limits=(0, 0.26), name="Town false-fill rate")
        + scale_y_continuous(labels=_pct, limits=(0.5, 1.0), name="Town recall")
        + labs(title=title, subtitle=subtitle, caption=source)
        + theme_ph(4.6)
        + theme(panel_grid_major_y=element_line(color=GRID, size=0.5))
    )


def dot_ranking(
    table: pd.DataFrame,
    category: str,
    *,
    title: str,
    subtitle: str,
    source: str,
    reference: float | None = None,
    reference_label: str = "",
    lower: float | None = None,
    upper: float = 1.0,
    labels_left: bool = False,
) -> Any:
    """Rates with 95% intervals for many categories, sorted, one dot each. Categories that
    differ are drawn in the accent color, the rest is context: the caller's `differs` column
    when given (a test either way), else a whole interval below the reference.
    `table`: category, rate, low, high, n."""
    from plotnine import (
        aes,
        geom_point,
        geom_segment,
        geom_text,
        geom_vline,
        ggplot,
        labs,
        scale_color_identity,
        scale_x_continuous,
    )

    data = table.sort_values("rate").copy()
    data[category] = pd.Categorical(data[category], data[category].tolist())
    if data[category].isna().any() or data[category].duplicated().any():
        raise ValueError(f"every {category} needs a unique, non-empty name")
    if "differs" in data:  # the caller's own test, e.g. against the rest of the population
        flags = data["differs"].astype(bool).tolist()
    elif reference is not None:
        flags = (data["high"] < reference).tolist()
    else:
        flags = [False] * len(data)
    data["color"] = [ACCENT if flag else CONTEXT for flag in flags]
    digits = ".2%" if upper < 0.1 else ".1%"
    data["label"] = [
        f"{r:{digits}}  (n={n:,})" for r, n in zip(data["rate"], data["n"], strict=True)
    ]
    start = lower if lower is not None else max(0.0, float(data["low"].min()) - 0.02)
    span = upper - start  # label offsets scale with the axis, not fixed in data units
    # a label that would start just short of the reference line starts past it instead, so the
    # dashed line never runs through the text
    data["label_x"] = data["low" if labels_left else "high"]
    if reference is not None:
        near = 0.2 * span
        if labels_left:
            cross = (data["low"] > reference) & (data["low"] - reference < near)
        else:
            cross = (data["high"] < reference) & (reference - data["high"] < near)
        data.loc[cross, "label_x"] = reference
    plot = ggplot(data, aes(y=category, x="rate"))
    if reference is not None:
        plot += geom_vline(xintercept=reference, color=INK_MUTED, linetype="dashed", size=0.5)
        source = f"Dashed line: {reference_label}.\n{source}"
    return (
        plot
        + geom_segment(aes(x="low", xend="high", yend=category, color="color"), size=2.0)
        + geom_point(aes(color="color"), size=2.8)
        + (
            geom_text(
                aes(x="label_x", label="label"),
                ha="right",
                nudge_x=-0.01 * span,
                size=7,
                color=INK,
            )
            if labels_left
            else geom_text(
                aes(x="label_x", label="label"), ha="left", nudge_x=0.01 * span, size=7, color=INK
            )
        )
        + scale_color_identity()
        + scale_x_continuous(labels=_pct, limits=(start, upper), expand=(0.01, 0, 0.12, 0))
        + labs(title=title, subtitle=subtitle, caption=source, x="", y="")
        + theme_ph(max(3.0, 0.27 * len(data) + 1.5))
    )
