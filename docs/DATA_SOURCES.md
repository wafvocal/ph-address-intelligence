# Data sources

| Source | Used for | Version | License | How it enters |
|---|---|---|---|---|
| PSA PSGC via [`psgc`](https://pypi.org/project/psgc/) | regions, provinces, towns, barangays, codes, census population, urban/rural | 2026.4.13.0 (PSGC 2026-04-13) | package MIT; PSA public data | pinned dependency |
| PHLPost ZIP list (bundled in `psgc`) | ZIP ↔ town | same | as above | `reference/zips.py` (unambiguous matches only) |
| Independent cities' geographic provinces | `reference/data/independent_city_provinces.csv` | PSGC 2026 | curated from PSA PSGC | CSV with a source column |

The sources below are planned. They will be downloaded at run time and never committed:

| Source | Use | License |
|---|---|---|
| OpenStreetMap (Geofabrik PH extract) | real street names per barangay for synthesis; street hints | ODbL: derived data must stay ODbL |
| OCHA COD-AB Philippines (HDX) | admin boundaries for spatial checks | see HDX page |
| Nominatim (self-hosted Docker) | geocoding hints | software GPL; data ODbL |
| libpostal / deepparse | baselines B2 | MIT / LGPL-3.0 |

A new source goes into this table with its version, checksum and license before any code uses
it. Data derived from ODbL sources such as OpenStreetMap may only be published under ODbL. The
simpler option is to publish the script that builds it and leave the data out.
