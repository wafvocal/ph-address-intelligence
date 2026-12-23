# Resolving messy Philippine addresses without guessing

*23 December 2026, v1.0.*

## The problem

Philippine addresses arrive as free text: `PRK 2, BRGY TAGUMPAY, MUNICIPALITY OF GABALDON, 3131,
NUEVA ECIJA,`. Anyone who routes a visit, assigns a territory or counts demand by area needs the
barangay and town behind that text, as PSGC codes. Two kinds of answer can go wrong. A blank costs
someone a lookup. A wrong barangay sends a person to the wrong place, and nobody notices until
they get there.

Most of the difficulty isn't spelling. It's names that belong to more than one place. Bulacan is
a province and also a town in it, so `…, BALAGTAS, BULACAN` invites reading the province as the
town. San Isidro is the name of many towns. Quezon is a city, a province and several towns. A
barangay in one town shares its name with a city somewhere else. An exact-match resolver (B0)
fills about one wrong town in five, and 89% of those errors are a province read as the town.

So the question this project asks is narrow: **can a resolver fill the barangay and town
automatically, at a known and low error rate, and leave a field blank when the text doesn't
settle it?**

## How it is measured

Real addresses with known answers are scarce, and customer data can't be published. The project
uses three kinds of evidence, each covering a gap in the others.

**A synthetic benchmark with labels from the text alone.** A generator draws a real PSGC barangay,
writes it the way people do (three layouts, typos, `STA.`, `QC`, missing commas, encoding damage,
contact details in the cell), and records what it wrote. A separate labeler, the oracle, reads
only what was written and decides for each field whether the text settles it (`fill`), allows it
with inference (`either`), or leaves it ambiguous (`abstain`). Filling an ambiguous field counts
as a guess even when it happens to be right. The oracle never sees the true place when it
decides; several review rounds removed places where it did (oracle versions 2 to 6).

**Real public lists, used carefully.** PhilHealth's accredited-facility lists give real typed
addresses with a listed town; OpenStreetMap and Overture give real address text. They calibrate
the generator (site detail, wrong ZIPs) and check the resolver. Both PhilHealth halves were used
to diagnose fixes, so their figures are described as optimistic.

**A hand-checked gold set.** 200 Overture business addresses, drawn in strata and weighted back
to the source, labeled by a person who read each entry first and checked with references
afterward, with a model rater labeling the same entries blind. The rules for reading it were
written down before anyone labeled it; the real-data target itself (gate 2) was set after
measuring, as planned, and its first reading used an interval that was too narrow (below).

Three numbers decide each release: the share of filled towns that are wrong, the share of
ambiguous addresses that get a town anyway, and the share of settled towns that get filled. The
first two must stay under 2% at the upper 95% bound; the third must be at least 70% at the lower
bound. The 2% comes from a cost model: a wrong town is priced at 49 blanks, so a rule has to be
right 98% of the time to be worth filling.

## The resolver

R1 is rules with evidence. It separates contacts, links and notes from the address, repairs
encoding damage, reads the parts from the end (country, region, ZIP, province, then the town and
the barangay), and fills a town only when one place explains the text. Each fill records its
evidence: the town as written, a shared name settled by the ZIP or the barangay, a barangay
alone, or a ZIP alone.

Three design choices carry most of the result.

- **A lone name is not trusted.** Real entries often stop at the barangay and leave the town out,
  so a last part like `SAN PEDRO` may be a barangay. By default R1 doesn't fill a town named by a
  lone part with nothing to back it (no province, ZIP, city wording, or one of its barangays). It
  puts the town in a review column instead.
- **Numbers never choose the town.** `BRGY 2` is often informal numbering outside Manila, so a
  numbered barangay identifies a barangay only inside a town already settled.
- **A misspelling is corrected only when it is unambiguous**: at most two letters off, with no
  other name as close.

On top of R1, a value-checking step compares a town typed by hand with what the address says and
gives a verdict (keep, respell, fill, correct, flag). Triage then routes each row: ready, not
verified (resting on the typist alone), needs checking, or missing. A verdict counts as ready
only when a reference audit shows it clears the 98% bar.

## Results

**Synthetic hold-out** (v1.0.0, seed 7, run once per release, 50,000 addresses per suite):

| | Wrong towns | Guesses | Towns filled |
|---|---|---|---|
| B0, exact match | 16.2% to 19.5% | 5.9% to 8.8% | 51.5% to 68.8% |
| B0′, B0 without its province flaw | 4.5% to 7.5% | 5.9% to 8.8% | 59.6% to 80.9% |
| R1 | **0.08% to 0.23%** | **0.29% to 0.43%** | **83.3% to 90.0%** |

R1 meets every target on all three suites, including one built only from ambiguous names and one
with every noise rate doubled.

**Outside baselines and a learned model** (development seed 2, 20,000 per suite; B2 on the
first 2,000; gold set on the typed line; `benchmarks/outside_baselines.json`):

| | Wrong towns, synthetic | Guesses | Towns filled | Gold set, wrong (weighted) |
|---|---|---|---|---|
| B1, fuzzy matching (RapidFuzz) | 0.44% to 2.23% | 0.54% to 0.81% | 58% to 81% | 16 of 84 (9.2%) |
| B2, the `psgc` package's parser | 21% to 30% | 13% to 14% | 30% to 40% | 14 of 78 (33%) |
| M1, a learned candidate scorer | 0.04% to 0.21% | 0.73% to 1.16% | 71% to 80% | 6 of 68 (4.4%) |
| R1 | 0.11% to 0.15% | 0.16% to 0.62% | 85% to 91% | 5 of 116 (0.5%) |

A careful fuzzy matcher comes much closer to R1 on synthetic data than the exact-match
baselines, and the learned model matches R1's wrong fills there while filling fewer towns. On
real typed lines R1 is ahead, but by how much depends on the method. Paired on the same 193
items, B1 fills 16 wrong towns and B0′ 19, against R1's 5 (McNemar p = 0.03 and 0.007). M1
fills 6 wrong, which is no real difference from R1's 5 (p = 1.0): all six are on lines whose
town R1 withholds, and on the 51 items both fill, neither is wrong. M1's 4.4% weighted rate
reflects how much of the source those withheld lines are. B1's errors sit on the same lines.
So what the outside methods add over R1 is fills on lines R1 leaves blank, and those fills are
often wrong. Every method does worse on real lines than on synthetic data, R1 included, which
fits the generator being easier than real entries. R1's gold figures are its sealed answers,
before the house-number fix, so the comparison is if anything harsh on R1. The `psgc` package, the reference data's own parser, reads the province as
the town ("…, Bacoor, Cavite" as the City of Cavite), the same flaw as B0.

**Real addresses.** On PhilHealth's lists with the full address, R1 fills 94% of towns with 0.0%
to 0.2% wrong. On the gold set, R1's default reading of the typed line, as released, got 5 of 116
towns wrong (it filled 116 and, since most lines leave the town out, found 8.8% of all towns).
Weighted to the whole source, that is 0.5%. A stratified Bayesian estimate, which allows for
errors the sample didn't catch, gives 1.3% with a 95% upper bound of 5.1% (2.4% and 7.2% under a
uniform prior). All five errors sit in one small stratum, and the strata with no errors are too
small to bound below 2%, so 200 addresses can't show the real-data target is met. An early
reading said they did, from a bootstrap that can't see uncertainty in error-free strata. Four of the five were one bug,
a leading house number read as a ZIP, fixed since; the gold set found it, so it can't confirm the
fix. The towns R1 withholds were wrong 16 times in 37, which is the case for withholding them, and
where the line names its town they were right 17 times in 19, short of the bar for filling them.
The person labeling and the model rater named the same town on all 193 items the person could
place (on 5 of the 7 the person couldn't, the rater named one).

**Where R1 is weak.** Entries that leave the town out: even with the cautious default, R1's
upper bound there is about 4%, above the target. ZIP-only fills are right about 98.4% of the time
on synthetic data (gate 3, development seed 1), with a lower bound just under the bar. And barangay-only fills, 35 of 35 on
the gold set, were 96.9% right on PhilHealth, a set used for diagnosis and small.

## What was learned

- **Most of an exact matcher's error is one structural confusion**, a province read as a town of
  the same name. Fixing it (B0′) removes half to three quarters of the wrong towns (hold-out: 18.5% to 4.5%, 19.5% to 7.1%,
  16.2% to 7.5%);
  the rest needs evidence.
- **The labels needed as much work as the resolver.** A blind review of 300 labels agreed with
  the oracle on 88% of fill-or-blank decisions (κ 0.69), about as often as two people agreed with
  each other, and found 21 errors, all fixed. Later reviews found the oracle still reading the
  true place in two rules. A benchmark whose labels peek at the answer grades the resolver on
  the wrong question.
- **Synthetic data has to be calibrated, and the calibration has to be checked by something
  else.** The first generator wrote two to five times too much site detail; after scaling the
  rates to Overture's lines, PhilHealth's lists, a source not used for fitting, agreed on 7 of 10
  features instead of 3. A first measurement of wrong ZIPs (3%) turned out to be half our own
  index's error.
- **Withholding is a feature with a price.** Cautious mode costs 12 to 14 points of recall where
  entries do end with their town. The review column and a `--permissive` switch for sources known
  to end with the town handle the cost; the gold set shows why the default is right.

## Limits

- The generator, the oracle and the resolver were written by the same author. The blind review,
  the real lists and the gold set exist to catch shared blind spots; they caught several, and
  others may remain.
- The gold set is 200 addresses from one kind of source (business listings). Its intervals are
  wide, and it can't show that the withheld towns could be filled safely: that would take about
  190 such entries with no error.
- Districts other than Manila's are out of scope, value checking covers the town only, and the
  synthetic staff errors behind the verdict audit are assumed, not measured.
- R1 is rules, not a model. A learned candidate scorer (M1) was trained and tuned to the same
  targets. It fills fewer towns on synthetic data, and on the gold set its extra fills, all on
  lines R1 withholds, are often wrong (4.4% weighted, against R1's 0.5%), so it isn't used. A model trained on real labeled entries might do better; there aren't
  enough of those yet.

## Where everything is

[README](../README.md) for the quick start; [technical report 02](../reports/02_resolver_r1.ipynb)
for the resolver's results; [EVALUATION.md](EVALUATION.md) for the protocol;
[NUMBERS.md](NUMBERS.md) for every number and setting with its source; [decisions.md](decisions.md)
for every decision and correction, dated.
