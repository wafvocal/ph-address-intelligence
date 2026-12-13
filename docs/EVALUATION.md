# Evaluation protocol

## Outcomes per field

Every (case, field) pair gets one of six outcomes: `right`, `wrong`, `lucky_guess`, `missed`,
`acceptable_blank` or `right_blank` (see `ph_address.eval.metrics`). Each field is reported with
95% Wilson intervals on these metrics:

| Metric | Definition | What it tells you |
|---|---|---|
| precision | right / filled | how far a filled value can be trusted |
| false-fill rate | wrong / filled | the error this project tries hardest to avoid |
| guess rate | lucky_guess / filled | fills the text didn't support, even when they happened to be right |
| recall | right on `fill` / expected fills | how much of what the text settles gets filled |
| abstention | blanks / all | how much is left for people to review |

## Splits

Synthetic data comes in two suites, `realistic` and `adversarial`. Development uses any seed
except 7; the published numbers use seed 7 and are generated once per release.

Claims about real-world accuracy need a human gold set: 600 to 1,000 unique addresses,
stratified by region, address style and pipeline verdict, with blanks included. Labelers see
only the raw address and a map, never the system's output. Two labelers label 15 to 20% of the
set so Cohen's κ can be reported. A frozen test split is kept out of development entirely.

## Rule adoption bar

A new rule that fills values is adopted only if the lower Wilson bound of its precision, on
held-out data, is at least `C_wrong / (C_wrong + C_blank)`. That's the point where the expected
cost of a wrong value equals the cost of a blank. The project assumes a wrong value costs 49
times as much as a blank (a failed visit against one manual lookup), which puts the bar at 98%:
the same level as the plan's target of a false-fill rate below 2%. The ratio is an assumption
until the manual-lookup cost is measured (plan, day 7). A rule below the bar may only write a hint. The plan is for each rule
to store its bar and its measured lower bound, with a test that fails if the bound is below the
bar; that test arrives with the first resolver rule.

## Stratified review samples

When a review sample takes the same number of rows from each verdict or confidence level, its
results have to be weighted back by population. `ph_address.eval.intervals.stratified` does this,
with a finite-population correction. A plain average of such a sample over-weights the small
groups.

## Baselines

All baselines run on the same cases with the same metrics: B0 exact match (done), B1 fuzzy
matching with RapidFuzz and a province constraint, B2 libpostal or deepparse followed by a PSGC
lookup, and B3, this resolver.
