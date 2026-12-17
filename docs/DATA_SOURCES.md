# Data sources

| Source | Used for | Version | License | How it enters |
|---|---|---|---|---|
| PSA PSGC via [`psgc`](https://pypi.org/project/psgc/) | regions, provinces, towns, barangays, codes, census population, urban/rural | 2026.4.13.0 (PSGC 2026-04-13) | package MIT; PSA public data | pinned dependency |
| PHLPost ZIP list (bundled in `psgc`) | ZIP ↔ town | same | as above | `reference/zips.py` (unambiguous matches only) |
| Independent cities' geographic provinces | `reference/data/independent_city_provinces.csv` | PSGC 2026 | curated from PSA PSGC | CSV with a source column |
| PhilHealth accredited-facility lists (R1) | the real public set | lists updated 30 Nov 2026 | PhilHealth disclaimer: educational and informative use | fetched at run time, checksummed; see below |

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

- It's real typed text. About 32% of the street entries carry a barangay label, 20% mention
  Poblacion (only 0.7% as "POB."), 38% end in a stray comma, and some have encoding damage
  ("DO�A"). An earlier version of this page said 21% wrote "POB.": that count also matched
  the full word. That's the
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
  joined the way a single cell would hold them. The joined reading is the project's own
  construction and easy to resolve, so the street text alone is the harder and more honest
  test. Several generator rates (a dropped town or province, ZIP order, short forms) can't be
  measured from the street column at all.
- Some of the "noise" is the PDF's, not the typist's: wrapped cells, merged lines and the
  stray trailing comma in 40% of entries probably come from splitting the address into
  columns or from the PDF export.
- The header rows name 119 groups, more than the country's 82 provinces, so some are cities,
  Metro Manila districts or PhilHealth's own groupings. Every header is matched to PSGC before
  it's used as a truth, and unmatched headers are listed, not guessed.
- The same facility can be on more than one list; rows are deduplicated before sampling, and
  intervals are clustered by town.
- Gate 0 uses these addresses to check the generator, and the resolver is later scored on
  them. To avoid tuning and testing on the same rows, the set is split by province once,
  before anything is measured: one half for gate 0 and calibration, the other for scoring.

How it will be handled (the fetch script arrives with gate 0, planned for 18 December):

- The fetch script records each file's URL, list date, retrieval time, size and SHA-256 in a
  committed sources manifest, and stops if a file changes; a new list becomes a new version on
  purpose, never silently. The PDF parser's version is pinned, and the extracted table is
  checksummed too.
- Downloads go to `data/raw/philhealth/`, which is ignored by git along with every `*.pdf`.
  Requests are spaced out, use a generic client name, and respect `robots.txt`.
- Phone numbers, emails and facility names are dropped at extraction. The street text itself
  can still hold personal data (a doctor's name, a phone number, a clinic in a residence), so
  it's scanned for phones, emails and personal names, and such rows are dropped and counted,
  with a test that the scan works.
- A dated copy of the disclaimer's text and its hash are kept with the sources manifest.
- The gold set's labels are published keyed by a hash of each row, without the address text,
  so anyone can rebuild the full set with the fetch script and the published labels.

The planned sources below will be downloaded at run time and never committed:

| Source | Use | License |
|---|---|---|
| OpenStreetMap (Geofabrik PH extract) | real street names per barangay for synthesis; street hints | ODbL: derived data must stay ODbL |
| OCHA COD-AB Philippines (HDX) | admin boundaries for spatial checks | see HDX page |
| Nominatim (self-hosted Docker) | geocoding hints | software GPL; data ODbL |
| libpostal / deepparse | baselines B2 | MIT / LGPL-3.0 |

A new source goes into this table with its version, checksum and license before any code uses
it. Data derived from ODbL sources such as OpenStreetMap may only be published under ODbL. The
simpler option is to publish the script that builds it and leave the data out.
