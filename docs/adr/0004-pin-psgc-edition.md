# 4. Pin the PSGC edition and record it on every output

- Status: accepted · Date: 2026-12-14

## Context
The correct answer for an address can change between PSGC releases. Barangays merge, new
regions are created (Negros Island Region, 2024), and towns move (BARMM Special Geographic Area,
2024). With an unpinned reference, results would change without anyone noticing.

## Decision
Pin `psgc` to an exact version and record `psgc_edition` in every manifest and output.
Dependabot skips it; upgrading is a deliberate pull request that includes a benchmark diff.

## Consequences
Runs can be reproduced. When the edition is upgraded, the effect shows up as a measured change
in the benchmark.
