"""Train M1 (ph_address.baselines.learned), set its fill threshold, and score it.

- Train: development seed 4, 20,000 cases per suite. Each candidate town is one row; the label
  is whether it is the true town.
- Threshold: development seed 5, 20,000 per suite. The lowest threshold whose fills have an upper
  95% Wilson bound on wrong fills under 2% on every suite.
- Score: development seed 2 (beside R1 and the outside baselines in
  benchmarks/outside_baselines.json) and, given the private sheet, the gold set's typed lines.

The model goes to data/model/m1.pkl (ignored by git; this script rebuilds it). Results are added
to benchmarks/outside_baselines.json under "M1".

    uv run --extra model python scripts/train_model.py [--gold-sheet PATH]
"""

from __future__ import annotations

import argparse
import json
import pickle
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from ph_address.baselines.learned import FEATURES, LearnedResolver
from ph_address.eval.intervals import wilson
from ph_address.reference.gazetteer import load_gazetteer

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data" / "model"
SUITES = ("realistic", "adversarial", "shifted")
N = 20_000
TRAIN_SEED, CALIBRATION_SEED = 4, 5
MAX_UPPER = 0.02


def cases(seed: int, suite: str) -> pd.DataFrame:
    out = WORK / f"seed{seed}" / suite
    if not (out / "cases.parquet").exists():
        subprocess.run(
            ["uv", "run", "--no-sync", "ph-address", "synth", "--n", str(N), "--seed", str(seed),
             "--suite", suite, "--out", str(out)],
            check=True, capture_output=True,
        )  # fmt: skip
    return pd.read_parquet(out / "cases.parquet")


def candidate_table(m1: LearnedResolver, frame: pd.DataFrame) -> pd.DataFrame:
    """One row per (case, candidate) with its features and its label: the true town where the
    text settles it. On a case the oracle marks abstain every candidate is a negative, so the
    model learns that a lucky guess is still a guess."""
    parts = []
    for case_id, text, truth, expect in zip(
        frame["case_id"], frame["text"], frame["truth_city_code"], frame["expect_town"],
        strict=True,
    ):  # fmt: skip
        towns, features = m1.candidates(str(text))
        if towns:
            parts.append(
                features.assign(
                    case_id=case_id,
                    code=[t.code for t in towns],
                    label=[int(t.code == truth and expect != "abstain") for t in towns],
                    expect=expect,
                    right=[int(t.code == truth) for t in towns],
                )
            )
    return pd.concat(parts, ignore_index=True)


def best_per_case(table: pd.DataFrame, model: HistGradientBoostingClassifier) -> pd.DataFrame:
    table = table.assign(p=model.predict_proba(table[FEATURES].to_numpy())[:, 1])
    return table.loc[table.groupby("case_id")["p"].idxmax()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold-sheet", type=Path, default=None)
    args = parser.parse_args()
    WORK.mkdir(parents=True, exist_ok=True)
    gaz = load_gazetteer()
    m1 = LearnedResolver(gaz)

    train = pd.concat([candidate_table(m1, cases(TRAIN_SEED, s)) for s in SUITES])
    model = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.1, random_state=0)
    model.fit(train[FEATURES].to_numpy(), train["label"].to_numpy())
    print(f"trained on {len(train):,} candidates, {train['case_id'].nunique():,} cases")

    # the threshold: lowest whose wrong-fill and guess-rate upper bounds are both under 2% on
    # every suite (the release targets), counted per case on the separate calibration seed
    calibration = {s: cases(CALIBRATION_SEED, s) for s in SUITES}
    best = {s: best_per_case(candidate_table(m1, calibration[s]), model) for s in SUITES}
    threshold = 1.0
    for t in np.round(np.arange(0.50, 1.0, 0.005), 3):
        uppers = []
        for s, b in best.items():
            filled = b[b.p >= t]
            uppers.append(wilson(int((filled.right == 0).sum()), len(filled)).high)
            abstain = int((calibration[s]["expect_town"] == "abstain").sum())
            uppers.append(wilson(int((filled.expect == "abstain").sum()), abstain).high)
        if max(uppers) < MAX_UPPER:
            threshold = float(t)
            break
    print(f"threshold {threshold}")
    m1 = LearnedResolver(gaz, model=model, threshold=threshold)
    (WORK / "m1.pkl").write_bytes(pickle.dumps({"model": model, "threshold": threshold}))

    from ph_address.eval.aggregate import metric_table
    from ph_address.eval.metrics import outcomes

    record: dict[str, object] = {
        "train_seed": TRAIN_SEED, "calibration_seed": CALIBRATION_SEED, "n": N,
        "threshold": threshold, "features": FEATURES, "synthetic": {},
    }  # fmt: skip
    for suite in SUITES:
        frame = cases(2, suite)
        table = metric_table(outcomes(frame, m1.resolve_frame(frame)), by=["field"])
        town = table[table["field"] == "town"].set_index("metric")
        record["synthetic"][suite] = {  # type: ignore[index]
            metric: {k: float(town.loc[metric, k]) for k in ("rate", "low", "high")}
            for metric in ("False-fill rate", "Guess rate", "Recall")
        }
        print(suite, {m: round(v["rate"], 4) for m, v in record["synthetic"][suite].items()})  # type: ignore[index]

    if args.gold_sheet:
        typed = pd.read_excel(args.gold_sheet, "gold", dtype=str).fillna("").iloc[:, [0, 1]]
        typed.columns = ["item_id", "typed"]
        labels = pd.read_csv(ROOT / "benchmarks" / "gold_set" / "labels.csv", dtype=str,
                             keep_default_na=False).merge(typed, on="item_id")  # fmt: skip
        labels["weight"] = labels["weight"].astype(float)
        known = labels[labels["true_town_code"] != ""]
        pred = [m1.resolve(t)["pred_city_code"] or "" for t in known["typed"]]
        k = known.assign(pred=pred)
        filled = k[k["pred"] != ""]
        wrong = filled["pred"] != filled["true_town_code"]
        right = (k["pred"] == k["true_town_code"]) & (k["pred"] != "")
        record["gold_set"] = {
            "filled": len(filled),
            "wrong": int(wrong.sum()),
            "weighted_false_fill": float((filled["weight"] * wrong).sum() / filled["weight"].sum())
            if len(filled) else None,
            "weighted_recall": float((k["weight"] * right).sum() / k["weight"].sum()),
        }  # fmt: skip
        print("gold", record["gold_set"])

    out = ROOT / "benchmarks" / "outside_baselines.json"
    data = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    data["M1"] = record
    out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
