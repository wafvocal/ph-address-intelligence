"""OpenStreetMap addresses in the Philippines as a second real source (see DATA_SOURCES.md).

One Overpass API query returns the address tags of every feature with a street and a city
(`QUERY`), as tab-separated text. These are address parts that volunteers entered field by field,
not address cells typed by customers, so they test how much site detail (house numbers, blocks
and lots, subdivisions) real addresses carry, not how people type.

The download is checked against `osm.json` like the PhilHealth lists. OSM data is under the Open
Database License: anything derived from it that's published must stay under the ODbL, so the
project publishes the code and aggregate figures, never the extracted rows. No personal data is
kept: only address tags are requested.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer
from ph_address.text import key

MANIFEST = Path(__file__).with_name("osm.json")
RAW = Path("data/raw/osm/addresses.tsv")
ENDPOINT = "https://overpass-api.de/api/interpreter"
USER_AGENT = "ph-address-intelligence (research)"
TAGS = (
    "addr:housenumber",
    "addr:street",
    "addr:place",
    "addr:neighbourhood",
    "addr:quarter",
    "addr:district",
    "addr:subdistrict",
    "addr:city",
    "addr:province",
    "addr:postcode",
    "addr:full",
)
QUERY = (
    "[out:csv(::type,::id," + ",".join(f'"{tag}"' for tag in TAGS) + ';true;"\\t")]'
    "[timeout:900];"
    'area["ISO3166-1"="PH"][admin_level=2]->.ph;'
    'nwr["addr:street"]["addr:city"](area.ph);out tags;'
)
# parts that sit below the barangay in an address: what a form's street column would hold
SITE_TAGS = ("addr:housenumber", "addr:street", "addr:place", "addr:neighbourhood")


class SourceError(ValueError):
    """A download that doesn't match the recorded version."""


def manifest() -> dict[str, object]:
    data: dict[str, object] = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return data


def fetch(raw: Path = RAW) -> Path:
    """Run the recorded query unless a copy matching the manifest's checksum is already there.
    OSM changes every minute, so a new download is a new version on purpose: the command
    refuses it until the manifest is updated."""
    expected = manifest()["sha256"]
    if raw.exists() and hashlib.sha256(raw.read_bytes()).hexdigest() == expected:
        return raw
    raw.parent.mkdir(parents=True, exist_ok=True)
    body = urllib.parse.urlencode({"data": QUERY}).encode()
    request = urllib.request.Request(ENDPOINT, data=body, headers={"User-Agent": USER_AGENT})
    partial = raw.with_name(raw.name + ".part")
    with urllib.request.urlopen(request, timeout=1800) as response:
        partial.write_bytes(response.read())
    digest = hashlib.sha256(partial.read_bytes()).hexdigest()
    partial.replace(raw.with_name(raw.name + f".{digest[:12]}"))
    raise SourceError(
        f"a new OSM download was saved as {raw.name}.{digest[:12]}; it differs from the "
        "recorded version (OSM changes constantly). Review it and record its checksum in "
        "osm.json to use it."
    )


def _province_lookup(gaz: Gazetteer) -> dict[str, str]:
    return {key(province): province for province in gaz.towns_by_province}


def _town_index(gaz: Gazetteer) -> dict[str, list[tuple[str, str | None, bool]]]:
    """Name key -> (city-level code, province, is a city) of every town with that name."""
    manila = next((t.code for t in gaz.towns.values() if t.name == "City of Manila"), None)
    index: dict[str, list[tuple[str, str | None, bool]]] = {}
    for town in gaz.towns.values():
        code = manila if town.is_manila_district and manila else town.code
        for name in {key(town.base), key(town.name)}:
            index.setdefault(name, []).append((code, town.province, town.is_city))
    return index


def _town_code(
    city: str,
    province: object,
    postcode: str,
    index: dict[str, list[tuple[str, str | None, bool]]],
    zip_town: dict[str, str],
) -> str | None:
    """The PSGC town an OSM city tag names: matched by name; city wording ("QUEZON CITY") keeps
    only cities; a tagged province, then the postcode, choose among towns of the same name.
    None unless exactly one town fits. Manila districts count as the City of Manila."""
    upper = city.strip().upper()
    name = re.sub(r"^CITY OF\s+|\s+CITY$", "", upper)
    found = {
        (code, is_city)
        for code, town_province, is_city in index.get(key(name), [])
        if not isinstance(province, str) or town_province == province  # NaN counts as none
    }
    if name != upper:
        found = {item for item in found if item[1]}
    codes = {code for code, _ in found}
    if len(codes) > 1 and zip_town.get(postcode) in codes:
        codes = {zip_town[postcode]}
    return codes.pop() if len(codes) == 1 else None


def extract(raw: Path, gaz: Gazetteer) -> pd.DataFrame:
    """One row per OSM feature: the site part (house number, street, place), the town truth
    matched to PSGC, and a half. Features whose town can't be matched are kept with no code."""
    frame = pd.read_csv(raw, sep="\t", dtype=str, keep_default_na=False, quoting=3)
    provinces = _province_lookup(gaz)
    frame["province"] = frame["addr:province"].map(lambda p: provinces.get(key(p)) if p else None)
    from ph_address.reference.zips import load_zip_index

    index = _town_index(gaz)
    manila = next((t.code for t in gaz.towns.values() if t.name == "City of Manila"), None)
    zip_town = {
        zip_code: manila if gaz.towns[code].is_manila_district and manila else code
        for zip_code, code in load_zip_index().towns_by_zip.items()
    }
    frame["town_code"] = [
        _town_code(city, province, postcode, index, zip_town)
        for city, province, postcode in zip(
            frame["addr:city"], frame["province"], frame["addr:postcode"], strict=True
        )
    ]
    frame["site"] = frame[list(SITE_TAGS)].apply(
        lambda row: ", ".join(value for value in row if value), axis=1
    )
    same = frame["site"].map(key) + "|" + frame["addr:city"].map(key)
    frame = frame[~same.duplicated()]  # the same address on several features counts once
    town_province = frame["town_code"].map(
        lambda code: gaz.towns[code].province if isinstance(code, str) else None
    )
    group = town_province.fillna(frame["addr:city"].map(key))
    frame["half"] = group.map(
        lambda g: (
            "calibration"
            if int(hashlib.sha256(str(g).encode()).hexdigest(), 16) % 2
            else "scoring"
        )
    )
    columns = {
        "@type": "osm_type",
        "@id": "osm_id",
        "site": "site",
        "addr:city": "city",
        "addr:province": "province_tag",
        "addr:postcode": "postcode",
        "town_code": "town_code",
        "half": "half",
    }
    return frame[list(columns)].rename(columns=columns).reset_index(drop=True)
