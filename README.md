# ph-address-intelligence

[![CI](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![PSGC](https://img.shields.io/badge/PSGC-2026--04--13-orange)

**A resolver that turns free-text Philippine addresses into official place codes, and leaves a
field blank when the text could mean more than one place.**

Reporting by area, assigning territories and matching records need the barangay and town of each
address as codes from the Philippine Standard Geographic Code (PSGC), yet many Philippine
organizations store their addresses as typed text. R1, the resolver in this repository, runs on
your own computer, fills a code when exactly one place fits the text, and reports how often its
codes are wrong.

![Of every 1,000 towns filled, exact matching gets 189 wrong and R1 about 1, on synthetic addresses](figures/readme_wrong_towns.png)

## What R1 returns

| Typed address | Exact name matching | R1 |
|---|---|---|
| `BRGY SAN CARLOS, LIPA CITY, BATANGAS` | Batangas City (wrong: the province read as a town) | barangay San Carlos, City of Lipa, Batangas |
| `BALAGTAS, BULACAN` | Bulacan (wrong: the province read as a town) | Balagtas, Bulacan |
| `PUROK 2, SAN ISIDRO` | blank | blank, with its reason: nine towns share the name |

Each code R1 fills is stored with its evidence, such as "town written" or "ZIP code only", so a
reviewer can accept the low-risk fills and check the rest.

## Start here

| | What you can do | Open |
|---|---|---|
| [Technical report](main.ipynb) | Read the full study: data, method, results, limitations ([web page](main.html)) | [notebook](main.ipynb) |
| [01 · Check your dataset](notebooks/01_check_your_dataset.ipynb) | Run R1 on your own CSV, Excel, Parquet, JSON or text file and export the results, a review list and a sample to check by hand | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/01_check_your_dataset.ipynb) |
| [02 · Try an address](notebooks/02_try_an_address.ipynb) | Type one address and see each part, its code and the evidence behind it | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/02_try_an_address.ipynb) |

Run locally, the notebooks keep your data on your computer; in Colab, an uploaded file goes to
Google's servers.

## Results

| Test | Measure | Exact matching | R1 |
|---|---|---|---|
| Synthetic hold-out set, 3 suites of 50,000 addresses | Wrong towns per 1,000 towns filled | 162 to 193 | 0.7 to 1.9 |
| | Ambiguous addresses given a town anyway | 5.6% to 7.0% | 0.4% to 0.5% |
| | Identifiable towns filled correctly | 51% to 69% | 90% to 95% |
| Gold set 1: 200 hand-checked business addresses | Wrong towns among towns filled | 19 of 85 (corrected form) | 5 of 116 |
| Gold set 2: 400 hand-checked business addresses | Wrong towns among towns filled | (R1 alone was scored) | 5 of 346 |

R1 meets the three release targets on every synthetic suite: wrong towns and guesses below 2% at
the upper 95% bound, and coverage above 70% at the lower bound. On gold set 1, R1 had the lowest
proportion of wrong towns among five methods, including fuzzy matching and a learned model. Two
limits apply on real data:

- 600 hand-checked addresses leave R1's real error rate uncertain (95% upper bound 3.5% on gold
  set 2, against the 2% target);
- business street lines usually omit the town, so R1 filled the correct town for about 9% of
  them, weighted to the source.

The [technical report](main.ipynb) gives every figure with its interval (Section 7).

## Why addresses are hard to code

Matching addresses by name goes wrong because one name can mean several places, and the PSGC
holds many such names: 366 of its 1,656 towns share their name with another town, and 4,019
barangay names occur in more than one town. Bulacan is both a province
and a town within it, and 91% of the wrong towns that exact matching assigns in the realistic
suite come from reading a province as a town.

When the text fits more than one place, leaving the field blank costs one manual lookup, while a
wrong code can send a visit, a report or a record to the wrong place and usually goes unnoticed.
The evaluation assumes that a wrong town costs as much as 49 blanks, so a filling rule lowers
the expected cost only when it is right more than 98% of the time, and guesses on ambiguous text
are right far less often.

## How R1 works

![The six steps from a raw address file to PSGC codes](figures/fig01_pipeline.png)

R1 separates contact details and notes from the address, repairs encoding and formatting, and
reads the parts from the end: country, ZIP code, province, town, barangay. It then keeps the
towns whose names match a part of the address and fills one when the rest of the text supports
it, through the written province, Metro Manila, the ZIP code, a barangay found in one candidate
town, or wording such as "City of". A town name written alone, with all such support absent, goes to a review
column for a person to confirm.

The evaluation uses three kinds of data:

1. **A synthetic benchmark** whose labels record what a careful reader could conclude from the
   text alone, so a blank on an ambiguous address scores as correct and a fill scores as a guess.
   Its hold-out set is generated and scored once per release, after the code is frozen.
2. **Three public sources of real addresses** (PhilHealth facility lists, OpenStreetMap and
   Overture Maps places), used to calibrate the generator and test R1 on real typing.
3. **Two hand-checked samples** of 600 real business addresses, with R1's answers locked before
   checking began.

## Limitations

- On real addresses, the 95% interval for R1's error rate still reaches above the 2% target.
- The synthetic labels and the resolver share an author. In a blind review of 300 labels, a
  second person agreed with them on 88% of decisions (Cohen's κ = 0.69).
- The targets cover towns. R1's province error rate is 7.2 to 17 per 1,000 provinces filled,
  several times its town rate (Appendix B).
- Districts are outside R1's scope: a district of Manila is assigned to the City of Manila.
- Barangay accuracy is measured on synthetic data, because every real source here keeps barangays inside the address text.
- R1 reads the PSGC of 13 April 2026, so a barangay written with the town it left resolves to
  that former town.

Sections 8 and 9 of the [technical report](main.ipynb) discuss each one.

## Installation and use

Tested on Python 3.11 and 3.12; installed with [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/wafvocal/ph-address-intelligence && cd ph-address-intelligence
uv sync --all-groups --all-extras
```

Resolve a file from Python, as notebook 01 does:

```python
from ph_address import dataset

data = dataset.load("my_addresses.csv", column="address")  # CSV, Excel, Parquet, JSON or text
results = dataset.run(data)  # cautious by default; run(data, cautious=False) fills lone towns
dataset.export(data, results, "my_results")  # results, review list and a spot-check sample
```

Or use the command line, which can also check typed town, barangay and province columns and serve
a small JSON API:

```bash
uv run ph-address ingest my_addresses.csv --column address --out data/ingested
uv run ph-address check data/ingested/records.parquet --address address --typed town --typed-barangay barangay --typed-province province --out data/checked.parquet
uv run ph-address check data/ingested/records.parquet --address address --typed town --typed-barangay barangay --workbook data/verdicts.xlsx --out data/checked.parquet
uv run ph-address compare-runs data/checked_old.parquet data/checked.parquet --key case_id --out data/changes.csv
uv run ph-address serve --port 8000
curl -s localhost:8000/resolve -d '{"address": "BRGY SAN CARLOS, LIPA CITY, BATANGAS"}'
```

To reproduce the evaluation:

| Command | What it does |
|---|---|
| `make benchmark`, `make gate` | Score the synthetic development sets, as CI does on every push |
| `make release` | Score the hold-out set (seed 7), once per release |
| `uv run python reports/build_main.py` | Rebuild the technical report from the committed results |
| `uv run python reports/build_appendices.py` | Rebuild appendices A and B |

The real sources are downloaded at run time (`ph-address fetch-philhealth` and the scripts in
`scripts/`), checked against recorded checksums, and kept out of the repository.

## Repository layout

```
main.ipynb      the technical report (main.html: web page; figures/: its figures)
notebooks/      01 check your dataset, 02 try an address (build/: the scripts that write them)
reports/        appendices A (exact matching) and B (R1 in detail), manuscripts and builders
src/ph_address/
  resolve.py    R1: fills a field when exactly one place fits the text
  dataset.py    a whole file checked: profile, outcomes, settings, advice, exports
  explain.py    one address as a table, and the settings compared
  io.py         reading address files as text (csv, tsv, txt, xlsx, parquet, json)
  extract.py    contacts, links, notes, landmarks and old addresses out of a cell
  normalize.py  encoding repair, labels, separators
  parse.py      parts read from the end: province, town, barangay, site
  street.py     the Street column: the address with its settled places taken out
  consistency.py  rows sharing an address: conflicting typed towns, fills from the same street
  workbook.py   Excel output, the verdict workbook, a change report between two runs
  validate.py   row checks: the barangay in its town, the province the town's own
  verdicts.py   verdicts on typed town, barangay and province columns against the address
  triage.py     routes each row (ready, not verified, needs checking, missing)
  api.py, cli.py  JSON API and the ph-address command
  reference/    PSGC gazetteer (pinned), ZIP index, shared-name index
  synth/        the synthetic benchmark: sampler, composer, noise, oracle
  eval/         intervals, metrics, release gates
  baselines/    exact match, corrected exact match, fuzzy match, psgc parser, learned model
  viz/          the reports' figures (Plotly), house style, manuscript builder
  sources/      PhilHealth, OpenStreetMap, Overture (download manifests)
benchmarks/     recorded results: hold-out runs, other methods, gold sets 1 and 2 (hashed)
scripts/        measurements on real data, gold-set scoring, report aggregates
docs/           architecture, evaluation, every number (NUMBERS.md), decisions, reviews
tests/          unit, property-based (Hypothesis) and integration tests
```

## Documentation

| Document | Contents |
|---|---|
| [Evaluation protocol](docs/EVALUATION.md) | Metrics, targets, hold-out policy |
| [Numbers and settings](docs/NUMBERS.md) | Every number and setting, with its source and whether it was measured, chosen or assumed |
| [Data sources](docs/DATA_SOURCES.md) | Each dataset with its version, license and handling |
| [Synthetic data](docs/SYNTHETIC_DATA.md) | How the generator and its labels work |
| [Architecture](docs/ARCHITECTURE.md) | Pipeline stages and module boundaries |
| [Visual style](docs/VISUAL_STYLE.md) | The rules every figure follows |
| [Decisions](docs/decisions.md), [ADRs](docs/adr/) | Dated decisions and their reasons, corrections included |
| [Reviews](docs/reviews/) | Independent reviews and what was done about each finding |

## Data and privacy

The repository holds code, synthetic data and aggregate figures, while the real sources are
reduced to their address fields and kept on the analyst's computer. OpenStreetMap data are ©
OpenStreetMap contributors (Open Database License), and the PSGC is read through the `psgc`
package, built from Philippine Statistics Authority data. Running the resolver on customer
addresses requires a lawful basis under the Philippine Data Privacy Act of 2012 (Republic Act No.
10173).

## Citation and development

[CITATION.cff](CITATION.cff) holds the citation details; GitHub's "Cite this repository" button
formats them in APA and BibTeX. For development, `uv run pre-commit install` enables the commit
hooks, `make lint`, `make typecheck` and `make test` run the CI checks, and commit messages follow
[Conventional Commits](https://www.conventionalcommits.org/).
