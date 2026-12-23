"""Report 02's numbers, from the resolvers' predictions in data/gate1 (`make gate1`).

Group comparisons resample whole towns (addresses from one town aren't independent), use a
Bonferroni-adjusted level for the number of groups compared at once, and set each group against
the rest of the population, not against an average that includes it. A group with fewer than
20 towns gets a Wilson interval, marked as too narrow.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from ph_address.eval.aggregate import metric_table
from ph_address.eval.intervals import MIN_CLUSTERS, cluster_bootstrap, wilson
from ph_address.eval.metrics import outcomes

DATA = Path(os.environ.get("PH_GATE1_DIR", "data/gate1"))  # CI points it at a small run
SUITES = ["realistic", "adversarial", "shifted"]
RESOLVERS = {"B0": "b0", "B0\u2032": "b0p", "R1": "r1"}
PRED = ["case_id", "pred_city_code", "pred_barangay_code", "pred_province"]
MANIFEST = json.loads((DATA / "realistic" / "manifest.json").read_text(encoding="utf-8"))

rows, tables = [], {}
for suite in SUITES:
    cases = pd.read_parquet(DATA / suite / "cases.parquet")
    for name, prefix in RESOLVERS.items():
        predictions = pd.read_parquet(DATA / f"{prefix}_{suite}.parquet")
        table = outcomes(cases, predictions[PRED])
        tables[(name, suite)] = (cases, predictions, table)
        for r in metric_table(table, by=["field"]).itertuples():
            rows.append(
                {
                    "resolver": name,
                    "suite": suite,
                    "field": r.field,
                    "metric": r.metric,
                    "rate": r.rate,
                    "low": r.low,
                    "high": r.high,
                    "n": r.n,
                }
            )
M = pd.DataFrame(rows)


def town_metric(resolver: str, suite: str, metric: str) -> float:
    pick = (M.resolver == resolver) & (M.suite == suite) & (M.field == "town")
    return float(M[pick & (M.metric == metric)]["rate"].iloc[0])


def either_coverage(resolver: str, field: str = "barangay") -> list[float]:
    """Per suite, the share of `either` labels (recoverable by inference, mostly misspellings)
    that the resolver fills with the true value. Recall counts `fill` labels only."""
    shares = []
    for suite in SUITES:
        _, _, frame = tables[(resolver, suite)]
        pick = frame[(frame.field == field) & (frame.expectation == "either")]
        shares.append(float(pick.outcome.isin(["right", "right_empty"]).mean()))
    return shares


# R1 on the realistic suite, by group
cases, predictions, table = tables[("R1", "realistic")]
town = table[table.field == "town"].merge(
    cases[["case_id", "truth_region", "truth_city_code", "profile", "content_noise"]], on="case_id"
)
town["region"] = town["truth_region"].map(
    lambda r: r.split("(")[-1].rstrip(")") if "(" in r else r
)
settled = town[town.expectation == "fill"].copy()
settled["hit"] = settled.outcome.isin(["right", "right_empty"])
filled = town[town.outcome.isin(["right", "wrong", "lucky_guess"])].copy()
filled["miss"] = filled.outcome != "right"


def by_group(frame: pd.DataFrame, by: str, event: str) -> pd.DataFrame:
    """Rate of `event` per group, with a town-clustered interval at a Bonferroni-adjusted level,
    and the rate in the rest of the population for comparison."""
    groups = frame.groupby(by)
    level = 1 - 0.05 / max(groups.ngroups, 1)
    out = []
    for value, group in groups:
        rest = frame[frame[by] != value]
        towns = group["truth_city_code"].nunique()
        if towns >= MIN_CLUSTERS and 0 < group[event].sum() < len(group):
            ci = cluster_bootstrap(
                group[event].tolist(), group["truth_city_code"].tolist(), level=level
            )
            method = "town bootstrap"
        else:
            ci = wilson(int(group[event].sum()), len(group))
            method = (
                "Wilson" if towns >= MIN_CLUSTERS else f"Wilson ({towns} towns: too few to test)"
            )
        out.append(
            {
                by: value,
                "rate": ci.estimate,
                "low": ci.low,
                "high": ci.high,
                "n": len(group),
                "towns": towns,
                "rest": float(rest[event].mean()),
                "method": method,
            }
        )
    result = pd.DataFrame(out)
    apart = (result["high"] < result["rest"]) | (result["low"] > result["rest"])
    result["testable"] = result["towns"] >= MIN_CLUSTERS
    result["differs"] = apart & result["testable"]
    result["untested_gap"] = apart & ~result["testable"]  # a gap too few towns can't confirm
    return result


by_region = by_group(settled, "region", "hit")
by_profile = by_group(settled, "profile", "hit")
noise = settled.assign(noise=settled.content_noise.replace("", "none").str.split("|")).explode(
    "noise"
)
by_noise = by_group(
    noise[noise.groupby("noise")["noise"].transform("size") >= 200], "noise", "hit"
)
wrong_by_region = by_group(filled, "region", "miss")

evidence = []
for value, group in filled.merge(predictions[["case_id", "evidence"]], on="case_id").groupby(
    "evidence"
):
    w = wilson(int((group.outcome == "right").sum()), len(group))
    evidence.append(
        {
            "evidence": value,
            "fills": len(group),
            "precision": w.estimate,
            "low": w.low,
            "high": w.high,
        }
    )
evidence = pd.DataFrame(evidence)
