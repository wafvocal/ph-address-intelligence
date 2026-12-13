"""One function per chart type in the catalogue (docs/VISUAL_STYLE.md).

Every function takes a tidy DataFrame plus the three pieces of text each chart must carry: a
title that states the takeaway, a subtitle that says what was measured, and a source line.
Static charts are plotnine objects (save with `save`); `interactive_ranking` returns Altair.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from ph_address.viz.theme import (
    ACCENT,
    CONTEXT,
    DPI,
    INK,
    INK_MUTED,
    OUTCOME_COLOURS,
    SERIES,
    enable_altair_theme,
    font_family,
    percent,
    theme_ph,
)

LABEL_MIN_SHARE = 0.06  # stacked segments narrower than this get no inside label


def _labs(title: str, subtitle: str, source: str) -> Any:
    from plotnine import labs

    return labs(title=title, subtitle=subtitle, caption=source, x="", y="")


def ranking_bars(
    data: pd.DataFrame,
    label: str,
    *,
    title: str,
    subtitle: str,
    source: str,
    highlight: str | None = None,
    limit: float | None = None,
) -> Any:
    """Horizontal bars of `rate` with Wilson whiskers (`low`, `high`), largest at the top.

    The `highlight` category gets the accent colour; the rest are grey context.
    """
    from plotnine import (
        aes,
        coord_flip,
        geom_col,
        geom_errorbar,
        geom_text,
        ggplot,
        scale_fill_manual,
        scale_x_discrete,
        scale_y_continuous,
    )

    frame = data.assign(
        emphasis=data[label].eq(highlight) if highlight else False,
        text=data["rate"].map(lambda rate: f"{rate:.1%}"),
    )
    order = list(frame.sort_values("rate")[label])
    top = limit or min(1.0, float(frame["high"].max()) * 1.18 + 0.02)
    return (
        ggplot(frame, aes(x=label, y="rate", fill="emphasis"))
        + geom_col(width=0.62)
        + geom_errorbar(aes(ymin="low", ymax="high"), width=0.2, color=INK_MUTED, size=0.45)
        + geom_text(
            aes(y="high", label="text"),
            nudge_y=top * 0.012,
            ha="left",
            size=9,
            color=INK,
            family=font_family(),
        )
        + scale_fill_manual(values={True: ACCENT, False: CONTEXT}, guide=None)
        + scale_y_continuous(labels=percent, limits=(0, top), expand=(0, 0))
        + scale_x_discrete(limits=order)
        + coord_flip()
        + _labs(title, subtitle, source)
        + theme_ph(height=1.4 + 0.5 * len(frame))
    )


def dumbbell(
    data: pd.DataFrame,
    category: str,
    series: str,
    *,
    title: str,
    subtitle: str,
    source: str,
    series_order: tuple[str, str] | None = None,
) -> Any:
    """Two series per category on one percentage axis, joined by a bar.

    Labels sit outside the pair (lower value on the left, higher on the right), so close
    values never overlap.
    """
    from plotnine import (
        aes,
        geom_point,
        geom_segment,
        geom_text,
        ggplot,
        scale_color_manual,
        scale_x_continuous,
        scale_y_discrete,
    )

    names = series_order or tuple(data[series].drop_duplicates())[:2]
    frame = data[data[series].isin(names)].copy()
    frame[series] = pd.Categorical(frame[series], categories=list(names))
    span = frame.groupby(category)["rate"].agg(["min", "max"]).reset_index()
    frame = frame.merge(span, on=category)
    frame["is_low"] = frame["rate"].eq(frame["min"]) & ~frame.duplicated([category, "rate"])
    frame["text"] = frame["rate"].map(lambda rate: f"{rate:.0%}")
    left, right = frame[frame["is_low"]], frame[~frame["is_low"]]
    family = font_family()
    return (
        ggplot()
        + geom_segment(
            data=span,
            mapping=aes(x="min", xend="max", y=category, yend=category),
            color="#dddddd",
            size=2.6,
        )
        + geom_point(data=frame, mapping=aes(x="rate", y=category, color=series), size=4.2)
        + geom_text(
            data=left,
            mapping=aes(x="rate", y=category, label="text", color=series),
            nudge_x=-0.022,
            ha="right",
            size=8.5,
            family=family,
            show_legend=False,
        )
        + geom_text(
            data=right,
            mapping=aes(x="rate", y=category, label="text", color=series),
            nudge_x=0.022,
            ha="left",
            size=8.5,
            family=family,
            show_legend=False,
        )
        + scale_color_manual(values=dict(zip(names, SERIES, strict=True)))
        + scale_x_continuous(labels=percent, limits=(0, 1), expand=(0.02, 0))
        + scale_y_discrete(limits=list(frame.sort_values("max")[category].drop_duplicates()))
        + _labs(title, subtitle, source)
        + theme_ph(height=1.8 + 0.45 * frame[category].nunique())
    )


def outcome_mix(shares: pd.DataFrame, row: str, *, title: str, subtitle: str, source: str) -> Any:
    """100% stacked bars of outcome groups (from `aggregate.outcome_shares`), one per `row`."""
    from plotnine import (
        aes,
        coord_flip,
        geom_col,
        geom_text,
        ggplot,
        position_stack,
        scale_color_manual,
        scale_fill_manual,
        scale_x_discrete,
        scale_y_continuous,
    )

    frame = shares.copy()
    frame["text"] = frame["share"].map(
        lambda share: f"{share:.0%}" if share >= LABEL_MIN_SHARE else ""
    )
    frame["ink"] = (
        frame["group"].astype(str).map(lambda group: "#0b0b0b" if group == "Missed" else "#ffffff")
    )
    rows = list(dict.fromkeys(frame[row]))[::-1]
    reverse = position_stack(reverse=True)
    centred = position_stack(vjust=0.5, reverse=True)
    return (
        ggplot(frame, aes(x=row, y="share", fill="group"))
        + geom_col(width=0.62, position=reverse, color="#ffffff", size=0.6)
        + geom_text(
            aes(label="text", color="ink", group="group"),
            position=centred,
            va="center",
            ha="center",
            size=8.5,
            family=font_family(),
        )
        + scale_fill_manual(values=OUTCOME_COLOURS)
        + scale_color_manual(values={"#0b0b0b": "#0b0b0b", "#ffffff": "#ffffff"}, guide=None)
        + scale_y_continuous(labels=percent, expand=(0, 0))
        + scale_x_discrete(limits=rows)
        + coord_flip()
        + _labs(title, subtitle, source)
        + theme_ph(height=1.8 + 0.45 * len(rows))
    )


def small_multiples(
    data: pd.DataFrame,
    x: str,
    facet: str,
    series: str,
    *,
    title: str,
    subtitle: str,
    source: str,
    x_label: str = "",
) -> Any:
    """Lines with interval ribbons, one panel per `facet`, on a shared zero-based y-axis.

    The shared zero-based axis keeps small changes looking small.
    """
    from plotnine import (
        aes,
        element_line,
        facet_wrap,
        geom_line,
        geom_point,
        geom_ribbon,
        ggplot,
        labs,
        scale_color_manual,
        scale_fill_manual,
        scale_x_continuous,
        scale_y_continuous,
        theme,
    )

    names = list(dict.fromkeys(data[series]))[:2]
    palette = dict(zip(names, SERIES, strict=False))
    frame = data.assign(**{series: pd.Categorical(data[series], categories=names)})
    top = min(1.0, float(frame["high"].max()) * 1.1)
    steps = sorted(frame[x].unique())
    return (
        ggplot(frame, aes(x=x, y="rate", color=series, fill=series, group=series))
        + geom_ribbon(aes(ymin="low", ymax="high"), alpha=0.15, color="none")
        + geom_line(size=1)
        + geom_point(size=2.4)
        + facet_wrap(facet, nrow=1)
        + scale_color_manual(values=palette)
        + scale_fill_manual(values=palette)
        + scale_y_continuous(labels=percent, limits=(0, top))
        + scale_x_continuous(breaks=steps, labels=[f"{step:g}×" for step in steps])  # noqa: RUF001
        + _labs(title, subtitle, source)
        + theme_ph(height=3.6)
        + theme(panel_grid_major_y=element_line(color="#e7e7e7", size=0.5))
        + labs(x=x_label)
    )


def interactive_ranking(
    data: pd.DataFrame, label: str, *, title: str, subtitle: str, highlight: str | None = None
) -> Any:
    """Altair version of `ranking_bars` with tooltips, for HTML reports."""
    import altair as alt

    enable_altair_theme()
    order = list(data.sort_values("rate", ascending=False)[label])
    base = alt.Chart(data).encode(y=alt.Y(f"{label}:N", sort=order, title=None))
    colour = (
        alt.condition(alt.datum[label] == highlight, alt.value(ACCENT), alt.value(CONTEXT))
        if highlight
        else alt.value(CONTEXT)
    )
    bars = base.mark_bar(height=22).encode(
        x=alt.X("rate:Q", title=None, axis=alt.Axis(format="%")),
        color=colour,
        tooltip=[
            alt.Tooltip(f"{label}:N", title="Group"),
            alt.Tooltip("rate:Q", format=".1%", title="Rate"),
            alt.Tooltip("low:Q", format=".1%", title="95% low"),
            alt.Tooltip("high:Q", format=".1%", title="95% high"),
            alt.Tooltip("n:Q", format=",", title="Cases"),
        ],
    )
    whiskers = base.mark_errorbar(color=INK_MUTED, ticks=True).encode(x="low:Q", x2="high:Q")
    return (bars + whiskers).properties(
        width=480, height=40 * len(data), title=alt.Title(title, subtitle=[subtitle])
    )


def save(chart: Any, path: str | Path) -> Path:
    """Write a plotnine chart (PNG/SVG) or an Altair chart (PNG via vl-convert, or HTML)."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(chart, "to_dict"):  # Altair
        chart.save(str(target), scale_factor=2) if target.suffix == ".png" else chart.save(
            str(target)
        )
    else:
        chart.save(target, dpi=DPI, verbose=False)
    return target
