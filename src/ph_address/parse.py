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
_TOWN_WORDING = re.compile(r"^(?:CITY OF|MUNICIPALITY OF)\s+|\s+CITY$")
_REGION_TAIL = ("METRO MANILA", "NCR", "PHILIPPINES", "PH")
# words that make the next name part of a longer one ("SAN PABLO" is not the town of Pablo)
GOES_ON = {
    "SAN", "SANTA", "SANTO", "STA", "STO", "DE", "DEL", "LA", "LAS", "LOS", "CALLE", "PASEO",
    "AVENIDA", "DAANG", "NEW", "OLD", "MT", "MOUNT", "BAGONG", "NG", "NA", "AND", "COR",
    "CORNER", "UPPER", "LOWER", "NORTH", "SOUTH", "EAST", "WEST", "GREATER", "LITTLE",
    "CENTRAL", "ESKINA", "SITIO", "GEN", "GOV", "SEN", "PRES", "DR", "ATTY", "KAP", "CAPT",
}  # fmt: skip
_SITE_WORD = re.compile(
    r"\b(?:ST|STREET|AVE|AVENUE|RD|ROAD|DRIVE|DR|BLVD|HIGHWAY|HI WAY|HWY|EXT|EXTENSION|LANE"
    r"|BLK|BLOCK|LOT|LT|PHASE|PH|UNIT|RM|FLOOR|FLR|BLDG|BUILDING|TOWER|SUBD|SUBDIVISION"
    r"|VILLAGE|VILL|HOMES|HEIGHTS|HTS|PUROK|PRK|SITIO|ZONE|KM)\b"
)


# countries other than the Philippines that addresses end with; a name that is also a PSGC town
# or province ("MEXICO", Pampanga; "JORDAN", Guimaras) is left out by `foreign_country`
_FOREIGN = {
    "JAPAN", "USA", "U S A", "US", "UNITED STATES", "UNITED STATES OF AMERICA", "AMERICA",
    "CANADA", "HONG KONG", "HK", "SINGAPORE", "MALAYSIA", "AUSTRALIA", "NEW ZEALAND", "UAE",
    "UNITED ARAB EMIRATES", "DUBAI", "ABU DHABI", "SAUDI ARABIA", "KSA", "KUWAIT", "QATAR",
    "BAHRAIN", "OMAN", "TAIWAN", "KOREA", "SOUTH KOREA", "CHINA", "MACAU", "MACAO", "UK",
    "UNITED KINGDOM", "ENGLAND", "IRELAND", "ITALY", "SPAIN", "GERMANY", "FRANCE",
    "NETHERLANDS", "NORWAY", "SWITZERLAND", "ISRAEL", "GUAM", "INDONESIA", "THAILAND",
    "VIETNAM", "BRUNEI", "INDIA",
}  # fmt: skip


def foreign_country(text: str) -> str | None:
    """The foreign country a normalized address ends with ("..., KOWLOON, HONG KONG"), if any;
    a trailing postcode is allowed ("SINGAPORE 238801")."""
    last = text.rsplit(",", 1)[-1].strip()
    folded = re.sub(r"\s+\d[\d-]*$", "", key(last))
    if folded in _FOREIGN and folded not in _place_names():
        return re.sub(r"\s+\d[\d-]*$", "", last)
    return None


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


@cache
def _worded_towns() -> dict[str, frozenset[str]]:
    """Town codes by folded base name, for names written with city or municipality wording."""
    from ph_address.reference.gazetteer import load_gazetteer

    out: dict[str, set[str]] = {}
    for code, town in load_gazetteer().towns.items():
        for name in {key(town.base), _CITY_WORDS.sub("", key(town.name))}:
            out.setdefault(name, set()).add(code)
    return {name: frozenset(codes) for name, codes in out.items()}


def _own_zip(number: str, codes: frozenset[str]) -> bool:
    from ph_address.reference.zips import load_zip_index

    index = load_zip_index()
    return any(number in index.zips_for(code) for code in codes)


def _split_worded_town(part: str) -> list[str]:
    """A town written with its wording at the end of a part, without a comma before it, as its
    own part: "STA CRUZ 1205 MAKATI CITY" -> "STA CRUZ", "MAKATI CITY", "1205". A ZIP next to
    the town is split off when it is that town's own ZIP; "METRO MANILA" or the country after
    the town is split off too. The name must not continue a longer one ("SAN PABLO CITY" stays
    whole when "PABLO" would be read). Parts that are already a place name are left as they are.
    """
    words = part.split()
    tail: list[str] = []
    while words:  # region and country words written after the town
        for phrase in _REGION_TAIL:
            n = len(phrase.split())
            if len(words) > n and " ".join(words[-n:]) == phrase:
                tail.insert(0, " ".join(words[-n:]))
                del words[-n:]
                break
        else:
            break
    zip_after = words.pop() if len(words) > 2 and _ZIP.match(words[-1]) else None
    for size in range(len(words) - 1, 0, -1):  # the longest town form first
        candidate = " ".join(words[-size:])
        folded = key(candidate)
        if not _TOWN_WORDING.search(folded):
            continue
        codes = _worded_towns().get(_TOWN_WORDING.sub("", folded))
        before = words[:-size]
        if not codes or before[-1] in GOES_ON:
            continue
        zips = [z for z in (zip_after,) if z and _own_zip(z, codes)]
        if before and _ZIP.match(before[-1]) and _own_zip(before[-1], codes):
            zips.append(before.pop())
        town = candidate if zip_after is None or zips else f"{candidate} {zip_after}"
        return [p for p in (" ".join(before), town, *zips, *tail) if p]
    return [part]


def parse(text: str) -> Parsed:
    """Parts of a normalized address (upper case, ", " between parts), by role."""
    out = Parsed()
    parts = [part.strip() for part in text.split(",") if part.strip()]
    parts = [
        piece
        for part in parts
        for piece in ([part] if _is_place_name(part) else _split_worded_town(part))
    ]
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
