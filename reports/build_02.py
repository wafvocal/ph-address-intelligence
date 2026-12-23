"""Build report 02 (resolver R1 against B0 and B0′) from a gate 1 run, then execute it. The run is
data/gate1 (`make gate1`) unless PH_GATE1_DIR names another; the release builds it from
data/holdout:

    make gate1
    uv run python -I reports/build_02.py
    uv run jupyter nbconvert --to notebook --execute --inplace reports/02_resolver_r1.ipynb

The run's numbers in the text are computed from report02_data and the gold set's from its
published labels; figures measured elsewhere (PhilHealth, the label review) are quoted, with
their source.
"""

import importlib.util
import json
import sys
from importlib.metadata import version
from pathlib import Path

import nbformat as nbf
import pandas as pd

from ph_address.synth.config import SynthConfig

sys.path.insert(0, "reports")
from report02_data import (  # noqa: E402
    MANIFEST,
    M,
    either_coverage,
    by_noise,
    by_profile,
    by_region,
    evidence,
    town_metric,
    wrong_by_region,
)

PRIME = "B0\u2032"
SUITES = ("realistic", "adversarial", "shifted")
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell


def span(resolver: str, metric: str, digits: int = 1) -> str:
    values = [town_metric(resolver, s, metric) for s in SUITES]
    return f"{min(values):.{digits}%} to {max(values):.{digits}%}"


def barangay_span(metric: str, digits: int = 1) -> str:
    pick = (M.resolver == "R1") & (M.field == "barangay") & (M.metric == metric)
    values = M[pick].rate
    return f"{values.min():.{digits}%} to {values.max():.{digits}%}"


def flagged(table, key):  # noqa: ANN001, ANN201
    low = table[table["differs"] & (table["rate"] < table["rest"])].sort_values("rate")
    return (
        ", ".join(f"{r[key]} ({r['rate']:.0%} against {r['rest']:.0%})" for _, r in low.iterrows())
        or "none"
    )


wrong_hi = wrong_by_region[
    wrong_by_region["differs"] & (wrong_by_region["rate"] > wrong_by_region["rest"])
]
wrong_untested = wrong_by_region[
    wrong_by_region["untested_gap"] & (wrong_by_region["rate"] > wrong_by_region["rest"])
]
ev = evidence.set_index("evidence")
seed, n, oracle = MANIFEST["seed"], f"{MANIFEST['n']:,}", MANIFEST.get("oracle_version")
HOLDOUT = bool(MANIFEST.get("holdout"))
SEEDS_NOTE = (
    "These figures are on the hold-out seed (7), used once, for this release. The development\n"
    "  seeds were used while building R1, and an unused seed (8) confirmed the targets\n"
    "  beforehand (docs/decisions.md)."
    if HOLDOUT
    else "The development seeds, including this one, were used while building R1; an unused\n"
    "  seed (8) confirms the targets for the current generator and R1 (docs/decisions.md), and\n"
    "  the hold-out seed runs once, at release."
)
SEED_KIND = "hold-out seed" if HOLDOUT else "development seed"
STATUS = (
    f"v{version('ph-address-intelligence')} release results, on the hold-out seed, run once"
    " (`make release`)"
    if HOLDOUT
    else "development results; the hold-out runs once, at release"
)


def gold_text() -> str:
    """The gold set's result, computed from the published labels (benchmarks/gold_set)."""
    items = pd.read_csv(
        Path(__file__).resolve().parents[1] / "benchmarks" / "gold_set" / "labels.csv",
        dtype=str,
        keep_default_na=False,
    )
    items["weight"] = items["weight"].astype(float)
    known = items[items["true_town_code"] != ""]
    filled = known[known["r1_town_code"] != ""]
    wrong = filled["r1_town_code"] != filled["true_town_code"]
    weighted = (filled["weight"] * wrong).sum() / filled["weight"].sum()
    spec = importlib.util.spec_from_file_location(
        "score_gold", Path(__file__).resolve().parents[1] / "scripts" / "score_gold.py"
    )
    assert spec and spec.loader
    scorer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scorer)
    _, median, high, _ = scorer.posterior(filled)
    return (
        f"### The gold set: {len(items)} hand-checked real addresses\n\n"
        f"On {len(items)} Overture business addresses from the scoring half, labeled by hand, with\n"
        f"R1's answers sealed first, cautious R1 reading the typed line filled {len(filled)} towns and\n"
        f"got {int(wrong.sum())} wrong: {weighted:.1%} weighted to the source. A stratified\n"
        f"Bayesian estimate puts the rate at {median:.1%} with a 95% upper bound of {high:.1%}, so\n"
        f"{len(items)} addresses can't show the 2% target is met (gate 2: not shown). The labels, with hashed ids and no\n"
        "address text, and a script that rebuilds these figures are in `benchmarks/gold_set` and\n"
        "`docs/GOLD_SET.md`.\n"
    )


def outside_text() -> str:
    """The outside baselines and the learned model (benchmarks/outside_baselines.json)."""
    data = json.loads(
        (Path(__file__).resolve().parents[1] / "benchmarks" / "outside_baselines.json").read_text(
            encoding="utf-8"
        )
    )

    def spread(method: str, metric: str) -> str:
        source = data["M1"]["synthetic"] if method == "M1" else data["synthetic"]
        rates = [
            (source[s] if method == "M1" else source[s][method])[metric]["rate"]
            for s in ("realistic", "adversarial", "shifted")
        ]
        return f"{min(rates):.2%} to {max(rates):.2%}"

    gold = data["gold_set"] | {"M1": data["M1"]["gold_set"]}
    rows = [
        ("B1, fuzzy matching", "B1 fuzzy"),
        ("B2, the `psgc` package's parser", "B2 psgc"),
        ("M1, a learned candidate scorer", "M1"),
        ("R1", "R1"),
    ]
    table = "\n".join(
        f"| {label} | {spread(key, 'False-fill rate')} | {spread(key, 'Recall')} | "
        f"{gold['R1 (sealed)' if key == 'R1' else key]['wrong']} of "
        f"{gold['R1 (sealed)' if key == 'R1' else key]['filled']} "
        f"({gold['R1 (sealed)' if key == 'R1' else key]['weighted_false_fill']:.1%}) |"
        for label, key in rows
    )
    return (
        "### Beyond exact matching: outside baselines and a learned model\n\n"
        f"Development seed {data['seed']}, {data['n']:,} cases per suite (B2 on the first "
        f"{data['b2_n']:,}); gold set on the typed line (`benchmarks/outside_baselines.json`).\n\n"
        "| | Wrong towns, synthetic | Recall, synthetic | Gold set, wrong (weighted) |\n"
        "|---|---|---|---|\n" + table + "\n\n"
        "A careful fuzzy matcher (B1) and the learned model (M1) come much closer to R1 on\n"
        "synthetic data than B0\u2032 does. On the gold set, paired on the same items, R1 is clearly\n"
        "ahead of B1 and B0\u2032; M1's wrong fills are all on lines whose town R1 withholds\n"
        "(docs/WRITEUP.md).\n"
    )


cells = [
    md(f"""# Technical report 02: R1 fills a wrong town {span("R1", "False-fill rate", 2)} of the time; the best exact-match baseline, {span(PRIME, "False-fill rate")}

| | |
|---|---|
| Resolver under test | R1, rules with evidence levels (`ph-address resolve`) |
| Baselines | B0, exact match; B0\u2032, exact match without its province-as-town flaw |
| Data | {SEED_KIND} {seed}, {n} synthetic addresses per suite, generator version {MANIFEST["generator_version"]}, oracle version {oracle} (commit {MANIFEST.get("git_commit", "?")[:7]}) |
| Status | {STATUS} |

## Summary

1. R1's town false-fill rate is {span("R1", "False-fill rate", 2)} across the three suites and
   its guess rate {span("R1", "Guess rate", 2)}, under the 2% targets, while it fills
   {span("R1", "Recall")} of the towns the text settles.
2. B0\u2032, the best exact-match baseline, fills a wrong town {span(PRIME, "False-fill rate")} of the
   time and guesses on {span(PRIME, "Guess rate")} of ambiguous addresses.
3. Groups with significantly lower recall (towns resampled, adjusted for the number of groups):
   regions: {flagged(by_region, "region")}; kinds of place: {flagged(by_profile, "profile")};
   noise: {flagged(by_noise.assign(noise=by_noise["noise"].str.replace("_", " ").str.replace("zip", "ZIP")), "noise")}.
{"4. Wrong fills concentrate in " + ", ".join(f"{r.region} ({r.rate:.2%} of fills against {r.rest:.2%})" for r in wrong_hi.itertuples()) + "." if len(wrong_hi) else "4. No testable region gets significantly more wrong fills."}{" " + "; ".join(f"{r.region} has too few towns ({r.towns}) to test, but shows {r.rate:.2%} wrong fills against {r.rest:.2%} elsewhere" for r in wrong_untested.itertuples()) + "." if len(wrong_untested) else ""}
5. Fills on a named town are right {ev.loc["named", "precision"]:.1%} of the time; fills from
   the ZIP alone, {ev.loc["zip", "precision"]:.1%} ({ev.loc["zip", "fills"]:,} fills). Every
   wrong ZIP-only fill comes from the generator's wrong ZIPs, whose rate ({SynthConfig().content.wrong_zip:.1%} of those
   written) was measured on real entries (3 of 228 ZIPs ending a PhilHealth entry name another
   town than the listed one; 95% interval 0.4% to 3.8%), so this figure mostly restates that
   rate; its interval covers sampling only.
6. R1 fills the true barangay on {barangay_span("Recall")} of the addresses whose text settles
   it, and on {min(either_coverage("R1")):.0%} to {max(either_coverage("R1")):.0%} of those it
   only allows (mostly misspelled names, which recall doesn't count), with a barangay
   false-fill rate of {barangay_span("False-fill rate", 2)}.

What this report can't show: how R1 does on real addresses beyond a first, partly contaminated
check (section 4), and whether it generalizes beyond a generator, an oracle and a resolver
written by the same author.
"""),
    code("""import sys
from pathlib import Path

from IPython.display import Image, display

ROOT = Path.cwd() if (Path.cwd() / "pyproject.toml").exists() else Path.cwd().parent
sys.path.insert(0, str(ROOT / "reports"))
import os
os.chdir(ROOT)
import report02_figures  # renders every figure from the gate 1 run (PH_GATE1_DIR)

def show(name: str) -> None:
    display(Image(filename=str(ROOT / "reports" / "figures" / f"{name}.png")))"""),
    md("""## 1. Errors and coverage

How often each resolver puts a wrong town in the field, and how often it fills one where the
text doesn't say which town is meant."""),
    code('show("r1_error_rates")'),
    md("""Errors alone would reward a resolver that fills nothing, so recall has to be read with them.
The target is the shaded corner: false fills under 2% and recall over 70%."""),
    code('show("r1_tradeoff")'),
    code("""from report02_data import M
table = (M[M.field == "town"].pivot_table(index=["suite", "resolver"], columns="metric",
                                          values="rate"))
table.style.format("{:.2%}")"""),
    md("""## 2. Who R1 serves worse

Each group is set against the rest of the addresses, with intervals from resampling whole towns
(addresses from one town aren't independent) at a level adjusted for the number of groups
compared at once. Blue marks a group that differs; gray is context. Groups with fewer than 20
towns get a plain Wilson interval, which is too narrow, and say so in the data."""),
    code('show("r1_recall_by_region")'),
    code('show("r1_wrong_by_region")'),
    code('show("r1_recall_by_profile")'),
    code('show("r1_recall_by_noise")'),
    md("""## 3. How far to trust each fill

R1 records the evidence behind every town it fills. Precision by kind of evidence says which
fills can go straight into a record and which deserve a second look."""),
    code('show("r1_evidence")'),
    md("""## 4. Real addresses: a first check

R1 was scored on PhilHealth's accredited-facility lists, against each facility's listed
municipality (`scripts/score_real.py`, `docs/decisions.md`, 21 December). On a full address it
was as accurate as B0\u2032 (0.0% to 0.2% wrong fills) with somewhat fewer fills. With the town
left out, such entries end at a barangay or district, which a lone part can't be told apart
from. R1 is now cautious by default (`docs/decisions.md`, 22 December): a lone town name with
nothing to back it goes to a review column instead of the field. On the scoring half, which
wasn't used to design that rule, wrong fills with the town left out fall from 3.2% (95%
interval 1.7% to 6.0%) to 1.8% (0.8% to 4.2%) for two right fills; on the calibration half,
from 6.3% to 2.1% (1.0% to 4.5%). Both upper bounds still miss the 2% target, so entries
without a town remain R1's weak spot. Where entries do end with their town, cautious mode
throws right fills away: recall with street and town falls from 89.9% to 77.9% (scoring half).
Those towns go to the review column, and `--permissive` restores filling for a source known to
end with its town (`scripts/measure_real.py`).

Both halves of that set were used to diagnose earlier fixes, so these figures are optimistic.
Rows whose listing didn't match one PSGC town (2.5% of the calibration half, 9.5% of the
scoring half) were left out, and in two of the three
layouts the listed town is part of the input, so those check that street text doesn't derail
R1 rather than that it infers the town. The gold set is the clean test.
"""),
    md(gold_text()),
    md(outside_text()),
    md("""## 5. Are the benchmark's labels right? A blind human review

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
    md(f"""## 6. Limits

- Synthetic data from a generator, an oracle and a resolver written by the same author: their
  blind spots can agree. The blind label review found one such class (misspelled barangays,
  fixed) and real data another (a barangay that shares a town's name, partly fixed).
- The generator's wrong-ZIP rate rests on 228 real ZIPs (interval 0.4% to 3.8%), and every
  wrong ZIP is a valid code near the true one; real wrong ZIPs can be far off (4213 for Ragay),
  and ZIP typos that name no town aren't generated.
- {SEEDS_NOTE}
- The oracle and R1 now apply the same rules in places (correcting a misspelling by at most two
  letters, reading "MUNICIPALITY OF"), so the benchmark can't grade those rules; the gold set
  of real addresses can.
- The blind review in section 5 was scored against labels of generator version 11 and oracle
  version 2 or 3; it hasn't been re-scored under the current oracle.
- Site detail is calibrated to Overture's typed lines outside Metro Manila; inside Metro Manila,
  and against OSM, some features are still off by a factor of up to 3.7 (docs/NUMBERS.md).
- Districts are out of scope. A Manila district (Tondo, Sampaloc) counts as the City of Manila;
  other cities' districts (Iloilo City's JARO and the like) written alone are left blank.
"""),
]
nb = nbf.v4.new_notebook(
    cells=cells,
    metadata={"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
)
nbf.write(nb, "reports/02_resolver_r1.ipynb")
print("written")
