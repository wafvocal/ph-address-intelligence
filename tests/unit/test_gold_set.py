"""The published gold-set labels rebuild the published figures."""

from __future__ import annotations

import runpy
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "score_gold.py"


def test_the_published_labels_give_the_published_figures(
    capsys: pytest.CaptureFixture[str],
) -> None:
    runpy.run_path(str(SCRIPT), run_name="__main__")
    out = capsys.readouterr().out
    assert "wrong fills 5 of 116" in out
    assert "false-fill 0.5%, recall 8.8%" in out
    assert "Jeffreys posterior: median 1.3%, 95% [0.5%, 5.1%]" in out
    assert "wrong 5 of 108, 0.5%" in out


def test_no_address_text_is_published() -> None:
    header = (
        (SCRIPT.parents[1] / "benchmarks" / "gold_set" / "labels.csv").read_text().split("\n")[0]
    )
    assert header.split(",") == [
        "item_id",
        "place_key",
        "stratum",
        "weight",
        "true_town_code",
        "sure",
        "town_written",
        "r1_town_code",
        "r1_review_town_code",
        "r1_evidence",
        "crosses_halves",
    ]


def test_kit_2s_published_labels_give_its_figures(capsys: pytest.CaptureFixture[str]) -> None:
    import sys

    argv = sys.argv
    sys.argv = ["score_gold.py", "2"]
    try:
        runpy.run_path(str(SCRIPT), run_name="__main__")
    finally:
        sys.argv = argv
    out = capsys.readouterr().out
    assert "wrong fills 5 of 346" in out
    assert "Jeffreys posterior: median 1.6%, 95% [0.6%, 3.5%]" in out
