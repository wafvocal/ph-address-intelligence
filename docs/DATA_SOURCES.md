# Data sources

| Source | Used for | Version | License | How it enters |
|---|---|---|---|---|
| PSA PSGC via [`psgc`](https://pypi.org/project/psgc/) | regions, provinces, towns, barangays, codes, census population, urban/rural | 2026.4.13.0 (PSGC 2026-04-13) | package MIT; PSA public data | pinned dependency |
| PHLPost ZIP list (bundled in `psgc`) | ZIP ↔ town | same | as above | `reference/zips.py` (unambiguous matches only) |
| Independent cities' geographic provinces | `reference/data/independent_city_provinces.csv` | PSGC 2026 | curated from PSA PSGC | CSV with a source column |
| PhilHealth accredited-facility lists (R1) | the real public set | lists dated 30 Sep 2026 (hospitals, surgical clinics) and 30 Nov 2026 (YAKAP clinics) | PhilHealth disclaimer: educational and informative use | fetched at run time, checksummed; see below |
| OpenStreetMap addresses (R2) | real site detail (any mapped feature with a street) | Overpass query, OSM data of 18 Dec 2026 | ODbL: derived data stays ODbL; only code and aggregates are published | fetched at run time, checksummed; see below |
| Overture Maps places (R3) | street lines typed by businesses | release 2026-12-16.0 | per record: CDLA-Permissive-2.0, Apache-2.0 (Foursquare) or CC0 (AllThePlaces) | downloaded with the `overturemaps` tool, checksummed; see below |

## The real public set (R1)

The real-world check uses PhilHealth's published lists of accredited facilities: hospitals and
infirmaries, ambulatory surgical clinics, and YAKAP clinics. Together they hold about 6,500
facility addresses in 119 provinces. The hospital and ambulatory surgical clinic lists are dated
30 September 2026 and the YAKAP clinic list 30 November 2026 (`src/ph_address/sources/philhealth.json`).

| | |
|---|---|
| Source | [philhealth.gov.ph, accredited health facilities](https://www.philhealth.gov.ph/partners/providers/facilities/accredited/) (PDF tables produced from Excel) |
| What it gives | a free-text `STREET` column as staff typed it, a `MUNICIPALITY` column, and region and province header rows |
| Terms | PhilHealth's [disclaimer](https://www.philhealth.gov.ph/disclaimer/) allows its information to be "used for educational or informative purposes" and reproduced without written permission |
| How it enters | a script downloads the PDFs, checks them against recorded checksums, and keeps only the address columns; the PDFs and the extracted table stay out of the repository |
| Left out | telephone numbers, email addresses and facility names are dropped at extraction and never stored |

Why this source, compared with the others considered:

- It's real typed text. About 32% of the street entries carry a barangay label, 20% mention
  Poblacion (only 0.7% as "POB."), 39% end in a stray comma, and some have encoding damage
  ("DO�A"). That's the kind of noise the generator imitates, so it can test the generator as
  well as the resolver. (An earlier version of this page said 21% wrote "POB."; that count also
  matched the full word.)
- The town and province are recorded apart from the street text, which gives a truth for the
  town to score against. That truth was typed by people too, so it can be wrong; the
  hand-checked gold set (Overture addresses, docs/GOLD_SET.md) is the clean real-data test.
- The DOH National Health Facility Registry is the official master list and was the first
  choice, but it refuses automated downloads. DepEd's school masterlist has barangay columns,
  but its export is reported broken and its address isn't free text.

Its limits:

- These are institutional addresses, typed by facility or PhilHealth staff. Customer-typed
  addresses are probably messier, so results here are a floor on difficulty, not a match.
- The barangay is only in the street text, and only sometimes, so this set has no barangay
  truth; the gold set labels towns only, so real barangay accuracy is unmeasured.
- The address is split into a street column and a town column, unlike a single free-text
  cell. Both readings are reported: the street text alone, and street, town and province
  joined the way a single cell would hold them. The joined reading is the project's own
  construction and easy to resolve, so the street text alone is the harder and more honest
  test. Several generator rates (a dropped town or province, ZIP order, short forms) can't be
  measured from the street column at all.
- Some of the "noise" is the PDF's, not the typist's: wrapped cells, merged lines and the
  stray trailing comma in 39% of entries probably come from splitting the address into
  columns or from the PDF export.
- The header rows name 119 groups, more than the country's 82 provinces, so some are cities,
  Metro Manila districts or PhilHealth's own groupings. Every header is matched to PSGC before
  it's used as a truth, and unmatched headers are listed, not guessed.
- The same facility can be on more than one list; rows are deduplicated before sampling, and
  intervals are clustered by town.
- Gate 0 uses these addresses to check the generator, and the resolver is later scored on
  them. To avoid tuning and testing on the same rows, the set is split by province once,
  before anything is measured: one half for gate 0 and calibration, the other for scoring.

How it's handled (`ph-address fetch-philhealth`, `ph_address.sources.philhealth`):

- `src/ph_address/sources/philhealth.json` records each list's URL, list date, size and
  SHA-256, the terms' URL and the sentence quoted from them, and which half every group
  belongs to. A download goes to a side file and is checked for a PDF header, its size and its
  checksum before it replaces anything; a changed list is refused until the manifest is updated
  on purpose. Downloads are spaced three seconds apart and send a generic client name.
- Downloads go to `data/raw/philhealth/`, and the extracted table to `data/real/philhealth/`;
  both are ignored by git, along with every `*.pdf`.
- Extraction checks the column header before reading the street and town columns, and keeps
  nothing else: names, phone numbers and emails never leave the PDF. Street text that still
  holds a phone number (a mobile number, a Manila landline, or a number after TEL or CEL), an
  email address, or a personal title that isn't part of a street or building name is dropped
  and counted. There's no scan for personal names beyond titles.
- Rows are deduplicated on normalized text, so the same facility on two lists counts once.
- The split is by province, and by city in Metro Manila, which PSGC gives no province. The
  table of halves is committed, so a renamed heading can't move rows between halves.
- The extracted table is deterministic for a given lock file and operating system: Parquet
  files record the pandas and pyarrow versions that wrote them.
- The gold set's labels will be published keyed by a hash of each row, without the address
  text, so anyone can rebuild the full set with the fetch command and the published labels.

## OpenStreetMap addresses (R2)

A single Overpass API query (`ph_address.sources.osm.QUERY`) returns the address tags of every
Philippine feature with a street and a city, pinned to the OSM snapshot of 18 December 2026: 126,995 features, 54,857 distinct addresses, with
the OSM data timestamp, size and checksum recorded in `src/ph_address/sources/osm.json`. The town
tag is matched to PSGC by name, with city wording keeping only cities and a tagged province or
the postcode choosing among towns of the same name; 96% match, and the rest ("SAN JUAN" with no
province, villages and freeports that aren't PSGC towns) stay unmatched, not guessed.

What it is and isn't:

- Volunteers enter OSM addresses field by field, so this is a source of real site detail
  (house numbers, blocks and lots, puroks, subdivisions), not of how people type an address.
- The query selects features that have a street, so the share with a street word can't be
  compared; and OSM's addresses lean urban (Imus, Marikina, Quezon City, Baguio).
- Bulk OSM files from Geofabrik are not fetched: its robots.txt disallows scripted downloads
  of them. HDX's OSM exports were tried first and dropped: they keep almost no address tags.
- Under the Open Database License a derived database must stay ODbL; aggregate figures are
  produced works and need only the notice "© OpenStreetMap contributors". The project
  publishes the code and aggregate figures with that notice, never the rows.

## Overture Maps places (R3)

Overture's places theme for the Philippines (release 2026-12-16.0, downloaded with
`overturemaps download -t place --bbox=116.9,4.5,126.7,21.2`; checksum in
`src/ph_address/sources/overture.json`) gives 776,086 distinct typed street lines (from about 1.1 million places with one; identical
lines in the same locality count once), after dropping 2,199 lines that held a link, a phone
number, an email, a personal title or a person's name. The locality matches a PSGC town 93% of
the time. Overture's own place IDs are replaced by a one-way hash, since they link back to
names and phones.

- The `freeform` line is typed by the business itself, mostly on its Meta page, so this is the
  first source here that shows how people really type the street part of an address.
- Only the address fields and each record's source and license are read; names, phone numbers,
  emails, websites and social links in the same file are never loaded.
- The license follows each record's provider: CDLA-Permissive-2.0 for most, Apache-2.0 for
  Foursquare (whose NOTICE must be kept), CC0 for AllThePlaces. No share-alike applies, but
  joining these records with OSM data could create one, so the two sources are kept apart.
- It's business addresses, not homes, and businesses on Meta pages lean urban.

## A source that didn't work: FDA licensed drugstores

The FDA verification portal used to list licensed drugstores with their addresses in pages a
script could read. As of 18 December 2026 it's a JavaScript application: the old list pages
return 404 and there's no published export. Reading its internal API would mean relying on an
undocumented interface with no stated terms for reuse, so the source is set aside.

The planned sources below will be downloaded at run time and never committed:

| Source | Use | License |
|---|---|---|
| OpenStreetMap (Geofabrik PH extract; not fetched, see above) | real street names per barangay for synthesis; street hints | ODbL: derived data must stay ODbL |
| OCHA COD-AB Philippines (HDX) | admin boundaries for spatial checks | see HDX page |
| Nominatim (self-hosted Docker) | geocoding hints | software GPL; data ODbL |
| libpostal / deepparse | baselines B2 | MIT / LGPL-3.0 |

A new source goes into this table with its version, checksum and license before any code uses
it. Data derived from ODbL sources such as OpenStreetMap may only be published under ODbL. The
simpler option is to publish the script that builds it and leave the data out.
