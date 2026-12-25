# ph-address-intelligence

[![CI](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![PSGC](https://img.shields.io/badge/PSGC-2026--04--13-orange)

**Resolving free-text Philippine addresses to official place codes, and abstaining when the
text is ambiguous.**

Reporting by area, assigning territories and matching records all require the barangay and town
of each address as codes from the Philippine Standard Geographic Code (PSGC), yet organizations
in the Philippines commonly store addresses as free text. This repository provides a resolver,
R1, that fills these codes only when exactly one place is consistent with the text, leaves a
field blank with its reason when the text is ambiguous, and reports how often its answers are
wrong; the resolver runs entirely on the user's own computer.

![Wrong towns per 1,000 towns filled, by method](figures/fig03_wrong_towns.png)

*Figure 1. Wrong towns per 1,000 towns filled on 150,000 synthetic test addresses. Exact
matching fills 161 to 191 wrong towns per 1,000; R1 fills 0.9 to 1.7.*

## Start here

| | What it is | Open |
|---|---|---|
| [Technical report](main.ipynb) | The full study: problem, data, method, results, limitations and references ([web page](main.html)) | [notebook](main.ipynb) |
| [01 · Check your dataset](notebooks/01_check_your_dataset.ipynb) | Profile a CSV, Excel, Parquet, JSON or text file of addresses, run R1, see what each setting would change, and export results, a review list and a sample to check by hand | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/01_check_your_dataset.ipynb) |
| [02 · Try an address](notebooks/02_try_an_address.ipynb) | Type one address and see each part, its PSGC code and how it was settled | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/02_try_an_address.ipynb) |

When the notebooks run locally, no data leave the user's computer; in Colab, an uploaded file is
sent to Google's servers.

## Key results

The table compares R1 with exact matching, which assigns a town whose name appears verbatim in the
text, and with its corrected form, which adds a rule for province names that are also town names.
The synthetic hold-out set comprises three suites of 50,000 addresses each (realistic,
adversarial and shifted), generated and scored once per release.

| Test | Measure | Exact matching | R1 |
|---|---|---|---|
| Synthetic hold-out set, 3 suites of 50,000 addresses | Wrong towns per 1,000 towns filled | 161 to 191 | 0.9 to 1.7 |
| | Ambiguous addresses given a town anyway | 5.8% to 7.2% | 0.3% to 0.5% |
| | Towns identified by the text, filled correctly | 52% to 69% | 85% to 91% |
| Gold set 1: 200 hand-checked business addresses | Wrong towns among towns filled | 19 of 85 (corrected exact matching) | 5 of 116 |
| Gold set 2: 400 hand-checked business addresses | Wrong towns among towns filled | not run | 5 of 346 |

On synthetic data, R1 meets every release target, the thresholds that a release must pass: the
upper 95% bounds for wrong towns and for guesses (towns filled where the text is ambiguous) stay
below 2%, and the lower bound for coverage stays above 70%. On gold set 1 its
proportion of wrong towns was lower than that of each of the four alternative methods applied to
the same addresses, including fuzzy matching and a learned model. Two limitations apply to the
real-data results. The 600 hand-checked addresses are too few to show that R1's real error rate
stays below 2% (95% upper bound, 3.5% on gold set 2). Because the street lines of real business
addresses usually omit the town, R1 filled the correct town for only about 9% of them, weighted
to the composition of the source. Section 7 of the [technical report](main.ipynb) gives every
figure with its interval.

## The problem

The main obstacle to converting addresses automatically is that a single name can refer to
several places. Of the 1,656 towns in the PSGC, 366 share their name with another town, and 4,019
barangay names occur in more than one town. Nine towns are named San Isidro, and the name Quezon
refers to a city, a province and several towns. Bulacan is both a province and a town within it,
so an address ending in `BALAGTAS, BULACAN` admits a reading in which the province is taken for
the town. In the realistic test suite, 91% of the wrong towns assigned by exact matching arise in
this way.

The two possible failures of a resolver have unequal consequences. A blank field costs one manual
lookup, whereas a wrong code is rarely detected and can send a visit, a report or a record to the
wrong place. The evaluation assumes that a wrong town costs as much as 49 blanks. Under that
assumption, a filling rule is worth applying only if it is correct more than 98% of the time.
Guesses on ambiguous text are correct far less often, so a resolver that abstains costs less than
one that guesses.

## Method in brief

R1 separates contact details and notes from the address, repairs encoding and formatting, and
reads the components of the address from the end. It then considers every town whose name
matches a component (the candidates) and fills a town only when the rest of the text supports a
single candidate, through the written province, Metro Manila, the ZIP code, a barangay that
exists in only one candidate town, or wording such as "City of". Each fill is stored with the
evidence that produced it. A town name written without any such support is placed in a review
column for a person to confirm.

The evaluation combines three sources of evidence. A synthetic benchmark labels each field by
what a careful reader could conclude from the text alone, so that leaving an ambiguous field
blank is scored as correct, and filling it is scored as a guess even when the value happens to be
right. Three public sources of real addresses (PhilHealth's facility lists, OpenStreetMap and
Overture Maps places) calibrate the generator's typing patterns and test the resolver on real
text, and two hand-checked samples of real business addresses measure its errors on
real text. The synthetic hold-out set is generated and scored once per release, after the code is
frozen. Section 4 of the [technical report](main.ipynb) describes the method in full.

## Limitations

The results carry six limitations, discussed in Sections 8 and 9 of the
[technical report](main.ipynb):

- The 2% target is met on synthetic data, but on real addresses the 95% interval still extends
  above it.
- The synthetic labels and the resolver share an author, so their blind spots may coincide. In a
  blind review of 300 labels, a reviewer agreed with them on 88% of decisions (Cohen's κ = 0.69),
  about as often as the reviewer agreed with a second, independent rater.
- The release targets cover the town field only. R1's province error rate is several times its
  town rate (7.5 to 17 per 1,000 provinces filled across the three test suites), as Appendix B
  reports.
- Districts are out of scope: a district of Manila is assigned to the City of Manila, and the
  districts of other cities are left blank.
- Barangay accuracy is measured only on synthetic data, because no real source records the
  barangay as a separate field.
- R1 reads one PSGC edition (13 April 2026), so an address that names a transferred barangay with
  its former town resolves to that former town.

## Installation and use

The package is tested on Python 3.11 and 3.12 and installed with [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/wafvocal/ph-address-intelligence && cd ph-address-intelligence
uv sync --all-groups --all-extras
```

To resolve your own file, open notebook 01, or call the same functions from Python:

```python
from ph_address import dataset

data = dataset.load("my_addresses.csv", column="address")  # CSV, Excel, Parquet, JSON or text
results = dataset.run(data)  # cautious by default; run(data, cautious=False) fills lone towns
dataset.export(data, results, "my_results")  # results, review list and a spot-check sample
```

The command-line tool can check a typed town column against the addresses. It can also serve the
resolver as a small JSON API:

```bash
uv run ph-address ingest my_addresses.csv --column address --out data/ingested
uv run ph-address check data/ingested/records.parquet --address address --typed town --out data/checked.parquet

uv run ph-address serve --port 8000  # or: docker build -t ph-address . && docker run -p 127.0.0.1:8000:8000 ph-address
curl -s localhost:8000/resolve -d '{"address": "BRGY SAN CARLOS, LIPA CITY, BATANGAS"}'
```

The evaluation is reproduced as follows:

- `make benchmark` and `make gate` run the synthetic development sets (seeds other than the
  hold-out seed 7), as CI does on every push;
- `make release` produces the hold-out results, once per release; and
- `uv run python reports/build_main.py` and `uv run python reports/build_appendices.py` rebuild
  the technical report and its appendices from the committed results.

The real sources are downloaded at run time by `ph-address fetch-philhealth` and the scripts in
`scripts/`, checked against recorded checksums, and never committed.

## Repository layout

```
main.ipynb      the technical report (main.html: the same as a web page; figures/: its figures)
notebooks/      01 check your dataset, 02 try an address, a synthetic sample file
                (build/ holds the scripts that write and run them)
reports/        appendices A (exact matching) and B (R1 in detail), the manuscripts and builders
src/ph_address/
  resolve.py    R1: fills a field only when exactly one place is consistent with the text
  dataset.py    a whole file checked: profile, outcomes, settings, advice, exports (notebook 01)
  explain.py    one address as a table, and the settings compared (notebook 02)
  io.py         reading address files as text (csv, tsv, txt, xlsx, parquet, json), quarantine
  extract.py    contacts, links, notes, landmarks and old addresses out of a cell
  normalize.py  encoding repair, labels, separators
  parse.py      roles read from the end: province, town, barangay, site
  verdicts.py   value checking: a verdict on a typed town against the address
  triage.py     routes each row (ready, not verified, needs checking, missing)
  api.py        a small JSON API over resolve and check (`ph-address serve`)
  cli.py        ph-address synth | ingest | baseline | resolve | check | serve | evaluate | gate | ...
  reference/    PSGC gazetteer (pinned), ZIP index, homonym index, curated facts (CSV)
  synth/        the synthetic benchmark: sampler, composer, renderer, noise, oracle
  eval/         intervals, outcome metrics, the predictions contract, release gates
  baselines/    exact match, corrected exact match, fuzzy match, psgc parser, learned model
  viz/          the reports' figures (Plotly), house style and manuscript builder
  sources/      real public sets: PhilHealth, OpenStreetMap, Overture (manifests only)
benchmarks/     recorded results: hold-out runs, rival methods, gold sets 1 and 2 (hashed)
scripts/        measurements on real data, gold-set scoring, report aggregates, model training
config/         generator settings (YAML, validated by pydantic)
docs/           architecture, evaluation, every number (NUMBERS.md), decisions, reviews
tests/          unit, property-based (Hypothesis) and integration tests
```

## Documentation

- [Technical report](main.ipynb): the study in full, with references
- [Evaluation protocol](docs/EVALUATION.md): metrics, targets, hold-out policy, adoption bar
- [Numbers and settings](docs/NUMBERS.md): every number and setting that changes a result, with
  its source and whether it was measured, chosen or assumed
- [Data sources](docs/DATA_SOURCES.md): each dataset with its version, license and handling
- [Synthetic data](docs/SYNTHETIC_DATA.md): how the generator and its labels work
- [Architecture](docs/ARCHITECTURE.md): pipeline stages and module boundaries
- [Visual style](docs/VISUAL_STYLE.md): the rules every figure follows
- [Decisions log](docs/decisions.md) and [decision records](docs/adr/): dated decisions and
  their reasons, including corrections
- [Reviews](docs/reviews/): independent reviews and what was done about each finding

## Data and privacy

The repository contains no real addresses or personal data. The real sources are reduced to
their address fields, kept outside the repository, and represented here only by aggregate
figures. OpenStreetMap data
are © OpenStreetMap contributors (Open Database License). The PSGC is read through the `psgc`
package, built from Philippine Statistics Authority data. Anyone who runs the resolver on real
customer data needs a lawful basis to process it under the Philippine Data Privacy Act of 2012
(Republic Act No. 10173).

## How to cite

Citation details are in [CITATION.cff](CITATION.cff); GitHub's "Cite this repository" button
formats them in APA and BibTeX.

## Development

`uv run pre-commit install` enables the commit hooks. `make lint`, `make typecheck` and
`make test` run the same checks as CI, and commit messages follow
[Conventional Commits](https://www.conventionalcommits.org/).
