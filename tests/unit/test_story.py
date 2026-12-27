"""The technical report's figures build from the committed results, and its numbers agree with
the scripts that publish them."""

import pytest

pytest.importorskip("plotly")

from ph_address.viz import plotly_theme as pt
from ph_address.viz import story
from ph_address.viz.story_data import load


@pytest.fixture(scope="module")
def numbers():
    return load()


def title(fig) -> str:
    return fig.layout.title.text


def test_gold_numbers_match_the_published_scorer(numbers) -> None:
    # scripts/score_gold.py prints these for kits 1 and 2 (docs/GOLD_SET.md)
    one, two = numbers.gold[1], numbers.gold[2]
    assert (one.wrong, one.filled) == (5, 116)
    assert (two.wrong, two.filled) == (5, 346)
    assert round(one.high, 3) == pytest.approx(0.051, abs=0.001)
    assert round(two.high, 3) == pytest.approx(0.035, abs=0.001)


def test_holdout_counts_match_the_release_record(numbers) -> None:
    # benchmarks/r1_holdout.json records the same run
    fill = numbers.metric("R1", "realistic", "False-fill rate")
    assert numbers.town("R1", "realistic")["wrong"] == fill["count"]
    assert numbers.town("R1", "realistic")["filled"] == fill["n"]


def test_every_figure_builds_with_its_message(numbers) -> None:
    names = {"B0": pt.NAMES["B0"], "B0p": pt.NAMES["B0p"], "R1": pt.NAMES["R1"]}
    suites = ["realistic", "adversarial", "shifted"]
    wrong = {(names[r], s): numbers.town(r, s)["wrong"] for r in names for s in suites}
    filled = {(names[r], s): numbers.town(r, s)["filled"] for r in names for s in suites}
    figures = [
        story.pipeline(),
        story.what_sources_write(["A", "B"], ["Town", "ZIP"], [[1.0, None], [0.5, 0.2]]),
        story.wrong_per_thousand(list(names.values()), suites, wrong, filled),
        story.causes(["x", "y"], [90, 10], "x", 100),
        story.wrong_by_cause(["a", "b", "c"], [5, 3, 1], 9, 7, ("a", "b")),
        story.gold_comparison(["Resolver R1", "Other"], [1, 5], [50, 40]),
        story.zip_break_even([0.0, 0.05, 0.1], [10, 20, 30], [12, 18, 25]),
    ]
    for fig in figures:
        assert len(title(fig)) > 0
    assert "under 2 wrong towns per 1,000" in title(figures[2])
