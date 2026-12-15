# Changelog

Notable changes go here, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
format. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]
### Added
- Oracle reads written parts without knowing their roles; its own name normaliser with a
  differential test against `ph_address.text`.
- Shifted suite (noise doubled, province-first layout); seed 7 reserved for `--holdout` runs.
- `ph-address compare` (paired McNemar, Holm correction), `evaluate --slices`, and
  `ph-address gate` with a recorded baseline in `benchmarks/b0.json`, run in CI.
- `ph_address.viz`: one house chart style (plotnine for static figures, Altair for interactive
  ones) and great_tables results tables; `docs/VISUAL_STYLE.md` and ADR 6 record the choice.
- `ph_address.eval.aggregate`: tidy outcome shares, rates and headline metrics for charts.
- A property test that checks our Wilson intervals against SciPy.

### Removed
- `ph_address.eval.plots`, replaced by `ph_address.viz`.

### Fixed
- A blank prediction where the truth has no value (Metro Manila province) is now scored as
  correct; it was scored as missed.
- `make demo` now runs the published benchmark.

### Changed
- Generator version 2: typos never spell a real place, and are labelled recoverable only when
  the corrected name settles the place. Published B0 figures re-recorded.
- Report 01 re-rendered in the house style, with a results table and a suite comparison.
- The guess rate is now the share of ambiguous (`abstain`) cases that got any value; added
  either coverage.
- Report 01 regenerates its data when the manifest doesn't match the published settings.
- Recorded a design review and its dispositions (`docs/reviews/2026-12-14-design-review.md`);
  success criteria and the hold-out policy now live in `docs/EVALUATION.md`.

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
