# Decisions

Each decision gate in the project's plan, with its result and what was decided. A gate is a
check whose result decides what happens next, so this file shows why the project went the way
it did.

## 16 December 2026: the real public set

- Question: which public dataset of real addresses can test the generator and the resolver?
- Considered: the DOH National Health Facility Registry (refuses automated downloads), DepEd's
  school masterlist (export reported broken, no free-text address), OpenStreetMap addresses
  (sparse in the Philippines, and the boundaries needed for a truth add another source), and
  PhilHealth's accredited-facility lists.
- Decided: PhilHealth's lists, about 6,500 addresses in 119 provinces with free-text street
  entries, a separate town column, and terms that allow educational use. Details, privacy
  handling and limits are in [DATA_SOURCES.md](DATA_SOURCES.md#the-real-public-set-r1).
- Next: gate 0 on 18 December compares a sample of these addresses with the generator's noise
  rates, before the resolver is built. The set is split by province first, so the half used
  for gate 0 is never the half the resolver is scored on.
- Revisited the same day after an audit: the data-handling rules (checksums, a scan of the
  street text for personal data, deduplication, matching header rows to PSGC) were added to
  DATA_SOURCES.md before any code reads the data.

## 17 December 2026: gate 0's rule, written before measuring

- Question: does the generator's text look like real typed addresses?
- Rule, fixed before any real data was profiled: ten text features are measured the same way
  on both sets (`ph_address.eval.profile`), such as barangay labels, "POB.", purok or sitio
  parts, stray commas and damaged letters. A feature agrees when the synthetic rate is within
  a factor of two of the real rate, or both are under 1%. Each feature that disagrees is an
  operator to recalibrate before the resolver is built.
- Compared on: the street column of the calibration half of the PhilHealth set, never the
  scoring half, against the street-level parts of the realistic suite.

## 17 December 2026: gate 0's result

Calibration half of the PhilHealth set (3,191 street entries) against 5,000 realistic cases
(generator version 9, development seed 2):

| Feature | Real | Synthetic | Rule |
|---|---|---|---|
| barangay label | 30.6% | 32.8% | agrees |
| Poblacion as "POB." | 0.5% | 0.3% | agrees |
| purok, sitio or zone | 13.8% | 26.0% | agrees |
| a house or lot number | 45.7% | 87.4% | agrees |
| street word | 55.5% | 56.1% | agrees |
| all upper case | 99.9% | 60.9% | agrees |
| block and lot | 2.7% | 13.4% | disagrees |
| subdivision or village | 4.3% | 21.2% | disagrees |
| ends with a stray comma | 43.1% | 9.9% | disagrees |
| damaged letters | 1.7% | 0.0% | disagrees |

By the rule as written, four operators need recalibrating. The decision, open to review at
the 20 December sign-off:

- Damaged letters: recalibrate. Real entries carry encoding damage the generator almost never
  makes.
- Block and lot, and subdivisions: keep. These are facility addresses, rarely in residential
  subdivisions; fitting the generator to them would fit it to hospitals, not to the customer
  addresses it's meant to imitate. The real set's kind of address, not its typing, explains the
  gap.
- Stray comma: keep. It most likely comes from the address being split into columns or from
  the PDF export, as noted before measuring.

B0 on the same rows, with the town column matched to PSGC (89.7% of rows match exactly):
reading the street text alone, B0 fills 2.8% of towns and 72% of those fills are wrong (61% to
81%). Reading the wrong fills one by one shows why: the street text ends with a barangay whose
name is also a town's ("SAN ROQUE", "SAMPALOC", "BAGUMBAYAN", "SAN PEDRO"), and without the
separate town column B0 reads it as that town. The generator already makes this ambiguity (it's
what the adversarial suite is built on), so it needs no new operator. A first reading of these
numbers, pushed a few minutes earlier, blamed streets named after places ("RIZAL ST."); the
rows themselves don't support that, and it's corrected here. Reading street, town and province
joined, B0's precision is 98.6%: that reading is the project's own construction and nearly
trivial, as expected.

Decision: build the resolver on the generator, after recalibrating damaged letters.

Done the same day: damage to Ñ now hits about half of the texts that have one, in three forms
(mojibake, a question mark, the replacement character seen in the PhilHealth PDFs), which puts
the synthetic rate at 1.4% against the real 1.7%. Generator version 10.
