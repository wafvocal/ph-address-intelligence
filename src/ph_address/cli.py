"""Command line: `ph-address synth | ingest | resolve | check | serve | evaluate | gate` and more.

Exit codes: 0 success; 1 the gate found a regression or a missed target; 2 the input is
invalid (a missing or unreadable file, predictions that break the contract or don't record
their cases, a stale baseline); 3 an unexpected error, which is a bug to report. pandas and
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

# the verdict audit ships with the package (ph_address.triage.AUDIT_FILE), so check and serve work
# from any folder; named here without importing triage, which would load pandas
AUDIT_FILE_DEFAULT = Path(__file__).parent / "data" / "verdict_audit.json"

if TYPE_CHECKING:
    import pandas as pd

    from ph_address.eval.contracts import PsgcReference

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="Philippine address intelligence: synthetic benchmark and resolvers.",
)
EXISTING_FILE = {"exists": True, "dir_okay": False, "readable": True}
PROVENANCE_SUFFIX = ".provenance.json"
PROVENANCE_KEY = b"ph_address.provenance"  # Parquet metadata key: travels with the file
REQUIRED_MANIFEST = ("suite", "seed", "n", "generator_version")


class InputError(Exception):
    """Invalid input: reported in one line with exit code 2."""


@contextmanager
def _input_errors() -> Iterator[None]:
    """Turn the expected input errors into a short message and exit code 2."""
    from ph_address.eval.contracts import PredictionError
    from ph_address.eval.gate import BaselineFormatError, StaleBaselineError

    expected = (InputError, PredictionError, StaleBaselineError, BaselineFormatError)
    try:
        yield
    except typer.Exit:  # a deliberate exit code, not an error
        raise
    except (*expected, FileNotFoundError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(code=2) from None
    except Exception as error:  # a bug, not bad input: say so, with its own exit code
        typer.echo(f"unexpected error ({type(error).__name__}): {error}", err=True)
        raise typer.Exit(code=3) from None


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


def _read_parquet(path: Path, what: str) -> pd.DataFrame:
    import pandas as pd

    try:
        return pd.read_parquet(path)
    except (OSError, ValueError) as error:  # pyarrow's ArrowInvalid is a ValueError
        raise InputError(f"{path} can't be read as a {what} file ({error})") from error


def _read_cases(path: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    manifest_path = path.parent / "manifest.json"
    if not manifest_path.exists():
        raise InputError(f"{manifest_path} is missing; cases files come from `ph-address synth`")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except ValueError as error:
        raise InputError(f"{manifest_path} isn't valid JSON ({error})") from error
    lacking = [
        key for key in REQUIRED_MANIFEST if not isinstance(manifest, dict) or key not in manifest
    ]
    if lacking:
        raise InputError(
            f"{manifest_path} lacks {', '.join(lacking)}; is it from `ph-address synth`?"
        )
    frame = _read_parquet(path, "cases")
    if "case_id" not in frame.columns or frame.empty:
        raise InputError(f"{path} has no cases")
    return frame, manifest


def _write_predictions(predictions: pd.DataFrame, path: Path, provenance: dict[str, Any]) -> None:
    """Parquet with its provenance in the file's own metadata, plus a readable copy beside it."""
    import pyarrow as pa  # type: ignore[import-untyped]
    import pyarrow.parquet as pq  # type: ignore[import-untyped]

    table = pa.Table.from_pandas(predictions, preserve_index=False)
    metadata = {**(table.schema.metadata or {}), PROVENANCE_KEY: json.dumps(provenance).encode()}
    pq.write_table(table.replace_schema_metadata(metadata), path)
    path.with_name(path.name + PROVENANCE_SUFFIX).write_text(
        json.dumps(provenance, indent=2) + "\n", encoding="utf-8"
    )


def _read_predictions(path: Path, cases: pd.DataFrame, unchecked: bool = False) -> pd.DataFrame:
    """Predictions, refused when they were made for other cases or don't say which cases they
    were made for (unless `unchecked`, for another tool's output)."""
    import pyarrow.parquet as pq

    from ph_address.eval.gate import cases_fingerprint

    predictions = _read_parquet(path, "predictions")
    metadata = pq.read_schema(path).metadata or {}
    made_for = (
        json.loads(metadata[PROVENANCE_KEY]).get("cases") if PROVENANCE_KEY in metadata else None
    )
    if made_for is None:
        if not unchecked:
            raise InputError(
                f"{path} doesn't record which cases it was made for; the resolvers in this "
                "package always do. For another tool's predictions, pass --unchecked"
            )
        typer.echo(f"warning: {path} isn't checked against the cases", err=True)
    elif made_for != cases_fingerprint(cases):
        raise InputError(f"{path} was made for other cases; run the resolver again on these cases")
    return predictions


def _reference() -> PsgcReference:
    from ph_address.eval.contracts import PsgcReference
    from ph_address.reference.gazetteer import load_gazetteer

    return PsgcReference.from_gazetteer(load_gazetteer())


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
def ingest(
    source: Annotated[
        Path,
        typer.Argument(help="CSV, TSV, TXT, XLSX, Parquet, JSON or JSONL file.", **EXISTING_FILE),
    ],
    out: Annotated[Path, typer.Option(help="Output folder.")],
    column: Annotated[str, typer.Option(help="The free-text address column.")] = "address",
    encoding: Annotated[
        str | None, typer.Option(help="CSV encoding, if detection gets it wrong.")
    ] = None,
) -> None:
    """Read an address file as text; rows that can't be an address go to quarantine.csv."""
    from ph_address.io import IngestError, read_addresses, write_ingested

    with _input_errors():
        try:
            ingested = read_addresses(source, column, encoding)
        except IngestError as error:
            raise InputError(str(error)) from error
        folder = write_ingested(ingested, out)
    typer.echo(
        f"{len(ingested.records):,} records, {len(ingested.quarantine):,} quarantined -> {folder}"
    )
    for warning in ingested.warnings:
        typer.echo(f"warning: {warning}", err=True)


@app.command("fetch-philhealth")
def fetch_philhealth(
    out: Annotated[Path, typer.Option(help="Output folder.")] = Path("data/real/philhealth"),
) -> None:
    """Fetch PhilHealth's facility lists (checksummed) and extract the address columns."""
    from ph_address.reference.gazetteer import load_gazetteer
    from ph_address.sources import philhealth

    with _input_errors():
        try:
            paths = philhealth.fetch()
        except philhealth.SourceError as error:
            raise InputError(str(error)) from error
        try:
            extracted = philhealth.extract(paths, load_gazetteer())
        except ImportError as error:
            raise InputError(
                "reading the PDFs needs pdfplumber: install the `sources` extra"
            ) from error
        except philhealth.SourceError as error:
            raise InputError(str(error)) from error
        folder = philhealth.write(extracted, out)
    typer.echo(f"{len(extracted.rows):,} addresses -> {folder}")
    for reason, count in extracted.dropped.items():
        typer.echo(f"dropped {count:,}: {reason}")
    if extracted.unmatched_headings:
        typer.echo(f"headings not matched to a PSGC province: {extracted.unmatched_headings}")


@app.command()
def baseline(
    cases: Annotated[Path, typer.Argument(help="cases.parquet from `synth`.", **EXISTING_FILE)],
    out: Annotated[Path, typer.Option(help="Predictions parquet.")],
    without_province_flaw: Annotated[
        bool,
        typer.Option(
            "--prime", help="B0': skip the part read as the province when finding the town."
        ),
    ] = False,
    method: Annotated[
        str,
        typer.Option(
            help="exact (B0, B0'), fuzzy (B1, RapidFuzz) or psgc (B2, the psgc package's parser)."
        ),
    ] = "exact",
) -> None:
    """Run a baseline: B0 exact match (B0' with --prime), B1 fuzzy matching, or B2 psgc."""
    from ph_address.baselines.exact import ExactResolver
    from ph_address.baselines.outside import METHODS
    from ph_address.eval.gate import cases_fingerprint

    if method != "exact" and method not in METHODS:
        raise typer.BadParameter(f"unknown method {method!r}", param_hint="--method")
    with _input_errors():
        frame, manifest = _read_cases(cases)
        resolver = (
            ExactResolver(skip_province_part=without_province_flaw)
            if method == "exact"
            else METHODS[method]()
        )
        predictions = resolver.resolve_frame(frame)
        out.parent.mkdir(parents=True, exist_ok=True)
        provenance = {
            "resolver": resolver.name,
            "package_version": __version__,
            "cases": cases_fingerprint(frame),
            **{
                key: manifest.get(key)
                for key in ("suite", "seed", "n", "generator_version", "oracle_version")
            },
        }
        _write_predictions(predictions, out, provenance)
    typer.echo(f"{len(predictions):,} predictions -> {out}")


@app.command()
def check(  # noqa: PLR0917
    rows: Annotated[
        Path,
        typer.Argument(help="Parquet or CSV with an address and a typed town.", **EXISTING_FILE),
    ],
    out: Annotated[Path, typer.Option(help="Verdicts parquet, one row per input row.")],
    address: Annotated[str, typer.Option(help="Column with the address.")] = "text",
    typed: Annotated[str, typer.Option(help="Column with the town typed by hand.")] = "staff_town",
    typed_barangay: Annotated[
        str | None, typer.Option(help="Column with the barangay typed by hand, if any.")
    ] = None,
    typed_province: Annotated[
        str | None, typer.Option(help="Column with the province typed by hand, if any.")
    ] = None,
    consistent_ready: Annotated[
        bool,
        typer.Option(
            help="Call a typed value the address doesn't contradict ready (off by default: it "
            "rests on the typist alone)."
        ),
    ] = False,
    workbook: Annotated[
        Path | None,
        typer.Option(
            help="Also write the verdict workbook (Summary, By place, Ready, Spot check) here."
        ),
    ] = None,
    fill_same_address: Annotated[
        bool,
        typer.Option(
            help="Fill a blank town from rows with the same street line (not verified; off by "
            "default, since it can't be measured)."
        ),
    ] = False,
    audit_file: Annotated[
        Path, typer.Option("--audit", help="Reference audit that decides readiness.")
    ] = AUDIT_FILE_DEFAULT,
) -> None:
    """Check a typed town column against the addresses, and triage each row.

    With --typed-barangay or --typed-province, those columns are checked too, each part gets
    its own verdict and group, and a row takes the group of its worst part.

    Each row gets a verdict (keep, respell, fill, correct, flag) and a group (ready, not
    verified, needs checking, missing). Readiness comes from the reference audit, never from
    this file. When the file has the true town (a synthetic run), its own audit is printed as
    a check; it doesn't change the groups.
    """
    import pandas as pd

    from ph_address.triage import audit, load_cleared, review_queue, triage
    from ph_address.verdicts import TownChecker

    with _input_errors():
        if not audit_file.exists():
            raise InputError(f"{audit_file} is missing; rebuild it with `make audit-verdicts`")
        if rows.suffix.lower() == ".csv":
            frame = pd.read_csv(rows, dtype=str, keep_default_na=False)
        else:
            frame = _read_parquet(rows, "rows")
        wanted = [address, typed, *(c for c in (typed_barangay, typed_province) if c)]
        missing = [column for column in wanted if column not in frame.columns]
        if missing:
            raise InputError(f"{rows} has no column {', '.join(map(repr, missing))}")
        frame = frame.reset_index(drop=True)
        per_part = [
            name
            for name, on in (
                ("--consistent-ready", consistent_ready),
                ("--fill-same-address", fill_same_address),
                ("--workbook", workbook is not None),
            )
            if on
        ]
        if per_part and not (typed_barangay or typed_province):
            raise InputError(f"{', '.join(per_part)} needs --typed-barangay or --typed-province")
        if typed_barangay or typed_province:
            from ph_address.triage import load_cleared_parts, triage_parts
            from ph_address.verdicts import RecordChecker

            columns = {"town": typed, "barangay": typed_barangay, "province": typed_province}
            used = {part: column for part, column in columns.items() if column}
            checker = RecordChecker()
            checked = checker.check_frame(frame, address=address, **used)
            if fill_same_address:
                from ph_address.consistency import apply_same_address

                checked = apply_same_address(checked, frame[address], frame[typed], checker)
            groups = triage_parts(
                checked,
                frame[address],
                {part: frame[column] for part, column in used.items()},
                load_cleared_parts(audit_file),
                consistent_ready=consistent_ready,
            )
            checked = checked.join(groups)
            from ph_address.consistency import disagreements

            def one_town(value: str) -> str | None:
                towns = checker.towns.typed_towns(value)
                return checker.towns.official.get(towns[0].code) if len(towns) == 1 else None

            checked["same-address note"] = disagreements(frame[address], frame[typed], one_town)
        else:
            checked = TownChecker().check_frame(frame, address=address, typed=typed)
            checked["group"] = triage(
                checked, frame[address], frame[typed], load_cleared(audit_file)
            )
        if "case_id" in frame.columns:
            checked.insert(0, "case_id", frame["case_id"].to_numpy())
        out.parent.mkdir(parents=True, exist_ok=True)
        checked.to_parquet(out)
        if workbook is not None:
            if "group" not in checked.columns or "town group" not in checked.columns:
                raise InputError("--workbook needs --typed-barangay or --typed-province")
            from ph_address.workbook import verdict_workbook

            verdict_workbook(checked, frame, workbook)
            typer.echo(f"wrote {workbook}")
    typer.echo(checked["group"].value_counts().to_string())
    queue = review_queue(checked["group"], frame[address])
    typer.echo(f"review queue: {len(queue):,} distinct addresses")
    if "truth_city_code" in frame.columns and "verdict" in checked.columns:
        typer.echo("this file's own audit (a check only; readiness comes from the reference):")
        typer.echo(audit(checked, frame["truth_city_code"]).round(4).to_string())


@app.command("compare-runs")
def compare_runs(
    old: Annotated[
        Path, typer.Argument(help="An earlier results file (CSV or parquet).", **EXISTING_FILE)
    ],
    new: Annotated[
        Path, typer.Argument(help="A later results file of the same rows.", **EXISTING_FILE)
    ],
    out: Annotated[Path, typer.Option(help="CSV with one line per changed value.")],
    key: Annotated[
        str, typer.Option(help="Column that identifies a row in both runs.")
    ] = "record_id",
) -> None:
    """What changed between two runs of the same file: rows changed per column, and each change."""
    import pandas as pd

    from ph_address.dataset import formula_safe
    from ph_address.workbook import change_report

    with _input_errors():
        frames = [
            pd.read_csv(p, dtype=str, keep_default_na=False)
            if p.suffix.lower() == ".csv"
            else _read_parquet(p, "results")
            for p in (old, new)
        ]
        try:
            summary, changes = change_report(frames[0], frames[1], key=key)
        except ValueError as error:
            raise InputError(str(error)) from error
        out.parent.mkdir(parents=True, exist_ok=True)
        formula_safe(changes).to_csv(out, index=False, encoding="utf-8-sig")
    typer.echo(summary.to_string(index=False))
    typer.echo(f"wrote {out}")


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Address to listen on.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port.")] = 8000,
    audit_file: Annotated[
        Path, typer.Option("--audit", help="Reference audit that decides readiness.")
    ] = AUDIT_FILE_DEFAULT,
) -> None:
    """Serve R1 and value checking as a small JSON API (see `ph_address.api`)."""
    from ph_address.api import serve as run

    with _input_errors():
        if not audit_file.exists():
            raise InputError(f"{audit_file} is missing; rebuild it with `make audit-verdicts`")
    run(host, port, audit_file)


@app.command()
def resolve(
    cases: Annotated[Path, typer.Argument(help="cases.parquet from `synth`.", **EXISTING_FILE)],
    out: Annotated[Path, typer.Option(help="Predictions parquet.")],
    permissive: Annotated[
        bool,
        typer.Option(
            "--permissive",
            help="Fill a town named by a lone part with nothing to back it; use only when every "
            "entry is known to end with its town.",
        ),
    ] = False,
    workers: Annotated[
        int, typer.Option(min=1, help="Processes to resolve with (each loads the reference).")
    ] = 1,
) -> None:
    """Run the resolver (R1): fill a field only when the evidence leaves one place."""
    from ph_address.eval.gate import cases_fingerprint
    from ph_address.resolve import Resolver, resolve_parallel

    with _input_errors():
        frame, manifest = _read_cases(cases)
        if workers > 1:
            predictions = resolve_parallel(frame, workers, cautious=not permissive)
        else:
            predictions = Resolver(cautious=not permissive).resolve_frame(frame)
        out.parent.mkdir(parents=True, exist_ok=True)
        provenance = {
            "resolver": Resolver.name,
            "cautious": not permissive,
            "package_version": __version__,
            "cases": cases_fingerprint(frame),
            **{
                key: manifest.get(key)
                for key in ("suite", "seed", "n", "generator_version", "oracle_version")
            },
        }
        _write_predictions(predictions, out, provenance)
    counts = predictions["evidence"].value_counts().to_dict()
    typer.echo(f"{len(predictions):,} predictions -> {out} (evidence: {counts})")


@app.command()
def evaluate(  # noqa: PLR0917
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
    unchecked: Annotated[
        bool,
        typer.Option(
            "--unchecked",
            help="Accept predictions that don't record which cases they were made for "
            "(output of another tool).",
        ),
    ] = False,
) -> None:
    """Precision, false fills, guesses, recall and abstention, with 95% Wilson intervals."""
    import pandas as pd

    from ph_address.eval.metrics import FIELDS, outcomes, summarize
    from ph_address.eval.slices import slice_table

    with _input_errors():
        frame, _ = _read_cases(cases)
        predicted = _read_predictions(predictions, frame, unchecked)
        table = outcomes(frame, predicted, allow_partial=allow_partial, reference=_reference())
        absent = len(set(frame["case_id"].astype(str)) - set(predicted["case_id"].astype(str)))
        if absent:
            typer.echo(
                f"note: {absent:,} cases have no prediction and are scored as blank", err=True
            )
        columns = [col.strip() for col in by.split(",") if col.strip()]
        if not columns:
            raise InputError("--by needs at least one column, e.g. --by field")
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
    unchecked: Annotated[
        bool,
        typer.Option(
            "--unchecked",
            help="Accept predictions that don't record which cases they were made for "
            "(output of another tool).",
        ),
    ] = False,
) -> None:
    """Paired McNemar comparison of two resolvers on the same cases, Holm-adjusted."""
    import pandas as pd

    from ph_address.eval.compare import paired_comparison
    from ph_address.eval.metrics import outcomes

    with _input_errors():
        frame, _ = _read_cases(cases)
        reference = _reference()
        result = paired_comparison(
            outcomes(
                frame, _read_predictions(predictions_a, frame, unchecked), reference=reference
            ),
            outcomes(
                frame, _read_predictions(predictions_b, frame, unchecked), reference=reference
            ),
        )
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        typer.echo(result.to_string(index=False))


@app.command()
def gate(  # noqa: PLR0917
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
    force: Annotated[
        bool,
        typer.Option("--force", help="With --record: record even if the run is worse."),
    ] = False,
    unchecked: Annotated[
        bool,
        typer.Option(
            "--unchecked",
            help="Accept predictions that don't record which cases they were made for "
            "(output of another tool).",
        ),
    ] = False,
) -> None:
    """Fail if this run is worse than the recorded baseline, case by case (exit 1)."""
    from ph_address.eval import gate as gating
    from ph_address.eval.metrics import outcomes

    with _input_errors():
        if record and check_targets:
            raise InputError("--targets checks a run; it can't be combined with --record")
        frame, manifest = _read_cases(cases)
        suite = manifest["suite"]
        predicted = _read_predictions(predictions, frame, unchecked)
        table = outcomes(frame, predicted, reference=_reference())
        if record:
            worse = _worse_than_baseline(gating, baseline, suite, (frame, table, manifest))
            if worse and not force:
                for finding in worse:
                    typer.echo(f"FAIL {suite} {finding.key}: {finding.message}")
                typer.echo(
                    "not recorded: this run is worse than the baseline; pass --force if "
                    "that's intended",
                    err=True,
                )
                raise typer.Exit(code=1)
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
    typer.echo(f"PASS {suite}: no field costs more or guesses more than in {baseline}")


def _worse_than_baseline(
    gating: Any, baseline: Path, suite: str, run: tuple[Any, Any, dict[str, Any]]
) -> list[Any]:
    """Regressions against the recorded baseline; none when there's nothing comparable (no file,
    no entry for the suite, or a baseline from other data, which an intended change replaces)."""
    if not baseline.exists():
        return []
    frame, table, manifest = run
    try:
        findings: list[Any] = gating.check(baseline, suite, frame, table, manifest)
    except gating.StaleBaselineError:
        return []
    return findings


if __name__ == "__main__":
    app()
