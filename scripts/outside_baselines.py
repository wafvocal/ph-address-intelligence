"""R1 against outside baselines: B1 (fuzzy matching) and B2 (the psgc package's parser).

Synthetic: development seed 2 (the report 02 seed), 20,000 cases per suite for R1, B0' and B1;
B2 takes about half a second an address, so it and R1 beside it get the first 2,000. Gold set:
the typed line of each item, scored on the published labels; it needs the private sheet with the
address text, so outsiders get the synthetic part only. Writes benchmarks/outside_baselines.json.

    uv run python scripts/outside_baselines.py [--gold-sheet PATH]
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

import pandas as pd

from ph_address.baselines.exact import ExactResolver
from ph_address.baselines.outside import FuzzyResolver, PsgcPackageResolver
from ph_address.eval.aggregate import metric_table
from ph_address.eval.metrics import outcomes
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.resolve import Resolver

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data" / "outside"
SUITES = ("realistic", "adversarial", "shifted")
SEED, N, SMALL = 2, 20_000, 2_000


def town_metrics(cases: pd.DataFrame, predictions: pd.DataFrame) -> dict[str, dict[str, float]]:
    table = metric_table(outcomes(cases, predictions), by=["field"])
    town = table[table["field"] == "town"].set_index("metric")
    return {
        metric: {k: float(town.loc[metric, k]) for k in ("rate", "low", "high")}
        | {"n": int(town.loc[metric, "n"])}
        for metric in ("False-fill rate", "Guess rate", "Recall")
    }


def synthetic(only: set[str] | None, previous: dict[str, Any]) -> dict[str, object]:
    """Every method on every suite; with `only`, just those methods, the rest kept from the
    previous run (B2 alone takes about an hour)."""
    gaz = load_gazetteer()
    methods = {
        "R1": Resolver(gaz),
        "B0'": ExactResolver(skip_province_part=True),
        "B1 fuzzy": FuzzyResolver(gaz),
        "B2 psgc": PsgcPackageResolver(gaz),
    }
    if only:
        methods = {name: m for name, m in methods.items() if name in only}
    results: dict[str, object] = {}
    for suite in SUITES:
        out = WORK / suite
        subprocess.run(
            ["uv", "run", "--no-sync", "ph-address", "synth", "--n", str(N), "--seed", str(SEED),
             "--suite", suite, "--out", str(out)],
            check=True, capture_output=True,
        )  # fmt: skip
        cases = pd.read_parquet(out / "cases.parquet")
        small = cases.head(SMALL)
        suite_results = dict(previous.get(suite, {})) if only else {}
        for name, method in methods.items():
            frame = small if name == "B2 psgc" else cases
            if name == "R1":
                rows = [
                    {"case_id": cid, "pred_city_code": f.town_code,
                     "pred_barangay_code": f.barangay_code, "pred_province": f.province}
                    for cid, f in zip(
                        frame["case_id"], (method.resolve(t) for t in frame["text"]), strict=True
                    )
                ]  # fmt: skip
                predictions = pd.DataFrame(rows)
                suite_results["R1 (first 2,000)"] = town_metrics(small, predictions.head(SMALL))
            else:
                predictions = method.resolve_frame(frame)
            suite_results[name] = town_metrics(frame, predictions)
        results[suite] = suite_results
        print(f"{suite} done")
    return results


def gold(sheet: Path, only: set[str] | None, previous: dict[str, Any]) -> dict[str, object]:
    gaz = load_gazetteer()
    typed = pd.read_excel(sheet, "gold", dtype=str).fillna("").iloc[:, [0, 1]]
    typed.columns = ["item_id", "typed"]
    labels = pd.read_csv(ROOT / "benchmarks" / "gold_set" / "labels.csv", dtype=str,
                         keep_default_na=False).merge(typed, on="item_id")  # fmt: skip
    labels["weight"] = labels["weight"].astype(float)
    known = labels[labels["true_town_code"] != ""]
    methods = {
        "B0'": ExactResolver(skip_province_part=True),
        "B1 fuzzy": FuzzyResolver(gaz),
        "B2 psgc": PsgcPackageResolver(gaz),
    }
    if only:
        methods = {name: m for name, m in methods.items() if name in only}
    answers = {"R1 (sealed)": known["r1_town_code"].tolist()} | {
        name: [m.resolve(t)["pred_city_code"] or "" for t in known["typed"]]
        for name, m in methods.items()
    }
    results: dict[str, object] = dict(previous) if only else {}
    for name, codes in answers.items():
        k = known.assign(pred=codes)
        filled = k[k["pred"] != ""]
        wrong = filled["pred"] != filled["true_town_code"]
        right = (k["pred"] == k["true_town_code"]) & (k["pred"] != "")
        results[name] = {
            "filled": len(filled),
            "wrong": int(wrong.sum()),
            "weighted_false_fill": float(
                (filled["weight"] * wrong).sum() / filled["weight"].sum()
            ),
            "weighted_recall": float((k["weight"] * right).sum() / k["weight"].sum()),
        }
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold-sheet", type=Path, default=None)
    parser.add_argument(
        "--methods", nargs="*", default=None, help="only these (e.g. 'B1 fuzzy'); keep the rest"
    )
    args = parser.parse_args()
    only = set(args.methods) if args.methods else None
    WORK.mkdir(parents=True, exist_ok=True)
    out = ROOT / "benchmarks" / "outside_baselines.json"
    previous = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    record = {"seed": SEED, "n": N, "b2_n": SMALL,
              "synthetic": synthetic(only, previous.get("synthetic", {}))}  # fmt: skip
    record["gold_set"] = (
        gold(args.gold_sheet, only, previous.get("gold_set") or {})
        if args.gold_sheet
        else previous.get("gold_set")
    )
    # read again just before writing: scripts/train_model.py adds its "M1" part to the same file
    latest = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    out.write_text(json.dumps(latest | record, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
