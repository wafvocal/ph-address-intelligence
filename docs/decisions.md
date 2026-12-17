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
