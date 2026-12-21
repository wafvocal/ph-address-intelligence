"""Score the resolvers on real addresses: the PhilHealth scoring half, used once per release.

Each facility's listed municipality, matched to PSGC within its province, is the town truth.
Rows whose listing doesn't match exactly one PSGC town are left out. Three layouts of the same
entry: the street column alone (the town has to come from the barangay or ZIP, if any), street
and town, and street, town and the province heading. Real data has no ambiguity labels, so a
wrong fill and a guess can't be told apart here: every fill that isn't the listed town counts
as wrong.

    uv run python scripts/score_real.py
"""

import re

import pandas as pd

from ph_address.baselines.exact import ExactResolver
from ph_address.eval.intervals import wilson
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.resolve import Resolver
from ph_address.sources.philhealth import METRO_MANILA
from ph_address.text import key

gaz = load_gazetteer()
manila = next(t.code for t in gaz.towns.values() if t.name == "City of Manila")


def truth(row: pd.Series) -> str | None:
    province = None if row["province"] == METRO_MANILA else row["province"]
    name = re.sub(r"\s*\(.*\)$", "", row["town"].strip().upper())  # "CALANASAN (BAYAG)"
    name = re.sub(r"^CITY OF\s+|\s+CITY$", "", name)
    found = {
        manila if t.is_manila_district else t.code
        for t in gaz.towns.values()
        if t.province == province and key(name) in {key(t.base), key(t.name)}
    }
    return found.pop() if len(found) == 1 else None


rows = pd.read_parquet("data/real/philhealth/addresses.parquet")
scoring = rows[rows["half"] == "scoring"].copy()
scoring["truth"] = scoring.apply(truth, axis=1)
scored = scoring[scoring["truth"].notna()]
print(f"scoring half: {len(scoring):,} rows, {len(scored):,} with a listed town matched to PSGC")

layouts = {
    "street only": scored["street"],
    "street, town": scored["street"] + ", " + scored["town"],
    "street, town, province": scored["street"]
    + ", "
    + scored["town"]
    + ", "
    + scored["heading"].fillna(""),
}
r1 = Resolver(gaz)
b0, b0p = ExactResolver(gaz), ExactResolver(gaz, skip_province_part=True)  # built once
resolvers = {
    "B0": lambda t: b0.resolve(t)["pred_city_code"],
    "B0'": lambda t: b0p.resolve(t)["pred_city_code"],
    "R1": lambda t: r1.resolve(t).town_code,
}
out = []
for layout, texts in layouts.items():
    for name, run in resolvers.items():
        predicted = [run(text) for text in texts]
        filled = [(p, t) for p, t in zip(predicted, scored["truth"], strict=True) if p]
        right = sum(p == t for p, t in filled)
        ff = wilson(len(filled) - right, len(filled))
        rec = wilson(right, len(scored))
        out.append(
            {
                "layout": layout,
                "resolver": name,
                "fills": len(filled),
                "false_fill": ff.estimate,
                "ff_low": ff.low,
                "ff_high": ff.high,
                "recall": rec.estimate,
                "rec_low": rec.low,
                "rec_high": rec.high,
            }
        )
        print(f"{layout:24} {name:3} fills {len(filled):5,}  false-fill {ff}  recall {rec}")
pd.DataFrame(out).to_csv("data/real/philhealth/scores.csv", index=False)
