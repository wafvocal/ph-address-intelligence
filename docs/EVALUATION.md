# Evaluation protocol

## Outcomes per field

Every (case, field) pair gets one of seven outcomes: `right`, `wrong`, `lucky_guess`, `missed`,
`acceptable_blank`, `right_blank` or `right_empty` (see `ph_address.eval.metrics`). Each field
is reported with 95% Wilson intervals on these metrics:

| Metric | Definition | What it tells you |
|---|---|---|
| precision | right / filled | how far a filled value can be trusted |
| false-fill rate | wrong / filled | the error this project tries hardest to avoid |
| guess rate | filled `abstain` cases / `abstain` cases | whether the resolver holds back when the text settles nothing |
| recall | correct answers on `fill` cases / `fill` cases | how much of what the text settles gets filled |
| either coverage | right on `either` cases / `either` cases | recovery of typos and inferred values |
| abstention | blanks / all | how much is left for people to review |

## Success criteria for v0.2

Error rates are judged on the upper 95% Wilson bound and recall on the lower bound, over
20,000-case runs. With 5,000 cases, a true false-fill rate of 1.5% would still fail a "below 2%"
target, because its upper bound is about 2.1%.

Two primary endpoints are fixed in advance. A release passes only if both hold on all three
synthetic suites (`ph-address gate --targets` checks them):

| Endpoint | B0 (seed 7, 5,000 cases, generator v2) | Target |
|---|---|---|
| Town false-fill rate | 18.4% realistic, 19.3% adversarial, 16.2% shifted | upper bound below 2% |
| Town guess rate | 8.5% realistic, 7.3% adversarial, 10.9% shifted | upper bound below 2% |

Secondary endpoints guide the work but don't block a release. Comparisons on them use Holm's
correction:

| Endpoint | B0 | Target |
|---|---|---|
| Town recall | 73.2% realistic | lower bound at least B0′'s |
| Barangay false-fill rate | 2.2% realistic | upper bound below 2% |
| Barangay recall | 63.6% realistic | lower bound at least 75% |
| Real public set | not measured | reported with intervals; no target before the first measurement |
| Throughput | not measured | 100,000 addresses in under 5 minutes, with the hardware stated |

A resolver is compared with a baseline by a paired test on the same cases (McNemar on per-case
outcomes, `ph-address compare`), not by checking whether two intervals overlap. The baselines are B0′ (B0 without
the flaw that reads the province as a town) and one external tool. Plain B0 is too weak to be
the only reference.

## Evaluation data and the hold-out policy

| Set | Use | Rule |
|---|---|---|
| Synthetic, seeds 1 to 6 | development, ablations, threshold choices | use freely |
| Synthetic, seed 7 | published numbers | run once per release |
| Synthetic shifted suite (noise rates doubled, a province-first layout) | robustness to distribution shift | run once per release |
| Real public set (institutional addresses with admin columns) | real-world check | run once per release, reported apart from synthetic results |

Every seed comes from the same distribution, so a separate seed protects against tuning on
specific cases, not against overfitting to the generator. The shifted suite and the real set
are what test generalization. `ph-address synth` refuses seed 7 unless `--holdout` is passed,
and the manifest records whether a run used it.

## Regression gate

`benchmarks/b0.json` records B0's metrics on the three hold-out suites. `make gate` (and CI on
every push) fails when any error rate rises, or precision or recall falls, by more than half a
percentage point, and refuses a baseline recorded on a different generator version, PSGC
edition, seed, size or configuration. After an intended change, `make record-baseline` updates
it in the same commit.

## Slices

Every report includes the standard slice table (`ph-address evaluate --slices town`): layout
style, urban or rural site, whether a ZIP and a province were written, how many towns the text
allows, each content-noise operator, and region.

## Human gold set

Claims about accuracy on real customer data need a human gold set: 600 to 1,000 unique
addresses, stratified by region, address style and outcome, with blanks included. Labelers see
only the raw address and a map, never the system's output. Two labelers label 15 to 20% of the
set so Cohen's κ can be reported. It's used once per release, never for development.

## Rule adoption bar

A new rule that fills values is adopted only if the lower Wilson bound of its precision, on
held-out data, is at least `C_wrong / (C_wrong + C_blank)`. That's the point where the expected
cost of a wrong value equals the cost of a blank. The project assumes a wrong value costs 49
times as much as a blank (a failed visit against a two-minute lookup), which puts the bar at
98%, the same level as the 2% false-fill target. The ratio stays an assumption until the cost
of a manual lookup is measured. A rule below the bar may only write a hint. Each rule will store
its bar and its measured lower bound, with a test that fails if the bound falls below the bar;
that test arrives with the first resolver rule.

## Stratified review samples

When a review sample takes the same number of rows from each verdict or confidence level, its
results have to be weighted back by population. `ph_address.eval.intervals.stratified` does this,
with a finite-population correction. A plain average of such a sample over-weights the small
groups.

## Baselines

All baselines run on the same cases with the same metrics:

| ID | Method | Status |
|---|---|---|
| B0 | exact match on comma-separated parts | done |
| B0′ | B0 without reading the province part as a town | planned |
| B1 | fuzzy matching (RapidFuzz) with a province constraint | planned |
| B2 | external tool: deepparse or libpostal, then a PSGC lookup | planned |
| B3 | this resolver | in progress |
