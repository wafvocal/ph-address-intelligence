"""Rebuild the gold-set figures from the published labels alone.

`benchmarks/gold_set/labels.csv` holds, for each of the 200 items, the hashed Overture place id,
its stratum and pool weight, the hand label (a PSGC town code, blank when the labeler couldn't
tell), R1's answer sealed before labeling, and whether the item crosses halves. No address
text is published; see docs/GOLD_SET.md for how to rebuild the items from Overture
release 2026-12-16.0.

    uv run python scripts/score_gold.py        (kit 1)
    uv run python scripts/score_gold.py 2      (kit 2)
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

LABELS = Path(__file__).resolve().parents[1] / "benchmarks" / "gold_set" / "labels.csv"
SEED = 20261223  # the seed of the published posterior
DRAWS = 200_000


def posterior(filled: pd.DataFrame, prior: float = 0.5) -> tuple[float, float, float, float]:
    """(low, median, high, P(above 2%)) of the pool-weighted wrong-fill rate: each stratum's
    rate drawn from Beta(k + prior, n - k + prior) and weighted by its share of the fills."""
    rng = np.random.default_rng(SEED)
    draws = np.zeros(DRAWS)
    total = filled["weight"].sum()
    for _, group in filled.groupby("stratum"):
        k = int((group["r1_town_code"] != group["true_town_code"]).sum())
        share = group["weight"].sum() / total
        draws += share * rng.beta(k + prior, len(group) - k + prior, size=DRAWS)
    low, median, high = np.percentile(draws, [2.5, 50, 97.5])
    return float(low), float(median), float(high), float((draws > 0.02).mean())


def main() -> None:
    import sys

    # kit 1 by default; "2" scores kit 2 (benchmarks/gold_set_2, sealed against v1.1.0)
    path = LABELS.parents[1] / "gold_set_2" / "labels.csv" if sys.argv[1:] == ["2"] else LABELS
    items = pd.read_csv(path, dtype=str, keep_default_na=False)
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
    # the result leans on the prior, since most of the weight sits in strata with no errors,
    # so the uniform prior is shown beside Jeffreys
    for name, prior in (("Jeffreys", 0.5), ("uniform", 1.0)):
        low, median, high, above = posterior(filled, prior)
        print(
            f"stratified {name} posterior: median {median:.1%}, 95% [{low:.1%}, {high:.1%}], "
            f"P(above 2%) {above:.2f}"
        )

    # sensitivity: without the items whose locality names a town held by the other half
    kept = filled[filled["crosses_halves"] == "no"]
    off = kept["r1_town_code"] != kept["true_town_code"]
    share = (kept["weight"] * off).sum() / kept["weight"].sum()
    print(f"without items that cross halves: wrong {int(off.sum())} of {len(kept)}, {share:.1%}")


if __name__ == "__main__":
    main()
