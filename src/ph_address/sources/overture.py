"""Overture Maps places in the Philippines as a third real source (see DATA_SOURCES.md).

Overture's places theme compiles business and point-of-interest records from several providers
(mostly Meta pages, also Microsoft, Foursquare, AllThePlaces and others). Each record's address
has a `freeform` line, usually typed by the business itself, plus a locality and a postcode, so
this is a source of how people really type the street part of an address.

Only the address fields and the per-record source and license are ever read: names, phone
numbers, emails, websites and social links are never loaded. The license follows the record's
provider (CDLA-Permissive-2.0 for most, Apache-2.0 for Foursquare, CC0 for AllThePlaces) and is
kept per row. Places hold no OpenStreetMap data, so no share-alike applies, but joining them
with OSM data could; the two sources are kept apart.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer
from ph_address.sources.osm import _town_code, _town_index, matching_tables, split_groups

MANIFEST = Path(__file__).with_name("overture.json")
RAW = Path("data/raw/overture/places.parquet")
READ = ["id", "addresses", "sources"]  # never the names, phones, emails, websites or socials


def manifest() -> dict[str, object]:
    data: dict[str, object] = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return data


def verified(raw: Path = RAW) -> bool:
    """The download matches the checksum recorded in overture.json."""
    return raw.exists() and hashlib.sha256(raw.read_bytes()).hexdigest() == manifest()["sha256"]


def extract(raw: Path, gaz: Gazetteer) -> pd.DataFrame:
    """One row per Philippine place with a freeform address line: the line as typed, the
    locality matched to a PSGC town, the postcode, the provider and its license, and a half."""
    import pyarrow.parquet as pq  # type: ignore[import-untyped]

    from ph_address.reference.zips import load_zip_index
    from ph_address.text import key

    rows = []
    for record in pq.read_table(raw, columns=READ).to_pylist():
        sources = record["sources"] or []
        provider: dict[str, object] = next(
            (s for s in sources if s.get("dataset") != "Overture"), {}
        )
        for address in record["addresses"] or []:
            if address.get("country") != "PH" or not (address.get("freeform") or "").strip():
                continue
            rows.append(
                {
                    # a one-way hash: Overture's own ID would link back to names and phones
                    "place_key": hashlib.sha256(str(record["id"]).encode()).hexdigest()[:16],
                    "freeform": address["freeform"],
                    "locality": address.get("locality") or "",
                    "postcode": address.get("postcode") or "",
                    "dataset": provider.get("dataset"),
                    "license": provider.get("license"),
                }
            )
            break  # one address per place
    frame = pd.DataFrame(rows)
    # the same scan as the PhilHealth street text: an address line that still holds a phone,
    # an email or a personal title is dropped and counted
    from ph_address.sources.philhealth import _personal

    reasons = frame["freeform"].map(_personal)
    frame.attrs["dropped"] = {str(k): int(v) for k, v in reasons.value_counts().items()}
    frame = frame[reasons.isna()].reset_index(drop=True)
    index = _town_index(gaz)
    manila = next((t.code for t in gaz.towns.values() if t.name == "City of Manila"), None)
    zip_town = {
        zip_code: manila if gaz.towns[code].is_manila_district and manila else code
        for zip_code, code in load_zip_index().towns_by_zip.items()
    }
    tables = matching_tables(gaz)
    frame["town_code"] = [
        _town_code(locality, None, postcode, index, zip_town, **tables)  # type: ignore[arg-type]
        if locality
        else None
        for locality, postcode in zip(frame["locality"], frame["postcode"], strict=True)
    ]
    same = frame["freeform"].map(key) + "|" + frame["locality"].map(key)
    frame = frame[~same.duplicated()].reset_index(drop=True)
    province = frame["town_code"].map(
        lambda code: gaz.towns[code].province if isinstance(code, str) else None
    )
    frame["half"] = split_groups(frame["town_code"], province, frame["locality"]).map(
        lambda g: (
            "calibration"
            if int(hashlib.sha256(str(g).encode()).hexdigest(), 16) % 2
            else "scoring"
        )
    )
    return frame
