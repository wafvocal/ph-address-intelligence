# Data sources

| Source | Used for | Version | License | How it enters |
|---|---|---|---|---|
| PSA PSGC via [`psgc`](https://pypi.org/project/psgc/) | regions, provinces, towns, barangays, codes, census population, urban/rural | 2026.4.13.0 (PSGC 2026-04-13) | package MIT; PSA public data | pinned dependency |
| PHLPost ZIP list (bundled in `psgc`) | ZIP ↔ town | same | as above | `reference/zips.py` (unambiguous matches only) |
| Independent cities' geographic provinces | `reference/data/independent_city_provinces.csv` | PSGC 2026 | curated from PSA PSGC | CSV with a source column |

## The real public set (R1)

The real-world check uses PhilHealth's published lists of accredited facilities: hospitals and
infirmaries, ambulatory surgical clinics, and YAKAP clinics. Together they hold about 6,500
facility addresses in 119 provinces, as of the lists updated 30 November 2026.

| | |
|---|---|
| Source | [philhealth.gov.ph, accredited health facilities](https://www.philhealth.gov.ph/partners/providers/facilities/accredited/) (PDF tables produced from Excel) |
| What it gives | a free-text `STREET` column as staff typed it, a `MUNICIPALITY` column, and region and province header rows |
| Terms | PhilHealth's [disclaimer](https://www.philhealth.gov.ph/disclaimer/) allows its information to be "used for educational or informative purposes" and reproduced without written permission |
| How it enters | a script downloads the PDFs, checks them against recorded checksums, and keeps only the address columns; the PDFs and the extracted table stay out of the repository |
| Left out | telephone numbers, email addresses and facility names are dropped at extraction and never stored |

Why this source, compared with the others considered:

- It's real typed text. About 31% of the street entries carry a barangay label, 21% say "POB."
  for Poblacion, 40% end in a stray comma, and some have encoding damage ("DO�A"). That's the
  kind of noise the generator imitates, so it can test the generator as well as the resolver.
- The town and province are recorded apart from the street text, which gives a truth for the
  town to score against. That truth was typed by people too, so the hand-checked gold set is
  what decides when the two disagree.
- The DOH National Health Facility Registry is the official master list and was the first
  choice, but it refuses automated downloads. DepEd's school masterlist has barangay columns,
  but its export is reported broken and its address isn't free text.

Its limits:

- These are institutional addresses, typed by facility or PhilHealth staff. Customer-typed
  addresses are probably messier, so results here are a floor on difficulty, not a match.
- The barangay is only in the street text, and only sometimes. The truth for barangays comes
  from the gold set alone.
- The address is split into a street column and a town column, unlike a single free-text
  cell. Both readings are reported: the street text alone, and street, town and province
  joined the way a single cell would hold them.

The planned sources below will be downloaded at run time and never committed: They will be downloaded at run time and never committed:

| Source | Use | License |
|---|---|---|
| OpenStreetMap (Geofabrik PH extract) | real street names per barangay for synthesis; street hints | ODbL: derived data must stay ODbL |
| OCHA COD-AB Philippines (HDX) | admin boundaries for spatial checks | see HDX page |
| Nominatim (self-hosted Docker) | geocoding hints | software GPL; data ODbL |
| libpostal / deepparse | baselines B2 | MIT / LGPL-3.0 |

A new source goes into this table with its version, checksum and license before any code uses
it. Data derived from ODbL sources such as OpenStreetMap may only be published under ODbL. The
simpler option is to publish the script that builds it and leave the data out.
