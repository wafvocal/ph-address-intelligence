"""Rebuild the gold-set figures from the published labels alone.

`benchmarks/gold_set/labels.csv` holds, for each of the 200 items, the hashed Overture place id,
its stratum and pool weight, the hand label (a PSGC town code, blank when the labeler couldn't
tell), and R1's answer sealed before labeling. No address text is published; see
docs/GOLD_SET.md for how to rebuild the items from Overture release 2026-12-16.0.

    uv run python scripts/score_gold.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

LABELS = Path(__file__).resolve().parents[1] / "benchmarks" / "gold_set" / "labels.csv"
SEED = 20261223  # the seed of the published posterior
DRAWS = 200_000


def main() -> None:
    items = pd.read_csv(LABELS, dtype=str, keep_default_na=False)
    items["weight"] = items["weight"].astype(float)
    known = items[items["true_town_code"] != ""]
    filled = known[known["r1_town_code"] != ""]
    wrong = filled["r1_town_code"] != filled["true_town_code"]
    print(f"items {len(items)}, with a true town {len(known)}, R1 filled {len(filled)}")
    print(f"wrong fills {int(wrong.sum())} of {len(filled)}")

    weighted = (filled["weight"] * wrong).sum() / filled["weight"].sum()
    right = (known["r1_town_code"] == known["true_town_code"]) & (known["r1_town_code"] != "")
    recall = (known["weight"] * right).sum() / known["weight"].sum()
    print(f"weighted to the pool: false-fill {weighted:.1%}, recall {recall:.1%}")

    # each stratum's error rate drawn from its Jeffreys posterior, Beta(k + 1/2, n - k + 1/2),
    # and weighted by its share of the pool: a bootstrap can't draw an error in a stratum
    # that had none, so it would understate the uncertainty there
    rng = np.random.default_rng(SEED)
    draws = np.zeros(DRAWS)
    total = filled["weight"].sum()
    for _, group in filled.groupby("stratum"):
        k = int((group["r1_town_code"] != group["true_town_code"]).sum())
        share = group["weight"].sum() / total
        draws += share * rng.beta(k + 0.5, len(group) - k + 0.5, size=DRAWS)
    low, median, high = np.percentile(draws, [2.5, 50, 97.5])
    print(
        f"stratified Jeffreys posterior: median {median:.1%}, 95% [{low:.1%}, {high:.1%}], "
        f"P(above 2%) {(draws > 0.02).mean():.2f}"
    )


if __name__ == "__main__":
    main()
