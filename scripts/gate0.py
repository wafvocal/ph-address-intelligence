"""Gate 0: compare the generator's text with real street entries (docs/decisions.md).

Reproduces every number in the gate 0 record. Uses the calibration half of the PhilHealth set
only (data/real/philhealth/addresses.parquet, from `ph-address fetch-philhealth`), and 5,000
realistic cases on development seed 2.

    uv run python scripts/gate0.py
"""

import re

import pandas as pd

from ph_address.baselines.exact import ExactResolver
from ph_address.eval.intervals import wilson
from ph_address.eval.profile import DETECTORS, compare_with_generator
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.sources.philhealth import METRO_MANILA
from ph_address.synth.generator import GENERATOR_VERSION, generate
from ph_address.text import key

real = pd.read_parquet("data/real/philhealth/addresses.parquet")
calibration = real[real["half"] == "calibration"].copy()
cases, _ = generate(5000, seed=2, suite="realistic")
pd.set_option("display.width", 200)

print(f"Calibration half: {len(calibration):,} street entries; generator v{GENERATOR_VERSION}")
table = compare_with_generator(calibration["street"].tolist(), cases)
shown = table.assign(
    real=table["real"].map("{:.1%}".format),
    synthetic=table["synthetic"].map("{:.1%}".format),
    odds_ratio=table["odds_ratio"].map("{:.2f}".format),
)
print(
    shown[["feature", "real", "synthetic", "agrees", "odds_ratio", "agrees_by_odds"]].to_string(
        index=False
    )
)

# damage given an Ñ, on what each set actually has: the street column vs the whole entry
damage = DETECTORS["damaged letters (mojibake, ?, replacement char)"]
with_n_real = calibration["street"][calibration["street"].str.contains("[ÑñÃ�]", regex=True)]
with_n_synth = cases["text"][cases["clean_text"].str.contains("[Ññ]", regex=True)]
for name, texts in (("real street", with_n_real), ("synthetic entry", with_n_synth)):
    hits = int(texts.map(lambda t: bool(damage.search(t))).sum())
    print(f"damaged, given an Ñ ({name}): {wilson(hits, len(texts))}")

# B0 on the real rows; the town truth is the town column matched to PSGC in its province
gaz = load_gazetteer()
manila = next(t.code for t in gaz.towns.values() if t.name == "City of Manila")


def truth(row: pd.Series) -> str | None:
    province = None if row["province"] == METRO_MANILA else row["province"]
    name = re.sub(r"^CITY OF\s+|\s+CITY$", "", row["town"].strip().upper())
    found = {
        manila if t.is_manila_district else t.code
        for t in gaz.towns.values()
        if t.province == province and key(name) in {key(t.base), key(t.name)}
    }
    return found.pop() if len(found) == 1 else None


calibration["truth"] = calibration.apply(truth, axis=1)
print(f"town column matched to PSGC: {calibration['truth'].notna().mean():.1%}")
scored = calibration[calibration["truth"].notna()]
b0 = ExactResolver()
layouts = {
    "street only": scored["street"],
    "street, town, province heading": scored["street"]
    + ", "
    + scored["town"]
    + ", "
    + scored["heading"].fillna(""),
    "street, town": scored["street"] + ", " + scored["town"],
}
for name, texts in layouts.items():
    predicted = [b0.resolve(text)["pred_city_code"] for text in texts]
    filled = [(p, t) for p, t in zip(predicted, scored["truth"], strict=True) if p]
    wrong = sum(p != t for p, t in filled)
    share = len(filled) / len(scored)
    print(f"B0, {name}: fills {share:.1%}; false-fill {wilson(wrong, len(filled))}")

# OpenStreetMap: real residential site detail (house numbers, blocks and lots, subdivisions)
# against the generator's site parts. Volunteers enter OSM addresses field by field, so only
# the structural features are compared, never typing style (case, commas, damage).
import json  # noqa: E402

from ph_address.eval.profile import compare  # noqa: E402

osm = pd.read_parquet("data/real/osm/addresses.parquet")
osm_cal = osm[osm["half"] == "calibration"]
SITE_SLOTS = {
    "house_no",
    "unit",
    "floor",
    "building",
    "establishment",
    "street",
    "block_lot",
    "phase",
    "subdivision",
    "purok",
    "sitio",
}


def site_text(clean: str, spans: str) -> str:
    return ", ".join(clean[s:e] for s, e, slot in json.loads(spans) if slot in SITE_SLOTS)


synthetic_site = [
    site_text(t, s) for t, s in zip(cases["clean_text"], cases["spans"], strict=True)
]
structural = [
    "a house or lot number",
    "block and lot (BLK, LOT)",
    "purok, sitio or zone",
    "street word (ST., AVE., RD., HI-WAY)",
    "subdivision or village",
]
osm_table = compare(osm_cal["site"].tolist(), synthetic_site)
osm_table = osm_table[osm_table["feature"].isin(structural)]
print(f"\nOpenStreetMap calibration half: {len(osm_cal):,} addresses (site parts only)")
print(
    osm_table.assign(
        real=osm_table["real"].map("{:.1%}".format),
        synthetic=osm_table["synthetic"].map("{:.1%}".format),
        odds_ratio=osm_table["odds_ratio"].map("{:.2f}".format),
    )[["feature", "real", "synthetic", "odds_ratio", "agrees_by_odds"]].to_string(index=False)
)

# Overture: street lines typed by businesses themselves (mostly on their Meta pages), a sample
# of 20,000 from the calibration half, compared like the PhilHealth street column
overture = pd.read_parquet("data/real/overture/addresses.parquet")
overture_cal = overture[overture["half"] == "calibration"].sample(20000, random_state=1)
overture_table = compare_with_generator(overture_cal["freeform"].tolist(), cases)
print(f"\nOverture calibration half: a sample of {len(overture_cal):,} typed address lines")
print(
    overture_table.assign(
        real=overture_table["real"].map("{:.1%}".format),
        synthetic=overture_table["synthetic"].map("{:.1%}".format),
        odds_ratio=overture_table["odds_ratio"].map("{:.2f}".format),
    )[["feature", "real", "synthetic", "odds_ratio", "agrees_by_odds"]].to_string(index=False)
)
