"""Draw the README's headline figure, an icon array of wrong towns per 1,000 towns filled.

Reads the committed hold-out counts (benchmarks/holdout_detail.json) and writes
figures/readme_wrong_towns.png and .html.

    uv run python scripts/readme_figure.py
"""

from __future__ import annotations

from pathlib import Path

from ph_address.viz import plotly_theme as pt
from ph_address.viz import story
from ph_address.viz.story_data import load

OUT = Path("figures/readme_wrong_towns")


def main() -> None:
    numbers = load()
    methods = {"B0": pt.NAMES["B0"], "B0p": pt.NAMES["B0p"], "R1": pt.NAMES["R1"]}
    fig = story.icon_array(
        list(methods.values()),
        [numbers.per_thousand(r, "realistic") for r in methods],
        focus=pt.NAMES["R1"],
        source="Source: synthetic hold-out set of release 1.1.0, realistic suite, "
        "50,000 addresses.",
    )
    pt.save(fig, OUT.with_suffix(".png"))
    fig.write_html(OUT.with_suffix(".html"), include_plotlyjs="cdn", div_id=OUT.name)
    print(f"wrote {OUT}.png")


if __name__ == "__main__":
    main()
