# data/

Git ignores everything in this folder except this file (see `.gitignore`).

| Folder | Written by | Contents |
|---|---|---|
| `synthetic/<suite>/` | `ph-address synth` | `cases.parquet` + `manifest.json` (seed, PSGC edition, generator version, config hash) |
| `predictions/` | `ph-address baseline` or a resolver | one row per `case_id` |
| `reference/` | download scripts | pinned public reference files (PSGC ships inside the `psgc` package) |

Don't put real customer or company data here. Every example, fixture and benchmark in this
project is synthetic or comes from public reference data.
