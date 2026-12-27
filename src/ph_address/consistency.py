"""Consistency across rows that share an address.

A file often holds one address many times: a customer with several accounts, a building with
many units. Two checks use that:

- **Disagreement.** Rows with the same address (folded) but different typed towns get a note
  naming the towns typed. A *generic* address is exempt: "NATIONAL ROAD", "PUROK 4" or a
  chain store's name says too little for its rows to be the same place, so differing towns
  there are no conflict, and the note says so.
- **Fill from the same address.** R1 reads identical addresses alike, so the fill groups rows by
  their Street column (`ph_address.street`): "UNIT 4, GOLDEN SAMPAGUITA BLDG" with no town takes
  the town of "UNIT 4, GOLDEN SAMPAGUITA BLDG, BRGY SANTOL, BALAGTAS, BULACAN". A row is filled
  only when its town is blank and nothing was typed, its street line isn't generic, every row of
  that street line whose town the address settles has the same town, and no typed town in the
  group names another. Such a fill rests on the other rows, not on its own text, so it gets the
  basis "same address", and triage calls it "not verified". The fill is off by
  default: on synthetic data, whose street names repeat across unrelated towns, it was wrong
  in all 5 rows it filled (development seed 3), and no public source can measure it on real
  repeats.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable

import pandas as pd

from ph_address.normalize import normalize
from ph_address.text import key
from ph_address.verdicts import ADDRESS_BACKED, SAME_ADDRESS, RecordChecker

__all__ = [
    "SAME_ADDRESS",
    "apply_same_address",
    "disagreements",
    "generic",
    "informative_words",
    "same_address_towns",
]

# words that say nothing about which place an address is
_ROAD = {
    "ST", "STREET", "AVE", "AVENUE", "RD", "ROAD", "HWY", "HIGHWAY", "HI", "WAY", "BLVD",
    "BOULEVARD", "DRIVE", "DR", "LANE", "EXT", "EXTENSION", "COR", "CORNER", "NATIONAL",
    "PROVINCIAL", "DIVERSION", "BYPASS", "BRIDGE", "KM", "KILOMETER",
}  # fmt: skip
_HALL = {
    "HALL", "MUNICIPAL", "CITY", "TOWN", "BARANGAY", "BRGY", "BGY", "CAPITOL", "PLAZA",
    "MARKET", "PUBLIC", "TERMINAL", "CHURCH", "CHAPEL", "PARISH", "HOSPITAL", "HEALTH",
    "CENTER", "CENTRE", "OFFICE", "POBLACION", "POB",
}  # fmt: skip
_PUROK = {
    "PUROK", "PRK", "SITIO", "ZONE", "PHASE", "PH", "BLK", "BLOCK", "LOT", "LT", "UNIT", "RM",
    "ROOM", "FLOOR", "FLR", "BLDG", "BUILDING", "NO", "DOOR", "STALL", "SUBD", "SUBDIVISION",
    "VILLAGE", "VILL", "HOMES", "COMPOUND", "CPD", "CONDOMINIUM", "CONDO", "TOWER", "TOWERS",
    "RESIDENCES", "APARTMENT", "APT", "TOWNHOUSE", "ESTATE", "ESTATES", "HEIGHTS", "HTS",
}  # fmt: skip
_SCHOOL = {
    "SCHOOL", "ELEMENTARY", "HIGH", "INTEGRATED", "CENTRAL", "COLLEGE", "UNIVERSITY", "ES",
    "HS", "NHS", "ACADEMY", "INSTITUTE",
}  # fmt: skip
_SAINT = {"SAN", "SANTA", "SANTO", "STA", "STO", "STO.", "STA."}
_CHAIN = {
    "JOLLIBEE", "MCDONALD", "MCDONALDS", "7", "ELEVEN", "SEVEN", "SM", "PUREGOLD",
    "ROBINSONS", "MERCURY", "DRUG", "WATSONS", "GENERIKA", "ALFAMART", "ALLDAY", "SAVEMORE",
    "BDO", "BPI", "METROBANK", "LANDBANK", "LBC", "CEBUANA", "LHUILLIER", "PALAWAN",
    "PAWNSHOP", "PETRON", "SHELL", "CALTEX", "PHOENIX", "UNIOIL", "STORE", "BRANCH",
}  # fmt: skip
_FILLER = {"NONE", "NA", "N", "A", "NULL", "NIL"}
_REGION = {"METRO", "MANILA", "NCR", "MM", "PHILIPPINES", "PHILS", "PH", "REGION"}
# placeholders typed in place of an address ("SAME AS ABOVE", "TO FOLLOW")
_PLACEHOLDER = {
    "SAME", "AS", "ABOVE", "TO", "FOLLOW", "BILLING", "ADDRESS", "TBA", "TBD", "NOT",
    "AVAILABLE", "UNKNOWN", "PENDING", "SEE", "BELOW", "OLD", "NEW",
}  # fmt: skip
_UNINFORMATIVE = (
    _ROAD | _HALL | _PUROK | _SCHOOL | _SAINT | _CHAIN | _FILLER | _REGION | _PLACEHOLDER
)
MIN_INFORMATIVE = 2  # fewer informative words than this makes an address generic


def informative_words(text: object) -> list[str]:
    """The words that tell one place from another: not road, hall, purok, school, saint or
    chain-store words, numbers or single letters."""
    if not isinstance(text, str):
        return []
    words = key(text.replace("-", " ").replace("#", " ")).split()
    kept = [w for w in words if w not in _UNINFORMATIVE and not w.isdigit() and len(w) > 1]
    return list(dict.fromkeys(kept))  # a doubled name ("WALING-WALING") counts once


def generic(text: object) -> bool:
    """An address too plain for its rows to be one place ("NATIONAL ROAD", "PUROK 4")."""
    return len(informative_words(text)) < MIN_INFORMATIVE


def disagreements(
    addresses: pd.Series,
    typed_towns: pd.Series,
    same_town: Callable[[str], str | None] | None = None,
) -> pd.Series:
    """A note for each row whose address other rows share with a different typed town; empty
    elsewhere. Generic addresses get a note that says it is no conflict. `same_town` gives the
    one town a typed value names (None if it names several or none), so "KABANKALAN CITY" and
    "CITY OF KABANKALAN" are one town."""
    groups: dict[str, set[str]] = defaultdict(set)
    folded = [key(normalize(a)) if isinstance(a, str) else "" for a in addresses]
    for address, town in zip(folded, typed_towns, strict=True):
        if address and isinstance(town, str) and town.strip():
            name = same_town(town) if same_town else None
            groups[address].add(name or town.strip().upper())

    def listed(towns: set[str]) -> str:
        names = sorted(towns)
        more = f" and {len(names) - 4} more" if len(names) > 4 else ""
        return " / ".join(names[:4]) + more

    notes = []
    for address, raw in zip(folded, addresses, strict=True):
        towns = groups.get(address, set())
        if len(towns) < 2:
            notes.append("")
        elif generic(raw):
            notes.append(f"a generic address: rows with it have {listed(towns)} (not a conflict)")
        else:
            notes.append(f"rows with this address were typed {listed(towns)}")
    return pd.Series(notes, index=addresses.index, dtype=object)


def same_address_towns(
    streets: pd.Series,
    towns: pd.Series,
    backed: pd.Series,
    typed: pd.Series | None = None,
    typed_names: dict[str, set[str]] | None = None,
) -> pd.Series:
    """The town each blank row can take from rows with the same street line (None where it
    can't). `towns` holds each row's town code (None if blank), `backed` whether the address
    settled it, `typed` the typed town (if any), and `typed_names` maps a typed value to the
    town codes it can name (a row whose typed town can't be the donors' town blocks the fill)."""
    donors: dict[str, set[str]] = defaultdict(set)
    blocked: set[str] = set()
    folded = [key(s) if isinstance(s, str) and not generic(s) else "" for s in streets]
    typed = typed if typed is not None else pd.Series([""] * len(streets), index=streets.index)
    for street, town, is_backed in zip(folded, towns, backed, strict=True):
        if street and isinstance(town, str) and bool(is_backed):
            donors[street].add(town)
    for street, value in zip(folded, typed, strict=True):
        if street and isinstance(value, str) and value.strip() and street in donors:
            named = (typed_names or {}).get(value.strip(), set())
            if not named & donors[street]:
                blocked.add(street)  # a typed town that can't be the donors' town
    out: list[str | None] = []
    for street, town, value in zip(folded, towns, typed, strict=True):
        found = donors.get(street, set())
        blank = not isinstance(town, str) and not (isinstance(value, str) and value.strip())
        if blank and street and len(found) == 1 and street not in blocked:
            out.append(next(iter(found)))
        else:
            out.append(None)
    return pd.Series(out, index=streets.index, dtype=object)


def apply_same_address(
    checked: pd.DataFrame,
    addresses: pd.Series,
    typed_towns: pd.Series | None,
    checker: RecordChecker,
) -> pd.DataFrame:
    """`verdicts.RecordChecker.check_frame` output with blank towns filled from rows of the same
    street line (basis "same address"), and their provinces with them. Rows are aligned by
    position."""
    from ph_address.street import street

    resolver = checker.resolver
    streets = []
    for text in addresses:
        found = resolver.resolve(text)
        line = street(text, found, resolver=resolver)
        notes = ", ".join(line.extras)
        streets.append(
            line.street[: len(line.street) - len(notes)].rstrip(", ") if notes else line.street
        )
    backed = checked["town basis"].eq(ADDRESS_BACKED).to_numpy()
    typed = typed_towns.reset_index(drop=True) if typed_towns is not None else None
    names = (
        {
            v.strip(): {t.code for t in checker.towns.typed_towns(v)}
            for v in typed
            if isinstance(v, str) and v.strip()
        }
        if typed is not None
        else {}
    )
    fills = same_address_towns(
        pd.Series(streets),
        checked["town value"].reset_index(drop=True),
        pd.Series(backed),
        typed,
        names,
    )
    out = checked.copy()
    for position, town_code in enumerate(fills):
        if town_code is None:
            continue
        row = out.index[position]
        province = checker.gaz.towns[town_code].province
        typed_province = out.loc[row, "province value"]
        if isinstance(typed_province, str) and typed_province != province:
            continue  # the typed province names another province: the fill would contradict it
        out.loc[row, ["town verdict", "town basis", "town value"]] = [
            "fill",
            SAME_ADDRESS,
            town_code,
        ]
        if out.loc[row, "province verdict"] == "flag" and province:
            out.loc[row, ["province verdict", "province basis", "province value"]] = [
                "fill",
                SAME_ADDRESS,
                province,
            ]
    return out
