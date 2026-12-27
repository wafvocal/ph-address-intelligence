"""Write and run main.ipynb, the project's technical report, then export main.html.

The prose lives in reports/main_text.md, written as a manuscript. Every number in it is a
[[placeholder]] filled here from `ph_address.viz.story_data.load()`, which reads committed files
only, so the report runs from a clean clone and its text cannot drift from its figures. A line
`<<code:name>>` in the manuscript marks where a figure's code cell goes.

    uv run python reports/build_main.py
"""

from __future__ import annotations

import csv
from pathlib import Path

from ph_address.viz import manuscript
from ph_address.viz.story_data import interval, load

ROOT = Path(__file__).resolve().parents[1]
TEXT = ROOT / "reports" / "main_text.md"
OUT = ROOT / "main.ipynb"
N = load()


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def k(x: float) -> str:
    """Counts per 1,000: one decimal below 10, whole numbers above."""
    return f"{x:.1f}" if x < 10 else f"{x:.0f}"


# ---- the numbers in the text ---------------------------------------------------------------

P, S = N.psgc, N.sources
ph, osm, ov = S["philhealth"], S["osm"], S["overture"]
R1 = N.realistic_r1()
holdout = N.holdout["suites"]
kinds = {x["kind"]: x for x in holdout["realistic"]["resolvers"]["B0"]["by_name_kind"]}
kinds_p = {x["kind"]: x for x in holdout["realistic"]["resolvers"]["B0p"]["by_name_kind"]}
noise = {x["noise"]: x for x in R1["by_noise"]}
base = noise["No damage added"]
base_cov = base["fill_hits"] / base["fill_cases"]
drops = sorted(
    (x for x in R1["by_noise"] if x["fill_cases"] >= 200 and x is not base),
    key=lambda x: x["fill_hits"] / x["fill_cases"],
)
evidence = {x["evidence"]: x for x in R1["by_evidence"]}
# how the prose names each kind of damage (Table 5 gives the definitions)
DAMAGE_PHRASE = {
    "Province left out": "an omitted province",
    "Typo in the barangay": "a misspelled barangay",
    "City short form (QC, GENSAN)": "a city written in a short form such as `QC`",
    "Town written twice": "a town written twice",
    "An old address in the same cell": "an old address in the same cell",
    "Doubled name spelled two ways": "a doubled name spelled two ways",
    "STA. or STO. for Santa, Santo": "`STA.` for Santa",
    "Roman numeral as digits": "a Roman numeral written as digits",
    "Numeral misread by a scanner": "a numeral misread by a scanner",
}


def series(phrases: list[str], last: str = "and") -> str:
    """'a', 'a and b', 'a, b and c' (no serial comma, as in the rest of the report)."""
    if len(phrases) == 1:
        return phrases[0]
    return f"{', '.join(phrases[:-1])} {last} {phrases[-1]}"


def damage_wrong(kinds: list[dict]) -> str:
    """The sentence on how many of R1's wrong towns carry each of the costliest kinds."""
    found = [(DAMAGE_PHRASE[x["noise"]], x["wrong"]) for x in kinds if x["wrong"]]
    if not found:
        return "None of the three appears among R1's wrong towns (Figure 7)."
    if len(found) == 1:
        phrase, wrong = found[0]
        return (
            f"Of the three, only {phrase} appears among R1's wrong towns, in {wrong} of them "
            "(Figure 7)."
        )
    listed = series([f"{phrase} in {wrong}" for phrase, wrong in found])
    return f"Among R1's wrong towns, {listed} carry these kinds (Figure 7)."


pair = ("Town left out", "ZIP of another town")
regions = R1["by_region"]
worst = max(regions, key=lambda r: r["wrong"] / r["filled"])
g1, g2 = N.gold[1], N.gold[2]
gold, m1_gold = N.outside["gold_set"], N.outside["M1"]["gold_set"]
syn, m1_syn = N.outside["synthetic"], N.outside["M1"]["synthetic"]
sweep = [x for x in N.switches["zip_sweep"] if x["suite"] == "realistic"]
b0_wrong = N.town("B0", "realistic")["wrong"]
r1_town = N.town("R1", "realistic")
_, r1_low, r1_high = interval(r1_town["wrong"], r1_town["filled"])
ov_drop = sum(ov["dropped"].values())
ratios = [
    N.per_thousand("B0", s) / N.per_thousand("R1", s)
    for s in ("realistic", "adversarial", "shifted")
]


def strata(path: Path) -> dict[str, dict[str, float]]:
    """Per stratum of a gold set: addresses, R1's fills and wrong fills, and weight share."""
    with path.open(encoding="utf-8") as handle:
        items = list(csv.DictReader(handle))
    total = sum(float(r["weight"]) for r in items)
    out: dict[str, dict[str, float]] = {}
    for r in items:
        row = out.setdefault(r["stratum"], {"n": 0, "filled": 0, "wrong": 0, "weight": 0.0})
        row["n"] += 1
        row["weight"] += float(r["weight"]) / total
        if r["true_town_code"] and r["r1_town_code"]:
            row["filled"] += 1
            row["wrong"] += r["r1_town_code"] != r["true_town_code"]
    return out


ST1 = strata(ROOT / "benchmarks" / "gold_set" / "labels.csv")
ST2 = strata(ROOT / "benchmarks" / "gold_set_2" / "labels.csv")
STRATUM_NAMES = {
    "named": "Town written",
    "named+zip": "Shared name, resolved by the ZIP code",
    "named+barangay": "Shared name, resolved by the barangay",
    "barangay": "Barangay only",
    "zip": "ZIP code only",
    "withheld": "Placed in the review column",
    "none": "Nothing filled",
}
EMPTY = {"n": 0, "filled": 0, "wrong": 0, "weight": 0.0}


def strata_rows() -> str:
    rows = []
    for key, label in STRATUM_NAMES.items():
        a, b = ST1.get(key, EMPTY), ST2.get(key, EMPTY)
        rows.append(
            f"| {label} | {a['n']:.0f} | {a['filled']:.0f} | {a['wrong']:.0f} | "
            f"{100 * a['weight']:.1f} | {b['n']:.0f} | {b['filled']:.0f} | {b['wrong']:.0f} | "
            f"{100 * b['weight']:.1f} |"
        )
    return "\n".join(rows)


def table3() -> str:
    rows = []
    for suite in ("realistic", "adversarial", "shifted"):
        for r, label in (
            ("B0", "Exact match"),
            ("B0p", "Corrected exact match"),
            ("R1", "Resolver R1"),
        ):
            t = N.town(r, suite)
            _, lo, hi = interval(t["wrong"], t["filled"])
            g, glo, ghi = interval(t["guessed"], t["abstain_cases"])
            c, clo, chi = interval(t["fill_hits"], t["fill_cases"])
            rows.append(
                f"| {suite.capitalize()} | {label} | {k(N.per_thousand(r, suite))} "
                f"[{k(1000 * lo)}, {k(1000 * hi)}] | {pct(g)} [{pct(glo)}, {pct(ghi)}] | "
                f"{pct(c)} [{pct(clo)}, {pct(chi)}] |"
            )
    return "\n".join(rows)


def table4() -> str:
    labels = {
        "named": ("Town written", "Accept"),
        "named+zip": ("Shared town name, resolved by the ZIP code", "Accept"),
        "named+barangay": ("Shared town name, resolved by the barangay", "Accept"),
        "barangay": ("Barangay only, unique within the province", "Accept"),
        "zip": ("ZIP code only", "Review where ZIP codes are unreliable"),
    }
    rows = []
    for key_, (label, action) in labels.items():
        e = evidence[key_]
        _, lo, hi = interval(e["wrong"], e["filled"])
        rows.append(
            f"| {label} | {e['filled']:,} | {e['wrong']} | {k(1000 * e['wrong'] / e['filled'])} "
            f"[{k(1000 * lo)}, {k(1000 * hi)}] | {action} |"
        )
    return "\n".join(rows)


def table5() -> str:
    def row(label: str, data: dict) -> str:
        r, a = data["realistic"], data["adversarial"]
        return (
            f"| {label} | {k(1000 * r['False-fill rate']['rate'])} | "
            f"{pct(r['Recall']['rate'], 0)} | {k(1000 * a['False-fill rate']['rate'])} | "
            f"{pct(a['Recall']['rate'], 0)} |"
        )

    def pick(name: str) -> dict:
        return {s: syn[s][name] for s in ("realistic", "adversarial")}

    return "\n".join(
        [
            row("Resolver R1", pick("R1")),
            row("Learned model (M1)", m1_syn),
            row("Fuzzy match (B1)", pick("B1 fuzzy")),
            row("Corrected exact match (B0′)", pick("B0'")),
            row("psgc parser (B2), first 2,000 addresses", pick("B2 psgc")),
        ]
    )


def field(resolver: str, suite: str, name: str) -> dict:
    """False-fill rate of one field, with its bounds."""
    rows = holdout[suite]["resolvers"][resolver]["fields"][name]
    return next(m for m in rows if m["metric"] == "False-fill rate")


def share(x: dict) -> float:
    return x["fill_hits"] / x["fill_cases"]


V: dict[str, str] = {
    # the PSGC
    "regions": str(P["regions"]),
    "provinces": str(P["provinces"] - 1),  # less the Special Geographic Area
    "towns": f"{P['towns']:,}",
    "barangays": f"{P['barangays']:,}",
    "shared_towns": str(P["towns_sharing_a_name"]),
    "own_prov": str(P["towns_named_like_own_province"]),
    "other_prov": str(P["towns_named_like_other_province"]),
    "shared_brgy": f"{P['barangay_names_in_several_towns']:,}",
    # real sources
    "ph_read": f"{ph['rows_read']:,}",
    "ph_kept": f"{ph['rows_kept']:,}",
    "ph_dup": f"{ph['dropped']['duplicate of another row']:,}",
    "ph_dup_share": pct(ph["dropped"]["duplicate of another row"] / ph["rows_read"]),
    "ph_title": str(ph["dropped"]["personal title in the street text"]),
    "ph_title_share": pct(ph["dropped"]["personal title in the street text"] / ph["rows_read"], 2),
    "ph_prov_share": pct(ph["province_written_share"]),
    "ph_prov_missing": pct(ph["unfilled_share"]["province"], 2),
    "osm_rows": f"{osm['rows_kept']:,}",
    "osm_prov_share": pct(osm["province_written_share"], 0),
    "osm_prov_missing": pct(1 - osm["province_written_share"], 0),
    "osm_zip_missing": pct(1 - osm["zip_written_share"], 0),
    "osm_unmatched": pct(1 - osm["town_matched_share"], 0),
    "ov_read": f"{ov['rows_read']:,}",
    "ov_kept": f"{ov['rows_kept']:,}",
    "ov_drop": f"{ov_drop:,}",
    "ov_drop_share": pct(ov_drop / ov["rows_read"], 2),
    "ov_zip_missing": pct(1 - ov["zip_written_share"], 0),
    "ov_unmatched": pct(1 - ov["town_matched_share"], 0),
    "words_ph": str(ph["text_words"]["median"]),
    "words_osm": str(osm["text_words"]["median"]),
    "words_ov": str(ov["text_words"]["median"]),
    # the synthetic test sets
    "fill_real": f"{r1_town['fill_cases']:,}",
    "fill_real_share": pct(r1_town["fill_cases"] / 50000, 0),
    "abstain_real": f"{r1_town['abstain_cases']:,}",
    "abstain_real_share": pct(r1_town["abstain_cases"] / 50000, 0),
    "abstain_adv_share": pct(N.town("R1", "adversarial")["abstain_cases"] / 50000, 0),
    # hold-out results
    "r1_pt_real": k(N.per_thousand("R1", "realistic")),
    "r1_pt_adv": k(N.per_thousand("R1", "adversarial")),
    "r1_pt_shift": k(N.per_thousand("R1", "shifted")),
    "b0_pt_real": k(N.per_thousand("B0", "realistic")),
    "b0_pt_adv": k(N.per_thousand("B0", "adversarial")),
    "b0_pt_shift": k(N.per_thousand("B0", "shifted")),
    "b0p_pt_real": k(N.per_thousand("B0p", "realistic")),
    "r1_cov_real": pct(N.coverage("R1", "realistic"), 0),
    "r1_cov_shift": pct(N.coverage("R1", "shifted"), 0),
    "b0_cov_real": pct(N.coverage("B0", "realistic"), 0),
    "b0p_cov_real": pct(N.coverage("B0p", "realistic"), 0),
    "r1_wrong": str(r1_town["wrong"]),
    "r1_filled": f"{r1_town['filled']:,}",
    "r1_low": k(1000 * r1_low),
    "r1_high": k(1000 * r1_high),
    "clustered_high": k(1000 * N.metric("R1", "realistic", "False-fill rate")["high_clustered"]),
    "wilson_high": k(1000 * N.metric("R1", "realistic", "False-fill rate")["high"]),
    "table4": table3(),
    # sources of error
    "b0_wrong": f"{b0_wrong:,}",
    "province_town": f"{kinds['Province name is also a town']['wrong']:,}",
    "province_town_share": pct(kinds["Province name is also a town"]["wrong"] / b0_wrong, 0),
    "other_prov_share": pct(kinds["Town named like another province"]["wrong"] / b0_wrong, 0),
    "b0p_province_town": f"{kinds_p['Province name is also a town']['wrong']:,}",
    "base_cov": pct(base_cov, 0),
    "drop_hi": f"{100 * (base_cov - share(drops[0])):.1f}",
    "drop_lo": f"{100 * (base_cov - share(drops[2])):.1f}",
    "drop_gain": f"{max(100 * (share(x) - base_cov) for x in drops):.1f}",
    "drop_kinds": series([DAMAGE_PHRASE[x["noise"]] for x in drops[:3]]),
    "drop_wrong": damage_wrong(drops[:3]),
    "gain_kinds": series(
        [DAMAGE_PHRASE[x["noise"]] for x in reversed(drops) if share(x) > base_cov], "or"
    ),
    "n_kinds": str(len(drops)),
    "either": str(sum(1 for x in R1["wrong_noise_sets"] if any(p in x.split("|") for p in pair))),
    "named_rate": k(1000 * evidence["named"]["wrong"] / evidence["named"]["filled"]),
    "zip_rate": k(1000 * evidence["zip"]["wrong"] / evidence["zip"]["filled"]),
    "zip_wrong": str(evidence["zip"]["wrong"]),
    "zip_filled": f"{evidence['zip']['filled']:,}",
    "table6": table4(),
    # real addresses
    "g1_wrong": str(g1.wrong),
    "g1_filled": str(g1.filled),
    "g1_unweighted": f"{1000 * g1.wrong / g1.filled:.0f}",
    "g1_weighted": pct(g1.weighted_wrong),
    "g1_median": pct(g1.median),
    "g1_low": pct(g1.low),
    "g1_high": pct(g1.high),
    "g1_weighted_k": f"{1000 * g1.weighted_wrong:.0f}",
    "g1_median_k": f"{1000 * g1.median:.0f}",
    "g1_low_k": f"{1000 * g1.low:.0f}",
    "g1_high_k": f"{1000 * g1.high:.0f}",
    # how many times exact matching's town error rate exceeds R1's, across the suites
    "ratio_lo": f"{min(ratios):.0f}",
    "ratio_hi": f"{max(ratios):.0f}",
    "g2_wrong": str(g2.wrong),
    "g2_filled": str(g2.filled),
    "g2_known": str(g2.known),
    "g2_weighted": pct(g2.weighted_wrong),
    "g2_median": pct(g2.median),
    "g2_low": pct(g2.low),
    "g2_high": pct(g2.high),
    "g2_above": pct(g2.above_target, 0),
    "g2_recall": pct(g2.weighted_recall, 0),
    "m1g_wrong": str(m1_gold["wrong"]),
    "m1g_filled": str(m1_gold["filled"]),
    "b1g_wrong": str(gold["B1 fuzzy"]["wrong"]),
    "b1g_filled": str(gold["B1 fuzzy"]["filled"]),
    "b2g_wrong": str(gold["B2 psgc"]["wrong"]),
    "b2g_filled": str(gold["B2 psgc"]["filled"]),
    "b0pg_wrong": str(gold["B0'"]["wrong"]),
    "b0pg_filled": str(gold["B0'"]["filled"]),
    "strata_rows": strata_rows(),
    "zip1": f"{ST1['zip']['wrong']:.0f} of {ST1['zip']['filled']:.0f} filled",
    "zipw1": f"{100 * ST1['zip']['weight']:.1f}%",
    # the strict ZIP setting
    "zero_cost": str(sweep[0]["cost, on"] - sweep[0]["cost, off"]),
    "sweep3_wrong": str(sweep[2]["wrong towns, off"]),
    "sweep3_on": str(sweep[2]["wrong towns, on"]),
    "sweep5_off": str(sweep[3]["wrong towns, off"]),
    "sweep5_on": str(sweep[3]["wrong towns, on"]),
    # reliability
    "regions_n": str(len(regions)),
    "worst_rate": k(1000 * worst["wrong"] / worst["filled"]),
    "worst_region": worst["region"],
    "worst_wrong": str(worst["wrong"]),
    "max_region_wrong": str(max(r["wrong"] for r in regions)),
    "worst_filled": f"{worst['filled']:,}",
    "table7": table5(),
    # the province field (Appendix B)
    "r1_prov_real": k(1000 * field("R1", "realistic", "province")["rate"]),
    "r1_prov_adv": k(1000 * field("R1", "adversarial", "province")["rate"]),
    "r1_prov_adv_clustered": k(1000 * field("R1", "adversarial", "province")["high_clustered"]),
}

# ---- the figure cells ----------------------------------------------------------------------

CODE = {
    "fig01": '''
from pathlib import Path

from IPython.display import Image, display

from ph_address.viz import plotly_theme as pt
from ph_address.viz import story
from ph_address.viz.story_data import load

N = load()  # every number below comes from committed files (see Section 12)
FIGURES = Path("figures")


def show(fig, name):
    """Save the figure as PNG (shown here and on GitHub) and as interactive HTML."""
    png = pt.save(fig, FIGURES / f"{name}.png")
    fig.write_html(FIGURES / f"{name}.html", include_plotlyjs="cdn", full_html=True, div_id=name)
    display(Image(filename=str(png), width=900))


show(story.pipeline(), "fig01_pipeline")
''',
    "fig02": """
src = {
    "PhilHealth": N.sources["philhealth"],
    "OpenStreetMap": N.sources["osm"],
    "Overture": N.sources["overture"],
}
shares = [
    [v["town_written_share"], v.get("province_written_share"), v.get("zip_written_share")]
    for v in src.values()
]
show(story.what_sources_write(list(src), ["Town", "Province", "ZIP"], shares), "fig02_sources")
""",
    "fig03": """
names = {"B0": pt.NAMES["B0"], "B0p": pt.NAMES["B0p"], "R1": pt.NAMES["R1"]}
suites = ["realistic", "adversarial", "shifted"]
wrong = {(names[r], s): N.town(r, s)["wrong"] for r in names for s in suites}
filled = {(names[r], s): N.town(r, s)["filled"] for r in names for s in suites}
show(story.wrong_per_thousand(list(names.values()), suites, wrong, filled), "fig03_wrong_towns")
""",
    "fig04": """
kinds = N.holdout["suites"]["realistic"]["resolvers"]["B0"]["by_name_kind"]
total = sum(x["wrong"] for x in kinds)
show(
    story.causes(
        [x["kind"] for x in kinds],
        [x["wrong"] for x in kinds],
        "Province name is also a town",
        total,
    ),
    "fig04_exact_match_causes",
)
""",
    "fig05": """
points = [
    {
        "resolver": names[r],
        "suite": s,
        "wrong": N.town(r, s)["wrong"],
        "filled": N.town(r, s)["filled"],
        "hits": N.town(r, s)["fill_hits"],
        "fill_cases": N.town(r, s)["fill_cases"],
    }
    for r in names
    for s in suites
]
show(story.tradeoff(points), "fig05_tradeoff")
""",
    "fig06": """
r1 = N.realistic_r1()
rows = [x for x in r1["by_noise"] if x["fill_cases"] >= 200]
base = next(x for x in rows if x["noise"] == "No damage added")
rate = base["fill_hits"] / base["fill_cases"]
rows = [x for x in rows if x is not base]
show(
    story.coverage_change(
        [x["noise"] for x in rows],
        [100 * (x["fill_hits"] / x["fill_cases"] - rate) for x in rows],
        [x["fill_cases"] for x in rows],
        rate,
    ),
    "fig06_coverage_by_noise",
)
""",
    "fig07": """
pair = ("Town left out", "ZIP of another town")
either = sum(1 for x in r1["wrong_noise_sets"] if any(p in x.split("|") for p in pair))
rows = [x for x in r1["by_noise"] if x["wrong"] > 0]
show(
    story.wrong_by_cause(
        [x["noise"] for x in rows], [x["wrong"] for x in rows], r1["town"]["wrong"], either, pair
    ),
    "fig07_r1_errors",
)
""",
    "fig08": """
gold, m1 = N.outside["gold_set"], N.outside["M1"]["gold_set"]
methods = [pt.NAMES["R1"], pt.NAMES["M1"], pt.NAMES["B1"], pt.NAMES["B2"], pt.NAMES["B0p"]]
counts = [gold["R1 (sealed)"], m1, gold["B1 fuzzy"], gold["B2 psgc"], gold["B0'"]]
show(
    story.gold_comparison(methods, [c["wrong"] for c in counts], [c["filled"] for c in counts]),
    "fig08_real_addresses",
)
""",
    "fig09": """
sweep = [x for x in N.switches["zip_sweep"] if x["suite"] == "realistic"]
show(
    story.zip_break_even(
        [float(x["wrong ZIPs"].rstrip("%")) / 100 for x in sweep],
        [x["cost, off"] for x in sweep],
        [x["cost, on"] for x in sweep],
    ),
    "fig09_zip_setting",
)
""",
}


def main() -> None:
    manuscript.build(TEXT, OUT, V, CODE, cwd=ROOT, html=True)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
