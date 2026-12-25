# Resolving Free-Text Philippine Addresses to PSGC Codes While Abstaining on Ambiguous Text

**A technical report on a cautious address resolver and its evaluation**

Author: wafvocal (GitHub) · Version 1.1 of the `ph_address` package · 25 December 2026 ·
[Repository](https://github.com/wafvocal/ph-address-intelligence)

**Keywords:** address resolution, record linkage, abstention, selective classification,
Philippine Standard Geographic Code, synthetic benchmark, data quality

## Abstract

Reporting by area, assigning sales territories and matching records all require the barangay
and town of each address as codes from the Philippine Standard Geographic Code (PSGC), yet
Philippine organizations commonly store addresses as free text. Converting that text to codes
is error-prone because place names recur across the country: [[shared_towns]] of the [[towns]]
towns share their name with another town, and [[shared_brgy]] barangay names occur in more than
one town. This study asks whether a resolver can assign these codes automatically, with an error
rate that is measured and kept below a stated target of 2%, while leaving a field blank whenever
the text does not identify a single place. The proposed resolver, R1, applies explicit rules and
fills a field only when exactly one place is consistent with the text, storing the evidence for
each fill. R1 was evaluated on 150,000 synthetic addresses labeled by what a careful reader could
conclude from the text alone, on three public sources of real addresses, and on 600 business
addresses checked by hand. On the synthetic hold-out set, R1 assigned a wrong town in
[[r1_pt_real]] to [[r1_pt_shift]] of every 1,000 towns it filled, compared with [[b0_pt_shift]]
to [[b0_pt_adv]] for exact name matching, and it filled [[r1_cov_shift]] to [[r1_cov_real]] of
the towns that the text identifies. On the first hand-checked set, R1 assigned [[g1_wrong]]
wrong towns among [[g1_filled]] filled, a lower proportion than any of the four alternative
methods applied to the same addresses. On the second set it assigned [[g2_wrong]] wrong towns
among [[g2_filled]] filled. Taken together, however, the two samples are too small to establish
that R1's error rate on real addresses remains below the 2% target (95% upper bound,
[[g2_high]]). Because real business addresses usually omit the town, R1 filled only about
[[g2_recall]] of their towns. These
results support accepting R1's towns when the town is written or confirmed by a barangay,
reviewing fills that rest on a ZIP code alone, and labeling a further hand-checked sample before
relying on the 2% target for real data.

## 1 Introduction

### 1.1 Background

The Philippine Statistics Authority (PSA) maintains the PSGC, the official classification of the
country's [[regions]] regions, [[provinces]] provinces and the Special Geographic Area of the
Bangsamoro region, [[towns]] cities and municipalities, and [[barangays]] barangays,
each identified by a ten-digit code (Philippine Statistics Authority, 2026). The barangay is the
smallest unit of local government and corresponds to a village or an urban district. In this
report, the term *town* denotes either a city or a municipality.

Organizations that collect addresses through forms, such as banks, internet service providers
and public programs, often hold address tables in which each address was typed as a single line
of free text, for example `PRK 2, BRGY TAGUMPAY, MUNICIPALITY OF GABALDON, 3131, NUEVA ECIJA`.
Before such tables can be used to report by area, assign sales territories, verify a typed town
field or remove duplicate records, each line must be converted to PSGC codes.

The main difficulty in this conversion is that a single name can refer to several places.
Bulacan is both a province and a town within that province, so an address ending in
`BALAGTAS, BULACAN` admits a reading in which the province name is taken for the town. Nine
towns are named San Isidro, and the name Quezon refers to a city, a province and several towns.
Misspellings are the more visible source of error, but Section 7.2 shows that shared names cause most of the
errors made by simple name matching, and Section 6.1 quantifies how often such names occur in
the PSGC.

### 1.2 Problem statement

**Can a resolver assign the barangay and town of a free-text Philippine address automatically,
with a measured error rate below a stated target, while leaving a field blank when the text does
not identify a single place?**

### 1.3 Motivation

The case for a resolver that abstains rests on the unequal consequences of its two possible
failures. A blank field costs one manual lookup, whereas an incorrect code is rarely detected at
entry and can send a field visit to the wrong barangay, assign a customer to the wrong territory or
merge the records of two people.

This study assumes that a wrong town costs as much as 49 blank fields (Section 4.5). Under that
assumption, a filling rule lowers the expected cost only if it is correct more than 98% of the
time. Guesses on ambiguous text are correct far less often than that, so guessing costs more
than abstaining. The tools
reviewed in Section 2 return an answer for nearly every input and do not report how often that
answer is wrong. A resolver that abstains by design and reports a measured error rate would allow
an organization to code automatically the addresses whose text is unambiguous and to send only
the remainder to reviewers.

### 1.4 Contributions

This report makes four contributions:

1. a rule-based resolver, R1, that fills a PSGC field only when exactly one place is consistent
   with the text and stores each fill with the evidence that produced it (Section 4.3);
2. a synthetic benchmark whose labels record what a careful reader could conclude from the text,
   so that a resolver receives credit for abstaining on ambiguous text (Section 4.2);
3. an evaluation on synthetic and real addresses in which every error rate is reported with an
   interval and R1 is compared with five alternative methods (Sections 7 and 8); and
4. guidance on which kinds of fill can be accepted without review and on when R1's settings
   should be changed (Section 9).

### 1.5 Organization of the report

Section 2 reviews related work. Sections 3 to 5 describe the data, the method and the computing
environment, and Section 6 explores the data and documents each filtering step. Section 7
presents the results and Section 8 examines their reliability. Section 9 discusses the answer to
the problem statement and its limits, Section 10 concludes, and Section 11 recommends further
work. Section 12 explains how every number in the report can be reproduced.

## 2 Related work

### 2.1 Address parsing

Address parsing divides an address into labeled components such as street, town and postal
code, and it is the step that existing tools most often automate. libpostal, trained on
OpenStreetMap and other open data, parses addresses from many countries (Barrentine, 2016).
Deepparse combines subword embeddings with a sequence-to-sequence network and parses addresses
accurately in most of the 41 countries in its evaluation, including countries absent from its
training data (Yassine et al., 2021). Neither tool links its output to PSGC codes, and a parser
can identify `BULACAN` as the final component of an address without determining whether it
denotes the province or the town, so parsing alone does not solve the present problem.

### 2.2 Record linkage and matching

Linking a typed place name to an entry in an official list is an instance of record linkage.
Fellegi and Sunter (1969) formalized linkage as a decision with three outcomes: a link, a
non-link, and a possible link referred to clerical review. Christen (2012) surveys the string
comparisons, blocking schemes and classifiers developed since. R1 adopts the three-outcome
formulation directly, in that it fills a field, leaves it blank, or places a candidate town in a
review column, a separate output column for a person to confirm. Two widely available matching approaches serve as comparison methods in this
study: fuzzy string matching with RapidFuzz (Bachmann, 2024) and the address parser of the
`psgc` Python package (psgc contributors, 2026), both described in Section 4.4.

### 2.3 Abstention and the cost of errors

Classification research has formalized the trade-off between answering more inputs and
answering them correctly. Chow (1970) derived the optimal rule for rejecting an input when errors
and rejections carry known costs. Geifman and El-Yaniv (2017) describe the same trade-off for
modern classifiers as a risk-coverage curve, which plots the error rate against the proportion
of inputs answered. Elkan (2001) shows more generally that unequal misclassification costs should
determine the decision threshold. Section 4.5 applies this reasoning to address resolution by
deriving the minimum precision of a filling rule from the relative costs of a wrong town and a
blank.

### 2.4 Uncertainty in small error rates

Error rates near zero require interval estimates that remain accurate near the boundary of the
parameter space. The Wilson (1927) score interval has this property, and Brown et al. (2001)
recommend it, together with the Jeffreys interval, over the conventional normal approximation.
Addresses from the same town share a name, so their errors may be correlated. This study
therefore also uses the cluster bootstrap, which resamples whole towns instead of individual
addresses (Field & Welsh, 2007).

### 2.5 Research gap

No public benchmark of Philippine addresses with PSGC answers is known to the author, and none
of the tools reviewed above
abstains by design or reports how often its answers are wrong. Sections 4.2 to 4.6 describe how
this study addresses each of these gaps.

## 3 Data sources

The study draws on one reference classification, three sources of real addresses, a synthetic
benchmark and two hand-labeled samples. Table 1 summarizes each source, its size and its role.
The paragraphs that follow describe how each source was obtained and licensed.

**Table 1.** Data sources, the size used from each, and their role in the study.

| Dataset | Contents | Collection by the publisher | Size used | Role in the study |
|---|---|---|---|---|
| PSGC, edition of 13 April 2026 | Official codes and names of regions, provinces, towns and barangays | Compiled by the PSA from the laws and ordinances that create or alter local government units | [[towns]] towns, [[barangays]] barangays | Answer key and the resolver's reference list |
| PhilHealth accredited-facility lists | Street text typed by facility or PhilHealth staff, with the town and province in separate columns | Published by PhilHealth as PDF tables of accredited hospitals, ambulatory surgical clinics and YAKAP clinics, dated 30 September and 30 November 2026 | [[ph_kept]] addresses | Calibration of the synthetic generator and a check of the resolver on real text |
| OpenStreetMap addresses | Address tags of mapped features that carry a street and a city | Entered field by field by volunteer mappers; retrieved with a single pinned query to the Overpass API (Olbricht, 2026) on data of 18 December 2026 | [[osm_rows]] distinct addresses | Measurement of real site detail such as house numbers, blocks and subdivisions |
| Overture Maps places | One-line street addresses of businesses | Supplied mostly by businesses through their Meta pages and merged by the Overture Maps Foundation, release 2026-12-16.0 | [[ov_kept]] distinct lines | Evidence of how businesses type addresses, and the source of the gold sets |
| Synthetic benchmark | Addresses composed from real PSGC barangays, with labels | Generated by this study (generator version 16) | 50,000 per test suite, three suites | Measurement of errors at scale with known answers |
| Gold sets 1 and 2 | Overture addresses with the town verified by hand | Sampled in strata and labeled by the author | 200 and 400 addresses | Measurement of errors on real text |

The PSGC is read through version 2026.4.13.0 of the `psgc` package, which also supplies the
Philippine Postal Corporation's list of ZIP codes. The PhilHealth lists and the OpenStreetMap and
Overture extracts are downloaded by the project's own commands, verified against recorded
checksums and kept outside the repository. Only code and aggregate figures are published.
OpenStreetMap data are © OpenStreetMap contributors and licensed under the Open Database License
(OpenStreetMap contributors, 2026). Overture records carry the licenses of their providers
(Overture Maps Foundation, 2026). PhilHealth permits the use of its published information for
educational and informative purposes (Philippine Health Insurance Corporation, 2026).

A synthetic benchmark was constructed because real addresses with verified answers are scarce
and customer addresses cannot be published. Its generator draws a real barangay with probability
proportional to population and composes the address in one of three layouts. It then introduces
the errors and omissions observed in real data, referred to in this report as *damage*,
including typing errors, abbreviations such as `STA.`
and `QC`, omitted components, encoding damage, and contact details written in the same cell.
Three test suites vary these conditions. The *realistic* suite uses the rates measured on real
data, the *adversarial* suite draws only places whose names are shared, and the *shifted* suite
doubles every rate of damage and adds a layout in which the province precedes the town.

## 4 Methodology

### 4.1 Overview

Figure 1 traces the processing of a single address from the input file to its PSGC codes. The
resolver reads the file without altering any cell, separates telephone numbers, links and notes
from the address, and repairs encoding and formatting. It then reads the components of the
address from the end, from the country, ZIP code and province to the town and barangay, and
decides whether exactly one place is consistent with the text. This decision is the only step
that fills a field. It has three possible outcomes: a PSGC code, a blank accompanied by its
reason, or a candidate town placed in a review column for a person to confirm. Section 4.2
defines the labels against which these outcomes are judged, Sections 4.3 and 4.4 describe R1 and
the comparison methods, and Sections 4.5 to 4.7 define the measures and the evaluation protocol.

<<code:fig01>>

**Figure 1.** The six processing steps from a raw address file to PSGC codes, read from left to
right. The outlined step is the only one that fills a field, and the three lines beneath it list
its possible outcomes. Every value that R1 writes passes through this decision, which stores
each fill with the evidence that produced it.

### 4.2 Labels that record what the text identifies

A conventional benchmark labels each address with the true place from which it was generated.
Under such labels, a resolver that picks one of the nine towns named San Isidro for the address
`PUROK 2, SAN ISIDRO` is sometimes right and never penalized for having guessed. The benchmark
used here instead labels each field according to what a careful reader could conclude from the
text alone. A separate program, referred to as the *oracle*, assigns these labels. It reads only
what the generator wrote and never consults the true place. It marks a field **fill** when the
text identifies the value, **either** when the value can be inferred, for example from a
misspelling with a single close match, and **abstain** when the text is ambiguous. Throughout
this report, the towns that "the text identifies" are those labeled *fill*.

Filling a field labeled *abstain* counts as a *guess*, even when the guessed value happens to be
correct. Fills and blanks on fields labeled *either*
are both accepted, and coverage of these fields is reported separately in Appendix B
(`reports/02_resolver_r1.ipynb`). In a blind
review of 300 labels, a human reviewer agreed with the oracle on 88.0% of the
decisions to fill or leave blank (Cohen's κ = 0.69; κ measures agreement beyond chance, from 0
for chance to 1 for perfect agreement). This agreement is comparable to that between the
reviewer and a second, independent rater (85.0%, κ = 0.62; Cohen, 1960).

### 4.3 The resolver R1

R1 consists of explicit rules applied after the preparation steps of Figure 1. It collects every
town whose name matches a component of the address and keeps a candidate only if no other
component of the address contradicts it. Each fill is stored with one of five kinds of evidence,
named consistently in the tables of this report:

- **town written**, in which the town is written and any written province agrees with it;
- **shared name, resolved by the ZIP code**, in which a town name shared by several towns is
  resolved by the ZIP code;
- **shared name, resolved by the barangay**, in which a shared town name is resolved by a
  barangay that exists in only one of the candidate towns;
- **barangay only**, in which no town is written but the barangay exists in only one town of the
  written province; and
- **ZIP code only**, in which only a ZIP code points to the town.

R1 fills the barangay only after these rules have established the town, and only with a barangay
of that town.

By default R1 operates in a *cautious* mode, in which a town name written without a supporting
province, ZIP code or barangay is placed in the review column instead of being filled. This
default was adopted on 22 December 2026, before either gold set existed, on the basis of the
calibration half of the PhilHealth data (Section 4.7). That half includes street lines whose only
place name matches a town but in fact denotes a barangay of the same name. On these lines,
cautious mode reduced wrong fills from 6.3% to 2.1% (95% interval, 1.0% to 4.5%) without losing a
correct fill. On lines that end
with their town, it reduced coverage from 86.7% to 73.7%, and all 468 towns it withheld were
correct. The second gold set, collected later, is consistent with the choice: the towns withheld
by cautious R1 would have been wrong in 5 of 26 cases (19%).

Two optional settings modify the default. A *permissive* setting turns cautious mode off, and a *strict
ZIP* setting declines to fill a town from a ZIP code alone. Section 7.7 evaluates the second.

### 4.4 Comparison methods

Five alternative methods were evaluated to establish what R1 contributes beyond simpler and
learned approaches.

- **Exact match (B0)** fills the first town whose name is identical to a component of the
  address. It is the simplest method an analyst is likely to implement.
- **Corrected exact match (B0′)** is B0 with one added rule: it does not read a province name as
  a town when another town of that province is also written.
- **Fuzzy match (B1)** compares the components of the address with every town name using
  RapidFuzz's similarity ratio (Bachmann, 2024). It accepts the best match that scores at least 90
  out of 100, restricted to the written province when one is present.
- **psgc parser (B2)** applies the address parser of the `psgc` package and maps its output to
  PSGC codes by name. It requires about half a second per address, so it was applied to the
  first 2,000 addresses of each synthetic suite.
- **Learned model (M1)** proposes candidate towns by string similarity and scores each candidate
  with a gradient-boosted classifier (Friedman, 2001) implemented in scikit-learn (Pedregosa et
  al., 2011). The classifier was trained on 20,000 synthetic addresses from seed 4, an
independently generated development set (Section 4.7). Its 14
  features describe how closely and where the candidate's name matches, how many towns share that
  name, and whether the province, Metro Manila, the ZIP code or a barangay agrees with the
  candidate. M1 fills the highest-scoring candidate only when the predicted probability reaches
  0.965, the threshold at which wrong fills stayed below 2% on calibration addresses from seed 5.

### 4.5 Metrics and the cost model

Each field receives one of five outcomes: a correct fill, a wrong fill, a guess (any fill of a
field labeled *abstain*), a correct blank or a missed fill. Three measures summarize these
outcomes. The **false-fill rate** is the proportion of filled towns that are wrong. It is
reported as wrong towns per 1,000 towns filled, because readers interpret frequencies of this
kind more reliably than small percentages (Gigerenzer & Hoffrage, 1995). Estimates that are
compared directly with the 2% target are also given as percentages. The **guess rate** is
the proportion of ambiguous addresses that nonetheless receive a town. **Coverage**, which
corresponds to recall, is the proportion of towns identified by the text that the resolver fills
correctly.

The release target for the false-fill rate follows from the costs of the two kinds of failure.
Filling a field is justified only if its expected cost is lower than the cost of leaving it
blank. Let a wrong fill cost $c_w$ and a blank cost $c_b$, and let a filling rule be correct with
probability $p$, its precision. The rule lowers the expected cost only when

$$p \, c_b > (1 - p) \, c_w \quad\Longleftrightarrow\quad p > \frac{c_w}{c_w + c_b}. \tag{1}$$

With $c_w = 49$ and $c_b = 1$, Equation (1) requires a precision above 98%. The upper bound of the
95% interval for the false-fill rate must therefore stay below 2%. Because a guess is a fill that
the text does not support, the same 2% limit is adopted for the guess rate, although Equation (1)
does not derive it directly. The third target, coverage
of at least 70% of identified towns at the lower bound of its interval, does not follow from the
cost model. It records the author's judgment, made on 22 December 2026, of the minimum coverage
at which the resolver is worth operating. The cost ratio of 49 to 1 is likewise an assumption,
and Section 9.4 considers its consequences.

### 4.6 Interval estimation

Every rate is reported with a 95% Wilson score interval (Wilson, 1927; Brown et al., 2001), a
range that, over repeated samples, would contain the true rate 95% of the time. Errors on
addresses from the same town may be correlated, so the analysis was repeated on resamples of
whole towns, following the cluster bootstrap of Field and Welsh (2007). The upper bound obtained
in this way is reported as the town-clustered bound.

The gold sets were drawn in strata, that is, groups of addresses sampled separately and then
weighted by their share of the source (Section 6.6). Their error rate is the weighted sum of the
stratum error rates. The rate of stratum $h$ is drawn from its Jeffreys posterior
$\mathrm{Beta}(k_h + \tfrac12,\, n_h - k_h + \tfrac12)$, where $k_h$ is the number of wrong fills
among $n_h$ fills. The median and the 2.5th and 97.5th percentiles of 200,000 such draws give the
stratified estimate and its 95% interval.

### 4.7 Release protocol

The protocol keeps the data used for development apart from the data used for the reported
results. Development relied on synthetic seeds 1 to 6 and 8, each recorded with its purpose in
`docs/NUMBERS.md`. Seed 7 is the hold-out set. It is generated and scored once per release,
after the code is frozen, so no rule was tuned on its results within a release. The release run
scores exact matching, its corrected form and R1, and all results in Sections 7.1 to 7.5 come from
the single hold-out run of release 1.1.0. The real sources were divided by province into a
calibration half and a scoring half before any measurement was taken. For PhilHealth, both halves
were later used to diagnose errors (Section 8), so only the Overture scoring half, from which the
gold sets were drawn, remained untouched.

## 5 Computing environment

All computations were performed on a single laptop running Windows 11 with Python 3.12 and the
dependency versions locked in `uv.lock`, among them pandas, pyarrow, RapidFuzz, scikit-learn and
Plotly. R1 resolves an address in about 3 milliseconds, so 50,000 addresses are processed in
about three minutes on one processor core. The largest real source ([[ov_kept]] lines) fits in
memory as a pandas table, and no step requires a cluster or a database. No step requires a
network connection, so addresses never leave the machine that processes them. A
continuous-integration workflow on GitHub Actions runs the automated test suite, a reduced
benchmark and both user notebooks after every change.

## 6 Data preparation and exploratory analysis

### 6.1 Prevalence of shared place names

The structure of the PSGC explains why simple name matching errs. Of the [[towns]] towns,
[[shared_towns]] share their name with at least one other town. Of these, [[own_prov]] bear the
name of their own province, as Tarlac City does in Tarlac, and [[other_prov]] bear the name of a
different province. Among barangays, [[shared_brgy]] distinct names occur in more than one town.
A resolver that accepts the first matching name is consequently liable to err whenever an address
names a place whose name is shared, unless another component of the address excludes the other
readings.

### 6.2 Fields recorded by the real sources

All three real sources record the town, but they differ in whether they record the province or
ZIP code needed to distinguish towns that share a name (Figure 2). PhilHealth records the
province for [[ph_prov_share]] of its entries and has no ZIP column. OpenStreetMap entries carry a
province tag in only [[osm_prov_share]] of cases, and Overture has no province field. The address
text itself is short, with a median of [[words_ph]] words in PhilHealth, [[words_osm]] in
OpenStreetMap and [[words_ov]] in Overture, so any resolver has little context to work with.

<<code:fig02>>

**Figure 2.** Proportion of entries in each real source for which the town, province and ZIP
code fields are filled in. Each cell corresponds to one source and one field, darker shading
indicates a higher proportion, and "not recorded" marks a field that the source does not
provide. Every source records the town, while the province and ZIP code that would resolve a
shared town name are frequently absent.

### 6.3 Filtering

The real sources were filtered only to remove duplicates and entries containing personal data.
Table 2 reports each filtering step with the number and proportion of rows removed.

**Table 2.** Filtering steps applied to the real sources, with rows removed as counts and as
proportions of the rows read.

| Source | Rows read | Filtering step and reason | Rows removed | Proportion removed | Rows retained |
|---|---|---|---|---|---|
| PhilHealth | [[ph_read]] | The same facility appears on more than one list (duplicate text) | [[ph_dup]] | [[ph_dup_share]] | |
| | | A personal title appears in the street text (privacy) | [[ph_title]] | [[ph_title_share]] | [[ph_kept]] |
| OpenStreetMap | [[osm_rows]] | None; the query returns one row per distinct address | 0 | 0.0% | [[osm_rows]] |
| Overture | [[ov_read]] | A link, telephone number, email address, personal title or personal name appears in the line (privacy) | [[ov_drop]] | [[ov_drop_share]] | [[ov_kept]] |

The privacy filters remove whole lines instead of editing them, so no partially anonymized text
remains in the data. They removed [[ov_drop_share]] of the Overture lines, too few to affect the
results materially.

### 6.4 Missing values

Each type of missing field was examined before a treatment was chosen, because the cause of
missingness determines whether it can bias the results. No value was imputed.

- The **OpenStreetMap province tag** is missing from [[osm_prov_missing]] of entries. Mappers tag
  the city far more often than the province, because the map geometry already places each
  feature within a province. The tag is optional and its absence carries no information about the
  address, so the field was left empty.
- The **ZIP code** is missing from [[osm_zip_missing]] of OpenStreetMap entries and
  [[ov_zip_missing]] of Overture entries. Addresses without a ZIP code are also common in
  practice, so these entries were retained and the evaluation reflects the conditions that a
  resolver will face.
- The **PSGC town of the entry** could not be matched for [[osm_unmatched]] of OpenStreetMap
  entries and [[ov_unmatched]] of Overture entries. Inspection identified three causes: a name
  shared by several towns with no province to distinguish them ("San Juan"), villages and
  freeports that are not PSGC towns, and spelling variants. These entries were retained but
  excluded from every measure that requires a known town, so that no answer was imputed for them.
- The **PhilHealth province** is missing from [[ph_prov_missing]] of entries. In each case the
  list heading names a city or a PhilHealth grouping instead of a province. These entries were
retained with the province left empty.

### 6.5 The synthetic test sets

Each of the three synthetic test suites contains 50,000 addresses. In the realistic suite, the
oracle labeled the town *fill* for [[fill_real]] addresses ([[fill_real_share]]) and *abstain* for
[[abstain_real]] ([[abstain_real_share]]). The remaining addresses either allow the town to be
inferred or contain no town information. The adversarial suite draws only places whose names are shared, yet only [[abstain_adv_share]]
of its towns are labeled *abstain*, because another component of the address, usually the
province or the ZIP code, resolves most of the ambiguity.

### 6.6 The gold sets

Both gold sets were drawn from the scoring half of the Overture data. Before any address was
checked by hand, R1's output for every item was recorded and locked, so that R1 could not be
adjusted after its errors became known; this report calls such a set *sealed*. Sampling was
stratified by the evidence R1 had recorded, rare strata were sampled above their share of the
source, and each stratum carries a weight equal to its share of the source. Because R1 reads only
the typed street line, not Overture's separate locality field, one person labeled every address
from that line alone and then checked each label against the business's own locality and postcode fields and
against the PSGC. A language-model rater labeled the same addresses without access to the human
labels, and its labels were used only to measure agreement. Table 3 lists the strata.

**Table 3.** Strata of the two gold sets: addresses drawn, R1's fills and wrong fills, and the
weight of each stratum, expressed as its percentage of the Overture scoring half.

| Stratum (R1's evidence) | Set 1: addresses | Set 1: filled | Set 1: wrong | Set 1: weight (%) | Set 2: addresses | Set 2: filled | Set 2: wrong | Set 2: weight (%) |
|---|---|---|---|---|---|---|---|---|
[[strata_rows]]

The stratification explains why the weighted and unweighted error rates of R1 on real data
differ. All [[g1_wrong]] wrong towns in gold set 1 fall in the ZIP-only stratum ([[zip1]]),
which represents only [[zipw1]] of the source. Four of them resulted from a defect that read a
leading house number as a ZIP code; it was corrected before release 1.0.0 was published. The
unweighted rate counts every checked address equally, while the weighted rate gives each stratum
its share of the source, and the weighted rate is therefore lower. Because most of the weight lies
in the stratum in which R1 fills nothing, R1's weighted coverage of real towns is also low.

## 7 Results

### 7.1 Wrong towns on the synthetic hold-out set

R1 assigned fewer wrong towns than either form of exact matching in all three test suites
(Figure 3). In the realistic suite, exact matching assigned [[b0_pt_real]] wrong towns per 1,000
towns filled, and its corrected form reduced this to [[b0p_pt_real]]. R1 assigned [[r1_pt_real]]
per 1,000 ([[r1_wrong]] wrong towns among [[r1_filled]]; 95% interval, [[r1_low]] to
[[r1_high]]). In the adversarial and shifted suites, which are more difficult by construction,
R1's rate rose to [[r1_pt_adv]] and [[r1_pt_shift]] per 1,000, against a target of 20. The
other three comparison methods were not part of the frozen release run (Section 4.7), so they
were compared with R1 on a separate development set, reported in Section 8 (Table 7).

<<code:fig03>>

**Figure 3.** Wrong towns per 1,000 towns filled by three methods on three synthetic test suites
of 50,000 addresses each. All panels share one horizontal axis, and the shaded band marks the
release target of fewer than 20 wrong towns per 1,000. Depending on the suite, exact matching's rate
is [[ratio_lo]] to [[ratio_hi]] times R1's.

**Table 4.** Town-level results on the synthetic hold-out set, with 95% Wilson intervals. Wrong
towns are expressed per 1,000 towns filled, the guess rate is the proportion of ambiguous
addresses given a town, and coverage is the proportion of identified towns filled correctly. The
release targets require fewer than 20 wrong towns per 1,000 and a guess rate below 2% at the
upper bound, and coverage above 70% at the lower bound.

| Suite | Method | Wrong towns per 1,000 | Guess rate | Coverage |
|---|---|---|---|---|
[[table4]]

R1 met all three targets in every suite (Table 4). Its town-clustered upper bound for the
false-fill rate in the realistic suite, [[clustered_high]] per 1,000, equals the Wilson bound,
because no town accounts for more than a few of its errors.

### 7.2 Sources of error in exact matching

A single kind of name confusion accounts for most of the errors of exact matching. Of the
[[b0_wrong]] wrong towns that exact matching assigned in the realistic suite, [[province_town]]
([[province_town_share]]) occurred when the address ended with a province whose name is also the
name of a town, as in `BALAGTAS, BULACAN`, and the method read the province as the town
(Figure 4). Towns named after another province contributed a further [[other_prov_share]]. This
concentration explains why the corrected exact match, with its single added rule, removes about
three quarters of the errors in Figure 3. The rule applies only when another town of the same
province is also written, so [[b0p_province_town]] province-as-town errors remain where no other
town is written. These errors and the remaining confusions are the cases that R1's evidence
checks are designed to catch.

<<code:fig04>>

**Figure 4.** Wrong towns assigned by exact matching on the realistic suite, classified by the
kind of name confusion that produced them. Bar length gives the number of wrong towns, and the
percentage in parentheses gives each kind's share of the total. The red bar marks the dominant
kind, in which a province name is read as a town.

### 7.3 Coverage and error considered jointly

A resolver can avoid wrong towns trivially by filling nothing, so the false-fill rate must be read
together with coverage (Figure 5). R1 filled [[r1_cov_real]] of the towns identified by the text
in the realistic suite, compared with [[b0_cov_real]] for exact matching and [[b0p_cov_real]] for
its corrected form. R1 thus combined the lowest error rate with the highest coverage of the three
methods, and it was the only one of the three that met the error and coverage targets in all
three suites.

<<code:fig05>>

**Figure 5.** Coverage plotted against wrong towns per 1,000 towns filled, with one marker for
each combination of method and test suite; marker shape identifies the suite. The horizontal
axis is logarithmic, preferable methods lie toward the upper left, and the shaded region meets
the error and coverage targets.

### 7.4 Conditions under which R1 loses coverage

Damage to the address reduced R1's coverage by at most [[drop_hi]] percentage points, and the
towns lost in this way were left blank instead of being filled wrongly. Figure 6 covers the
[[n_kinds]] kinds of damage (defined in Table 5) that occur in at least 200 addresses whose town
the text identifies. It compares R1's coverage on addresses carrying each kind of damage with
its coverage of [[base_cov]] on addresses to which no damage was added. Three kinds of damage
reduced coverage by [[drop_lo]] to [[drop_hi]] percentage points: a town written twice, an
omitted province and a misspelled barangay. None of the three appears among the sources of R1's
wrong towns in more than three cases (Figure 7). Addresses with short forms such as `QC` or
abbreviations such as `STA.` were covered more often than undamaged addresses, by up to
[[drop_gain]] percentage points; this study does not attempt to explain the difference. Damage
that removes or misspells the town changes the label itself to *either* or *abstain*, so Section
7.5 examines its effect on R1's errors instead.

<<code:fig06>>

**Figure 6.** Change in R1's coverage, in percentage points, for addresses carrying each kind of
damage relative to addresses with no damage added, in the realistic suite. Points to the left of
the vertical line indicate lower coverage, and the blue point marks the largest reduction. An
address carrying several kinds of damage is counted in each corresponding row.

**Table 5.** Kinds of damage introduced by the generator, as named in Figures 6 and 7.

| Kind of damage | What the generator writes |
|---|---|
| Town written twice | The town name appears twice, as in `LIPA CITY, LIPA, BATANGAS` |
| Province left out | The province is omitted |
| Typo in the barangay | One or two letters of the barangay name are incorrect |
| Typo in the town | One or two letters of the town name are incorrect |
| Town left out | The town is omitted, leaving only a barangay, ZIP code or province |
| ZIP of another town | The ZIP code belongs to a neighboring town |
| An old address in the same cell | A previous address follows the current one |
| Doubled name spelled two ways | A name such as Lapu-Lapu written as `LAPU LAPU` or `LAPULAPU` |
| STA. or STO. for Santa, Santo | The saint's title is abbreviated |
| Roman numeral as digits | `II` is written as `2` |
| City short form (QC, GENSAN) | A common short form replaces the city name |
| No damage added | The address as composed, with variation in formatting only |

### 7.5 Sources of R1's remaining errors

R1's few wrong towns were concentrated in addresses that omitted the town or carried the ZIP code
of another town. Of the [[r1_wrong]] wrong towns among [[r1_filled]] filled in the realistic
suite, [[either]] occurred in addresses with at least one of these two kinds of damage
(Figure 7). In these addresses R1 had to infer the town from a barangay or a ZIP code. Table 6
classifies the same errors by the evidence R1 stored. Fills with the evidence "town written" were
wrong [[named_rate]] times per 1,000, and fills with the evidence "ZIP code only" were wrong [[zip_rate]] times per
1,000 ([[zip_wrong]] of [[zip_filled]]). This second rate largely reflects the construction of the
test data. The generator deliberately gives 1.3% of the ZIP codes it writes to another town,
matching the proportion measured in the PhilHealth entries, and a fill based on a ZIP code alone
can be no more accurate than the ZIP code itself.

<<code:fig07>>

**Figure 7.** R1's wrong towns on the realistic suite, classified by the kind of damage present in
the address. An address with two kinds of damage is counted in both bars, so the bars sum to more
than the total. The red bars mark the two kinds discussed in Section 7.5.

**Table 6.** R1's town fills on the realistic suite, classified by the evidence on which they
rest, with 95% Wilson intervals. The final column gives the action recommended in this report for
each kind of fill.

| Evidence | Towns filled | Wrong | Wrong per 1,000 | Recommended action |
|---|---|---|---|---|
[[table6]]

### 7.6 Results on real addresses

The synthetic results depend on how faithfully the generator reproduces real typing, whereas the
hand-checked addresses measure performance on real text directly. Gold set 1 comprises 200
Overture business addresses. It was sealed (Section 6.6) with R1's output from the code
immediately before release 1.0.0. On these addresses R1 assigned [[g1_wrong]] wrong towns among
the [[g1_filled]] it filled. The learned model assigned [[m1g_wrong]] among [[m1g_filled]], fuzzy
matching [[b1g_wrong]] among [[b1g_filled]], the psgc parser [[b2g_wrong]] among [[b2g_filled]],
and corrected exact matching [[b0pg_wrong]] among [[b0pg_filled]] (Figure 8). Four of R1's five
errors came from the house-number defect described in Section 6.6. R1's unweighted rate is about
[[g1_unweighted]] wrong towns per 1,000. Weighted to the composition of the whole Overture source
(Section 6.6), its point estimate is [[g1_weighted]]. The stratified estimate, which also reflects
the uncertainty in small strata, is [[g1_median]] with a 95% interval of [[g1_low]] to
[[g1_high]].

<<code:fig08>>

**Figure 8.** Wrong towns per 1,000 towns filled by five methods on the 200 hand-checked
addresses of gold set 1, with unweighted 95% Wilson intervals. Each label gives the rate per
1,000 and the underlying count, and the dashed line marks the target of 20 per 1,000. R1's rate
is about half that of the learned model and a quarter or less of the other methods' rates. Its
interval overlaps the learned model's and extends above the target. Weighted to the source, R1's
point estimate is about [[g1_weighted_k]] per 1,000, and its stratified estimate is about
[[g1_median_k]] per 1,000 (95% interval, [[g1_low_k]] to [[g1_high_k]]).

Gold set 2 comprises 400 further addresses, sealed with the output of release 1.1.0. On this set
R1 assigned [[g2_wrong]] wrong towns among [[g2_filled]] filled, a weighted rate of
[[g2_weighted]] and a stratified estimate of [[g2_median]] (95% interval, [[g2_low]] to
[[g2_high]]). Under this estimate, the probability that R1's true error rate on such addresses
exceeds the 2% target is about [[g2_above]]. The present data therefore neither confirm nor refute
the target on real addresses. Only R1's output was sealed for gold set 2, so the comparison
methods were not scored on it.

R1's coverage of real addresses was low because business street lines usually omit the town.
Overture records each business's town in a separate locality field (Figure 2), but R1 reads only
the typed street line. Weighted to the source, R1 filled the correct town for [[g2_recall]] of
the addresses whose town is known, and it left the remainder blank or placed it in the review
column. The unweighted proportion of addresses filled ([[g2_filled]] of [[g2_known]] checked
addresses) is much higher only because the sample deliberately over-represents addresses that R1 fills. An
organization that holds a separate town field should resolve the street line and the town field
together. The notebook `notebooks/01_check_your_dataset.ipynb` measures the gain from doing so
for a given file.

### 7.7 Conditions under which the strict ZIP setting lowers cost

The *strict ZIP* setting exchanges wrong towns for blanks, so its value depends on how often a
source's ZIP codes are wrong. Figure 9 measures this exchange on 20,000 synthetic addresses at
seven rates of wrong ZIP codes, using the cost model of Section 4.5. The setting blanks only those
ZIP-only fills for which no province, town, Metro Manila designation or rare barangay is written,
about 69 per 20,000 addresses. Up to a rate of 3% wrong ZIP codes it removed no wrong town (at 3%,
R1 assigned [[sweep3_wrong]] wrong towns with or without it), so it only added blanks and raised
the cost by about [[zero_cost]] units, one for each blank. From a rate of 5% onward it removed wrong towns ([[sweep5_off]]
without the setting and [[sweep5_on]] with it) and lowered the total cost. The setting therefore
lowers the total cost only when the proportion of wrong ZIP codes exceeds a threshold between 3%
and 5%. PhilHealth's
entries carry another town's ZIP code in 1.3% of cases, so the setting remains off by default. It
should be enabled only for sources whose ZIP codes are known to be unreliable.

<<code:fig09>>

**Figure 9.** Change in total cost when the strict ZIP setting is enabled, as a function of the
proportion of wrong ZIP codes (20,000 synthetic addresses per point; a wrong town costs 49 and a
blank costs 1). Points above zero indicate that the setting costs more than it saves, and the
dashed line marks the rate measured in PhilHealth's lists.

## 8 Reliability of the findings

Several features of the data and of the study design could make the results in Section 7
appear more favorable than they are, and this section examines each in turn. The first is the dependence among addresses
from the same town. Such addresses share a name, so their errors may be correlated, and Section 7
therefore also reports town-clustered bounds. For R1 these bounds coincide with the Wilson bounds
because its errors are spread across many towns.

A second concern is that the average error rate could conceal a group of addresses for which R1
performs poorly. A comparison across the [[regions_n]] regions found no region with more than
[[worst_rate]] wrong towns per 1,000 ([[worst_region]], [[worst_wrong]] of [[worst_filled]]). No
region had more than five errors, so this comparison can detect only a large regional difference.

A third concern is that the synthetic labels and the resolver were written by the same author,
so their blind spots may coincide. Two checks address this possibility. The blind human review
(Section 4.2) indicates that the oracle's labels agree with human judgment, and the gold sets
indicate that R1 rarely assigns a wrong town on real text. The gold sets also show that real
addresses omit the town far more often than the synthetic addresses do. Both halves of the PhilHealth data were used to diagnose
earlier errors, so figures measured on them are optimistic. The gold sets, sealed before
labeling, are the least biased measure available.

A fourth concern is that only the exact-matching methods were scored on the hold-out set. Table 7
therefore compares all methods on 20,000 synthetic addresses from development seed 2.

**Table 7.** Wrong towns per 1,000 towns filled and coverage of each method on synthetic
development seed 2.

| Method | Realistic suite: wrong per 1,000 | Realistic suite: coverage | Adversarial suite: wrong per 1,000 | Adversarial suite: coverage |
|---|---|---|---|---|
[[table7]]

On these synthetic data the learned model assigned fewer wrong towns than R1 in the realistic
suite but covered about ten percentage points fewer towns. On real addresses (Figure 8) its
proportion of wrong towns was higher than R1's, although the two intervals overlap. A plausible
explanation is that the model learned regularities of the generator that real typing does not
share. This possible transfer gap is the reason the rule-based resolver remains the default.

## 9 Discussion

### 9.1 Answer to the problem statement

For synthetic addresses, the answer to the question in Section 1.2 is yes. R1 assigned one to two
wrong towns per 1,000 towns filled, guessed on at most 0.5% of ambiguous addresses, and filled
85% to 91% of the towns identified by the text in all three test suites.

For real addresses the question remains open, for two reasons. On the 200 addresses of gold set 1, R1's proportion of
wrong towns was lower than that of every comparison method. Across both gold sets, however, 600
addresses are too few to show that R1's real error rate remains below 2%. On real business
addresses, which usually omit the town, R1 also filled only about [[g2_recall]] of the towns.

### 9.2 Implications for organizations

These results suggest a division of labor between the resolver and human reviewers. An
organization adopting R1 can code addresses that name their town without manual review. It
should direct three kinds of output to reviewers: towns in the review column, fills that rest on
a ZIP code alone when the source's ZIP codes are doubtful, and blanks whose recorded reason is
that no town was written. Table 6 reports the expected error rate of each kind of fill, which
allows review effort to be allocated in proportion to risk.

Before relying on R1 for a new source, an organization should check a random sample of its own
fills by hand. A sample of 50 is a practical first check that exposes gross problems; with no
errors among 50 fills the 95% upper bound is still 7.1%, and about 190 error-free fills are needed
to show 98% precision. The notebook `notebooks/01_check_your_dataset.ipynb` draws and scores such
a sample.

### 9.3 Implications beyond address resolution

Two findings of this study bear on matching problems more generally. First, labeling a benchmark
by what the input identifies makes abstention measurable; under labels that record the true
place, a method that guesses scores at least as well as one that abstains. Second, the learned model
lost its synthetic advantage on real text, although the intervals overlap. This suggests that
synthetic data are better suited to testing a method than to training it, unless real labels
confirm that what the model learns transfers.

### 9.4 Threats to validity

The first threat to validity is the assumed cost ratio, under which a wrong town costs as much as
49 blanks. A lower cost would favor filling more fields. Figure 9 illustrates how sensitive such
choices are: at the assumed ratio, the preferable strict ZIP setting reverses between 3% and 5%
wrong ZIP codes.

The second threat concerns the synthetic generator. Its rates were measured on real entries where
possible and are recorded as assumptions where no measurement exists (`docs/NUMBERS.md`).
Because real business lines omit the town more often than the generator does, synthetic coverage
overstates coverage on real data.

The third threat concerns the labels. The gold sets were labeled by a single person, the author,
and compared with a language-model rater that labeled the same addresses blind (Section 6.6) and
with the PSGC. A second human labeler would strengthen them.

The fourth threat concerns the kinds of address. The real sources consist of institutional and
business addresses. Addresses typed by customers are likely to be more irregular and may yield a
higher error rate and lower coverage.

### 9.5 Limitations

The scope of the resolver and of its targets imposes four further limitations. The release
targets apply to the town field only, although the province field is less reliable than the town
field. R1 assigned a wrong province in [[r1_prov_real]] of every 1,000 provinces filled in the realistic
suite and [[r1_prov_adv]] in the adversarial suite, where the town-clustered upper bound reaches
[[r1_prov_adv_clustered]] per 1,000 (Appendix B, Section B.1). R1 resolves towns and barangays but
not districts, so a district of Manila is assigned to the City of Manila and the districts of
other cities are left blank. Barangay accuracy has been measured only on synthetic data, because
no real source records the barangay as a separate field. The resolver also reads a single edition
of the PSGC and has no record of earlier boundaries. An address that names a barangay together
with the town from which it was transferred, as happened when barangays moved to the Special
Geographic Area in 2024, is therefore resolved to the town written, which is no longer correct.

## 10 Conclusion

On synthetic data, a rule-based resolver that fills a PSGC code only when exactly one place is
consistent with the text assigned one to two wrong towns per 1,000 towns filled, a rate 90 to 200
times lower than that of exact matching, while filling 85% to 91% of the towns that the text
identifies. On the real business addresses of gold set 1, R1's proportion of wrong towns was lower than that
of the four alternative methods applied to them, including a learned model. R1 filled few of these
towns, however, because the typed lines usually omit the town, and the real samples remain too
small to confirm the 2% target. Most errors of simple matching arise from one confusion, in which
a province is read as a town. Most of R1's remaining errors arise from addresses that omit the
town or carry another town's ZIP code. Where a wrong code costs many times more than a blank, a
resolver that fills only what the text identifies and stores its evidence keeps errors low and
allows each kind of fill to be accepted or reviewed according to its measured error rate.

## 11 Recommendations and future work

1. **Label a third sealed set of real addresses** drawn from the strata in which R1 fills, and
   continue until the interval for its real error rate lies entirely above or below the 2%
   target. Rules adopted after gold set 2 was scored cannot be validated on that set, so a new set
   is also needed to test them. The result will determine whether R1 can operate on real data
   without review.
2. **Reduce province errors and set a province target.** The province field's error rate is
   several times its town rate (Section 9.5), and the causes of these errors have not yet been
   examined. One option to test is filling the province only when the established town confirms
   it. The release targets should also be extended to the province field.
3. **Handle transferred barangays** by reading the PSGC's record of barangays moved between towns,
   so that an address written with the former town still resolves correctly.
4. **Extend value checking to barangays and provinces.** The package already checks a typed town
   against the address. Equivalent checks for barangay and province columns would allow an
   organization to audit complete records.
5. **Reproduce the town-omission pattern of real business lines in the generator,** so that
   coverage on synthetic data predicts coverage on real data more closely. A learned model should
   be reconsidered only after that change.
6. **Add districts** wherever a public source records them, beginning with the cities that use
   districts in their addresses.

## 12 Reproducibility statement

Every number in this report is computed when the notebook runs, from files committed to the
repository:

- `benchmarks/holdout_detail.json`, written by `scripts/report_aggregates.py` from the release's
  single hold-out run;
- `benchmarks/eda_sources.json`, written by `scripts/eda_sources.py`;
- `benchmarks/outside_baselines.json`, written by `scripts/outside_baselines.py`;
- the hashed gold-set labels in `benchmarks/gold_set*/labels.csv`, scored by
  `scripts/score_gold.py`; and
- the measurements of R1's settings in `src/ph_address/data/switch_effects.json`, written by
  `scripts/measure_switches.py`.

The notebook therefore runs from a clean clone of the repository with `uv sync --all-extras`
followed by `uv run python reports/build_main.py`. Regenerating the inputs themselves requires
the real sources, which the project's commands download and verify by checksum, and the release
command `make release`. All settings, seeds and thresholds are listed with their sources in
`docs/NUMBERS.md`. The figures are written to `figures/` both as PNG images and as interactive
HTML files. An earlier version of the regional comparison in Section 8, in
`reports/02_resolver_r1.ipynb`, counted correct guesses as wrong fills; the counts in this report
include wrong fills only.

## Data availability and ethics

The synthetic benchmark, the hashed gold-set labels and every aggregate underlying this report
are available in the repository. The real addresses are not redistributed. Some entries contain personal details typed into the
address field, and redistribution would carry license obligations, such as the share-alike terms
of the Open Database License, that this repository does not take on. The project's commands
therefore download the data from their publishers, verify them by checksum and keep them on the
analyst's computer. Lines containing telephone numbers, email addresses, links or personal names
were dropped at extraction and never stored. The gold-set labels are published under a one-way
hash of each place's identifier, without address text, so that other researchers can rebuild the
items from the same Overture release. No customer or company data were used at any stage. The
author both labeled the gold sets and wrote the resolver; Sections 8 and 9.4 discuss this
potential conflict and the checks applied to it. Any party applying the resolver to customer addresses
requires the authority to process them under the Philippine Data Privacy Act of 2012 (Republic
Act No. 10173).

## References

Bachmann, M. (2024). *RapidFuzz* (Version 3) [Computer software]. https://github.com/rapidfuzz/RapidFuzz

Barrentine, A. (2016). *libpostal: A C library for parsing/normalizing street addresses around
the world* [Computer software]. https://github.com/openvenues/libpostal

Brown, L. D., Cai, T. T., & DasGupta, A. (2001). Interval estimation for a binomial proportion.
*Statistical Science, 16*(2), 101–133. https://doi.org/10.1214/ss/1009213286

Chow, C. K. (1970). On optimum recognition error and reject tradeoff. *IEEE Transactions on
Information Theory, 16*(1), 41–46. https://doi.org/10.1109/TIT.1970.1054406

Christen, P. (2012). *Data matching: Concepts and techniques for record linkage, entity
resolution, and duplicate detection*. Springer. https://doi.org/10.1007/978-3-642-31164-2

Cohen, J. (1960). A coefficient of agreement for nominal scales. *Educational and Psychological
Measurement, 20*(1), 37–46. https://doi.org/10.1177/001316446002000104

Elkan, C. (2001). The foundations of cost-sensitive learning. In *Proceedings of the Seventeenth
International Joint Conference on Artificial Intelligence* (pp. 973–978). Morgan Kaufmann.

Fellegi, I. P., & Sunter, A. B. (1969). A theory for record linkage. *Journal of the American
Statistical Association, 64*(328), 1183–1210. https://doi.org/10.1080/01621459.1969.10501049

Field, C. A., & Welsh, A. H. (2007). Bootstrapping clustered data. *Journal of the Royal
Statistical Society: Series B (Statistical Methodology), 69*(3), 369–390.
https://doi.org/10.1111/j.1467-9868.2007.00593.x

Friedman, J. H. (2001). Greedy function approximation: A gradient boosting machine. *The Annals
of Statistics, 29*(5), 1189–1232. https://doi.org/10.1214/aos/1013203451

Geifman, Y., & El-Yaniv, R. (2017). Selective classification for deep neural networks. In
*Advances in Neural Information Processing Systems 30* (pp. 4878–4887). Curran Associates.

Gigerenzer, G., & Hoffrage, U. (1995). How to improve Bayesian reasoning without instruction:
Frequency formats. *Psychological Review, 102*(4), 684–704. https://doi.org/10.1037/0033-295X.102.4.684

Olbricht, R. (2026). *Overpass API* [Computer software]. https://overpass-api.de

OpenStreetMap contributors. (2026). *OpenStreetMap* [Data set, extract of 18 December 2026].
https://www.openstreetmap.org

Overture Maps Foundation. (2026). *Overture Maps places* (Release 2026-12-16.0) [Data set].
https://overturemaps.org

Pedregosa, F., Varoquaux, G., Gramfort, A., Michel, V., Thirion, B., Grisel, O., Blondel, M.,
Prettenhofer, P., Weiss, R., Dubourg, V., Vanderplas, J., Passos, A., Cournapeau, D., Brucher, M.,
Perrot, M., & Duchesnay, É. (2011). Scikit-learn: Machine learning in Python. *Journal of Machine
Learning Research, 12*, 2825–2830.

Philippine Health Insurance Corporation. (2026). *Accredited health care institutions* [Data
set, lists of 30 September and 30 November 2026].
https://www.philhealth.gov.ph/partners/providers/facilities/accredited/

Philippine Statistics Authority. (2026). *Philippine Standard Geographic Code* (Edition of 13
April 2026) [Data set]. https://psa.gov.ph/classification/psgc

psgc contributors. (2026). *psgc* (Version 2026.4.13.0) [Computer software].
https://github.com/fish-and-bear/psgc

Wilson, E. B. (1927). Probable inference, the law of succession, and statistical inference.
*Journal of the American Statistical Association, 22*(158), 209–212.
https://doi.org/10.1080/01621459.1927.10502953

Yassine, M., Beauchemin, D., Laviolette, F., & Lamontagne, L. (2021). Leveraging subword
embeddings for multinational address parsing. In *2020 6th IEEE Congress on Information Science
and Technology (CiSt)*. IEEE. https://doi.org/10.48550/arXiv.2006.16152
