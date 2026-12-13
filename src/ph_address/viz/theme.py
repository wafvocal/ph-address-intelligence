"""The house style for every chart: colours, type, and themes for plotnine and Altair.

Rules this module encodes (see docs/VISUAL_STYLE.md):

1. A title that states the takeaway, a subtitle that says what was measured, a source line.
2. Grey for context and one accent colour for the point being made.
3. Recessive axes and gridlines, no chart border, direct labels instead of legends where
   possible.

The categorical palettes were checked for colour-vision deficiency. Orange, aqua and yellow sit
below 3:1 contrast on white, so charts using them carry direct labels or a table.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

# Ink and surfaces
INK = "#191919"  # titles, labels, values
INK_MUTED = "#666666"  # subtitles, axis text, source lines
GRID = "#e7e7e7"
BASELINE = "#c2c2c2"
SURFACE = "#ffffff"

# Emphasis: grey context plus one accent (Knaflic: start grey, add colour on purpose)
ACCENT = "#1b64be"
CONTEXT = "#b8b8b8"

# Two compared series (baseline vs resolver, realistic vs adversarial)
SERIES = ("#1b64be", "#f47230")

# Outcome groups, in reading order: right first, errors last and in red
OUTCOME_COLOURS = {
    "Correct fill": "#257de0",
    "Correct blank": "#00b894",
    "Missed": "#f2a600",
    "Wrong or guessed": "#ec4647",
}

FONT_PREFERENCE = ("Segoe UI", "Inter", "Helvetica Neue", "Arial", "DejaVu Sans")
TITLE_SIZE, SUBTITLE_SIZE, BODY_SIZE, NOTE_SIZE = 13, 9.5, 9.5, 8
WIDTH, DPI = 8.0, 160  # inches, dots per inch for saved PNGs


@lru_cache(maxsize=1)
def font_family() -> str:
    """The first preferred font installed on this machine, so CI and laptops both render."""
    from matplotlib import font_manager

    installed = {font.name for font in font_manager.fontManager.ttflist}
    return next((name for name in FONT_PREFERENCE if name in installed), "DejaVu Sans")


def theme_ph(height: float = 3.8) -> Any:
    """plotnine theme: minimal, left-aligned titles, x-gridlines only, muted axis text."""
    from plotnine import element_blank, element_line, element_text, theme, theme_minimal

    family = font_family()
    return theme_minimal(base_family=family, base_size=BODY_SIZE) + theme(
        figure_size=(WIDTH, height),
        dpi=DPI,
        plot_background=element_blank(),
        plot_title=element_text(size=TITLE_SIZE, weight="bold", color=INK, ha="left"),
        plot_subtitle=element_text(size=SUBTITLE_SIZE, color=INK_MUTED, ha="left"),
        plot_caption=element_text(size=NOTE_SIZE, color=INK_MUTED, ha="left"),
        plot_title_position="plot",
        plot_caption_position="plot",
        panel_grid_minor=element_blank(),
        panel_grid_major_y=element_blank(),
        panel_grid_major_x=element_line(color=GRID, size=0.5),
        axis_text_x=element_text(color=INK_MUTED, size=NOTE_SIZE + 0.5),
        axis_text_y=element_text(color=INK, size=BODY_SIZE),
        axis_title=element_text(color=INK_MUTED, size=NOTE_SIZE + 0.5),
        legend_position="top",
        legend_justification_top="left",
        legend_title=element_blank(),
        legend_text=element_text(color=INK, size=NOTE_SIZE + 0.5),
        strip_text=element_text(color=INK, size=BODY_SIZE, weight="bold", ha="left"),
    )


def altair_config() -> dict[str, Any]:
    """Altair/Vega-Lite configuration matching the plotnine theme."""
    family = font_family()
    return {
        "config": {
            "font": family,
            "view": {"stroke": None},
            "background": SURFACE,
            "title": {
                "anchor": "start",
                "fontSize": 16,
                "color": INK,
                "subtitleColor": INK_MUTED,
                "subtitleFontSize": 12,
                "offset": 12,
            },
            "axis": {
                "labelColor": INK_MUTED,
                "titleColor": INK_MUTED,
                "gridColor": GRID,
                "domain": False,
                "ticks": False,
                "labelFontSize": 11,
            },
            "axisY": {"labelColor": INK, "labelLimit": 300},
            "legend": {"orient": "top", "title": None, "labelColor": INK},
            "range": {"category": list(SERIES)},
        }
    }


def enable_altair_theme() -> None:
    """Register and enable the house theme for Altair charts in this process."""
    import altair as alt

    @alt.theme.register("ph_address", enable=True)
    def _theme() -> alt.theme.ThemeConfig:
        return altair_config()  # type: ignore[return-value]


def percent(values: Any) -> list[str]:
    """Axis labels as whole percentages."""
    return [f"{value:.0%}" for value in values]
