"""Aggregate tables from the stored release hold-out run, for the technical report (main.ipynb).

Reads the predictions that `make release` wrote to data/holdout (no new hold-out run: the files
are read, not regenerated) and writes benchmarks/holdout_detail.json: counts only, so the report
runs from a clean clone. Each town outcome is one of right, wrong, lucky_guess (a correct town
filled where the text did not settle it), right_empty and missed (see ph_address.eval.metrics).

    uv run python scripts/report_aggregates.py
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path

import pandas as pd

from ph_address.eval.aggregate import metric_table
from ph_address.eval.metrics import outcomes
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.reference.homonyms import load_homonym_index
from ph_address.text import key

# the release writes data/holdout; CI points both at a small run as a smoke test
DATA = Path(os.environ.get("PH_HOLDOUT_DIR", "data/holdout"))
OUT = Path(os.environ.get("PH_AGGREGATES_OUT", "benchmarks/holdout_detail.json"))
SUITES = ("realistic", "adversarial", "shifted")
FIELDS = ("town", "barangay", "province")
RESOLVERS = {"B0": "b0", "B0p": "b0p", "R1": "r1"}
INFO = ["case_id", "truth_city_code", "truth_province", "truth_region", "profile", "content_noise"]
PRED = ["case_id", "pred_city_code", "pred_barangay_code", "pred_province"]
FILLED = ("right", "wrong", "lucky_guess")

# The generator's noise operators (kinds of damage), in plain words for the report's figures
NOISE = {
    "none": "No damage added",
    "typo_barangay": "Typo in the barangay",
    "saint_abbreviation": "STA. or STO. for Santa, Santo",
    "drop_province": "Province left out",
    "typo_town": "Typo in the town",
    "drop_town": "Town left out",
    "numeral_digits": "Roman numeral as digits",
    "reduplication_variant": "Doubled name spelled two ways",
    "wrong_metro_manila": "Metro Manila added wrongly",
    "numeral_ocr": "Numeral misread by a scanner",
    "town_short_form": "City short form (QC, GENSAN)",
    "repeated_part": "Town written twice",
    "old_address": "An old address in the same cell",
    "wrong_zip": "ZIP of another town",
    "placeholder": "Placeholder text",
}


def counts(frame: pd.DataFrame, by: str | None = None) -> list[dict] | dict:
    """Outcome counts of town fields, overall or per group."""

    def one(group: pd.DataFrame) -> dict:
        fill = group[group.expectation == "fill"]
        abstain = group[group.expectation == "abstain"]
        return {
            "cases": len(group),
            "fill_cases": len(fill),
            "fill_hits": int(fill.outcome.isin(["right", "right_empty"]).sum()),
            "filled": int(group.outcome.isin(FILLED).sum()),
            "wrong": int((group.outcome == "wrong").sum()),
            "lucky_guess": int((group.outcome == "lucky_guess").sum()),
            "abstain_cases": len(abstain),
            "guessed": int(abstain.outcome.isin(["wrong", "lucky_guess"]).sum()),
        }

    if by is None:
        return one(frame)
    return [{by: str(value), **one(group)} for value, group in frame.groupby(by)]


def town_rows(table: pd.DataFrame) -> pd.DataFrame:
    return table[table.field == "town"]


homonyms, gaz = load_homonym_index(), load_gazetteer()


def name_kind(town_code: str, province: object) -> str:
    """Why exact matching can confuse this town's name, first reason that applies."""
    if town_code in homonyms.tautonyms:
        return "Town named like its own province"
    if isinstance(province, str) and key(province) in gaz.towns_by_key:
        return "Province name is also a town"
    if town_code in homonyms.town_named_like_other_province:
        return "Town named like another province"
    if town_code in homonyms.shared_town_names:
        return "Town name shared with another town"
    return "No shared name"


def metrics(table: pd.DataFrame, field: str = "town") -> list[dict]:
    """A field's metrics with Wilson and town-clustered bounds, as the release records them."""
    frame = metric_table(table, by=["field"])
    frame = frame[frame.field == field]
    keep = [c for c in frame.columns if c != "field"]
    return json.loads(frame[keep].to_json(orient="records"))


def shares(series: pd.Series) -> dict[str, float]:
    return {str(k): round(float(v), 4) for k, v in series.value_counts(normalize=True).items()}


def explode_noise(frame: pd.DataFrame) -> pd.DataFrame:
    noise = frame.content_noise.replace("", "none").str.split("|")
    single = noise.str.len() == 1
    return frame.assign(noise=noise, single_noise=single).explode("noise")


def by_noise(frame: pd.DataFrame) -> list[dict]:
    """Coverage by noise kind: every kind is kept, with its count, and the count of addresses
    that carry this kind alone (an address can carry several kinds)."""
    out = []
    for value, group in frame.groupby("noise"):
        alone = group[group.single_noise]
        row = counts(group)
        row.update(
            {
                "noise": NOISE.get(str(value), str(value)),
                "alone_fill_cases": int((alone.expectation == "fill").sum()),
                "alone_fill_hits": int(
                    alone[alone.expectation == "fill"].outcome.isin(["right", "right_empty"]).sum()
                ),
            }
        )
        out.append(row)
    return out


def region_name(region: str) -> str:
    return region.rsplit("(", maxsplit=1)[-1].rstrip(")") if "(" in region else region


def main(suites: Iterable[str] = SUITES) -> None:
    report: dict = {"source": str(DATA), "suites": {}}
    for suite in suites:
        cases = pd.read_parquet(DATA / suite / "cases.parquet")
        info = cases[INFO]
        entry: dict = {
            "n": len(cases),
            "resolvers": {},
            # what the text settles, per field, and the simulated staff values' error mix
            "expectations": {f: shares(cases[f"expect_{f}"]) for f in FIELDS},
            "staff_errors": shares(cases["staff_error"]),
        }
        for name, prefix in RESOLVERS.items():
            predictions = pd.read_parquet(DATA / f"{prefix}_{suite}.parquet")
            table = outcomes(cases, predictions[PRED])
            town = town_rows(table).merge(info, on="case_id")
            result: dict = {
                "town": counts(town),
                "metrics": metrics(table),
                "fields": {f: metrics(table, f) for f in FIELDS},
            }
            if suite == "realistic" and name in ("B0", "B0p"):
                town["kind"] = [
                    name_kind(c, p)
                    for c, p in zip(town.truth_city_code, town.truth_province, strict=True)
                ]
                result["by_name_kind"] = counts(town, "kind")
                if name == "B0":
                    result["by_noise"] = by_noise(explode_noise(town))
            if suite == "realistic" and name == "R1":
                town["region"] = town.truth_region.map(region_name)
                result["by_region"] = counts(town, "region")
                result["by_profile"] = counts(town, "profile")
                result["by_noise"] = by_noise(explode_noise(town))
                withev = town.merge(predictions[["case_id", "evidence"]], on="case_id")
                result["by_evidence"] = counts(withev, "evidence")
                # the noise kinds each wrong town carries, so overlaps between kinds can be
                # counted (labels only: no address text)
                wrong = town[town.outcome == "wrong"].content_noise.replace("", "none")
                result["wrong_noise_sets"] = sorted(
                    "|".join(sorted(NOISE.get(k, k) for k in v.split("|"))) for v in wrong
                )
            entry["resolvers"][name] = result
        report["suites"][suite] = entry
        print(f"{suite}: done")
    manifest = json.loads((DATA / "realistic" / "manifest.json").read_text(encoding="utf-8"))
    report["manifest"] = {k: manifest.get(k) for k in ("seed", "generator_version", "n")}
    OUT.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
