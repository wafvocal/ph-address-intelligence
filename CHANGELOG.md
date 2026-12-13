# Changelog

Notable changes go here, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
format. Versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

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
