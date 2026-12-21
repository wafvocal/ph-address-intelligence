"""Build report 02 (resolver R1 against B0 and B0'), then execute it:

    uv run python -I reports/build_02.py
    uv run jupyter nbconvert --to notebook --execute --inplace reports/02_resolver_r1.ipynb
"""

import nbformat as nbf

md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
cells = [
    md("""# Technical report 02: the resolver fills 1 town in 500 wrong, against 1 in 5 for exact matching

| | |
|---|---|
| Resolver under test | R1, rules with evidence levels (`ph-address resolve`) |
| Baselines | B0, exact match; B0′, exact match without its province-as-town flaw |
| Data | development seed 2, 50,000 synthetic addresses per suite, generator version 12 |
| Status | development results; the hold-out run comes with the v0.2 release |

## Summary

1. On all three suites, R1's town false-fill rate stays below 0.8% and its guess rate below
   0.6%, under the 2% targets, while it fills 83% to 89% of the towns the text settles.
2. B0′, the fairest baseline, still fills a wrong town 4.5% to 7.3% of the time and guesses on
   about 6% to 9% of ambiguous addresses. R1's gain over it is avoiding guesses and reading
   messy text, not a fix to one bug.
3. R1 serves some places slightly worse: rural addresses (88% town recall against 90% for
   commercial ones) and two regions, BARMM and MIMAROPA (87% and 84%). No kind of content noise
   costs it significant recall.
4. Every kind of evidence R1 fills on is right at least 98.8% of the time; a barangay written
   alone is the weakest.

What this report can't show yet: whether the benchmark's labels are right (a blind human
review is in progress), how R1 does on real addresses (scored at the v0.2 release), and
whether it generalizes beyond a generator written by the same author.
"""),
    code("""import sys
from pathlib import Path

from IPython.display import Image, display

ROOT = Path.cwd() if (Path.cwd() / "pyproject.toml").exists() else Path.cwd().parent
sys.path.insert(0, str(ROOT / "reports"))
import os
os.chdir(ROOT)
import report02_figures  # renders every figure from the data in data/gate1

def show(name: str) -> None:
    display(Image(filename=str(ROOT / "reports" / "figures" / f"{name}.png")))"""),
    md("""## 1. Errors and coverage

The first question is how often each resolver puts a wrong town in the field, and how often it
fills one where the text doesn't say which town is meant."""),
    code('show("r1_error_rates")'),
    md("""Errors alone would reward a resolver that fills nothing, so recall has to be read with them.
The target is the shaded corner: false fills under 2% and recall over 70%."""),
    code('show("r1_tradeoff")'),
    code("""from report02_data import M
table = (M[M.field == "town"].pivot_table(index=["suite", "resolver"], columns="metric",
                                          values="rate").round(4))
table.style.format("{:.1%}")"""),
    md("""## 2. Where R1 still falls short

R1 leaves about 11% of the towns the text settles blank. The breakdowns below look for groups
it serves worse; in each, a group is colored only when its whole 95% interval lies below the
average."""),
    code('show("r1_recall_by_region")'),
    md("""BARMM and MIMAROPA, both largely rural and island regions, are a few points below the
rest. The generator's addresses there aren't measured against real ones yet, so this is a
finding about the benchmark first, and a question for the real-data check."""),
    code('show("r1_recall_by_profile")'),
    code('show("r1_recall_by_noise")'),
    md("""Building this chart found two faults in R1, fixed before these numbers: dotted short forms
("Q.C.", "GEN. SANTOS") weren't recognized, and a town written twice made the parser read the
province as a barangay. With both fixed, no kind of noise stands out; the remaining misses are
mostly towns whose name is shared and that the text doesn't settle without the order
convention."""),
    md("""## 3. How far to trust each fill

R1 records the evidence behind every town it fills. Precision by kind of evidence says which
fills can go straight into a record and which deserve a second look."""),
    code('show("r1_evidence")'),
    md("""## 4. Are the benchmark's labels right? A blind human review

A reviewer labeled 300 generated addresses (stratified by the benchmark's label, generator
version 11) from the text alone, without seeing the benchmark's answers, and a second rater
did the same independently. Reduced to the decision that matters (fill the town or leave it
blank):

| Pair | Agreement | Cohen's kappa |
|---|---|---|
| reviewer and benchmark | 88.0% | 0.69 |
| second rater and benchmark | 85.7% | 0.66 |
| reviewer and second rater | 85.0% | 0.62 |

The benchmark agrees with each person about as often as the two people agree with each other.
Weighted back to the benchmark's own mix of labels, the reviewer agrees on 86.6% (84.0% to
89.1%).

The disagreements, sorted by cause:

- 70 towns the benchmark calls "either" (only the usual order says which part is the town),
  which the reviewer read as settled. "Either" accepts a fill, so these aren't errors.
- 21 towns the benchmark left blank although a misspelled barangay, once corrected, and the
  town or province written point to one town. Each was checked against PSGC rather than taken
  on the reviewer's word; the reviewer was right in all 21, and the oracle now marks these
  "either".
- 8 towns the reviewer settled with the ZIP. It was signed off that a ZIP the province agrees
  with names the town; the oracle marks these "either" and R1 fills them.
- 6 names the benchmark accepts as a town that the reviewer left blank because a barangay
  elsewhere has the same name; "either" accepts a blank too.
- 1 town the reviewer inferred (Pagadian) where the barangay exists in two towns; the
  benchmark's blank was right (the address was in Zamboanga City).

So the review found one real class of oracle error and one design gap, both fixed, and no case where the
benchmark demands a fill a careful reader would refuse.
"""),
    md("""## 5. Limits

- Synthetic data from a generator, an oracle and a resolver written by the same author: their
  blind spots can agree. The blind label review and the real-data check are the counterweights.
- The generator writes more site detail than real addresses do (`docs/decisions.md`); a
  recalibration is up for sign-off.
- Development seed 2 was never used to build R1, but the other development seeds were. The
  hold-out seed runs once, at release.
- Intervals assume independent cases; addresses from the same town aren't, so for claims about
  places in general they are too narrow (report 01, section 3).
"""),
]
nb = nbf.v4.new_notebook(cells=cells, metadata={
    "kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}})
nbf.write(nb, "reports/02_resolver_r1.ipynb")
print("written")
