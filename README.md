# ph-address-intelligence

[![CI](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![PSGC](https://img.shields.io/badge/PSGC-2026--04--13-orange)

**Resolving free-text Philippine addresses to official place codes, and abstaining when the
text is ambiguous.**

Organizations in the Philippines store addresses as free text, but reporting, territory
assignment and record matching need each address's barangay and town as codes from the
Philippine Standard Geographic Code (PSGC). This project provides a resolver, R1, that fills
those codes only when one place explains the text, leaves a field blank with its reason when
the text is ambiguous, and reports how often its answers are wrong. It runs entirely on the
user's own computer.

![Wrong towns per 1,000 towns filled, by method](figures/fig03_wrong_towns.png)

*Figure 1. Wrong towns per 1,000 towns filled on 150,000 synthetic test addresses. Exact
matching fills 161 to 191 wrong towns per 1,000; R1 fills 0.9 to 1.7.*

## Start here

| | What it is | Open |
|---|---|---|
| [**Technical report**](main.ipynb) | The full study: problem, data, method, results, limitations and references ([web page](main.html)) | [notebook](main.ipynb) |
| [**01 · Check your dataset**](notebooks/01_check_your_dataset.ipynb) | Profile a CSV, Excel, Parquet, JSON or text file of addresses, run R1, see what each setting would change, and export results, a review list and a sample to check by hand | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/01_check_your_dataset.ipynb) |
| [**02 · Try an address**](notebooks/02_try_an_address.ipynb) | Type one address and see each part, its PSGC code and how it was settled | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/02_try_an_address.ipynb) |

Run locally, nothing leaves your computer. In Colab, an uploaded file goes to Google's servers.

## Key results

| Test | Measure | Exact matching | R1 |
|---|---|---|---|
| Synthetic hold-out set, 3 suites of 50,000 addresses | Wrong towns per 1,000 towns filled | 161 to 191 | 0.9 to 1.7 |
| | Ambiguous addresses given a town anyway | 5.8% to 7.2% | 0.29% to 0.48% |
| | Settled towns filled correctly | 52% to 69% | 85% to 91% |
| Gold set 1: 200 hand-checked business addresses | Wrong towns among towns filled | 19 of 85 (corrected exact matching) | 5 of 116 |
| Gold set 2: 400 hand-checked business addresses | Wrong towns among towns filled | not run | 5 of 346 |

On synthetic data R1 meets every release target: wrong towns and guesses under 2% at the upper
end of the 95% interval, and coverage over 70% at the lower end. On gold set 1 it filled fewer
wrong towns than all four alternatives tested there, including fuzzy matching and a learned
model. Two results remain open. The 600 hand-checked addresses cannot yet show that R1's real
error rate stays under 2% (95% upper bound 3.5% on gold set 2), and because real business lines
usually omit the town, R1 filled only about 9% of their towns. Section 7 of the
[technical report](main.ipynb) gives every figure with its interval.

## The problem

One name can belong to several places. Bulacan is a province and also a town inside it, so
`BALAGTAS, BULACAN` invites a reader to take the province for the town; 91% of the wrong towns
filled by exact matching arise this way. Many towns are named San Isidro, and Quezon is a city,
a province and the name of several towns. Of the 1,656 towns in the PSGC, 366 share their name
with another town, and 4,019 barangay names occur in more than one town.

A wrong code and a blank code have unequal costs. A blank costs one manual lookup. A wrong code
silently sends a visit, a report or a record to the wrong place. The project prices a wrong
town at 49 blanks, so a rule is worth applying only if it is right at least 98% of the time,
and a resolver that abstains on ambiguous text is preferable to one that guesses.

## Method in brief

R1 separates contact details and notes from the address, repairs encoding and formatting, reads
the parts of the address from the end, and fills a town only when the rest of the text supports
one candidate: the written province, the ZIP code, or a barangay found in only one of the
candidate towns. Each fill records its evidence. A lone town name with no support goes to a
review column instead of being filled.

R1 is evaluated in three ways. A synthetic benchmark labels what the text itself settles, so
abstaining on ambiguous text earns credit and a correct guess still counts as a guess. Three
public sources of real addresses (PhilHealth's facility lists, OpenStreetMap and Overture Maps
places) calibrate the benchmark and check the resolver. Two hand-checked samples of real
business addresses measure its errors on real text. The hold-out test set is generated and
scored once per release, after the code is frozen. Section 4 of the
[technical report](main.ipynb) describes the method in full.

## Limitations

- **The real-data evidence is still small.** The 2% target is met on synthetic data; on real
  addresses the interval still reaches above it.
- **The synthetic labels and the resolver share an author,** so their blind spots may agree. A
  blind review of 300 labels agreed with them on 88% of decisions (Cohen's κ 0.69), about as
  often as the reviewer agreed with a second, independent rater.
- **Districts are out of scope.** A Manila district counts as the City of Manila; other
  districts are left blank.
- **Barangay accuracy is measured only on synthetic data,** because no real source records the
  barangay separately.
- **One PSGC edition** (13 April 2026). A barangay moved to another town after that edition
  resolves to its old town.

## Installation and use

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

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

From the command line, a typed town column can be checked against the addresses, and the
resolver is available as a small JSON API:

```bash
uv run ph-address ingest my_addresses.csv --column address --out data/ingested
uv run ph-address check data/ingested/records.parquet --address address --typed town --out data/checked.parquet

uv run ph-address serve --port 8000  # or: docker build -t ph-address . && docker run -p 127.0.0.1:8000:8000 ph-address
curl -s localhost:8000/resolve -d '{"address": "BRGY SAN CARLOS, LIPA CITY, BATANGAS"}'
```

To reproduce the evaluation, `make benchmark` and `make gate` run the development suites as CI
does on every push, `make release` produces the hold-out results (seed 7, once per release), and
`uv run python reports/build_main.py` rebuilds the technical report from the committed results.
The real sources are downloaded at run time by `ph-address fetch-philhealth` and the scripts in
`scripts/`, checked against recorded checksums, and never committed.

## Repository layout

```
main.ipynb      the technical report (main.html: the same as a web page; figures/: its figures)
notebooks/      01 check your dataset, 02 try an address, a synthetic sample file
                (build/ holds the scripts that write and run them)
reports/        appendices A (exact matching) and B (R1 in detail), the manuscripts and builders
src/ph_address/
  resolve.py    R1: fills a field only when one place explains the text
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
  viz/          the report's figures (Plotly) and the appendix charts (plotnine)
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

The repository contains no real addresses or personal data. The real sources keep only address
fields, stay outside the repository, and contribute only aggregate figures. OpenStreetMap data
are © OpenStreetMap contributors (Open Database License). The PSGC is read through the `psgc`
package, built from Philippine Statistics Authority data. Anyone who runs the resolver on real
customer data needs the authority to process it under the Philippine Data Privacy Act of 2012
(Republic Act No. 10173).

## How to cite

Citation details are in [CITATION.cff](CITATION.cff); GitHub's "Cite this repository" button
formats them in APA and BibTeX.

## Development

`uv run pre-commit install` enables the commit hooks. `make lint`, `make typecheck` and
`make test` run the same checks as CI, and commit messages follow
[Conventional Commits](https://www.conventionalcommits.org/).
