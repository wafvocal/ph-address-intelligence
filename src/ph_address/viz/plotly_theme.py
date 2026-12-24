"""The house style for Plotly figures in the technical report (main.ipynb).

One meaning per color across the whole report (docs/VISUAL_STYLE.md):

- FOCUS blue marks the subject of the title, usually resolver R1, and nothing else.
- ERROR red marks wrong answers only; it is never used for a target or a highlight.
- CONTEXT grays carry everything the title is not about.
- Reference lines (targets, averages) are dark gray and dashed, labeled on the line.

The categorical order is the author's house palette, checked for color-vision deficiency on
white (worst adjacent protan distance 10.1, normal vision 20.5). Yellow and pink sit below 3:1
contrast on white, so marks in those colors always carry a direct label.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

INK = "#191919"
INK_MUTED = "#5f5f5f"
GRID = "#ececec"
AXIS = "#bdbdbd"
PAPER = "#ffffff"

FOCUS = "#1f5fa6"
FOCUS_LIGHT = "#a9c4e6"
ERROR = "#c8363a"
CONTEXT = "#b8b8b8"
CONTEXT_DARK = "#8a8a8a"
CONTEXT_LIGHT = "#dcdcdc"
REFERENCE = "#4a4a4a"

CATEGORICAL = (
    "#1f5fa6",
    "#e8743b",
    "#16a08a",
    "#f2a600",
    "#ee7fac",
    "#008a17",
    "#6a4ce2",
    "#ec4647",
)
SEQUENTIAL = ("#f4f8fd", "#d6e4f4", "#a9c4e6", "#6f9bd1", "#3a72b6", "#1f5fa6", "#0e3d7e")

FONT = "Inter, 'Segoe UI', 'Helvetica Neue', Arial, sans-serif"
TITLE_SIZE = 19
TEXT_SIZE = 13
SMALL_SIZE = 11

WIDTH = 900  # px; PNGs are written at twice this
MARGIN = {"l": 24, "r": 32, "t": 96, "b": 64}
EDGE = 16  # px from the left edge to the title, subtitle and source line

# Plain names used on every figure; the technical labels are defined once in the report
NAMES = {
    "B0": "Exact match",
    "B0p": "Exact match, corrected",
    "R1": "Resolver R1",
    "B1": "Fuzzy match",
    "B2": "psgc parser",
    "M1": "Learned model",
}


def template() -> Any:
    """The Plotly template: white paper, recessive grid, one font, no chart border."""
    import plotly.graph_objects as go

    axis = {
        "showgrid": True,
        "gridcolor": GRID,
        "gridwidth": 1,
        "zeroline": False,
        "showline": False,
        "ticks": "",
        "tickfont": {"size": SMALL_SIZE + 1, "color": INK_MUTED},
        "title": {"font": {"size": SMALL_SIZE + 1, "color": INK_MUTED}, "standoff": 8},
        "automargin": True,
    }
    return go.layout.Template(
        layout={
            "font": {"family": FONT, "size": TEXT_SIZE, "color": INK},
            "paper_bgcolor": PAPER,
            "plot_bgcolor": PAPER,
            "colorway": list(CATEGORICAL),
            "xaxis": axis,
            "yaxis": {**axis, "showgrid": False},
            "margin": MARGIN,
            "showlegend": False,
            "hoverlabel": {"bgcolor": PAPER, "bordercolor": AXIS, "font": {"family": FONT}},
            "legend": {
                "orientation": "h",
                "yanchor": "bottom",
                "y": 1.0,
                "xanchor": "left",
                "x": 0,
                "font": {"size": SMALL_SIZE + 1},
            },
        }
    )


def frame(
    fig: Any,
    title: str,
    subtitle: str,
    source: str,
    *,
    height: int = 420,
    margin: dict[str, int] | None = None,
) -> Any:
    """Title (the finding), subtitle (what was measured) and a one-line source, all left aligned.

    Titles stay under about 70 characters so they fit at full width; `check_text` enforces it.
    """
    check_text(title, subtitle, source)
    margin = {**MARGIN, **(margin or {})}
    fig.update_layout(
        template=template(),
        width=WIDTH,
        height=height,
        margin=margin,
        title={
            "text": (
                f"<b>{title}</b><br><span style='font-size:{TEXT_SIZE}px;color:{INK_MUTED}'>"
                f"{subtitle}</span>"
            ),
            "x": EDGE / WIDTH,  # titles align with the figure edge, not the plot area
            "xref": "container",
            "xanchor": "left",
            "y": 1 - 16 / height,  # 16 px from the top edge, whatever the height
            "yref": "container",
            "yanchor": "top",
            "font": {"size": TITLE_SIZE, "color": INK},
        },
    )
    fig.add_annotation(
        text=source,
        xref="paper",
        yref="paper",
        x=-(margin["l"] - EDGE) / (WIDTH - margin["l"] - margin["r"]),  # the figure edge
        y=0,
        yshift=-margin["b"] + 10,  # 10 px above the bottom edge
        xanchor="left",
        yanchor="bottom",
        showarrow=False,
        font={"size": SMALL_SIZE, "color": INK_MUTED},
    )
    return fig


TITLE_MAX = 72
SUBTITLE_MAX = 110
SOURCE_MAX = 120


def check_text(title: str, subtitle: str, source: str) -> None:
    """Refuse text that would run off a full-width figure (the old reports clipped twice)."""
    for name, text, limit in (
        ("title", title, TITLE_MAX),
        ("subtitle", subtitle, SUBTITLE_MAX),
        ("source", source, SOURCE_MAX),
    ):
        if len(text) > limit:
            raise ValueError(f"{name} is {len(text)} characters; keep it under {limit}: {text}")
    if title[:1].islower():
        raise ValueError(f"titles start with a capital letter: {title}")


def save(fig: Any, path: str | Path) -> Path:
    """Write the figure as PNG (2x, for GitHub and print) and return the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_image(path, scale=2)
    return path
