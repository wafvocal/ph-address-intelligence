"""Split a normalized address into labeled parts, reading the administrative tail first.

Philippine addresses end with the broad places (country, region, province, ZIP, town) and
start with the narrow ones (unit, street, subdivision, barangay). The parser walks the parts
from the end: it skips the country and the region, takes a ZIP, takes a part that is a
province name, then the next place part as the town, then a part that looks like a barangay.
Everything before is the site (house, street, subdivision...). It doesn't decide which place
a name means: that's the resolver's job. It only says which part plays which role, the way
the oracle's position rule does, so both read an address the same way.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import cache

from ph_address.text import key

_COUNTRY = {"PHILIPPINES", "PHILS", "PH", "PHL", "REPUBLIC OF THE PHILIPPINES"}
_REGION = re.compile(r"^(?:METRO MANILA|NCR|M M|NATIONAL CAPITAL REGION|REGION\b.*)$")
_ZIP = re.compile(r"^\d{4}$")
_ZIP_PROVINCE = re.compile(r"^(\d{4})\s+(.+)$")  # "4027 LAGUNA", map style
_CITY_WORDS = re.compile(r"^CITY OF\s+|\s+CITY$")
_PLACE_ZIP = re.compile(r"^(\D.*?)\s+(\d{4})$")  # "QUEZON CITY 1105", the ZIP after a place
_BARANGAY_LABEL = re.compile(r"^(?:BRGY|BGY|BARANGAY)\b\.?\s*")
_SITE_WORD = re.compile(
    r"\b(?:ST|STREET|AVE|AVENUE|RD|ROAD|DRIVE|DR|BLVD|HIGHWAY|HI WAY|HWY|EXT|EXTENSION|LANE"
    r"|BLK|BLOCK|LOT|LT|PHASE|PH|UNIT|RM|FLOOR|FLR|BLDG|BUILDING|TOWER|SUBD|SUBDIVISION"
    r"|VILLAGE|VILL|HOMES|HEIGHTS|HTS|PUROK|PRK|SITIO|ZONE|KM)\b"
)


@dataclass(slots=True)
class Parsed:
    site: list[str] = field(default_factory=list)
    barangay: str | None = None
    barangay_labeled: bool = False
    town: str | None = None
    province: str | None = None
    zip_code: str | None = None
    region: str | None = None


@cache
def _provinces() -> frozenset[str]:
    from ph_address.reference.gazetteer import load_gazetteer

    names = {key(name) for name in load_gazetteer().towns_by_province}
    return frozenset(names | {key(f"PROVINCE OF {name}") for name in names})


@cache
def _place_names() -> frozenset[str]:
    """Folded names of towns (with and without city wording) and provinces."""
    from ph_address.reference.gazetteer import load_gazetteer

    gaz = load_gazetteer()
    names = set(_provinces())
    for town in gaz.towns.values():
        names |= {key(town.name), key(town.base), _CITY_WORDS.sub("", key(town.name))}
    return frozenset(names)


def _is_place_name(text: str) -> bool:
    """A town, province or region name, so a ZIP glued after it can be split off ("QUEZON CITY
    1105");
    never a unit label ("STALL 2500", "DOOR 2442")."""
    folded = key(text)
    return (
        folded in _place_names()
        or _CITY_WORDS.sub("", folded) in _place_names()
        or bool(_REGION.match(folded))  # "METRO MANILA 1105"
    )


def parse(text: str) -> Parsed:
    """Parts of a normalized address (upper case, ", " between parts), by role."""
    out = Parsed()
    parts = [part.strip() for part in text.split(",") if part.strip()]
    while parts:  # the tail: country, region, ZIP, province, in any order
        last = parts[-1]
        folded = key(last)
        if folded in _COUNTRY:
            parts.pop()
        elif _REGION.match(folded) and out.region is None:
            out.region = parts.pop()
        elif _ZIP.match(last) and out.zip_code is None:
            out.zip_code = parts.pop()
        elif (joined := _ZIP_PROVINCE.match(last)) and key(joined.group(2)) in _provinces():
            parts.pop()
            out.zip_code, out.province = joined.group(1), joined.group(2)
        elif (glued := _PLACE_ZIP.match(last)) and (
            key(glued.group(1)) in _COUNTRY or _is_place_name(glued.group(1))
        ):
            # the ZIP written after the town, province or country without a comma: split it off
            # and read the part again; a ZIP read earlier (nearer the end) is kept
            out.zip_code = out.zip_code or glued.group(2)
            parts[-1] = glued.group(1)
        elif folded in _provinces() and out.province is None:
            out.province = parts.pop()  # as in the oracle: a lone province name names no town
        else:
            break
    if parts and not _BARANGAY_LABEL.match(parts[-1]) and not _SITE_WORD.search(parts[-1]):
        out.town = parts.pop()
    if parts:
        labeled = _BARANGAY_LABEL.match(parts[-1])
        if labeled or not _SITE_WORD.search(parts[-1]):
            out.barangay = _BARANGAY_LABEL.sub("", parts.pop()).strip() or None
            out.barangay_labeled = bool(labeled)
    out.site = parts
    return out
