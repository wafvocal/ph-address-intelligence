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

# OpenStreetMap and Overture, compared like for like and separately inside and outside Metro
# Manila (the halves are unbalanced, and site detail differs sharply between the two).
import json  # noqa: E402

from ph_address.eval.profile import compare  # noqa: E402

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
STRUCTURAL = [
    "a house or lot number",
    "block and lot (BLK, LOT)",
    "purok, sitio or zone",
    "subdivision or village",
    "barangay label (BRGY, BGY, BARANGAY)",
]
spans = [json.loads(s) for s in cases["spans"]]
has_street = [any(slot == "street" for _a, _b, slot in sp) for sp in spans]
ncr_synth = cases["truth_province"].isna().tolist()


def site_text(clean: str, sp: list) -> str:
    return ", ".join(clean[a:b] for a, b, slot in sp if slot in SITE_SLOTS)


def show(title: str, real_texts: list[str], synth_texts: list[str], features: list[str]) -> None:
    table = compare(real_texts, synth_texts)
    table = table[table["feature"].isin(features)]
    print(f"\n{title}: real {len(real_texts):,}, synthetic {len(synth_texts):,}")
    print(
        table.assign(
            real=table["real"].map("{:.1%}".format),
            synthetic=table["synthetic"].map("{:.1%}".format),
            rate_ratio=(table["synthetic"] / table["real"]).map("{:.1f}".format),
            odds_ratio=table["odds_ratio"].map("{:.2f}".format),
        )[
            ["feature", "real", "synthetic", "rate_ratio", "odds_ratio", "agrees_by_odds"]
        ].to_string(index=False)
    )


def is_ncr(codes: pd.Series) -> pd.Series:
    return codes.map(lambda c: isinstance(c, str) and gaz.towns[c].province is None)


for name in ("osm", "overture"):
    real_set = pd.read_parquet(f"data/real/{name}/addresses.parquet")
    cal = real_set[real_set["half"] == "calibration"]
    column = "site" if name == "osm" else "freeform"
    for area, real_mask, synth_mask in (
        ("Metro Manila", is_ncr(cal["town_code"]), ncr_synth),
        ("outside Metro Manila", ~is_ncr(cal["town_code"]), [not n for n in ncr_synth]),
    ):
        # OSM's query keeps features with a street, so compare with generated cases that have one
        keep = [m and (h or name != "osm") for m, h in zip(synth_mask, has_street, strict=True)]
        # OSM's site tags hold no barangay, so its site text is compared with the generator's
        # site parts; Overture's lines run up to the town, so with the text before the town
        from ph_address.eval.profile import street_part

        piece = site_text if name == "osm" else street_part
        synth = [
            piece(t, sp) for t, sp, k in zip(cases["clean_text"], spans, keep, strict=True) if k
        ]
        features = [f for f in STRUCTURAL if name != "osm" or not f.startswith("barangay")]
        show(f"{name}, {area}", cal.loc[real_mask, column].tolist(), synth, features)
