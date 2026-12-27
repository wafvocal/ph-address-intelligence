# Taking in a new PSGC edition

Because PSA publishes the PSGC every quarter, and barangays are created, merged and renamed and
towns become cities between editions, an answer is only right for the edition it was made with.
The edition is pinned in `pyproject.toml` (`psgc==…`) and recorded in every output manifest ([ADR
0004](adr/0004-pin-psgc-edition.md)).

## Where editions come from

The reference data comes from the `psgc` package, which repackages PSA's release. Its newest
release is 2026.4.13.0, the pinned one. PSA has published at least one edition since (October
2026, which the separate `barangay` package carries), so this project lags PSA by however long
the package does. If it falls more than two editions behind, the options are to load PSA's
publication directly into the same records that `reference/gazetteer.py` builds, or to switch
packages. Either one is a decision for the project owner, recorded in `docs/decisions.md`.

## Steps

1. **See what changes**: `uv run python scripts/psgc_diff.py NEW_EDITION`. It loads the new
   edition in a throwaway environment and lists towns and barangays added, removed or renamed,
   and any curated file (`reference/data/*.csv`) that names a changed code. Nothing in the
   project's environment changes.
2. **Fix the curated files** the diff names: homonyms, short forms, independent-city provinces.
   A removed code in one of them is a bug once the pin moves.
3. **Move the pin** in `pyproject.toml`, then `uv lock` and `uv sync`.
4. **Bump `GENERATOR_VERSION`**, since the same seed now samples from different places, and
   check the ZIP index (`load_zip_index()`): matched and dropped entries change with town names.
5. **Rebuild what depends on the reference**: `make benchmark && make record-baseline`,
   `make audit-verdicts`, then `uv run pytest`. A test that names a renamed barangay is updated
   with the new name, never removed.
6. **Record it** in `docs/decisions.md` (edition, what changed, any recall or error change on
   the development seeds) and in the CHANGELOG. The next release reruns the hold-out on the new
   edition; numbers from different editions aren't compared as if they were one run.

## What a user of the codes needs to know

A PSGC code from one edition can be absent from the next, after a merge or a split. Keep the
edition beside stored codes (the manifest has it), and remap stored codes when you update,
using PSA's published correspondence.
