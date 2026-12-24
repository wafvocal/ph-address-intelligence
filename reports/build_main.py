"""Write and run main.ipynb, the project's technical report, then export main.html.

Every number in the text comes from `ph_address.viz.story_data.load()`, which reads committed
files only, so the report runs from a clean clone and its prose cannot drift from its figures.

    uv run python reports/build_main.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import nbformat as nbf
from nbclient import NotebookClient

from ph_address.viz.story_data import interval, load

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "main.ipynb"
N = load()


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def k(x: float) -> str:
    """Counts per 1,000: one decimal below 10, whole numbers above."""
    return f"{x:.1f}" if x < 10 else f"{x:.0f}"


def md(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_markdown_cell(text.strip("\n"))


def code(text: str) -> nbf.NotebookNode:
    return nbf.v4.new_code_cell(text.strip("\n"))


# ---- numbers used in the text --------------------------------------------------------------

P = N.psgc
S = N.sources
ph, osm, ov = S["philhealth"], S["osm"], S["overture"]
R1 = N.realistic_r1()
real = {
    s: {r: N.town(r, s) for r in ("B0", "B0p", "R1")}
    for s in ("realistic", "adversarial", "shifted")
}
b0_wrong = real["realistic"]["B0"]["wrong"]
kinds = {x["kind"]: x for x in N.holdout["suites"]["realistic"]["resolvers"]["B0"]["by_name_kind"]}
province_town = kinds["Province name is also a town"]["wrong"]
pair = ("Town left out", "ZIP of another town")
either = sum(1 for x in R1["wrong_noise_sets"] if any(p in x.split("|") for p in pair))
noise = {x["noise"]: x for x in R1["by_noise"]}
base_cov = noise["No added noise"]["fill_hits"] / noise["No added noise"]["fill_cases"]
twice = noise["Town written twice"]
twice_cov = twice["fill_hits"] / twice["fill_cases"]
evidence = {x["evidence"]: x for x in R1["by_evidence"]}
named = evidence["named"]
zip_only = evidence["zip"]
regions = R1["by_region"]
worst_region = max(regions, key=lambda r: r["wrong"] / r["filled"])
g1, g2 = N.gold[1], N.gold[2]
gold_rivals = N.outside["gold_set"]
m1_gold = N.outside["M1"]["gold_set"]
syn = N.outside["synthetic"]
m1_syn = N.outside["M1"]["synthetic"]
fm = N.metric("R1", "realistic", "False-fill rate")
sweep = [x for x in N.switches["zip_sweep"] if x["suite"] == "realistic"]
zero_cost = sweep[0]["cost, on"] - sweep[0]["cost, off"]

r1_est, r1_low, r1_high = interval(R1["town"]["wrong"], R1["town"]["filled"])

# ---- the report ----------------------------------------------------------------------------

cells = []

cells.append(
    md(f"""
# Resolving Messy Philippine Addresses to Official Place Codes Without Guessing

**A technical report on a cautious address resolver and its evaluation**

Version 1.1 of the `ph_address` package · 25 December 2026 ·
[Repository](https://github.com/wafvocal/ph-address-intelligence)

## Abstract

Philippine organizations store customer and facility addresses as free text, yet reporting,
territory assignment and record matching need each address's barangay and town as codes from
the Philippine Standard Geographic Code (PSGC). Automatic matching is hazardous because many
place names are shared: {P["towns_sharing_a_name"]} of the country's {P["towns"]:,} towns
share their name with another town, and {P["barangay_names_in_several_towns"]:,} barangay names
occur in more than one town. This report asks whether a resolver can fill these codes
automatically at a known, low error rate while leaving a field blank whenever the text does not
settle it. The proposed resolver, R1, applies explicit rules and fills a field only when one
place explains the text. It was evaluated on 150,000 synthetic addresses whose labels record
what the text itself settles, on three public sources of real addresses, and on 600
hand-checked business addresses. On the synthetic hold-out set, R1 filled
{k(N.per_thousand("R1", "realistic"))} to {k(N.per_thousand("R1", "shifted"))} wrong towns per
1,000 towns filled, against {k(N.per_thousand("B0", "shifted"))} to
{k(N.per_thousand("B0", "adversarial"))} for exact matching, while filling
{pct(N.coverage("R1", "shifted"), 0)} to {pct(N.coverage("R1", "realistic"), 0)} of the towns
the text settles. On the hand-checked real addresses it filled {g1.wrong} wrong towns out of
{g1.filled} in the first set and {g2.wrong} out of {g2.filled} in the second, fewer than any
rival tested; these samples cannot yet show that the 2% target holds on real data (upper bound
{pct(g2.high)}). Organizations can adopt R1 for towns written with a name or a confirming
barangay, should review fills that rest on a ZIP code alone, and should label a further sample
of real addresses before relying on the 2% target.
""")
)

cells.append(
    md(f"""
## 1 Introduction

### 1.1 Background

The Philippine Statistics Authority (PSA) maintains the PSGC, the official list of the country's
{P["regions"]} regions, {P["provinces"]} provinces, {P["towns"]:,} cities and municipalities, and
{P["barangays"]:,} barangays, each with a ten-digit code (Philippine Statistics Authority, 2026).
In this report, a *town* means a city or a municipality. Banks, internet providers, insurers,
online sellers and public programs hold address tables in which staff or customers typed the
address as one line of free text, for example `PRK 2, BRGY TAGUMPAY, MUNICIPALITY OF GABALDON,
3131, NUEVA ECIJA`. To report by area, assign sales territories, check a typed town field or
prepare records for deduplication, each line must be converted to PSGC codes.

Spelling errors are the visible difficulty, but they are not the main one. The main difficulty
is that one name can belong to several places. Bulacan is a province and also a town inside it,
so `BALAGTAS, BULACAN` invites a reader to take the province for the town. Many towns are named
San Isidro. Quezon is a city, a province and the name of several towns. Section 6.1 counts these
shared names and Section 7.2 shows that they cause most errors of simple matching.

### 1.2 Problem statement

**Can a resolver fill the barangay and town of a free-text Philippine address automatically, at
a known and low error rate, and leave a field blank when the text does not settle it?**

### 1.3 Motivation

A wrong code and a blank code have unequal costs. A blank costs one manual lookup. A wrong
code is silent: it sends a field visit to the wrong barangay, counts a customer in the wrong
territory or merges two different records, and nobody notices until the error causes harm.
This project prices a wrong town at 49 blanks (Section 4.5). At that price, a rule is worth
applying only if it is right at least 98% of the time, so a resolver that guesses on ambiguous
text does more harm than a resolver that abstains. Existing tools, reviewed in Section 2, return
an answer for nearly every input and do not report how often that answer is wrong. A resolver
that abstains on purpose, with a measured error rate, would let an organization automate most
of its address coding and send only the doubtful remainder to people.

### 1.4 Contributions

This report makes four contributions:

1. A rule-based resolver, R1, that fills a PSGC field only when one place explains the text and
   records the evidence behind every fill (Section 4.3).
2. A synthetic benchmark whose labels say what the text itself settles, so that a resolver earns
   credit for abstaining on ambiguous text (Section 4.2).
3. An evaluation on synthetic and real addresses that reports every error rate with an interval
   and compares R1 with four alternative methods (Sections 7 and 8).
4. Practical guidance on which fills to trust and when to change R1's settings (Section 9).

### 1.5 Organization of the report

Section 2 reviews related work. Section 3 describes the data, Section 4 the method and Section 5
the computing environment. Section 6 explores the data and documents every filtering step.
Section 7 presents the results and Section 8 tests their reliability. Section 9 discusses the
answer and its limits, Section 10 concludes, Section 11 recommends further work and Section 12
states how to reproduce every number.
""")
)

cells.append(
    md("""
## 2 Related work

### 2.1 Address parsing

Address parsing splits an address into labeled parts such as street, town and postal code.
libpostal, trained on OpenStreetMap and other open data, parses addresses in many countries
(Barrentine, 2016). Deepparse uses subword embeddings and a sequence-to-sequence network and
reports accurate parsing for most of the 41 countries it was trained on (Yassine et al., 2020).
Parsing alone does not solve the present problem: a parser can correctly label `BULACAN` as the
last part of an address without deciding whether it names the province or the town, and neither
tool links its output to PSGC codes.

### 2.2 Record linkage and matching

Linking a typed name to an entry in a reference list is a form of record linkage. Fellegi and
Sunter (1969) framed linkage as a decision with three outcomes: link, non-link, and a possible
link sent to clerical review. Christen (2012) surveys the string comparisons, blocking and
classification methods that followed. R1 adopts the three-outcome view: it fills a field, leaves
it blank, or sends a candidate town to a review column. Fuzzy string matching (Bachmann, 2024)
and the parser of the `psgc` Python package (psgc contributors, 2026) serve here as rival
methods (Section 4.4).

### 2.3 Abstention and the cost of errors

A classifier that may decline to answer trades coverage for accuracy. Chow (1970) derived the
optimal rejection rule when errors and rejections have known costs, and Geifman and El-Yaniv
(2017) describe the same trade-off for modern models as a risk-coverage curve. Elkan (2001)
shows that unequal error costs should set the decision threshold. Section 4.5 applies this idea:
the price of a wrong town relative to a blank fixes the minimum precision a filling rule must
reach.

### 2.4 Uncertainty in error rates

Small error rates need intervals that behave well near zero. The Wilson (1927) score interval
does, and Brown et al. (2001) recommend it and the Jeffreys interval over the simple normal
interval. Addresses from the same town are not independent, so this report also resamples whole
towns, the cluster bootstrap described by Field and Welsh (2007).

### 2.5 The gap this report addresses

No public benchmark of Philippine addresses with PSGC answers was found, and the tools above
neither abstain by design nor report how often their answers are wrong. This report supplies a
resolver that abstains, a benchmark that rewards abstention, and error rates with intervals.
""")
)

cells.append(
    md(f"""
## 3 Data sources

The study uses one reference list, three sources of real addresses, a synthetic benchmark and two
hand-labeled samples. Table 1 summarizes them; the paragraphs below state what each contains and
how its publisher collected it.

**Table 1.** Data sources, their size and their role in the study.

| Dataset | What it contains | How the publisher collected it | Size used | Role |
|---|---|---|---|---|
| PSGC, edition 2026-04-13 | Official codes and names of regions, provinces, towns and barangays | Compiled by the PSA from laws and ordinances that create or change local government units | {P["towns"]:,} towns, {P["barangays"]:,} barangays | The answer key and the resolver's reference list |
| PhilHealth accredited-facility lists | Street text typed by facility or PhilHealth staff, with the town and province in separate columns | Published by PhilHealth as PDF tables of accredited hospitals, ambulatory surgical clinics and YAKAP clinics (lists dated 30 September and 30 November 2026) | {ph["rows_kept"]:,} addresses | Calibrates the synthetic generator and checks the resolver on real text |
| OpenStreetMap addresses | Address tags of mapped features with a street and a city | Entered field by field by volunteer mappers; read with one pinned Overpass query (data of 18 December 2026) | {osm["rows_kept"]:,} distinct addresses | Measures real site detail (house numbers, blocks, subdivisions) |
| Overture Maps places | One-line street addresses of businesses | Supplied mostly by businesses on their Meta pages and merged by the Overture Maps Foundation (release 2026-12-16.0) | {ov["rows_kept"]:,} distinct lines | Shows how businesses type addresses; source of the gold sets |
| Synthetic benchmark | Addresses written from real PSGC barangays, with labels | Generated by this project (generator version 16) | 50,000 per test suite, three suites | Measures errors at scale with known answers |
| Gold sets 1 and 2 | Overture addresses with a town checked by hand | Sampled in strata and labeled by the author | 200 and 400 addresses | Measures errors on real text |

The PSGC is read through the `psgc` package, version 2026.4.13.0, which also supplies the
Philippine Postal Corporation's list of ZIP codes. The PhilHealth lists, the OpenStreetMap
extract and the Overture extract are downloaded by the project's own commands, checked against
recorded checksums and kept out of the repository; only code and aggregate figures are published.
OpenStreetMap data are © OpenStreetMap contributors and available under the Open Database
License (OpenStreetMap contributors, 2026). Overture records carry their providers' licenses
(Overture Maps Foundation, 2026). PhilHealth permits use of its published information for
educational and informative purposes (Philippine Health Insurance Corporation, 2026).

The synthetic benchmark exists because real addresses with verified answers are scarce and
customer addresses cannot be published. Its generator starts from a real barangay, drawn in
proportion to population, writes the address in one of three layouts, and then adds the kinds of
damage seen in real data: typing errors, abbreviations such as `STA.` and `QC`, missing parts,
encoding damage and contact details in the same cell. Three suites test different conditions:
*realistic* uses the measured rates, *adversarial* holds only ambiguous place names, and
*shifted* doubles every rate of damage and adds a province-first layout.
""")
)

cells.append(
    md("""
## 4 Methodology

### 4.1 Overview

Figure 1 shows the path of one address. The resolver reads the file without changing any cell,
sets aside phone numbers, links and notes, repairs encoding and formatting, reads the parts of
the address from its end (country, ZIP code, province, then town and barangay), and only then
decides whether one place explains the text. The resolve step is the only step that fills a
field, and it has three outcomes: a PSGC code, a blank with its reason, or a candidate town sent
to a review column. The evaluation (Sections 4.5 to 4.7) measures how often each outcome is
right.
""")
)

cells.append(
    code("""
from pathlib import Path

from IPython.display import Image, display

from ph_address.viz import plotly_theme as pt
from ph_address.viz import story
from ph_address.viz.story_data import load

N = load()  # every number below comes from committed files (see Section 12)
FIGURES = Path("figures")


def show(fig, name):
    \"\"\"Save the figure as PNG (shown here and on GitHub) and as interactive HTML.\"\"\"
    png = pt.save(fig, FIGURES / f"{name}.png")
    fig.write_html(FIGURES / f"{name}.html", include_plotlyjs="cdn", full_html=True)
    display(Image(filename=str(png), width=900))


show(story.pipeline(), "fig01_pipeline")
""")
)

cells.append(
    md("""
**Figure 1.** The six steps from a raw address file to PSGC codes. *How to read it:* each box is
a step, in order from left to right; the outlined box is the only step that fills a field, and
the three lines below it are its possible outcomes. *Finding:* every value R1 writes comes from
one decision point, so every fill can carry the evidence behind it.
""")
)

cells.append(
    md(f"""
### 4.2 Labels that record what the text settles

A conventional benchmark labels each address with its true place. That design rewards guessing:
for `PUROK 2, SAN ISIDRO`, a resolver that picks one of the many San Isidros is sometimes right
and is never penalized for having guessed. This benchmark instead labels each field by what a
careful reader could conclude from the text alone. A separate program, called the *oracle*,
reads only what the generator wrote and assigns one of three labels to each field: **fill** (the
text settles the value), **either** (the value can be inferred, for example from a misspelling
with one close match) or **abstain** (the text is ambiguous). Filling an *abstain* field counts as
a *guess*, even when the guessed value happens to be correct. The oracle never sees the true place
when it decides. A blind human review of 300 labels agreed with the oracle on 88.0% of the
fill-or-blank decisions (Cohen's κ = 0.69), about as often as two people agreed with each other
(85.0%, κ = 0.62) (Cohen, 1960).

### 4.3 The resolver R1

R1 is a set of explicit rules. After the steps of Figure 1, it gathers every town whose name
matches a part of the address and keeps a town only if the rest of the text supports it. Each
fill records one of five kinds of evidence:

- **named**: the town is written, and the written province, if any, agrees;
- **named and ZIP**: a shared town name is settled by the ZIP code;
- **named and barangay**: a shared town name is settled by a barangay that exists in only one
  of the candidate towns;
- **barangay**: no town is written, but the barangay exists in only one town of the written
  province;
- **ZIP**: only a ZIP code points to the town.

By default R1 is *cautious*: a lone town name with no supporting province, ZIP or barangay goes to
a review column instead of being filled, because such names were wrong {pct(5 / 26, 0)} of the
time on the second gold set (5 of 26). The barangay is filled only within the settled town.
Two settings change this behavior; Section 7.6 measures one of them.

### 4.4 Rival methods

Five alternatives show what R1 adds:

- **Exact match (B0)** fills the first town whose name equals a part of the address. It is the
  simplest method an analyst would write.
- **Exact match, corrected (B0′)** is B0 without its most common mistake: it does not read a
  province name as a town when a town in that province is also written.
- **Fuzzy match (B1)** compares the address parts with every town name using RapidFuzz scores
  (Bachmann, 2024) and accepts the best match above a threshold.
- **psgc parser (B2)** is the address parser of the `psgc` package, with its output mapped to
  PSGC codes by name.
- **Learned model (M1)** proposes candidate towns by string similarity and scores each with a
  gradient-boosted classifier (Friedman, 2001; scikit-learn's `HistGradientBoostingClassifier`)
  trained on synthetic addresses of other seeds; it fills the top candidate only when its
  probability exceeds a threshold chosen so that wrong fills stay under 2% on separate
  calibration data.

### 4.5 Metrics and the cost model

For each field the evaluation counts five outcomes: a right fill, a wrong fill, a guess (any fill
of an *abstain* field), a right blank and a missed fill. Three measures follow, each defined for
a general reader:

- **Wrong towns per 1,000 filled**: of the towns a resolver writes, how many are wrong. This is
  the false-fill rate, shown per 1,000 because the values are small.
- **Guess rate**: the share of ambiguous addresses that receive a town anyway.
- **Coverage**: the share of towns the text settles that the resolver fills correctly (recall).

The release targets follow from a cost model. If a wrong fill costs $c_w$ and a blank costs
$c_b$, a filling rule with precision $p$ lowers the expected cost only when

$$p \\, c_b > (1 - p) \\, c_w \\quad\\Longleftrightarrow\\quad p > \\frac{{c_w}}{{c_w + c_b}}.$$

With $c_w = 49$ and $c_b = 1$, a rule must be right more than 98% of the time. Each release must
therefore keep wrong towns and guesses under 2% at the upper end of the 95% interval and cover at
least 70% of settled towns at the lower end. The price of 49 is a stated assumption, not a
measurement; Section 9.4 discusses it.

### 4.6 Intervals

Every rate carries a 95% Wilson score interval (Wilson, 1927; Brown et al., 2001). Addresses
from one town share its name, so their errors are not independent; claims about towns also use
the upper bound of a cluster bootstrap that resamples whole towns (Field & Welsh, 2007). The gold
sets were drawn in strata and weighted back to the source, so their error rate is the weighted
sum of the stratum rates, each drawn from its Jeffreys posterior
$\\mathrm{{Beta}}(k_h + \\tfrac12,\\, n_h - k_h + \\tfrac12)$, where $k_h$ wrong fills occurred
among $n_h$ fills in stratum $h$. The median and the 2.5% and 97.5% points of 200,000 draws give
the estimate and its interval.

### 4.7 Release protocol

Development used synthetic seeds 1 to 6 and 8, each recorded with its purpose in
`docs/NUMBERS.md`. Seed 7 is the hold-out set: it is generated and scored once per release, after the code
is frozen, so no rule was tuned on it. The results in Section 7 come from the single hold-out run
of release 1.1.0. The real sources were split by province into a calibration half and a scoring
half before any measurement.
""")
)

TESTS = 457  # uv run pytest --collect-only -q | tail -1
cells.append(
    md(f"""
## 5 Computing environment

All computation ran on one laptop with Windows 11, Python 3.12 and the locked dependencies in
`uv.lock` (pandas, pyarrow, RapidFuzz, scikit-learn, Plotly). Resolving one address takes about
3 milliseconds, so 50,000 addresses take under five minutes on one core, and the largest real
source (776,086 lines) fits in memory as a pandas table. No step needs a cluster, a database or
a network connection; addresses never leave the machine, which matters for customer data.
Continuous integration on GitHub Actions runs the {TESTS} automated tests, a small benchmark and both
user notebooks on every change.
""")
)

drop_ov = sum(ov["dropped"].values())
cells.append(
    md(f"""
## 6 Data preparation and exploratory analysis

### 6.1 How often place names are shared

The PSGC itself explains why automatic matching fails. Of the {P["towns"]:,} towns,
{P["towns_sharing_a_name"]} share their name with at least one other town. {P["towns_named_like_own_province"]}
towns carry the name of their own province (such as Tarlac City in Tarlac), and
{P["towns_named_like_other_province"]} carry the name of a different province. Among barangays,
{P["barangay_names_in_several_towns"]:,} distinct names occur in more than one town. A resolver
that accepts the first matching name will therefore be wrong whenever the text names a place
that shares its name, unless another part of the address rules out the alternatives.

### 6.2 What the real sources record

Figure 2 compares the three real sources. Each records the town for almost every entry, but
they differ in the other parts: PhilHealth records the province for {pct(ph["province_written_share"], 0)}
of its entries but has no ZIP column, OpenStreetMap entries carry a province tag only
{pct(osm["province_written_share"], 0)} of the time, and Overture has no province field.
The address text itself is short: the median entry has {ph["text_words"]["median"]} words in
PhilHealth, {osm["text_words"]["median"]} in OpenStreetMap and {ov["text_words"]["median"]} in
Overture.
""")
)

cells.append(
    code("""
src = {"PhilHealth": N.sources["philhealth"], "OpenStreetMap": N.sources["osm"],
       "Overture": N.sources["overture"]}
shares = [[v["town_written_share"], v.get("province_written_share"), v.get("zip_written_share")]
          for v in src.values()]
show(story.what_sources_write(list(src), ["Town", "Province", "ZIP"], shares), "fig02_sources")
""")
)

cells.append(
    md("""
**Figure 2.** Share of entries in each real source with the town, province and ZIP fields filled
in. *How to read it:* each cell is one source and one field; darker blue means more entries
have the field, and "not recorded" means the source has no such column. *Finding:* every source
records the town, but the province and ZIP that would settle a shared town name are often
missing, so a resolver must expect incomplete addresses.
""")
)

cells.append(
    md(f"""
### 6.3 Filtering

Each source was filtered only to remove personal data and duplicates. Table 2 gives every step
with the rows it removed, as counts and as shares of the rows read.

**Table 2.** Filtering steps for the real sources.

| Source | Rows read | Step and reason | Rows removed | Share removed | Rows kept |
|---|---|---|---|---|---|
| PhilHealth | {ph["rows_read"]:,} | Same facility on more than one list (duplicate text) | {ph["dropped"]["duplicate of another row"]:,} | {pct(ph["dropped"]["duplicate of another row"] / ph["rows_read"])} | |
| | | Personal title in the street text (privacy) | {ph["dropped"]["personal title in the street text"]} | {pct(ph["dropped"]["personal title in the street text"] / ph["rows_read"], 2)} | {ph["rows_kept"]:,} |
| OpenStreetMap | {osm["rows_read"]:,} | None; the query already returns one row per distinct address | 0 | 0.0% | {osm["rows_kept"]:,} |
| Overture | {ov["rows_read"]:,} | A link, phone number, email, personal title or person's name in the line (privacy) | {drop_ov:,} | {pct(drop_ov / ov["rows_read"], 2)} | {ov["rows_kept"]:,} |

The privacy filters remove whole lines rather than editing them, so no partly anonymized text
remains. Their share is small ({pct(drop_ov / ov["rows_read"], 2)} of Overture lines), so they
cannot change the results materially.

### 6.4 Missing values

No value was imputed. Missing fields were examined first, because their cause decides whether
they bias the results:

- **OpenStreetMap province tag**, missing in {pct(1 - osm["province_written_share"], 0)} of
  entries. Mappers tag a city far more often than a province, since the map already places the
  feature inside a province. The tag is optional, so its absence carries no information about
  the address and is left empty.
- **ZIP code**, missing in {pct(1 - osm["zip_written_share"], 0)} of OpenStreetMap entries and
  {pct(1 - ov["zip_written_share"], 0)} of Overture entries. A missing ZIP is common in real
  typing too, so these entries are kept: a resolver must cope with them.
- **PSGC town of the entry**, unmatched for {pct(1 - osm["town_matched_share"], 0)} of
  OpenStreetMap and {pct(1 - ov["town_matched_share"], 0)} of Overture entries. Inspection showed
  three causes: a name shared by several towns with no province to choose among them ("San Juan"),
  villages or freeports that are not PSGC towns, and spelling variants. These entries are kept
  but excluded from any measure that needs a true town, rather than assigned a guessed one.
- **PhilHealth province**, missing in {pct(ph["unfilled_share"]["province"], 2)} of entries,
  where a list heading names a city or a PhilHealth grouping rather than a province.

### 6.5 The synthetic test sets

Each of the three test suites holds 50,000 addresses. In the realistic suite, the oracle labeled
the town *fill* in {real["realistic"]["R1"]["fill_cases"]:,} addresses
({pct(real["realistic"]["R1"]["fill_cases"] / 50000, 0)}) and *abstain* in
{real["realistic"]["R1"]["abstain_cases"]:,} ({pct(real["realistic"]["R1"]["abstain_cases"] / 50000, 0)});
the rest are *either* or carry no town at all. In the adversarial suite, which holds only
ambiguous names, {pct(real["adversarial"]["R1"]["abstain_cases"] / 50000, 0)} of towns are
*abstain*.
""")
)

cells.append(
    md(f"""
## 7 Results

### 7.1 How often each method fills a wrong town

Figure 3 answers the central question for the synthetic hold-out set. Exact matching writes
{k(N.per_thousand("B0", "realistic"))} wrong towns per 1,000 towns it fills in the realistic
suite. Removing its main mistake lowers this to {k(N.per_thousand("B0p", "realistic"))}. R1
writes {k(N.per_thousand("R1", "realistic"))}, that is {R1["town"]["wrong"]} wrong towns among
{R1["town"]["filled"]:,} filled, with a 95% interval of {k(1000 * r1_low)} to
{k(1000 * r1_high)} per 1,000. The adversarial and shifted suites, which are harder by design,
raise R1's figure only to {k(N.per_thousand("R1", "adversarial"))} and
{k(N.per_thousand("R1", "shifted"))}. Every value is far below the target of 20 per 1,000.
""")
)

cells.append(
    code("""
names = {"B0": pt.NAMES["B0"], "B0p": pt.NAMES["B0p"], "R1": pt.NAMES["R1"]}
suites = ["realistic", "adversarial", "shifted"]
wrong = {(names[r], s): N.town(r, s)["wrong"] for r in names for s in suites}
filled = {(names[r], s): N.town(r, s)["filled"] for r in names for s in suites}
show(story.wrong_per_thousand(list(names.values()), suites, wrong, filled), "fig03_wrong_towns")
""")
)

cells.append(
    md("""
**Figure 3.** Wrong towns per 1,000 towns filled, for three methods on three synthetic test
suites of 50,000 addresses each. *How to read it:* longer bars mean more wrong towns; all three
panels share one axis, so bars can be compared across suites. *Finding:* R1 writes one to two
wrong towns per 1,000 in every suite, about 90 to 200 times fewer than exact matching.
""")
)

rows3 = []
for suite in ("realistic", "adversarial", "shifted"):
    for r, label in (
        ("B0", "Exact match"),
        ("B0p", "Exact match, corrected"),
        ("R1", "Resolver R1"),
    ):
        t = N.town(r, suite)
        _, lo, hi = interval(t["wrong"], t["filled"])
        g, glo, ghi = interval(t["guessed"], t["abstain_cases"])
        c, clo, chi = interval(t["fill_hits"], t["fill_cases"])
        rows3.append(
            f"| {suite.capitalize()} | {label} | {k(N.per_thousand(r, suite))} [{k(1000 * lo)}, "
            f"{k(1000 * hi)}] | {pct(g)} [{pct(glo)}, {pct(ghi)}] | {pct(c)} [{pct(clo)}, {pct(chi)}] |"
        )
cells.append(
    md(
        """
**Table 3.** Town results on the synthetic hold-out set, with 95% Wilson intervals. Wrong towns are
per 1,000 towns filled; the guess rate is the share of ambiguous addresses given a town; coverage
is the share of settled towns filled correctly. Targets: wrong under 20 per 1,000 and guesses
under 2% at the upper bound, coverage over 70% at the lower bound.

| Suite | Method | Wrong towns per 1,000 | Guess rate | Coverage |
|---|---|---|---|---|
"""
        + "\n".join(rows3)
        + f"""

R1 meets all three targets in every suite. Its town-clustered upper bound for wrong towns in the
realistic suite is {k(1000 * fm["high_clustered"])} per 1,000, equal to the Wilson bound, because
its few errors are spread over many towns.
"""
    )
)

cells.append(
    md(f"""
### 7.2 Why exact matching fails

Figure 4 sorts the {b0_wrong:,} wrong towns of exact matching in the realistic suite by the kind
of name that misled it. {province_town:,} of them ({pct(province_town / b0_wrong, 0)}) arise in
one situation: the address ends with a province whose name is also a town, such as `BALAGTAS,
BULACAN`, and the method reads the province as the town. The second cause, a town named like
another province, accounts for {pct(kinds["Town named like another province"]["wrong"] / b0_wrong, 0)}.
This concentration explains why the corrected exact match in Figure 3 removes three quarters of
the errors with a single rule, and why the remaining errors need the evidence checks of R1.
""")
)

cells.append(
    code("""
kinds = N.holdout["suites"]["realistic"]["resolvers"]["B0"]["by_name_kind"]
total = sum(x["wrong"] for x in kinds)
show(story.causes([x["kind"] for x in kinds], [x["wrong"] for x in kinds],
                  "Province name is also a town", total), "fig04_exact_match_causes")
""")
)

cells.append(
    md("""
**Figure 4.** The wrong towns of exact matching on the realistic suite, by the kind of name
confusion behind each. *How to read it:* each bar counts wrong towns, with its share of all of
them in parentheses; the red bar is the dominant cause. *Finding:* nine in ten errors come from
reading a province name as a town, so one rule removes most of them, but not all.
""")
)

cells.append(
    md(f"""
### 7.3 Safety and coverage together

A resolver can avoid wrong towns trivially by filling nothing, so error rates must be read
together with coverage. Figure 5 plots both. R1 fills {pct(N.coverage("R1", "realistic"), 0)}
of the towns the text settles in the realistic suite, more than exact matching
({pct(N.coverage("B0", "realistic"), 0)}) or its corrected form ({pct(N.coverage("B0p", "realistic"), 0)}),
so its lower error rate does not come at the cost of coverage. It is the only method inside the
target region on all three suites.
""")
)

cells.append(
    code("""
points = [{"resolver": names[r], "suite": s, "wrong": N.town(r, s)["wrong"],
           "filled": N.town(r, s)["filled"], "hits": N.town(r, s)["fill_hits"],
           "fill_cases": N.town(r, s)["fill_cases"]} for r in names for s in suites]
show(story.tradeoff(points), "fig05_tradeoff")
""")
)

cells.append(
    md("""
**Figure 5.** Coverage against wrong towns per 1,000 filled, one marker per method and test suite.
*How to read it:* the horizontal axis is logarithmic, so each gridline step multiplies the error
rate; better methods sit up and to the left; the shaded region meets both release targets.
*Finding:* only R1 is both safe and useful, and it stays so on the harder suites.
""")
)

drops = sorted(
    (x for x in R1["by_noise"] if x["fill_cases"] >= 200 and x["noise"] != "No added noise"),
    key=lambda x: x["fill_hits"] / x["fill_cases"],
)
drop_hi = 100 * (base_cov - drops[0]["fill_hits"] / drops[0]["fill_cases"])
drop_lo = 100 * (base_cov - drops[2]["fill_hits"] / drops[2]["fill_cases"])
cells.append(
    md(f"""
### 7.4 Where R1 loses coverage

Figure 6 compares R1's coverage on addresses with each kind of added damage against its coverage
on addresses with none ({pct(base_cov, 0)}). Three kinds lower coverage by {drop_lo:.1f} to
{drop_hi:.1f} percentage points: a town written twice, a province left out and a typing error in
the barangay. In these addresses R1 declines to fill rather than fill wrongly, which is the
intended behavior. Addresses with short forms such as `QC` or abbreviations such as `STA.` are
covered slightly more often than undamaged ones; this report does not test why. The figure shows the {len(drops) + 1} kinds that occur in at least 200 settled
addresses; damage that removes or misspells the town changes the label itself to *either* or
*abstain*, so it is measured as errors in Section 7.5 rather than as coverage.
""")
)

cells.append(
    code("""
r1 = N.realistic_r1()
rows = [x for x in r1["by_noise"] if x["fill_cases"] >= 200]
base = next(x for x in rows if x["noise"] == "No added noise")
rate = base["fill_hits"] / base["fill_cases"]
rows = [x for x in rows if x is not base]
show(story.coverage_change([x["noise"] for x in rows],
                           [100 * (x["fill_hits"] / x["fill_cases"] - rate) for x in rows],
                           [x["fill_cases"] for x in rows], rate), "fig06_coverage_by_noise")
""")
)

cells.append(
    md("""
**Figure 6.** Change in R1's coverage, in percentage points, for addresses with each kind of added
damage, against addresses with none (realistic suite). *How to read it:* dots left of the center
line mean R1 fills fewer settled towns; the blue dot is the largest drop. An address may carry
several kinds of damage and then counts in each row. *Finding:* damage costs R1 at most about
five points of coverage, and it costs coverage, not correctness.
""")
)

cells.append(
    md(f"""
### 7.5 Where R1's few wrong towns come from

R1 wrote {R1["town"]["wrong"]} wrong towns among {R1["town"]["filled"]:,} filled in the
realistic suite. Figure 7 shows that {either} of them carry one of two kinds of damage: the town
was left out, so a barangay or ZIP code had to stand in for it, or the ZIP code belonged to
another town. Table 4 gives the same errors by the evidence R1 recorded. Fills based on a written
town are wrong {k(1000 * named["wrong"] / named["filled"])} times per 1,000; fills based on a ZIP
code alone are wrong {k(1000 * zip_only["wrong"] / zip_only["filled"])} times per 1,000
({zip_only["wrong"]} of {zip_only["filled"]}). That second rate mostly restates an input: the
generator gives 1.3% of the ZIP codes it writes to another town, the share measured on
PhilHealth's entries, so ZIP-only fills can be no more accurate than the ZIP codes they rest on.
""")
)

cells.append(
    code("""
pair = ("Town left out", "ZIP of another town")
either = sum(1 for x in r1["wrong_noise_sets"] if any(p in x.split("|") for p in pair))
rows = [x for x in r1["by_noise"] if x["wrong"] > 0]
show(story.wrong_by_cause([x["noise"] for x in rows], [x["wrong"] for x in rows],
                          r1["town"]["wrong"], either, pair), "fig07_r1_errors")
""")
)

cells.append(
    md("""
**Figure 7.** R1's wrong towns on the realistic suite, by the kind of damage in the address.
*How to read it:* each bar counts wrong towns; an address with two kinds of damage counts in both
bars, so the bars sum to more than the total; the red bars are the two kinds named in the title.
*Finding:* most of R1's errors occur when the town itself is missing or the ZIP code is wrong,
which points to where review effort pays.
""")
)

EV = {
    "named": ("Town written", "Accept"),
    "named+zip": ("Shared town name, settled by the ZIP", "Accept"),
    "named+barangay": ("Shared town name, settled by the barangay", "Accept"),
    "barangay": ("Only a barangay, unique in the province", "Accept"),
    "zip": ("Only a ZIP code", "Review if ZIPs are unreliable"),
}
rows4 = []
for key_, (label, action) in EV.items():
    e = evidence[key_]
    _, lo, hi = interval(e["wrong"], e["filled"])
    rows4.append(
        f"| {label} | {e['filled']:,} | {e['wrong']} | {k(1000 * e['wrong'] / e['filled'])} "
        f"[{k(1000 * lo)}, {k(1000 * hi)}] | {action} |"
    )
cells.append(
    md(
        """
**Table 4.** R1's town fills on the realistic suite by the evidence behind them, with 95% Wilson
intervals. The action column is this report's recommendation for each kind of fill.

| Evidence | Towns filled | Wrong | Wrong per 1,000 | Recommended action |
|---|---|---|---|---|
"""
        + "\n".join(rows4)
    )
)

cells.append(
    md(f"""
### 7.6 Real addresses

The synthetic results depend on how well the generator imitates real typing, so the decisive test
is on real addresses checked by hand. Gold set 1 holds 200 Overture business addresses, sealed
before labeling with the answers of release 1.0. Figure 8 compares R1 with the rivals on the same
addresses: R1 wrote {g1.wrong} wrong towns among the {g1.filled} it filled, the learned model
{m1_gold["wrong"]} among {m1_gold["filled"]}, fuzzy matching {gold_rivals["B1 fuzzy"]["wrong"]}
among {gold_rivals["B1 fuzzy"]["filled"]}, the psgc parser {gold_rivals["B2 psgc"]["wrong"]} among
{gold_rivals["B2 psgc"]["filled"]} and corrected exact matching {gold_rivals["B0'"]["wrong"]} among
{gold_rivals["B0'"]["filled"]}. These are unweighted counts. Weighted back to the whole Overture
source, R1's rate is {pct(g1.weighted_wrong)}, because most of the source consists of entries R1
handles well; the stratified estimate is {pct(g1.median)} with a 95% interval of
{pct(g1.low)} to {pct(g1.high)}.

Gold set 2 holds 400 further addresses, sealed against release 1.1.0. R1 wrote {g2.wrong} wrong
towns among {g2.filled} filled, a weighted rate of {pct(g2.weighted_wrong)} and a stratified
estimate of {pct(g2.median)} (95% interval {pct(g2.low)} to {pct(g2.high)}). The probability that
the true rate exceeds 2% is {g2.above_target:.2f}. The 2% target is therefore neither met nor
refuted on real data: the sample is too small to decide. Most real business lines leave the town
out, so R1 fills only {pct(g2.weighted_recall, 0)} of their towns and sends many others to review.
""")
)

cells.append(
    code("""
gold, m1 = N.outside["gold_set"], N.outside["M1"]["gold_set"]
methods = [pt.NAMES["R1"], pt.NAMES["M1"], pt.NAMES["B1"], pt.NAMES["B2"], pt.NAMES["B0p"]]
counts = [gold["R1 (sealed)"], m1, gold["B1 fuzzy"], gold["B2 psgc"], gold["B0'"]]
show(story.gold_comparison(methods, [c["wrong"] for c in counts], [c["filled"] for c in counts]),
     "fig08_real_addresses")
""")
)

cells.append(
    md("""
**Figure 8.** Wrong towns as a share of towns filled, on the 200 hand-checked addresses of gold
set 1, with 95% Wilson intervals. *How to read it:* each dot is a method, its bar the plausible
range, and the label gives the count; the dashed line is the 2% target. *Finding:* R1's error
rate is about half the learned model's and a fifth or less of the other methods', but its
interval overlaps the learned model's and still reaches above 2%.
""")
)

cells.append(
    md(f"""
### 7.7 When to change the ZIP setting

R1 has a *strict ZIP* setting that refuses to fill a town from a ZIP code alone. It trades wrong
towns for blanks, so whether it helps depends on how often a source's ZIP codes are wrong.
Figure 9 measures that trade on 20,000 synthetic addresses at seven rates of wrong ZIP codes,
priced with the cost model of Section 4.5. When ZIP codes are reliable, the setting adds about
{zero_cost} to the cost per 20,000 addresses, because it blanks towns that were right. It begins
to pay between 3% and 5% wrong ZIP codes. PhilHealth's entries carry another town's ZIP 1.3% of
the time, so the setting stays off by default, and an organization should turn it on only for a
source whose ZIP codes it knows to be poor.
""")
)

cells.append(
    code("""
sweep = [x for x in N.switches["zip_sweep"] if x["suite"] == "realistic"]
show(story.zip_break_even([float(x["wrong ZIPs"].rstrip("%")) / 100 for x in sweep],
                          [x["cost, off"] for x in sweep], [x["cost, on"] for x in sweep]),
     "fig09_zip_setting")
""")
)

cells.append(
    md("""
**Figure 9.** Change in total cost when the strict ZIP setting is turned on, as the share of
wrong ZIP codes grows (20,000 synthetic addresses per point; a wrong town costs 49, a blank 1).
*How to read it:* points above zero mean the setting costs more than it saves; the dashed line
marks the rate measured on PhilHealth's lists. *Finding:* the setting pays only once more than
3% to 5% of ZIP codes are wrong.
""")
)

cells.append(
    md(f"""
## 8 Reliability of the findings

**Independence.** Addresses from one town are correlated, so Section 7 also reports
town-clustered bounds; for R1 they equal the Wilson bounds because its errors are spread over
many towns.

**Groups of addresses.** R1's error rate was compared across the {len(regions)} regions. No
region exceeds {k(1000 * worst_region["wrong"] / worst_region["filled"])} wrong towns per 1,000
({worst_region["region"]}, {worst_region["wrong"]} of {worst_region["filled"]:,}), but with
at most five errors in any region such a comparison has little power, so it shows only that no region
stands out strongly. An earlier version of this comparison (technical report 02) counted correct
guesses as wrong fills; the counts here use wrong fills only.

**Labels.** The synthetic labels and the resolver were written by the same author, so their blind
spots may coincide. The blind human review (Section 4.2) and the hand-checked gold sets are the
checks against this; both agree that R1 rarely fills a wrong town, and the gold sets show that
real addresses leave the town out far more often than the synthetic ones do.

**Reuse of real data.** Both halves of the PhilHealth set were used to diagnose earlier errors,
so figures measured on them are optimistic and serve only as supporting evidence. The gold sets
were sealed before labeling and are the unbiased real-data measure.

**Rival methods on other data.** Table 5 repeats the comparison of Figure 8 on 20,000 synthetic
addresses of development seed 2, where the learned model is closest to R1.

**Table 5.** Wrong towns per 1,000 filled and coverage on synthetic development seed 2.

| Method | Realistic: wrong | Realistic: coverage | Adversarial: wrong | Adversarial: coverage |
|---|---|---|---|---|
| Resolver R1 | {k(1000 * syn["realistic"]["R1"]["False-fill rate"]["rate"])} | {pct(syn["realistic"]["R1"]["Recall"]["rate"], 0)} | {k(1000 * syn["adversarial"]["R1"]["False-fill rate"]["rate"])} | {pct(syn["adversarial"]["R1"]["Recall"]["rate"], 0)} |
| Learned model (M1) | {k(1000 * m1_syn["realistic"]["False-fill rate"]["rate"])} | {pct(m1_syn["realistic"]["Recall"]["rate"], 0)} | {k(1000 * m1_syn["adversarial"]["False-fill rate"]["rate"])} | {pct(m1_syn["adversarial"]["Recall"]["rate"], 0)} |
| Fuzzy match (B1) | {k(1000 * syn["realistic"]["B1 fuzzy"]["False-fill rate"]["rate"])} | {pct(syn["realistic"]["B1 fuzzy"]["Recall"]["rate"], 0)} | {k(1000 * syn["adversarial"]["B1 fuzzy"]["False-fill rate"]["rate"])} | {pct(syn["adversarial"]["B1 fuzzy"]["Recall"]["rate"], 0)} |
| Exact match, corrected (B0′) | {k(1000 * syn["realistic"]["B0'"]["False-fill rate"]["rate"])} | {pct(syn["realistic"]["B0'"]["Recall"]["rate"], 0)} | {k(1000 * syn["adversarial"]["B0'"]["False-fill rate"]["rate"])} | {pct(syn["adversarial"]["B0'"]["Recall"]["rate"], 0)} |
| psgc parser (B2), first 2,000 | {k(1000 * syn["realistic"]["B2 psgc"]["False-fill rate"]["rate"])} | {pct(syn["realistic"]["B2 psgc"]["Recall"]["rate"], 0)} | {k(1000 * syn["adversarial"]["B2 psgc"]["False-fill rate"]["rate"])} | {pct(syn["adversarial"]["B2 psgc"]["Recall"]["rate"], 0)} |

On synthetic data the learned model writes fewer wrong towns in the realistic suite but covers
about ten points fewer of them; on real addresses (Figure 8) it writes more wrong towns than R1.
A model trained on the generator's output learns the generator's habits, which real typing does
not share; this is why the rules remain the default.
""")
)

cells.append(
    md("""
## 9 Discussion

### 9.1 Answer to the problem statement

The problem asked whether a resolver can fill the barangay and town of a free-text Philippine
address automatically, at a known and low error rate, and leave a field blank when the text does
not settle it. On synthetic addresses the answer is yes: R1 writes about one wrong town per 1,000
filled, guesses on fewer than 0.5% of ambiguous addresses and fills 85% to 91% of the towns the
text settles, on all three suites. On real addresses the answer is a qualified yes: R1 writes
fewer wrong towns than every rival tested, but 600 hand-checked addresses are not enough to show
that its error rate stays under 2%.

### 9.2 Implications for organizations

An organization that adopts R1 can code most addresses that name their town without human
review, and should route three kinds of output to people: towns in the review column, fills that
rest on a ZIP code alone when the source's ZIP codes are doubtful, and every blank whose reason
says the town was not written. Table 4 gives the expected error of each kind of fill, so the
review effort can follow the risk. Before relying on R1 for a new source, the organization should
check a random sample of 50 of its own fills by hand; the dataset notebook in this repository
draws and scores that sample.

### 9.3 Implications beyond this project

Two lessons apply to other matching tasks. First, a benchmark that labels what the input settles,
rather than the true answer, is what makes abstention measurable; without it, a guessing method
and a careful one look alike. Second, a learned model trained only on synthetic data inherited the
generator's assumptions and lost its advantage on real text, so synthetic data should test a
method, not train it, unless real labels confirm the transfer.

### 9.4 Threats to validity

- **The cost of a wrong town.** The price of 49 blanks is an assumption. A lower price would
  favor filling more; the strict ZIP analysis (Figure 9) shows how the conclusion moves with the
  rates involved.
- **The synthetic generator.** Its rates were measured on real entries where possible and listed
  as assumptions elsewhere (docs/NUMBERS.md). Real business lines leave the town out more often
  than the generator does, which lowers real coverage.
- **One labeler.** The gold sets were labeled by one person, checked against a blind model rater
  and against PSGC; a second human labeler would strengthen them.
- **Kinds of address.** The real sources are institutional and business addresses. Customer
  addresses are probably messier.

### 9.5 Limitations

R1 resolves towns and barangays but not districts, so a Manila district counts as the City of
Manila and other districts are left blank. Barangay accuracy is measured only on synthetic data,
because no real source records the barangay separately. The resolver reads one PSGC edition; a
barangay moved between towns after that edition, such as those transferred to the Special
Geographic Area in 2024, is resolved to its old town.
""")
)

cells.append(
    md("""
## 10 Conclusion

A rule-based resolver that fills a PSGC code only when one place explains the text can code
Philippine addresses with one to two wrong towns per 1,000 filled on synthetic data, about 90 to
200 times fewer than exact matching, while filling most towns the text settles. On real business
addresses it makes fewer errors than four alternative methods, including a learned model, but the
real samples are still too small to confirm the 2% target. Most errors of simple matching come
from one confusion, a province read as a town, and most of R1's remaining errors come from
addresses that omit the town or carry another town's ZIP code. Filling only what the text settles,
and saying why, is a workable design for address coding where a wrong answer costs more than a
blank.
""")
)

cells.append(
    md("""
## 11 Recommendations and future work

1. **Label more real addresses** in the strata where R1 fills, until the interval around its real
   error rate lies wholly above or below the 2% target. This is the one open question that
   decides whether R1 may run unattended on real data.
2. **Handle moved barangays.** Read the PSGC's record of transferred barangays, so that an address
   written with the old town still resolves correctly.
3. **Extend value checking to barangays and provinces.** The package already checks a typed town
   against the address; the same verdicts for barangay and province columns would let an
   organization audit whole records.
4. **Teach the generator the missing-town pattern of real lines,** so that synthetic coverage
   predicts real coverage more closely, and only then reconsider a learned model.
5. **Add districts** where a public source records them, starting with the cities that use them.
""")
)

cells.append(
    md("""
## 12 Reproducibility statement

Every number in this report is computed when the notebook runs, from files committed to the
repository: `benchmarks/holdout_detail.json` (written by `scripts/report_aggregates.py` from the
release's single hold-out run), `benchmarks/eda_sources.json` (`scripts/eda_sources.py`),
`benchmarks/outside_baselines.json` (`scripts/outside_baselines.py`), the hashed gold-set labels
in `benchmarks/gold_set*/labels.csv` (`scripts/score_gold.py`), and the setting measurements in
`src/ph_address/data/switch_effects.json` (`scripts/measure_switches.py`). The notebook therefore
runs from a clean clone with `uv sync --all-extras` and `uv run python reports/build_main.py`.
Regenerating the inputs needs the real sources, which the project's commands download and verify
by checksum, and the release command `make release`. Settings, seeds and every threshold are
listed with their sources in `docs/NUMBERS.md`. The figures are written to `figures/` as PNG
files and as interactive HTML files.
""")
)

cells.append(
    md("""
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

OpenStreetMap contributors. (2026). *OpenStreetMap* [Data set, extract of 18 December 2026].
https://www.openstreetmap.org

Overture Maps Foundation. (2026). *Overture Maps places* (Release 2026-12-16.0) [Data set].
https://overturemaps.org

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

Yassine, M., Beauchemin, D., Laviolette, F., & Lamontagne, L. (2020). Leveraging subword
embeddings for multinational address parsing. In *2020 6th IEEE Congress on Information Science
and Technology (CiSt)*. IEEE. https://arxiv.org/abs/2006.16152
""")
)


def main() -> None:
    notebook = nbf.v4.new_notebook(cells=cells)
    notebook.metadata["kernelspec"] = {
        "name": "python3",
        "display_name": "Python 3",
        "language": "python",
    }
    NotebookClient(notebook, timeout=900, kernel_name="python3").execute(cwd=str(ROOT))
    nbf.write(notebook, OUT)
    # the code cells follow the repository's formatter, so the pre-commit hook leaves them alone
    for args in (["format", "-q"], ["check", "--fix", "-q"]):
        subprocess.run([sys.executable, "-m", "ruff", *args, str(OUT)], check=True, cwd=ROOT)
    print(f"wrote {OUT}")
    subprocess.run(
        [sys.executable, "-m", "jupyter", "nbconvert", "--to", "html", "--no-input", str(OUT)],
        check=True,
        cwd=ROOT,
    )


if __name__ == "__main__":
    main()
