# Numbers and settings

Every number in the project that changes a result, with where it lives, what kind of number
it is, and where it came from. The decisions behind them are dated in
[decisions.md](decisions.md); this page is the index. Keep it in step: a change to a value
here is a change to a result, so it gets a decisions entry and, if it changes the generated
text or the labels, a version bump.

Kinds of number:

- **measured**: read off real data; the source and its interval are given.
- **policy**: a choice about what counts as good enough; argued, not measured.
- **assumption**: a starting value nobody measured; says what would replace it.
- **convention**: a standard statistical or engineering choice.

## 1. Release targets and scoring

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Town false-fill ceiling | upper 95% bound < 2% | `eval/gate.py` `CEILINGS` | policy | A wrong town costs 49 times a blank (below), which puts the break-even precision at 98%. |
| Town guess-rate ceiling | upper 95% bound < 2% | `eval/gate.py` `CEILINGS` | policy | Same bar for fills where the text doesn't say which town. |
| Town recall floor | lower 95% bound ≥ 70% | `eval/gate.py` `FLOORS` | policy | Stops a resolver that fills nothing from passing. Kept at 70% for v0.2 on 22 December 2026 although R1 clears it by far: a target raised after seeing results would be moved goalposts. The real-data floor is set at gate 2, after measuring. |
| Real-data target (gate 2) | upper 95% bound < 2% of wrong town fills, pool-weighted, cautious R1 on the typed line; no real-data recall floor | [decisions.md](decisions.md), 23 December | policy, set after measuring | Not shown: the gold set gives about 1.3% with an upper bound of 5.1% (stratified Jeffreys). An earlier "0.5% [0.2, 0.9], passes" used a bootstrap that can't see uncertainty in error-free strata. Recall on typed lines mostly measures how often a source writes the town. |
| Cost of a wrong value | 49 (a blank costs 1) | `eval/gate.py` `COST_WRONG` | assumption | A failed visit against a two-minute lookup. Replace with the measured cost of a manual lookup ([EVALUATION.md](EVALUATION.md), "Rule adoption bar"). |
| Rule adoption bar | precision lower bound ≥ 98% | [EVALUATION.md](EVALUATION.md), `triage.py` `ADOPTION_BAR`, `dataset.py` `ADOPTION_BAR` (spot-check verdict) | policy | 49 / (49 + 1). Triage counts a verdict as ready only when its audited accuracy clears it. |

## 2. Statistics

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Confidence level | 95%, Wilson intervals | `eval/intervals.py` | convention | Wilson stays inside [0, 1] and covers well at small counts. |
| Town-clustered upper bound | the wider of Wilson and `cluster_bootstrap` over towns (2,000 draws); blank under 20 towns | `eval/intervals.py` `clustered_high` | convention | Recorded beside Wilson in every run. The bootstrap alone undercovers rare events, so the wider of the two is kept; on seed 3 it is at most 0.7 points wider than Wilson for any town rate (false-fill 0.194% vs 0.191%). |
| Precision on fill cases, either coverage | as defined in `eval/aggregate.py` | `metric_table` | definition | Precision also counts `either` cases, where a blank is accepted; these two split it so filling easy optional values can't raise it. |
| Minimum towns for a bootstrap | 20 | `eval/intervals.py` `MIN_CLUSTERS` | measured (simulation) | A percentile bootstrap over fewer clusters undercovers (83% at 5, 86% at 10). Groups below it get a Wilson interval and are named "too few to test". |
| Group comparisons | None tested; regions and address profiles are reported with Wilson intervals | Appendix B (`reports/appendix_b.md`) | convention | With at most seven errors per region a test has little power, so the tables describe and do not test. |
| Exact test limit | 2,000 discordant pairs | `eval/compare.py` `EXACT_LIMIT` | convention | McNemar's test is exact (binomial) up to it, approximate beyond. |
| Generator-vs-real tolerance | within a factor of 2 | `eval/profile.py` `FACTOR` | policy | Pre-registered before gate 0. |
| Rare in both | below 1% | `eval/profile.py` `MIN_RATE` | policy | A feature rare in both sets counts as agreeing. |

## 3. Seeds and sizes

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Hold-out seed | 7 | `synth/config.py` `HOLDOUT_SEED`, `Makefile` | policy | Published numbers only, once per release. |
| Development seeds used | 1 (CI benchmark), 2 (gate 1, the former report 02), 3 (diagnosis), 4 (confirmation, 22 Dec, generator 13), 5 (parser), 6 (confirmation, 21 Dec), 8 (confirmation, 22 Dec, generator 15, cautious R1); 11 only for the demo file `notebooks/sample_addresses.csv`, never to measure | `Makefile`, [decisions.md](decisions.md) | record | A seed used to build or tune is no longer an untouched check. |
| Release size | 50,000 per suite | `Makefile` `RELEASE_N` | measured (power) | Passes a resolver with a true guess rate of 1% reliably ([EVALUATION.md](EVALUATION.md), power table). |
| Gate 1 size | 50,000 per suite, seed 2 | `Makefile` `GATE1_N`, `GATE1_SEED` | policy | Same size as the release. |
| CI benchmark | 5,000 per suite, seed 1 | `Makefile` `benchmark` | policy | Fast enough for every push. |
| CI report runs | gate 1 on 1,500 cases per suite of seed 1, then the report aggregates; the three reports run on committed results | `.github/workflows/ci.yml` | policy | Only checks that the pipeline and the notebooks run. |

## 4. Versions

| Number | Value | Where | Meaning |
|---|---|---|---|
| `GENERATOR_VERSION` | 17 | `synth/generator.py` | Seeds the texts; bump when the same seed would write different cases. 13: wrong ZIPs; 14: calibrated site detail; 15: a ZIP shared by several towns names none, wrong ZIPs at the measured 1.3%; 16: ZIP entries recovered through their city or a close spelling; 17: the ZIP index keeps NCR areas in their own city (1205 and 1208 Makati, 1621 Pateros). |
| `ORACLE_VERSION` | 8 | `synth/expectations.py` | The labeling rules; bump when the same text gets a different label. 2-3: blind-review fixes; 4: truth-free barangay correction, MUNICIPALITY OF; 5: truth-free town correction, barangay known only where the reader lands; 6: a lone province name doubted only when a town of that name lies in another province; 7: a part read as the province that isn't the true province doesn't settle it (it was the town); 8: labels follow the corrected NCR ZIP index (27 December). |

Both are recorded in every manifest and prediction file, and `ph-address gate` refuses a
baseline recorded under other versions.

## 5. The generator

All rates are probabilities per case, in `config/synth.yaml` unless a file is named.
`config/synth.yaml` and the defaults in `synth/config.py` are kept equal by a test.

### Site detail (`site:`), calibrated 22 December 2026

Each rate is the generator's first rate divided by the rate ratio measured against
Overture's typed address lines outside Metro Manila (231,620 lines; `scripts/gate0.py`).
After the change the ratios are 1.0 to 1.2, measured on the same Overture lines the rates were
fitted to, so that is a fit, not a check. The independent check is PhilHealth's lists: by the
pre-registered odds-ratio rule 7 of 10 features agree (3 of 10 before). Dividing a rate by a
ratio is exact only for a feature drawn once: house numbers also come from slots that weren't
changed, and "purok, sitio or zone" is the union of two draws, which is why a ratio of about
1.2 is left for both.

| Setting | Value | First rate | Ratio measured |
|---|---|---|---|
| `commercial_house_no` | 0.33 | 0.7 | house or lot number 2.1 |
| `residential_block_lot` | 0.10 | 0.5 | block and lot 4.8 |
| `residential_house_no` (when no block and lot) | 0.42 | 1.0 | house or lot number 2.1, solved with the block-and-lot rate: 0.10 + 0.90 × 0.42 = 1 / 2.1 |
| `residential_subdivision` | 0.15 | 0.6 | subdivision 4.1 |
| `rural_purok` | 0.29 | 0.7 | purok, sitio or zone 2.4 |
| `rural_sitio` | 0.125 | 0.3 | purok, sitio or zone 2.4 |

The shifted suite keeps the first rates (`DETAILED_SITE` in `synth/config.py`). Still off:
inside Metro Manila the generator writes fewer house numbers than Overture (ratio 0.8) and more
puroks (3.3); against OSM outside Metro Manila, blocks and lots are still 3.7 times too common;
barangay labels were left as they are because the sources disagree (PhilHealth 32.5% against
31.6% generated; Overture outside Metro Manila 14.6% against 29.7%).

Kind: measured. Revisit: when the gold set gives a feature profile of the target data.

### Profiles (`synth/sampler.py`)

| Setting | Value | Kind |
|---|---|---|
| Urban barangay: commercial / residential / rural | 0.35 / 0.55 / 0.10 | assumption |
| Rural barangay: commercial / residential / rural | 0.10 / 0.30 / 0.60 | assumption |
| Commercial unit, floor, building | 0.6, 0.4, 0.6 (else an establishment at 0.5) | assumption |
| Residential phase, given a block and lot | 0.4 | assumption |
| Residential street | 0.8; rural street 0.3 | assumption |
| Barangays drawn in proportion to population | `population_power: 1.0` | policy: like a customer base |

### Layout (`style:` and `synth/compose.py` `STYLE_ADMIN`)

| Setting | Value | Kind |
|---|---|---|
| Layout weights formal / form export / minimal | 0.55 / 0.20 / 0.25 | assumption |
| Shifted suite layouts formal / form export / minimal / reversed | 0.35 / 0.15 / 0.30 / 0.20 | policy: a different mix to test shift |
| Admin parts written, by layout | `STYLE_ADMIN` table in `compose.py` (for example the province: formal 0.9, minimal 0.35) | assumption |
| Adversarial suite: province left out | 0.5 (`adversarial_drop_province`) | policy: creates real ambiguity |

### Content noise (`content:`)

| Setting | Value | Kind and source |
|---|---|---|
| `typo_town` / `typo_barangay` | 0.03 / 0.05 | assumption |
| `drop_town` / `drop_province` | 0.04 / 0.10 | assumption |
| `numeral_style` | 0.5 (then 80% digits, 20% OCR "11", `compose.py`) | style choice, not noise |
| `saint_abbreviation`, `reduplication_variant` | 0.5 each | style choice |
| `town_short_form` | 0.3 | style choice |
| `wrong_metro_manila` | 0.01 | assumption |
| `placeholder` | 0.01 | assumption |
| `repeated_part` | 0.02 | assumption |
| `old_address` | 0.01 | assumption |
| `wrong_zip` | 0.013 | **measured** (`scripts/measure_real.py`): 3 of 228 ZIPs that end a PhilHealth entry and belong to one town belong to a town other than the listed one (1.3%, 95% interval 0.4% to 3.8%; both halves; only a ZIP at the end counts, since a four-digit number elsewhere is usually a house number; 25 ending ZIPs not in the index are left out). A first count gave 3.0%, but four of its seven were our index's error: it read 4606, a ZIP PHLPost gives to both Capalonga and Jose Panganiban, as Capalonga's (fixed in generator 15). Entries aren't fully independent: a facility can appear on more than one list. One of the three wrong ZIPs (4213 for Ragay) is far from the true one, which the generator's nearby-only wrong ZIPs don't produce. |
| Wrong ZIP reach | up to 5 codes on either side (`WRONG_ZIP_REACH`, `generator.py`) | assumption: a stale or misremembered ZIP is a nearby one |
| "MUNICIPALITY OF" wording | 5% of municipalities (`compose.py`) | assumption |
| "(POB.)" left out | 50% (`compose.py`) | assumption |
| Barangay label added | 35% (`compose.py`) | PhilHealth matches it (32.5% against 31.6%) |
| "PROVINCE OF" | 3% (`compose.py`) | assumption |
| ZIP before the province | 50% (`compose.py`) | assumption |

### Surface noise (`surface:`)

| Setting | Value | Kind and source |
|---|---|---|
| `upper` / `lower` (rest title case) | 0.6 / 0.05 | assumption; real sources disagree (PhilHealth 99.9% upper, Overture 1.7%), and the style of a source is left as a property of that source (decision of 22 December 2026, below) |
| `mojibake`, `question_mark_loss`, `replacement_char` | 0.2 / 0.1 / 0.2, given an Ñ | **measured**: together about half of texts with an Ñ, as in the 1.5% of PhilHealth calibration entries with damaged letters (`scripts/gate0.py`) |
| `drop_comma`, `extra_spaces`, `trailing_comma`, `newline_separator`, `underscore_separator`, `leading_null` | 0.15, 0.10, 0.10, 0.05, 0.02, 0.05 | assumption (PhilHealth ends 32.8% of entries with a stray comma against 10.1% generated) |
| `landmark`, `pii_contact`, `url`, `feasibility_note`, `form_labels`, `glued_words`, `zip_joined` | 0.06, 0.004, 0.003, 0.002, 0.03, 0.05, 0.1 | assumption |
| Contact after the address | 70% (`render.py`) | assumption |

The shifted suite doubles every content and surface noise rate (capped at 1), except the
style choices.

### Simulated staff columns (`staff:`)

Correct 0.55, correct variant 0.12, blank 0.12, nearby wrong 0.06, copy-paste 0.05, typo
0.04, homonym wrong 0.03, stale region 0.03. Kind: assumption (used for verdict evaluation
only, not for the resolver's scores). Known quirks of their expected-action labels: a variant
that happens to equal PSGC's name is labeled `respell`, and a blank is labeled `fill` even when
the address settles no town. So the verdict audit scores the town written, and quotes agreement
with these labels only as a guide (section 10).

## 6. The oracle (labels)

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Letters corrected in a misspelling | at most 2, no tie | `synth/expectations.py` `MAX_BARANGAY_EDITS` | policy | What a careful reader corrects with confidence. The generator's typos are one or two mistakes; a phonetic one can be two letters. R1 uses the same limit, so the benchmark can't grade this limit; the gold set can. |

## 7. The resolver (R1)

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Cautious mode | on by default | `resolve.py` `Resolver(cautious=True)`, `--permissive` | policy, decided 22 December 2026 | See section 9. On synthetic seed 3 permissive costs less (3,079 against 3,605 realistic, generator 17); real labels favor cautious (5 of 26 withheld towns wrong, gold kit 2). `scripts/measure_switches.py`, [decisions.md](decisions.md), 24 December. |
| Strict ZIP rule | off by default, independent of cautious mode | `resolve.py` `Resolver(strict_zip=False)` | policy, decided by the owner 24 December 2026 | Lowers the cost when a source's share of wrong ZIPs passes a break-even between 1.3% and 3% (seed 3 sweep, generator 17; 3% to 5% under generator 16); PhilHealth's rate is 1.3% [0.4%, 3.8%] (3 of 228). Stored for the notebook in `data/switch_effects.json`. |
| Barangay share guard | 0.1 | `resolve.py` `BARANGAY_SHARE` | tuned on the calibration half (21 Dec) | A lone name is held back when barangays elsewhere with that name have at least 10% of the town's population. Mostly superseded by cautious mode; it still decides in permissive mode. |
| ZIP-town match | fuzz ratio ≥ 85 | `resolve.py` `ZIP_TOWN_MATCH` | assumption | How close a misspelled written town must be to the ZIP's town. |
| Letters corrected in a barangay | at most 2, no tie | `resolve.py` `MAX_BARANGAY_EDITS` | policy | As in the oracle. |
| Shortest name corrected | 6 letters | `resolve.py` `MIN_FUZZY_LENGTH` | assumption | Shorter names are too close to each other. Numbered names are never corrected. |
| City short forms | QC, GENSAN, GEN SANTOS, CDO, SJDM | `resolve.py` `SHORT_FORMS` | policy | Forms that name exactly one city; written by the same author as the generator's list. |

## 7b. Outside baselines and the learned model (24 December 2026)

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| B1 match score | fuzz ratio ≥ 90, no tie | `baselines/outside.py` `FuzzyResolver.min_score` | assumption | The usual first setting for a fuzzy matcher; a tie between two names fills nothing. |
| B2 confidence | any (0.0) | `PsgcPackageResolver.min_confidence` | assumption | The package's own answers as given; its confidence was 0.9 to 1.0 on its wrong fills too. |
| Comparison run | development seed 2, 20,000 per suite; B2 on the first 2,000 (about 0.5 s an address) | `scripts/outside_baselines.py` | convention | The report 02 seed. |
| M1 candidate score | fuzz ratio ≥ 85 | `baselines/learned.py` `MIN_CANDIDATE_SCORE` | assumption | Wide enough that the true town is usually a candidate. |
| M1 training and threshold seeds | 4 (train), 5 (threshold), 20,000 per suite | `scripts/train_model.py` | convention | Both development seeds already used; the comparison seed (2) is separate. |
| M1 fill threshold | 0.965 | `scripts/train_model.py` | measured | The lowest whose wrong-fill and guess-rate upper bounds are both under 2% on seed 5. |
| Gold kit 2 size | 300 or 400 items, mostly named and barangay strata | private kit builder | decision pending | Under the Jeffreys prior, 300 give an upper bound of 1.5% with no error and 400 give 1.2%; one error in the named stratum gives 2.5% and 1.97%. Under a uniform prior, 300 give 2.3% even with no error, and 400 give 1.8%. |

## 8. Reference data and inputs

| Number | Value | Where | Kind |
|---|---|---|---|
| ZIP index province match | fuzz ratio ≥ 85 | `reference/zips.py` `PROVINCE_MATCH_MIN` | assumption |
| ZIP index town match by close spelling | fuzz ratio ≥ 90, one town only | `reference/zips.py` `TOWN_MATCH_MIN` | assumption; a sample of 40 recovered entries was all right |
| ZIP entries matched to one town | 1,549 of 1,783 (87%): 1,313 by their own area name, the rest through their city ("Diliman, Quezon City") or a close spelling ("Dasmarinias"); a ZIP PHLPost gives to several towns names none | `reference/zips.py` | measured |
| ZIPs that fill a town alone | the 1,313 matched by area name | `resolve.py` `zip_only_town` | measured: using all 1,549 added wrong fills for less recall (seed 3) |
| Longest cell read | 2,000 characters | `extract.py` `MAX_LENGTH` | policy: bounds the work |
| Longest address ingested | 1,000 characters | `io.py` `MAX_ADDRESS_LENGTH` | policy |
| Pause between downloads | 3 s | `sources/philhealth.py` `PAUSE_SECONDS` | policy: polite to the server |

## 9. Decisions of 22 December 2026 and what the gold set will decide

**Recall floor.** Kept at 70% for v0.2 (section 1). Gate 2 (23 December) set no real-data
recall floor, since recall on typed lines mostly measures how often a source writes its town.

**Site detail.** Recalibrated (section 5); the earlier rates live on in the shifted suite.

**Style per source.** One generator mix, and the resolver must ignore style; tests check that
formatting doesn't change its answers. A style preset per source is future work.

**Entries without a town (cautious mode).** PhilHealth's lists, scored against each facility's
listed town (`scripts/measure_real.py`). The calibration half was used to design the rule; the
scoring half wasn't, so it is the fairer check. 95% intervals in brackets.

| Half, layout | Permissive | Cautious (default) |
|---|---|---|
| calibration, street only: wrong fills | 19 of 302, 6.3% [4.1, 9.6] | 6 of 288, 2.1% [1.0, 4.5] |
| calibration, street only: right fills | 283 | 282 |
| calibration, street and town: recall | 85.2% | 71.6% (533 sent to review) |
| scoring, street only: wrong fills | 9 of 285, 3.2% [1.7, 5.9] | 5 of 279, 1.8% [0.8, 4.1] |
| scoring, street only: right fills | 276 | 274 |
| scoring, street and town: recall | 88.5% | 76.7% (391 sent to review) |
| both halves, full address | 0.0 to 0.1% wrong, 96.9 to 98.6% recall | unchanged |

Read it this way: cautious mode cuts wrong fills on entries without a town by about half on
both halves, for one right fill on each half, but its upper bounds (4.5% and 4.1%) still miss the
2% target, so entries without a town remain R1's weak spot. Where every entry ends with its
town, the withheld towns are right fills thrown away (in the "street and town" layout the
last part *is* the listed town, so they're right by construction): 14 and 12 points of recall.
On synthetic seed 3 (generator 17) this costs 2 to 4 points of town recall. The withheld towns
go to the `review_city_code` column, and `--permissive` fills them for a source known to end
with its town.

The rules below fix what the gold set could decide, and they were written before it was
labeled. The gold set is 200 entries from
Overture's business listings (scoring half, never used to diagnose R1), drawn in strata by
R1's cautious outcome on the typed line and weighted back to the pool by each stratum's share
(the kit is private; its summary records the strata). Overture keeps the town in a separate
field, so most typed lines leave it out: in a random 20,000, R1 finds no town in 90%.

1. **The withheld stratum** (40 entries, a random sample of the 1.8% of lines where cautious
   mode withholds a town) measures what permissive mode would fill there. If 3 or more of the
   40 withheld towns are wrong (Wilson lower bound above 2%), permissive mode is shown to miss
   the target on such lines. However few are wrong, 40 can't show it is safe: the adoption bar
   needs a lower bound of precision at or above 98%, which takes about 190 entries with no
   error. So cautious stays the default either way, and the gold set reports this precision
   with its interval.
2. **Per-layout advice.** The reviewer marks whether each typed line names its town. Among
   withheld entries whose line does name it, `--permissive` is recommended for such sources
   only if the lower bound of the candidates' precision reaches 98%. With 200 entries that
   can't happen, so the gold set reports the figure and the advice waits for a larger sample.
3. **Rates over the whole pool** (false fills, recall) are weighted by stratum; counts within a
   stratum are not, since each stratum is a simple random sample.
4. **A second rater.** A model rater labeled the same 200 entries blind on 23 December, without
   the resolver's answers, using PSGC and the entries' own fields, and its labels stay sealed
   until the human labels are done. Agreement between the two is reported with Cohen's κ, as a
   model rater, never as a second human. Where they disagree, the human label stands unless
   the disagreement is settled against PSGC or another source, as in the label review.

**Wrong-ZIP rate.** Set to the measured 1.3% (section 5). Overture keeps postcodes in a
separate field, so the gold set checks that field instead: the share of postcodes, among those
that name one town in the index, that name another town than the reviewer's true town. If its
interval doesn't overlap 0.4% to 3.8%, the rate is re-measured on a larger sample before v1.0.

## 10. Release results and the verdict audit

**v1.3.1 hold-out** (seed 7, run once per release; 50,000 per suite; generator 17, oracle 8; code
4fa6e9f; `benchmarks/r1_holdout.json`, `benchmarks/b0_holdout.json`), realistic / adversarial /
shifted:

| Figure | B0 | B0′ | R1 |
|---|---|---|---|
| town false-fill | 18.9% / 19.3% / 16.2% | 4.6% / 7.0% / 7.6% | 0.07% / 0.16% / 0.19% |
| town guess rate | 6.8% / 5.6% / 7.0% | 6.8% / 5.6% / 7.0% | 0.37% / 0.45% / 0.47% |
| town recall | 68.6% / 51.2% / 64.5% | 81.0% / 59.1% / 71.4% | 94.6% / 91.8% / 89.7% |
| barangay recall (R1) | | | 94.5% / 91.9% / 88.1% |
| province false-fill (R1) | | | 0.72% / 1.72% / 0.78% |

The v1.3.1 run records version 1.3.1 and a clean tree, and every synthetic release target holds
(the largest upper bound is 0.71% for guesses and 0.24% for wrong towns; the lowest recall
bound is 89.4%). Its suites equal v1.3.0's (same generator, oracle and seed; B0 and B0′ give
the same figures), so the change comes from R1 alone, through the fixes of the 28 December
review. Guesses fell from 14 / 31 / 24 to 11 / 27 / 22, recall and barangay recall are
unchanged, and R1 filled 90 / 127 / 153 fewer towns. Wrong towns went from 28 / 60 / 69 to
30 / 61 / 71. In the realistic suite both extra wrong towns are ZIP-only fills (823 to 856
such fills, 12 to 14 wrong). R1 now refuses a corrected town name that the ZIP contradicts,
and the ZIP alone then fills the town. ZIP-only fills stay below the adoption bar and are
recommended for review (section 7).

**v1.3.0 hold-out** (seed 7; 50,000 per suite; generator 17, oracle 8; code f32aa10), realistic /
adversarial / shifted:

| Figure | B0 | B0′ | R1 |
|---|---|---|---|
| town false-fill | 18.9% / 19.3% / 16.2% | 4.6% / 7.0% / 7.6% | 0.07% / 0.16% / 0.18% |
| town guess rate | 6.8% / 5.6% / 7.0% | 6.8% / 5.6% / 7.0% | 0.46% / 0.52% / 0.51% |
| town recall | 68.6% / 51.2% / 64.5% | 81.0% / 59.1% / 71.4% | 94.6% / 91.8% / 89.7% |
| barangay recall (R1) | | | 94.5% / 91.9% / 88.1% |
| province false-fill (R1) | | | 0.72% / 1.72% / 0.78% |

The v1.3.0 run recorded version 1.3.0 and a clean tree, and every synthetic release target held
(the largest upper bound is 0.78% for guesses and 0.23% for wrong towns; the lowest recall
bound is 89.4%). R1 filled 28 / 60 / 69 wrong towns. Generator 17 and oracle 8 follow the ZIP index
change of 27 December (NCR ZIPs 1205, 1208 and 1621), so these suites differ from v1.2.0's.
B0 and B0′ moved by up to 0.6 points, and the change from v1.2.0 below compares two different
suites. Against v1.2.0, R1's recall rose on the shifted suite (88.3%
to 89.7%) and the realistic suite (94.0% to 94.6%), its wrong-town rates stayed within 0.02
points, and its guess rates rose from 0.29% / 0.47% / 0.34% to 0.46% / 0.52% / 0.51%. The rules
behind the change are the audit rules of 27 December (CHANGELOG, 1.3.0), each measured on
its own on seed 3 before adoption (docs/decisions.md).

**v1.2.0 hold-out** (seed 7; 50,000 per suite; generator 16, oracle 7; code c206d08), realistic /
adversarial / shifted:

| Figure | B0 | B0′ | R1 |
|---|---|---|---|
| town false-fill | 18.8% / 19.1% / 16.1% | 4.5% / 6.8% / 7.3% | 0.09% / 0.15% / 0.17% |
| town guess rate | 7.2% / 5.8% / 6.4% | 7.2% / 5.8% / 6.4% | 0.29% / 0.47% / 0.34% |
| town recall | 68.5% / 51.6% / 64.7% | 80.8% / 59.6% / 71.6% | 94.0% / 91.8% / 88.3% |
| barangay recall (R1) | | | 93.5% / 91.6% / 86.7% |

The v1.2.0 run recorded version 1.2.0 and a clean tree, and its suites equal v1.1.0's (same
generator, oracle and seed; B0 and B0′ give the same figures), so the change from v1.1.0 is R1's
alone: recall rose from 90.7% / 89.9% / 84.7%, with the same wrong-town rates, after the owner's
rules of 24 December. A first v1.2.0 run on 27 December was stopped part-way because the working
tree had uncommitted code by then; its results were discarded, and only R1's evidence counts for
the realistic suite were seen (docs/decisions.md).

The v1.1.0 run's suites differ from v1.0.0's (generator 16 writes ZIPs for more towns, oracle 7
labels one province case differently), so the two runs aren't a like-for-like comparison; for the
record, v1.0.0 gave R1 0.08% / 0.13% / 0.23% wrong towns and 90.0% / 88.4% / 83.3% recall. Against
v0.2.0, v1.0.0 had moved only on the shifted suite (recall 83.5% to 83.3%, guesses 0.45% to
0.43%), from the leading-number ZIP fix. The v0.2.0 files had recorded 0.2.0.dev0 and, for B0, a
dirty tree (docs/decisions.md, 22 December).

**Verdict audit** (`src/ph_address/data/verdict_audit.json`, `make audit-verdicts`): development
seed 1, 20,000 cases per suite, pooled. Each (verdict, basis) is scored by whether the town
written after it is the true town, at a Bonferroni-adjusted level for the 19 (part, verdict,
basis) pairs; a pair clears when its lower bound is at least the 98% adoption bar. Kind: measured
on synthetic data, so it says how the checker behaves under the generator's assumed staff errors
(`staff:` weights, section 5), not on real staff.

Generator 17, oracle 8 (`src/ph_address/data/verdict_audit.json`):

| Part | Verdict, basis | Rows | Right | Cleared |
|---|---|---|---|---|
| town | keep, address-backed | 31,145 | 100.0% | yes |
| town | respell, address-backed | 2,351 | 99.8% | yes |
| town | correct, address-backed | 7,933 | 99.4% | yes |
| town | fill, address-backed | 5,714 | 99.8% | yes |
| town | keep, not contradicted | 6,509 | 85.6% | never (rests on the typist alone) |
| town | respell, not contradicted | 420 | 95.7% | never |
| barangay | keep, address-backed | 28,686 | 100.0% | yes |
| barangay | correct, address-backed | 5,390 | 99.9% | yes |
| barangay | fill, address-backed | 4,660 | 100.0% | yes |
| barangay | respell, address-backed | 1 | 100.0% | no (too few rows) |
| barangay | keep, not contradicted | 12,988 | 92.4% | never |
| province | keep, address-backed | 34,379 | 100.0% | yes |
| province | respell, address-backed | 4,961 | 100.0% | yes |
| province | correct, address-backed | 2,955 | 99.7% | yes |
| province | fill, address-backed | 5,232 | 99.8% | yes |
| province | keep, not contradicted | 8,874 | 93.2% | never |
| province | respell, not contradicted | 1,355 | 100.0% | never |
| province | correct, not contradicted | 12 | 83.3% | never |
| province | correct, none (typed town and province disagree) | 18 | 0.0% | never |

A lower part is judged inside the town that the town verdict writes, and its basis is at most the
town's. With no town, a province the address writes confirms a typed province but fills and
corrects nothing: on seed 1 such fills were 96% right, below the bar, because a lone province
word is often a street or a town's name.

## 11. Gold set results (23 December 2026)

Scored once by the rules in section 9 (`docs/decisions.md`, 23 December, has the table). Cautious
R1 on the typed line, as released (sealed answers): 5 of 116 wrong fills; pool-weighted, a median
of 1.3% with a 95% interval of [0.5%, 5.1%] (stratified Jeffreys; P(above 2%) 0.27). The figure
leans on the prior, because most of the weight sits in strata with no errors: under a uniform
prior the same data give 2.4% [0.8%, 7.2%], P(above 2%) 0.63. The point estimate is 0.5%. Rule 1:
16 of 37 withheld towns wrong, so cautious stays the default. Rule 2: 17 of 19 candidates right
where the line names its town, below the bar. Rule 4: the human and the model rater named the same
town on all 193 the human could place (on 5 of the 7 the human couldn't, the rater named one), κ
0.88 on whether the town is written. Postcode field: 8 of 144 wrong, 5.6% [2.8, 10.6], overlapping
the measured rate, so `wrong_zip` stays at 1.3%.


**Kit 2** (24 December 2026; 400 items sealed against R1 v1.1.0; `benchmarks/gold_set_2`): R1
filled 346 towns, 5 wrong, 1.4% weighted; stratified Jeffreys median 1.6%, 95% [0.6%, 3.5%],
P(above 2%) 0.32; uniform prior 2.0% [0.8%, 4.0%]. Gate 2: not shown. Withheld towns wrong 5
of 26. Without items that cross halves: 5 of 322, 1.5%.

## 12. Real-data figures quoted elsewhere

| Figure | Value | Source |
|---|---|---|
| PhilHealth rows with a listing matched to one PSGC town | 97.5% on the calibration half (2,945 of 3,019), 90.5% on the scoring half | `scripts/score_real.py` |
| R1 on full addresses (calibration half) | 0.0% wrong fills, 94.3% recall | `scripts/score_real.py` with the half changed |
| Damaged letters in PhilHealth entries | 1.5% (calibration half) | `scripts/gate0.py` |
| Blind label review | 88.0% agreement, κ 0.69 (reviewer and benchmark); scored under generator 11 and oracle 2 to 3 | Appendix B, Section B.5 (`reports/appendix_b.md`) |

## 13. Checking a dataset (24 December 2026)

The thresholds `ph_address.dataset` uses to turn a measurement of a user's file into advice.
They are judgment calls, not tuned; each is a named constant in `dataset.py`.

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Address-column cue score | 0.3 (mean of address cues per cell, 0 to 1) | `dataset.py` `ADDRESS_CUES` | policy | A column reads as free-text addresses at this score; other column kinds use the 60% match. |
| Column match | 60% of a column's values | `COLUMN_MATCH` | assumption | A column counts as town, province or ZIP when this share of its values is one. An address column needs a cue score of 30%. |
| ZIP break-even | 1.3% to 3% wrong ZIPs | `ZIP_BREAK_EVEN` | measured (section 7, `scripts/measure_switches.py`) | The advice turns the strict ZIP rule on when the share of ZIPs that disagree with the written town is above 3%, keeps it off below 1.3%, and calls it close between. Disagreement also counts wrong towns, so it is a rough guide. |
| Rows needed to advise on ZIPs | 30 | `MIN_ZIP_ROWS` | assumption | Rows with both a ZIP and a written town. |
| Informative words for a non-generic address | 2 | `consistency.py` `MIN_INFORMATIVE` | policy (owner's audit) | An address with fewer than two informative words is generic. Road, hall, purok, school, saint, chain-store, region and placeholder words, numbers and single letters are uninformative. Rows of a generic address raise no conflict and fill no other row. |
| Fill from the same street line | off by default | `ph-address check --fill-same-address` | policy | On synthetic seed 3 it was wrong in all 5 rows it filled, because the generator repeats street names across unrelated towns; measuring it needs real repeated addresses, which the public sources lack. Its fills are "not verified". |
| Town misspelling corrected | one letter, single-word names of at least 6 letters, no other town the written province or Metro Manila allows within two letters, no province name and no barangay of that province within one letter, and a written ZIP must name the corrected town | `resolve.py` `MIN_TOWN_TYPO`, `_misspelled_town` | measured (seed 3) | With the correction off and on, on identical cases: 383 more right towns, no wrong one, one guess (after the review of 28 December; v1.3.0 shipped a looser version that gave 520, 0 and 2 here but read misspelled barangays and provinces as towns). A first version that ignored the province added 11 guesses. |
| Foreign countries | a fixed list (Japan, USA, Hong Kong, Singapore, the Gulf states and others), less any name that is a PSGC town or province | `parse.py` `_FOREIGN` | policy | An address ending with one fills no town; Mexico (Pampanga) and Jordan (Guimaras) stay towns. |
| Rows on an Excel sheet | 1,048,575 below the header | `workbook.py` `MAX_SHEET_ROWS` | Excel's limit | A longer table goes to a CSV beside the workbook. |
| Spot-check size | 50 filled rows, simple random sample | `SPOT_CHECK` | policy | 0 wrong of 50 gives a Wilson upper bound of 7.1%; showing 98% precision takes about 190 with none wrong. |
| Notice threshold | 1% of rows (0.1% for personal data) | `NOTICE` | assumption | A problem enters the advice once it touches this share. |
| Comparison sample | 5,000 rows | `COMPARE_ROWS` | assumption | Settings and joins are compared on a random sample this large; the dataset check resolves about 750 rows a second (warm, one process, 16-thread laptop). |
| Sample file | 1,500 rows, seed 11, realistic suite | `notebooks/build/make_sample_file.py` | record | Synthetic only; 60% of rows keep the town in a separate, simulated hand-filled column. Seed 11 is used for nothing else. |

OSM figures: © OpenStreetMap contributors (ODbL). Overture figures: Overture Maps Foundation,
overturemaps.org.

## 14. The technical report and its figures (25 December 2026)

| What | Value | Where | Kind | Why |
|---|---|---|---|---|
| Report aggregates | counts from the release's hold-out run, by field, suite, kind of name, kind of damage, evidence, region and profile | `scripts/report_aggregates.py` → `benchmarks/holdout_detail.json` | record | The report and appendices read these committed counts, so they run from a clean clone and never regenerate seed 7; `make release` rewrites them. |
| Real-source profile | rows read and kept, rows dropped by reason, unfilled cells, text length, fields recorded | `scripts/eda_sources.py` → `benchmarks/eda_sources.json` | record | Aggregates only (OpenStreetMap data are ODbL). |
| Gold-set posterior | seed 20261223, 200,000 draws, Jeffreys prior per stratum | `scripts/score_gold.py` `SEED`, `DRAWS`; `viz/story_data.py` `GOLD_SEED` | convention | Fixed so that the published posteriors reproduce exactly; a test checks the two agree. |
| Figure title, subtitle, source | at most 72, 110 and 120 characters | `viz/plotly_theme.py` `TITLE_MAX`, `SUBTITLE_MAX`, `SOURCE_MAX` | policy | Longer text ran off a full-width figure in the old reports. |
| Figure size | 900 px wide, written at 2x as PNG | `viz/plotly_theme.py` `WIDTH`, `save(scale=2)` | policy | Readable on GitHub and in print. |
| Minimum group size in coverage figures | 200 addresses whose town the text identifies | `reports/build_main.py`, `reports/build_appendices.py` | policy | Smaller groups are listed with their counts in Appendix B, Table B4. |
