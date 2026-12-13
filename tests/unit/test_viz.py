"""Every chart and table renders on a small fixture (no visual comparison)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import pandas as pd
import pytest

from ph_address.viz import charts, tables

SOURCE = "Source: test fixture"


@pytest.fixture
def rates() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "kind": ["A", "B", "C"],
            "count": [5, 20, 1],
            "n": [100, 100, 100],
            "rate": [0.05, 0.20, 0.01],
            "low": [0.02, 0.13, 0.002],
            "high": [0.11, 0.29, 0.05],
        }
    )


@pytest.fixture
def metrics() -> pd.DataFrame:
    rows = []
    for suite in ("Realistic", "Adversarial"):
        for metric, rate in (("Precision", 0.8), ("Recall", 0.6), ("Guess rate", 0.05)):
            rows.append(
                {
                    "suite": suite,
                    "field": "town",
                    "metric": metric,
                    "rate": rate,
                    "low": rate - 0.02,
                    "high": rate + 0.02,
                    "count": 1,
                    "n": 10,
                }
            )
    return pd.DataFrame(rows)


def test_ranking_bars(tmp_path: Path, rates: pd.DataFrame) -> None:
    chart = charts.ranking_bars(
        rates, "kind", title="B leads", subtitle="Rate by kind", source=SOURCE, highlight="B"
    )
    assert charts.save(chart, tmp_path / "ranking.png").stat().st_size > 5_000


def test_dumbbell(tmp_path: Path, metrics: pd.DataFrame) -> None:
    chart = charts.dumbbell(
        metrics,
        "metric",
        "suite",
        title="Recall drops",
        subtitle="By suite",
        source=SOURCE,
        series_order=("Realistic", "Adversarial"),
    )
    assert charts.save(chart, tmp_path / "dumbbell.png").exists()


def test_outcome_mix(tmp_path: Path) -> None:
    shares = pd.DataFrame(
        {
            "row": ["town"] * 4,
            "group": pd.Categorical(
                ["Correct fill", "Correct blank", "Missed", "Wrong or guessed"]
            ),
            "share": [0.6, 0.2, 0.15, 0.05],
        }
    )
    chart = charts.outcome_mix(
        shares, "row", title="Mostly right", subtitle="Outcomes", source=SOURCE
    )
    assert charts.save(chart, tmp_path / "mix.png").exists()


def test_small_multiples(tmp_path: Path) -> None:
    sweep = pd.DataFrame(
        {
            "multiplier": [0.5, 1, 2] * 2,
            "metric": ["Recall"] * 6,
            "suite": ["Realistic"] * 3 + ["Adversarial"] * 3,
            "rate": [0.7, 0.71, 0.72, 0.5, 0.52, 0.5],
            "low": [0.65] * 3 + [0.45] * 3,
            "high": [0.75] * 3 + [0.55] * 3,
        }
    )
    chart = charts.small_multiples(
        sweep,
        "multiplier",
        "metric",
        "suite",
        title="Flat",
        subtitle="Sweep",
        source=SOURCE,
        x_label="noise multiplier",
    )
    assert charts.save(chart, tmp_path / "sweep.png").exists()


def test_interactive_ranking_exports_html(tmp_path: Path, rates: pd.DataFrame) -> None:
    chart = charts.interactive_ranking(
        rates, "kind", title="B leads", subtitle="Rate by kind", highlight="B"
    )
    html = charts.save(chart, tmp_path / "ranking.html").read_text(encoding="utf-8")
    assert "vega" in html


def test_results_table_marks_missed_targets(metrics: pd.DataFrame) -> None:
    table = tables.results_table(
        metrics, title="Results", subtitle="Fixture", source=SOURCE, alert={"Guess rate": 0.02}
    )
    html = table.as_raw_html()
    assert "Guess rate" in html
    assert "#b3261e" in html.lower()
