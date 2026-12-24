"""One address as a table: what each part was read as, what R1 resolved it to, and why.

    >>> from ph_address.explain import look_up
    >>> look_up("Purok 2, Brgy. Cristo Rey, Capas, Tarlac 2315")

Used by `notebooks/02_try_an_address.ipynb`. Everything runs locally; nothing is sent anywhere.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from functools import cache
from pathlib import Path
from typing import Any

import pandas as pd

from ph_address.normalize import normalize
from ph_address.parse import parse
from ph_address.reference.gazetteer import Gazetteer, load_gazetteer
from ph_address.reference.zips import load_zip_index
from ph_address.resolve import Resolver
from ph_address.text import key

COLUMNS = ["part", "read as", "resolved to", "PSGC code", "how"]

EVIDENCE = {
    "named": "the town's name is written, and nothing contradicts it",
    "named+zip": "several towns share the written name; the ZIP picks one",
    "named+barangay": "several towns share the written name; the barangay picks one",
    "barangay": "no town is written; the barangay's name is found in only one town",
    "zip": "only the ZIP settles it (the least reliable kind of evidence)",
    "none": "nothing in the text leaves exactly one town",
}


@cache
def _resolver(cautious: bool, strict_zip: bool = False) -> Resolver:
    return Resolver(cautious=cautious, strict_zip=strict_zip)


def _town_label(gaz: Gazetteer, code: str | None) -> str:
    if not code:
        return ""
    town = gaz.towns[code]
    return f"{town.name}, {town.province}" if town.province else f"{town.name}, Metro Manila"


def look_up(address: str, cautious: bool = True, strict_zip: bool = False) -> pd.DataFrame:
    """One row per part of the address: the parser's reading, R1's answer, its PSGC code and how
    it was settled. A blank answer means the text doesn't leave one place, not an error."""
    gaz = load_gazetteer()
    parsed = parse(normalize(address))
    found = _resolver(cautious, strict_zip).resolve(address)
    town = gaz.towns[found.town_code] if found.town_code else None
    barangay = gaz.barangays[found.barangay_code] if found.barangay_code else None

    # a Manila district written where a barangay would be ("SAMPALOC, MANILA")
    districts = {key(t.name): t for t in gaz.towns.values() if t.is_manila_district}
    written_district = districts.get(key(parsed.barangay or ""))
    if town is not None and town.name != "City of Manila":
        written_district = None

    if barangay:
        barangay_how = "found among the barangays of the resolved town"
    elif written_district is not None:
        barangay_how = "none read: the part is a district of Manila (see the district row)"
    elif not parsed.barangay:
        barangay_how = "no barangay read"
    elif town is None:
        barangay_how = (
            "left blank: the town isn't settled, and a barangay is read only in its town"
        )
    else:
        barangay_how = f"left blank: no barangay of {town.name} has that name"

    if town is not None:
        town_how = EVIDENCE.get(found.evidence, found.evidence)
    elif found.review_town_code:
        town_how = (
            f"left blank; for review: {_town_label(gaz, found.review_town_code)} (a lone town "
            "name with nothing to back it may be a barangay of a town left out)"
        )
    else:
        town_how = EVIDENCE["none"]

    if town is not None and town.province is None:
        province, province_code, province_how = "", "", "Metro Manila has no province"
    elif town is not None:
        province = town.province or ""
        province_code, province_how = town.province_code or "", "the resolved town's province"
    else:
        province = found.province or ""
        province_code = ""
        province_how = "read from the text" if province else "not settled"

    index = load_zip_index()
    zip_town = index.towns_by_zip.get(parsed.zip_code or "")
    if zip_town and parsed.zip_code in index.exact_zips:
        zip_how = f"PHLPost gives it to {_town_label(gaz, zip_town)}"
    elif zip_town:
        zip_how = (
            f"PHLPost gives it to {_town_label(gaz, zip_town)}, matched through its city or a "
            "close spelling: it backs a written town but fills none alone"
        )
    else:
        zip_how = "not in the ZIP list, or shared by several towns" if parsed.zip_code else ""

    district = gaz.towns.get(barangay.town_code) if barangay else written_district
    if district is not None and district.is_manila_district and written_district is district:
        district_row = [
            district.name,
            district.code,
            "written in the address; a district of Manila",
        ]
    elif district is not None and district.is_manila_district:
        district_row = [
            district.name,
            district.code,
            "the Manila district PSGC files the barangay under",
        ]
    else:
        district_row = ["", "", "not resolved: out of scope (see the notes below)"]

    rows = [
        [
            "site (house, street, building)",
            ", ".join(parsed.site),
            ", ".join(parsed.site),
            "",
            "split off and kept as written; not checked against any list",
        ],
        [
            "barangay",
            parsed.barangay or "",
            barangay.name if barangay else "",
            barangay.code if barangay else "",
            barangay_how,
        ],
        [
            "town or city",
            parsed.town or "",
            town.name if town else "",
            town.code if town else "",
            town_how,
        ],
        ["district", "", *district_row],
        ["province", parsed.province or "", province, province_code, province_how],
        [
            "region",
            parsed.region or "",
            gaz.region_of(town) if town else "",
            town.region_code if town else "",
            "the resolved town's region" if town else "",
        ],
        ["ZIP", parsed.zip_code or "", parsed.zip_code or "", "", zip_how],
    ]
    return pd.DataFrame(rows, columns=COLUMNS)


def look_up_many(
    addresses: Iterable[str], cautious: bool = True, strict_zip: bool = False
) -> pd.DataFrame:
    """One row per address: R1's barangay, town and province, the evidence, and any town held
    back for review."""
    gaz = load_gazetteer()
    rows = []
    for address in addresses:
        found = _resolver(cautious, strict_zip).resolve(address)
        town = gaz.towns[found.town_code] if found.town_code else None
        rows.append(
            {
                "address": address,
                "barangay": gaz.barangays[found.barangay_code].name if found.barangay_code else "",
                "town or city": town.name if town else "",
                "province": (town.province or "Metro Manila") if town else (found.province or ""),
                "evidence": found.evidence,
                "for review": _town_label(gaz, found.review_town_code),
            }
        )
    return pd.DataFrame(rows)


SWITCHES = {
    "cautious": (
        "On (default): a town named by a lone part with nothing to back it (no province, ZIP, "
        'barangay of that town, or "City") goes to the review column instead of being filled. '
        "Turn it off only for a source where every entry is known to end with its town."
    ),
    "strict_zip": (
        "Off (default): a ZIP with nothing else written still fills its town. On: a ZIP fills "
        "only when the province, Metro Manila, an agreeing town name or a rare barangay backs "
        "it; otherwise its town goes to the review column. Turn it on when your ZIPs are often "
        "wrong (see the break-even rate below)."
    ),
}


EFFECTS_FILE = Path(__file__).parent / "data" / "switch_effects.json"  # shipped with the package


@cache
def _effects() -> dict[str, Any]:
    return dict(json.loads(EFFECTS_FILE.read_text(encoding="utf-8")))


def compare_switches(
    addresses: Iterable[str], cautious: bool = True, strict_zip: bool = False
) -> pd.DataFrame:
    """For each address, the town under the default settings and under the chosen ones, and
    whether it changed. Only the chosen switches differ; everything else is R1 as released."""
    gaz = load_gazetteer()
    rows = []
    for address in addresses:
        before = _resolver(True, False).resolve(address)
        after = _resolver(cautious, strict_zip).resolve(address)
        rows.append(
            {
                "address": address,
                "default: town": _town_label(gaz, before.town_code),
                "default: for review": _town_label(gaz, before.review_town_code),
                "chosen: town": _town_label(gaz, after.town_code),
                "chosen: for review": _town_label(gaz, after.review_town_code),
                "changed": "yes" if before.town_code != after.town_code else "",
            }
        )
    return pd.DataFrame(rows)


def switch_effects() -> pd.DataFrame:
    """Measured town results of each setting on synthetic seed 3 (20,000 cases per suite), read
    from `data/switch_effects.json`. Recomputing takes minutes, so the numbers are stored."""
    data = _effects()
    rows = [
        {
            "suite": suite,
            "setting": setting,
            "recall": values["recall"],
            "wrong towns (of filled)": values["false_fill_rate"],
            "guesses": values["guess_rate"],
            "sent to review": f"{values['for_review']:,}",
            "cost (49 per wrong, 1 per blank)": f"{values['cost']:,}",
        }
        for suite, settings in data["suites"].items()
        for setting, values in settings.items()
    ]
    return pd.DataFrame(rows)


def zip_break_even() -> pd.DataFrame:
    """Town cost with the strict ZIP rule off and on, as the share of wrong ZIPs rises
    (synthetic seed 3, realistic and adversarial suites), from `data/switch_effects.json`."""
    data = _effects()
    return pd.DataFrame(data["zip_sweep"])
