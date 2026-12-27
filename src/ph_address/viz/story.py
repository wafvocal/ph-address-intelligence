"""The figures of the technical report (main.ipynb), one function per figure, in Plotly.

Every function takes plain numbers and returns a framed figure. The rules they follow are in
docs/VISUAL_STYLE.md and docs/reviews/2026-12-25-chart-critique.md: one message per figure,
plain names, one meaning per color (blue for the subject, red for wrong answers, gray for
context), rates under 1% as counts per 1,000, bars from zero, and a numbered caption in the
report rather than metadata in the picture.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from ph_address.eval.intervals import wilson
from ph_address.viz import plotly_theme as pt

COVERAGE_SOURCE = (
    "Source: synthetic hold-out set, realistic suite; each row: addresses with that damage."
)
SUITE_SYMBOLS = {"realistic": "circle", "adversarial": "square", "shifted": "diamond"}


def _go() -> Any:
    import plotly.graph_objects as go

    return go


def per_thousand(count: int, total: int) -> float:
    return 1000 * count / total if total else 0.0


def _fmt(value: float) -> str:
    """Counts per 1,000: one decimal below 10, whole numbers above."""
    return f"{value:.1f}" if value < 10 else f"{value:.0f}"


# Figure 1 ----------------------------------------------------------------------------------


def pipeline() -> Any:
    """The six steps from a raw file to PSGC codes; only Resolve fills a field."""
    go = _go()
    steps = [
        ("Read", "Any file; each<br>cell kept as text"),
        ("Separate", "Phones, links<br>and notes aside"),
        ("Clean", "Encoding, labels,<br>glued words"),
        ("Parse", "Parts read<br>from the end"),
        ("Resolve", "Fill only what one<br>place explains"),
        ("Check", "A typed town<br>against the text"),
    ]
    fig = go.Figure()
    w, gap = 1.0, 0.36
    for i, (head, body) in enumerate(steps):
        x = i * (w + gap)
        focus = head == "Resolve"
        fig.add_shape(
            type="rect",
            x0=x,
            x1=x + w,
            y0=0,
            y1=1,
            line={"color": pt.FOCUS if focus else pt.AXIS, "width": 2 if focus else 1},
            fillcolor="#eef3fa" if focus else "#f6f6f6",
            layer="below",
        )
        fig.add_annotation(
            x=x + w / 2,
            y=0.72,
            text=f"<b>{head}</b>",
            showarrow=False,
            font={"size": 15, "color": pt.FOCUS if focus else pt.INK},
        )
        fig.add_annotation(
            x=x + w / 2,
            y=0.34,
            text=body,
            showarrow=False,
            font={"size": pt.SMALL_SIZE, "color": pt.INK_MUTED},
        )
        if i:
            fig.add_annotation(
                x=x - 0.03,
                y=0.5,
                ax=x - gap + 0.03,
                ay=0.5,
                axref="x",
                ayref="y",
                showarrow=True,
                arrowhead=2,
                arrowwidth=1.4,
                arrowcolor=pt.CONTEXT_DARK,
                text="",
            )
    x = 4 * (w + gap) + w / 2
    for j, (text, color) in enumerate(
        [
            ("a PSGC code, when one place fits", pt.FOCUS),
            ("or a blank, with the reason", pt.INK_MUTED),
            ("or a town for a person to review", pt.INK_MUTED),
        ]
    ):
        fig.add_annotation(
            x=x,
            y=-0.28 - 0.24 * j,
            text=text,
            showarrow=False,
            font={"size": pt.SMALL_SIZE + 1, "color": color},
        )
    fig.add_shape(type="line", x0=x, x1=x, y0=-0.02, y1=-0.14, line={"color": pt.AXIS})
    fig.update_xaxes(visible=False, range=[-0.05, 6 * w + 5 * gap + 0.05])
    fig.update_yaxes(visible=False, range=[-0.95, 1.05])
    return pt.frame(
        fig,
        "Six steps turn an address into PSGC codes; step five decides each field",
        "Read left to right. Every step runs on the user's own computer.",
        "Source: the ph_address package, version 1.1.",
        height=360,
        margin={"l": 16, "r": 16, "t": 92, "b": 44},
    )


# Figure 2 ----------------------------------------------------------------------------------


def what_sources_write(
    sources: Sequence[str], fields: Sequence[str], shares: Sequence[Sequence[float | None]]
) -> Any:
    """A shaded table: the share of entries in each source that write each part."""
    go = _go()
    z = [[(v if v is not None else float("nan")) for v in row] for row in shares]
    text = [[("absent" if v is None else f"{v:.0%}") for v in row] for row in shares]
    fig = go.Figure(
        go.Heatmap(
            z=z,
            x=list(fields),
            y=list(sources),
            colorscale=[[i / 6, c] for i, c in enumerate(pt.SEQUENTIAL)],
            zmin=0,
            zmax=1,
            showscale=False,
            xgap=4,
            ygap=4,
            customdata=text,
            hovertemplate="%{y}: %{x}, %{customdata}<extra></extra>",
        )
    )
    for i, row in enumerate(z):
        for j, v in enumerate(row):
            missing = math.isnan(v)  # a field outside the source's schema
            fig.add_annotation(
                x=fields[j],
                y=sources[i],
                text=f"<i>{text[i][j]}</i>" if missing else text[i][j],
                showarrow=False,
                font={
                    "size": pt.SMALL_SIZE + 1 if missing else 16,
                    "color": pt.INK_MUTED if missing else ("#ffffff" if v > 0.55 else pt.INK),
                },
            )
    fig.update_xaxes(side="top", showgrid=False, tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    fig.update_yaxes(autorange="reversed", tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    return pt.frame(
        fig,
        "Every source records the town; the province and ZIP are often missing",
        "Share of entries with each field filled in, in the source's own columns",
        "Sources: PhilHealth lists (Sep and Nov 2026), OpenStreetMap and Overture (Dec 2026).",
        height=330,
        margin={"l": 140, "t": 120},
    )


# Figure 3 ----------------------------------------------------------------------------------


def wrong_per_thousand(
    resolvers: Sequence[str],
    suites: Sequence[str],
    wrong: dict[tuple[str, str], int],
    filled: dict[tuple[str, str], int],
) -> Any:
    """Wrong towns per 1,000 filled, three panels (one per test suite) on one shared axis."""
    from plotly.subplots import make_subplots

    go = _go()
    fig = make_subplots(
        rows=1,
        cols=len(suites),
        shared_yaxes=True,
        horizontal_spacing=0.04,
        subplot_titles=[s.capitalize() for s in suites],
    )
    top = max(per_thousand(wrong[r, s], filled[r, s]) for r in resolvers for s in suites)
    r1_top = max(per_thousand(wrong[pt.NAMES["R1"], s], filled[pt.NAMES["R1"], s]) for s in suites)
    for c, suite in enumerate(suites, start=1):
        values = [per_thousand(wrong[r, suite], filled[r, suite]) for r in resolvers]
        colors = [pt.FOCUS if r == pt.NAMES["R1"] else pt.CONTEXT for r in resolvers]
        fig.add_trace(
            go.Bar(
                x=values,
                y=list(resolvers),
                orientation="h",
                marker={"color": colors},
                text=[_fmt(v) for v in values],
                textposition="outside",
                cliponaxis=False,
                textfont={"size": pt.TEXT_SIZE, "color": pt.INK},
                customdata=[[wrong[r, suite], filled[r, suite]] for r in resolvers],
                hovertemplate="%{y}: %{customdata[0]:,} wrong of %{customdata[1]:,} filled"
                "<extra></extra>",
                width=0.62,
            ),
            row=1,
            col=c,
        )
    for c in range(1, len(suites) + 1):  # the release target, under 20 per 1,000, as a band
        fig.add_vrect(x0=0, x1=20, fillcolor="#eef3fa", line_width=0, layer="below", row=1, col=c)
    axes = [fig.layout.xaxis, fig.layout.xaxis2, fig.layout.xaxis3][: len(suites)]
    for ann, axis in zip(fig.layout.annotations, axes, strict=True):  # panel titles, left
        ann.update(x=axis.domain[0], xanchor="left", font={"size": pt.TEXT_SIZE + 1})
    fig.update_xaxes(range=[0, top * 1.25], tickvals=[0, 50, 100, 150, 200])
    fig.update_yaxes(autorange="reversed", tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    return pt.frame(
        fig,
        f"R1 fills under {math.ceil(r1_top)} wrong towns per 1,000; exact matching, up to"
        f" {round(top)}",
        "Wrong towns per 1,000 towns filled, on 50,000 synthetic test addresses per suite",
        "Source: synthetic hold-out set. Shaded: the release target, under 20 per 1,000 (2%).",
        height=330,
        margin={"l": 170, "t": 110},
    )


# Figure 4 ----------------------------------------------------------------------------------


def causes(kinds: Sequence[str], counts: Sequence[int], highlight: str, total: int) -> Any:
    """Exact matching's wrong towns, by the kind of name confusion behind each."""
    go = _go()
    order = sorted(zip(kinds, counts, strict=True), key=lambda kc: kc[1])
    fig = go.Figure(
        go.Bar(
            x=[c for _, c in order],
            y=[k for k, _ in order],
            orientation="h",
            marker={"color": [pt.ERROR if k == highlight else pt.CONTEXT for k, _ in order]},
            text=[
                f"{c:,}  ({c / total:.0%})" if c >= total / 100 else f"{c:,}  (<1%)"
                for _, c in order
            ],
            textposition="outside",
            cliponaxis=False,
            textfont={"size": pt.TEXT_SIZE, "color": pt.INK},
            hovertemplate="%{y}: %{x:,} wrong towns<extra></extra>",
            width=0.6,
        )
    )
    fig.update_xaxes(range=[0, max(counts) * 1.3], tickformat=",")
    fig.update_yaxes(tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    return pt.frame(
        fig,
        f"{max(counts) / total:.0%} of exact matching's wrong towns come from one confusion",
        f"The {total:,} wrong towns of exact matching, by the kind of name confusion behind each",
        "Source: synthetic hold-out set, realistic suite, 50,000 addresses.",
        height=340,
        margin={"l": 250, "t": 96},
    )


# Figure 5 ----------------------------------------------------------------------------------


def tradeoff(points: Sequence[dict[str, Any]]) -> Any:
    """Coverage against wrong towns per 1,000 (log scale), one marker per resolver and suite.

    `points`: resolver, suite, wrong, filled, hits, fill_cases.
    """
    go = _go()
    fig = go.Figure()
    fig.add_shape(
        type="rect",
        x0=0.3,
        x1=20,
        y0=0.70,
        y1=1.0,
        fillcolor="#eef3fa",
        line={"width": 0},
        layer="below",
    )
    fig.add_annotation(
        x=math.log10(0.33),
        y=0.71,
        xanchor="left",
        yanchor="bottom",
        text="Target: under 20 wrong per 1,000 and over 70% covered",
        showarrow=False,
        font={"size": pt.SMALL_SIZE, "color": pt.FOCUS},
    )
    resolvers = list(dict.fromkeys(p["resolver"] for p in points))
    for r in resolvers:
        pts = [p for p in points if p["resolver"] == r]
        focus = r == pt.NAMES["R1"]
        xs = [max(per_thousand(p["wrong"], p["filled"]), 0.3) for p in pts]
        ys = [p["hits"] / p["fill_cases"] for p in pts]
        color = pt.FOCUS if focus else pt.CONTEXT_DARK
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="markers",
                marker={
                    "size": 13,
                    "color": color,
                    "symbol": [SUITE_SYMBOLS.get(p["suite"], "circle") for p in pts],
                    "line": {"width": 1.5, "color": "#ffffff"},
                },
                customdata=[[p["suite"]] for p in pts],
                hovertemplate=r + ", %{customdata[0]}: %{x:.1f} wrong per 1,000, "
                "%{y:.1%} covered<extra></extra>",
                showlegend=False,
            )
        )
        top = max(range(len(ys)), key=ys.__getitem__)  # label sits above the highest marker
        fig.add_annotation(
            x=math.log10(xs[top]),
            y=ys[top],
            yshift=18,
            text=f"<b>{r}</b>",
            showarrow=False,
            font={"size": pt.TEXT_SIZE, "color": pt.FOCUS if focus else pt.INK},
            xref="x",
            yref="y",
        )
    for suite, symbol in SUITE_SYMBOLS.items():  # a key to the marker shapes
        fig.add_trace(
            go.Scatter(
                x=[None],
                y=[None],
                mode="markers",
                marker={"size": 11, "color": pt.CONTEXT_DARK, "symbol": symbol},
                name=suite.capitalize(),
                showlegend=True,
            )
        )
    fig.update_layout(
        showlegend=True,
        legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom", "title": ""},
    )
    fig.update_xaxes(
        type="log",
        range=[-0.5, 2.5],
        tickvals=[0.5, 1, 2, 5, 10, 20, 50, 100, 200],
        ticktext=["0.5", "1", "2", "5", "10", "20", "50", "100", "200"],
        title={"text": "Wrong towns per 1,000 filled (log scale; left is better)"},
    )
    fig.update_yaxes(
        range=[0.5, 1.0],
        tickformat=".0%",
        showgrid=True,
        title={"text": "Towns filled, of those the text settles"},
    )
    return pt.frame(
        fig,
        "Resolver R1 alone meets the error and coverage targets in every suite",
        "One marker per method and test suite (shape). The vertical axis starts at 50%.",
        "Source: synthetic hold-out set, 50,000 addresses per suite.",
        height=470,
        margin={"l": 70, "t": 96, "b": 84},
    )


# Figure 6 ----------------------------------------------------------------------------------


def coverage_change(
    kinds: Sequence[str],
    changes: Sequence[float],
    ns: Sequence[int],
    base: float,
    *,
    subject: str = "R1",
    source: str = COVERAGE_SOURCE,
    title: str | None = None,
) -> Any:
    """Change in coverage against undamaged addresses, in percentage points."""
    go = _go()
    order = sorted(zip(kinds, changes, ns, strict=True), key=lambda t: t[1], reverse=True)
    worst = min(changes)
    worst_kind = kinds[list(changes).index(worst)]
    colors = [pt.FOCUS if c == worst else pt.CONTEXT_DARK for _, c, _ in order]
    fig = go.Figure()
    for k, c, _ in order:
        fig.add_shape(
            type="line",
            x0=0,
            x1=c,
            y0=k,
            y1=k,
            line={"color": pt.CONTEXT_LIGHT, "width": 3},
        )
    fig.add_trace(
        go.Scatter(
            x=[c for _, c, _ in order],
            y=[k for k, _, _ in order],
            mode="markers+text",
            marker={"size": 11, "color": colors},
            text=[f"{c:+.1f}".replace("-", "\u2212") for _, c, _ in order],
            textposition=["middle left" if c < 0 else "middle right" for _, c, _ in order],
            textfont={"size": pt.SMALL_SIZE + 1, "color": pt.INK},
            customdata=[[n] for _, _, n in order],
            hovertemplate="%{y}: %{x:+.1f} points (%{customdata[0]:,} addresses)<extra></extra>",
            cliponaxis=False,
        )
    )
    fig.add_vline(x=0, line={"color": pt.REFERENCE, "width": 1})
    fig.add_annotation(
        x=0,
        y=1.0,
        yref="paper",
        yanchor="bottom",
        text=f"undamaged addresses: {base:.0%} covered",
        showarrow=False,
        font={"size": pt.SMALL_SIZE, "color": pt.REFERENCE},
    )
    span = max(abs(min(changes)), abs(max(changes))) * 1.35
    fig.update_xaxes(range=[-span, span], ticksuffix=" pts", zeroline=False)
    fig.update_yaxes(autorange="reversed", tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    return pt.frame(
        fig,
        title
        or (
            f"{worst_kind} costs {subject} the most coverage: {abs(worst):.0f} points"
            if abs(worst) >= 10
            else f"{worst_kind} costs {subject} the most coverage: {abs(worst):.1f} points"
        ),
        "Change in towns filled against undamaged addresses, in percentage points",
        source,
        height=max(380, 60 + 42 * len(kinds)),
        margin={"l": 250, "t": 110},
    )


# Figure 7 ----------------------------------------------------------------------------------


def damage_label(kind: str) -> str:
    """How a reader sees a kind of damage: the generator's "No damage added" reads "Undamaged"."""
    return "Undamaged" if kind == "No damage added" else kind


def wrong_by_cause(
    kinds: Sequence[str], counts: Sequence[int], total: int, either: int, pair: tuple[str, str]
) -> Any:
    """Where Resolver R1's few wrong towns come from, by the damage in the address."""
    go = _go()
    kinds = [damage_label(k) for k in kinds]
    order = sorted(zip(kinds, counts, strict=True), key=lambda kc: kc[1])
    top2 = set(pair)
    fig = go.Figure(
        go.Bar(
            x=[c for _, c in order],
            y=[k for k, _ in order],
            orientation="h",
            marker={"color": [pt.ERROR if k in top2 else pt.CONTEXT for k, _ in order]},
            text=[str(c) for _, c in order],
            textposition="outside",
            cliponaxis=False,
            textfont={"size": pt.TEXT_SIZE, "color": pt.INK},
            width=0.6,
            hovertemplate="%{y}: %{x} wrong towns<extra></extra>",
        )
    )
    fig.update_xaxes(range=[0, max(counts) * 1.25], dtick=5)
    fig.update_yaxes(tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    return pt.frame(
        fig,
        f"{either} of R1's {total} wrong towns had the town left out or another town's ZIP",
        f"Resolver R1's {total} wrong towns on 50,000 realistic test addresses, by kind of damage",
        "Source: synthetic hold-out set, realistic suite. An address can carry several kinds.",
        height=380,
        margin={"l": 250, "t": 96},
    )


# Figure 8 ----------------------------------------------------------------------------------


def gold_comparison(methods: Sequence[str], wrong: Sequence[int], filled: Sequence[int]) -> Any:
    """Wrong towns among towns filled on the hand-checked real addresses, with 95% intervals."""
    go = _go()
    rows = []
    for m, k, n in zip(methods, wrong, filled, strict=True):
        ci = wilson(k, n)
        rows.append((m, k, n, ci.estimate, ci.low, ci.high))
    rows.sort(key=lambda r: r[3], reverse=True)
    fig = go.Figure()
    for m, _k, _n, _est, lo, hi in rows:
        fig.add_shape(
            type="line",
            x0=lo * 1000,
            x1=hi * 1000,
            y0=m,
            y1=m,
            line={
                "color": pt.FOCUS_LIGHT if m == pt.NAMES["R1"] else pt.CONTEXT_LIGHT,
                "width": 6,
            },
        )
    fig.add_trace(
        go.Scatter(
            x=[r[3] * 1000 for r in rows],
            y=[r[0] for r in rows],
            mode="markers+text",
            marker={
                "size": 12,
                "color": [pt.FOCUS if r[0] == pt.NAMES["R1"] else pt.CONTEXT_DARK for r in rows],
            },
            text=["" for _ in rows],
            textfont={"size": pt.SMALL_SIZE + 1, "color": pt.INK},
            customdata=[[r[4] * 1000, r[5] * 1000] for r in rows],
            hovertemplate="%{y}: %{x:.0f} wrong per 1,000 (95% interval %{customdata[0]:.0f} to "
            "%{customdata[1]:.0f})<extra></extra>",
            cliponaxis=False,
        )
    )
    for m, k, n, est, _lo, hi in rows:
        fig.add_annotation(
            x=hi * 1000,
            y=m,
            xanchor="left",
            xshift=8,
            text=f"{1000 * est:.0f}  ({k} of {n})",
            showarrow=False,
            font={"size": pt.SMALL_SIZE + 1, "color": pt.INK},
        )
    fig.add_vline(x=20, line={"color": pt.REFERENCE, "dash": "dash", "width": 1})
    fig.add_annotation(
        x=20,
        y=1.0,
        yref="paper",
        yanchor="bottom",
        xanchor="center",
        text="target: 20",
        showarrow=False,
        font={"size": pt.SMALL_SIZE, "color": pt.REFERENCE},
    )
    fig.update_xaxes(range=[0, 450], title={"text": "Wrong towns per 1,000 filled"})
    fig.update_yaxes(tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    return pt.frame(
        fig,
        "On real addresses, R1 had the lowest wrong-town share of five methods",
        "Wrong towns per 1,000 filled, 200 hand-checked business addresses, 95% intervals",
        "Source: gold set 1, Overture places (Dec 2026), labeled by the author. Unweighted.",
        height=380,
        margin={"l": 170, "t": 110, "b": 80},
    )


# Figure 9 ----------------------------------------------------------------------------------


def zip_break_even(shares: Sequence[float], off: Sequence[float], on: Sequence[float]) -> Any:
    """Extra cost of turning the strict ZIP rule on, against the share of wrong ZIPs."""
    go = _go()
    xs = [x * 100 for x in shares]
    diff = [b - a for a, b in zip(off, on, strict=True)]
    fig = go.Figure()
    fig.add_hrect(y0=0, y1=max(diff) * 1.6, fillcolor="#f6f6f6", line_width=0, layer="below")
    fig.add_annotation(
        x=xs[-1],
        y=0,
        xanchor="right",
        yanchor="bottom",
        yshift=6,
        text="above zero: the rule raises the cost",
        showarrow=False,
        font={"size": pt.SMALL_SIZE, "color": pt.INK_MUTED},
    )
    fig.add_annotation(
        x=xs[-1],
        y=0,
        xanchor="right",
        yanchor="top",
        yshift=-6,
        text="below zero: the rule lowers the cost",
        showarrow=False,
        font={"size": pt.SMALL_SIZE, "color": pt.INK_MUTED},
    )
    fig.add_hline(y=0, line={"color": pt.REFERENCE, "width": 1})
    fig.add_trace(
        go.Scatter(
            x=xs,
            y=diff,
            mode="lines+markers+text",
            line={"color": pt.FOCUS, "width": 2.5},
            marker={"size": 8, "color": pt.FOCUS},
            text=[f"{d:+,.0f}" for d in diff],
            textposition=["top center" if d >= 0 else "bottom center" for d in diff],
            textfont={"size": pt.SMALL_SIZE + 1, "color": pt.INK},
            hovertemplate="%{x:.1f}% wrong ZIPs: %{y:+,.0f}<extra></extra>",
            cliponaxis=False,
        )
    )
    fig.add_vline(x=1.3, line={"color": pt.REFERENCE, "dash": "dash", "width": 1})
    fig.add_annotation(
        x=1.3,
        y=min(diff) * 0.6,
        xanchor="left",
        yanchor="middle",
        xshift=6,
        text="PhilHealth lists: 1.3%",
        showarrow=False,
        font={"size": pt.SMALL_SIZE, "color": pt.REFERENCE},
    )
    fig.update_xaxes(
        ticksuffix="%", title={"text": "Share of written ZIPs that belong to another town"}
    )
    fig.update_yaxes(
        showgrid=True,
        range=[min(diff) * 1.4, max(diff) * 1.6],
        title={"text": "Extra cost per 20,000 addresses"},
    )
    return pt.frame(
        fig,
        "The strict ZIP rule lowers cost once over 1.3% to 3% of ZIPs are wrong",
        "Change in cost when the rule is on (a wrong town costs 49, a blank costs 1)",
        "Source: 20,000 synthetic addresses per point, realistic suite (development seed 3).",
        height=430,
        margin={"l": 80, "t": 96, "b": 84},
    )


# Appendix figures ----------------------------------------------------------------------------


def panel_bars(
    rows: Sequence[str],
    panels: Sequence[str],
    values: dict[tuple[str, str], float],
    *,
    title: str,
    subtitle: str,
    source: str,
    focus: str | None = None,
    error_panel: str | None = None,
    unit: str = "",
) -> Any:
    """Horizontal bars, one panel per group on a shared axis. `focus` names a row drawn in blue;
    `error_panel` names a panel whose bars, all wrong answers, are drawn in red."""
    from plotly.subplots import make_subplots

    go = _go()
    fig = make_subplots(
        rows=1,
        cols=len(panels),
        shared_yaxes=True,
        horizontal_spacing=0.04,
        subplot_titles=list(panels),
    )
    top = max(values.values()) or 1.0
    for c, panel in enumerate(panels, start=1):
        xs = [values[r, panel] for r in rows]
        fig.add_trace(
            go.Bar(
                x=xs,
                y=list(rows),
                orientation="h",
                marker={
                    "color": [
                        pt.FOCUS
                        if r == focus
                        else (pt.ERROR if panel == error_panel else pt.CONTEXT)
                        for r in rows
                    ]
                },
                text=[_fmt(v) + unit for v in xs],
                textposition="outside",
                cliponaxis=False,
                textfont={"size": pt.TEXT_SIZE, "color": pt.INK},
                hovertemplate="%{y}: %{x:.1f}" + unit + "<extra></extra>",
                width=0.62,
            ),
            row=1,
            col=c,
        )
    axes = [fig.layout[f"xaxis{'' if i == 1 else i}"] for i in range(1, len(panels) + 1)]
    for ann, axis in zip(fig.layout.annotations, axes, strict=True):
        ann.update(x=axis.domain[0], xanchor="left", font={"size": pt.TEXT_SIZE + 1})
    fig.update_xaxes(range=[0, top * 1.3], showticklabels=False, showgrid=False)
    fig.update_yaxes(autorange="reversed", tickfont={"size": pt.TEXT_SIZE, "color": pt.INK})
    return pt.frame(
        fig,
        title,
        subtitle,
        source,
        height=max(300, 150 + 52 * len(rows)),
        margin={"l": 190, "t": 110},
    )


# README figure -------------------------------------------------------------------------------


def icon_array(methods: Sequence[str], wrong: Sequence[float], *, focus: str, source: str) -> Any:
    """One grid of 1,000 squares per method; the squares standing for wrong towns are red.

    `wrong` is wrong towns per 1,000 towns filled. Counts of 1,000 are easier to compare than
    small percentages (Gigerenzer & Hoffrage, 1995), and the grid shows the difference in size
    that a bar chart hides when one value is near zero.
    """
    from plotly.subplots import make_subplots

    go = _go()
    cols, rows = 40, 25
    fig = make_subplots(
        rows=1,
        cols=len(methods),
        horizontal_spacing=0.05,
        subplot_titles=[
            f"<b>{m}</b><br>{_count(w)} wrong in 1,000"
            for m, w in zip(methods, wrong, strict=True)
        ],
    )
    for c, rate in enumerate(wrong, start=1):
        bad = round(rate)
        xs = [i % cols for i in range(1000)]
        ys = [i // cols for i in range(1000)]
        colors = [pt.ERROR if i < bad else pt.CONTEXT_LIGHT for i in range(1000)]
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="markers",
                marker={"symbol": "square", "size": 5.2, "color": colors},
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=c,
        )
        fig.update_xaxes(visible=False, range=[-1, cols], row=1, col=c)
        fig.update_yaxes(
            visible=False, range=[rows, -1], scaleanchor=f"x{c if c > 1 else ''}", row=1, col=c
        )
    for ann in fig.layout.annotations:
        is_focus = focus in ann.text
        ann.update(font={"size": pt.TEXT_SIZE + 1, "color": pt.FOCUS if is_focus else pt.INK})
    return pt.frame(
        fig,
        f"Of every 1,000 towns filled, exact matching gets {_count(wrong[0])} wrong; "
        f"R1, {_count(wrong[-1])}",
        "Each square is one town filled; red squares are wrong towns "
        "(synthetic test, realistic suite)",
        source,
        height=330,
        margin={"l": 16, "r": 16, "t": 128, "b": 44},
    )


def _count(value: float) -> str:
    """A count per 1,000: whole numbers, and "about 1" for values that round to one."""
    whole = round(value)
    return f"about {whole}" if abs(value - whole) >= 0.05 and whole <= 2 else f"{whole:,}"
