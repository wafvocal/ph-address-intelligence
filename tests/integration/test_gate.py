"""The benchmark gate: case-by-case regressions, stale baselines and input errors."""

import json
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from ph_address.cli import app

pytestmark = pytest.mark.slow
runner = CliRunner()


def _synth(folder: Path, seed: int) -> Path:
    result = runner.invoke(app, ["synth", "--n", "400", "--seed", str(seed), "--out", str(folder)])
    assert result.exit_code == 0, result.output
    return folder / "cases.parquet"


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    folder = tmp_path_factory.mktemp("gate")
    cases = _synth(folder / "suite", seed=3)
    preds = folder / "b0.parquet"
    assert runner.invoke(app, ["baseline", str(cases), "--out", str(preds)]).exit_code == 0
    baseline = folder / "baseline.json"
    recorded = runner.invoke(
        app, ["gate", str(cases), str(preds), "--baseline", str(baseline), "--record"]
    )
    assert recorded.exit_code == 0, recorded.output
    return {"cases": cases, "preds": preds, "baseline": baseline, "folder": folder}


def _gate(run: dict[str, Path], predictions: Path, *extra: str) -> tuple[int, str]:
    result = runner.invoke(
        app,
        ["gate", str(run["cases"]), str(predictions), "--baseline", str(run["baseline"]), *extra],
    )
    return result.exit_code, result.output


def _write(run: dict[str, Path], frame: pd.DataFrame, name: str) -> Path:
    path = run["folder"] / name
    frame.to_parquet(path, index=False)
    return path


def test_an_unchanged_run_passes(run: dict[str, Path]) -> None:
    code, output = _gate(run, run["preds"])
    assert code == 0, output
    assert "PASS" in output


def test_a_run_with_more_new_errors_than_fixes_fails(run: dict[str, Path]) -> None:
    worse = pd.read_parquet(run["preds"])
    worse["pred_city_code"] = "0102801000"  # every town filled with the same wrong town
    code, output = _gate(run, _write(run, worse, "worse.parquet"))
    assert code == 1
    assert "town bad fills" in output


def test_a_resolver_that_fills_nothing_fails(run: dict[str, Path]) -> None:
    blank = pd.read_parquet(run["preds"]).assign(
        pred_city_code=None, pred_barangay_code=None, pred_province=None
    )
    path = _write(run, blank, "blank.parquet")
    code, output = _gate(run, path)
    assert code == 1
    assert "town recall" in output
    code, output = _gate(run, path, "--targets")
    assert "undefined" in output  # no fills: the false-fill target can't be met


def test_targets_flag_reports_missed_release_targets(run: dict[str, Path]) -> None:
    code, output = _gate(run, run["preds"], "--targets")
    assert code == 1  # B0 doesn't meet the release targets
    assert "upper bound" in output


def test_a_baseline_from_other_data_is_stale(run: dict[str, Path]) -> None:
    other = _synth(run["folder"] / "other", seed=4)
    preds = run["folder"] / "other_b0.parquet"
    assert runner.invoke(app, ["baseline", str(other), "--out", str(preds)]).exit_code == 0
    result = runner.invoke(
        app, ["gate", str(other), str(preds), "--baseline", str(run["baseline"])]
    )
    assert result.exit_code == 2
    assert "other data" in result.output


def test_predictions_made_for_other_cases_are_refused(run: dict[str, Path]) -> None:
    preds = _write(run, pd.read_parquet(run["preds"]), "moved.parquet")
    provenance = preds.with_name(preds.name + ".provenance.json")
    provenance.write_text(json.dumps({"cases": "0000000000000000"}), encoding="utf-8")
    code, output = _gate(run, preds)
    assert code == 2
    assert "other cases" in output


def test_invalid_input_exits_with_code_2(run: dict[str, Path]) -> None:
    partial = _write(run, pd.read_parquet(run["preds"]).iloc[:10], "partial.parquet")
    code, output = _gate(run, partial)
    assert code == 2
    assert "have no prediction" in output


def test_the_cases_fingerprint_is_the_same_on_every_platform(
    run: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    import os

    from ph_address.eval.gate import cases_fingerprint

    cases = pd.read_parquet(run["cases"])
    found = set()
    for ending in ("\n", "\r\n"):
        monkeypatch.setattr(os, "linesep", ending)
        found.add(cases_fingerprint(cases))
    assert len(found) == 1
