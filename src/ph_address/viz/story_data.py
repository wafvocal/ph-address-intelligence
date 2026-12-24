"""Every number in the technical report (main.ipynb), read from committed files only.

The report's text and its figures both call `load()`, so a sentence cannot quote a number the
figures do not show. Sources, all committed: benchmarks/holdout_detail.json (the v1.1.0
hold-out run, scripts/report_aggregates.py), benchmarks/eda_sources.json (scripts/eda_sources.py),
benchmarks/outside_baselines.json, benchmarks/gold_set*/labels.csv, the switch measurements in
ph_address/data/switch_effects.json, and the pinned PSGC gazetteer.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ph_address.eval.intervals import wilson
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.reference.homonyms import load_homonym_index
from ph_address.viz.plotly_theme import NAMES

ROOT = Path(__file__).resolve().parents[3]
SUITES = ("realistic", "adversarial", "shifted")
RESOLVERS = ("B0", "B0p", "R1")
GOLD_SEED = 20261223  # the seed of the published posterior (scripts/score_gold.py)


@dataclass
class Gold:
    """One hand-labeled gold set, scored as scripts/score_gold.py scores it."""

    items: int
    known: int
    filled: int
    wrong: int
    weighted_wrong: float
    weighted_recall: float
    low: float
    median: float
    high: float
    above_target: float


@dataclass
class Numbers:
    psgc: dict[str, int] = field(default_factory=dict)
    sources: dict[str, Any] = field(default_factory=dict)
    holdout: dict[str, Any] = field(default_factory=dict)
    outside: dict[str, Any] = field(default_factory=dict)
    switches: dict[str, Any] = field(default_factory=dict)
    gold: dict[int, Gold] = field(default_factory=dict)

    def town(self, resolver: str, suite: str) -> dict[str, int]:
        return dict(self.holdout["suites"][suite]["resolvers"][resolver]["town"])

    def metric(self, resolver: str, suite: str, name: str) -> dict[str, float]:
        rows = self.holdout["suites"][suite]["resolvers"][resolver]["metrics"]
        return next(r for r in rows if r["metric"] == name)

    def per_thousand(self, resolver: str, suite: str) -> float:
        t = self.town(resolver, suite)
        return 1000 * t["wrong"] / t["filled"]

    def coverage(self, resolver: str, suite: str) -> float:
        t = self.town(resolver, suite)
        return t["fill_hits"] / t["fill_cases"]

    def guess(self, resolver: str, suite: str) -> float:
        t = self.town(resolver, suite)
        return t["guessed"] / t["abstain_cases"]

    def realistic_r1(self) -> dict[str, Any]:
        return dict(self.holdout["suites"]["realistic"]["resolvers"]["R1"])


def _read_json(relative: str) -> Any:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def _gold(path: Path, prior: float = 0.5, draws: int = 200_000) -> Gold:
    """Pool-weighted wrong-fill rate with a stratified Jeffreys posterior."""
    with path.open(encoding="utf-8") as handle:
        items = list(csv.DictReader(handle))
    known = [r for r in items if r["true_town_code"]]
    filled = [r for r in known if r["r1_town_code"]]
    wrong = [r["r1_town_code"] != r["true_town_code"] for r in filled]
    weights = np.array([float(r["weight"]) for r in filled])
    weighted = float((weights * np.array(wrong)).sum() / weights.sum())
    right = [float(r["weight"]) * (r["r1_town_code"] == r["true_town_code"] != "") for r in known]
    recall = sum(right) / sum(float(r["weight"]) for r in known)
    rng = np.random.default_rng(GOLD_SEED)
    sample = np.zeros(draws)
    total = float(weights.sum())
    for stratum in sorted({r["stratum"] for r in filled}):
        group = [(r, w) for r, w in zip(filled, wrong, strict=True) if r["stratum"] == stratum]
        k = sum(w for _, w in group)
        share = float(sum(float(r["weight"]) for r, _ in group) / total)
        sample += share * rng.beta(k + prior, len(group) - k + prior, size=draws)
    low, median, high = np.percentile(sample, [2.5, 50, 97.5])
    return Gold(
        items=len(items),
        known=len(known),
        filled=len(filled),
        wrong=int(sum(wrong)),
        weighted_wrong=weighted,
        weighted_recall=recall,
        low=float(low),
        median=float(median),
        high=float(high),
        above_target=float((sample > 0.02).mean()),
    )


def _psgc() -> dict[str, int]:
    gaz, homonyms = load_gazetteer(), load_homonym_index()
    shared_barangays = sum(
        1 for group in gaz.barangays_by_key.values() if len({b.town_code for b in group}) > 1
    )
    return {
        "regions": len(gaz.regions),
        "provinces": len(gaz.provinces),
        "towns": len(gaz.towns),
        "barangays": len(gaz.barangays),
        "towns_sharing_a_name": len(homonyms.shared_town_names),
        "towns_named_like_own_province": len(homonyms.tautonyms),
        "towns_named_like_other_province": len(homonyms.town_named_like_other_province),
        "barangay_names_in_several_towns": shared_barangays,
    }


def load() -> Numbers:
    """Read every committed result the report uses."""
    return Numbers(
        psgc=_psgc(),
        sources=_read_json("benchmarks/eda_sources.json")["sources"],
        holdout=_read_json("benchmarks/holdout_detail.json"),
        outside=_read_json("benchmarks/outside_baselines.json"),
        switches=_read_json("src/ph_address/data/switch_effects.json"),
        gold={
            1: _gold(ROOT / "benchmarks" / "gold_set" / "labels.csv"),
            2: _gold(ROOT / "benchmarks" / "gold_set_2" / "labels.csv"),
        },
    )


def interval(count: int, total: int) -> tuple[float, float, float]:
    ci = wilson(count, total)
    return ci.estimate, ci.low, ci.high


__all__ = ["NAMES", "Numbers", "interval", "load"]
