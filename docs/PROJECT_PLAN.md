# Project plan

## 1. Problem

Companies that send people or parcels to Philippine addresses (couriers, e-commerce sellers,
internet and utility installers, banks doing site visits, field sales teams) collect those
addresses as free text. The same barangay gets typed a dozen ways, provinces get read as towns,
and contact numbers end up in the address field. Before the data can be used for routing,
territory planning or reporting, someone has to work out which barangay, town and province each
address means. Today that is done by hand or with string matching that fills confident wrong
answers.

## 2. Users and decisions

| User | Decision the data feeds | What a wrong value costs | What a blank costs |
|---|---|---|---|
| Dispatch / logistics | which hub and route serves the address | failed delivery or visit, re-dispatch | one manual lookup before dispatch |
| Sales operations | territory and quota assignment | a rep chases an account outside their area | the account waits in a review queue |
| Analytics | coverage, demand and revenue by area | wrong numbers in reports | the row is excluded and counted as unresolved |
| Data stewards | cleaning the CRM's location columns | a correct typed value gets overwritten | the typed value is kept and flagged |

Because a wrong value is acted on and a blank is not, the product's rule is to fill only what
the text settles (ADR 2).

## 3. Goal and success criteria

Build a resolver that turns a free-text address into PSGC-coded barangay, town, province and
region, with the evidence for each value and a reason for every blank.

| Metric (per field, 95% Wilson interval) | Baseline B0 (realistic suite) | Target for v0.2 |
|---|---|---|
| Town false-fill rate | 18.2% | upper bound below 2% |
| Town recall on settled addresses | 73.2% | at least 85% |
| Barangay false-fill rate | 2.4% | upper bound below 2% |
| Barangay recall | 64.1% | at least 75% |
| Guess rate (fills the text didn't support) | 0.0% | below 0.5% |
| Throughput | not measured | 100,000 addresses in under 5 minutes on a laptop |

Value check (later, on real data): share of records that load into a CRM without manual edits,
and review hours per 10,000 records.

## 4. Scope

In scope: PSGC resolution of barangay, town, province and region; extraction of non-address text
(contacts, links, notes); checking values already typed in location columns; a CLI for files
and a Python API; a synthetic benchmark; technical reports.

Out of scope for v0.2: geocoding to coordinates, street-level validation, a hosted service,
languages other than English and Filipino address terms.

## 5. Data

| Source | Use | Risk |
|---|---|---|
| PSGC (PSA), via the `psgc` package, pinned | reference hierarchy, census population, ZIPs | editions change; pinned and recorded (ADR 4) |
| Synthetic addresses (this repo) | development and benchmark | not real-world accuracy; noise rates are assumptions |
| OpenStreetMap (later) | street names per barangay, hints | ODbL licence; hints only |
| Human-labelled sample (later) | real-world accuracy | needs authorised data and blind labelling |

## 6. Delivery plan (14 to 20 December 2026)

Each day ends with green tests and pushed commits. Each commit holds one related step, with a
Conventional Commits message.

### Day 1, Mon 14 Dec: foundation and benchmark
Phase: setup, data understanding, baseline.

- Repository, packaging, tooling, CI
- Reference layer: PSGC gazetteer, ZIP index, homonym index
- Synthetic generator: sampler, composer, renderer, oracle, staff simulator
- Evaluation: intervals, outcome metrics, plots
- B0 exact-match baseline, CLI
- Technical report 01: benchmark and B0 error analysis

### Day 2, Tue 15 Dec: ingestion and data contracts
Phase: data engineering.

- `feat(io)`: read CSV, XLSX and Parquet as text; detect Windows-1252
- `feat(contracts)`: pandera schemas for raw, standardized and resolved records
- `feat(extract)`: separate phones, emails, contact labels, links and notes from the address
- `test(extract)`: metamorphic test: injected contact text never changes admin output
- `docs(report)`: report 02, data-quality profile of the noisy suites

### Day 3, Wed 16 Dec: normalization and parsing
Phase: feature engineering.

- `feat(normalize)`: repair mojibake and lost `?` letters, expand labels, split glued words
- `feat(parse)`: read admin parts from the end of the address (country to barangay)
- `feat(parse)`: head parts (unit, floor, building, street, block and lot, purok)
- `test(parse)`: score segmentation against generator spans, F1 per slot

### Day 4, Thu 17 Dec: town resolution
Phase: modelling (rules with measured evidence).

- `feat(resolve)`: candidate towns with evidence levels (strong, tail, weak)
- `feat(resolve)`: treat a part as the province when another town of it is written
- `feat(resolve)`: rival checks; abstain when candidates disagree
- `docs(report)`: report 03, resolver vs B0, risk–coverage curve, ablation per rule

### Day 5, Fri 18 Dec: barangay resolution and a second baseline
Phase: modelling and evaluation.

- `feat(resolve)`: barangay matching with labels, numerals, `(Pob.)` and one-barangay towns
- `feat(baselines)`: B1 fuzzy matching with a province constraint
- `docs(report)`: update report 03 with barangay results and B1

### Day 6, Sat 19 Dec: value checking and calibrated confidence
Phase: modelling (ML) and evaluation.

- `feat(verdicts)`: keep, respell, fill, correct or flag typed values
- `feat(model)`: logistic model over evidence features for a calibrated confidence
- `docs(report)`: report 04, verdict confusion matrix, reliability diagram, expected
  calibration error

### Day 7, Sun 20 Dec: packaging and release
Phase: deployment.

- `feat(cli)`: `ph-address resolve input.csv` with a run report
- `build`: Dockerfile and a benchmark timing script
- `docs`: README results, model card, changelog
- `chore(release)`: tag v0.2.0

### After v0.2 (optional)
Real street names from OpenStreetMap in the generator; B2 baseline with libpostal or deepparse;
experiment tracking with MLflow; a small demo app.

## 7. Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Synthetic data differs from real data | targets met on paper only | state limits in every report; plan a blind human-labelled sample |
| The oracle has bugs | wrong labels, misleading scores | property tests on the generator; spot-check labels in each report |
| Rules overfit the synthetic suites | good scores, poor generalization | develop on seeds other than 7; report on seed 7 only |
| PSGC edition changes | answers shift | pinned edition, recorded in outputs |
| Scope grows | release slips | out-of-scope list above; extras go after v0.2 |
