# ph-address-intelligence

[![CI](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/wafvocal/ph-address-intelligence/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![PSGC](https://img.shields.io/badge/PSGC-2026--04--13-orange)

This project resolves free-text Philippine addresses to PSGC-coded barangay, town, province and
region, and when the text doesn't settle a field, it leaves the field blank and records why.

```
"PRK 2, BRGY TAGUMPAY, MUNICIPALITY OF GABALDON, 3131, NUEVA ECIJA, PHILIPPINES,"
        ↓   ph-address resolve (R1)
barangay: Tagumpay (PSGC 03…)   town: Gabaldon   province: Nueva Ecija   region: III
evidence: town written + its province + its ZIP        expectation: fill
```

> Status: v0.2 in development, alpha. The synthetic benchmark, the evaluation tools, two
> baselines and the evidence-based resolver R1 work today; report 02 compares them.

## Who this is for

Couriers, online sellers, installers, banks and field sales teams all collect addresses as free
text and then need to know which barangay and town each one is in, to route a visit, assign a
territory or count demand by area. A wrong barangay sends someone to the wrong place, while a
blank costs one manual lookup, and the whole design follows from that difference in cost.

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

## Results so far

The first resolver is B0, an exact-match baseline: it accepts a town when one comma-separated
part is exactly a town name in the written province. The figures are 50,000 synthetic addresses
per suite on the hold-out seed (7), generator version 3 (tag
[`bench-holdout-g3`](https://github.com/wafvocal/ph-address-intelligence/tree/bench-holdout-g3)
reproduces them; the generator has moved on since, and the next release re-runs them), with 95%
Wilson intervals. The guess
rate is the share of addresses whose town the text doesn't settle that still got a town.

| Suite | Field | Precision | False-fill rate | Recall | Guess rate |
|---|---|---|---|---|---|
| realistic | town | 81.3% [81.0, 81.7] | 18.6% [18.2, 19.0] | 73.4% | 9.2% [8.2, 10.4] |
| realistic | barangay | 97.6% | 2.4% | 63.6% | 0.8% |
| realistic | province | 97.9% | 2.1% | 91.8% | 5.3% |
| adversarial | town | 80.7% [80.3, 81.2] | 19.1% [18.7, 19.6] | 54.6% | 6.9% [6.2, 7.5] |
| shifted | town | 83.8% [83.4, 84.2] | 16.1% [15.7, 16.5] | 71.2% | 10.6% [9.7, 11.5] |

The intervals treat every address as independent, which holds for this generator's mix of
places but not for claims about places in general. Addresses from the same town or province
share their names, and B0's main error (reading a province as a town) works province by
province. Resampling whole towns puts the realistic town false-fill rate between 15.6% and
21.9%; resampling whole provinces puts it between 9.2% and 28.0%, about 24 times the width
shown here. The release targets are judged on this generator, not on places in general.

The adversarial suite holds only ambiguous place names, and the shifted suite doubles every
noise rate and adds a province-first layout. CI checks every push against a separate
development benchmark (`benchmarks/b0_dev.json`, seed 1), case by case, so the hold-out seed is
only used for releases.

![Most wrong towns come from provinces that share a town's name](reports/figures/b0_false_fill_by_name_kind.png)

On the realistic suite, 90% of B0's wrong towns are a province read as the town of the same
name. Towns in such provinces are filled wrongly about 56% of the time. Most of that is one
flaw in B0 itself, so the resolver will also be compared with B0′ (B0 without that flaw) and
an external tool, not just B0. The full analysis is in
[technical report 01](reports/01_baseline_benchmark.ipynb), and the targets are in the
[evaluation protocol](docs/EVALUATION.md#success-criteria-for-v02).

## Quick start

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
src/ph_address/
  reference/    PSGC gazetteer (pinned), ZIP index, homonym index, curated facts (CSV)
  synth/        sampler → compose → render → noise → oracle → staff simulator
  eval/         intervals, outcome metrics, tidy aggregations
  viz/          house chart theme, chart catalog (plotnine, Altair), results tables
  baselines/    B0 exact match and B0′
  io.py         reading address files as text, with a quarantine file
  extract.py    contacts, links, notes, landmarks and old addresses out of a cell
  normalize.py  encoding repair, labels, separators
  parse.py      roles read from the end: province, town, barangay, site
  resolve.py    R1: fills a field only when one place explains the text
  sources/      real public sets: PhilHealth, OpenStreetMap, Overture (manifests only)
  cli.py        ph-address synth | ingest | baseline | resolve | evaluate | compare | gate | fetch-philhealth
scripts/        gate0.py (real versus synthetic), score_real.py (resolvers on real addresses),
                build_real_sets.py
config/         generator settings (YAML, validated by pydantic)
reports/        technical reports (notebooks with outputs) and their figures
docs/           architecture, evaluation protocol, data sources, decisions, reviews
tests/          unit · property-based (Hypothesis) · integration (CLI)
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

## License

The code is [MIT](LICENSE). PSGC data comes through the `psgc` package (MIT), built from PSA
data; see [DATA_SOURCES.md](docs/DATA_SOURCES.md).
