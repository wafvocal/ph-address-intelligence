# Design review: v0.1 and the v0.2 plan

- Date: 14 December 2026
- Scope: the v0.2 plan, evaluation design, synthetic generator, report 01, CI
- Reviewer: independent reviewer (data science, data engineering, ML); author responses below
- Outcome: 2 blockers, 16 major and 10 minor findings. Blocker B1 and the false claims were
  fixed on 14 December; B2, B3, B6, B7, B10 and E2 on 15 December, and B8 in part. The rest are
  planned for v0.2 or deferred to v0.3 with a reason.

Disposition key: **fixed** (commit named), **planned** (for v0.2), **deferred** (target
version named), **declined** (reason given).

## Evaluation validity

| ID | Sev. | Finding | Disposition |
|---|---|---|---|
| B1 | blocker | A blank where the truth has no value (NCR province) was scored `missed`; 582 of 630 realistic NCR cases were affected and no resolver could score them right | fixed: `fix(eval): score empty answers correctly…`; report 01 rerun |
| B2 | major | The oracle knows each part's role; the resolver sees only text. Parts with two readings (`SANTA MARIA, 2443, PANGASINAN`) get optimistic labels, and a ZIP silently beats a name | fixed (15 Dec): the oracle reads every exact part as any place type, keeps towns under which all parts are consistent, and applies city wording, the town-position convention and ZIP limits; this case is now `abstain` |
| B3 | major | A typo'd town is `either` even when unsettled (51 of 107 cases); typos can collide with real names | fixed (15 Dec): `either` only when the corrected name settles the place; typos never spell a real place; generator version 2 |
| B4 | major | The guess rate divided lucky guesses by all fills, so B0 showed 0.0% while guessing | fixed: guess rate is now fills on `abstain` cases (B0: 9.2% realistic, 6.9% adversarial) |
| B5 | minor | Recall ignores `either` cases | fixed: `either_coverage` added |
| B6 | major | Oracle and resolver share `ph_address.text` keys, so a wrong equivalence can't show as an error | fixed (15 Dec): `synth/oracle_keys.py` plus a differential test over every PSGC name |
| B7 | major | Seed 7 isn't really held out: every seed has the same distribution, and report 01 already shaped the first resolver rule | fixed (15 Dec): a shifted suite (noise doubled, province-first layout); the CLI refuses seed 7 without `--holdout`; tests use seed 3. The real public set is still planned (R1) |
| B8 | major | 5,000 cases can't show an upper bound under 2% unless the true rate is about 1.2% or less; many targets, no multiplicity control | partly fixed (15 Dec): `ph-address compare` (paired McNemar with Holm correction); primary endpoints in EVALUATION.md. 20,000-case headline runs are planned with the resolver |
| B9 | major | Thresholds conflict (adoption bar 93.75% vs a 2% false-fill target) and have no stated basis | fixed in EVALUATION.md: one cost ratio, stated as an assumption, drives both bars; the manual-lookup cost will be measured |
| B10 | minor | No standard slice table | fixed (15 Dec): `eval/slices.py`, `ph-address evaluate --slices town` |

## Synthetic data realism

| ID | Sev. | Finding | Disposition |
|---|---|---|---|
| R1 | blocker | No real-world validation in the plan | planned for v0.2: a public, PII-free set from an institutional registry (candidates: the DepEd school masterlist or the DOH health facility registry, whichever has a free-text address next to its barangay, town and province columns); reported separately from synthetic results |
| R2 | major | Missing entry errors: wrong ZIP or province, multi-letter and phonetic misspellings, abbreviations (QC, GenSan, CdO), reordered parts, old names, sitio in place of barangay, Excel damage, two addresses in one field, local-language landmarks | planned for v0.2 |
| R3 | major | Noise rates unmeasured, no sensitivity analysis | planned for v0.2: rate sweeps at 0.5×, 1× and 2× with risk-coverage curves |
| R4 | major | Staff errors are independent of the text; `typo` always expects `correct` | planned for v0.2: some staff errors come from misreading the same text; actions depend on `expect_town` |
| R5 | minor | Dropped commas and mojibake can change a parse, so "format only" is an assumption | fixed in docs (stated as intent); planned for v0.2: metamorphic test |

## Data engineering

| ID | Sev. | Finding | Disposition |
|---|---|---|---|
| E1 | major | Report could run on stale data; `make demo` didn't match the published settings | fixed: demo runs the published benchmark, and the notebook checks the manifest |
| E2 | major | The CI benchmark has no thresholds | fixed (15 Dec): `ph-address gate` against `benchmarks/b0.json` in CI; `--targets` for release targets |
| E3 | minor | Throughput target has no protocol | planned for v0.2: a `bench` command that writes JSON with hardware details |
| E4 | minor | Reruns duplicate rows; `record_id` undefined without an input ID | planned for v0.2: content-hash record IDs and a run key |
| E5 | minor | Excel coercion (dates, scientific notation, lost leading zeros) | planned for v0.2: contract checks flag them |
| E6 | minor | Actions pinned to tags, no data checksums | planned for v0.2 |

## Machine learning

| ID | Sev. | Finding | Disposition |
|---|---|---|---|
| M1 | major | The day-6 calibration model had no split, no consumer and synthetic-only labels | deferred to v0.3 and redesigned as selective prediction: train on dev seeds, test on seed 7, the shifted suite and the real set; report risk-coverage and AURC |
| M2 | minor | Stronger ML options unused (span tagger, learning-to-rank, weak supervision) | deferred to v0.3: CRF span tagger first, since the generator already emits gold spans |
| M3 | major | B0 is a strawman: one flaw in B0 causes 92% of its wrong towns | planned for v0.2: B0′ without that flaw, and an external baseline (deepparse plus PSGC lookup) |

## Feasibility and business value

| ID | Sev. | Finding | Disposition |
|---|---|---|---|
| P1 | major | Scope too large for the first release, with no slack between steps | fixed: value checking and ML move to v0.3, and each v0.2 work item has a definition of done |
| P2 | minor | Risk register missed author-written labels, seed reuse, `psgc` fidelity, solo developer | fixed: added to the risk register |
| V1 | major | Cost ratio and KPIs untestable | planned for v0.2: time 50 manual lookups to anchor the cost model |
| V2 | minor | No demo, API, model card or comparison with existing tools | model card and tool comparison in v0.2; demo and API in v0.3 |

## Claims that were wrong or overstated (all fixed)

- `make demo` didn't reproduce the README table.
- Province recall (79.9%) was understated by B1. It's 92.2%.
- "Labels can't inherit the resolver's assumptions": they share name keys and the oracle knows
  roles. This is now stated as a limitation.
- "The address still says the same thing" after surface noise: now an intent to be tested.
- Report 01 said barangay and province precision were above 97% without naming the suite.
- Report 01 presented a 0.0% guess rate that the old metric couldn't detect.
- The CI comment and EVALUATION.md described checks that don't exist yet.
