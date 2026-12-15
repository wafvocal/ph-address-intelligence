"""The benchmark gate passes an unchanged run and fails a worse one."""

from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from ph_address.cli import app

pytestmark = pytest.mark.slow
runner = CliRunner()


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    folder = tmp_path_factory.mktemp("gate")
    cases, preds = folder / "suite" / "cases.parquet", folder / "b0.parquet"
    assert (
        runner.invoke(
            app, ["synth", "--n", "400", "--seed", "3", "--out", str(cases.parent)]
        ).exit_code
        == 0
    )
    assert runner.invoke(app, ["baseline", str(cases), "--out", str(preds)]).exit_code == 0
    baseline = folder / "baseline.json"
    recorded = runner.invoke(
        app, ["gate", str(cases), str(preds), "--baseline", str(baseline), "--record"]
    )
    assert recorded.exit_code == 0, recorded.output
    return {"cases": cases, "preds": preds, "baseline": baseline, "folder": folder}


def test_an_unchanged_run_passes(run: dict[str, Path]) -> None:
    result = runner.invoke(
        app, ["gate", str(run["cases"]), str(run["preds"]), "--baseline", str(run["baseline"])]
    )
    assert result.exit_code == 0, result.output
    assert "PASS" in result.output


def test_a_worse_run_fails(run: dict[str, Path]) -> None:
    worse = pd.read_parquet(run["preds"])
    # every town filled with the same wrong town: false fills and guesses go up
    worse["pred_city_code"] = "0102801000"
    path = run["folder"] / "worse.parquet"
    worse.to_parquet(path, index=False)
    result = runner.invoke(
        app, ["gate", str(run["cases"]), str(path), "--baseline", str(run["baseline"])]
    )
    assert result.exit_code == 1
    assert "FAIL" in result.output
    assert "town/False-fill rate" in result.output


def test_targets_flag_reports_missed_release_targets(run: dict[str, Path]) -> None:
    result = runner.invoke(
        app,
        [
            "gate",
            str(run["cases"]),
            str(run["preds"]),
            "--baseline",
            str(run["baseline"]),
            "--targets",
        ],
    )
    assert result.exit_code == 1  # B0 doesn't meet the 2% release targets
    assert "upper bound" in result.output
