# Architecture

## Target pipeline

```
raw file ─► ingest ─► extract_extras ─► normalize ─► parse ─► resolve (evidence gate) ─► verdicts ─► write
            record_id   PII, URLs,       encoding,    parts:    town / barangay /           check typed   resolved +
            run_id      notes, old       labels,      unit…     province + evidence +       values        exceptions +
                        address          glued words  street    reason codes                              run report
```

Each stage hands its output to the next as a table with fixed columns. The zones below are the
design; the one enforced in code today is the predictions table handed to the evaluation
(`ph_address.eval.contracts`, checked before any scoring):

| Zone | Contents | Rule |
|---|---|---|
| raw | the input as read, every column as text | never modified; recoverable byte for byte |
| standardized | cleaned address text + extracted extras | extras never reach the parser or any geocoder |
| resolved | PSGC codes and names, `evidence`, `rule_id`, `confidence`, versions | one row per `record_id` per `run_id` |
| exceptions | rows routed to people: conflicts, unsettled, master gaps | with a reason code |

Every predictions file carries its provenance (package version, a hash of the cases it read,
the generator and oracle versions) inside the Parquet metadata and in a readable
`*.provenance.json` beside it. Per-row run IDs and the git SHA are not written yet.

## Module map

| Package | Status | Responsibility |
|---|---|---|
| `ph_address.text` | done | folding and comparison keys (never written to output) |
| `ph_address.reference` | done | PSGC gazetteer (pinned), ZIP index, homonym index, curated facts as CSV |
| `ph_address.synth` | done | synthetic benchmark (see [SYNTHETIC_DATA.md](SYNTHETIC_DATA.md)) |
| `ph_address.eval` | done | intervals, outcome table, metrics |
| `ph_address.baselines` | B0 and B0′ done | baselines the resolver must beat; B0′ is B0 without its province-as-town flaw |
| `ph_address.extract` | done | separate PII, links, notes, old address from the address |
| `ph_address.normalize` | done | mojibake, form labels, glued words, line breaks |
| `ph_address.parse` | done | tail-first admin read, head parsing into parts |
| `ph_address.resolve` | R1 done | candidates, evidence levels (named, named+zip, named+barangay, barangay, zip); fills only what one place explains; barangay within the settled town (numbered names, glued parts, misspellings of up to two letters); cautious by default: an unsupported lone town goes to `review_city_code` (`--permissive` to fill it) |
| `ph_address.verdicts` | done | check a typed town against the address: keep / respell / fill / correct / flag, each with its basis (address-backed or only not contradicted); `RecordChecker` also checks typed barangay and province columns, each judged inside the town the town verdict writes |
| `ph_address.workbook` | done | Excel output: tables as sheets with a CSV fallback past Excel's row limit and text kept as text; a change report between two runs (`ph-address compare-runs`); the verdict workbook (`ph-address check --workbook`: Summary, By place, Ready, Spot check) |
| `ph_address.consistency` | done | rows sharing an address: a note when they were typed with different towns (generic addresses exempt), and, with `--fill-same-address`, a blank town filled from rows of the same street line (basis "same address", not verified) |
| `ph_address.street` | done | the Street column: the address with the settled town, province, region, country, barangay and ZIP taken off the ends of its parts; fillers dropped, notes and landmarks moved last, contacts left out; a lossless check (every word accounted for) holds on generated addresses |
| `ph_address.validate` | done | row checks: a filled row's barangay lies in its town (or a Manila district of it), its town is a PSGC town, and its province is the town's own; `dataset.run` writes them in `row checks`, and a test holds R1's synthetic output to zero problems |
| `ph_address.triage` | done | route each record by its verdicts (the worst part when barangay or province are typed): ready, not verified (rests on the typist alone), needs checking, missing; a review queue grouped by unique address; a verdict counts as ready only if a reference audit (`src/ph_address/data/verdict_audit.json`, `make audit-verdicts`) clears it at the adoption bar; `triage_parts` routes a row by its worst part, and a part blank on purpose leaves it ready |
| `ph_address.api` | done | a small JSON API over resolve and check (`ph-address serve`, Dockerfile) |
| `ph_address.io` | done (run report planned) | readers (csv/tsv/txt/xlsx with a chosen sheet/parquet/json/jsonl, cp1252), a quarantine file, content-hash record IDs |
| `ph_address.explain` | done | one address as a table, and the two settings compared (`notebooks/02_try_an_address.ipynb`) |
| `ph_address.dataset` | done | a whole file checked: column guessing, a profile of what it writes, R1's outcomes and why rows have no town, each setting and extra column measured on the user's rows, advice, exports and a hand spot-check (`notebooks/01_check_your_dataset.ipynb`) |
| `ph_address.viz` | done | the technical report's figures in one Plotly house style (`plotly_theme`, `story`), the numbers they read from committed results (`story_data`), and the manuscript builder that turns `reports/*.md` into executed notebooks (`manuscript`) |
| `ph_address.sources` | done | real public sets: PhilHealth lists, OpenStreetMap, Overture places, each with a checksummed manifest (see [DATA_SOURCES.md](DATA_SOURCES.md)) |

## Engineering choices

Configuration is an explicit object, validated by pydantic and passed to the functions that need
it, so no code reads module-level globals at run time.

Runs are deterministic: random seeds are set per record, and anything learned from data is saved
as a versioned artifact instead of being refitted on whatever file is being processed.

Everything runs on one machine for now, because a few hundred thousand rows fit comfortably in
pandas or DuckDB. A distributed engine would only be added behind an adapter, and only after a
benchmark shows it's needed.

There is no geocoder: R1 returns PSGC codes, not coordinates, and the tests never call the
network.
