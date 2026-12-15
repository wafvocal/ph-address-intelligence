"""Benchmark gate: fail a run that is worse than a recorded baseline.

`record` writes a run's metrics to a JSON baseline (one entry per suite). `check` compares a new
run against it: an error rate (false-fill, guess) may not rise, and precision or recall may not
fall, by more than `tolerance`. `targets` checks the release targets from docs/EVALUATION.md on
the upper Wilson bound; it is separate because the baseline resolver doesn't meet them yet.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from ph_address.eval.aggregate import metric_table
from ph_address.eval.metrics import outcomes

LOWER_IS_BETTER = {"False-fill rate", "Guess rate"}
TOLERANCE = 0.005  # half a percentage point
TARGETS = {("town", "False-fill rate"): 0.02, ("town", "Guess rate"): 0.02}  # upper bound


@dataclass(frozen=True, slots=True)
class Finding:
    key: str
    baseline: float
    current: float
    message: str


def run_metrics(cases: pd.DataFrame, predictions: pd.DataFrame) -> dict[str, dict[str, Any]]:
    """{'field/metric': {rate, low, high, count, n}} for one suite's cases and predictions."""
    table = metric_table(outcomes(cases, predictions), by=["field"])
    metrics: dict[str, dict[str, Any]] = {}
    for row in table.to_dict("records"):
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


def record(
    path: str | Path, suite: str, metrics: dict[str, dict[str, Any]], manifest: dict[str, Any]
) -> Path:
    """Add or replace one suite's entry in the baseline file."""
    target = Path(path)
    baseline = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    baseline[suite] = {
        "run": {
            key: manifest.get(key)
            for key in ("generator_version", "psgc_edition", "seed", "n", "config_fingerprint")
        },
        "metrics": metrics,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def check(
    path: str | Path,
    suite: str,
    metrics: dict[str, dict[str, Any]],
    manifest: dict[str, Any],
    tolerance: float = TOLERANCE,
) -> list[Finding]:
    """Regressions against the baseline; an empty list means the run passes."""
    baseline = json.loads(Path(path).read_text(encoding="utf-8")).get(suite)
    if baseline is None:
        return [Finding(suite, 0.0, 0.0, f"no baseline recorded for suite {suite!r}")]
    stale = [key for key, value in baseline["run"].items() if manifest.get(key) != value]
    if stale:
        return [
            Finding(
                suite,
                0.0,
                0.0,
                "baseline was recorded on a different run "
                f"({', '.join(stale)} differ); re-record it with --record",
            )
        ]
    findings = []
    for key, old in baseline["metrics"].items():
        new = metrics.get(key)
        if new is None:
            findings.append(Finding(key, old["rate"], float("nan"), "missing in this run"))
            continue
        if new["rate"] is None or old["rate"] is None:
            continue
        metric = key.split("/", 1)[1]
        worse = (
            new["rate"] - old["rate"] if metric in LOWER_IS_BETTER else old["rate"] - new["rate"]
        )
        if worse > tolerance:
            findings.append(
                Finding(
                    key,
                    old["rate"],
                    new["rate"],
                    f"worse by {worse:.1%} (tolerance {tolerance:.1%})",
                )
            )
    return findings


def targets(metrics: dict[str, dict[str, Any]]) -> list[Finding]:
    """Release targets missed: an upper Wilson bound at or above its ceiling."""
    findings = []
    for (field, metric), ceiling in TARGETS.items():
        value = metrics.get(f"{field}/{metric}")
        if value is not None and value["high"] is not None and value["high"] >= ceiling:
            findings.append(
                Finding(
                    f"{field}/{metric}",
                    ceiling,
                    value["high"],
                    f"upper bound {value['high']:.1%} is not below {ceiling:.0%}",
                )
            )
    return findings
