"""The benchmark gate: case-by-case regressions, stale baselines and input errors."""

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


def _write(
    run: dict[str, Path], frame: pd.DataFrame, name: str, made_for: str | None = None
) -> Path:
    """Predictions as a resolver in this package writes them: with the cases they were made
    for in the file's metadata (by default the run's own cases)."""
    from ph_address.cli import _write_predictions
    from ph_address.eval.gate import cases_fingerprint

    path = run["folder"] / name
    cases = made_for or cases_fingerprint(pd.read_parquet(run["cases"]))
    _write_predictions(frame, path, {"cases": cases})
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
    assert "town cost" in output


def test_a_resolver_that_fills_nothing_fails(run: dict[str, Path]) -> None:
    blank = pd.read_parquet(run["preds"]).assign(
        pred_city_code=None, pred_barangay_code=None, pred_province=None
    )
    path = _write(run, blank, "blank.parquet")
    code, output = _gate(run, path)
    assert code == 1
    # province answers are mostly right, so losing them raises the cost; B0's town answers
    # cost more than blanks at 49 to 1, so only the release targets stop "fill nothing" there
    assert "province cost" in output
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
    preds = _write(run, pd.read_parquet(run["preds"]), "moved.parquet", "0000000000000000")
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


def test_predictions_that_dont_record_their_cases_need_unchecked(run: dict[str, Path]) -> None:
    other_tool = run["folder"] / "other_tool.parquet"
    pd.read_parquet(run["preds"]).to_parquet(other_tool, index=False)
    code, output = _gate(run, other_tool)
    assert code == 2
    assert "--unchecked" in output
    code, output = _gate(run, other_tool, "--unchecked")
    assert code == 0, output


def test_recording_a_worse_run_needs_force(run: dict[str, Path], tmp_path: Path) -> None:
    baseline = tmp_path / "baseline.json"
    baseline.write_bytes(run["baseline"].read_bytes())
    worse = pd.read_parquet(run["preds"]).assign(pred_city_code="0102801000")
    path = _write(run, worse, "worse_record.parquet")
    args = ["gate", str(run["cases"]), str(path), "--baseline", str(baseline), "--record"]
    refused = runner.invoke(app, args)
    assert refused.exit_code == 1
    assert "not recorded" in refused.output
    assert baseline.read_bytes() == run["baseline"].read_bytes()  # left as it was
    assert runner.invoke(app, [*args, "--force"]).exit_code == 0
    assert runner.invoke(app, [*args, "--targets"]).exit_code == 2


@pytest.mark.parametrize("damage", ["corrupt_parquet", "bad_manifest", "bad_baseline"])
def test_unreadable_files_are_input_errors(
    run: dict[str, Path], tmp_path: Path, damage: str
) -> None:
    folder = tmp_path / "copy"
    folder.mkdir()
    cases, baseline = folder / "cases.parquet", tmp_path / "baseline.json"
    cases.write_bytes(run["cases"].read_bytes())
    (folder / "manifest.json").write_bytes((run["cases"].parent / "manifest.json").read_bytes())
    baseline.write_bytes(run["baseline"].read_bytes())
    if damage == "corrupt_parquet":
        cases.write_bytes(b"not parquet")
    elif damage == "bad_manifest":
        (folder / "manifest.json").write_text("{", encoding="utf-8")
    else:
        baseline.write_text("[]", encoding="utf-8")
    result = runner.invoke(
        app, ["gate", str(cases), str(run["preds"]), "--baseline", str(baseline), "--unchecked"]
    )
    assert result.exit_code == 2, result.output
    assert result.output.startswith("error:")
