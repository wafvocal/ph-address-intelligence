# Appendix B: The Resolver R1 in Detail

**Supplement to the technical report [main.ipynb](../main.ipynb)**

This appendix reports the resolver R1 at a level of detail that the main report summarizes. It
covers all three address fields, the distribution of R1's results across regions, kinds of
address and kinds of damage, the blind review of the benchmark's labels, and the individual errors
found on the second gold set. Unless stated otherwise, all figures come from the single hold-out
run of release 1.1.0 (seed 7, 50,000 addresses per suite), read from
`benchmarks/holdout_detail.json`.

## B.1 Results by field

R1's error rate differs considerably between fields (Figure B1 and Table B1). In the realistic
suite it assigned a wrong barangay in [[r1_brgy_real]] of every 1,000 barangays filled and a wrong
town in [[r1_town_real]] of every 1,000 towns, but a wrong province in [[r1_prov_real]] of every
1,000 provinces. The barangay rate is the lowest because R1 searches for the barangay only within
the town it has already established. The province rate is the highest, and in the adversarial
suite it reaches [[r1_prov_adv]] per 1,000, with a town-clustered upper bound of
[[r1_prov_adv_clustered]]. The release targets of Section 4.5 of the main report apply to the
town field only, so this rate does not breach a target. It does, however, identify the province
as the field in which R1 most needs improvement.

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

R1's town results vary little across the [[regions_n]] regions (Table B2). Coverage ranges from
[[cov_min]] in [[cov_min_region]] to [[cov_max]] in [[cov_max_region]], and no region has more than
[[wrong_max]] wrong towns, so the comparison can detect only a large regional difference. The
table is given for completeness and is not interpreted further.

**Table B2.** R1's town results in the realistic suite by region, with 95% Wilson intervals.
Coverage is the proportion of identified towns filled correctly; wrong towns are per 1,000 towns
filled.

| Region | Identified towns | Coverage | Towns filled | Wrong | Wrong per 1,000 |
|---|---|---|---|---|---|
[[table_b2]]

## B.3 Results by kind of address

The generator assigns each address one of three profiles, residential, rural or commercial,
chosen from the urban or rural classification of its barangay. The profile determines which site
details precede the barangay, such as units and buildings, streets, blocks and lots, or puroks and
sitios. R1's coverage and error
rate differ little between them (Table B3).

**Table B3.** R1's town results in the realistic suite by address profile, with 95% Wilson
intervals.

| Profile | Identified towns | Coverage | Towns filled | Wrong | Wrong per 1,000 |
|---|---|---|---|---|---|
[[table_b3]]

## B.4 Results by kind of damage

Table B4 extends Figures 6 and 7 of the main report to every kind of damage, including those too
rare to plot. Because an address can carry several kinds of damage, the table also reports
coverage on addresses that carry only the listed kind. Kinds that remove or misspell the town
have no identified towns, since the oracle labels such towns *either* or *abstain*, and they
appear in the table through their wrong towns only.

**Table B4.** R1's town results in the realistic suite by kind of damage. "Identified towns"
counts addresses whose town the text identifies; "alone" restricts to addresses that carry no
other kind of damage.

| Kind of damage | Identified towns | Coverage | Identified towns, alone | Coverage, alone | Wrong towns |
|---|---|---|---|---|---|
[[table_b4]]

## B.5 Blind review of the benchmark's labels

The synthetic labels and R1 were written by the same author, so a blind review tested whether the
labels match what an independent reader concludes from the text. A reviewer labeled 300
generated addresses, stratified by the benchmark's label (generator version 11), from the text
alone and without seeing the benchmark's answers. A second, independent rater labeled the same
addresses. Table B5 reports the agreement on the decision that matters for the town field,
whether to fill it or leave it blank.

**Table B5.** Agreement on whether to fill the town or leave it blank, for 300 addresses.

| Pair | Agreement | Cohen's κ |
|---|---|---|
| Reviewer and benchmark | 88.0% | 0.69 |
| Second rater and benchmark | 85.7% | 0.66 |
| Reviewer and second rater | 85.0% | 0.62 |

The benchmark agrees with each reader about as often as the two readers agree with each other.
The labels were later revised (oracle version 7), so this review measures an earlier version of
the labeling rules; the disagreements it found were among the inputs to that revision.

## B.6 Errors on the second gold set

R1 assigned [[g2_wrong]] wrong towns among the [[g2_filled]] towns it filled on gold set 2, and each
has an identifiable cause. In one address the business wrote a ZIP code that belongs to another
town. In a second, a barangay name was spelled exactly like the name of a barangay in another
town. In a third, a barangay named Poblacion, a name shared by the central barangay of many towns,
was taken as support for a town that is also named like a barangay. A fourth address named two
towns, and R1 chose the wrong one. In the fifth, the barangay had been transferred to a new town
in 2024, while the address still named its former town.

Two of these causes, the Poblacion support and the address naming two towns, led to rules adopted
after release 1.1.0. Because gold set 2 revealed these errors, it cannot also confirm that the
rules correct them, which is one reason Section 11 of the main report recommends a third sealed
set. Among the towns that cautious R1 withheld for review on this set, 5 of 26 would have been
wrong had they been filled.
