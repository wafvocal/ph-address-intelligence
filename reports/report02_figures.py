"""Render report 02's figures from report02_data (run from the repository root after
`make gate1`). Titles are computed from the data, so they can't go stale."""

import math
import sys

sys.path.insert(0, "reports")

from report02_data import (
    MANIFEST,
    M,
    by_noise,
    by_profile,
    by_region,
    evidence,
    town_metric,
    wrong_by_region,
)

from ph_address.viz import charts
from ph_address.viz import compare_charts as cc

N = f"{MANIFEST['n']:,}"
SRC = (
    f"Source: ph-address-intelligence synthetic benchmark, "
    f"{'hold-out' if MANIFEST.get('holdout') else 'development'} seed {MANIFEST['seed']}, "
    f"{N} addresses per suite, oracle version {MANIFEST.get('oracle_version')}"
)
SRC_R = SRC.replace(f"{N} addresses per suite", f"realistic suite, {N} addresses")
PRIME = "B0\u2032"


def one_in(rate: float) -> str:
    return f"1 in {round(1 / rate):,}" if rate > 0 else "none"


r1_ff = {
    s: town_metric("R1", s, "False-fill rate") for s in ("realistic", "adversarial", "shifted")
}
b0p_ff = {s: town_metric(PRIME, s, "False-fill rate") for s in r1_ff}
TITLE = (
    f"R1 gets {one_in(max(r1_ff.values()))} or fewer of its towns wrong; the fairest "
    f"baseline, {one_in(min(b0p_ff.values()))} or more"
)
town = M[(M.field == "town") & M.metric.isin(["False-fill rate", "Guess rate"])].copy()
town["metric"] = town.metric.map(
    {
        "False-fill rate": "Wrong towns, share of towns filled",
        "Guess rate": "Guesses, share of ambiguous addresses",
    }
)
town = town.sort_values("metric", key=lambda m: m.str.startswith("Guesses"))
charts.save(
    cc.error_rates(
        town,
        title=TITLE,
        subtitle=(
            "Town errors by resolver and suite, with 95% intervals; "
            "the dashed red line is the 2% target"
        ),
        source=SRC,
    ),
    "reports/figures/r1_error_rates.png",
)
wide = (
    M[M.field == "town"]
    .pivot_table(index=["resolver", "suite"], columns="metric", values="rate")
    .reset_index()
    .rename(columns={"False-fill rate": "ff", "Recall": "recall"})
)
in_zone = wide[(wide.ff < 0.02) & (wide.recall > 0.70)].resolver.unique().tolist()
charts.save(
    cc.tradeoff(
        wide,
        title=(
            f"Only {in_zone[0]} reaches the target zone on every suite"
            if len(in_zone) == 1
            else f"{', '.join(in_zone)} reach the target zone"
        ),
        subtitle="Town recall against town false-fill rate, by resolver and suite",
        source=SRC,
    ),
    "reports/figures/r1_tradeoff.png",
)

TEST = "towns resampled, adjusted for many groups; blue differs from the rest, either way"


def group_title(table, key, what, labels=None):
    name = (lambda v: labels.get(v, v)) if labels else (lambda v: v)
    worse = (table["rate"] > table["rest"]) if what == "wrong" else (table["rate"] < table["rest"])
    tested = table[table["differs"] & worse].sort_values("rate", ascending=what != "wrong")
    untested = table[table["untested_gap"] & worse]
    measure = "wrong fills" if what == "wrong" else "town recall"
    digits = ".2%" if what == "wrong" else ".0%"
    if len(tested):
        top = tested.iloc[0]
        return (
            f"{name(top[key])} gets {'more' if what == 'wrong' else 'lower'} {measure} from R1: "
            f"{top['rate']:{digits}} against {top['rest']:{digits}} for the rest"
        )
    if len(untested):
        top = untested.iloc[0]
        return (
            f"No testable group has {'more' if what == 'wrong' else 'lower'} {measure}; "
            f"{name(top[key])} ({top['towns']} towns, untestable): "
            f"{top['rate']:{digits}} vs {top['rest']:{digits}}"
        )
    return (
        f"No group gets significantly {'more' if what == 'wrong' else 'lower'} {measure} from R1"
    )


overall = float(by_region["rate"].mul(by_region["n"]).sum() / by_region["n"].sum())
charts.save(
    cc.dot_ranking(
        by_region,
        "region",
        title=group_title(by_region, "region", "recall"),
        subtitle=f"R1 town recall on settled addresses, by region; {TEST}",
        source=SRC_R,
        reference=overall,
        reference_label=f"all addresses, {overall:.0%}",
    ),
    "reports/figures/r1_recall_by_region.png",
)
charts.save(
    cc.dot_ranking(
        wrong_by_region,
        "region",
        title=group_title(wrong_by_region, "region", "wrong"),
        subtitle=f"Share of R1's town fills that are wrong, by region; {TEST}",
        source=SRC_R,
        lower=0.0,
        upper=float(wrong_by_region["high"].max()) * 1.1,
    ),
    "reports/figures/r1_wrong_by_region.png",
)
NOISE = {
    "none": "No content noise",
    "typo_barangay": "Typo in barangay",
    "typo_town": "Typo in town",
    "drop_province": "Province left out",
    "drop_town": "Town left out",
    "saint_abbreviation": "STA. / STO.",
    "numeral_digits": "II written as 2",
    "numeral_ocr": "II misread as 11",
    "reduplication_variant": "LAPU LAPU spelling",
    "town_short_form": "City short form (QC, GENSAN, CDO)",
    "repeated_part": "Town written twice",
    "old_address": "Old address in the cell",
    "wrong_metro_manila": "Metro Manila wrongly added",
    "placeholder": "Placeholder entry",
    "wrong_zip": "Wrong ZIP (a nearby town's)",
}
unnamed = set(by_noise["noise"]) - set(NOISE)
if unnamed:
    raise ValueError(f"name these noise kinds in NOISE: {sorted(unnamed)}")
charts.save(
    cc.dot_ranking(
        by_noise.assign(noise=by_noise["noise"].map(lambda n: NOISE.get(n, n))),
        "noise",
        title=group_title(by_noise, "noise", "recall", NOISE),
        subtitle=f"R1 town recall on settled addresses, by the noise in them; {TEST}",
        source=SRC_R,
        reference=overall,
        reference_label=f"all addresses, {overall:.0%}",
    ),
    "reports/figures/r1_recall_by_noise.png",
)
charts.save(
    cc.dot_ranking(
        by_profile.assign(profile=by_profile["profile"].str.capitalize()),
        "profile",
        title=group_title(by_profile, "profile", "recall"),
        subtitle=f"R1 town recall on settled addresses, by kind of place; {TEST}",
        source=SRC_R,
        reference=overall,
        reference_label=f"all addresses, {overall:.0%}",
    ),
    "reports/figures/r1_recall_by_profile.png",
)
NAMES = {
    "named": "Town named",
    "named+zip": "Shared name, ZIP decides",
    "named+barangay": "Shared name, barangay decides",
    "barangay": "Only a barangay written",
    "zip": "Only a ZIP",
}
missing = set(evidence["evidence"]) - set(NAMES)
if missing:
    raise ValueError(f"name these evidence kinds in NAMES: {sorted(missing)}")
ev = evidence.set_index("evidence")
charts.save(
    cc.dot_ranking(
        evidence.assign(
            evidence=evidence["evidence"].map(NAMES),
            n=evidence["fills"],
            rate=evidence["precision"],
        ),
        "evidence",
        title=(
            f"Fills on a named town are right {ev.loc['named', 'precision']:.1%} of the time; "
            f"from a ZIP alone, {ev.loc['zip', 'precision']:.1%}"
        ),
        # room on the left for the lowest interval's label
        lower=math.floor((float(evidence["low"].min()) - 0.02) * 100) / 100,
        labels_left=True,
        subtitle="Precision of R1's town fills on the realistic suite, by evidence, 95% intervals",
        source="ZIP-only precision mostly restates the generator's rate of wrong ZIPs "
        "(1.3% of those written, measured on 227 real ZIPs).\n" + SRC_R,
    ),
    "reports/figures/r1_evidence.png",
)
