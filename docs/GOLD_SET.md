# The gold set

200 real addresses checked by hand, used once to test R1 on real text. The labels are in
[`benchmarks/gold_set/labels.csv`](../benchmarks/gold_set/labels.csv) and
`scripts/score_gold.py` rebuilds every published gold-set figure from that file alone.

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
both labeled (κ 0.88 on whether the line names its town). Where labels and the source's answer
key disagreed, the key stood unless the labeler's reading was checked independently.

## Rebuilding the items

No address text is published. `place_key` is the first 16 hex digits of the SHA-256 of the
Overture place `id`. To get the items back, download the same release, hash each place's `id`
the same way and join on `place_key`.

## Limits

- 200 items is small: the 95% upper bound on R1's error rate is 5.1%, so the set can't show
  the 2% target is met.
- They are business addresses, typed by businesses. Customer and household entries are messier.
- One labeler, plus a model rater that agreed on every item. That agreement shows the labels
  are consistent, not that they are right, since both read the same text.
- Four of the five wrong fills came from one bug that the set itself found (a leading house
  number read as a ZIP). The bug is fixed, but the set can't confirm the fix.
- 15 items are rows whose locality names a town that the other half also holds (see
  `crosses_halves`). Dropping them leaves the result unchanged: 5 of 108 wrong, 0.5% weighted.
