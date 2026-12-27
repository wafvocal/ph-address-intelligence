# Changelog

Notable changes go here, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
format. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.3.1] - 2026-12-28

Hold-out (seed 7, 50,000 per suite, generator 17, oracle 8, code 4fa6e9f; the same suites as
v1.3.0): R1 town false-fill 0.07% / 0.16% / 0.19%, guess rate 0.37% / 0.45% / 0.47% (v1.3.0:
0.46% / 0.52% / 0.51%), recall 94.6% / 91.8% / 89.7%; every synthetic release target met.

### Fixed
- A one-letter town correction is skipped when the name is one letter from a province's name
  or from a barangay of the written province, or when a written ZIP names another town:
  "PUROK 1, TAMBOGON, CEBU 6011" had filled Tabogon, and "GUBAT, SORSOGOM" had sent Sorsogon
  to review. On seed 3 the correction adds 383 right towns, with none wrong and one guess.
- City wording names a city only: "PUROK 1 SAN MIGUEL CITY", which names a Manila district,
  had filled the City of Manila and is now left blank.
- A name after a house number in the part before the barangay is tried after the written
  barangay's correction: "45 SAN JOAQUIN, SANTOLN, PASIG CITY" is Santolan.
- Barangay respelling skips only province names and towns of the same province: "SAN SIMON,
  CURRIMAO" is San Simeon again.
- The single-barangay rule applies where corrections are allowed, so the cautious mode sends a
  lone "ADAMS" to review.
- Typed values: a typed province that disagrees with the typed town needs checking; a typed
  barangay must lie in a Manila district the address writes; "QC" typed as a town and
  "BATANGAS PROVINCE" typed as a province are read; a number read from a file is a typed value.
- Outputs: control characters in an Excel cell become spaces and a cell holds at most 32,767
  characters; `compare-runs` refuses a key with repeated values; `check` refuses the per-part
  options without a typed barangay or province, before writing anything; the same-address
  fill leaves a row whose typed province names another province; the Street column reports
  text cut past 2,000 characters as lost.

## [1.3.0] - 2026-12-27

Hold-out (seed 7, 50,000 per suite, generator 17, oracle 8, code f32aa10): R1 town false-fill
0.07% / 0.16% / 0.18%, guess rate 0.46% / 0.52% / 0.51%, recall 94.6% / 91.8% / 89.7%; every
synthetic release target met. The suites differ from v1.2.0's (generator 17, oracle 8).

### Added
- Excel output (`workbook.write_xlsx`, `dataset.export(..., xlsx=True)`), the verdict workbook
  (`ph-address check --workbook`) and a change report between two runs
  (`ph-address compare-runs`).
- A town misspelled by one letter is read when no other town the written province allows is
  close: 520 more right towns, no wrong ones and two guesses (seed 3, 20,000 per suite).
- An address ending with a foreign country fills no town and reports the country.
- `ph-address check --consistent-ready` counts a typed value that the address leaves
  uncontradicted as ready (off by default).
- Same-address consistency (`ph_address.consistency`): `ph-address check` notes rows of one
  address typed with different towns (generic addresses exempt), and `--fill-same-address`
  fills a blank town from rows of the same street line, as "not verified".
- The Street column (`ph_address.street`, `street` in `dataset.run`): the address with its
  settled places taken out, fillers dropped, notes last and contacts left out, with a check
  that no word is lost.
- Typed barangay and province columns are checked (`verdicts.RecordChecker`,
  `ph-address check --typed-barangay --typed-province`), and a row is routed by its worst
  part (`triage.triage_parts`); the verdict audit scores every part.
- `ph_address.validate`: row checks (the barangay in its town, the province the town's own),
  written by `dataset.run` in a `row checks` column; R1's synthetic output is held to zero
  problems by a test.
- A town with a single barangay (Adams, Kalayaan) fills it.
- Emails and labeled account or customer numbers are separated as contacts; spreadsheet error
  values (`#NAME?`, `#REF!`) are dropped; every CSV export is formula-safe.

### Fixed
- R1 leaves the town blank when a town that shares its province's name is written twice and
  the ZIP belongs to another town of that province, unless a written barangay supports it.
- Periods glued between words are split ("ST.ERMITA", "BULACAN.3022").
- "San Andres (Bukid)" is read as Manila's Santa Ana district, and a Manila district written
  after a street word backs the City of Manila.
- A town written with its wording at the end of a part, without a comma before it ("Sta Cruz
  1205 Makati City"), is read as the town, with its own ZIP.
- A barangay of two or more words after a house number is found ("COR 315 STA CRUZ").
- Barangay respelling skips province and town names.
- The ZIP index kept NCR areas in the wrong city: 1205 and 1208 are Makati's, 1621 Pateros's.
  Generator 17, oracle 8.

## [1.2.0] - 2026-12-27

Hold-out (seed 7, 50,000 per suite, generator 16, oracle 7, code c206d08): R1 town false-fill
0.09% / 0.15% / 0.17%, guess rate 0.29% / 0.47% / 0.34%, recall 94.0% / 91.8% / 88.3% (v1.1.0:
90.7% / 89.9% / 84.7% on the same suites); every synthetic release target met.

### Added
- `main.ipynb`, the technical report: abstract, problem statement, related work, data sources,
  methodology with a pipeline figure, data preparation (filtering counts, missing values),
  results, reliability, discussion, conclusion, recommendations, reproducibility statement and
  APA references. Every number comes from committed files (`ph_address.viz.story_data`), so it
  runs from a clean clone; `main.html` and `figures/` are exported with it
  (`reports/build_main.py`).
- A Plotly house style (`ph_address.viz.plotly_theme`, `ph_address.viz.story`) with nine
  figures, after three expert reviews of the old report charts
  (`docs/reviews/2026-12-25-chart-critique.md`). Plotly and Kaleido join the `report` extra.
- `scripts/eda_sources.py` (aggregate profile of the real sources) and
  `scripts/report_aggregates.py` (counts from the stored v1.1.0 hold-out run).
- Gold kit 2: 400 hand-labeled items sealed against v1.1.0 (`benchmarks/gold_set_2`,
  `scripts/score_gold.py 2`). R1: 5 of 346 wrong, 1.4% weighted, 95% upper bound 3.5%; gate 2
  still not shown.
- A switch panel in `notebooks/02_try_an_address.ipynb`: what each setting changes for your
  addresses (`explain.compare_switches`) and what it did on seed 3, with the break-even share
  of wrong ZIPs (`scripts/measure_switches.py`, `data/switch_effects.json`).
- `notebooks/01_check_your_dataset.ipynb` and `ph_address.dataset`: check a whole file. Guesses
  the address, town, province and ZIP columns; profiles what the rows write; runs R1 and says
  why rows have no town; measures each setting and each extra column on the user's rows; checks
  ZIPs against written towns; gives advice; exports results, a review list (most repeated texts
  first) and a random spot-check, and scores the spot-check once filled in. Starts on a
  synthetic sample file (`notebooks/sample_addresses.csv`).
- The reader takes TSV, plain text (one address per line), JSON and JSON Lines, and a chosen
  Excel sheet; an old `.xls` is refused with advice.

### Changed
- `docs/VISUAL_STYLE.md` rewritten for the Plotly style and its twelve rules.
- The technical report's prose is now a manuscript (`reports/main_text.md`) rewritten in a
  journal register after two editorial reviews; `ph_address.viz.manuscript` builds it, and the
  appendices, into notebooks, refusing any placeholder without a value.
- Reports 01 and 02 are rebuilt as Appendices A (exact matching) and B (R1 in detail): all three
  fields, regions, address profiles, every kind of damage, the label review and the gold-set
  errors, with three new figures. They read committed results only, so they no longer
  regenerate the hold-out set when run. The plotnine and Altair charts, their modules and the
  libraries are removed (ADR 0007 supersedes ADR 0006); `make release` now also writes the
  report aggregates, and CI executes all three reports.
- The technical report's limitations and recommendations include R1's province error rate (7.5
  to 17 per 1,000 provinces filled), which has no release target. `docs/WRITEUP.md` now points
  to `main.ipynb`, which replaces it; the v1.0 write-up stays at tag `v1.0.0`.
- The README is rewritten in the same register as the report.
- The user notebooks are numbered and listed first: `notebooks/01_check_your_dataset.ipynb`
  and `notebooks/02_try_an_address.ipynb`; their builders moved to `notebooks/build/`. The README
  opens with a Start here table linking both, with Colab buttons.
- Rules from the project owner's observations (no company data used): a poblacion no longer
  backs a town whose name is also a common barangay's; when two towns are written a barangay
  decides, otherwise no town; a province cut short at the end is read; the reverse reading
  keeps to a written province.
- A town written right before its province with no comma ("SAN MANUEL TARLAC 2309") is read,
  the project owner's rule. `Resolver(strict_zip=True)` adds their ZIP rule (a ZIP alone fills
  nothing unless backed): off by default, since it pays only when 3% to 5% or more of a
  source's ZIPs are wrong, and independent of cautious mode.

### Fixed
- Three faults in the owner's unreleased rules: a name labeled a barangay was read as a town
  written before its province; a review candidate from the reverse reading stopped the
  province-cut-short and town-before-province rules from running ("CAINTA, RIZA"); a part
  labeled a barangay counted as a rival town.
- The reader numbers JSON Lines rows by their lines, keeps integers beside nulls in JSON, and
  reads UTF-16 text files; the dataset check's join advice keeps columns already joined, and
  its spot-check scorer reads files re-saved by Excel.
- The PhilHealth wrong-ZIP interval is 0.4% to 3.8% (3 of 228) wherever it is quoted, and the
  strict ZIP rule needs two avoided wrong towns on the realistic suite and three on the
  adversarial suite to pay.
- The wrong-fills-by-region comparison counted correct guesses as wrong fills; Appendix B and
  `main.ipynb` count wrong fills only.
- `docs/DATA_SOURCES.md` dated all PhilHealth lists 30 November 2026; two are dated 30 September.

## [1.1.0] - 2026-12-23
Hold-out results (seed 7, 50,000 per suite, generator 16, oracle 7): R1 town false-fill 0.09% /
0.15% / 0.17%, guess rate 0.29% / 0.48% / 0.34%, recall 90.7% / 89.9% / 84.7% (realistic /
adversarial / shifted), every synthetic release target met. The suites differ from v1.0.0's, so
the two aren't a like-for-like comparison. Real data: unchanged gold-set result (5 of 116
wrong, 0.5% weighted, 95% upper bound 5.1%); R1 beats fuzzy matching and an exact matcher on
the same items, and a learned model ties it where both fill. A second gold set of 400 items,
sealed against this release, is being labeled.
### Added
- Outside baselines: B1 fuzzy matching and B2 the `psgc` package's parser
  (`ph-address baseline --method fuzzy|psgc`), and M1, a learned candidate scorer
  (`scripts/train_model.py`, the `model` extra). Results in `benchmarks/outside_baselines.json`:
  on the gold set's typed lines R1 is wrong on 0.5% (weighted), M1 on 4.4%, B1 on 9.2%. Paired
  on the same items R1 beats B1 and B0′ clearly; M1's errors are all on lines R1 withholds, and
  on the items both fill neither is wrong.
- `ph-address resolve --workers N` (24 s with one process and 14 s with 4 on 20,000 addresses, start-up included), request ids and
  `GET /metrics` in the API, and `docs/PSGC_UPDATES.md` with `scripts/psgc_diff.py`.

### Fixed
- A ZIP written after the town without a comma ("QUEZON CITY 1105") made every field blank.
- `ph-address serve` and `check` failed outside the repo folder; the verdict audit now ships
  with the package.
- A review candidate from the reverse reading could contradict a city named outright.
- Ingest cut rows or crashed on unquoted commas; a one-column file now keeps the whole address.
- Real addresses in tests and docs replaced by made-up ones.
- The ZIP index dropped 467 of 1,783 PHLPost entries; 1,549 now match, through the entry's city
  or a single close spelling where its own name fails (generator 16). A ZIP alone still fills a
  town only on the 1,316 entries matched by name.
- Labeling (oracle 7): a part read as the province that isn't the true province doesn't settle
  the province ("DARUBBA, QUEZON" is Quezon, Isabela).
- Barangay populations were keyed differently from the barangay index for names with Roman
  numerals; no case changed.

- Ingest refuses a quote left open (it swallowed the rest of the file) and, in CSV files, a column name
  used twice (it crashed), naming the file's line; a ZIP glued after a place is split off even when
  another ZIP or the country follows.
- The town-clustered bound is the wider of Wilson's and the cluster bootstrap's: the bootstrap
  alone undercovered rare events.

### Added
- `notebooks/try_an_address.ipynb` and `ph_address.explain`: type an address and get a table of
  each part as read, what it resolves to in PSGC with its code, and how it was settled, followed
  by short notes on the limits (why there is no district, and the rest).
- Precision on `fill` cases and `either` coverage beside precision; an upper bound that resamples
  whole towns beside each Wilson bound.
- `crosses_halves`: OSM and Overture rows whose locality names a town of the other half.
- The gold-set labels, with hashed Overture ids and no address text, and `scripts/score_gold.py`,
  which rebuilds the default's figures from them (`docs/GOLD_SET.md`).

### Security
- GitHub Actions pinned by commit; the Docker examples bind to 127.0.0.1; soupsieve upgraded.

## [1.0.0] - 2026-12-23
Hold-out results (seed 7, 50,000 per suite, generator 15, oracle 6): R1 town false-fill 0.08% /
0.13% / 0.23%, guess rate 0.29% / 0.40% / 0.43%, recall 90.0% / 88.4% / 83.3% (realistic /
adversarial / shifted), every synthetic release target met. Real data: on a hand-checked gold
set of 200 addresses, R1's default got 5 of the 116 towns it filled wrong (0.5% weighted; posterior
median 1.3%, 95% upper bound 5.1%), so
the real-data target (gate 2) is reported as not shown; see `docs/decisions.md`, 23 December.
### Added
- The gold set's scoring rules and results, gates 2 and 3, and `docs/WRITEUP.md`.
- A minimal JSON API (`ph-address serve`, `ph_address.api`): `/health`, `/resolve` and `/check`,
  on the standard library, with request limits and no logging of addresses; a Dockerfile, built
  and smoke-tested in CI.
- `scripts/gate3.py`: each kind of evidence R1 fills on against the 98% adoption bar, the gap R1
  leaves, and what a model could add.
- Value checking and triage (`ph_address.verdicts`, `ph_address.triage`, `ph-address check`):
  a typed town gets a verdict (keep, respell, fill, correct, flag) with its basis, each verdict
  is audited against the true town, and rows are routed to ready, not verified, needs checking
  or missing, with a review queue of distinct addresses. A verdict counts as ready only when a
  reference audit (`src/ph_address/data/verdict_audit.json`, `make audit-verdicts`) clears it at the 98%
  adoption bar; `check` reads any CSV or parquet with an address and a typed town.
### Fixed
- The release kept its temporary baselines in `benchmarks/`, untracked, so the B0 hold-out
  manifests recorded a dirty tree; they now live under `data/`.

## [0.2.0] - 2026-12-22
Hold-out results (seed 7, 50,000 per suite, generator 15, oracle 6): R1 town false-fill 0.08% /
0.13% / 0.23%, guess rate 0.29% / 0.40% / 0.45%, recall 90.0% / 88.4% / 83.5% (realistic /
adversarial / shifted), every release target met; `benchmarks/r1_holdout.json`, report 02.

### Added
- R1, the evidence-based resolver (`ph-address resolve`, `ph_address.resolve`), and the parser
  it reads with (`ph_address.parse`). Each fill records its evidence; a field is filled only when
  one place explains the text. Report 02 compares it with B0 and B0′; `make gate1` rebuilds
  its data and `scripts/score_real.py` scores it on real addresses.
- `ORACLE_VERSION`, recorded in every run and checked by the gate, so a change in labeling
  rules can't pass as the same benchmark.
- Wrong ZIPs in the generator (version 13): some written ZIPs are a nearby town's, as a stale
  or misremembered ZIP would be, so a fill from the ZIP alone can now be wrong in the benchmark.
  The rate is 1.3% since version 15, measured on 227 ZIPs that end real PhilHealth entries
  (`scripts/measure_real.py`).
- `docs/NUMBERS.md`: every number and setting in the project, with where it lives and its source.
- CI executes report 02 on a small gate 1 run of its own.
### Changed
- Labeling (oracle versions 2 and 3, after the blind label review): a misspelled barangay that
  points to one town makes the town `either`, and so does a ZIP the written province agrees with.
- Labeling (oracle version 4): a misspelled barangay is corrected to the nearest barangay name
  the other parts allow (at most two letters off, and no tie), never to the true one; and
  "MUNICIPALITY OF" names a municipality only, as city wording names a city.
- Labeling (oracle version 5, from the end-of-day review): a misspelled town is corrected the
  same way, to the nearest town name in the written province, never to the true one; and a
  barangay counts as knowable only in the town a reader lands on, not in the true town when
  the order convention or a wrong ZIP points elsewhere.
- Labeling (oracle version 6): a lone province name is doubted only when a town of that name
  lies in another province ("ISABELA" may be the City of Isabela; "BULACAN" is Bulacan province
  either way).
- R1 is cautious by default: a town named by a lone part with nothing written exactly to back it
  goes to a new `review_city_code` column instead of the field; `ph-address resolve
  --permissive` fills it as before.
- Site detail (generator version 14): the rates of house numbers, blocks and lots,
  subdivisions, puroks and sitios move into `site:` in `config/synth.yaml`, divided by the rate
  ratios measured against real typed addresses; the shifted suite keeps the earlier rates.
- A "?" next to a consonant is restored as Ñ when that spells a PSGC name ("SAG?AY").
- `ph-address ingest` (`ph_address.io`): reads CSV, XLSX and Parquet as text, detects the
  encoding, quarantines rows that can't be an address, gives content-hash record IDs.
- `ph_address.extract` and `ph_address.normalize`: separate contacts, links, notes, landmarks and
  old addresses from a cell, and repair encoding damage, labels and separators; tested for fact
  survival with notes placed mid-cell, and on hand-written English, Tagalog and Taglish examples.
- B0′ (`ph-address baseline --prime`): B0 without its province-as-town flaw; town false-fill
  5.0% against B0's 19.2% on the realistic development suite.
- Three real public sets, downloaded at run time with checksummed manifests: PhilHealth's
  accredited-facility lists (`ph-address fetch-philhealth`), OpenStreetMap addresses and
  Overture places. `scripts/gate0.py` compares each with the generator; the decisions log
  records the results.
- Real-world entry errors in the generator: placeholder entries, form-template labels, city short
  forms (QC, GENSAN, CDO, SJDM) that the oracle reads as their city, sound-alike and two-letter
  misspellings, glued words, a repeated town, a labeled old address in the same cell, and
  map-style `4027 LAGUNA` endings (generator versions 4 to 6).
- `ph-address synth --noise-scale` and `make sweep`, and a test that measured operator rates
  match the configuration.
- A predictions contract (`ph_address.eval.contracts`): predictions are checked before scoring,
  and `ph-address baseline` writes a provenance file so predictions for other cases are refused.
- A town-cluster bootstrap for intervals, shown for the primary endpoints in report 01.
- A third primary endpoint, a 70% floor on town recall, and a power table that sets release
  runs at 50,000 cases per suite.
- CI installs the plain wheel and runs the CLI, runs every pre-commit hook, and requires 90%
  test coverage.
- An audit record with dispositions for 25 findings (`docs/reviews/2026-12-15-audit.md`).
- Oracle reads written parts without knowing their roles; its own name normalizer with a
  differential test against `ph_address.text`.
- Shifted suite (noise doubled, province-first layout); seed 7 reserved for `--holdout` runs.
- `ph-address compare` (paired McNemar, Holm correction), `evaluate --slices`, and
  `ph-address gate` with a recorded baseline in `benchmarks/b0.json`, run in CI.
- `ph_address.viz`: one house chart style (plotnine for static figures, Altair for interactive
  ones) and great_tables results tables; `docs/VISUAL_STYLE.md` and ADR 6 record the choice.
- `ph_address.eval.aggregate`: tidy outcome shares, rates and headline metrics for charts.
- A property test that checks our Wilson intervals against SciPy.
- The gate compares outcomes case by case against `benchmarks/b0_dev.json` (seed 1) and detects a
  stale baseline by hashing the cases; seed 7 runs only in `make release`.
- Manifests record the git commit and whether the tree was dirty; version 0.2.0.dev0; the CLI
  imports pandas lazily.
- Generator version 2: typos never spell a real place, and are labeled recoverable only when
  the corrected name settles the place. Published B0 figures re-recorded.
- Report 01 re-rendered in the house style, with a results table and a suite comparison.
- The guess rate is now the share of ambiguous (`abstain`) cases that got any value; added
  either coverage.
- Report 01 regenerates its data when the manifest doesn't match the published settings.
- Recorded a design review and its dispositions (`docs/reviews/2026-12-14-design-review.md`);
  success criteria and the hold-out policy now live in `docs/EVALUATION.md`.

### Removed
- `ph_address.eval.plots`, replaced by `ph_address.viz`.

### Fixed
- The ZIP index read a ZIP that PHLPost gives to several towns as the first town's (4606,
  "Capalonga / Jose Panganiban"); such a ZIP now names none (13 ZIPs; generator version 15).
- R1 found few barangays beyond exact names: it now reads numbered names ("BRGY 7" is
  "Barangay 7", "BRGY 61" is "Bgy. No. 61, Cataban"), a barangay glued to the part before it or
  to the town, and misspellings of up to two letters, within the settled town. Barangay recall
  on development seed 3 rises from 82.4% to 90.9% (realistic); recall counts only names the
  text settles, so the gain comes from numbered and glued names, not from misspellings. A number never chooses the town,
  and a lone province name also brings in its namesake city ("..., ISABELA").
- R1 skipped a labeled barangay written before a Manila district ("BRGY 649, TONDO, MANILA").
- R1 read no town written as "MUNICIPALITY OF BAUAN"; it now does, as a municipality only.
- R1 no longer fills the ZIP's town when the text names another town it can't read
  ("CITY OF CGAYAN DE ORO, 9001").
- The oracle's labels come from the text alone: it no longer uses the truth to decide which
  written part is the town. A town that only the order convention singles out is `either`
  for every place that could have produced the text, so a resolver following the convention
  is scored on the times it's wrong. A part with a barangay label is only a barangay; a lone
  province name settles no town; a written bracket that tells shared barangay names apart is
  read. (Versions 8 to 10 briefly set such texts aside as `conflict`; a review showed that hid
  real errors.) Generator version 11.
- From a review of the 15 December fixes: the cases fingerprint no longer depends on the pandas
  version and includes the address text; predictions carry the cases they were made for in
  their own Parquet metadata, and that record is required (`--unchecked` for other tools);
  `gate --record` refuses a worse run without `--force` and writes atomically, and `make
  release` replaces the hold-out baseline in one step; unreadable inputs are one-line errors
  (exit 2) and unexpected ones exit 3; predicted codes must be ASCII PSGC codes, and a Manila
  district counts as the City of Manila; McNemar can't return p above 1; `stratified()` and the
  cluster bootstrap refuse impossible input; manifests record only this project's commit.
- The gate prices each field with the cost model (a wrong value 49, a blank 1) and also refuses
  more guesses, instead of two zero-tolerance counts that passed real regressions and blocked
  real improvements.
- From the 16 December audit (generator version 7): town typos change the name only, never the
  city wording or the first letter of a word; the ZIP is joined only to a province that's
  really written; operators are tagged only when they changed the text; each stage of a case
  has its own random stream, so noise sweeps compare the same cases; rows with only a
  placeholder always go to review; settings are validated and the noise scale must be finite;
  sweeps leave style choices fixed; the published hold-out numbers are tagged
  `bench-holdout-g3`, and report 01 says so instead of failing on a stale baseline.
- `mcnemar` overflowed between 1,024 and 2,000 discordant pairs.
- Oracle labels: a wrongly added "Metro Manila", a province part read as a barangay, a
  truth-dependent province label, a barangay name shared within its town, and OCR misreadings
  that changed nothing are now handled (generator version 3).
- Either coverage counts a correct blank, and B0 treats a missing address as blank.
- CLI errors are one line with exit code 2, kept apart from a regression's exit code 1.
- Fake phone numbers use a prefix no network assigns.
- A blank prediction where the truth has no value (Metro Manila province) is now scored as
  correct; it was scored as missed.
- `make demo` now runs the published benchmark.

## [0.1.0] - 2026-12-14
### Added
- Packaging with uv and hatchling; ruff, mypy (strict), pytest and Hypothesis; CI on GitHub
  Actions.
- `ph_address.reference`: pinned PSGC gazetteer with a load-time self-check, ZIP index and an
  index of ambiguous place names.
- `ph_address.synth`: synthetic address generator with per-field expectations and simulated
  staff-entered values; realistic and adversarial suites; reproducible manifests.
- `ph_address.eval`: Wilson and stratified intervals, outcome metrics that keep abstaining
  separate from errors, and report charts.
- `ph_address.baselines`: B0 exact-match resolver.
- CLI: `ph-address synth`, `baseline` and `evaluate`.
- Technical report 01: benchmark design and B0 error analysis.
