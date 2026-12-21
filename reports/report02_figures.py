"""Render report 02's figures from report02_data (run from the repository root)."""

import sys

sys.path.insert(0, "reports")

from report02_data import M  # noqa: E402

from ph_address.viz import charts  # noqa: E402
from ph_address.viz import compare_charts as cc  # noqa: E402

SRC = ("Source: ph-address-intelligence synthetic benchmark, development seed 2, "
       "50,000 addresses per suite")
town = M[(M.field == "town") & M.metric.isin(["False-fill rate", "Guess rate"])].copy()
town["metric"] = town.metric.map({"False-fill rate": "Wrong towns, share of towns filled",
                                  "Guess rate": "Guesses, share of ambiguous addresses"})
town = town.sort_values("metric", key=lambda m: m.str.startswith("Guesses"))
charts.save(cc.error_rates(
    town, title="R1 gets 1 in 500 of the towns it fills wrong; exact matching, 1 in 5",
    subtitle="Town errors by resolver and suite, with 95% intervals; the dashed red line is the 2% target",
    source=SRC), "reports/figures/r1_error_rates.png")
wide = (M[M.field == "town"].pivot_table(index=["resolver", "suite"], columns="metric", values="rate")
        .reset_index().rename(columns={"False-fill rate": "ff", "Recall": "recall"}))
charts.save(cc.tradeoff(
    wide, title="Only R1 reaches the target zone, on every suite",
    subtitle="Town recall against town false-fill rate, by resolver and suite", source=SRC),
    "reports/figures/r1_tradeoff.png")

from report02_data import by_noise, by_profile, by_region, evidence  # noqa: E402

SRC_R = ("Source: ph-address-intelligence synthetic benchmark, realistic suite, development "
         "seed 2, 50,000 addresses")
overall = float((by_region["rate"] * by_region["n"]).sum() / by_region["n"].sum())
low_regions = by_region[by_region["high"] < overall].sort_values("rate")
REGION_TITLE = (
    f"R1's town recall is below average in {len(low_regions)} regions, lowest in "
    f"{low_regions.iloc[0]['region']} ({low_regions.iloc[0]['rate']:.0%})"
    if len(low_regions) else "R1's town recall is about the same in every region")
charts.save(cc.dot_ranking(
    by_region, "region",
    title=REGION_TITLE,
    subtitle="R1 town recall on addresses whose town the text settles, by region, 95% intervals",
    source=SRC_R, reference=overall, reference_label=f"all regions {overall:.0%}"),
    "reports/figures/r1_recall_by_region.png")
NOISE = {"none": "No content noise", "typo_barangay": "Typo in barangay",
         "typo_town": "Typo in town", "drop_province": "Province left out",
         "drop_town": "Town left out", "saint_abbreviation": "STA. / STO.",
         "numeral_digits": "II written as 2", "numeral_ocr": "II misread as 11",
         "reduplication_variant": "LAPU LAPU spelling", "town_short_form": "City short form (QC, GENSAN, CDO)",
         "repeated_part": "Town written twice", "old_address": "Old address in the cell",
         "wrong_metro_manila": "Metro Manila wrongly added", "placeholder": "Placeholder entry"}
worst = by_noise.sort_values("rate").iloc[0]
NOISE_TITLE = (
    f"{NOISE.get(worst['noise'], worst['noise'])} costs R1 the most town recall"
    f" ({worst['rate']:.0%})" if worst["high"] < overall
    else "No kind of noise costs R1 significant town recall; it misses about 1 town in 9 regardless")
ev = evidence.set_index("evidence")
EVIDENCE_TITLE = (f"Fills on a named town are right {ev.loc['named', 'precision']:.1%} of the time;"
                  f" on a barangay alone, {ev.loc['barangay', 'precision']:.1%}")
noise_named = by_noise.assign(noise=by_noise["noise"].map(lambda n: NOISE.get(n, n)))
charts.save(cc.dot_ranking(
    noise_named, "noise",
    title=NOISE_TITLE,
    subtitle="R1 town recall on settled addresses, by the content noise in them, 95% intervals",
    source=SRC_R, reference=overall, reference_label=f"all {overall:.0%}"),
    "reports/figures/r1_recall_by_noise.png")
prof = by_profile.set_index("profile")["rate"]
PROFILE_TITLE = (f"R1 recalls rural towns slightly less often: {prof['rural']:.0%},"
                 f" against {prof['commercial']:.0%} for commercial")
charts.save(cc.dot_ranking(
    by_profile.assign(profile=by_profile["profile"].str.capitalize()), "profile",
    title=PROFILE_TITLE,
    subtitle="R1 town recall on settled addresses, by kind of place, 95% intervals",
    source=SRC_R, reference=overall, reference_label=f"all {overall:.0%}"),
    "reports/figures/r1_recall_by_profile.png")
names = {"named": "Town named", "named+zip": "Shared name, ZIP decides",
         "named+barangay": "Shared name, barangay decides",
         "barangay": "Only a barangay written"}
evidence_view = evidence.assign(evidence=evidence["evidence"].map(names), n=evidence["fills"],
                                rate=evidence["precision"])
charts.save(cc.dot_ranking(
    evidence_view, "evidence", title=EVIDENCE_TITLE, lower=0.95, labels_left=True,
    subtitle="Precision of R1's town fills on the realistic suite, by the evidence they rest on, "
             "95% intervals; n is the number of fills",
    source=SRC_R), "reports/figures/r1_evidence.png")
