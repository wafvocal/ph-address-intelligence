# Project plan

Revised 14 December 2026 after the [design review](reviews/2026-12-14-design-review.md). Finding
IDs from the review (B1, R2, …) are cited next to the work that addresses them.

## 1. Problem

Companies that send people or parcels to Philippine addresses (couriers, online sellers,
internet and utility installers, banks doing site visits, field sales teams) collect those
addresses as free text. The same barangay gets typed a dozen ways, provinces get read as towns,
and contact numbers end up in the address field. Before the data can be used for routing,
territory planning or reporting, someone has to work out which barangay, town and province each
address means. That's done by hand, or by string matching that fills confident wrong answers.

## 2. Users and costs

| User | Decision the data feeds | Cost of a wrong value | Cost of a blank |
|---|---|---|---|
| Dispatch / logistics | which hub and route serves the address | failed delivery or visit, re-dispatch | one manual lookup |
| Sales operations | territory and quota assignment | a rep chases an account outside their area | the account waits for review |
| Analytics | coverage and demand by area | wrong numbers in reports | the row is counted as unresolved |
| Data stewards | cleaning location columns | a correct typed value gets overwritten | the typed value is kept and flagged |

Working assumption: a wrong value costs about 49 times a blank (a failed visit against a
two-minute lookup). That ratio sets the 98% precision bar used everywhere (EVALUATION.md). Day 7
measures the lookup cost by resolving 50 addresses by hand, so the assumption can be checked (B9,
V1).

## 3. Success criteria

All numbers are judged on the **upper** 95% Wilson bound for error rates and the **lower** bound
for recall, on 20,000-case runs (B8).

**Primary endpoints** (pre-registered; the release passes only if both hold on both synthetic
suites):

| Endpoint | B0 today | v0.2 target |
|---|---|---|
| Town false-fill rate (wrong / filled) | 18.2% realistic, 19.5% adversarial | upper bound below 2% |
| Town guess rate (filled / `abstain` cases) | 9.2% realistic, 6.9% adversarial | upper bound below 2% |

**Secondary endpoints** (reported with Holm-corrected comparisons; they guide work but don't
block the release):

| Endpoint | B0 today | Target |
|---|---|---|
| Town recall on `fill` cases | 73.2% realistic | lower bound at least B0′'s |
| Barangay false-fill rate | 2.4% realistic | upper bound below 2% |
| Barangay recall | 64.1% realistic | lower bound at least 75% |
| Results on the real public set (R1) | not measured | reported with intervals; no target until first measured |
| Throughput | not measured | 100,000 addresses in under 5 minutes, measured by `ph-address bench` (E3) |

Comparisons with baselines use paired tests on the same cases (McNemar on per-case outcomes),
not overlapping intervals (B8). The baselines are B0′ and one external tool, since B0's main
error is a flaw in B0 itself (M3).

## 4. Evaluation data and the hold-out policy (B7)

| Set | Use | Rule |
|---|---|---|
| Synthetic, seeds 1 to 6 | development, ablations, threshold choices | use freely |
| Synthetic, seed 7 | headline numbers | run once per release |
| Shifted suite (noise rates ×2, new templates) | robustness | run once per release |
| Real public set (R1) | real-world check | run once per release, reported apart from synthetic results |

## 5. Scope

v0.2 (this week): benchmark fixes, generator realism, extraction and normalization, parsing,
town and barangay resolution, B0′ and an external baseline, the real public set, a CI gate, a
model card.

Moved to v0.3 (P1): checking values already typed in location columns; the ML work
(selective prediction, span tagger); a demo app and an API; Docker.

Out of scope: coordinates, street-level validation, a hosted service.

## 6. Week 1: 14 to 20 December 2026

Every day ends with green tests, pushed commits, and its definition of done met. Each commit is
one related step, with a Conventional Commits message.

### Day 1, Mon 14 Dec: foundation, benchmark, review (done)
Setup, reference data, generator, evaluation, B0, report 01, and the design review. B1, B4, B5
and E1 fixed; false claims corrected.

### Day 2, Tue 15 Dec: make the benchmark trustworthy
- `feat(synth)`: text-level ambiguity pass in the oracle; ZIP is weak evidence when it
  conflicts with a name (B2)
- `fix(synth)`: label typos `either` only when the corrected name is settled; reject typos
  that are real place names (B3)
- `refactor(synth)`: oracle gets its own normaliser; differential test against `ph_address.text` (B6)
- `feat(synth)`: shifted-configuration suite; seed policy enforced in the CLI (B7)
- `feat(eval)`: paired McNemar test, Holm correction, slice table (B8, B10)
- `ci`: fail when a primary endpoint misses its bar; diff against a committed baseline JSON (E2)

Done when: oracle property tests cover ambiguity and typos, and CI fails on a deliberately
worse prediction file.

### Day 3, Wed 16 Dec: realistic entry errors
- `feat(synth)`: blank and placeholder entries, form-template labels, old and new address in
  one cell, Google-style `Manila, Metro Manila` endings (R2)
- `feat(synth)`: abbreviations (QC, GenSan, CdO), glued words, reordered and repeated parts,
  wrong ZIP or province, multi-letter and phonetic misspellings (R2)
- `feat(synth)`: public business districts and economic zones; streets named like provinces;
  repeated addresses; a generic-address class (R2)
- `feat(synth)`: staff errors derived from misreading the text (R4)
- `feat(eval)`: noise-rate sweeps at 0.5×, 1× and 2× (R3)
- `test(synth)`: realism check that the measured rates match the configured ones

Done when: every operator has a test, and the sweep produces a risk-coverage chart.

### Day 4, Thu 17 Dec: ingestion, extraction, normalization
- `feat(io)`: read CSV, XLSX and Parquet as text; detect Windows-1252; content-hash record IDs (E4)
- `feat(contracts)`: pandera schemas; flag Excel coercion such as dates and lost leading zeros (E5)
- `feat(extract)`: separate contacts, links, notes and old addresses from the address
- `feat(normalize)`: mojibake, lost letters, labels, glued words
- `test`: metamorphic tests: surface noise and injected contacts never change admin output (R5)

Done when: the metamorphic tests pass on 20,000 cases.

### Day 5, Fri 18 Dec: parsing and town resolution
- `feat(parse)`: read admin parts from the end of the address; score segmentation against
  generator spans (F1 per slot)
- `feat(baselines)`: B0′, B0 without the province-as-town flaw (M3)
- `feat(resolve)`: candidate towns with evidence levels; abstain when candidates disagree
- `docs(reports)`: report 02, resolver vs B0′ on dev seeds, with ablations

Done when: the town primary endpoints pass on dev seeds.

### Day 6, Sat 19 Dec: barangay resolution and an external baseline
- `feat(resolve)`: barangay matching with labels, numerals, `(Pob.)` and one-barangay towns
- `feat(baselines)`: external baseline, deepparse plus PSGC lookup (M3)
- `docs(reports)`: update report 02 with barangay results and the external comparison

Done when: barangay results and the three-way comparison are in report 02.

### Day 7, Sun 20 Dec: real-world check and release
- `feat(data)`: build the real public set from an institutional registry (R1)
- `feat(cli)`: `ph-address bench` writes throughput JSON with hardware details (E3)
- `docs`: time 50 manual lookups and record the cost model (V1); model card; changelog
- `ci`: pin actions to commit SHAs; add data checksums (E6)
- `chore(release)`: run seed 7, the shifted suite and the real set once; tag v0.2.0

Done when: both primary endpoints pass on seed 7 and the shifted suite, and the real-set
results are published, whatever they are.

## 7. Week 2 outline (v0.3)

- Value checking of typed location columns (keep, respell, fill, correct, flag), scored on the
  staff simulation.
- Selective prediction (M1): a model over evidence features that decides when to fill, trained
  on dev seeds and tested on seed 7, the shifted suite and the real set. Report risk-coverage,
  AURC and calibration.
- A CRF span tagger trained on generator spans, compared with the rule parser on the real set
  (M2).
- A demo app and a small API; Docker; a write-up on the province-as-town finding (V2).

## 8. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| The same author writes the labels and the resolver | shared blind spots score as correct | oracle with its own normaliser (B6); real public set (R1); independent review per release |
| Seed 7 gets used during development | optimistic headline numbers | hold-out policy in §4; seed 7 run once per release |
| Synthetic data differs from real entry | targets met on paper only | realistic operators (R2), rate sweeps (R3), real public set (R1) |
| The oracle has bugs | wrong labels | property tests; review spot checks in each report |
| The `psgc` package differs from PSA's release | wrong reference | spot-check counts against PSA's published totals each upgrade |
| PSGC edition changes | answers shift | pinned edition, recorded in outputs (ADR 4) |
| Solo developer, one-week chain | slips cascade | day 7 is the buffer; v0.3 takes anything that slips |
