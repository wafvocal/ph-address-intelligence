import json
from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from ph_address.cli import app

pytestmark = pytest.mark.slow
runner = CliRunner()


def test_synth_baseline_evaluate_end_to_end(tmp_path: Path) -> None:
    out = tmp_path / "realistic"
    result = runner.invoke(app, ["synth", "--n", "200", "--seed", "3", "--out", str(out)])
    assert result.exit_code == 0, result.output
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["n"] == 200
    assert manifest["psgc_edition"]

    preds = tmp_path / "preds.parquet"
    result = runner.invoke(app, ["baseline", str(out / "cases.parquet"), "--out", str(preds)])
    assert result.exit_code == 0, result.output
    assert len(pd.read_parquet(preds)) == 200

    result = runner.invoke(app, ["evaluate", str(out / "cases.parquet"), str(preds)])
    assert result.exit_code == 0, result.output
    assert "false_fill_rate" in result.output


def test_unknown_suite_is_rejected(tmp_path: Path) -> None:
    result = runner.invoke(app, ["synth", "--suite", "nope", "--out", str(tmp_path)])
    assert result.exit_code != 0
