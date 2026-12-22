"""Gate 3: is there room for a model? (docs/decisions.md, 23 December 2026)

1. Each kind of evidence R1 fills a town on, against the 98% adoption bar: development seed 1,
   20,000 cases per suite, pooled; Wilson lower bounds at a Bonferroni-adjusted level for the
   number of kinds. Real check: the PhilHealth lists, street-only and street-and-town layouts
   (both halves were used to diagnose, so optimistic).
2. The gap: towns the text settles (`fill`) that R1 leaves blank, by what R1 did with them.
3. The obvious place for a model: R1's review candidates. A model that fills them would have to
   reach 98% precision; the candidates' precision bounds what is there to gain.

    uv run python scripts/gate3.py

Needs the PhilHealth lists locally (`ph-address fetch-philhealth`, then
`scripts/build_real_sets.py`); data/ isn't committed.
"""

import re
import sys
from statistics import NormalDist

import pandas as pd

from ph_address.eval.intervals import wilson
from ph_address.eval.metrics import outcomes
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.resolve import Resolver
from ph_address.sources.philhealth import METRO_MANILA
from ph_address.synth.generator import generate
from ph_address.text import key
from ph_address.triage import ADOPTION_BAR

sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
gaz = load_gazetteer()
r1 = Resolver(gaz)
PRED = ["case_id", "pred_city_code", "pred_barangay_code", "pred_province"]


def bound(k: int, n: int, z: float) -> str:
    w = wilson(k, n, z=z)
    mark = "clears" if w.low >= ADOPTION_BAR else "below the bar"
    return f"{k:6,}/{n:<6,} {w.estimate:7.2%} [{w.low:.2%}, {w.high:.2%}] {mark}"


frames = []
for suite in ("realistic", "adversarial", "shifted"):
    cases, _ = generate(20_000, seed=1, suite=suite)
    predictions = r1.resolve_frame(cases)
    table = outcomes(cases, predictions[PRED])
    town = (
        table[table.field == "town"]
        .merge(predictions, on="case_id")
        .merge(cases[["case_id", "truth_city_code", "content_noise"]], on="case_id")
    )
    frames.append(town.assign(suite=suite))
town = pd.concat(frames, ignore_index=True)

print("1. Precision by evidence (synthetic, seed 1, 60,000 cases)")
filled = town[town.pred_city_code.notna()]
kinds = sorted(filled.evidence.unique())
z = NormalDist().inv_cdf(1 - 0.05 / (2 * len(kinds)))
for kind in kinds:
    g = filled[filled.evidence == kind]
    print(f"  {kind:15} {bound(int((g.pred_city_code == g.truth_city_code).sum()), len(g), z)}")

print("\n   real check (PhilHealth, street only and street + town, both halves)")
manila = next(t.code for t in gaz.towns.values() if t.name == "City of Manila")


def truth(row: pd.Series) -> str | None:
    province = None if row["province"] == METRO_MANILA else row["province"]
    name = re.sub(
        r"^CITY OF\s+|\s+CITY$", "", re.sub(r"\s*\(.*\)$", "", row["town"].strip().upper())
    )
    found = {
        manila if t.is_manila_district else t.code
        for t in gaz.towns.values()
        if t.province == province and key(name) in {key(t.base), key(t.name)}
    }
    return found.pop() if len(found) == 1 else None


rows = pd.read_parquet("data/real/philhealth/addresses.parquet")
rows["truth"] = rows.apply(truth, axis=1)
rows = rows[rows.truth.notna()]
real = []
for text, t in zip(
    pd.concat([rows.street, rows.street + ", " + rows.town]),
    pd.concat([rows.truth, rows.truth]),
    strict=True,
):
    found = r1.resolve(text)
    if found.town_code:
        real.append((found.evidence, found.town_code == t))
real_frame = pd.DataFrame(real, columns=["evidence", "right"])
for kind, g in real_frame.groupby("evidence"):
    print(f"  {kind:15} {bound(int(g.right.sum()), len(g), z)}")

print("\n2. The gap: towns the text settles that R1 leaves blank (synthetic)")
settled = town[town.expectation == "fill"]
missed = settled[settled.pred_city_code.isna()]
print(f"  settled {len(settled):,}, left blank {len(missed):,} ({len(missed) / len(settled):.1%})")
with_candidate = missed[missed.review_city_code.notna()]
right = int((with_candidate.review_city_code == with_candidate.truth_city_code).sum())
print(f"  of those, with a review candidate: {len(with_candidate):,} ({right:,} right)")
noise = missed.content_noise.replace("", "none").str.split("|").explode().value_counts()
print("  noise in the blanks:", noise.head(6).to_dict())

print("\n3. Review candidates as fills (what a model could add at best)")
cands = town[town.review_city_code.notna()]
right_cands = int((cands.review_city_code == cands.truth_city_code).sum())
print(f"  synthetic: {bound(right_cands, len(cands), z)}")
# the gold set is private; this figure is quoted from its scoring (docs/decisions.md, 23 December)
print("  gold set (Overture, real): 21 of 37 withheld candidates right (57%; docs/decisions.md)")
