"""Command line: `ph-address synth | baseline | evaluate | compare | gate`.

Exit codes: 0 success; 1 the gate found a regression or a missed target; 2 the input is
invalid (a missing file, predictions that break the contract, a stale baseline). pandas and
the reference data load inside each command, so `--help` and `--version` stay fast.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import typer

from ph_address import __version__

if TYPE_CHECKING:
    import pandas as pd

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Philippine address intelligence: synthetic benchmark and resolvers.",
)
EXISTING_FILE = {"exists": True, "dir_okay": False, "readable": True}
PROVENANCE_SUFFIX = ".provenance.json"


class InputError(Exception):
    """Invalid input: reported in one line with exit code 2."""


@contextmanager
def _input_errors() -> Iterator[None]:
    """Turn the expected input errors into a short message and exit code 2."""
    from ph_address.eval.contracts import PredictionError
    from ph_address.eval.gate import StaleBaselineError

    try:
        yield
    except (InputError, PredictionError, StaleBaselineError, FileNotFoundError, KeyError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=2) from None


def _version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version", callback=_version, is_eager=True, help="Show the version and exit."
        ),
    ] = False,
) -> None:
    """Philippine address intelligence."""


def _read_cases(path: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    import pandas as pd

    manifest_path = path.parent / "manifest.json"
    if not manifest_path.exists():
        raise InputError(f"{manifest_path} is missing; cases files come from `ph-address synth`")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    return pd.read_parquet(path), manifest


def _read_predictions(path: Path, cases: pd.DataFrame) -> pd.DataFrame:
    """Predictions, refused when their provenance file names other cases."""
    import pandas as pd

    from ph_address.eval.gate import cases_fingerprint

    provenance = path.with_name(path.name + PROVENANCE_SUFFIX)
    if provenance.exists():
        made_for = json.loads(provenance.read_text(encoding="utf-8")).get("cases")
        if made_for != cases_fingerprint(cases):
            raise InputError(
                f"{path} was made for other cases (see {provenance.name}); "
                "run the resolver again on these cases"
            )
    return pd.read_parquet(path)


def _provinces() -> list[str]:
    from ph_address.reference.gazetteer import load_gazetteer

    return list(load_gazetteer().towns_by_province)


# Typer maps each parameter to a command-line option, so positional parameters are expected.
@app.command()
def synth(  # noqa: PLR0917
    out: Annotated[Path, typer.Option(help="Output folder (cases.parquet + manifest.json).")],
    n: Annotated[int, typer.Option(min=1, help="Number of cases.")] = 1000,
    seed: Annotated[int, typer.Option(help="Random seed (7 is the hold-out).")] = 1,
    suite: Annotated[str, typer.Option(help="realistic | adversarial | shifted")] = "realistic",
    config: Annotated[Path | None, typer.Option(help="YAML generator config.")] = None,
    holdout: Annotated[
        bool, typer.Option("--holdout", help="Allow the hold-out seed (release runs only).")
    ] = False,
    noise_scale: Annotated[
        float, typer.Option(min=0, max=10, help="Multiply every noise rate (sweeps: 0.5, 1, 2).")
    ] = 1.0,
) -> None:
    """Generate synthetic addresses with known answers."""
    from ph_address.synth.config import HOLDOUT_SEED, SUITES, SynthConfig
    from ph_address.synth.generator import generate, save

    if suite not in SUITES:
        raise typer.BadParameter(f"suite must be one of {', '.join(SUITES)}")
    if seed == HOLDOUT_SEED and not holdout:
        raise typer.BadParameter(
            f"seed {HOLDOUT_SEED} is the hold-out set, used once per release. Develop on another "
            "seed, or pass --holdout for a release run."
        )
    settings = SynthConfig.from_yaml(config) if config else SynthConfig()
    if noise_scale != 1.0:
        settings = settings.scaled(noise_scale)
    cases, manifest = generate(n, seed, suite, settings)
    manifest["holdout"] = seed == HOLDOUT_SEED
    manifest["noise_scale"] = noise_scale
    manifest["config_path"] = str(config) if config else None
    folder = save(cases, manifest, out)
    typer.echo(f"{len(cases):,} {suite} cases -> {folder} (PSGC {manifest['psgc_edition']})")


@app.command()
def baseline(
    cases: Annotated[Path, typer.Argument(help="cases.parquet from `synth`.", **EXISTING_FILE)],
    out: Annotated[Path, typer.Option(help="Predictions parquet.")],
) -> None:
    """Run the B0 exact-match baseline."""
    from ph_address.baselines.exact import ExactResolver
    from ph_address.eval.gate import cases_fingerprint

    with _input_errors():
        frame, manifest = _read_cases(cases)
        predictions = ExactResolver().resolve_frame(frame)
        out.parent.mkdir(parents=True, exist_ok=True)
        predictions.to_parquet(out, index=False)
        provenance = {
            "resolver": "B0",
            "package_version": __version__,
            "cases": cases_fingerprint(frame),
            **{key: manifest.get(key) for key in ("suite", "seed", "n", "generator_version")},
        }
        out.with_name(out.name + PROVENANCE_SUFFIX).write_text(
            json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
        )
    typer.echo(f"{len(predictions):,} predictions -> {out}")


@app.command()
def evaluate(
    cases: Annotated[
        Path, typer.Argument(help="cases.parquet with truth and expectations.", **EXISTING_FILE)
    ],
    predictions: Annotated[
        Path, typer.Argument(help="Predictions parquet (case_id, pred_*).", **EXISTING_FILE)
    ],
    by: Annotated[str, typer.Option(help="Comma-separated breakdown columns.")] = "field",
    slices: Annotated[
        str | None, typer.Option(help="Also print the slice table for this field (e.g. town).")
    ] = None,
    allow_partial: Annotated[
        bool, typer.Option("--allow-partial", help="Score cases without a prediction as blank.")
    ] = False,
) -> None:
    """Precision, false fills, guesses, recall and abstention, with 95% Wilson intervals."""
    import pandas as pd

    from ph_address.eval.metrics import FIELDS, outcomes, summarize
    from ph_address.eval.slices import slice_table

    with _input_errors():
        frame, _ = _read_cases(cases)
        table = outcomes(frame, _read_predictions(predictions, frame), _provinces(), allow_partial)
        columns = [col.strip() for col in by.split(",") if col.strip()]
        unknown = [col for col in columns if col not in table.columns]
        if unknown:
            raise InputError(
                f"--by can't use {', '.join(unknown)}; choose from "
                f"{', '.join(table.columns.drop(['case_id', 'outcome']))}"
            )
        if slices and slices not in FIELDS:
            raise InputError(f"--slices must be one of {', '.join(FIELDS)}")
        summary = summarize(table, by=columns)
    with pd.option_context(
        "display.width", 200, "display.max_columns", 20, "display.max_rows", 500
    ):
        typer.echo(summary.to_string(index=False))
        if slices:
            sliced = slice_table(frame, table, field=slices)
            sliced = sliced[sliced["metric"].isin(["False-fill rate", "Recall", "Guess rate"])]
            wide = sliced.pivot_table(
                index=["dimension", "value"], columns="metric", values="rate"
            ).round(3)
            typer.echo(
                f"\nSlices for {slices} (95% intervals unadjusted, descriptive only):\n"
                f"{wide.to_string()}"
            )


@app.command()
def compare(
    cases: Annotated[
        Path, typer.Argument(help="cases.parquet with truth and expectations.", **EXISTING_FILE)
    ],
    predictions_a: Annotated[
        Path, typer.Argument(help="Predictions of resolver A.", **EXISTING_FILE)
    ],
    predictions_b: Annotated[
        Path, typer.Argument(help="Predictions of resolver B.", **EXISTING_FILE)
    ],
) -> None:
    """Paired McNemar comparison of two resolvers on the same cases, Holm-adjusted."""
    import pandas as pd

    from ph_address.eval.compare import paired_comparison
    from ph_address.eval.metrics import outcomes

    with _input_errors():
        frame, _ = _read_cases(cases)
        provinces = _provinces()
        result = paired_comparison(
            outcomes(frame, _read_predictions(predictions_a, frame), provinces),
            outcomes(frame, _read_predictions(predictions_b, frame), provinces),
        )
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        typer.echo(result.to_string(index=False))


@app.command()
def gate(
    cases: Annotated[
        Path,
        typer.Argument(help="cases.parquet (its manifest.json sits next to it).", **EXISTING_FILE),
    ],
    predictions: Annotated[Path, typer.Argument(help="Predictions parquet.", **EXISTING_FILE)],
    baseline: Annotated[Path, typer.Option(help="Baseline JSON.")] = Path(
        "benchmarks/b0_dev.json"
    ),
    record: Annotated[
        bool, typer.Option("--record", help="Write this run as the baseline.")
    ] = False,
    check_targets: Annotated[
        bool, typer.Option("--targets", help="Also require the release targets.")
    ] = False,
) -> None:
    """Fail if this run is worse than the recorded baseline, case by case (exit 1)."""
    from ph_address.eval import gate as gating
    from ph_address.eval.metrics import outcomes

    with _input_errors():
        frame, manifest = _read_cases(cases)
        suite = manifest["suite"]
        table = outcomes(frame, _read_predictions(predictions, frame), _provinces())
        if record:
            path = gating.record(baseline, suite, frame, table, manifest)
            typer.echo(f"Recorded {suite} (seed {manifest.get('seed')}) -> {path}")
            return
        if not baseline.exists():
            raise InputError(f"{baseline} doesn't exist; record one with --record")
        findings = gating.check(baseline, suite, frame, table, manifest)
    if check_targets:
        findings += gating.targets(gating.run_metrics(table))
    for finding in findings:
        typer.echo(f"FAIL {suite} {finding.key}: {finding.message}")
    if findings:
        raise typer.Exit(code=1)
    typer.echo(f"PASS {suite}: no field has more new errors than fixes against {baseline}")


if __name__ == "__main__":
    app()
