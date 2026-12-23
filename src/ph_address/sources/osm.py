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
from ph_address.text import key, town_key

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
    '[timeout:900][date:"2026-12-18T07:31:51Z"];'  # the recorded snapshot, so it can be rebuilt
    'area["ISO3166-1"="PH"][admin_level=2]->.ph;'
    'nwr["addr:street"]["addr:city"](area.ph);out tags;'
)
# parts that sit below the barangay in an address: what a form's street column would hold
SITE_TAGS = (
    "addr:housenumber",
    "addr:street",
    "addr:place",
    "addr:neighbourhood",
    "addr:quarter",
    "addr:subdistrict",
)
# names a locality tag uses that PSGC spells otherwise
ALIASES = {
    "SAMAL": "ISLAND GARDEN CITY OF SAMAL",
    "CALOOCAN CITY NORTH": "CALOOCAN",
    "CALOOCAN CITY SOUTH": "CALOOCAN",
    "NORTH CALOOCAN": "CALOOCAN",
    "SOUTH CALOOCAN": "CALOOCAN",
}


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
    *,
    province_names: frozenset[str] = frozenset(),
    zip_province: dict[str, str | None] | None = None,
    town_province: dict[str, str | None] | None = None,
) -> str | None:
    """The PSGC town an OSM city tag names: matched by name; city wording ("QUEZON CITY") keeps
    only cities; a tagged province, then the postcode, choose among towns of the same name.
    None unless exactly one town fits. Manila districts count as the City of Manila."""
    upper = ALIASES.get(key(city), city.strip().upper())
    name = re.sub(r"^CITY OF\s+|\s+CITY$", "", upper)
    if name == upper and key(name) in province_names:
        return None  # "CEBU" or "SORSOGON" alone may be the province or its namesake town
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
    if len(codes) != 1:
        return None
    code = codes.pop()
    # a known postcode of another province vetoes the match
    if (
        zip_province is not None
        and town_province is not None
        and postcode in zip_province
        and zip_province[postcode] != town_province.get(code)
    ):
        return None
    return code


def matching_tables(gaz: Gazetteer) -> dict[str, object]:
    """The keyword arguments `_town_code` needs, built once."""
    from ph_address.reference.zips import load_zip_index

    zips = load_zip_index().towns_by_zip
    return {
        "province_names": frozenset(key(p) for p in gaz.towns_by_province),
        "zip_province": {z: gaz.towns[c].province for z, c in zips.items()},
        "town_province": {t.code: t.province for t in gaz.towns.values()},
    }


def split_groups(codes: pd.Series, provinces: pd.Series, localities: pd.Series) -> pd.Series:
    """What the split assigns as a unit: the province; in Metro Manila (no province) the town
    code, so spelling variants of one city land in one half; unmatched rows by locality."""
    by_code = codes.where(codes.notna(), None)
    group = provinces.where(provinces.notna(), "town:" + by_code.astype(str))
    return group.where(codes.notna() | provinces.notna(), "loc:" + localities.map(key))


def crosses_halves(frame: pd.DataFrame, locality: str, gaz: Gazetteer) -> pd.Series:
    """Rows with no matched town whose locality names a town that has matched rows in the other
    half. The split groups such rows by locality, not by province, so they may share a town with
    the other half; scoring figures are also given without them (found by the v1.0 audit)."""
    halves = frame[frame["town_code"].notna()].groupby("town_code")["half"].agg(set)
    codes_by_name: dict[str, set[str]] = {}
    for town in gaz.towns.values():
        for name in {town_key(town.name), town_key(town.base)}:  # "City of Tanauan", "Tanauan"
            codes_by_name.setdefault(name, set()).add(town.code)

    def crosses(name: object, half: str) -> bool:
        if not isinstance(name, str):
            return False
        return any(
            half not in halves.get(code, {half}) for code in codes_by_name.get(town_key(name), ())
        )

    unmatched = frame["town_code"].isna()
    return pd.Series(
        [
            bool(u) and crosses(name, half)
            for u, name, half in zip(unmatched, frame[locality], frame["half"], strict=True)
        ],
        index=frame.index,
    )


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
    tables = matching_tables(gaz)
    frame["town_code"] = [
        _town_code(city, province, postcode, index, zip_town, **tables)  # type: ignore[arg-type]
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
    frame["half"] = split_groups(frame["town_code"], town_province, frame["addr:city"]).map(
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
