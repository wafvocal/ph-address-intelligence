"""Write and run the technical report's appendices from their manuscripts.

reports/appendix_a.md becomes reports/01_baseline_benchmark.ipynb (the exact-matching baseline)
and reports/appendix_b.md becomes reports/02_resolver_r1.ipynb (R1 in detail). Like main.ipynb,
they read committed results only (`ph_address.viz.story_data`), so they run from a clean clone
and never regenerate the hold-out set.

    uv run python reports/build_appendices.py
"""

from __future__ import annotations

from pathlib import Path

from ph_address.viz import manuscript
from ph_address.viz.story_data import interval, load

ROOT = Path(__file__).resolve().parents[1]
N = load()
SUITES = ("realistic", "adversarial", "shifted")
FIELDS = ("town", "barangay", "province")
LABELS = ("fill", "either", "abstain")
H = N.holdout["suites"]


def pct(x: float, digits: int = 1) -> str:
    return f"{100 * x:.{digits}f}%"


def k(x: float) -> str:
    return f"{x:.1f}" if x < 10 else f"{x:.0f}"


def field_metrics(resolver: str, suite: str, field: str) -> dict[str, dict]:
    return {m["metric"]: m for m in H[suite]["resolvers"][resolver]["fields"][field]}


def wrong(resolver: str, suite: str, field: str) -> float:
    return 1000 * field_metrics(resolver, suite, field)["False-fill rate"]["rate"]


def field_row(resolver: str, suite: str, field: str) -> str:
    m = field_metrics(resolver, suite, field)
    ff, g, c, e = m["False-fill rate"], m["Guess rate"], m["Recall"], m["Either coverage"]
    return (
        f"{k(1000 * ff['rate'])} [{k(1000 * ff['low'])}, {k(1000 * ff['high'])}] | "
        f"{k(1000 * (ff.get('high_clustered') or ff['high']))} | "
        f"{pct(g['rate'])} [{pct(g['low'])}, {pct(g['high'])}] | "
        f"{pct(c['rate'])} [{pct(c['low'])}, {pct(c['high'])}] | {pct(e['rate'])}"
    )


def group_row(label: str, x: dict) -> str:
    c, clo, chi = interval(x["fill_hits"], x["fill_cases"])
    _, wlo, whi = interval(x["wrong"], x["filled"])
    rate = 1000 * x["wrong"] / x["filled"] if x["filled"] else 0.0
    return (
        f"| {label} | {x['fill_cases']:,} | {pct(c)} [{pct(clo)}, {pct(chi)}] | "
        f"{x['filled']:,} | {x['wrong']} | {k(rate)} [{k(1000 * wlo)}, {k(1000 * whi)}] |"
    )


# ---- Appendix A ------------------------------------------------------------------------------

b0_noise = H["realistic"]["resolvers"]["B0"]["by_noise"]
b0_base = next(x for x in b0_noise if x["noise"] == "No damage added")
b0_base_cov = b0_base["fill_hits"] / b0_base["fill_cases"]


r1_noise = H["realistic"]["resolvers"]["R1"]["by_noise"]
r1_base = next(x for x in r1_noise if x["noise"] == "No damage added")
r1_max_drop = max(  # the kinds main-report Figure 6 plots: at least 200 identified towns
    r1_base["fill_hits"] / r1_base["fill_cases"] - x["fill_hits"] / x["fill_cases"]
    for x in r1_noise
    if x["fill_cases"] >= 200 and x is not r1_base
)


def b0_drop(kind: str) -> str:
    x = next(x for x in b0_noise if x["noise"] == kind)
    return f"{100 * (b0_base_cov - x['fill_hits'] / x['fill_cases']):.0f}"


STAFF = {
    "correct": "Correct as written",
    "correct_variant": "Correct, spelled differently",
    "blank": "Blank",
    "nearby_wrong": "A neighboring town",
    "copy_paste": "Copied from another row",
    "typo": "Misspelled",
    "homonym_wrong": "Another town of the same name",
    "stale_region": "Correct town, outdated region",
}

A = {
    "table_a1": "\n".join(
        f"| {s.capitalize()} | {f.capitalize()} | "
        + " | ".join(
            pct(H[s]["expectations"][f].get(e, 0.0)) for e in ("fill", "either", "abstain")
        )
        + " |"
        for s in SUITES
        for f in FIELDS
    ),
    "table_a2": "\n".join(
        f"| {s.capitalize()} | {name} | {f.capitalize()} | {field_row(r, s, f)} |"
        for s in SUITES
        for r, name in (("B0", "Exact match"), ("B0p", "Corrected exact match"))
        for f in FIELDS
    ),
    "table_a3": "\n".join(
        f"| {label} | "
        + " | ".join(pct(H[s]["staff_errors"].get(key, 0.0)) for s in SUITES)
        + " |"
        for key, label in STAFF.items()
    ),
    "b0_town_real": k(wrong("B0", "realistic", "town")),
    "b0_brgy_real": k(wrong("B0", "realistic", "barangay")),
    "b0_prov_real": k(wrong("B0", "realistic", "province")),
    "b0p_town_real": k(wrong("B0p", "realistic", "town")),
    "b0p_brgy_real": k(wrong("B0p", "realistic", "barangay")),
    "b0_prov_adv": k(wrong("B0", "adversarial", "province")),
    "b0_town_shift": k(wrong("B0", "shifted", "town")),
    "b0_town_adv": k(wrong("B0", "adversarial", "town")),
    "b0_town_wilson": k(
        1000 * field_metrics("B0", "realistic", "town")["False-fill rate"]["high"]
    ),
    "b0_town_clustered": k(
        1000 * field_metrics("B0", "realistic", "town")["False-fill rate"]["high_clustered"]
    ),
    "b0_base_cov": pct(b0_base_cov, 0),
    "b0_short_drop": b0_drop("City short form (QC, GENSAN)"),
    "b0_old_drop": b0_drop("An old address in the same cell"),
    "r1_max_drop": f"{100 * r1_max_drop:.1f}",
    "staff_correct": pct(H["realistic"]["staff_errors"]["correct"], 0),
    "staff_variant": pct(H["realistic"]["staff_errors"]["correct_variant"], 0),
}

SETUP = '''
from pathlib import Path

from IPython.display import Image, display

from ph_address.viz import plotly_theme as pt
from ph_address.viz import story
from ph_address.viz.story_data import load

N = load()  # committed results only (see the main report, Section 12)
H = N.holdout["suites"]
FIGURES = Path("../figures")
FIELDS = {"town": "Town", "barangay": "Barangay", "province": "Province"}


def show(fig, name):
    """Save the figure as PNG (shown here and on GitHub) and as interactive HTML."""
    png = pt.save(fig, FIGURES / f"{name}.png")
    fig.write_html(FIGURES / f"{name}.html", include_plotlyjs="cdn", full_html=True, div_id=name)
    display(Image(filename=str(png), width=900))


def wrong(resolver, suite, field):
    rows = H[suite]["resolvers"][resolver]["fields"][field]
    return 1000 * next(m for m in rows if m["metric"] == "False-fill rate")["rate"]
'''

CODE_A = {
    "figa1": SETUP
    + """

suites = ["realistic", "adversarial", "shifted"]
values = {(s.capitalize(), FIELDS[f]): wrong("B0", s, f) for s in suites for f in FIELDS}
show(
    story.panel_bars(
        [s.capitalize() for s in suites],
        list(FIELDS.values()),
        values,
        title="Most of exact matching's errors fall in the town field",
        subtitle="Wrong values per 1,000 values filled by exact matching, by field and test suite",
        source="Source: synthetic hold-out set, 50,000 addresses per suite.",
        error_panel="Town",
    ),
    "figA1_exact_match_fields",
)
""",
    "figa2": """
b0 = H["realistic"]["resolvers"]["B0"]
rows = [x for x in b0["by_noise"] if x["fill_cases"] >= 200]
base = next(x for x in rows if x["noise"] == "No damage added")
rate = base["fill_hits"] / base["fill_cases"]
rows = [x for x in rows if x is not base]
show(
    story.coverage_change(
        [x["noise"] for x in rows],
        [100 * (x["fill_hits"] / x["fill_cases"] - rate) for x in rows],
        [x["fill_cases"] for x in rows],
        rate,
        subject="exact matching",
        title="City short forms cost exact matching the most coverage: 70 points",
    ),
    "figA2_exact_match_damage",
)
""",
}

# ---- Appendix B ------------------------------------------------------------------------------

R1 = H["realistic"]["resolvers"]["R1"]
regions = sorted(R1["by_region"], key=lambda r: r["region"])
cov = {r["region"]: r["fill_hits"] / r["fill_cases"] for r in regions}
lo_region, hi_region = min(cov, key=cov.get), max(cov, key=cov.get)
noise = sorted(R1["by_noise"], key=lambda x: -x["fill_cases"])
prov_adv = field_metrics("R1", "adversarial", "province")["False-fill rate"]
prof_cov = [p["fill_hits"] / p["fill_cases"] for p in R1["by_profile"]]
prof_wrong = [1000 * p["wrong"] / p["filled"] for p in R1["by_profile"]]
zip_damage = next(x for x in R1["by_noise"] if x["noise"] == "ZIP of another town")


def noise_row(x: dict) -> str:
    cov_all = pct(x["fill_hits"] / x["fill_cases"]) if x["fill_cases"] else "not applicable"
    cov_alone = (
        pct(x["alone_fill_hits"] / x["alone_fill_cases"])
        if x["alone_fill_cases"]
        else "not applicable"
    )
    return (
        f"| {x['noise']} | {x['fill_cases']:,} | {cov_all} | {x['alone_fill_cases']:,} | "
        f"{cov_alone} | {x['wrong']} |"
    )


B = {
    "r1_town_real": k(wrong("R1", "realistic", "town")),
    "r1_brgy_real": k(wrong("R1", "realistic", "barangay")),
    "r1_prov_real": k(wrong("R1", "realistic", "province")),
    "r1_prov_adv": k(1000 * prov_adv["rate"]),
    "r1_prov_adv_clustered": k(1000 * prov_adv["high_clustered"]),
    "table_b1": "\n".join(
        f"| {s.capitalize()} | {f.capitalize()} | {field_row('R1', s, f)} |"
        for s in SUITES
        for f in FIELDS
    ),
    "regions_n": str(len(regions)),
    "cov_min": pct(cov[lo_region]),
    "cov_min_region": lo_region,
    "cov_max": pct(cov[hi_region]),
    "cov_max_region": hi_region,
    "wrong_max": str(max(r["wrong"] for r in regions)),
    "table_b2": "\n".join(group_row(r["region"], r) for r in regions),
    "table_b3": "\n".join(
        group_row(p["profile"].capitalize(), p)
        for p in sorted(R1["by_profile"], key=lambda p: p["profile"])
    ),
    "table_b4": "\n".join(noise_row(x) for x in noise),
    "prof_cov_lo": pct(min(prof_cov)),
    "prof_cov_hi": pct(max(prof_cov)),
    "prof_wrong_lo": k(min(prof_wrong)),
    "prof_wrong_hi": k(max(prof_wrong)),
    "zip_damage_wrong": str(zip_damage["wrong"]),
    "zip_damage_cases": str(zip_damage["fill_cases"]),
    "g2_wrong": str(N.gold[2].wrong),
    "g2_filled": str(N.gold[2].filled),
}

CODE_B = {
    "figb1": SETUP
    + """

methods = {"B0": pt.NAMES["B0"], "B0p": pt.NAMES["B0p"], "R1": pt.NAMES["R1"]}
values = {
    (methods[r], FIELDS[f]): wrong(r, "realistic", f) for r in methods for f in FIELDS
}
show(
    story.panel_bars(
        list(methods.values()),
        list(FIELDS.values()),
        values,
        title="R1's province errors exceed its town and barangay errors",
        subtitle="Wrong values per 1,000 values filled, realistic suite, by field and method",
        source="Source: synthetic hold-out set, realistic suite, 50,000 addresses.",
        focus=pt.NAMES["R1"],
    ),
    "figB1_fields_by_method",
)
""",
}


def main() -> None:
    reports = ROOT / "reports"
    for text, out, values, code in (
        ("appendix_a.md", "01_baseline_benchmark.ipynb", A, CODE_A),
        ("appendix_b.md", "02_resolver_r1.ipynb", B, CODE_B),
    ):
        manuscript.build(reports / text, reports / out, values, code, cwd=reports)
        print(f"wrote reports/{out}")


if __name__ == "__main__":
    main()
