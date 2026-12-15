"""Command line: `ph-address synth | baseline | evaluate`."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import pandas as pd
import typer

from ph_address import __version__

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Philippine address intelligence: synthetic benchmark and resolvers.",
)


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
    cases, manifest = generate(n, seed, suite, settings)
    manifest["holdout"] = seed == HOLDOUT_SEED
    folder = save(cases, manifest, out)
    typer.echo(f"{len(cases):,} {suite} cases -> {folder} (PSGC {manifest['psgc_edition']})")


@app.command()
def baseline(
    cases: Annotated[Path, typer.Argument(help="cases.parquet from `synth`.")],
    out: Annotated[Path, typer.Option(help="Predictions parquet.")],
) -> None:
    """Run the B0 exact-match baseline."""
    from ph_address.baselines.exact import ExactResolver

    frame = pd.read_parquet(cases)
    predictions = ExactResolver().resolve_frame(frame)
    out.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_parquet(out, index=False)
    typer.echo(f"{len(predictions):,} predictions -> {out}")


@app.command()
def evaluate(
    cases: Annotated[Path, typer.Argument(help="cases.parquet with truth and expectations.")],
    predictions: Annotated[Path, typer.Argument(help="Predictions parquet (case_id, pred_*).")],
    by: Annotated[str, typer.Option(help="Comma-separated breakdown columns.")] = "field",
    slices: Annotated[
        str | None, typer.Option(help="Also print the slice table for this field (e.g. town).")
    ] = None,
) -> None:
    """Precision, false fills, guesses, recall and abstention, with 95% Wilson intervals."""
    from ph_address.eval.metrics import outcomes, summarize
    from ph_address.eval.slices import slice_table

    frame = pd.read_parquet(cases)
    table = outcomes(frame, pd.read_parquet(predictions))
    summary = summarize(table, by=[col.strip() for col in by.split(",") if col.strip()])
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
            typer.echo(f"\nSlices for {slices}:\n{wide.to_string()}")


@app.command()
def compare(
    cases: Annotated[Path, typer.Argument(help="cases.parquet with truth and expectations.")],
    predictions_a: Annotated[Path, typer.Argument(help="Predictions of resolver A.")],
    predictions_b: Annotated[Path, typer.Argument(help="Predictions of resolver B.")],
) -> None:
    """Paired McNemar comparison of two resolvers on the same cases, Holm-adjusted."""
    from ph_address.eval.compare import paired_comparison
    from ph_address.eval.metrics import outcomes

    frame = pd.read_parquet(cases)
    result = paired_comparison(
        outcomes(frame, pd.read_parquet(predictions_a)),
        outcomes(frame, pd.read_parquet(predictions_b)),
    )
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        typer.echo(result.to_string(index=False))


@app.command()
def gate(  # noqa: PLR0917
    cases: Annotated[
        Path, typer.Argument(help="cases.parquet (its manifest.json must sit next to it).")
    ],
    predictions: Annotated[Path, typer.Argument(help="Predictions parquet.")],
    baseline: Annotated[Path, typer.Option(help="Baseline JSON.")] = Path("benchmarks/b0.json"),
    record: Annotated[
        bool, typer.Option("--record", help="Write this run as the baseline.")
    ] = False,
    check_targets: Annotated[
        bool, typer.Option("--targets", help="Also require the release targets.")
    ] = False,
    tolerance: Annotated[float, typer.Option(help="Allowed worsening per metric.")] = 0.005,
) -> None:
    """Fail if this run is worse than the recorded baseline (and, with --targets, the targets)."""
    import json

    from ph_address.eval import gate as gating

    manifest = json.loads((cases.parent / "manifest.json").read_text(encoding="utf-8"))
    suite = manifest["suite"]
    metrics = gating.run_metrics(pd.read_parquet(cases), pd.read_parquet(predictions))
    if record:
        typer.echo(f"Recorded {suite} -> {gating.record(baseline, suite, metrics, manifest)}")
        return
    findings = gating.check(baseline, suite, metrics, manifest, tolerance)
    if check_targets:
        findings += gating.targets(metrics)
    for finding in findings:
        typer.echo(f"FAIL {suite} {finding.key}: {finding.message}")
    if findings:
        raise typer.Exit(code=1)
    typer.echo(f"PASS {suite}: no metric worse than {baseline} by more than {tolerance:.1%}")


if __name__ == "__main__":
    app()
