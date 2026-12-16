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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from ph_address.eval.aggregate import metric_table
from ph_address.eval.compare import BAD_FILL, RECALLED, mcnemar

CODES = {
    "right": "r",
    "wrong": "w",
    "lucky_guess": "g",
    "missed": "m",
    "acceptable_blank": "a",
    "right_blank": "b",
    "right_empty": "e",
}
OUTCOMES = {code: name for name, code in CODES.items()}
RUN_KEYS = ("generator_version", "psgc_edition", "seed", "n", "config_fingerprint", "holdout")
CEILINGS = {("town", "False-fill rate"): 0.02, ("town", "Guess rate"): 0.02}  # upper bound
FLOORS = {("town", "Recall"): 0.70}  # lower bound, so abstaining on everything can't pass


@dataclass(frozen=True, slots=True)
class Finding:
    key: str
    message: str


class StaleBaselineError(ValueError):
    """The baseline was recorded on different data, so a comparison would mean nothing."""


def cases_fingerprint(cases: pd.DataFrame) -> str:
    """Hash of every case's id, truth and expectations: it changes whenever a label changes."""
    labels = sorted(col for col in cases.columns if col.startswith(("truth_", "expect_")))
    columns = ["case_id", *labels]
    frame = cases[columns].astype(str).sort_values("case_id")
    # a fixed line ending: the default is os.linesep, which made Windows and Linux hashes differ
    csv = frame.to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(csv.encode()).hexdigest()[:16]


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
    baseline = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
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
    target.write_text(json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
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
    baseline = json.loads(Path(path).read_text(encoding="utf-8")).get(suite)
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
        new_bad = sum(
            new in BAD_FILL and old not in BAD_FILL for old, new in zip(before, after, strict=True)
        )
        fixed = sum(
            old in BAD_FILL and new not in BAD_FILL for old, new in zip(before, after, strict=True)
        )
        if new_bad > fixed:
            findings.append(
                Finding(
                    f"{field} bad fills",
                    f"{new_bad} cases became wrong or guessed while {fixed} were fixed "
                    f"(McNemar p={mcnemar(new_bad, fixed):.3g})",
                )
            )
        settled = group["expectation"].eq("fill").tolist()
        new_miss = sum(
            is_settled and old in RECALLED and new not in RECALLED
            for is_settled, old, new in zip(settled, before, after, strict=True)
        )
        new_hit = sum(
            is_settled and new in RECALLED and old not in RECALLED
            for is_settled, old, new in zip(settled, before, after, strict=True)
        )
        if new_miss > new_hit:
            findings.append(
                Finding(
                    f"{field} recall",
                    f"{new_miss} settled cases lost their answer while {new_hit} gained one "
                    f"(McNemar p={mcnemar(new_miss, new_hit):.3g})",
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
