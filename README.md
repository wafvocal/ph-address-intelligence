# ph-address-intelligence

[![CI](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![PSGC](https://img.shields.io/badge/PSGC-2026--04--13-orange)

This project resolves free-text Philippine addresses to PSGC-coded barangay, town, province and
region, and when the text doesn't settle a field, it leaves the field blank and records why.

```
"PRK 2, BRGY TAGUMPAY, MUNICIPALITY OF GABALDON, 3131, NUEVA ECIJA, PHILIPPINES,"
        ↓   ph-address resolve (R1)
barangay: Tagumpay (PSGC 03…)   town: Gabaldon   province: Nueva Ecija   region: III
evidence: named (the town as written, in the written province)        expectation: fill
```

> Status: v1.1. On 200 hand-checked real addresses R1 got 5 of the 116 towns it filled wrong
> (0.5% weighted; 95% upper bound 5.1%), against 9.2% for a careful fuzzy matcher. On 150,000
> held-out synthetic addresses it fills a wrong town 0.09% to 0.17% of the time and fills 85%
> to 91% of the towns the text settles. The synthetic labels follow the author's own rules, and
> 600 real addresses can't yet show the 2% target is met: on a second, sealed set of 400, R1 got
> 5 of 346 wrong (1.4% weighted; 95% upper bound 3.5%).

## Start here

| Notebook | What it does | Open |
|---|---|---|
| [**01 · Check your dataset**](notebooks/01_check_your_dataset.ipynb) | Give it a CSV, Excel, Parquet, JSON or text file and pick the address column. It profiles the file, runs R1, measures what each setting and extra column would change on your rows, says what to do next, and exports results, a review list and a sample to check by hand. Starts on a synthetic sample, so it runs as is. | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/01_check_your_dataset.ipynb) |
| [**02 · Try an address**](notebooks/02_try_an_address.ipynb) | Type one address and get each part, its PSGC code and how it was settled, then compare R1's two settings. | [![Open in Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/wafvocal/ph-address-intelligence/blob/main/notebooks/02_try_an_address.ipynb) |

The full study is the technical report [**main.ipynb**](main.ipynb) (also as
[main.html](main.html)): problem, data, method, results, limits and references, with every
number computed from committed files. Earlier detail is in the appendix reports
[01 · baseline benchmark](reports/01_baseline_benchmark.ipynb) and
[02 · resolver R1](reports/02_resolver_r1.ipynb).

## Who this is for

Data teams at banks, internet providers, insurers, online sellers and public programs hold
address tables typed as free text, and need each row's barangay and town to report by area,
assign territories, check a typed town field or prepare records for deduplication. A wrong
code misreports or misassigns a record, while a blank costs one manual lookup, and the whole
design follows from that difference in cost. It returns PSGC codes, not coordinates, so it
doesn't route deliveries on its own, and it runs offline, so addresses never leave the machine.

## Why it's hard

Typos turn out to be the easy part; most wrong answers come from names that belong to more than
one place:

| Trap | Example | What goes wrong |
|---|---|---|
| Province named like a town | `…, BALAGTAS, BULACAN` | Bulacan is also a town in Bulacan, so the province part matches as a town |
| Shared town names | `PUROK 2, SAN ISIDRO` | Many towns are named San Isidro. Without a province, any answer is a guess |
| Towns named like provinces | `…, QUEZON` | Quezon City, Quezon province, and towns named Quezon in several provinces |
| Barangays named like towns | `BAYBAY, …` | A barangay in many towns, and a city in Leyte |
| Formatting | `Sampaguita_Ave,_Prk-5,_…` · `ParaÃ±aque` · `BARANGAY 11` (for II) | Separators, encoding damage, OCR |
| Text that isn't an address | `… \| CONTACT PERSON: … 0917…` · map links · survey notes | Personal data and notes typed into the address field |

## Results (v1.1)

Hold-out seed 7, 50,000 synthetic addresses per suite, generator version 16, oracle version 7,
run once for this release (`make release`; [technical report 02](reports/02_resolver_r1.ipynb)).
Town figures with 95% Wilson intervals. "Wrong" is the share of filled towns that are wrong; a
guess is a town filled where the text doesn't say which town is meant.

| Suite | Resolver | Wrong towns | Guesses | Towns filled, of those the text settles |
|---|---|---|---|---|
| realistic | B0 (exact match) | 18.8% [18.4, 19.2] | 7.2% [6.4, 8.2] | 68.5% |
| realistic | B0′ (B0 without its flaw) | 4.5% [4.3, 4.7] | 7.2% [6.4, 8.2] | 80.8% |
| realistic | **R1** | **0.09% [0.07, 0.13]** | **0.29% [0.15, 0.54]** | **90.7%** |
| adversarial | B0′ | 6.8% [6.5, 7.1] | 5.8% [5.2, 6.4] | 59.6% |
| adversarial | **R1** | **0.15% [0.11, 0.19]** | **0.48% [0.34, 0.69]** | **89.9%** |
| shifted | B0′ | 7.3% [7.0, 7.6] | 6.4% [5.8, 7.2] | 71.6% |
| shifted | **R1** | **0.17% [0.14, 0.22]** | **0.34% [0.21, 0.56]** | **84.7%** |

R1 meets every release target on every suite (wrong towns and guesses under 2% at the upper
bound, towns filled over 70% at the lower bound). It also fills the barangay on 85% to 92% of
addresses that settle it, with 0.02% or fewer wrong. Against methods not built around these
labels (fuzzy matching, the `psgc` package's parser, a learned model), see the comparison in
[report 02](reports/02_resolver_r1.ipynb) and [WRITEUP.md](docs/WRITEUP.md). The adversarial suite holds only ambiguous
place names; the shifted suite doubles every noise rate, adds a province-first layout and
heavier site detail.

![R1 against the baselines](reports/figures/r1_error_rates.png)

**On real addresses** (PhilHealth's facility lists, scored against each listed town;
`scripts/measure_real.py`): with the full address, 0.0% to 0.2% wrong fills and 94% of towns
filled. Entries that leave the town out are R1's weak spot: 1.8% wrong fills on the half not
used to design that rule (upper bound 4.2%; both halves were used to diagnose earlier fixes, so
these figures are optimistic), so by default R1 sends a lone, unsupported town name
to a review column instead of filling it. **On a hand-checked gold set** of 200 real business
addresses (Overture), cautious R1 as released got 5 of 116 typed-line towns wrong: 0.5% weighted
to the whole source, and a stratified Bayesian estimate of 1.3% with a 95% upper bound of 5.1%, so
200 addresses can't show the 2% target is met. Most of those lines leave the town out, so R1 fills
only 8.8% of their towns; the rest stay blank or go to review. Four of the five were a bug, since fixed, that read a leading house number as a
ZIP; the gold set found the bug, so it can't confirm the fix. The towns cautious mode withholds
were wrong 43% of the time, which is why it withholds them.

**What the numbers can't show:** the generator, the labels and the resolver were written by the
same author, so their blind spots can agree; a blind human review of 300 labels (generator 11, oracle 2 to
3) agreed on 88% of fill-or-blank decisions (κ 0.69), about as often as two people agree with
each other (85%, κ 0.62).

### Decisions in brief

- **A blank beats a wrong answer.** A wrong town is priced at 49 blanks, which puts the bar for
  any rule that fills a value at 98% precision ([EVALUATION.md](docs/EVALUATION.md)).
- **Labels come from the text alone.** A field is `fill`, `either` or `abstain` depending on
  what a careful reader could conclude; filling an ambiguous field counts as a guess even when
  it happens to be right.
- **Synthetic data is calibrated to real data.** Site detail and the wrong-ZIP rate are measured
  on real entries; every other rate is listed as an assumption in
  [NUMBERS.md](docs/NUMBERS.md), with its source.
- **Districts are out of scope.** A Manila district counts as the City of Manila; other
  districts are left blank.
- **The hold-out seed runs once per release**; development uses other seeds, and each one used
  to tune is recorded ([decisions.md](docs/decisions.md)).

## Quick start

The two notebooks in [Start here](#start-here) need only `uv sync` locally, or nothing in
Colab. From the command line:

```bash
git clone https://github.com/wafvocal/ph-address-intelligence && cd ph-address-intelligence
uv sync --all-groups --all-extras

# a development run (any seed but 7, which is the hold-out)
uv run ph-address synth --n 5000 --seed 1 --out data/dev/realistic
uv run ph-address baseline data/dev/realistic/cases.parquet --out data/dev/b0.parquet
uv run ph-address evaluate data/dev/realistic/cases.parquet data/dev/b0.parquet --slices town

# B0′, the fairer baseline, and reading your own address file as text
uv run ph-address baseline data/dev/realistic/cases.parquet --out data/dev/b0p.parquet --prime
uv run ph-address ingest my_addresses.csv --column address --out data/ingested

# the resolver, R1 (cautious: a town named by a lone, unsupported part goes to the
# review_city_code column; add --permissive when every entry ends with its town)
uv run ph-address resolve data/dev/realistic/cases.parquet --out data/dev/r1.parquet
# check a typed town column against the addresses, and triage each row
uv run ph-address check data/dev/realistic/cases.parquet --out data/dev/checked.parquet

# the same as a small JSON API (or: docker build -t ph-address . && docker run -p 127.0.0.1:8000:8000 ph-address)
uv run ph-address serve --port 8000
curl -s localhost:8000/resolve -d '{"address": "BRGY SAN CARLOS, LIPA CITY, BATANGAS"}'
```

`make benchmark` runs all three development suites and `make gate` checks them against
`benchmarks/b0_dev.json`, which is what CI does on every push. `make release` produces the
published hold-out numbers, 50,000 cases per suite, and takes a few minutes. Open
`reports/01_baseline_benchmark.ipynb` in VS Code or Jupyter to rerun the analysis.
`ph-address fetch-philhealth` and `scripts/gate0.py` rebuild the real-data checks; the data
itself is downloaded at run time, never committed (see [DATA_SOURCES.md](docs/DATA_SOURCES.md)).

## How the benchmark works

```
GoldSampler ──► compose ──► render ──► surface noise ──► Oracle ──► StaffSimulator
true PSGC       what gets   text +      format only       fill /     typed values
place + site    written     spans       (case, commas,    either /   with a known error
(pop-weighted)  (content    (gold       PII, mojibake)    abstain    (verdict scoring)
                noise)      segments)
```

Each synthetic address starts from a real PSGC barangay. The generator records which facts end
up in the text, and an oracle uses those facts to decide whether each field should be filled
(`fill`), may be filled (`either`) or should stay blank (`abstain`). That way a resolver gets
credit for staying blank on an ambiguous address, and a correct guess still counts as a guess.
Details: [docs/SYNTHETIC_DATA.md](docs/SYNTHETIC_DATA.md).

## Repository layout

```
main.ipynb      the technical report (main.html: the same, as a web page; figures/: its figures)
notebooks/      START HERE: 01 check your dataset, 02 try an address, a synthetic sample file
                (build/ holds the scripts that write and run them)
reports/        technical reports 01 (baseline) and 02 (R1), executed, with their figures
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
  synth/        sampler → compose → render → noise → oracle → staff simulator
  eval/         intervals, outcome metrics, the predictions contract, release gates
  baselines/    B0 exact match and B0′, fuzzy and psgc-package baselines, M1 learned model
  viz/          house chart theme, chart catalog (plotnine, Altair), results tables
  sources/      real public sets: PhilHealth, OpenStreetMap, Overture (manifests only)
benchmarks/     recorded results: hold-out runs, outside baselines, gold sets 1 and 2 (hashed)
scripts/        one-off measurements: real-data scoring, gold-set scoring, gates 0 and 3,
                outside baselines, model training, the settings' effects, PSGC edition diffs
config/         generator settings (YAML, validated by pydantic)
docs/           write-up, architecture, evaluation, every number (NUMBERS.md), decisions
tests/          unit · property-based (Hypothesis) · integration (CLI, API, gates)
```

## Documentation

- [Architecture](docs/ARCHITECTURE.md): pipeline stages, data contracts, module boundaries
- [Synthetic data](docs/SYNTHETIC_DATA.md): how the generator and its labels work
- [Evaluation protocol](docs/EVALUATION.md): metrics, success criteria, hold-out policy, adoption bar
- [Data sources](docs/DATA_SOURCES.md): each reference dataset with its version and license
- [Visual style](docs/VISUAL_STYLE.md): chart rules, chart catalog and colors
- [Numbers and settings](docs/NUMBERS.md): every number and setting that changes a result,
  with where it lives and whether it was measured, chosen or assumed
- [Decisions log](docs/decisions.md): dated decisions and results, including corrections
- [Decision records](docs/adr/): the reasoning behind design choices
- [Design reviews](docs/reviews/): independent reviews and what was done about each finding

## Development

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). Run
`uv sync --all-groups --all-extras` to set up the environment and `uv run pre-commit install` to
enable the commit hooks. `make lint`, `make typecheck` and `make test` run the same checks as CI,
and commit messages follow [Conventional Commits](https://www.conventionalcommits.org/).

## Data and privacy

The repository has no real addresses or personal data. The real public sets used for checks
(PhilHealth's facility lists, OpenStreetMap, Overture places) are downloaded at run time,
keep only address fields, and are never committed; only aggregate figures are published. The synthetic contact lines use
placeholder names and phone numbers that are mostly zeros. If you run the resolver on real
data, you need the authority to process it under the Philippine Data Privacy Act (RA 10173).

## Data

PSGC data comes through the `psgc` package, built from PSA data; see [DATA_SOURCES.md](docs/DATA_SOURCES.md).
