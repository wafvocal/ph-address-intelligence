# Appendix B: The Resolver R1 in Detail

**Supplement to the technical report [main.ipynb](../main.ipynb)**

This appendix reports the resolver R1 at a level of detail that the main report summarizes. It
covers all three address fields, the distribution of R1's results across regions, kinds of
address and kinds of damage, the blind review of the benchmark's labels, and the individual errors
found on the second gold set. Unless stated otherwise, all figures come from the single hold-out
run of release 1.3.1 (seed 7, 50,000 addresses per suite), read from
`benchmarks/holdout_detail.json`.

## B.1 Results by field

Across the three fields of the realistic suite, R1 assigned a wrong barangay in
[[r1_brgy_real]] of every 1,000 barangays filled, a wrong town in [[r1_town_real]] of every 1,000
towns and a wrong province in [[r1_prov_real]] of every 1,000 provinces (Figure B1 and Table B1).
The barangay rate is the lowest because R1 searches for the barangay only within the town it has
already established. The province rate is the highest, and in the adversarial
suite it reaches [[r1_prov_adv]] per 1,000, with a town-clustered upper bound of
[[r1_prov_adv_clustered]]. The release targets of Section 4.5 of the main report apply only to
the town field. Measured against the town target of 20 per 1,000, this clustered bound would
fail, which makes the province the field in which R1 most needs improvement.

<<code:figb1>>

**Figure B1.** Wrong values per 1,000 values filled in the realistic suite, by field (panel) and
method (row). All panels share one horizontal axis, and R1 is drawn in blue.

**Table B1.** R1's results by field and test suite, with 95% Wilson intervals and, for wrong
values, the upper bound of a cluster bootstrap that resamples whole towns. Wrong values are per
1,000 values filled; coverage is the proportion of identified values filled correctly, and
coverage of *either* fields is the proportion of inferable values filled correctly.

| Suite | Field | Wrong per 1,000 | Town-clustered upper bound | Guess rate | Coverage | Coverage of *either* fields |
|---|---|---|---|---|---|---|
[[table_b1]]

## B.2 Results by region

R1's town results vary little across the [[regions_n]] regions, with coverage ranging from
[[cov_min]] in [[cov_min_region]] to [[cov_max]] in [[cov_max_region]] (Table B2). Because each region has at most [[wrong_max]] wrong towns, the comparison can detect a large regional difference
and little else, and the table is descriptive.

**Table B2.** R1's town results in the realistic suite by region, with 95% Wilson intervals.
Coverage is the proportion of identified towns filled correctly; wrong towns are per 1,000 towns
filled.

| Region | Identified towns | Coverage | Towns filled | Wrong | Wrong per 1,000 |
|---|---|---|---|---|---|
[[table_b2]]

## B.3 Results by kind of address

The generator assigns each address one of three profiles (residential, rural or commercial),
chosen from the urban or rural classification of its barangay. The profile determines which site
details precede the barangay, such as units and buildings, streets, blocks and lots, or puroks and
sitios. R1's coverage ranges from [[prof_cov_lo]] to [[prof_cov_hi]] across the profiles, and its
error rate from [[prof_wrong_lo]] to [[prof_wrong_hi]] per 1,000, with overlapping intervals
(Table B3).

**Table B3.** R1's town results in the realistic suite by address profile, with 95% Wilson
intervals.

| Profile | Identified towns | Coverage | Towns filled | Wrong | Wrong per 1,000 |
|---|---|---|---|---|---|
[[table_b3]]

## B.4 Results by kind of damage

Table B4 extends Figures 6 and 7 of the main report to every kind of damage, including those too
rare to plot. Because an address can carry several kinds of damage, the table also reports
coverage on addresses that carry only the listed kind. Some kinds leave the town unidentified: removing or misspelling the town, adding Metro Manila to a town outside it, and replacing
the address with placeholder text all lead the oracle to label the town *either* or *abstain*.
These kinds appear in the table through their wrong towns only. Among the kinds that leave the
town identifiable, a ZIP code belonging to another town produced the most wrong towns
([[zip_damage_wrong]] in [[zip_damage_cases]] identified towns).

**Table B4.** R1's town results in the realistic suite by kind of damage. "Identified towns"
counts addresses whose town the text identifies; "alone" restricts to addresses that carry the listed kind alone. Coverage cells are empty for kinds that leave the town
unidentified.

| Kind of damage | Identified towns | Coverage | Identified towns, alone | Coverage, alone | Wrong towns |
|---|---|---|---|---|---|
[[table_b4]]

## B.5 Blind review of the benchmark's labels

The synthetic labels and R1 were written by the same author, so a blind review tested whether the
labels match what an independent reader concludes from the text. A reviewer labeled 300
generated addresses from the text alone, blind to the oracle's labels (Section 4.2 of the
main report). The addresses came from an earlier version of the generator (version 11) and were
stratified by the oracle's label. A second, independent rater labeled the same addresses. Table B5
reports the agreement on the decision that the benchmark scores for the town field, whether to
fill it or leave it blank.

**Table B5.** Agreement on whether to fill the town or leave it blank, for 300 addresses.

| Pair | Agreement | Cohen's κ |
|---|---|---|
| Reviewer and oracle | 88.0% | 0.69 |
| Second rater and oracle | 85.7% | 0.66 |
| Reviewer and second rater | 85.0% | 0.62 |

In Table B5 the oracle agrees with each reader about as often as the two readers agree with each
other. The oracle's rules were later revised (its current version is 8), so this review measures
an earlier version of the labeling rules; the disagreements it found were among the inputs to
that revision.

## B.6 Errors on the second gold set

R1 assigned [[g2_wrong]] wrong towns among the [[g2_filled]] towns it filled on gold set 2, and
each has an identifiable cause. In one address the business wrote a ZIP code that belongs to
another town. In a second, a barangay name was spelled exactly like the name of a barangay in
another town. In a third, R1 took a barangay named Poblacion, the usual name of a town's central
barangay, as support for a town whose name is also a barangay name. A fourth address named two
towns, and R1 chose the wrong one. In the fifth, the barangay had been transferred to a new town
in 2024, while the address still named its former town.

Two of these causes, the Poblacion support and the address naming two towns, led to rules adopted
after release 1.1.0. Because gold set 2 revealed these errors, confirming that the rules correct them needs fresh addresses, which is one reason Section 11 of the main report recommends a third sealed
set. R1's default cautious mode, which places an unsupported town name in the review column
(Section 4.3 of the main report), withheld 26 towns on this set, and 5 of them would have been
wrong if filled.
