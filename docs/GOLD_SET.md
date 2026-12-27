# The gold set

200 real addresses checked by hand, used once to test R1 on real text. The labels are in
[`benchmarks/gold_set/labels.csv`](../benchmarks/gold_set/labels.csv) and
`scripts/score_gold.py` rebuilds the default's figures from that file alone: counts, weighted
rates, the posterior under two priors and the cross-half sensitivity. The locality-field
layouts, the withheld towns and the rater's agreement need the private sheet, which holds the
address text.

## What the items are

- **Source:** Overture Maps places for the Philippines, release 2026-12-16.0, scoring half only
  (that half was never used to diagnose or tune R1). Each item is one business's typed street
  line.
- **Pool and sample:** 20,000 rows drawn from the scoring half, then 200 items drawn from the pool
  in strata by R1's outcome: `named` 45, `none` 43, `withheld` 40, `barangay` 35, `zip` 20,
  `named+barangay` 15, `named+zip` 2 (seed 20261222). Each item's `weight` is its stratum's share
  of the pool divided by the items drawn from it, so weighted figures describe the pool, not the
  sample.
- **Sealed answers:** R1's answers (`r1_town_code`, `r1_review_town_code`, `r1_evidence`) were
  written down before labeling and are what is scored, never R1 as it is now.

## How the labels were made

One person labeled every item from the typed line alone, then used the business's own locality
and postcode fields and public maps only to double-check. Each item has a PSGC town code
(`true_town_code`, blank for the 7 the labeler couldn't tell), how sure the labeler was, and
whether the typed line names its town (`town_written`). A model rater labeled the same items
separately; the labeler didn't see its answers. The two named the same town on all 193 items
both labeled (κ 0.88 on whether the line names its town). The labeler's town is the truth.

## Rebuilding the items

The published labels carry no address text: each item's `place_key` is the first 16 hex digits of
the SHA-256 of the Overture place `id`. To get the items back, download the same release, hash
each place's `id` the same way and join on `place_key`.

## Kit 2: 400 more, sealed against v1.1.0

A second draw of 400 items from the same scoring half, none from kit 1's pool, weighted to the
strata that carry most filled towns (named 200, barangay 100, named+barangay 20, ZIP 30,
withheld 30, none 20; seed 20261224). R1 v1.1.0's answers were sealed before labeling. The
labels are in [`benchmarks/gold_set_2/labels.csv`](../benchmarks/gold_set_2/labels.csv), in the
same form as kit 1's; `uv run python scripts/score_gold.py 2` rebuilds the figures.

- R1 filled 346 towns and got 5 wrong: 1.4% weighted to the source, recall 9.4%.
- Stratified Jeffreys posterior: median 1.6%, 95% upper bound 3.5%, P(above 2%) 0.32 (uniform
  prior: 2.0%, upper bound 4.0%). **Gate 2 is still not shown**, though the bound is now 3.5%
  against kit 1's 5.1%.
- The five errors: a ZIP that belongs to another town (written by the business), a barangay
  spelled exactly like another town's, a poblacion read as backing a town also named like a
  barangay, a line naming two towns, and a barangay that moved to a new town in 2024 (the line
  names its old town). The poblacion and two-towns errors led to rules in the next release;
  kit 2 found them, so it can't confirm them.
- Two labels name towns of the Special Geographic Area created in 2024; the labeler's PSGC
  codes are used for them, since those towns have no province name to match on.
- Towns R1 withheld for review were wrong 5 times in 26.

## Limits

- 200 items is small: the 95% upper bound on R1's error rate is 5.1%, so the set can't show
the 2% target is met. That figure leans on the prior, because most of the weight sits in strata
with no errors: under a uniform prior the same data give 2.4% [0.8%, 7.2%], P(above 2%) 0.63.
- They are business addresses, typed by businesses. Customer and household entries are messier.
- One labeler, plus a model rater that agreed on every item. That agreement shows the labels
  are consistent, not that they are right, since both read the same text.
- Four of the five wrong fills came from one bug that the set itself found (a leading house
  number read as a ZIP). The bug is fixed, but the set can't confirm the fix.
- The labeler double-checked with each business's own locality and postcode fields, so the
  figures for R1 reading those fields as well are optimistic; only the typed-line default is a
  clean test.
- 15 items are rows whose locality names a town that the other half also holds (see
  `crosses_halves`). Dropping them leaves the result unchanged: 5 of 108 wrong, 0.5% weighted.
