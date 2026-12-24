"""Measure R1's two switches on synthetic seed 3 and store the result for the try-an-address
notebook (`src/ph_address/data/switch_effects.json`). About 25 minutes.

1. Each setting (default, strict ZIP on, permissive) on 20,000 cases of each suite.
2. The strict ZIP rule off and on as the share of wrong ZIPs rises, realistic and adversarial.
   The rule changes only towns settled by a ZIP alone, so only those cases are resolved again.

Cost counts a wrong town as 49 blanks (`eval/gate.py` `COST_WRONG`).

    uv run python scripts/measure_switches.py
"""

import json
from pathlib import Path

import pandas as pd

from ph_address.eval.gate import COST_WRONG
from ph_address.eval.metrics import outcomes, summarize
from ph_address.resolve import Resolver
from ph_address.synth.config import SUITES, SynthConfig
from ph_address.synth.generator import GENERATOR_VERSION, generate

SEED, N = 3, 20_000
BLANKS = ("missed", "acceptable_blank", "right_blank")
SETTINGS = {
    "default": {"cautious": True, "strict_zip": False},
    "strict_zip": {"cautious": True, "strict_zip": True},
    "permissive": {"cautious": False, "strict_zip": False},
}
RATES = [0.0, 0.013, 0.03, 0.05, 0.08, 0.12, 0.2]
OUT = Path(__file__).parents[1] / "src" / "ph_address" / "data" / "switch_effects.json"


def town_counts(cases: pd.DataFrame, predictions: pd.DataFrame) -> dict[str, object]:
    table = outcomes(cases, predictions)
    counts = table[table["field"] == "town"]["outcome"].value_counts()
    wrong, blank = int(counts.get("wrong", 0)), int(sum(counts.get(k, 0) for k in BLANKS))
    town = summarize(table).set_index("field").loc["town"]
    return {
        "recall": str(town["recall"]),
        "false_fill_rate": str(town["false_fill_rate"]),
        "guess_rate": str(town["guess_rate"]),
        "wrong": wrong,
        "blank": blank,
        "for_review": int(predictions["review_city_code"].notna().sum()),
        "cost": COST_WRONG * wrong + blank,
    }


suites: dict[str, dict[str, object]] = {}
for suite in SUITES:
    cases, _ = generate(N, SEED, suite, SynthConfig())
    suites[suite] = {
        name: town_counts(cases, Resolver(**kw).resolve_frame(cases))
        for name, kw in SETTINGS.items()
    }

sweep = []
plain, strict = Resolver(), Resolver(strict_zip=True)
for suite in ("realistic", "adversarial"):
    for rate in RATES:
        base = SynthConfig()
        config = base.model_copy(
            update={"content": base.content.model_copy(update={"wrong_zip": rate})}
        )
        cases, _ = generate(N, SEED, suite, config)
        off = plain.resolve_frame(cases)
        zipped = off["evidence"].eq("zip").to_numpy()
        on = off.copy()
        if zipped.any():
            on.loc[zipped, :] = strict.resolve_frame(
                cases[zipped].reset_index(drop=True)
            ).to_numpy()
        a, b = town_counts(cases, off), town_counts(cases, on)
        sweep.append(
            {
                "suite": suite,
                "wrong ZIPs": f"{rate:.1%}",
                "wrong towns, off": a["wrong"],
                "wrong towns, on": b["wrong"],
                "blanks, off": a["blank"],
                "blanks, on": b["blank"],
                "cost, off": a["cost"],
                "cost, on": b["cost"],
                "cheaper": "on" if b["cost"] < a["cost"] else "off",  # type: ignore[operator]
            }
        )
        print(suite, rate, a["cost"], b["cost"], flush=True)

OUT.write_text(
    json.dumps(
        {
            "seed": SEED,
            "n_per_suite": N,
            "generator_version": GENERATOR_VERSION,
            "suites": suites,
            "zip_sweep": sweep,
            "note": f"Synthetic seed {SEED}, {N:,} cases per suite, generator "
            f"{GENERATOR_VERSION}. Cost = {COST_WRONG} x wrong towns + blanks. "
            "scripts/measure_switches.py",
        },
        indent=1,
    )
    + "\n",
    encoding="utf-8",
)
print(f"wrote {OUT}")
