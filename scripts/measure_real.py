"""Real-data figures quoted in docs/NUMBERS.md and docs/decisions.md (22 December 2026).

1. Wrong ZIPs: of the ZIPs that end a PhilHealth street entry and name one town in the ZIP
   index, the share that name another town than the facility's listed one. A four-digit number
   anywhere else is usually a house number, so only a ZIP at the very end counts. This measures
   the data, not R1, so both halves are used.
2. R1 cautious against permissive, per half and layout (street only; street and town; street,
   town and province), as `scripts/score_real.py` scores them. The calibration half was used to
   design cautious mode; the scoring half wasn't.

    uv run python scripts/measure_real.py
"""

import re

import pandas as pd

from ph_address.eval.intervals import wilson
from ph_address.reference.gazetteer import load_gazetteer
from ph_address.reference.zips import load_zip_index
from ph_address.resolve import Resolver
from ph_address.sources.philhealth import METRO_MANILA
from ph_address.text import key

gaz, zips = load_gazetteer(), load_zip_index()
manila = next(t.code for t in gaz.towns.values() if t.name == "City of Manila")


def city(code: str) -> str:
    return manila if gaz.towns[code].is_manila_district else code


def truth(row: pd.Series) -> str | None:
    province = None if row["province"] == METRO_MANILA else row["province"]
    name = re.sub(r"\s*\(.*\)$", "", row["town"].strip().upper())
    name = re.sub(r"^CITY OF\s+|\s+CITY$", "", name)
    found = {
        city(t.code)
        for t in gaz.towns.values()
        if t.province == province and key(name) in {key(t.base), key(t.name)}
    }
    return found.pop() if len(found) == 1 else None


rows = pd.read_parquet("data/real/philhealth/addresses.parquet")
rows["truth"] = rows.apply(truth, axis=1)
scored = rows[rows["truth"].notna()].copy()


def show(label: str, k: int, n: int) -> str:
    w = wilson(k, n)
    return f"{label} {k}/{n} = {w.estimate:.1%} [{w.low:.1%}, {w.high:.1%}]"


print("1. ZIPs that end an entry")
ending = scored["street"].str.extract(r"(?<!\d)(\d{4})\W*$")[0]
named = ending.map(lambda z: city(zips.towns_by_zip[z]) if z in zips.towns_by_zip else None)
for half in ("calibration", "scoring", None):
    pick = scored["half"] == half if half else scored["half"].notna()
    have = pick & named.notna()
    wrong = int((named[have] != scored.loc[have, "truth"]).sum())
    print(
        "  ",
        show(f"{half or 'both'}: wrong", wrong, int(have.sum())),
        f"({int((pick & ending.notna() & named.isna()).sum())} ending ZIPs not in the index)",
    )

print("2. R1 cautious and permissive")
layouts = {
    "street only": lambda d: d["street"],
    "street, town": lambda d: d["street"] + ", " + d["town"],
    "street, town, province": lambda d: (
        d["street"] + ", " + d["town"] + ", " + d["heading"].fillna("")
    ),
}
for half in ("calibration", "scoring"):
    part = scored[scored["half"] == half]
    for cautious in (False, True):
        r1 = Resolver(gaz, cautious=cautious)
        for name, build in layouts.items():
            found = [r1.resolve(text) for text in build(part)]
            fills = [
                (f.town_code, t) for f, t in zip(found, part["truth"], strict=True) if f.town_code
            ]
            wrong = sum(p != t for p, t in fills)
            right = len(fills) - wrong
            review = sum(f.review_town_code is not None for f in found)
            mode = "cautious" if cautious else "permissive"
            print(
                f"   {half:11} {mode:10} {name:24}",
                show("wrong fills", wrong, len(fills)),
                f"| right {right}, recall {right / len(part):.1%} | to review {review}",
            )
