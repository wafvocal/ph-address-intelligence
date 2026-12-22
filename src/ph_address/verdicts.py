"""Value checking: a verdict on a town typed by hand, set against what the address says.

A data team usually has a town column typed by staff next to the free-text address. Each row
gets one verdict on that column, with its basis:

- `keep`: the typed town is the one the address settles, written exactly as PSGC writes it
  (address-backed); or the address settles no town and the typed town is a real town it
  doesn't contradict (not contradicted);
- `respell`: as keep, but written another way ("LIPA CITY" for City of Lipa, a Manila district
  for the City of Manila);
- `fill`: nothing was typed, and the address settles the town (address-backed);
- `correct`: the address settles a town the typed value doesn't name: another town, a name
  that isn't this town's ("QUEZON" for Quezon City: towns are named Quezon), or no town
  (address-backed);
- `flag`: nothing settles it: nothing typed and no town in the address, a typed value that is
  no town or names several, or one the address contradicts without settling another.

"Not contradicted" means R1 left the town blank and the typed town is consistent with what was
written: its province, if one was read, and R1's review candidate, if there is one. Such a keep
rests on the typist alone, which `basis` says, so triage treats it apart.

Typed values are read like R1 reads a town part: city wording ("CITY OF X", "X CITY") names a
city only, "MUNICIPALITY OF X" a municipality only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer, Town
from ph_address.resolve import Resolution, Resolver
from ph_address.text import key

VERDICTS = ("keep", "respell", "fill", "correct", "flag")
ADDRESS_BACKED, NOT_CONTRADICTED, NO_BASIS = "address-backed", "not contradicted", "none"
_CITY_WORDS = re.compile(r"^CITY OF\s+|\s+CITY$")
_MUNICIPALITY = re.compile(r"^MUNICIPALITY OF\s+")
_DISTRICT_NUMBER = re.compile(r"(?:\s+[IVX0-9]+(?:\s*/\s*[IVX0-9]+)*)+$")  # "TONDO I/II"


@dataclass(frozen=True, slots=True)
class Verdict:
    verdict: str
    basis: str
    town_code: str | None  # the town to write after the verdict (None for a flag)


class TownChecker:
    """Checks a typed town column against the addresses, with R1 reading the addresses."""

    def __init__(self, resolver: Resolver | None = None) -> None:
        self.resolver = resolver or Resolver()
        self.gaz: Gazetteer = self.resolver.gaz
        # every way PSGC writes a town, folded -> the city-level towns it names; a Manila
        # district names the City of Manila, with or without its numbers ("TONDO")
        # by_name: names as PSGC writes them (a city's name with its wording, a town's base
        # name); by_city: a city's name without "CITY" ("LIPA"), used only when no town is
        # named that way, so "QUEZON" is the towns named Quezon, not Quezon City
        self.by_name: dict[str, list[Town]] = {}
        self.by_city: dict[str, list[Town]] = {}
        self.official: dict[str, str] = {}  # city code -> its PSGC name, upper case
        for town in self.gaz.towns.values():
            city = self.resolver.city(town)
            names = {key(town.name)}
            if town.is_manila_district:
                names.add(_DISTRICT_NUMBER.sub("", key(town.name)))
            elif not town.is_city:
                names.add(key(town.base))
            for index, keys in (
                (self.by_name, names),
                (self.by_city, {_CITY_WORDS.sub("", key(town.name))}),
            ):
                if index is self.by_city and not town.is_city:
                    continue
                for name in keys:
                    found = index.setdefault(name, [])
                    if city not in found:
                        found.append(city)
            if not town.is_manila_district:
                self.official[city.code] = town.name.upper()

    def typed_towns(self, typed: str) -> list[Town]:
        """The city-level towns a typed value can name (several for a shared name)."""
        folded = key(typed)
        if _MUNICIPALITY.search(folded):
            name = _MUNICIPALITY.sub("", folded)
            return [t for t in self.by_name.get(name, []) if not t.is_city]
        if _CITY_WORDS.search(folded):
            name = _CITY_WORDS.sub("", folded)
            return list(self.by_city.get(name, []))
        return list(self.by_name.get(folded, []) or self.by_city.get(folded, []))

    def check(self, address: object, typed: object) -> Verdict:
        found = self.resolver.resolve(address)
        typed_text = typed.strip() if isinstance(typed, str) else ""
        return self.judge(found, typed_text)

    def judge(self, found: Resolution, typed: str) -> Verdict:
        settled = self.gaz.towns[found.town_code] if found.town_code else None
        if not typed:
            if settled:
                return Verdict("fill", ADDRESS_BACKED, settled.code)
            return Verdict("flag", NO_BASIS, None)
        candidates = self.typed_towns(typed)
        if settled:
            if settled in candidates:  # a shared name ("SAN JOSE") the address settles
                exact = typed.upper() == self.official.get(settled.code)
                return Verdict("keep" if exact else "respell", ADDRESS_BACKED, settled.code)
            return Verdict("correct", ADDRESS_BACKED, settled.code)
        if len(candidates) != 1:
            return Verdict("flag", NO_BASIS, None)  # no town, or a name several towns share
        only = candidates[0]
        contradicted = (found.province is not None and only.province != found.province) or (
            found.review_town_code is not None and found.review_town_code != only.code
        )
        if contradicted:
            return Verdict("flag", NO_BASIS, None)
        exact = typed.upper() == self.official.get(only.code)
        return Verdict("keep" if exact else "respell", NOT_CONTRADICTED, only.code)

    def check_frame(
        self, frame: pd.DataFrame, address: str = "text", typed: str = "staff_town"
    ) -> pd.DataFrame:
        """One verdict per row, in the frame's row order and with its index."""
        verdicts = [
            self.check(text, value)
            for text, value in zip(frame[address], frame[typed], strict=True)
        ]
        return pd.DataFrame(
            {
                "verdict": [v.verdict for v in verdicts],
                "basis": [v.basis for v in verdicts],
                "town_code": [v.town_code for v in verdicts],
            },
            index=frame.index,
        )
