# Appendix A: The Exact-Matching Baseline

**Supplement to the technical report [main.ipynb](../main.ipynb)**

This appendix reports the two exact-matching methods of the technical report in full, for all
three address fields and all three test suites. The main report concentrates on the town field;
the tables below add the barangay and province fields, the town-clustered bounds, and the
composition of the synthetic test data. All figures come from the single hold-out run of release
1.3.0 (seed 7, 50,000 addresses per suite), read from `benchmarks/holdout_detail.json`.

## A.1 The methods

Exact matching (B0) fills the first town whose name is identical to a component of the address,
and it fills the barangay and province in the same way. It represents the simplest method that an
analyst is likely to implement, and it serves as the reference against which the gains of the
resolver R1 are measured. Corrected exact matching (B0′) adds a single rule: it reads a province
name as the province when another town of that province is also written. Section 7.2 of the
main report shows that this rule removes about three quarters of B0's town errors, which arise
mainly from reading a province name as a town. The results below give the errors that remain in
each field.

## A.2 What the text identifies

The oracle described in Section 4.2 of the main report labels each field *fill* when the text
identifies the value, *either* when the value can be inferred, and *abstain* when the text is
ambiguous. Table A1 gives the proportion of each label by field and suite. The barangay is the
field most often left ambiguous, because many addresses name a barangay that exists in several
towns without naming the town. The adversarial suite raises the proportion of ambiguous towns,
which is its purpose.

**Table A1.** Proportion of fields labeled *fill*, *either* and *abstain*, by field and test suite.

| Suite | Field | Fill | Either | Abstain |
|---|---|---|---|---|
[[table_a1]]

## A.3 Results by field

Exact matching assigns wrong values six to eight times as often in the town field as in the
barangay and province fields in the realistic suite (Figure A1 and Table A2). In the realistic suite, B0 assigned a wrong town in
[[b0_town_real]] of every 1,000 towns it filled, compared with [[b0_brgy_real]] wrong barangays
and [[b0_prov_real]] wrong provinces per 1,000. The town field is the most error-prone because the
province named at the end of an address is often also the name of a town. The correction in B0′
lowers the town rate to [[b0p_town_real]] per 1,000. It also lowers the barangay rate to
[[b0p_brgy_real]] per 1,000, because the barangay is searched for within the corrected town, and it
leaves the province rate unchanged. In the adversarial suite, which draws only places whose names
are shared, the province rate of both methods rises to [[b0_prov_adv]] per 1,000.

<<code:figa1>>

**Figure A1.** Wrong values per 1,000 values filled by exact matching, for each field (panel) and
test suite (row). All panels share one horizontal axis, and the town panel is drawn in red because
the town field accounts for most of the errors.

**Table A2.** Results of B0 and B0′ by field and test suite, with 95% Wilson intervals and, for
wrong values, the upper bound of a cluster bootstrap that resamples whole towns. Wrong values are
per 1,000 values filled; coverage is the proportion of identified values filled correctly, and
coverage of *either* fields is the proportion of inferable values filled correctly.

| Suite | Method | Field | Wrong per 1,000 | Town-clustered upper bound | Guess rate | Coverage | Coverage of *either* fields |
|---|---|---|---|---|---|---|---|
[[table_a2]]

The town-clustered upper bound exceeds the Wilson bound in every row of Table A2, and the gap is
widest for the town field; for B0 in the realistic suite it is [[b0_town_clustered]] against
[[b0_town_wilson]] per 1,000. The
errors of exact matching concentrate in the towns whose province shares their name, so resampling
whole towns varies the error count more than resampling individual addresses does. This
concentration is consistent with the province-as-town confusion described in the main report.

## A.4 Coverage under each kind of damage

Damage to the address reduces the coverage of exact matching by up to [[b0_short_drop]]
percentage points, against at most [[r1_max_drop]] points for R1 (Section 7.4 of the main report). Figure A2 compares the
coverage of B0 on addresses carrying each kind of damage with its coverage of [[b0_base_cov]] on
addresses to which no damage was added. A city short form such as `QC` reduced coverage by
[[b0_short_drop]] percentage points, because the short form matches no official name exactly, and
an old address written in the same cell reduced it by [[b0_old_drop]] points, for reasons this
appendix leaves unexamined. The kinds of damage are defined in Table 5 of the main report, and the figure includes the
kinds that occur in at least 200 addresses whose town the text identifies.

<<code:figa2>>

**Figure A2.** Change in the coverage of exact matching, in percentage points, for addresses
carrying each kind of damage relative to addresses with no damage added, in the realistic suite.
Points to the left of the vertical line indicate lower coverage, and the blue point marks the
largest reduction. An address carrying several kinds of damage is counted in each corresponding
row.

## A.5 Simulated values typed by staff

Each synthetic address also carries a simulated town value of the sort that staff type into a
separate column, so that the package's value checking (`ph-address check`) can be evaluated against a
known mix of errors. Table A3 gives that mix. In the realistic suite, [[staff_correct]] of the
typed values are correct as written and a further [[staff_variant]] are correct but spelled
differently; the remainder are blank, wrong in one of the ways listed, or correct with an outdated
region.

**Table A3.** Composition of the simulated staff-typed town values, by test suite.

| Kind of value | Realistic | Adversarial | Shifted |
|---|---|---|---|
[[table_a3]]

## A.6 Summary

Exact matching assigns a wrong town in [[b0_town_shift]] to [[b0_town_adv]] of every 1,000 towns
it fills, depending on the suite, and its single correction removes about three quarters of
these errors. Its barangay and province errors are several times rarer than its town errors in the
realistic suite, although the province rate rises from [[b0_prov_real]] to [[b0_prov_adv]] per
1,000 when all place names are shared. These figures fix the
reference against which Section 7 of the main report measures R1, and Appendix B reports R1 at
the same level of detail.
