"""Benchmark gate: fail a run that is worse than a recorded baseline, case by case.

`record` stores a run's metrics and every case's outcome per field. `check` compares a new run
with it on the same cases: a run fails if it turns more cases into bad fills (wrong or
guessed) than it fixes, or misses more settled cases than it newly answers. Counting cases
keeps the rule's meaning the same for every metric, whatever its denominator.

The baseline is tied to its data by a hash of the cases' ids, truth and expectations, so a
baseline recorded on other data is reported as stale instead of compared.

`targets` checks the release targets from docs/EVALUATION.md; it is separate because the
baseline resolver doesn't meet them.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from ph_address.eval.aggregate import metric_table
from ph_address.eval.compare import BAD_FILL, mcnemar

CODES = {
    "right": "r",
    "wrong": "w",
    "lucky_guess": "g",
    "missed": "m",
    "acceptable_blank": "a",
    "conflict": "x",
    "right_blank": "b",
    "right_empty": "e",
}
OUTCOMES = {code: name for name, code in CODES.items()}
RUN_KEYS = ("generator_version", "psgc_edition", "seed", "n", "config_fingerprint", "holdout")
CEILINGS = {("town", "False-fill rate"): 0.02, ("town", "Guess rate"): 0.02}  # upper bound
FLOORS = {("town", "Recall"): 0.70}
COST_WRONG = 49  # a wrong value against a blank's one manual lookup (docs/EVALUATION.md)
OUTCOME_COST = {
    "wrong": COST_WRONG,
    "missed": 1,  # blank where the text settled the value: a lookup
    "acceptable_blank": 1,  # blank where a value could be inferred: also a lookup
    "lucky_guess": 0,  # right value, though unsupported: the guesses rule covers it
    "right": 0,
    "right_blank": 0,
    "right_empty": 0,
    "conflict": 0,  # the same whatever the resolver does
}  # lower bound, so abstaining on everything can't pass


@dataclass(frozen=True, slots=True)
class Finding:
    key: str
    message: str


class BaselineFormatError(ValueError):
    """A baseline file that can't be read, or isn't in the current format."""


def read_baseline(path: Path) -> dict[str, Any]:
    try:
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise BaselineFormatError(f"{path} can't be read as a baseline ({error})") from error
    entries_ok = isinstance(data, dict) and all(
        isinstance(entry, dict) and {"run", "outcomes"} <= entry.keys() for entry in data.values()
    )
    if not entries_ok:
        raise BaselineFormatError(
            f"{path} isn't a baseline in the current format; record it again with --record"
        )
    return data


class StaleBaselineError(ValueError):
    """The baseline was recorded on different data, so a comparison would mean nothing."""


def cases_fingerprint(cases: pd.DataFrame) -> str:
    """Hash of every case's id, suite, text, truth and expectations: it changes whenever the
    data or a label changes. Values are written out explicitly (a missing one as null), so
    the hash doesn't depend on the pandas version, the platform or the line ending."""
    labels = sorted(col for col in cases.columns if col.startswith(("truth_", "expect_")))
    columns = [col for col in ("case_id", "suite", "text") if col in cases.columns] + labels
    frame = cases[columns].sort_values("case_id")
    rows = [
        [None if _is_missing(value) else str(value) for value in row]
        for row in frame.itertuples(index=False, name=None)
    ]
    payload = json.dumps([columns, rows], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _is_missing(value: object) -> bool:
    return value is None or value is pd.NA or (isinstance(value, float) and math.isnan(value))


def run_block(cases: pd.DataFrame, manifest: dict[str, Any]) -> dict[str, Any]:
    """What a baseline must match: the generator settings and a hash of the cases."""
    if manifest.get("n") != len(cases):
        raise StaleBaselineError(
            f"the manifest says n={manifest.get('n')} but the cases file has {len(cases)} "
            "rows, so it belongs to other data"
        )
    return {
        **{key: manifest.get(key) for key in RUN_KEYS},
        "zip_index": manifest.get("zip_index"),
        "cases": cases_fingerprint(cases),
    }


def run_metrics(table: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """{'field/metric': {rate, low, high, count, n}} from an outcomes table."""
    metrics: dict[str, dict[str, Any]] = {}
    for row in metric_table(table, by=["field"]).to_dict("records"):
        values = {name: _finite(row[name]) for name in ("rate", "low", "high")}
        metrics[f"{row['field']}/{row['metric']}"] = {
            **values,
            "count": int(row["count"]),
            "n": int(row["n"]),
        }
    return metrics


def _finite(value: Any) -> float | None:
    """A float, or None where the rate is undefined (no cases): JSON has no NaN."""
    number = float(value)
    return None if math.isnan(number) else number


def _ordered(table: pd.DataFrame) -> pd.DataFrame:
    return table.sort_values(["field", "case_id"], kind="stable")


def _encoded(table: pd.DataFrame) -> dict[str, str]:
    """Per field, every case's outcome as one character, in case_id order."""
    return {
        str(field): "".join(CODES[outcome] for outcome in group["outcome"])
        for field, group in _ordered(table).groupby("field", sort=True)
    }


def record(
    path: str | Path,
    suite: str,
    cases: pd.DataFrame,
    table: pd.DataFrame,
    manifest: dict[str, Any],
) -> Path:
    """Add or replace one suite's entry in the baseline file."""
    target = Path(path)
    baseline = read_baseline(target) if target.exists() else {}
    baseline[suite] = {
        "run": run_block(cases, manifest),
        # where the numbers came from; recorded for reproducing them, never compared
        "provenance": {
            key: manifest.get(key) for key in ("git_commit", "git_dirty", "package_version")
        },
        "metrics": run_metrics(table),
        "outcomes": _encoded(table),
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    # write a sibling file and swap it in, so an interrupted write never leaves a broken file
    partial = target.with_name(target.name + ".partial")
    partial.write_text(json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(partial, target)
    return target


def check(
    path: str | Path,
    suite: str,
    cases: pd.DataFrame,
    table: pd.DataFrame,
    manifest: dict[str, Any],
) -> list[Finding]:
    """Regressions against the baseline; an empty list means the run passes.

    Raises StaleBaselineError when the baseline was recorded on different data.
    """
    baseline = read_baseline(Path(path)).get(suite)
    if baseline is None:
        raise StaleBaselineError(f"no baseline is recorded for suite {suite!r}")
    current = run_block(cases, manifest)
    differ = [key for key in current if baseline["run"].get(key) != current[key]]
    if differ:
        raise StaleBaselineError(
            f"the {suite!r} baseline was recorded on other data ({', '.join(differ)} differ); "
            "re-record it after an intended change"
        )
    findings = []
    for key, group in _ordered(table).groupby("field", sort=True):
        field = str(key)
        before = [OUTCOMES[code] for code in baseline["outcomes"].get(field, "")]
        after = group["outcome"].tolist()
        if len(before) != len(after):
            findings.append(Finding(field, "the baseline scored a different number of cases"))
            continue
        findings += _field_findings(field, before, after, group["expectation"].tolist())
    return findings


def _field_findings(
    field: str, before: list[str], after: list[str], expectations: list[str]
) -> list[Finding]:
    """Two rules per field, so that no trade between kinds of error can hide a regression:

    1. Cost: every outcome is priced by the project's cost model (a wrong value 49, a blank
       where a value was possible 1, see docs/EVALUATION.md) and the total may not rise. A
       lucky guess that turns wrong, or guesses traded for wrong fills, raise it; turning
       wrong fills into blanks lowers it even if a few right answers are lost.
    2. Guesses: fills on cases the text doesn't settle may not rise, even when they're right,
       because guessing is the behavior the project exists to stop.
    """
    pairs = list(zip(before, after, strict=True))
    findings = []
    cost_before = sum(OUTCOME_COST[old] for old, _ in pairs)
    cost_after = sum(OUTCOME_COST[new] for _, new in pairs)
    if cost_after > cost_before:
        more_wrong = sum(new == "wrong" for _, new in pairs) - sum(
            old == "wrong" for old, _ in pairs
        )
        new_bad = sum(new in BAD_FILL and old not in BAD_FILL for old, new in pairs)
        fixed = sum(old in BAD_FILL and new not in BAD_FILL for old, new in pairs)
        findings.append(
            Finding(
                f"{field} cost",
                f"cost rose from {cost_before:,} to {cost_after:,} (a wrong value costs "
                f"{COST_WRONG}, a blank 1); {more_wrong:+,} wrong values; {new_bad} cases "
                f"became bad fills while {fixed} were fixed "
                f"(McNemar p={mcnemar(new_bad, fixed):.3g})",
            )
        )
    guessed = [
        (old in BAD_FILL, new in BAD_FILL)
        for (old, new), expectation in zip(pairs, expectations, strict=True)
        if expectation == "abstain"
    ]
    new_guesses = sum(new and not old for old, new in guessed)
    dropped = sum(old and not new for old, new in guessed)
    if new_guesses > dropped:
        findings.append(
            Finding(
                f"{field} guesses",
                f"{new_guesses} unsettled cases got a value while {dropped} lost one "
                f"(McNemar p={mcnemar(new_guesses, dropped):.3g})",
            )
        )
    return findings


def targets(metrics: dict[str, dict[str, Any]]) -> list[Finding]:
    """Release targets missed. An undefined rate (nothing filled) counts as missed."""
    findings = []
    for (field, metric), ceiling in CEILINGS.items():
        high = metrics.get(f"{field}/{metric}", {}).get("high")
        if high is None or high >= ceiling:
            shown = "undefined" if high is None else f"{high:.1%}"
            findings.append(
                Finding(f"{field}/{metric}", f"upper bound {shown} is not below {ceiling:.0%}")
            )
    for (field, metric), floor in FLOORS.items():
        low = metrics.get(f"{field}/{metric}", {}).get("low")
        if low is None or low < floor:
            shown = "undefined" if low is None else f"{low:.1%}"
            findings.append(
                Finding(f"{field}/{metric}", f"lower bound {shown} is below the {floor:.0%} floor")
            )
    return findings
