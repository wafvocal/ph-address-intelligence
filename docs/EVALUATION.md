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

## Release criteria

Error rates are judged on the upper 95% Wilson bound and recall on the lower bound, on the
hold-out suites at 50,000 cases each. Three primary endpoints are fixed in advance, and a release
passes only if all three hold on all three synthetic suites (`ph-address gate --targets` checks
them). Hold-out results of v1.3.1 (seed 7, 50,000 cases per suite, generator 17, oracle 8, code
4fa6e9f), realistic / adversarial / shifted:

| Endpoint | B0 | R1 | Target |
|---|---|---|---|
| Town false-fill rate | 18.9% / 19.3% / 16.2% | 0.07% / 0.16% / 0.19% | upper bound below 2% |
| Town guess rate | 6.8% / 5.6% / 7.0% | 0.37% / 0.45% / 0.47% | upper bound below 2% |
| Town recall | 68.6% / 51.2% / 64.5% | 94.6% / 91.8% / 89.7% | lower bound at least 70% |

The recall floor exists because the first two endpoints reward leaving fields blank: without
it, a resolver that fills nothing would pass. A rate that can't be computed (nothing filled)
counts as a missed target.

The secondary endpoints below guide the work without blocking a release, and comparisons on them
use Holm's correction:

| Endpoint | B0 (realistic) | Target |
|---|---|---|
| Barangay false-fill rate | 2.3% | upper bound below 2% |
| Barangay recall | 59.6% | lower bound at least 75% |
| Real data (PhilHealth lists, gold set) | see [decisions.md](decisions.md) and [GOLD_SET.md](GOLD_SET.md) | gate 2: upper bound below 2% on the gold set; not shown |
| Throughput | about 950 addresses a second in one warm process; `ph-address resolve` on 20,000 synthetic addresses, start-up included: 24 s with one process, 14 s with `--workers 4` (16-thread laptop, Windows 11, measured 25 December 2026) | 100,000 addresses in under 5 minutes, with the hardware stated: met |

A resolver is compared with a baseline by a paired test on the same cases (McNemar on per-case
outcomes, `ph-address compare`), not by checking whether two intervals overlap. The baselines
are B0 and B0′ (B0 without the flaw that reads the province as a town), two methods
this project didn't design, B1 (fuzzy matching) and B2 (the `psgc` package's own parser), and
M1, a learned candidate scorer trained on the synthetic labels; results in Sections 7 and 8 of the
technical report ([main.ipynb](../main.ipynb)).

## How large a release run must be

The guess rate's denominator is the ambiguous cases only, 6% to 12% of each hold-out suite, so
it needs far more cases than the false-fill rate. The table shows the chance that a resolver
whose true guess rate is 0.5%, 1% or 1.5% gets an upper bound below 2% (exact binomial, from the
hold-out suites' share of ambiguous cases):

| Cases per suite | Realistic | Adversarial | Shifted |
|---|---|---|---|
| 5,000 | 53% / 18% / 5% | 92% / 44% / 11% | 79% / 31% / 8% |
| 20,000 | 100% / 80% / 23% | 100% / 98% / 41% | 100% / 94% / 32% |
| 50,000 | 100% / 100% / 54% | 100% / 100% / 81% | 100% / 100% / 71% |

At 50,000 cases a resolver with a true guess rate of 1% or less passes reliably, which is why
`make release` uses that size. Generating and scoring it takes a few minutes per suite.

## Intervals when cases cluster

Wilson intervals assume that every case is independent, an assumption that fails for cases from
the same town, since they share the town's name and its neighbors, and B0's main error, reading a
province as a town of the same name, works at the level of the province. The right cluster is the
coarsest level that shares the error's cause, so the width depends on it.

B0's town false-fill rate on an earlier development run (the v1.3.1 hold-out gives 18.9% /
19.3% / 16.2%):

| Suite | Rate | Wilson | Towns resampled | Provinces resampled |
|---|---|---|---|---|
| realistic | 18.6% | 18.2% to 19.0% | 15.6% to 21.9% | 9.2% to 28.0% |
| adversarial | 19.1% | 18.7% to 19.6% | 16.1% to 22.3% | 11.9% to 26.1% |
| shifted | 16.1% | 15.7% to 16.5% | 13.5% to 19.1% | 8.7% to 23.1% |

The release targets use Wilson bounds and say how a resolver behaves on this generator's mix
of places, which is what a benchmark can measure. They are not claims about places in
general, which would need the province-clustered width and real data. Reports show the
clustered intervals beside the Wilson ones (`ph_address.eval.intervals.cluster_bootstrap`,
which refuses fewer than 20 clusters).

## Evaluation data and the hold-out policy

| Set | Use | Rule |
|---|---|---|
| Synthetic, seed 1 | the development benchmark that CI runs on every push (`make benchmark`, `make gate`) | use freely |
| Synthetic, seeds 2 to 6 and 8 | development, ablations, threshold choices, confirmation runs | use freely |
| Synthetic, seed 11 | the sample file of `notebooks/01_check_your_dataset.ipynb` | used for nothing else |
| Synthetic, seed 7 | published numbers (`make release`) | run once per release |
| Synthetic shifted suite (noise rates doubled, a province-first layout) | robustness to distribution shift | part of every run above |
| PhilHealth lists (institutional addresses with admin columns) | real-world check | both halves were used to diagnose fixes, so their figures are optimistic |
| Gold set 1 (200 Overture addresses, hand-labeled) | the clean real-data test | scored once, on R1's sealed answers |
| Gold set 2 (400 Overture addresses, hand-labeled, sealed against v1.1.0) | the second real-data test | scored once; rules adopted after it cannot be confirmed on it |

Every seed comes from the same distribution, so a separate seed protects against tuning on
specific cases, not against overfitting to the generator. The shifted suite and the real set
are what test generalization. `ph-address synth` refuses seed 7 unless `--holdout` is passed,
and the manifest records whether a run used it.

## The predictions contract

A resolver hands the evaluation one row per case with `case_id`, `pred_city_code`,
`pred_barangay_code` and `pred_province`, all text or blank. Codes are 10-digit PSGC strings
and provinces use PSGC spelling (`ph_address.eval.contracts`). Every case must appear exactly
once, unless `--allow-partial` is passed. Predictions that break the contract are rejected with
exit code 2 instead of being scored, and `ph-address baseline` writes a provenance file so that
predictions made for other cases are refused as well.

## Regression gate

`benchmarks/b0_dev.json` records every case's outcome for B0 on the development suites. `make
gate`, which CI runs on every push, compares a run with it case by case, field by field, with
two rules:

- **Cost.** Each outcome is priced by the cost model below: a wrong value costs 49, a blank
  where the text settled or implied a value costs 1, and everything else costs nothing. A
  field fails if its total cost rises. A lucky guess that turns wrong, guesses traded for wrong
  fills, or inferred values given up all raise it. Turning wrong values into blanks lowers it,
  even if a few right answers are lost along the way.
- **Guesses.** A field fails if more unsettled cases get a value than lose one, even when the
  values are right, because guessing is the behavior the project exists to stop.

At 49 to 1, B0's town answers cost more than leaving every town blank, so the cost rule alone
would let a resolver that fills nothing pass on towns. The recall floor in the release targets
is what stops that. The baseline is tied to its data by a hash of the cases' ids, text, truth
and expectations, so a baseline recorded on other data is reported as stale (exit 2) rather
than compared. `gate --record` refuses to record a run that's worse than the baseline unless
`--force` is given; after an intended change, `make record-baseline` updates it in the same
commit.

## Slices

Every report includes the standard slice table (`ph-address evaluate --slices town`): layout
style, urban or rural site, whether a ZIP and a province were written, how many towns the text
allows, each content-noise operator, and region. Its intervals are unadjusted and descriptive:
with about 40 slice values per metric some will look different by chance, and the slices
overlap, so a difference between two of them isn't a tested effect.

## Human gold set

Because an audit on 15 December 2026 found label errors of about 1%, the same order as the 2%
targets, the oracle's own labels needed an independent check. A reviewer who did not write the
oracle labeled 300 addresses, stratified by expectation and noise type, and agreed with the
oracle on 88.0% of the decisions to fill or leave blank (κ = 0.69; Appendix B of the report).

A claim about accuracy on real data needs addresses checked by hand. The plan was 600 to 1,000
addresses with two human labelers, and the sets built are 600 business addresses (gold sets 1
and 2) labeled by one person, with a model rater for agreement ([GOLD_SET.md](GOLD_SET.md)).
They bound R1's real error rate at 3.5% (gold set 2, 95% upper bound), which is too wide to show
that it stays under 2%.

## Rule adoption bar

A new rule that fills values is adopted only if the lower Wilson bound of its precision, on
held-out data, is at least `C_wrong / (C_wrong + C_blank)`. That's the point where the expected
cost of a wrong value equals the cost of a blank. The project assumes a wrong value costs 49 times
as much as a blank (a failed visit against a two-minute lookup), which puts the bar at 98%, the
same level as the 2% false-fill target. The ratio stays an assumption until the cost of a manual
lookup is measured. A new rule below the bar may only write a hint. ZIP-only fills, which predate
the bar, fall below it at the lower bound (gate 3); whether to demote them to hints is an open
decision. Each rule will store its bar and its measured lower bound, with a test that fails if the
bound falls below the bar; that test arrives with the first resolver rule.

## Stratified review samples

When a review sample takes the same number of rows from each verdict or confidence level, its
results have to be weighted back by population. `ph_address.eval.intervals.stratified` does this,
with a finite-population correction. A plain average of such a sample over-weights the small
groups.

## Baselines

All baselines run with the same metrics on the same cases (B2, which is slow, on the first
2,000 per suite):

| ID | Method | Status |
|---|---|---|
| B0 | exact match on comma-separated parts | done |
| B0′ | B0 without reading the province part as a town | done |
| B1 | fuzzy matching (RapidFuzz) with a province constraint | done |
| B2 | external tool: the `psgc` package's `parse_address`, mapped to PSGC codes (libpostal and the `barangay` package not run: a 2 GB model, and Python 3.13 only) | done |
| M1 | a learned candidate scorer (gradient boosting, `scripts/train_model.py`) | done |
| B3 | this resolver (R1) | done |
