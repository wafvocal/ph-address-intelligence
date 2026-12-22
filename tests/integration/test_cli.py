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


def test_holdout_seed_needs_the_holdout_flag(tmp_path: Path) -> None:
    refused = runner.invoke(app, ["synth", "--n", "10", "--seed", "7", "--out", str(tmp_path)])
    assert refused.exit_code != 0
    assert "hold-out" in refused.output

    allowed = runner.invoke(
        app, ["synth", "--n", "10", "--seed", "7", "--holdout", "--out", str(tmp_path)]
    )
    assert allowed.exit_code == 0, allowed.output
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["holdout"] is True


def test_shifted_suite_writes_reversed_layouts(tmp_path: Path) -> None:
    result = runner.invoke(
        app, ["synth", "--n", "300", "--seed", "3", "--suite", "shifted", "--out", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    cases = pd.read_parquet(tmp_path / "cases.parquet")
    assert (cases["style"] == "reversed").any()


def test_evaluate_rejects_an_unknown_breakdown_column(tmp_path: Path) -> None:
    out = tmp_path / "suite"
    assert (
        runner.invoke(app, ["synth", "--n", "50", "--seed", "3", "--out", str(out)]).exit_code == 0
    )
    preds = tmp_path / "b0.parquet"
    assert (
        runner.invoke(app, ["baseline", str(out / "cases.parquet"), "--out", str(preds)]).exit_code
        == 0
    )
    result = runner.invoke(
        app, ["evaluate", str(out / "cases.parquet"), str(preds), "--by", "nope"]
    )
    assert result.exit_code == 2
    assert "--by can't use nope" in result.output


def test_resolve_records_whether_it_was_cautious(tmp_path: Path) -> None:
    import json

    import pandas as pd

    out = tmp_path / "cases"
    assert (
        runner.invoke(app, ["synth", "--n", "200", "--seed", "3", "--out", str(out)]).exit_code
        == 0
    )
    filled = {}
    for flags, name in (([], "cautious"), (["--permissive"], "permissive")):
        preds = tmp_path / f"{name}.parquet"
        result = runner.invoke(
            app, ["resolve", str(out / "cases.parquet"), "--out", str(preds), *flags]
        )
        assert result.exit_code == 0, result.output
        provenance = json.loads((tmp_path / f"{name}.parquet.provenance.json").read_text())
        assert provenance["cautious"] is (name == "cautious")
        frame = pd.read_parquet(preds)
        assert "review_city_code" in frame.columns
        filled[name] = frame["pred_city_code"].notna().sum()
    assert filled["permissive"] >= filled["cautious"]


def test_check_writes_verdicts_and_groups(tmp_path: Path) -> None:
    import pandas as pd

    out = tmp_path / "cases"
    assert (
        runner.invoke(app, ["synth", "--n", "200", "--seed", "3", "--out", str(out)]).exit_code
        == 0
    )
    checked = tmp_path / "checked.parquet"
    result = runner.invoke(app, ["check", str(out / "cases.parquet"), "--out", str(checked)])
    assert result.exit_code == 0, result.output
    frame = pd.read_parquet(checked)
    assert {"case_id", "verdict", "basis", "town_code", "group"} <= set(frame.columns)
    assert set(frame["group"]) <= {"ready", "not verified", "needs checking", "missing"}


def test_check_runs_on_a_real_file_without_truth(tmp_path: Path) -> None:
    import pandas as pd

    rows = tmp_path / "rows.csv"
    pd.DataFrame(
        {
            "address": [
                "123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS",
                "PUROK 2, SAN ISIDRO",
            ],
            "town": ["", "San Isidro"],
        }
    ).to_csv(rows, index=False)
    out = tmp_path / "checked.parquet"
    result = runner.invoke(
        app, ["check", str(rows), "--out", str(out), "--address", "address", "--typed", "town"]
    )
    assert result.exit_code == 0, result.output
    assert pd.read_parquet(out)["verdict"].tolist() == ["fill", "flag"]
    assert "own audit" not in result.output  # no truth, no audit of this file
