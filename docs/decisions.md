# Decisions

Each decision gate in the project's plan, with its result and what was decided. A gate is a
check whose result decides what happens next, so this file shows why the project went the way
it did.

This is a dated log: later entries correct earlier ones, which stay as they were written. The
current state, with the entry that holds each:

| Item | Current state | Entry |
|---|---|---|
| Release | v1.3.1, hold-out at 4fa6e9f | 28 December, "release 1.3.1" |
| Gate 0 (generator vs real) | site detail calibrated; 7 of 10 features agree with PhilHealth | 22 December, "the sign-offs" |
| Gate 1 (synthetic targets) | met on the hold-out: false-fill 0.07% to 0.19% | 28 December, "release 1.3.1" |
| Gate 2 (real-data target) | not shown: kit 2 (400, sealed against v1.1.0) 1.4% observed, 95% upper bound 3.5%; kit 1 0.5%, 5.1% | 24 December, "gold kit 2" |
| Gate 3 (room for a model) | no model in v1.0; ZIP-only fills below the bar at the lower bound; a learned scorer (M1) measured and not adopted | 23 December, "gate 3"; 24 December, "outside baselines" |
| Labels | oracle version 8 | 27 December, "worded towns without a comma, and three NCR ZIPs" |
| Generator | version 17, wrong ZIPs at 1.3% | same |
| Superseded | "Gate 2 passes" (23 December, gate 2 entry); "barangay-only fills clear on the gold set" (gate 3 entry); the 3% wrong-ZIP rate (22 December sign-offs) | corrected in the entries named above |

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
- Rule, committed before the ten-feature comparison was run (a review later pointed out that
some real rates, such as the barangay-label share, were already quoted in DATA_SOURCES.md on 16
December, so "before any real data was seen" would overstate it): ten text features are measured
the same way on both sets (`ph_address.eval.profile`), such as barangay labels, "POB.", purok or
sitio parts, stray commas and damaged letters. A feature agrees when the synthetic rate is within
a factor of two of the real rate, or both are under 1%. Each feature that disagrees is an operator
to recalibrate before the resolver is built.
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

## 17 December 2026, evening: gate 0 redone after review

A review of gate 0 found four problems, now fixed: the factor-of-two rule on rates can't fail
when both rates are high (99.9% upper case against 60% "agreed"); the damage comparison set
the whole synthetic entry against the real street column; the B0 figures depended on a text
layout that wasn't recorded; and the split put all of Metro Manila in the calibration half.
`scripts/gate0.py` now reproduces every number, on the corrected split (3,019 calibration
entries) and generator version 11.

| Feature | Real | Synthetic | Rates within 2× | Odds within 2× |
|---|---|---|---|---|
| barangay label | 32.5% | 33.3% | agrees | agrees |
| Poblacion as "POB." | 0.9% | 0.4% | agrees | disagrees |
| purok, sitio or zone | 13.5% | 26.4% | agrees | disagrees |
| a house or lot number | 39.5% | 87.1% | disagrees | disagrees |
| block and lot | 1.7% | 13.1% | disagrees | disagrees |
| street word | 49.2% | 56.4% | agrees | agrees |
| subdivision or village | 3.3% | 20.5% | disagrees | disagrees |
| all upper case | 99.9% | 60.3% | agrees | disagrees |
| ends with a stray comma | 32.8% | 10.6% | disagrees | disagrees |
| damaged letters | 1.5% | 1.9% | agrees | agrees |

Damaged letters given an Ñ: 59% of real entries and 51% of synthetic ones, so the
recalibration holds when compared like for like.

The odds-ratio rule is the one used from now on; it was registered here before being applied
to any later data. By it, three of ten features agree. The pattern is one finding, not several:
the generator writes far more site detail (house numbers, blocks and lots, puroks,
subdivisions) than these entries hold. The earlier record explained the gaps one by one as
traits of facility addresses; the review was right that this was decided after seeing the
numbers and applied one-sidedly, so it's withdrawn. What's left is a question for the
20 December sign-off: is the generator meant to imitate residential customer addresses (keep
it, and say these real entries are a different kind), or should the realistic suite add an
institutional profile calibrated to these entries? Until then the generator is unchanged.

B0 on the same rows, with the layout stated (the town column matches PSGC for 95.4%):

| Text given to B0 | Fills | False-fill rate |
|---|---|---|
| street only | 3.6% | 76.7% (67.7% to 83.8%) |
| street, town, province heading | 91.9% | 18.4% (17.0% to 20.0%) |
| street, town | 75.1% | 0.8% (0.5% to 1.3%) |

With the province written after the town, B0 makes wrong towns 18.4% of the time on real
entries, about its rate on the synthetic suites (18% to 20%): its main error, reading a province
whose name is also a town's as that town, occurs in real text at the rate the benchmark
measures. That's the strongest evidence so far that the benchmark's central difficulty is real.

## 18 December 2026: a second real source on site detail

OpenStreetMap's addresses (calibration half, 24,129 addresses; site parts only) against the
generator's site parts, by the odds-ratio rule (`scripts/gate0.py`):

| Feature | OSM | Generator | Odds ratio |
|---|---|---|---|
| purok, sitio or zone | 1.8% | 26.0% | 18.7 |
| block and lot | 0.9% | 13.1% | 16.6 |
| subdivision or village | 5.6% | 21.3% | 4.5 |
| a house or lot number | 65.9% | 87.3% | 3.6 |

(The street-word share can't be compared: the query selects features with a street.)

Two real sources of different kinds, facility addresses typed by PhilHealth and residential
addresses mapped by volunteers, now agree that the generator writes far more site detail than
real addresses carry. OSM leans urban, where puroks are rarer, so the purok gap may be smaller
in the provinces; the block-and-lot and subdivision gaps don't have that excuse. This weakens
the option of keeping the generator as it is. The decision stays with the 20 December sign-off.

## 18 December 2026: a third real source, typed by people

Overture's place addresses (calibration half, a sample of 20,000 street lines typed by
businesses) against the generator, by the odds-ratio rule:

| Feature | Overture | Generator | Odds ratio |
|---|---|---|---|
| street word | 58.4% | 56.6% | 0.93 (agrees) |
| Poblacion as "POB." | 0.1% | 0.3% | 1.77 (agrees) |
| barangay label | 9.9% | 31.8% | 4.24 |
| purok, sitio or zone | 6.9% | 26.1% | 4.78 |
| a house or lot number | 58.4% | 88.1% | 5.24 |
| block and lot | 3.0% | 13.1% | 4.81 |
| subdivision or village | 5.0% | 21.7% | 5.27 |
| all upper case | 1.7% | 60.3% | 89.5 |
| ends with a stray comma | 0.8% | 10.7% | 15.3 |
| damaged letters | 0.1% | 1.6% | 17.5 |

All three real sources (facility lists, volunteer mapping, typed business lines) agree that the
generator writes four to five times too much site detail and too many barangay labels. On
style they disagree with each other: PhilHealth's lists are 99.9% upper case and Overture's
lines 1.7%, because each system stores text its own way. Style is a property of the source,
which argues for a generator that can match a given source's style rather than one fixed mix.
Both questions go to the 20 December sign-off.

## 21 December 2026: the 18 December source comparisons, corrected after review

A review found that the 18 December entries overstated what OpenStreetMap and Overture show.
Every number reproduced, but:

- The calibration halves were mostly Metro Manila (56% of OSM's, 44% of Overture's), where
  puroks are rare and house numbers common, and Metro Manila's cities were split by their raw
  spelling. Groups now use the matched town, and the comparison is shown inside and outside
  Metro Manila separately.
- The OSM comparison wasn't like for like: OSM's query keeps only features with a street, its
  site text left out the quarter and subdistrict tags, and the generator side included cases
  with no street. All three are fixed. OSM's features aren't limited to homes, so "residential"
  is withdrawn.
- "All three sources agree on barangay labels" was wrong: PhilHealth's rate matches the
  generator's (32.5% against 31.8%), and OSM doesn't measure labels. "Four to five times"
  quoted odds ratios as if they were rate ratios.
- Town matching read "Samal" as the town in Bataan rather than Samal in Davao del Norte, and a
  locality that is a province's name ("CEBU", "SORSOGON") as the namesake town; a postcode of
  another province now vetoes a match. The personal-data scan now also drops links,
  honorifics and "c/o" names, and Overture's own place IDs, which link back to names and
  phones, are replaced by a one-way hash.
- The OSM query is pinned to its snapshot date, and `scripts/build_real_sets.py` rebuilds both
  sets after checking their checksums.

Corrected comparison, outside Metro Manila (`scripts/gate0.py`), rate ratios (generator ÷ real):

| Feature | OSM (site tags) | Overture (typed lines) |
|---|---|---|
| a house or lot number | 2.0 (92.5% vs 45.4%) | 2.1 (87.2% vs 42.2%) |
| purok, sitio or zone | 3.2 | 2.4 |
| block and lot | 17.0 | 4.8 |
| subdivision or village | 2.6 | 4.1 |
| barangay label | not measured | 2.1 (30.1% vs 14.6%) |

What still holds: two sources of different kinds show the generator writing too much site
detail, about twice too many house numbers and puroks and four to five times too many blocks,
lots and subdivisions. PhilHealth's facility lists show the same direction except for barangay
labels. The recalibration proposal for the sign-off stands, with these smaller figures.

OSM figures: © OpenStreetMap contributors (ODbL). Overture figures: Overture Maps Foundation,
overturemaps.org.

## 21 December 2026: gate 1, the resolver on a large development run

R1 (`ph-address resolve`) on 50,000 cases per suite, development seed 2 (never used while
building it), generator version 12. Town results with 95% Wilson intervals:

| Suite | False-fill rate | Guess rate | Recall |
|---|---|---|---|
| realistic | 0.19% (0.15 to 0.24) | 0.46% (0.28 to 0.75) | 88.9% (88.6 to 89.2) |
| adversarial | 0.73% (0.64 to 0.82) | 0.75% (0.57 to 0.99) | 85.3% (84.9 to 85.6) |
| shifted | 0.28% (0.23 to 0.34) | 0.37% (0.24 to 0.58) | 82.4% (82.0 to 82.7) |

All three targets hold on all three suites (upper bounds below 2%, recall lower bound above 70%).
Barangay false fills stay at or below 0.11%. Decision: proceed to the v0.2 release.

Caveats: these labels come from the oracle, which the blind label review is checking now; the
same author wrote the generator, the oracle and the resolver; and real-data performance is
untested until the PhilHealth scoring half is scored at release.

Re-run the same day after two R1 fixes that report 02's charts exposed (dotted short forms such
as "Q.C." weren't recognized; a town written twice made the parser read the province as a
barangay): town false-fill 0.17% / 0.70% / 0.26%, guess 0.43% / 0.52% / 0.35%, recall
89.2% / 85.5% / 82.6% (realistic / adversarial / shifted). Gate 1 still passes.

## 21 December 2026: districts stay out of scope

The resolver fills barangay, town and province, the levels every Philippine address has.
"District" means several things in addresses (Manila's 14 sub-municipalities, Davao City's
administrative districts, congressional and NCR statistical districts, and loosely, zones and
puroks), and PSGC records only Manila's. Manila's districts are scored as the City of Manila;
the others are ignored. This stays a limitation unless public official records with district
assignments become available to support training and evaluation. Since each Manila barangay
belongs to one district, a resolved barangay would give Manila's district for free if it's
ever needed.

## 21 December 2026: a ZIP alone may name the town

Signed off after the blind label review, in which the reviewer settled 8 of 300 towns from the
ZIP. The oracle now marks a town `either` when the written ZIP names it and the written
province agrees (or, with no province, nothing else contradicts it). It is `either`, not
`fill`, because reading a ZIP needs a lookup, so a blank stays acceptable. R1 fills such towns
with evidence `zip`. Gate 1, re-run on regenerated data: town false-fill 0.17% / 0.66% / 0.25%,
guess 0.42% / 0.54% / 0.36%, recall 90.9% / 88.2% / 84.6% (realistic / adversarial / shifted);
all targets hold.

## 21 December 2026: first real-data scoring, PhilHealth scoring half

`scripts/score_real.py`: 2,506 facility addresses whose listed municipality matches one PSGC
town; every fill other than the listed town counts as wrong (real data has no ambiguity
labels). Town false-fill rate and recall, 95% Wilson intervals:

| Layout | B0 | B0′ | R1 |
|---|---|---|---|
| street, town, province | 11.7% wrong, 86.2% recall | 0.3%, 97.3% | **0.1% (0.0 to 0.3), 94.4%** |
| street, town | 1.0%, 81.1% | 1.0%, 81.1% | **0.3% (0.1 to 0.6), 84.2%** |
| street only (town left out) | 77.5%, 0.6% | 77.5%, 0.6% | **3.3% (1.7 to 6.1), 10.6%** |

**The scoring half is contaminated.** The first run showed R1 filling a wrong town 19.6% of the
time on the street column alone, and I diagnosed two causes on the scoring half itself before
moving to the calibration half: bracketed old names ("DARAGA (LOCSIN)") and a lone name that is
also a barangay's elsewhere, read as the town when entries end at the barangay. A third fix (a
ZIP or barangay that contradicts the named town no longer counts as support) came from the
calibration half only. All three are general rules, not row patches, but the figures above
are optimistic for that reason and need confirming on fresh real data (the gold set).

Findings: on a full address R1 is as accurate as B0′ with fewer fills (94.4% against 97.3%
recall); it leaves more blanks when only a town is written, because a lone town name that is
also a common barangay name now needs a province, ZIP or barangay to back it. With the town
left out, R1's 3.3% false-fill misses the 2% target: entries without a town are where its risk
lives. On the synthetic gate 1 data the same fixes cut false fills (0.17% to 0.07% realistic)
for 0.4 points of recall.

## 21 December 2026: corrections from the end-of-day review

Two reviewers checked today's work; these entries above need correcting.

- **"Seed 2 was never used to build R1" (gate 1 entry) is false.** R1 was fixed today while
  looking at seed 2 (short forms, repeated towns, the ZIP rule, the barangay guard). Seed 2 is a
  development seed, so that is allowed, but gate 1 on it is not an untouched check. A
  confirmation run on seed 6, never used before, at 20,000 cases per suite, oracle version 3,
  gives town false-fill 0.05% / 0.12% / 0.15%, guess 0.08% / 0.41% / 0.57% and recall
  91.5% / 88.4% / 85.4% (realistic / adversarial / shifted): every target holds. The hold-out
  seed still decides the release.
- **The ZIP rule grades itself.** Generated ZIPs come from the same index R1 reads, so a ZIP
  fill can't be wrong in the benchmark (1,553 right, 0 wrong on gate 1). On real data ZIP fills
  are right about 93% of the time. Until the generator writes wrong or stale ZIPs, ZIP-evidence
  precision is quoted from real data only, and report 02 shows ZIP fills apart.
- **Labels changed without a version.** The misspelled-barangay and ZIP rules relabeled the same
  texts under generator version 12. `ORACLE_VERSION` (now 3) is recorded and gated from now on.
- **126dec8 blanked Manila and other big cities** ("TONDO, MANILA", "PASIG"); fixed by weighing
  a lone name against the population of its namesake barangays.
- **Real-data figures:** both PhilHealth halves have now been used to diagnose fixes. On the
  calibration half the street-only layout gives 6.7% wrong fills; the two layouts that include
  the listed town mostly test that street text doesn't derail R1. About 10% of rows (no single
  PSGC match for the listing) are left out.
- **Group comparisons** in report 02 now resample towns, adjust for the number of groups and
  compare each group with the rest. With that, the rural gap stays (90% against 92%) and the
  BARMM and MIMAROPA gaps don't. NCR has too few towns to test; it holds a disproportionate
  share of R1's wrong fills (0.30% against 0.05%).

Open from the review, not done today: the misspelled-barangay rule reads the true barangay
instead of checking that the misspelling is closest to one barangay; the oracle and R1 check
the ZIP against a written town slightly differently; the generator should write wrong ZIPs;
CI doesn't execute report 02.

## 22 December 2026: the review's open items

- **The misspelled-barangay rule no longer reads the truth** (oracle version 4). A misspelled
  barangay is corrected to the nearest barangay name among the towns the other parts allow and
  the written province (every name, if neither is written), at most two letters off and with no
  tie. The town is `either` only if that correction points to the true town. A test swaps the
  true barangay for another of the same town and checks that no town label changes; it fails
  under version 3. On development seed 3 (20,000 cases per suite) 4, 8 and 15 town labels go
  from `either` to `abstain`.
- **"MUNICIPALITY OF" names a municipality only**, in the oracle and in R1, as city wording
  names a city. R1 didn't read the wording at all before, and missed every such town.
- **The generator writes wrong ZIPs** (version 13): 5% of written ZIPs are replaced by one of
the ZIP codes up to five places on either side that belong to another town, as a stale or
misremembered ZIP would be. The rate is an assumption: real data puts ZIP-only fills at about 93%
right. On seed 3, R1's ZIP-only fills are now wrong 2.9%, 6.0% and 8.8% of the time (realistic,
adversarial, shifted), where before they couldn't be wrong.
- **The oracle's and R1's ZIP checks.** Before the wrong ZIPs, R1 never filled a town from the
ZIP where the oracle said to leave it blank (seed 3, all suites), so the two checks agreed
wherever it mattered. With wrong ZIPs, R1 now refuses a ZIP whose town disagrees with a written
part that is plainly a town ("CITY OF CGAYAN DE ORO, 9001"). A plain name doesn't veto the ZIP: on
the PhilHealth calibration half such names are barangays and districts (entries like "ZONE 3,
POBLACION, SAN ROQUE, 4410", a made-up example), and vetoing them lost 14 right fills to avoid 1
wrong one.
- **Rejected: blanking a lone town when its barangay is only another town's.** It removed 7
of the 19 wrong street-only fills on the calibration half (mostly a barangay of Iloilo City
followed by "JARO", Jaro district of Iloilo City), but cost 4.7 points of recall with the town
listed, because real barangay names often differ from PSGC's ("CENTRO 3", "DISTRICT II",
"NOVALICHES").
- **Street-only false fills stay open.** On the calibration half, R1 gives 6.6% wrong fills
  with the town left out (19 of 286), unchanged by today's fixes. Seven are Jaro, which the
  district decision of 21 December leaves out of scope. Both PhilHealth halves have been used
  to diagnose, so the gold set decides whether the street-only layout gets its own threshold.
- **Results, development seed 3, 20,000 cases per suite, generator 13, oracle 4**, R1 before
  and after today's changes: town false-fill 0.21% to 0.15% (realistic), 0.48% to 0.41%
  (adversarial), 0.66% to 0.53% (shifted); recall 90.5% to 92.5%, 88.0% to 90.4%, 84.4% to
  86.4%; guess rate 0.48%, 0.58% to 0.54%, and 0.69%. The PhilHealth figures don't change:
  no real entry writes "MUNICIPALITY OF".
- **CI runs report 02** on a gate 1 run of 1,500 cases per suite (seed 1), so a change that
  breaks the notebook fails on the push. The committed text keeps the 50,000-case numbers.
- **Barangay resolution** (planned for 23 December, done today). R1 looked barangays up by
  exact name only. It now also reads numbered names with their label ("BRGY 7" is "Barangay
  7"; "Bgy. No. 61, Cataban" is also "BRGY 61" or "CATABAN"), a barangay glued to a site part or
  to the town when a comma was dropped, and a misspelling of up to two letters with no tie,
  always within the settled town. Two rules came out of the first run: a bare number is a house
  number, not a barangay ("384, SANTA CRUZ" had become Barangay 384 of Manila's Santa Cruz), and
  a numbered barangay never chooses the town, because outside Manila such numbers are often
  informal ("BRGY. 2, SAN NICOLAS" on the calibration half became Manila). A lone province name
  now also brings in its namesake city for a barangay-only reading ("BARANGAY 3, ISABELA" may
  be the City of Isabela). Recall counts `fill` labels only, and misspelled barangays are never
  `fill`, so the recall gain below comes from numbered and glued names; misspellings show only
  in `either` coverage. Seed 3, 20,000 per suite, before and after: barangay recall 82.4% to
  90.9%, 81.6% to 88.4%, 73.9% to 83.0%; barangay false-fill 0.07% to 0.01%, 0.05% to 0.02%,
  0.03% to 0.00%; town guess rate 0.48% to 0.16%, 0.54% to 0.37%, 0.69% to 0.59%; town recall
  92.5% to 93.6%, 90.4% to 91.5%, 86.4% to 87.7%. On the PhilHealth calibration half: street
  only 6.6% to 6.3% wrong fills, recall 9.1% to 9.6%; street and town recall 86.2% to 86.7%;
  full address unchanged (0.0%, 94.3%).

## 22 December 2026: corrections from the end-of-day review

- **The oracle still read the truth for misspelled towns.** It corrected a misspelled town to
  the true town's name however far off ("BTUAN" is one letter from both Batuan and Bauan;
  "SOO. TIMAS" is four from Santo Tomas). Oracle version 5 corrects it to the nearest town name
  in the written province, at most two letters off, no tie. The barangay also counts as
  knowable only in the town a reader lands on, not in the true town when the order convention
  or a wrong ZIP points elsewhere. Labels only move from `either` to `abstain`.
- **R1 missed most numbered Manila barangays** ("BRGY 649, TONDO, MANILA": 32 of 74 found on a
  5,000-case run); fixed.
- **Barangay recall counts `fill` labels only**, and misspelled barangays are never `fill`, so
  the barangay recall gain above isn't from the misspelling correction; report 02 now gives
  `either` coverage too.
- **ZIP-only precision mostly restates the assumed 5% rate**: every wrong ZIP-only fill on gate
  1 comes from an injected wrong ZIP. The rate wasn't fitted to real data, where ZIP fills are
  right about 93% of the time, so the benchmark is more optimistic than the real data here.
- **Calibration-half figures chose rules** (the ZIP veto, numbered barangays), so the street-only
  change from 6.6% to 6.3% is a few cases in 286 and within noise.
- **Confirmation on an unused seed.** Seed 4, never used before, 20,000 cases per suite,
  generator 13, oracle 5, R1 at b15b3bd: town false-fill 0.14% / 0.34% / 0.48%, guess rate
  0.32% / 0.41% / 0.47%, recall 93.9% / 91.5% / 87.7%; barangay false-fill 0.01% / 0.02% /
  0.01%, recall 92.0% / 89.9% / 83.8% (realistic / adversarial / shifted). Every target holds.
- **Left as they are:** a misspelled barangay can be corrected to a one-letter neighbor over the
  true name two letters off (1 of 3,353 fills on a 5,000-case run); "MUNICIPALITY OF CEBU CITY"
  is read as the city; wrong ZIPs are always valid nearby codes, never typos that name no town.

## 22 December 2026: the sign-offs

Five decisions, all signed off on 22 December. Every number they set is listed, with its
source, in [NUMBERS.md](NUMBERS.md).

1. **The recall floor stays at 70% for v0.2.** R1 clears it by 14 points or more, but a target
   raised after seeing the results would be a moved goalpost. Gate 2 sets the real-data floor
   after measuring. *(Superseded: gate 2, on 23 December, set no real-data recall floor.)*
2. **Site detail is recalibrated** (generator version 14). The sampler's hard-coded rates move
   to `site:` in `config/synth.yaml`, each divided by the rate ratio measured against
   Overture's typed lines outside Metro Manila. Outside Metro Manila the ratios are now 1.2
   (house or lot numbers), 1.2 (puroks, sitios and zones), 1.0 (blocks and lots) and 1.0
   (subdivisions), from 2.1, 2.4, 4.8 and 4.1. Against PhilHealth's lists, by the odds-ratio
   rule, 7 of 10 features agree, from 3. (The commit message of 1d74649 says 8; it is 7.)
   Barangay labels stay as they are, because the sources disagree. The shifted suite keeps the
   first rates, so a resolver is still tested on heavy site detail.
3. **Style stays one mix.** The resolver must ignore style, and tests check that formatting
   doesn't change its answers. A style preset per source is future work.
4. **R1 is cautious by default.** A town named by a lone part with nothing to back it (no
province, Metro Manila, ZIP, barangay of that town, or town wording) goes to a new
`review_city_code` column instead of the field. On the PhilHealth calibration half, town-left-out
wrong fills fall from 6.3% to 2.1% (95% interval 1.0% to 4.5%) with no right fill lost there;
where entries end with their town, recall falls from 86.7% to 73.7%, and all 468 withheld towns
are right. A sweep of the older barangay-share guard (0.1, 0.03, 0.01, any namesake barangay)
found no middle setting: requiring any namesake barangay left 4.7% wrong fills and still cost 6
points of recall. The cost is handled by the review column and by `--permissive` for sources known
to end with the town; on synthetic seed 3 it is 3 to 5 points of town recall. A written "TONDO"
now matches the district Tondo I/II. The rules the gold set applies to this are fixed in
NUMBERS.md, section 9, before it is labeled.
5. **The wrong-ZIP rate is measured, 3%.** Of 236 ZIPs that end a PhilHealth entry (both
halves; this measures the data, not R1), 7 name another town than the listed one: 3.0%, 95%
interval 1.4% to 6.0%. Counting any four-digit number gave 10.6% on the calibration half, but most
of those were house numbers (like "2001 MABINI STREET", a made-up example). This replaces "real
ZIP fills are right about 93% of the time", which came from an earlier R1 and measured R1, not the
ZIPs.

Seed 3 (20,000 per suite, generator 14, oracle 5), cautious R1: town false-fill 0.14% /
0.23% / 0.29%, guess 0.47% / 0.59% / 0.36%, recall 90.1% / 88.8% / 84.2%; review candidates
right 99.2% / 92.1% / 98.2% (realistic / adversarial / shifted).

Gate 1 after the sign-offs (seed 2, 50,000 per suite, generator 14, oracle 5, R1 cautious, data
at 038fda0): town false-fill 0.13% to 0.33%, guess 0.31% to 0.46%, recall 84.3% to 90.5%;
every target holds. With the stricter statistics of report 02, cautious mode's recall cost
shows as small but significant gaps: addresses that leave the province out (87% against 91%),
BARMM (87% against 91%), and residential and rural places (90% against 91%). They are where
lone town names are most common; the withheld towns are in `review_city_code`.

## 22 December 2026, evening: corrections from the review of the sign-offs

- **The ZIP index misread shared ZIPs.** PHLPost gives 4606 to both Capalonga and Jose
  Panganiban; the index took the first name, so R1 filled Capalonga for Jose Panganiban
  addresses, and four of the seven "wrong ZIPs" behind the 3% rate were this error. A ZIP shared
  by several towns now names none (13 ZIPs; generator version 15). The measured rate is 3 of
  227, 1.3% (95% interval 0.5% to 3.8%), and the generator uses it. `scripts/measure_real.py`
  reproduces it and the cautious-mode table.
- **Cautious mode, reframed.** The 22 December entry said it lost no right fill and that "all
  468 withheld towns are right". It costs one or two right fills on entries without a town, and
  the withheld towns in the "street and town" layout are right by construction, so they are a
  cost, not reassurance. On the scoring half, which wasn't used to design the rule, wrong fills
  with the town left out fall from 3.2% (1.7% to 6.0%) to 1.8% (0.8% to 4.2%); both upper bounds
  miss the 2% target. Street-and-town recall falls from 89.9% to 77.9%. Support for a lone town
  name now needs a barangay written exactly, not one two letters off, and a review candidate
  found only by the reverse reading is kept. Exempting cities from cautious mode was tried and
  rejected: 3 more points of recall, but wrong fills with the town left out rose from 1.8% to
  3.2% on the scoring half. "STA. MESA, MANILA" goes to review, since Santa Mesa isn't one of
  Manila's districts.
- **Oracle version 6**: a lone province name is doubted only when a town of that name lies in
  another province ("BULACAN" is Bulacan province either way). A form label had changed a
  province label, which surface formatting must never do.
- **A lost Ñ next to a consonant** ("SAG?AY") is restored when that spells a PSGC name.
- **The gold set comes from Overture**, not PhilHealth (both PhilHealth halves have been used to
  diagnose); NUMBERS.md section 9 restates its rules for that source: weighted strata, the
  adoption bar for any switch to permissive, and the postcode field for the ZIP check.
- **Smaller figures corrected in NUMBERS.md**: the site-rate arithmetic (a joint solve for house
  numbers, a union for puroks), the Metro Manila house-number ratio (0.8, not 0.7), the matched
  share of PhilHealth rows (97.5% and 90.5%, not "about 90%"), damaged letters (1.5%).
- **Confirmation on an unused seed.** Seed 8, 20,000 per suite, generator 15, oracle 6, cautious
  R1 at 7285aa4: town false-fill 0.10% / 0.18% / 0.28%, guess 0.16% / 0.59% / 0.43%, recall
  90.2% / 88.6% / 83.9%; barangay false-fill 0.01% / 0.02% / 0.00%, recall 91.3% / 89.4% /
  83.9%; review candidates right 97.9% / 88.4% / 98.2% (realistic / adversarial / shifted).
  Every target holds.

## 22 December 2026: release v0.2.0

`make release` ran once on the hold-out seed (7), 50,000 addresses per suite, generator 15,
oracle 6, code at d3cf1bb. R1 (cautious): town false-fill 0.08% / 0.13% / 0.23%, guess rate
0.29% / 0.40% / 0.45%, recall 90.0% / 88.4% / 83.5% (realistic / adversarial / shifted); every
release target is met (`ph-address gate --targets`). B0′: false-fill 4.5% / 7.1% / 7.5%. R1's
run is recorded in `benchmarks/r1_holdout.json`, B0's in `benchmarks/b0_holdout.json`, and
report 02 is rebuilt from it. The B0 manifests say `git_dirty: true` because the release had
just written `r1_holdout.json`; the code was d3cf1bb in both. The release now writes both
baselines at the end.

## 22 December 2026, night: corrections from the review of the release and triage

- **The release entry above overstated a fix.** Writing the baselines at the end didn't make
  the B0 runs clean: the temporary `benchmarks/*.next.json` file was untracked but not ignored,
  and a manifest counts untracked files as dirty. The release now keeps its temporary baselines
  under `data/` (ignored), clears them at the start, and gate 1 refuses untracked files too.
  The v0.2.0 baseline files also record package version 0.2.0.dev0, since the version was set
  after the run.
- **Triage judged a file by that file.** `ph-address check` computed readiness from the same rows
it routed, using their true towns, so it crashed on real data (no true town) and a row's group
depended on the batch size. Readiness now comes from a reference audit on development seed 1
(`src/ph_address/data/verdict_audit.json`, `make audit-verdicts`), at a Bonferroni-adjusted level
for the six (verdict, basis) pairs; `check` reads any CSV or parquet with an address and a typed
town, and prints a file's own audit only as a check when it has true towns.
- **Verdict kinds.** A typed name that is other towns' ("QUEZON" for Quezon City) is now a
  correction, not a respelling; city wording names a city only ("SAN JUAN CITY" isn't San Juan,
  Batangas); a right but shared name ("SAN JOSE") is a keep, not a correction; a Manila district
  is a respelling of the City of Manila. With these, 90.7% of corrections agree with the
  generator's expected action (43.5% before); the audit by true town is unchanged in substance.
- **Robustness:** empty, all-flag and repeated-index inputs no longer crash; triage aligns by
  position.
- **Docs:** README's B0 false-fill was the v0.1 figure (18.6%; it is 18.5% [18.2, 18.9]); the
  real-data sentence now says both PhilHealth halves were used to diagnose earlier fixes; report
  01's text quoted generator 3 figures and a noise-chart title its own table contradicted, and
  now gives the hold-out figures with a computed title; EVALUATION.md's table gives the v0.2.0
  hold-out for B0 and R1; NUMBERS.md records the release figures and the verdict audit.

## 23 December 2026: the gold set

The hand-checked gold set was labeled on 23 December, three days early, and scored once by the
rules fixed in NUMBERS.md, section 9, before labeling. 200 entries from Overture's business
listings (scoring half, never used to diagnose R1), drawn in strata by R1's outcome on the typed
line and weighted back to the pool. The human labeler found the true town for 193 (7 can't
tell), reading each entry first and checking with references afterward. R1's sealed answers
matched R1 at scoring time on all 200. Intervals are Wilson for counts and a stratified
bootstrap (2,000 draws) for pool-weighted rates.

*The bracketed intervals in this table come from the stratified bootstrap that the evening entry
below supersedes; the default's interval is 1.3% [0.5, 5.1] by the stratified Jeffreys posterior.*

| R1 on the gold set | Wrong fills (count) | Pool-weighted wrong fills | Pool-weighted recall |
|---|---|---|---|
| typed line, cautious (default) | 5 of 116, 4.3% | 0.5% [0.2, 0.9] | 8.8% |
| typed line + locality field, cautious | 7 of 123, 5.7% | 1.2% [0.1, 3.3] | 27.9% [16.8, 39.3] |
| typed line + locality field, permissive | 10 of 174, 5.7% | 4.0% [0.5, 10.5] | 76.1% [64.2, 87.4] |

- **Rule 1, cautious mode stays the default:** 16 of the 37 towns cautious mode withheld were
  wrong (43%, [29, 59]), so filling them, as permissive mode does, misses the target.
- **Rule 2:** where the typed line names its town, withheld candidates were right 17 of 19
  (89.5%, [68.6, 97.1]), far from the 98% that would justify recommending `--permissive`.
- **Rule 4, the model rater:** labeled blind; the human labels were made without seeing it.
  Same true town on 193 of 193 (lower bound 98.0%); "is the town written in the line?" agreed on
  93% (κ 0.88). Reported as agreement with a model rater, not a second human.
- **Wrong-ZIP check:** 8 of 144 postcodes in Overture's postcode field name another town than the
  true one, 5.6% [2.8, 10.6]. The interval overlaps the measured 0.5% to 3.8%, so by the rule
  the generator's rate stands.
- **A bug the gold set found:** four of R1's five wrong fills read a leading unit or house number
as a ZIP (like "4213, MABINI ST", a made-up example), through the reverse reading for
province-first entries. Fixed in fc31ff2 after scoring; the figures above are for the sealed,
unfixed R1, and the gold set can't confirm the fix. The fifth wrong fill names both Naga, Cebu and
Naga, Camarines Sur.
- **Gate 2** (the real-data target) is set by the project owner from these figures.

## 23 December 2026: gate 2, the real-data target

Signed off by the project owner after the gold set was scored. The real-data target judges the
default use: R1 in cautious mode on the typed address line, with the same bar as on synthetic
data, an upper 95% bound under 2% for wrong town fills, weighted to the whole source. There is
no real-data recall floor, since Overture's typed lines mostly leave the town out, so recall
there measures the source more than R1.

**Gate 2 passes** *(superseded: not shown, see "evening: gate 2 corrected")*: 0.5% [0.2, 0.9] on
the gold set (sealed R1, before fc31ff2). Recorded as context, not targets: typed line plus
locality field, cautious, 1.2% [0.1, 3.3]; the same in permissive mode, 4.0% [0.5, 10.5], which
would fail, and is why permissive stays opt-in.

## 23 December 2026: gate 3, is there room for a model?

`scripts/gate3.py`, development seed 1 (60,000 cases) and the PhilHealth lists (both halves,
used for diagnosis, so optimistic). Lower bounds at a Bonferroni-adjusted level for five kinds.

| Evidence | Synthetic precision [bounds] | PhilHealth |
|---|---|---|
| named | 99.89% [99.83, 99.92] clears | 99.97% (3,657 fills) |
| named+barangay | 99.81% [99.47, 99.93] clears | 98.31% [95.97, 99.30] (472) |
| named+zip | 100.00% [99.59, 100.00] clears | none |
| barangay | 99.89% [99.04, 99.99] clears | 96.85% [93.43, 98.52] (349) |
| zip | 98.38% [97.26, 99.04] **below the bar** | 98.96% [94.85, 99.80] (192) |

- **ZIP-only fills fall below the adoption bar** on synthetic data, where their errors come from
  the generator's measured 1.3% wrong ZIPs. By the rule in EVALUATION.md such evidence may only
  write a hint. Whether to apply that now, moving ZIP-only towns to the review column, is the
  project owner's decision (pending).
- **Barangay-only fills clear on synthetic data and the gold set** *(superseded: 35 of 35 clears nothing; see "evening")* (35 of 35), but are 96.85% on
  PhilHealth, which was used for diagnosis and is small; noted for the next real sample.
- **No model in v1.0.** R1 leaves 12.6% of the towns the text settles blank on synthetic data;
  the clearest place for a model to add fills is the review candidates, which are right 95.64%
  [94.49, 96.56] of the time on synthetic data and 57% (21 of 37) on the gold set. A model would
  have to reach 98% and be shown to on real data, and 37 hand-checked candidates can't show it.
  The gap stays a finding: building a model needs a larger hand-checked sample first.

## 23 December 2026, evening: gate 2 corrected, and the review of the day

**Gate 2 isn't shown to pass.** The entries above give the default's gold-set figure as 0.5%
[0.2, 0.9] and say gate 2 passes. That interval came from a stratified bootstrap, which can never
draw an error from a stratum that has none; all five wrong fills are in the ZIP stratum (5 of 19),
while the error-free strata hold almost all the weight (named, 0 of 45, is 76% of it). A
stratified Jeffreys posterior gives a median of 1.3% and a 95% interval of [0.5%, 5.1%], with a
27% chance that the rate is above 2%. So 200 addresses can't show the target is met, and can't
show it is missed. The target stands as signed off; the result is "not shown", and the owner
decides how to proceed. Also corrected:

- The scorer scored the default on R1 as it is now; it now scores the sealed answers (5 of 116, as
  published). The other layouts weren't sealed, so their figures are R1 after fc31ff2, on items
  that found that bug, and are context only.
- Gate 3: "barangay-only fills clear on the gold set" is wrong; 35 of 35 has a lower bound of about
  90%, which clears nothing. ZIP-only fills fall below the bar at the lower bound (97.26%); their
  point estimate is 98.38%. On PhilHealth, named+barangay fills (lower bound 95.97%) are below too.
- The plan in section 9 expected gate 2 to set a real-data recall floor; it set none, as argued
  above. Rule 4 was added on 23 December while the labels were being made; it governs reporting
  only.
- The model rater named a town on 5 of the 7 items the human couldn't place.

## 23 December 2026: v1.0 ships with gate 2 not shown

The project owner decided to release v1.0 with the real-data target reported as not shown
(about 1.3%, 95% upper bound 5.1%, on 200 hand-checked addresses), rather than label about 200
more first. Showing the target would take roughly 200 more error-free addresses from the named
and barangay strata; that is future work. Everything else for v1.0 stands: the synthetic
targets on the hold-out, the gold set's case for cautious mode, and the independent agreement
with the model rater. The hold-out seed runs once more, for this release, on the code shipped.

## 23 December 2026: release v1.0.0

`make release` ran on the hold-out seed (7) at 3019ac5, 50,000 addresses per suite, generator 15,
oracle 6. Two earlier attempts at 43be29f stopped with out-of-memory errors partway through the
adversarial suite, caused by an unrelated process holding most of the machine's commit limit;
they scored and recorded nothing, so the hold-out was still used once, by this run. R1:
false-fill 0.08% / 0.13% / 0.23%, guess rate 0.29% / 0.40% / 0.43%, recall 90.0% / 88.4% /
83.3%; every synthetic target is met (`ph-address gate --targets`). Against v0.2.0 only the
shifted suite moved, from the leading-number ZIP fix (fc31ff2). The baseline files record
version 1.0.0 and a clean tree. The real-data target is reported as not shown (entry above).

## 23 December 2026, night: the v1.0 audit

Six independent reviews of v1.0.0 (code, statistics, data and pipeline, evaluation design,
writing, security and privacy) graded it between C+ (evaluation design) and B+ (writing). Fixed
after verifying each by running code:

- **A ZIP written after the place with no comma** ("SAN ANTONIO, QUEZON CITY 1105") made every
  field blank. The parser now splits it off when what is left is a town, province or region name
  (never a unit label like "STALL 2500"). Development seed 3: recall up about a point in every
  suite, wrong fills and guesses unchanged; PhilHealth unchanged.
- **The API failed outside the repo folder**: the verdict audit now ships with the package
  (`src/ph_address/data/verdict_audit.json`).
- **A review candidate from the reverse reading could contradict a city named outright**; it is
  now dropped when it does.
- **Ingest cut or crashed on unquoted commas**: a one-column file keeps the whole line as the
  address, and a wider row is refused with its line number.
- **Real addresses had been copied into tests and docs** from the Overture and PhilHealth sets
  (public business and facility addresses), against the project's own rule. They are replaced
  by made-up equivalents; the git history and some commit messages still hold them.
- **Framing:** the README and write-up gave the gold-set figure as "about 1.3%", the posterior
  median; they now give the observed 0.5% first, the 1.3% and 5.1% with what they are, and the
  8.8% of towns R1 fills on those lines. The status line says the synthetic labels come from the
  same author's rules. This log now opens with a current-state table and marks superseded entries.

Left as known weaknesses, recorded here rather than fixed in v1.0: the synthetic suites measure
agreement with one author's labeling rules; no external tool (B1, B2) was compared *(done the next
day)*; the gold set is 200 business addresses, labeled by one person plus a model rater, and its
labels aren't published; the `either` label lets right fills count toward precision without a
coverage floor; synthetic intervals don't account for clustering by town; OSM and Overture halves
can share towns through unmatched rows; the ZIP index drops 26% of PHLPost entries *(fixed in the
late-night entry below, as are the unpublished labels, tag-pinned Actions, clustering and the
advisories where a fix exists)*; real-data inputs depend on third parties that change; GitHub
Actions are pinned by tag; two optional dependencies have advisories (Pillow, soupsieve).

## 23 December 2026, late night: the audit's remaining weaknesses

Each was checked by running code before and after the change (development seed 3, 20,000 per
suite; the PhilHealth lists; the gold set).

- **The ZIP index dropped 467 of 1,783 PHLPost entries.** An entry now falls back to its city
  ("Tondo, Manila" is the City of Manila's) and to a single close spelling at ratio 90 or more
  ("Dasmarinias"); 1,549 match. A sample of 40 recovered entries was all right. Generator 16
  writes these ZIPs.
- **R1 doesn't fill a town from a recovered ZIP alone.** On the same cases, using all 1,549
entries for ZIP-only fills raised wrong fills by 0.01 to 0.03 points for 0.15 points of recall, a
loss at 49 blanks per wrong value; ZIP-only fills were already below the adoption bar (gate 3).
The recovered entries still back a town the text names. Result: wrong fills unchanged in every
suite, recall up about 0.1 point. Demoting ZIP-only fills altogether stays the project owner's
decision (gate 3).
- **Oracle 7.** The new ZIPs exposed a labeling rule: in "DARUBBA, QUEZON" the part read as the
  province names Quezon province, but the place is Quezon, Isabela, and the province was labeled
  settled. A part read as the province that isn't the true province no longer settles it. A form
  label may change a label only by naming which part is the barangay ("BRGY: BAGUIO").
- **Precision counted `either` cases.** Precision on `fill` cases and `either` coverage are now
  given beside it (seed 3, R1 realistic: 99.97% and 46.1%).
- **Intervals assumed independent cases.** Each rate now also records an upper bound that allows
for cases of one town being alike: the wider of Wilson's and a bootstrap over whole towns, left
blank with fewer than 20 towns. On seed 3 it is at most 0.7 points wider than Wilson for any town
rate (false-fill 0.194% vs 0.191%). That is weak evidence that clustering matters little, since
the town bootstrap alone undercovers rare events (93% to 95% against 97.5% in the re-audit's
simulation); an earlier draft of this entry read more into it and was corrected the same day.
- **Halves could share towns** through unmatched rows grouped by locality: 3.9% of Overture rows
  and 1.7% of OSM rows. The split is kept as it was, since changing it would move gold items
  between halves; such rows are flagged (`crosses_halves`). The gold set without its 15 flagged
  items: 5 of 108 wrong, 0.5% weighted, recall 8.7% (unchanged).
- **Outsiders couldn't check the gold set.** Its labels are published with hashed Overture ids
  and no address text, and `scripts/score_gold.py` rebuilds the default's figures (counts,
  weighted rates, the posterior under two priors, the cross-half sensitivity) from them. The
  locality-field layouts, the withheld towns and the rater figures need the private sheet.
- **Barangay populations were keyed differently from the barangay index** for Roman-numeral
  names; fixed, no case changed.
- **Hardening:** Actions pinned by commit, Docker examples bound to 127.0.0.1, soupsieve
  upgraded. Pillow 13.0.0 has an advisory with no fixed release; it comes only with the chart
  and PDF extras.
- **Reviewed, not changed:** the oracle labels a line whose only reading lands on the wrong
  town as `abstain`. No reader can get the true town from it, so a fill there is a guess and is
  counted as one.
- **Not done:** an outside baseline (B1, B2) needs a large download (a parser model or a
geocoder), which waits for the project owner's go-ahead; the gold set stays 200 business addresses
labeled by one person. *(Superseded the next day: B1, B2 and a learned model were run without a
large download; see "outside baselines".)*

PhilHealth figures are unchanged (street, town, province: 0.1% wrong fills on the scoring half,
recall 94.4%); the wrong-ZIP rate is 3 of 228 (1.3%).

## 24 December 2026: outside baselines, a learned model, and what kit 2 must show

An independent strength review found the weakest point to be that R1 was compared only with its
own exact-match baselines. Two methods this project didn't design, and one learned from its
synthetic labels, were run on development seed 2 (20,000 per suite) and on the gold set's typed
lines:

- **B1, fuzzy matching** (RapidFuzz, province constraint, ties refused): 0.44% / 2.23% / 1.10%
  wrong towns on synthetic data, recall 81% / 58% / 72%; on the gold set 16 of 84 wrong, 9.2%
  weighted. A fair simple method is much closer to R1 on synthetic data than B0′ was, so the
  README's comparison with B0′ alone overstated R1's lead there.
- **B2, the `psgc` package's own parser:** 21% to 30% wrong on synthetic data, 33% on the gold
  set. It reads the province as the town, the error this project found first in B0.
- **M1, a learned candidate scorer** (gradient boosting on 14 plain features, trained on seed 4,
  threshold 0.965 set on seed 5 so the upper bounds on wrong fills and guesses both stay under
  2%): 0.04% / 0.21% /
  0.13% wrong towns, guesses 0.7% to 1.2%, recall 80% / 72% / 71%; on the gold set 6 of 68
  wrong, 4.4% weighted. A first version, labeled only by "is this the true town", guessed on
  4% to 10% of ambiguous cases; labeling a lucky guess as a negative fixed that.
- **Not run:** libpostal (a 2 GB model and a C build) and the `barangay` package (Python 3.13
  only; this machine's 3.13 install is broken).

Conclusion, from a paired check on the same 193 gold items: R1 is clearly ahead of B1 (16
wrong fills against 5, McNemar p = 0.03) and B0′ (19, p = 0.007). Against M1 the counts are 6
and 5 (p = 1.0): all of M1's errors are on lines whose town R1 withholds, and on the 51 items
both fill, neither is wrong. The weighted gap (4.4% against 0.5%) comes from how much of the
source those lines are, not from items both answer. R1 stays: it is at least as accurate, fills
more towns (8.8% weighted against 6.2%), and is explainable. Every method does worse on real
lines than synthetic, R1 included, which fits the generator being easier than real entries.

**Gold kit 2** is designed so a clean result can show gate 2: on the gold set's pool shares, 300
items weighted to the named and barangay strata give an upper bound of 1.5% if R1 makes no
error (2.5% with one error in the named stratum), and 400 give 1.2% (just under 2%, 1.97%, with
one). That is under the Jeffreys prior. Under a uniform prior, 300 can't show the target even
with no error (2.3%), and 400 can only with none (1.8%). The margins are thin either way, and
items that turn out unlabelable shrink them. It
is drawn fresh from Overture's scoring half, excludes kit 1's pool, and is sealed against the
released R1, since kit 1 found a bug that was then fixed, so it can't test the fixed R1 cleanly.

Production work: `--workers` (60,000 addresses in 12.7 s with 4 processes, against 38.6 s in
one), request ids and aggregate counters in the API (`GET /metrics`, no addresses), and a
written process for new PSGC editions (`docs/PSGC_UPDATES.md`, `scripts/psgc_diff.py`); the
`psgc` package's newest edition, the pinned one, lags PSA's.

## 23 December 2026: release v1.1.0

`make release` ran once on the hold-out seed (7), 50,000 per suite, generator 16, oracle 7, code
8621a9d (version 1.1.0, clean tree). R1: town false-fill 0.09% / 0.15% / 0.17%, guess rate
0.29% / 0.48% / 0.34%, recall 90.7% / 89.9% / 84.7%; every target met. B0′: 4.5% / 6.8% /
7.3%. The suites aren't v1.0.0's (more towns get a ZIP, one labeling rule changed), so the
change from v1.0.0 (0.08% / 0.13% / 0.23%, recall 90.0% / 88.4% / 83.3%) isn't a measured
improvement. Gate 2 stays not shown; gold kit 2 (400 items, the project owner's choice) is
sealed against this release and decides it.

## 24 December 2026: rules from the project owner's observations

The project owner supplied decision rules from what they observed during an internship. Only
their decisions and logic were used: no company data, records or figures. Each rule was checked
against R1 on made-up addresses first; R1 already handled most (street names spelled like
provinces, one-letter words that aren't initials, Roman numerals, reduplicated spellings, the
Manila district alias, town and province written twice). Three were missing and are adopted:

- **A poblacion backs no town whose name is also a common barangay's.** "PUROK 3, POBLACION,
  SAN PEDRO" now goes to review instead of filling the City of San Pedro (gold kit 2, H118: the
  place was Bagabag). A unique town name beside its poblacion is still filled. Cost, measured:
  development seed 3, 13 of 60,000 cases withheld (all were right; recall down 0.02 points);
  PhilHealth street-and-town entries, about 40 right fills per half withheld (recall 72.9% to
  71.5% and 77.9% to 76.3%) with no wrong fill avoided. Kept as the owner's decision; if more
  real labels show these fills are right at 98% or more, it should be reversed.
- **Two towns written: a barangay decides, otherwise no town.** "MATAAS NA BAYAN, LEMERY,
  CALACA, BATANGAS" now gives Lemery (its barangay), not Calaca (gold kit 2, H276). A
  province part is never a rival town.
- **A province cut short at the end** ("CAINTA, RIZA", "NABUA, CAMARINES") is read as the
  provinces it can start, and a town is filled only if exactly one reading settles one.

Building these exposed an older weakness: when the forward reading settles nothing, the reverse
reading could lose the written province ("SAN ISIDRO, SAN JOSE, NUEVA ECIJA" read as San Isidro,
Leyte). A reverse reading now fills a town only in a written province, or one a province-looking
part names itself ("COTABATO", "QUEZON").

A town and its province with no comma ("SAN MANUEL TARLAC 2309") was at first left out as safe to
leave blank; the project owner asked for it, and it is adopted below. These rules were found by
gold kit 2's errors, so kit 2 can't confirm them; they ship in the next release and are checked on
new data.

## 24 December 2026: gold kit 2

400 items, drawn fresh from Overture's scoring half (none from kit 1's pool), sealed against
R1 v1.1.0 and labeled by the project owner. R1 filled 346 towns and got 5 wrong: 1.4% weighted
to the source. Stratified Jeffreys posterior 1.6%, 95% upper bound 3.5%, P(above 2%) 0.32; under
a uniform prior 2.0%, upper bound 4.0%. **Gate 2 is not shown.** The two kits test different
versions of R1, so they aren't pooled; each puts R1's error rate on business addresses near 1%,
with upper bounds of 5.1% (kit 1) and 3.5% (kit 2).

The five: a ZIP the business wrote that belongs to another town (ZIP-only, H117); a barangay
spelled exactly like another town's ("del Remedios", H207); a poblacion read as backing "San
Pedro" (H118); a line naming two towns (H276); and a barangay moved in 2024 from Pikit to the
new Special Geographic Area town of Malidegao, written with its old town (H141). H118 and H276
led to the owner's rules adopted the same day; H141 suggests a rule for transferred barangays
(not adopted yet). Two labels (H141, H305) name Special Geographic Area towns, which have no
province name to match; the owner's own PSGC codes from the labeling sheet are used for them.

## 24 December 2026: a town right before its province; the ZIP rule measured

At the project owner's request, two more of their rules, from what they observed during an
internship (only their decisions and logic were used, no company data):

- **A town written right before its own province, no comma needed** ("SAN MANUEL TARLAC 2309",
  "PUROK 2 CAPAS TARLAC"): the name, then at most "CITY", a ZIP or a comma, then the province.
  Not after a word that continues a name (SAN, CALLE, NEW, UPPER ...) or a one-letter initial,
  not when the words before it and the name form a barangay's name ("PULONG STA CRUZ"), not
  when a road or another city follows the province ("MAUBAN QUEZON CITY"), and not when
  another town is written against it. Filled only when exactly one town fits. It runs last,
  when nothing else settles the town. Development seed 3: recall +3.2 / +1.9 / +3.4 points;
  wrong fills +0.002 / +0.010 / +0.007 points; guesses +0.08 / +0.04 / +0.11 points (every
  upper bound still under 2%). PhilHealth, street, town and province: recall 94.3% to 96.8%
  and 94.3% to 98.5%, wrong fills unchanged (0 and 2). Adopted.
- **A ZIP alone fills nothing unless backed** (its province written, Metro Manila written for a
  Metro Manila town, a written town it agrees with, or a barangay of that town few towns have;
  otherwise the ZIP's town goes to review). Seed 3, on top of the rule above: recall -0.11 /
  -0.29 / -0.16 points, wrong fills 0 / -0.006 / -0.027 points, guesses 0 / 0 / -0.054
  points. That trades about 20 to 50 right fills for 0 to 5 wrong ones per suite, which at 49
  blanks per wrong value is a gain only on the shifted suite. Built and tested behind
  `Resolver(strict_zip=True)`, off by default, awaiting the owner's decision (gate 3 put
  ZIP-only fills under the bar at the lower bound; gold kit 2's H117 is one more such error).
  **Decided the same day by the owner: off by default, and left to the user as a switch.**

**The break-even share of wrong ZIPs, and the switches as a user's choice (24 December).** The
strict ZIP rule's value depends on how often a source's ZIPs are another town's, which R1 can't
see, so it was measured by raising the generator's `wrong_zip` rate on seed 3 (20,000 cases per
rate, realistic and adversarial; `scripts/measure_switches.py`). The rule costs 69 and 106 blanks
per 20,000, so at 49 blanks per wrong town it pays once it avoids two wrong towns on the realistic
suite and three on the adversarial suite: it costs more at 3.0% wrong ZIPs and less at 5.0% on
both suites, so the break-even lies between 3% and 5%. The measured rate on PhilHealth is 1.3% (3
of 228; 95% interval 0.4% to 3.8%), below it, so the rule stays off. The wrong-town differences
are small counts (0 to 26), so the break-even is a range, not a point. The try-an-address notebook
now has a switch panel with these numbers and the per-address effect. Two findings on the way:

- **The switches were coupled.** The ZIP rule ran only in cautious mode, so turning both
  switches over silently undid it. They answer different questions about a source (does every
  entry end with its town; are its ZIPs careless), so they are now independent.
- **On synthetic data permissive mode costs less than cautious** (3,849 against 4,331 on
  realistic, 6,021 against 6,039 adversarial, 5,985 against 6,751 shifted): it fills 3 to 4
  points more towns for 4 to 10 more wrong ones. The generator seldom writes the case cautious
  mode is for, an entry ending at a barangay that shares a town's name. Real labels have it:
  5 of the 26 towns cautious mode withheld in gold kit 2 were wrong (19%, against the 2% at
  which filling pays). Cautious stays the default; the notebook shows both figures. A generator
  that imitates such entries is future work, and until it exists the synthetic suites
  understate the value of cautious mode.

## 27 December 2026: release 1.2.0

At the project owner's request, the hold-out (seed 7) ran on commit c206d08, a clean tree, and
every synthetic target held: R1 town false-fill 0.09% / 0.15% / 0.17%, guess rate
0.29% / 0.47% / 0.34%, recall 94.0% / 91.8% / 88.3%. The suites equal v1.1.0's (same generator,
oracle and seed; B0 and B0′ give identical figures), so the recall gain of 2 to 4 points comes
from R1's changes since v1.1.0, chiefly the owner's rules of 24 December.

A first run of this release was stopped part-way, because new parser code was written in the same
working tree while it ran. The realistic suite's R1 predictions had been made with that
uncommitted code, so the run was stopped, the new code moved to a separate worktree, and the
release run again from the start on the clean commit. Of the stopped run, only R1's evidence
counts on the realistic suite were seen; no rule or setting was changed after it. Releases now run
in a checkout that no other work touches.

## 27 December 2026: worded towns without a comma, and three NCR ZIPs

The project owner tried an address in the lookup notebook, "27 Kalachuchi Ave
Sampaguita St cor 315, Sta Cruz 1205 Makati City", and R1 filled nothing, because the parser splits
parts on commas alone. The owner also supplied a written audit of the logic of a pipeline they
built during an internship (place names public, examples invented, no company data) and asked
that its rules be adopted. These were adopted first, each measured on development seed 3:

- a town written with its wording ("X CITY", "CITY OF X", "MUNICIPALITY OF X") at the end of a
  part is split off, with its own ZIP and a trailing "METRO MANILA" or country;
- a barangay of two or more words after a house number is read as glued to the site, unless it
  ends in a street word ("4833 MABINI EXTENSION" stays a street);
- barangay respelling skips province and town names;
- the ZIP index keeps an NCR area inside its own city (1205 and 1208 are Makati's, 1621 Pateros's);
- emails and labeled account numbers are contacts, sheet error values are dropped, and exports
  are formula-safe.

On identical seed 3 cases, measured under the generator 17 and oracle 8 that the ZIP index change
required, town recall rose by 0.5 to 1.4 points, wrong towns went from 11 / 21 / 24 to 11 / 20 /
22, and barangay recall rose by 0.7 to 1.6 points with no new wrong barangay. The audit's case 15
changes one earlier expectation: "MAUBAN QUEZON CITY" now fills Quezon City, which its city
wording backs.

The strict ZIP break-even moved from between 3% and 5% wrong ZIPs to between 1.3% and 3% under
the new code and generator, mostly because R1 now blanks fewer addresses. At PhilHealth's 1.3%
the setting raises the total cost, so the owner's decision of 24 December (off by default)
stands. The 3% point rests on one wrong town in the realistic suite.

These changes were unreleased at the time; release 1.3.0 measured them on the hold-out.

## 27 December 2026: the audit's row checks and smaller resolver rules

The work continued through the project owner's logic audit in its own order, starting with a row
validator (`ph_address.validate`) that checks that a row's places can all be true at once; R1's
output on 4,500 synthetic addresses has no problem, and a test keeps it so. Four resolver rules
followed, each taken from the audit's synthetic cases: the ZIP veto for a town named like its
province written twice (audit case 13), glued periods (case 7), San Andres (Bukid) as Manila's
Santa Ana district with a district after a street word backing Manila (case 17), and the owner's
exception that a town with one barangay fills it. The oracle already accepts that fill. On
identical seed 3 cases (20,000 per suite) two Manila addresses gained the right town and nothing
else changed; one loss the first version of the ZIP veto caused ("CALAHUNAN, ILOILO, 5005,
ILOILO") was removed by letting a written barangay of the town outweigh the ZIP.

Not adopted yet: "..., MANILA, METRO MANILA" as weak evidence (case 19), which the audit asks to
re-measure on public data first and which no public source here can measure; and transferred
barangays, which need a dated list taken from the laws that moved them.

## 27 December 2026: verdicts for the barangay and the province

The next items of the owner's audit give typed barangay and province columns their own verdicts
and route a row by its worst part. Each lower part is judged inside the town that the town
verdict writes and inherits its basis, so nothing a typist alone supports is called ready. One
rule was changed after measuring it: with no town, a province the address writes no longer fills
or corrects a typed province, because on development seed 1 such fills were 96% right (a lone
"QUEZON" beside Metro Manila is Quezon City; "RIZAL" can be a street). It still confirms a typed
province. On the reference audit (seed 1, 60,000 rows), every address-backed pair clears the
98% bar except a barangay respell seen twice. The audit's policy of calling a "not
contradicted" keep ready is left to the user: it became the opt-in switch `--consistent-ready`
the same day (audit note in A16).

## 27 December 2026: the Street column

Items 3 and 45 of the owner's audit led to `street.street`, which rebuilds a street line from the
cell and R1's reading. Only settled places come out, from the ends of the parts (a labeled
barangay also from the start), with the guards of the audit: a name stays after a word that
continues it, after an initial, or after a barangay label that names an unsettled barangay.
Contacts stay out of the Street column, for privacy. The lossless check (audit case 29) holds on
6,000 generated addresses of development seed 3: every word is in the street line, among the
places taken out, or among the fillers dropped.

## 27 December 2026: same-address consistency

The last large item of the owner's audit (item 4) concerns rows that share an address (folded) but
were typed with different towns, and such rows now get a note; a generic address ("NATIONAL ROAD",
"PUROK 4", "SAME AS ABOVE") gets a note that it is no conflict, and two spellings of one town are
one town. On a synthetic file of 20,000 rows the remaining notes were the generator's own typing
errors ("Mexico, Pampanga" typed Lubao and Santa Ana).

Since R1 reads identical addresses alike, the fill groups rows by their Street column, as the
audit's own example requires ("UNIT 4, SAMPAGUITA BLDG" takes its town from the row that also
names Balagtas). It is off by default. On development seed 3 it was
wrong in all 5 rows it filled, because the generator repeats street names across unrelated
towns, and no public source here has real repeated addresses to measure it on. When turned on,
its fills carry the basis "same address", which triage calls not verified.

## 27 December 2026: the audit's remaining items

Adopted, each measured or tested: one-letter town misspellings (item 18; seed 3, correction off
against on: 520 more right towns, none wrong, two guesses; a version that ignored the written
province added 11 guesses and was dropped), foreign addresses (items 24 and 25), the owner's
"consistent is ready" policy as an opt-in switch (item 43), Excel output with a CSV fallback
(item 40), a change report between runs (item 37), and the verdict workbook (item 41). The
verdict audit and switch measurements were rebuilt on the new code; the same pairs clear and the
strict ZIP break-even stays between 1.3% and 3%.

Not adopted: a province hint column (item 23), because notebook 01 already joins a province
column into the address it reads, and in `ph-address check` it would let the typist's province
settle a town that the basis then calls address-backed. Waiting on sources the project doesn't
hold: given names (item 13, a public list such as the PSA's), transferred barangays (item 30,
the laws), "MANILA, METRO MANILA" as weak (item 21, a public measurement), sourced landmark,
coordinate and sitio tables (items 27 to 29), map hints (item 32, an online service), and a
crosswalk with a gaps sheet (items 33 to 35, the user's own reference list). Not needed at this
size: a persistent cache (item 38) and Spark (item 39).

## 27 December 2026: release 1.3.0

At the project owner's request, the hold-out (seed 7) ran on commit f32aa10, a clean tree in a
checkout that no other work touched, and every synthetic target held: R1 town false-fill 0.07% /
0.16% / 0.18%, guess rate 0.46% / 0.52% / 0.51%, recall 94.6% / 91.8% / 89.7%, barangay recall
94.5% / 91.9% / 88.1%. Generator 17 and oracle 8 make these suites differ from v1.2.0's, and B0
and B0′ moved by up to 0.6 points with them. Against v1.2.0, recall rose by 0.6 and 1.4 points on
the realistic and shifted suites, and wrong towns stayed within 0.02 points. Guesses rose by 0.05
to 0.17 points, all below the 2% target. The increase is recorded here for the next review of the
town misspelling and worded-town rules, the two new ways R1 fills a town.

## 28 December 2026: the review of release 1.3.0's rules

The end-of-day review (four reviewers, every finding reproduced before a fix) found that three
of the 27 December rules could fill a wrong town that v1.2.0 left blank. A one-letter town
correction read a misspelled barangay as a town ("PUROK 1, TAMBOGON, CEBU 6011" became
Tabogon; Tambongon is a barangay of San Remigio, whose ZIP is 6011) and a misspelled province
as its capital ("GUBAT, SORSOGOM" sent Sorsogon to review). City wording matched a Manila
district's name ("PUROK 1 SAN MIGUEL CITY" filled the City of Manila). The correction now
skips names one letter from a province or from a barangay of the written province, and needs a
written ZIP to name the corrected town; city wording matches cities only.

On development seed 3 (20,000 per suite, e8dedf0 against the fixed code), town recall and the
wrong towns (11 / 20 / 22) are unchanged, and wrong barangays stay at 0 / 1 / 0. Fills on
addresses the labels allow either way fell by 31 / 44 / 62, and the misspelling correction
now adds 383 right towns (against 520), with none wrong and one guess. Two barangay rules were
also narrowed (a name after a house number waits for the written barangay's correction;
respelling skips only province names and towns of the same province), which restores the
barangays v1.2.0 found in the reviewer's cases. The fixes reach the hold-out at the next
release; v1.3.0's figures stand as measured.

## 28 December 2026: release 1.3.1

At the project owner's request, made after an example address that was their own had been replaced
with an invented one, the hold-out (seed 7) ran on commit 4fa6e9f, a clean tree in a checkout that
no other work touched, and every synthetic target held: R1 town false-fill 0.07% / 0.16% / 0.19%,
guess rate 0.37% / 0.45% / 0.47%, recall 94.6% / 91.8% / 89.7%. The suites equal v1.3.0's, so the
change comes from the review's fixes alone. Guesses fell, recall held, and R1 filled 90 / 127 /
153 fewer towns. Wrong towns went from 28 / 60 / 69 to 30 / 61 / 71. In the realistic suite both
extra wrong towns are ZIP-only fills, which the report already recommends for review. The address
had been published before the change and stays in the repository's history and in the commit
messages of 27 December.
