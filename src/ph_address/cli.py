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
) -> None:
    """Precision, false fills, guesses, recall and abstention, with 95% Wilson intervals."""
    from ph_address.eval.metrics import outcomes, summarize

    table = outcomes(pd.read_parquet(cases), pd.read_parquet(predictions))
    summary = summarize(table, by=[col.strip() for col in by.split(",") if col.strip()])
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        typer.echo(summary.to_string(index=False))


if __name__ == "__main__":
    app()
