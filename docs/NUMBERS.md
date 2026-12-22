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
| Cost of a wrong value | 49 (a blank costs 1) | `eval/gate.py` `COST_WRONG` | assumption | A failed visit against a two-minute lookup. Replace with the measured cost of a manual lookup ([EVALUATION.md](EVALUATION.md), "Rule adoption bar"). |
| Rule adoption bar | precision lower bound ≥ 98% | [EVALUATION.md](EVALUATION.md) | policy | 49 / (49 + 1). |

## 2. Statistics

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Confidence level | 95%, Wilson intervals | `eval/intervals.py` | convention | Wilson stays inside [0, 1] and covers well at small counts. |
| Minimum towns for a bootstrap | 20 | `eval/intervals.py` `MIN_CLUSTERS` | measured (simulation) | A percentile bootstrap over fewer clusters undercovers (83% at 5, 86% at 10). Groups below it get a Wilson interval and are named "too few to test". |
| Group comparisons | Bonferroni over the groups compared | `reports/report02_data.py` | convention | Many groups at once; each compared with the rest. |
| Exact test limit | 2,000 discordant pairs | `eval/compare.py` `EXACT_LIMIT` | convention | McNemar's test is exact (binomial) up to it, approximate beyond. |
| Generator-vs-real tolerance | within a factor of 2 | `eval/profile.py` `FACTOR` | policy | Pre-registered before gate 0. |
| Rare in both | below 1% | `eval/profile.py` `MIN_RATE` | policy | A feature rare in both sets counts as agreeing. |

## 3. Seeds and sizes

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Hold-out seed | 7 | `synth/config.py` `HOLDOUT_SEED`, `Makefile` | policy | Published numbers only, once per release. |
| Development seeds used | 1 (CI benchmark), 2 (gate 1, report 02), 3 (diagnosis), 4 (confirmation, 22 Dec), 5 (parser), 6 (confirmation, 21 Dec) | `Makefile`, [decisions.md](decisions.md) | record | A seed used to build or tune is no longer an untouched check. |
| Release size | 50,000 per suite | `Makefile` `RELEASE_N` | measured (power) | Passes a resolver with a true guess rate of 1% reliably ([EVALUATION.md](EVALUATION.md), power table). |
| Gate 1 size | 50,000 per suite, seed 2 | `Makefile` `GATE1_N`, `GATE1_SEED` | policy | Same size as the release. |
| CI benchmark | 5,000 per suite, seed 1 | `Makefile` `benchmark` | policy | Fast enough for every push. |
| CI report runs | 1,000 (report 01), 1,500 (report 02) | `.github/workflows/ci.yml` | policy | Only checks that the notebooks run. |

## 4. Versions

| Number | Value | Where | Meaning |
|---|---|---|---|
| `GENERATOR_VERSION` | 14 | `synth/generator.py` | Seeds the texts; bump when the same seed would write different cases. 13: wrong ZIPs; 14: calibrated site detail, 3% wrong ZIPs. |
| `ORACLE_VERSION` | 5 | `synth/expectations.py` | The labeling rules; bump when the same text gets a different label. 2-3: blind-review fixes; 4: truth-free barangay correction, MUNICIPALITY OF; 5: truth-free town correction, barangay known only where the reader lands. |

Both are recorded in every manifest and prediction file, and `ph-address gate` refuses a
baseline recorded under other versions.

## 5. The generator

All rates are probabilities per case, in `config/synth.yaml` unless a file is named.
`config/synth.yaml` and the defaults in `synth/config.py` are kept equal by a test.

### Site detail (`site:`), calibrated 22 December 2026

Each rate is the generator's first rate divided by the rate ratio measured against
Overture's typed address lines outside Metro Manila (231,620 lines; `scripts/gate0.py`).
After the change the ratios are 1.0 to 1.2, and by the pre-registered odds-ratio rule 7 of 10
features agree with PhilHealth's lists (3 of 10 before).

| Setting | Value | First rate | Ratio measured |
|---|---|---|---|
| `commercial_house_no` | 0.33 | 0.7 | house or lot number 2.1 |
| `residential_block_lot` | 0.10 | 0.5 | block and lot 4.8 |
| `residential_house_no` (when no block and lot) | 0.42 | 1.0 | house or lot number 2.1 |
| `residential_subdivision` | 0.15 | 0.6 | subdivision 4.1 |
| `rural_purok` | 0.29 | 0.7 | purok, sitio or zone 2.4 |
| `rural_sitio` | 0.125 | 0.3 | purok, sitio or zone 2.4 |

The shifted suite keeps the first rates (`DETAILED_SITE` in `synth/config.py`). Inside
Metro Manila the generator now writes somewhat fewer house numbers than Overture (ratio 0.7);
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
| `wrong_zip` | 0.03 | **measured**: 7 of 236 ZIPs that end a PhilHealth entry name another town than the listed one (3.0%, 95% interval 1.4% to 6.0%; both halves; counting only a ZIP at the end of the entry, since a leading four-digit number is usually a house number). Decided 22 December 2026. |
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
| `mojibake`, `question_mark_loss`, `replacement_char` | 0.2 / 0.1 / 0.2, given an Ñ | **measured**: together about half of texts with an Ñ, as in the 1.7% of PhilHealth entries with damaged letters (gate 0) |
| `drop_comma`, `extra_spaces`, `trailing_comma`, `newline_separator`, `underscore_separator`, `leading_null` | 0.15, 0.10, 0.10, 0.05, 0.02, 0.05 | assumption (PhilHealth ends 32.8% of entries with a stray comma against 10.1% generated) |
| `landmark`, `pii_contact`, `url`, `feasibility_note`, `form_labels`, `glued_words`, `zip_joined` | 0.06, 0.004, 0.003, 0.002, 0.03, 0.05, 0.1 | assumption |
| Contact after the address | 70% (`render.py`) | assumption |

The shifted suite doubles every content and surface noise rate (capped at 1), except the
style choices.

### Simulated staff columns (`staff:`)

Correct 0.55, correct variant 0.12, blank 0.12, nearby wrong 0.06, copy-paste 0.05, typo
0.04, homonym wrong 0.03, stale region 0.03. Kind: assumption (used for verdict evaluation
only, not for the resolver's scores).

## 6. The oracle (labels)

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Letters corrected in a misspelling | at most 2, no tie | `synth/expectations.py` `MAX_BARANGAY_EDITS` | policy | What a careful reader corrects with confidence. The generator's typos are one or two mistakes; a phonetic one can be two letters. R1 uses the same limit, so the benchmark can't grade this limit; the gold set can. |

## 7. The resolver (R1)

| Number | Value | Where | Kind | Why |
|---|---|---|---|---|
| Cautious mode | on by default | `resolve.py` `Resolver(cautious=True)`, `--permissive` | policy, decided 22 December 2026 | See section 9. |
| Barangay share guard | 0.1 | `resolve.py` `BARANGAY_SHARE` | tuned on the calibration half (21 Dec) | A lone name is held back when barangays elsewhere with that name have at least 10% of the town's population. Mostly superseded by cautious mode; it still decides in permissive mode. |
| ZIP-town match | fuzz ratio ≥ 85 | `resolve.py` `ZIP_TOWN_MATCH` | assumption | How close a misspelled written town must be to the ZIP's town. |
| Letters corrected in a barangay | at most 2, no tie | `resolve.py` `MAX_BARANGAY_EDITS` | policy | As in the oracle. |
| Shortest name corrected | 6 letters | `resolve.py` `MIN_FUZZY_LENGTH` | assumption | Shorter names are too close to each other. Numbered names are never corrected. |
| City short forms | QC, GENSAN, GEN SANTOS, CDO, SJDM | `resolve.py` `SHORT_FORMS` | policy | Forms that name exactly one city; written by the same author as the generator's list. |

## 8. Reference data and inputs

| Number | Value | Where | Kind |
|---|---|---|---|
| ZIP index province match | fuzz ratio ≥ 85 | `reference/zips.py` `PROVINCE_MATCH_MIN` | assumption |
| ZIP entries matched to one town | about 75% (about 330 towns have no ZIP) | [SYNTHETIC_DATA.md](SYNTHETIC_DATA.md) | measured |
| Longest cell read | 2,000 characters | `extract.py` `MAX_LENGTH` | policy: bounds the work |
| Longest address ingested | 1,000 characters | `io.py` `MAX_ADDRESS_LENGTH` | policy |
| Pause between downloads | 3 s | `sources/philhealth.py` `PAUSE_SECONDS` | policy: polite to the server |

## 9. Decisions of 22 December 2026 and what the gold set will decide

**Recall floor.** Kept at 70% for v0.2 (section 1). Gate 2 sets the real-data floor on Mon 28,
after measuring.

**Site detail.** Recalibrated (section 5); the earlier rates live on in the shifted suite.

**Style per source.** One generator mix, and the resolver must ignore style; tests check that
formatting doesn't change its answers. A style preset per source is future work.

**Entries without a town (cautious mode).** On the PhilHealth calibration half (which was
used to diagnose, so these are optimistic):

| Layout | Permissive | Cautious (default) |
|---|---|---|
| street only: wrong fills | 6.3% (4.1 to 9.6) | 2.1% (1.0 to 4.5) |
| street only: recall | 9.6% | 9.6% |
| street and town: recall | 86.7% | 73.7%, plus 468 towns sent to review, all right |
| street, town and province | 0.0% wrong, 94.3% | unchanged |

The tradeoff: R1 can't tell from one entry whether its last part is the town or a barangay,
but the person running it usually knows how a source is laid out. So the cost is handled in
three ways: a withheld town is kept in `review_city_code` (on the calibration half, 100% right
when the entry ends with its town and 4.5% right when it doesn't); `--permissive` restores
filling for a source known to end with its town; and on synthetic data the cost is 3 to 5
points of town recall (seed 3: 90.1%, 88.8%, 84.2%), well above the floor.

What the gold set (200 hand-checked PhilHealth addresses, Sun 27) can decide, fixed before
looking:

1. It can show cautious mode is needed: if permissive mode makes 3 or more wrong fills among
   the gold set's entries that leave the town out, cautious stays the default (3 wrong in up to
   about 50 such entries puts the lower 95% bound above 2%).
2. It can't show permissive mode is safe on its own: proving an upper bound under 2% takes
   about 190 such entries with no wrong fill, and 200 addresses hold far fewer. So permissive
   stays opt-in unless a larger hand-checked set says otherwise.
3. It measures the review column: the share of `review_city_code` values the reviewer
   confirms, by whether the entry ends with its town. If entries that end with their town are
   confirmed at 98% or more, the docs recommend `--permissive` for sources laid out that way.

**Wrong-ZIP rate.** Set to the measured 3.0% (section 5). The gold set will hold few ZIPs
(perhaps 40), too few to pin the rate (0 wrong in 40 still allows up to 8.8%), so it checks
rather than sets it: if its rate falls outside 1.4% to 6.0%, the rate is re-measured on a
larger hand-checked sample before v1.0.

## 10. Real-data figures quoted elsewhere

| Figure | Value | Source |
|---|---|---|
| PhilHealth rows with a listing matched to one PSGC town | about 90% (2,945 of 3,019 on the calibration half) | `scripts/score_real.py` |
| R1 on full addresses (calibration half) | 0.0% wrong fills, 94.3% recall | `scripts/score_real.py` with the half changed |
| Damaged letters in PhilHealth entries | 1.7% | gate 0, [decisions.md](decisions.md) |
| Blind label review | 88.0% agreement, κ 0.69 (reviewer and benchmark); scored under generator 11 and oracle 2 to 3 | report 02, section 5 |

OSM figures: © OpenStreetMap contributors (ODbL). Overture figures: Overture Maps Foundation,
overturemaps.org.
