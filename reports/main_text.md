# Resolving Free-Text Philippine Addresses to PSGC Codes While Abstaining on Ambiguous Text

**A technical report on a cautious address resolver and its evaluation**

Welch Allyn Vocal · Version 1.3.1 of the `ph_address` package · 28 December 2026 ·
[Repository](https://github.com/wafvocal/ph-address-intelligence)

**Keywords:** address resolution, record linkage, abstention, selective classification,
Philippine Standard Geographic Code, synthetic benchmark, data quality

## Abstract

Reporting by area, assigning sales territories and matching records all require the barangay and
town of each address as codes from the Philippine Standard Geographic Code (PSGC), yet Philippine
organizations commonly store addresses as free text. Converting that text to codes is error-prone
because place names recur across the country: [[shared_towns]] of the [[towns]] towns share their
name with another town, and [[shared_brgy]] barangay names occur in more than one town. This study
asks whether a resolver can assign these codes automatically, with a measured error rate below a
stated target of 2%, and leave a field blank whenever the text fits more than one place. The
proposed resolver, R1, applies explicit rules, fills a field when exactly one place is consistent
with the text, and stores the evidence for each fill. R1 was evaluated on 150,000 synthetic
addresses labeled by what a careful reader could conclude from the text alone, on three public
sources of real addresses, and on 600 business addresses checked by hand. On the synthetic
hold-out set, R1 assigned a wrong town in [[r1_pt_real]] to [[r1_pt_shift]] of every 1,000 towns
it filled, against [[b0_pt_shift]] to [[b0_pt_adv]] for exact name matching, and it filled
[[r1_cov_shift]] to [[r1_cov_real]] of the towns that the text identifies. On the first
hand-checked set, R1 assigned [[g1_wrong]] wrong towns among [[g1_filled]] filled, a lower
proportion than any of the four alternative methods applied to the same addresses; on the second,
it assigned [[g2_wrong]] wrong towns among [[g2_filled]]. These 600 addresses are too few to show
that R1's error rate on real data stays below 2% (95% upper bound, [[g2_high]]), and because real
business addresses usually omit the town, R1 filled about [[g2_recall]] of their towns. The
results support accepting R1's towns when the town is written or confirmed by a barangay,
reviewing fills that rest on a ZIP code alone, and labeling a further sample of real addresses
before relying on the 2% target.

## 1 Introduction

### 1.1 Background

The Philippine Statistics Authority (PSA) maintains the PSGC, the official classification of the
country's [[regions]] regions, [[provinces]] provinces and the Special Geographic Area of the
Bangsamoro region, [[towns]] cities and municipalities, and [[barangays]] barangays, each with a
ten-digit code (Philippine Statistics Authority, 2026). The barangay is the smallest unit of local
government and corresponds to a village or an urban district. This report uses *town* for a city
or a municipality.

Organizations that collect addresses through forms, such as banks, internet service providers
and public programs, often hold tables in which each address was typed as one line of free text,
for example `PRK 2, BRGY TAGUMPAY, MUNICIPALITY OF GABALDON, 3131, NUEVA ECIJA`. To report by area,
assign sales territories, verify a typed town field or remove duplicate records, an organization
must first convert each line to PSGC codes.

Most errors in this conversion arise because one name can refer to several places, as Bulacan does
when it names both a province and a town within it, so that an address ending in `BALAGTAS,
BULACAN` admits a reading in which the province is taken for the town. Nine towns are named San
Isidro, and Quezon is the name of a city, a province and several towns. Section 6.1 counts these
shared names in the PSGC, and Section 7.2 shows that they cause most of the errors of simple name
matching.

### 1.2 Problem statement

**Can a resolver assign the barangay and town of a free-text Philippine address automatically,
with a measured error rate below a stated target, while leaving a field blank when the text fits more than one place?**

### 1.3 Motivation

When the text fits more than one place, a resolver can leave the field blank or fill it with a
possibly wrong code, and the two failures carry unequal costs. A blank field costs one manual
lookup. A wrong code is rarely detected at entry, and it can send a field visit to the wrong
barangay, assign a customer to the wrong territory or merge the records of two people.

If a wrong town costs as much as 49 blank fields, the ratio this study assumes (Section 4.5), a
filling rule lowers the expected cost only when it is correct more than 98% of the time, and
guesses on ambiguous text are correct far less often. The tools reviewed in Section 2 return an answer for nearly every input and leave their error rates unreported. A resolver that abstains by design and
reports its error rate lets an organization code the unambiguous addresses automatically and send
the remainder to reviewers.

### 1.4 Contributions

This report makes four contributions:

1. a rule-based resolver, R1, that fills a PSGC field when exactly one place is consistent with
   the text and stores each fill with the evidence that produced it (Section 4.3);
2. a synthetic benchmark whose labels record what a careful reader could conclude from the text,
   so that a resolver receives credit for abstaining on ambiguous text (Section 4.2);
3. an evaluation on synthetic and real addresses that reports every error rate with an interval
   and compares R1 with five alternative methods (Sections 7 and 8); and
4. guidance on which kinds of fill can be accepted as they stand, which need review, and when to change R1's settings (Section 9).

### 1.5 Organization of the report

After a review of related work in Section 2, Sections 3 to 5 describe the data, the method and the
computing environment, and Section 6 explores the data and documents each filtering step. Section
7 presents the results, and Section 8 examines their reliability. Section 9 answers the problem
statement and discusses its limits, Section 10 concludes, Section 11 recommends further work, and
Section 12 explains how to reproduce every number.

## 2 Related work

### 2.1 Address parsing

Existing tools most often automate address parsing, the division of an address into labeled
components such as street, town and postal code. libpostal, trained on OpenStreetMap and other
open data, parses addresses from many countries (Barrentine, 2016). Deepparse combines subword
embeddings with a sequence-to-sequence network and parses addresses accurately in most of the 41
countries in its evaluation, including countries absent from its training data (Yassine et al.,
2021). A parser can label `BULACAN` as the last component of an address, but deciding whether it
names the province or the town is a separate step, and both tools stop short of linking their output to PSGC codes.

### 2.2 Record linkage and matching

Linking a typed place name to an entry in an official list is an instance of record linkage.
Fellegi and Sunter (1969) formalized linkage as a decision with three outcomes: a link, a non-link,
and a possible link referred to clerical review. Christen (2012) surveys the string comparisons,
blocking schemes and classifiers developed since. R1 adopts the three-outcome formulation: it
fills a field, leaves it blank, or places a candidate town in a review column, an output column
for a person to confirm. Two widely available matching approaches serve as comparison methods:
fuzzy string matching with RapidFuzz (Bachmann, 2024) and the address parser of the `psgc` Python
package (psgc contributors, 2026), both described in Section 4.4.

### 2.3 Abstention and the cost of errors

The trade-off between answering more inputs and answering them correctly has a formal treatment in
classification research, beginning with Chow (1970), who derived the optimal rule for rejecting an
input when errors and rejections carry known costs. Geifman and El-Yaniv (2017) describe the same
trade-off for modern classifiers as a risk-coverage curve, which plots the error rate against the
proportion of inputs answered. Elkan (2001) shows that unequal misclassification costs should set
the decision threshold. Section 4.5 applies this reasoning to address resolution, deriving the
minimum precision of a filling rule from the relative costs of a wrong town and a blank.

### 2.4 Uncertainty in small error rates

Error rates near zero call for interval estimates that stay accurate near the boundary of the
parameter space. The Wilson (1927) score interval has this property, and Brown et al. (2001)
recommend it, together with the Jeffreys interval, over the normal approximation. Addresses from
one town share its name, so their errors may be correlated; this study therefore also applies the
cluster bootstrap, which resamples whole towns (Field & Welsh, 2007).

### 2.5 Research gap

To the author's knowledge, Philippine addresses lack a public benchmark with PSGC answers, and every tool reviewed above answers nearly all inputs and leaves its error rate unreported. Sections 4.2 to 4.6
describe how this study addresses these gaps.

## 3 Data sources

The study draws on one reference classification, three sources of real addresses, a synthetic
benchmark and two hand-labeled samples. Table 1 summarizes each source, its size and its role,
and the paragraphs that follow describe how each was obtained and licensed.

**Table 1.** Data sources, the size used from each, and their role in the study.

| Dataset | Contents | Collection by the publisher | Size used | Role in the study |
|---|---|---|---|---|
| PSGC, edition of 13 April 2026 | Official codes and names of regions, provinces, towns and barangays | Compiled by the PSA from the laws and ordinances that create or alter local government units | [[towns]] towns, [[barangays]] barangays | Answer key and the resolver's reference list |
| PhilHealth accredited-facility lists | Street text typed by facility or PhilHealth staff, with the town and province in separate columns | Published by PhilHealth as PDF tables of accredited hospitals, ambulatory surgical clinics and YAKAP clinics, dated 30 September and 30 November 2026 | [[ph_kept]] addresses | Calibration of the synthetic generator and a check of the resolver on real text |
| OpenStreetMap addresses | Address tags of mapped features that carry a street and a city | Entered field by field by volunteer mappers; retrieved with a single pinned query to the Overpass API (Olbricht, 2026) on data of 18 December 2026 | [[osm_rows]] distinct addresses | Measurement of real site detail such as house numbers, blocks and subdivisions |
| Overture Maps places | One-line street addresses of businesses | Supplied mostly by businesses through their Meta pages and merged by the Overture Maps Foundation, release 2026-12-16.0 | [[ov_kept]] distinct lines | Evidence of how businesses type addresses, and the source of the gold sets |
| Synthetic benchmark | Addresses composed from real PSGC barangays, with labels | Generated by this study (generator version 17) | 50,000 per test suite, three suites | Measurement of errors at scale with known answers |
| Gold sets 1 and 2 | Overture addresses with the town verified by hand | Sampled in strata and labeled by the author | 200 and 400 addresses | Measurement of errors on real text |

The PSGC is read through version 2026.4.13.0 of the `psgc` package, which also supplies the
Philippine Postal Corporation's list of ZIP codes. The project's own commands download the
PhilHealth lists and the OpenStreetMap and Overture extracts, verify them against recorded
checksums and keep them outside the repository, which publishes code and aggregate figures.
OpenStreetMap data are © OpenStreetMap contributors and licensed under the Open Database License
(OpenStreetMap contributors, 2026). Overture records carry the licenses of their providers
(Overture Maps Foundation, 2026). PhilHealth permits the use of its published information for
educational and informative purposes (Philippine Health Insurance Corporation, 2026).

Real addresses with verified answers are scarce, and customer addresses must stay private, so
the study also constructs a synthetic benchmark. Its generator draws a real barangay with
probability proportional to population and composes the address in one of three layouts. It then
introduces the errors and omissions observed in real data, which this report calls *damage*:
typing errors, abbreviations such as `STA.` and `QC`, omitted components, encoding damage, and
contact details written in the same cell. Three test suites vary these conditions. The *realistic*
suite uses the rates measured on real data, the *adversarial* suite draws places whose names are
shared, and the *shifted* suite doubles every rate of damage and adds a layout in which the
province precedes the town.

## 4 Methodology

### 4.1 Overview

As Figure 1 traces for a single address, the resolver reads the input file with every cell left
as typed, separates telephone numbers, links and notes from the address, and
repairs encoding and formatting. It then reads the components from the end of the address, from
the country, ZIP code and province to the town and barangay, and decides whether exactly one place
is consistent with the text. That decision has three possible outcomes: a PSGC code, a blank with
its reason, or a candidate town placed in the review column. Section 4.2 defines the labels
against which these outcomes are judged, Sections 4.3 and 4.4 describe R1 and the comparison
methods, and Sections 4.5 to 4.7 define the measures and the evaluation protocol.

<<code:fig01>>

**Figure 1.** The six processing steps from a raw address file to PSGC codes, read from left to
right. The outlined fifth step decides each field, and the three lines beneath it list its
possible outcomes. Every value that R1 writes passes through this step, which stores each fill
with the evidence that produced it.

### 4.2 Labels that record what the text identifies

A conventional benchmark labels each address with the true place from which it was generated.
Under such labels, a resolver that picks one of the nine towns named San Isidro for the address
`PUROK 2, SAN ISIDRO` is sometimes right and receives full credit for the guess. The benchmark used
here labels each field by what a careful reader could conclude from the text alone. A separate
program, the *oracle*, assigns these labels from what the generator wrote, blind to the true place. It marks a field **fill** when the text identifies the value, **either** when the
value can be inferred, for example from a misspelling with a single close match, and **abstain**
when the text is ambiguous. Throughout this report, the towns that "the text identifies" are those
labeled *fill*.

Any fill of a field labeled *abstain* counts as a *guess*, even when the guessed value happens to
be correct. On fields labeled *either*, a fill and a blank are both accepted; Appendix B
(`reports/02_resolver_r1.ipynb`) reports how often R1 fills them correctly. In a blind review of
300 labels, a human reviewer agreed with the oracle on 88.0% of the decisions to fill or leave
blank (Cohen's κ = 0.69, where κ measures agreement beyond chance on a scale from 0 for chance to
1 for perfect agreement). This agreement is comparable to the agreement between the reviewer and a
second, independent rater (85.0%, κ = 0.62; Cohen, 1960).

### 4.3 The resolver R1

After the preparation steps of Figure 1, R1 applies explicit rules: it collects every town whose
name matches a component of the address, discards each candidate that another component
contradicts, and fills the town when one candidate remains with supporting evidence. Each fill is
stored with one of five kinds of evidence, named the same way in every table of this report:

- **town written**: the town is written, and any written province agrees with it;
- **shared name, resolved by the ZIP code**: the ZIP code selects one of several towns that share
  the written name;
- **shared name, resolved by the barangay**: a barangay that exists in one of the candidate towns
  selects it;
- **barangay only**: the town is left out, and the barangay exists in one town of the written
  province; and
- **ZIP code only**: a ZIP code alone points to the town.

Once the town is established, R1 fills the barangay with a barangay of that town.

By default, R1 runs in a *cautious* mode, which places a town name written alone, with the province, ZIP code and barangay all absent, in the review column for a person to confirm. This default was
adopted on 22 December 2026, before either gold set existed, on the calibration half of the
PhilHealth data (Section 4.7). That half contains street lines whose sole place name matches a
town but in fact denotes a barangay of the same name. Measured with the current code, cautious
mode reduced wrong fills on these lines from 6.3% to 2.1% (95% interval, 1.0% to 4.5%), and 13 of
the 14 fills it withheld had been wrong. On lines that end with their town, it reduced coverage
from 85.2% to 71.6% and sent 533 towns to the review column. Results from the second gold set,
collected later, support the choice: the towns that cautious R1 withheld would have been wrong in
5 of 26 cases (19%).

Users can change this default through two optional settings: the *permissive* setting turns
cautious mode off, and the *strict ZIP* setting declines to fill a town from a ZIP code alone, a
choice that Section 7.7 evaluates.

### 4.4 Comparison methods

To show what R1 adds to simpler and to learned approaches, the study compares it with five
alternative methods.

- **Exact match (B0)** fills the first town whose name is identical to a component of the
  address, the simplest method an analyst is likely to write.
- **Corrected exact match (B0′)** adds one rule to B0: a province name is read as the province when another town of that province is also written.
- **Fuzzy match (B1)** compares the components of the address with every town name using
  RapidFuzz's similarity ratio (Bachmann, 2024) and accepts the best match that scores at least 90
  out of 100, within the written province when one is present.
- **psgc parser (B2)** applies the address parser of the `psgc` package and maps its output to
  PSGC codes by name. At about half a second per address, it was run on the first 2,000 addresses
  of each synthetic suite.
- **Learned model (M1)** proposes candidate towns by string similarity and scores each with a
  gradient-boosted classifier (Friedman, 2001) from scikit-learn (Pedregosa et al., 2011), trained
  on 20,000 synthetic addresses from seed 4, an independently generated development set
  (Section 4.7). Its 14 features describe how closely and where the candidate's name matches, how
  many towns share that name, and whether the province, Metro Manila, the ZIP code or a barangay
  agrees with the candidate. M1 fills the highest-scoring candidate when its predicted probability
  reaches 0.965, the threshold that kept wrong fills below 2% on calibration addresses from seed 5.

### 4.5 Metrics and the cost model

Each field receives one of five outcomes: a correct fill, a wrong fill, a guess (any fill of a
field labeled *abstain*), a correct blank or a missed fill. Three measures summarize them. The
**false-fill rate** is the proportion of filled towns that are wrong, reported as wrong towns per
1,000 towns filled because readers compare such frequencies more reliably than small percentages
(Gigerenzer & Hoffrage, 1995); estimates set against the 2% target also appear as percentages.
The **guess rate** is the proportion of ambiguous addresses that receive a town. **Coverage**,
equivalent to recall, is the proportion of towns identified by the text that the resolver fills
correctly.

The target for the false-fill rate follows from the costs of the two kinds of failure, since
filling a field is justified only when its expected cost is lower than the cost of a blank. Let a
wrong fill cost $c_w$ and a blank $c_b$, and let a filling rule be correct with probability $p$,
its precision. The rule lowers the expected cost when

$$p \, c_b > (1 - p) \, c_w \quad\Longleftrightarrow\quad p > \frac{c_w}{c_w + c_b}. \tag{1}$$

With $c_w = 49$ and $c_b = 1$, Equation (1) requires a precision above 98%, so the upper bound of
the 95% interval for the false-fill rate must stay below 2%. A guess is a fill that goes beyond what the text supports, and the same 2% limit is adopted for the guess rate by analogy with Equation (1), which covers wrong fills alone. The third target, coverage of at least 70% of identified towns at the lower
bound of its interval, records the author's judgment, made on 22 December 2026, of the least
coverage at which the resolver is worth running. The cost ratio of 49 to 1 is likewise an
assumption, and Section 9.4 considers its consequences.

### 4.6 Interval estimation

Every rate carries a 95% Wilson score interval (Wilson, 1927; Brown et al., 2001): a range that,
over repeated samples, would contain the true rate 95% of the time. Because errors on addresses
from one town may be correlated, the analysis was repeated on resamples of whole towns, following
the cluster bootstrap of Field and Welsh (2007), and the resulting upper bound is reported as the
town-clustered bound.

The gold sets were drawn in strata, groups of addresses sampled separately and then weighted by
their share of the source (Section 6.6). Their error rate is the weighted sum of the stratum error
rates, where the rate of stratum $h$ is drawn from its Jeffreys posterior
$\mathrm{Beta}(k_h + \tfrac12,\, n_h - k_h + \tfrac12)$ with $k_h$ wrong fills among $n_h$ fills.
The median and the 2.5th and 97.5th percentiles of 200,000 draws give the stratified estimate and
its 95% interval.

### 4.7 Release protocol

To keep development data apart from the data behind the reported results, development used
synthetic seeds 1 to 6 and 8, each recorded with its purpose in `docs/NUMBERS.md`. Seed 7 is
the hold-out set, generated and scored once per release after the code is frozen, so that every rule is fixed before its results are seen within a release. The release run scores exact matching, its corrected
form and R1, and Sections 7.1 to 7.5 report the single hold-out run of release 1.3.1. The real
sources were divided by province into a calibration half and a scoring half before any
measurement. Both PhilHealth halves were later used to diagnose errors (Section 8), which leaves
the Overture scoring half, the source of the gold sets, as the untouched real data.

## 5 Computing environment

All computations ran on one laptop with Windows 11, Python 3.12 and the dependency versions
locked in `uv.lock`, among them pandas, pyarrow, RapidFuzz, scikit-learn and Plotly. In one warm
process, R1 resolves an address in about 1 millisecond (about 950 addresses a second), so 50,000
addresses take about a minute on one processor core. The largest real source ([[ov_kept]] lines)
fits in memory as a pandas table. Every step runs offline on a single machine, with its files on local disk, so addresses stay on the machine that processes them. A continuous-integration workflow on GitHub
Actions runs the automated test suite, a reduced benchmark, the reports and both user notebooks
after every change.

## 6 Data preparation and exploratory analysis

### 6.1 Prevalence of shared place names

Counts taken from the PSGC itself show why simple name matching errs, since [[shared_towns]] of
the [[towns]] towns share their name with at least one other town; [[own_prov]] of these bear the
name of their own province, as Tarlac City does in Tarlac, and [[other_prov]] bear the name of a
different province. Among barangays, [[shared_brgy]] distinct names occur in more than one town. A
resolver that accepts the first matching name is therefore liable to err whenever an address names
a place whose name is shared while the other components leave open which place is meant.

### 6.2 Fields recorded by the real sources

All three real sources record the town, and they differ in the province and ZIP code that would
distinguish towns sharing a name (Figure 2). PhilHealth records the province for
[[ph_prov_share]] of its entries and lacks a ZIP column. OpenStreetMap entries carry a province tag
in [[osm_prov_share]] of cases, and Overture lacks a province field. The address text is short, with
a median of [[words_ph]] words in PhilHealth, [[words_osm]] in OpenStreetMap and [[words_ov]] in
Overture, so a resolver has little context to work with.

<<code:fig02>>

**Figure 2.** Proportion of entries in each real source with the town, province and ZIP code
fields filled in. Each cell is one source and one field; darker shading means a higher
proportion, and "absent" marks a field outside the source's schema. Every source records the
town, and the province and ZIP code that would resolve a shared town name are frequently absent.

### 6.3 Filtering

The real sources were filtered to remove duplicates and entries containing personal data, and
Table 2 reports each step with the number and proportion of rows removed.

**Table 2.** Filtering steps applied to the real sources, with rows removed as counts and as
proportions of the rows read.

| Source | Rows read | Filtering step and reason | Rows removed | Proportion removed | Rows retained |
|---|---|---|---|---|---|
| PhilHealth | [[ph_read]] | The same facility appears on more than one list (duplicate text) | [[ph_dup]] | [[ph_dup_share]] | |
| | | A personal title appears in the street text (privacy) | [[ph_title]] | [[ph_title_share]] | [[ph_kept]] |
| OpenStreetMap | [[osm_rows]] | The query already returns one row per distinct address | 0 | 0.0% | [[osm_rows]] |
| Overture | [[ov_read]] | A link, telephone number, email address, personal title or personal name appears in the line (privacy) | [[ov_drop]] | [[ov_drop_share]] | [[ov_kept]] |

Each privacy filter drops the whole line, so each line in the data is either complete or absent.
The filters removed [[ov_drop_share]] of the Overture lines, too few to affect the results.

### 6.4 Missing values

Each type of missing field was examined before a treatment was chosen, because the cause of
missingness decides whether it can bias the results. Every missing value was left empty.

- The **OpenStreetMap province tag** is missing from [[osm_prov_missing]] of entries. Mappers tag
  the city far more often than the province, since the map geometry already places each feature
  in a province. The tag is optional and its absence is uninformative about the address, so the field was left empty.
- The **ZIP code** is missing from [[osm_zip_missing]] of OpenStreetMap entries and
  [[ov_zip_missing]] of Overture entries. Addresses lacking a ZIP code are common in practice, and
  these entries were retained so that the evaluation reflects what a resolver will face.
- The **PSGC town of the entry** remained unmatched for [[osm_unmatched]] of OpenStreetMap
  entries and [[ov_unmatched]] of Overture entries. Inspection found three causes: a name shared by
  several towns and written with the province left out ("San Juan"), villages and freeports outside the PSGC's list of towns, and spelling variants. These entries were retained and excluded from every measure that requires a known town, so those measures rest on recorded answers alone.
- The **PhilHealth province** is missing from [[ph_prov_missing]] of entries, each under a list
  heading that names a city or a PhilHealth grouping. These entries were retained with the
  province left empty.

### 6.5 The synthetic test sets

Each of the three synthetic test suites contains 50,000 addresses, and in the realistic suite the
oracle labeled the town *fill* for [[fill_real]] addresses ([[fill_real_share]]) and *abstain* for
[[abstain_real]] ([[abstain_real_share]]); the remaining addresses either allow the town to be
inferred or leave the town out entirely. The adversarial suite draws places whose names are
shared, and [[abstain_adv_share]] of its towns are labeled *abstain*; in the rest, the province or
the ZIP code usually settles which place is meant.

### 6.6 The gold sets

Both gold sets were drawn from the scoring half of the Overture data, and R1's output for every
item was recorded and locked before any address was checked by hand, so that R1 stayed fixed while its errors became known; this report calls such a set *sealed*. Sampling was
stratified by the evidence R1 had recorded, with rare strata sampled above their share of the
source, and each stratum carries a weight equal to that share. Because R1 reads the typed street
line and ignores Overture's separate locality field, one person labeled every address from that
line and then checked each label against the business's own locality and postcode fields and
against the PSGC. A language-model rater labeled the same addresses blind to the human labels, and its labels served to measure agreement. Table 3 lists the strata.

**Table 3.** Strata of the two gold sets: addresses drawn, R1's fills and wrong fills, and the
weight of each stratum as a percentage of the Overture scoring half.

| Stratum (R1's evidence) | Set 1: addresses | Set 1: filled | Set 1: wrong | Set 1: weight (%) | Set 2: addresses | Set 2: filled | Set 2: wrong | Set 2: weight (%) |
|---|---|---|---|---|---|---|---|---|
[[strata_rows]]

R1's weighted and unweighted error rates on real data differ because of how the strata were
sampled: all [[g1_wrong]] wrong towns in gold set 1 fall in the ZIP-only stratum ([[zip1]]), which
represents [[zipw1]] of the source. Weighting each stratum by its share of the source therefore
lowers the error rate. Most of the weight lies in the stratum in which R1 leaves every town blank, which
also makes R1's weighted coverage of real towns low.

## 7 Results

### 7.1 Wrong towns on the synthetic hold-out set

R1 assigned fewer wrong towns than either form of exact matching in all three test suites
(Figure 3). In the realistic suite, exact matching assigned [[b0_pt_real]] wrong towns per 1,000
towns filled, its corrected form [[b0p_pt_real]], and R1 [[r1_pt_real]] ([[r1_wrong]] wrong towns
among [[r1_filled]]; 95% interval, [[r1_low]] to [[r1_high]]). In the adversarial and shifted
suites, which are harder by construction, R1's rate rose to [[r1_pt_adv]] and [[r1_pt_shift]] per
1,000, against a target of 20. The three other comparison methods were outside the frozen release
run (Section 4.7) and are compared with R1 on a development set in Section 8 (Table 7).

<<code:fig03>>

**Figure 3.** Wrong towns per 1,000 towns filled by three methods on three synthetic test suites
of 50,000 addresses each. All panels share one horizontal axis, and the shaded band marks the
release target of fewer than 20 wrong towns per 1,000. Depending on the suite, exact matching's
rate is [[ratio_lo]] to [[ratio_hi]] times R1's.

**Table 4.** Town-level results on the synthetic hold-out set, with 95% Wilson intervals. Wrong
towns are per 1,000 towns filled, the guess rate is the proportion of ambiguous addresses given a
town, and coverage is the proportion of identified towns filled correctly. The release targets
require fewer than 20 wrong towns per 1,000 and a guess rate below 2% at the upper bound, and
coverage above 70% at the lower bound.

| Suite | Method | Wrong towns per 1,000 | Guess rate | Coverage |
|---|---|---|---|---|
[[table4]]

Measured against the release targets of Section 4.5, R1 met all three in every suite (Table 4).
In the realistic suite its
town-clustered upper bound for the false-fill rate, [[clustered_high]] per 1,000, is close to the
Wilson bound of [[wilson_high]], because each town accounts for at most a few of its errors.

### 7.2 Sources of error in exact matching

Most of the wrong towns that exact matching assigned came from a single kind of name confusion,
in which an address ends with a province whose name is also a town's, as in `BALAGTAS, BULACAN`,
and the method reads the province as the town. In the realistic suite this confusion produced
[[province_town]] of the [[b0_wrong]] wrong towns ([[province_town_share]]; Figure 4), and towns
named after another province contributed a further [[other_prov_share]]. The corrected exact
match targets the first confusion with one added rule and removes about three
quarters of the errors in Figure 3. Its rule applies when another town of the same province is
also written, which leaves [[b0p_province_town]] province-as-town errors in addresses that write that one town alone; these, with the remaining confusions, are the cases that R1's evidence checks address.

<<code:fig04>>

**Figure 4.** Wrong towns assigned by exact matching on the realistic suite, by the kind of name
confusion that produced them. Bar length gives the number of wrong towns, and the percentage in
parentheses gives each kind's share of the total. The red bar marks the dominant kind, a province
name read as a town.

### 7.3 Coverage and error considered jointly

A resolver can avoid wrong towns trivially by leaving every field blank, so the false-fill rate must be read
with coverage (Figure 5). In the realistic suite, R1 filled [[r1_cov_real]] of the towns
identified by the text, against [[b0_cov_real]] for exact matching and [[b0p_cov_real]] for its
corrected form. R1 thus combined the lowest error rate of the three methods with the highest
coverage, and it alone met the error and coverage targets in all three suites.

<<code:fig05>>

**Figure 5.** Coverage against wrong towns per 1,000 towns filled, with one marker for each method
and test suite; marker shape identifies the suite. The horizontal axis is logarithmic, better
methods lie toward the upper left, and the shaded region meets the error and coverage targets.

### 7.4 Conditions under which R1 loses coverage

When damage made an address harder to read, R1's coverage fell by at most [[drop_hi]] percentage
points, and the towns it lost were left blank. Figure 6 covers the [[n_kinds]] kinds of damage,
defined in Table 5, that occur in at least 200 addresses whose town the text identifies, and
compares R1's coverage on each with its coverage of [[base_cov]] on undamaged addresses. Three kinds reduced coverage by [[drop_lo]] to [[drop_hi]] percentage points:
[[drop_kinds]].
[[drop_wrong]] Addresses with [[gain_kinds]] were covered more often than undamaged ones, by up
to [[drop_gain]] percentage points, for reasons this study leaves unexamined. Damage that removes
or misspells the town turns its label into *either* or *abstain*, so Section 7.5 examines that
damage through R1's errors.

<<code:fig06>>

**Figure 6.** Change in R1's coverage, in percentage points, for addresses with each kind of
damage, relative to undamaged addresses (realistic suite). Points left of the vertical
line show lower coverage, and the blue point marks the largest reduction. An address with several
kinds of damage counts in each corresponding row.

**Table 5.** Kinds of damage introduced by the generator, as named in Figures 6 and 7.

| Kind of damage | What the generator writes |
|---|---|
| Town written twice | The town name appears twice, as in `LIPA CITY, LIPA, BATANGAS` |
| Province left out | The province is omitted |
| Typo in the barangay | One or two letters of the barangay name are incorrect |
| Typo in the town | One or two letters of the town name are incorrect |
| Town left out | The town is omitted, leaving a barangay, ZIP code or province |
| ZIP of another town | The ZIP code belongs to a neighboring town |
| An old address in the same cell | A previous address follows the current one |
| Doubled name spelled two ways | A name such as Lapu-Lapu written as `LAPU LAPU` or `LAPULAPU` |
| STA. or STO. for Santa, Santo | The saint's title is abbreviated |
| Roman numeral as digits | `II` is written as `2` |
| City short form (QC, GENSAN) | A common short form replaces the city name |
| Undamaged | The address as composed, with variation in formatting |

### 7.5 Sources of R1's remaining errors

The few wrong towns that R1 did assign concentrated in addresses that omitted the town or carried
another town's ZIP code. Of the [[r1_wrong]] wrong towns among [[r1_filled]] filled in the
realistic suite,
[[either]] occurred in addresses with at least one of these two kinds of damage (Figure 7), where
R1 had to infer the town from a barangay or a ZIP code. Table 6 classifies the same errors by the
evidence R1 stored. Fills with the evidence "town written" were wrong [[named_rate]] times per
1,000, and fills with the evidence "ZIP code only" [[zip_rate]] times per 1,000 ([[zip_wrong]] of
[[zip_filled]]). The second rate largely reflects the test data: the generator gives 1.3% of the
ZIP codes it writes to another town, the proportion measured in the PhilHealth entries, and a fill
based on a ZIP code alone can be at most as accurate as the ZIP code.

<<code:fig07>>

**Figure 7.** R1's wrong towns on the realistic suite, by the kind of damage in the address. An
address with two kinds of damage counts in both bars, so the bars sum to more than the total. The
red bars mark the two kinds discussed in Section 7.5.

**Table 6.** R1's town fills on the realistic suite by the evidence behind them, with 95% Wilson
intervals. The final column gives the action this report recommends for each kind of fill.

| Evidence | Towns filled | Wrong | Wrong per 1,000 | Recommended action |
|---|---|---|---|---|
[[table6]]

### 7.6 Results on real addresses

The synthetic results depend on how faithfully the generator reproduces real typing, and the
hand-checked addresses measure performance on real text directly. Gold set 1 comprises 200
Overture business addresses, sealed (Section 6.6) with R1's output from the code just before
release 1.0.0. On these addresses R1 assigned [[g1_wrong]] wrong towns among the [[g1_filled]] it
filled, the learned model [[m1g_wrong]] among [[m1g_filled]], fuzzy matching [[b1g_wrong]] among
[[b1g_filled]], the psgc parser [[b2g_wrong]] among [[b2g_filled]], and corrected exact matching
[[b0pg_wrong]] among [[b0pg_filled]] (Figure 8). Four of R1's five errors came from a defect, corrected before release 1.0.0, that read a leading
house number as a ZIP code. R1's unweighted rate is about [[g1_unweighted]]
wrong towns per 1,000. Weighted to the composition of the Overture source (Section 6.6), its point
estimate is [[g1_weighted]]; the stratified estimate, which also reflects the uncertainty in small
strata, is [[g1_median]], with a 95% interval of [[g1_low]] to [[g1_high]].

<<code:fig08>>

**Figure 8.** Wrong towns per 1,000 towns filled by five methods on the 200 hand-checked
addresses of gold set 1, with unweighted 95% Wilson intervals. Each label gives the rate per 1,000
and the underlying count, and the dashed line marks the target of 20 per 1,000. R1's rate is about
half the learned model's and a quarter or less of the other methods' rates; its interval overlaps
the learned model's and extends above the target. Weighted to the source, R1's point estimate is
about [[g1_weighted_k]] per 1,000 and its stratified estimate about [[g1_median_k]] per 1,000 (95%
interval, [[g1_low_k]] to [[g1_high_k]]).

Gold set 2, which comprises 400 further addresses sealed with the output of release 1.1.0,
enlarges the real sample, and on it R1 assigned [[g2_wrong]] wrong towns among [[g2_filled]]
filled, a weighted rate of [[g2_weighted]] and a stratified estimate of [[g2_median]] (95%
interval, [[g2_low]] to [[g2_high]]). Under this estimate, the probability that R1's true error
rate on such addresses exceeds 2% is about
[[g2_above]], so the present data leave the target on real addresses undecided. The
seal of gold set 2 covers R1's output alone, and the comparison methods remain to be scored on it.

R1's coverage of real addresses was low because business street lines usually omit the town,
which Overture records in a separate locality field (Figure 2), while R1 reads the typed street
line. Weighted to the source, R1 filled the correct town for [[g2_recall]] of the
addresses whose town is known and left the remainder blank or in the review column. The unweighted
share of addresses filled ([[g2_filled]] of [[g2_known]]) is much higher because the sample
deliberately over-represents addresses that R1 fills. An organization that holds a separate town
field should resolve the street line and the town field together;
`notebooks/01_check_your_dataset.ipynb` measures the gain for a given file.

### 7.7 Conditions under which the strict ZIP setting lowers cost

The *strict ZIP* setting replaces some fills with blanks, so its value depends on how often a
source's ZIP codes are wrong. Figure 9 measures this exchange on 20,000 synthetic addresses at
seven rates of wrong ZIP codes, evaluated with the cost model of Section 4.5. The setting blanks
the fills that rest on the ZIP code alone, with the province, town, Metro Manila designation and rare barangays all absent, about [[zero_cost]] per 20,000 addresses in the realistic suite. Up to 1.3% wrong ZIP
codes, the setting left the number of wrong towns unchanged, so its blanks raised the cost by
about [[zero_cost]] units, one per blank. At 3%, R1 assigned [[sweep3_wrong]] wrong towns with the setting off and [[sweep3_on]] with it on, and the saving about offset the blanks. From 5% onward the
setting removed more wrong towns ([[sweep5_off]] against [[sweep5_on]]) and lowered the total
cost. The break-even rate therefore lies between 1.3% and 3% wrong ZIP codes, and because it rests
on differences of a few wrong towns, its position within that range is uncertain. PhilHealth's
entries carry another town's ZIP code in 1.3% of cases (3 of 228; 95% interval, 0.4% to 3.8%). At
that rate the setting raises the total cost, so it is off by default and intended for sources
whose ZIP codes are known to be unreliable.

<<code:fig09>>

**Figure 9.** Change in total cost when the strict ZIP setting is enabled, as the proportion of
wrong ZIP codes grows (20,000 synthetic addresses per point; a wrong town costs 49 and a blank 1).
Points above zero mean the setting costs more than it saves, and the dashed line marks the rate
measured in PhilHealth's lists.

## 8 Reliability of the findings

Four features of the data and the study design could make the results in Section 7 look more
favorable than they are, and this section examines each. The first is dependence among addresses
from the same town, which share a name and may share errors. Section 7 therefore also reports
town-clustered bounds, and for R1 these lie close to the Wilson bounds because its errors are
spread across many towns.

The second is that an average error rate could hide a group of addresses on which R1 performs
poorly. Across the [[regions_n]] regions, every region stayed at or below [[worst_rate]] wrong towns per 1,000
([[worst_region]], [[worst_wrong]] of [[worst_filled]]). With at most [[max_region_wrong]] errors
in any region, this comparison can detect a large regional difference and little else.

The third is that the synthetic labels and the resolver share an author, so their blind spots may
coincide. Two checks address this. The blind human review (Section 4.2) indicates that the
oracle's labels agree with human judgment, and the gold sets indicate that R1 rarely assigns a
wrong town on real text; they also show that real addresses omit the town far more often than the
synthetic ones. Both PhilHealth halves were used to diagnose earlier errors, so figures measured on
them are optimistic, and the sealed gold sets are the least biased real-data measure available.

The fourth is that the hold-out run scored the exact-matching methods and R1 alone, so Table 7
compares R1 with four of the alternative methods on 20,000 synthetic addresses from development
seed 2.

**Table 7.** Wrong towns per 1,000 towns filled and coverage of each method on synthetic
development seed 2.

| Method | Realistic suite: wrong per 1,000 | Realistic suite: coverage | Adversarial suite: wrong per 1,000 | Adversarial suite: coverage |
|---|---|---|---|---|
[[table7]]

On these synthetic data, the learned model assigned fewer wrong towns than R1 in the realistic
suite and covered about ten percentage points fewer towns. On real addresses (Figure 8), its
proportion of wrong towns was higher than R1's, although the two intervals overlap. A plausible
explanation is that the model learned regularities of the generator that real typing lacks.
Because of this possible transfer gap, the rule-based resolver remains the default.

## 9 Discussion

### 9.1 Answer to the problem statement

For synthetic addresses the answer to the question in Section 1.2 is yes, since in all three test
suites R1 assigned fewer than two wrong towns per 1,000 towns filled, guessed on at most 0.5% of
ambiguous addresses, and filled 90% to 95% of the towns identified by the text.

For real addresses the question remains open, although on the 200 addresses of gold set 1 R1's
proportion of wrong towns was lower than that of every comparison method. The 600 addresses of
both gold sets are too few to show that R1's real error rate stays below 2%, and on real business
addresses, which usually omit the town, R1 filled about [[g2_recall]] of the towns.

### 9.2 Implications for organizations

The results suggest a division of labor between the resolver and human reviewers, in which an
organization adopting R1 codes the addresses that name their town automatically and directs
three kinds of output to reviewers: towns in the review column, fills that rest on a ZIP code
alone when the source's ZIP codes are doubtful, and blanks whose recorded reason is a missing town. Table 6 gives the expected error rate of each kind of fill, so review effort can
follow the risk.

Before relying on R1 for a new source, an organization should check a random sample of its own
fills by hand. A sample of 50 is a practical first check for gross problems: even with 50 correct fills out of 50, the 95% upper bound is 7.1%, and about 190 error-free fills are needed to show 98%
precision. `notebooks/01_check_your_dataset.ipynb` draws and scores such a sample.

### 9.3 Implications beyond address resolution

Beyond address resolution, the study suggests that labeling a benchmark by what the input
identifies makes abstention measurable, because under labels that record the true place a method
that guesses scores at least as well as one that abstains. A second general finding is that the
learned model's proportion of wrong towns was lower than R1's on synthetic data and higher on
real text, with overlapping intervals. Synthetic data may therefore suit testing a
method better than training it, until real labels confirm that the model transfers.

### 9.4 Threats to validity

The first threat is the assumed cost ratio, under which a wrong town costs as much as 49 blanks.
A lower cost would favor filling more fields, and Figure 9 shows how sensitive such choices are:
at the assumed ratio, the preferred strict ZIP setting changes from off to on between 1.3% and 3%
wrong ZIP codes.

The second threat concerns the synthetic generator, whose rates were measured on real entries
where possible and are recorded as assumptions elsewhere (`docs/NUMBERS.md`). Real business lines
omit the town more often than the generator does, so synthetic coverage overstates real coverage.

The third threat concerns the labels, because one person, the author, labeled the gold sets; the
labels were compared with a language-model rater that labeled the same addresses blind (Section
6.6) and with the PSGC. A second human labeler would strengthen them.

The fourth threat concerns the kinds of address, since the real sources consist of institutional
and business addresses, and addresses typed by customers are likely to be more irregular, with a
higher error rate and lower coverage.

### 9.5 Limitations

The resolver's scope and the available data impose four further limitations, the first of which
concerns the province field: the release targets cover the town field alone, and R1 assigned a
wrong province in
[[r1_prov_real]] of every 1,000 provinces filled in the realistic suite and [[r1_prov_adv]] in the
adversarial suite, where the town-clustered upper bound reaches [[r1_prov_adv_clustered]] per
1,000 (Appendix B, Section B.1). R1 resolves towns and barangays and leaves districts out, so a
district of Manila is assigned to the City of Manila and the districts of other cities are left
blank. Barangay accuracy has been measured on synthetic data alone, because the real sources keep the barangay inside the address text. Finally, the resolver reads one edition of the PSGC and holds that edition's boundaries alone, so an address that names a barangay with the town from which it was
transferred, as happened when barangays moved to the Special Geographic Area in 2024, resolves to
the former town.

## 10 Conclusion

On synthetic data, a rule-based resolver that fills a PSGC code when exactly one place is
consistent with the text assigned fewer than two wrong towns per 1,000 towns filled, a rate
[[ratio_lo]] to [[ratio_hi]] times lower than that of exact matching, while filling 90% to 95% of
the towns the text identifies. On the real business addresses of gold set 1, R1's proportion of
wrong towns was lower than that of the four alternative methods applied to them, including a
learned model. R1 filled few of these towns, because the typed lines usually omit the town, and
the real samples remain too small to confirm the 2% target. Most errors of simple matching arise
from one confusion, a province read as a town, and most of R1's remaining errors arise from
addresses that omit the town or carry another town's ZIP code. Such a resolver suits uses in which
a wrong code costs far more than a blank, and its stored evidence shows which kinds of fill to
accept and which to review.

## 11 Recommendations and future work

1. **Label a third sealed set of real addresses** from the strata in which R1 fills, until the
   interval for its real error rate lies entirely above or below the 2% target. Rules adopted
   after gold set 2 was scored need a new set for their validation, and the result will decide
   whether R1's fills on real data can be accepted as they stand.
2. **Reduce province errors and set a province target.** The province field's error rate is
   several times its town rate (Section 9.5), and the causes of these errors remain unexamined.
   One option to test is filling the province when the established town confirms it. The release
   targets should also cover the province field.
3. **Handle transferred barangays** by reading the PSGC's record of barangays moved between towns,
   so that an address written with the former town resolves correctly.
4. **Reproduce the town-omission pattern of real business lines in the generator,** so that
   synthetic coverage predicts real coverage more closely, and reconsider a learned model after
   that change.
5. **Add districts** wherever a public source records them, beginning with the cities that use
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

The notebook therefore runs from a clean clone with `uv sync --all-extras` followed by
`uv run python reports/build_main.py`. Regenerating the inputs requires the real sources, which
the project's commands download and verify by checksum, and the release command `make release`.
`docs/NUMBERS.md` lists every setting, seed and threshold with its source. The figures are written
to `figures/` as PNG images and as interactive HTML files. An earlier version of the regional
comparison in Section 8, in `reports/02_resolver_r1.ipynb`, counted correct guesses as wrong fills;
the counts in this report include wrong fills alone.

## Data availability and ethics

The synthetic benchmark, the hashed gold-set labels and every aggregate behind this report are in
the repository. The real addresses stay with their publishers: some entries contain personal
details typed into the address field, and redistribution would carry license obligations, such as
the share-alike terms of the Open Database License, that fall outside this repository's scope. The
project's commands download the data, verify them by checksum and keep them on the analyst's
computer, and lines containing telephone numbers, email addresses, links or personal names were
dropped at extraction, before anything was written to disk. The gold-set labels are published under a one-way hash of
each place's identifier, with the address text left out, so that other researchers can rebuild the items
from the same Overture release. Every input came from public sources or from the synthetic generator. The author
both labeled the gold sets and wrote the resolver, and Sections 8 and 9.4 discuss this potential
conflict and the checks applied to it. Any party applying the resolver to customer addresses needs
a lawful basis to process them under the Philippine Data Privacy Act of 2012 (Republic Act
No. 10173).

## References

Bachmann, M. (2024). *RapidFuzz* (Version 3) [Computer software].
https://github.com/rapidfuzz/RapidFuzz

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
Frequency formats. *Psychological Review, 102*(4), 684–704.
https://doi.org/10.1037/0033-295X.102.4.684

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
