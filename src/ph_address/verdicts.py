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
from ph_address.resolve import SHORT_FORMS_COMPACT, Resolution, Resolver
from ph_address.text import key

VERDICTS = ("keep", "respell", "fill", "correct", "flag")
ADDRESS_BACKED, NOT_CONTRADICTED, NO_BASIS = "address-backed", "not contradicted", "none"


def cell_text(value: object) -> str:
    """A typed cell as text: a number read from a file ("20") counts, a blank or NaN is empty."""
    if isinstance(value, str):
        return value.strip()
    if value is None or (isinstance(value, float) and pd.isna(value)) or value is pd.NA:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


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
        short = SHORT_FORMS_COMPACT.get(folded.replace(" ", ""))
        if short:  # "QC", "GENSAN": the city, never a namesake town
            return [
                t
                for name, towns in self.by_city.items()
                if name.replace(" ", "") == short
                for t in towns
            ]
        return list(self.by_name.get(folded, []) or self.by_city.get(folded, []))

    def check(self, address: object, typed: object) -> Verdict:
        found = self.resolver.resolve(address)
        return self.judge(found, cell_text(typed))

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


# --- every part of a record -------------------------------------------------------------------

PARTS = ("town", "barangay", "province")
NOT_CHECKED = "not checked"  # basis: the town is unsettled, so a lower part can't be judged
SAME_ADDRESS = "same address"  # basis: filled from other rows with the same street line
_PROVINCE_OF = re.compile(r"^PROVINCE OF\s+|\s+PROVINCE$")
_METRO = {"METRO MANILA", "NCR", "NATIONAL CAPITAL REGION", "M M", "MM"}


@dataclass(frozen=True, slots=True)
class PartVerdict:
    verdict: str
    basis: str
    value: str | None  # what to write after the verdict: a code, or a province's name


class RecordChecker:
    """Checks the typed town, barangay and province of each row against its address, with one
    R1 reading per row. The town verdict is `TownChecker`'s. A lower part is judged inside the
    town that verdict writes, and inherits its basis: a barangay of a town the address settles
    can be address-backed, one of a town that rests on the typist alone can't.

    - barangay: the address settles it (keep, respell, fill or correct, as for the town); or it
      settles none, and the typed value is one barangay of the town (keep or respell, not
      contradicted); a typed barangay with no town to judge it in gets the basis "not checked".
    - province: the province of the town written. With no town, a province the address writes
      confirms a typed one but fills and corrects nothing. A Metro Manila town has none: a
      blank is kept, "METRO MANILA" respelled to blank.
    """

    def __init__(self, resolver: Resolver | None = None) -> None:
        self.towns = TownChecker(resolver)
        self.resolver = self.towns.resolver
        self.gaz = self.towns.gaz
        self.provinces = {key(name): name for name in self.gaz.towns_by_province}

    def typed_province(self, typed: str) -> tuple[bool, str | None]:
        """(known, province): a province's name, "PROVINCE OF X", or Metro Manila (None)."""
        folded = _PROVINCE_OF.sub("", key(typed))
        if folded in _METRO:
            return True, None
        if folded in self.provinces:
            return True, self.provinces[folded]
        return False, None

    def typed_barangays(self, town: Town, typed: str) -> set[str]:
        from ph_address.resolve import _barangay_keys

        index = self.resolver.barangays.get(town.code, {})
        return {code for k in _barangay_keys(typed) for code in index.get(k, [])}

    def check(
        self, address: object, town: object = "", barangay: object = "", province: object = ""
    ) -> dict[str, PartVerdict]:
        found = self.resolver.resolve(address)
        text = {
            part: cell_text(value)
            for part, value in (("town", town), ("barangay", barangay), ("province", province))
        }
        town_verdict = self.towns.judge(found, text["town"])
        written = self.gaz.towns[town_verdict.town_code] if town_verdict.town_code else None
        districts = self._districts(address) if written is self.resolver.manila else set()
        return {
            "town": PartVerdict(town_verdict.verdict, town_verdict.basis, town_verdict.town_code),
            "barangay": self._barangay(
                found, written, town_verdict.basis, text["barangay"], districts
            ),
            "province": self._province(found, written, town_verdict.basis, text["province"]),
        }

    def _districts(self, address: object) -> set[str]:
        """Codes of the Manila districts the address writes as a part ("ERMITA", "TONDO I")."""
        from ph_address.normalize import normalize

        return {
            t.code
            for part in normalize(address).split(",")
            for t in self.resolver.manila_districts(part.strip())
        }

    def _barangay(
        self,
        found: Resolution,
        town: Town | None,
        town_basis: str,
        typed: str,
        districts: set[str] | frozenset[str] = frozenset(),
    ) -> PartVerdict:
        if town is None:
            return PartVerdict("flag", NOT_CHECKED if typed else NO_BASIS, None)
        settled = found.barangay_code if found.town_code == town.code else None
        candidates = self.typed_barangays(town, typed) if typed else set()
        if districts:  # a district the address writes: a typed barangay must lie in it
            candidates = {c for c in candidates if self.gaz.barangays[c].town_code in districts}
        if settled:
            basis = ADDRESS_BACKED if town_basis == ADDRESS_BACKED else NOT_CONTRADICTED
            if not typed:
                return PartVerdict("fill", basis, settled)
            if settled in candidates:
                exact = typed.upper() == self.gaz.barangays[settled].name.upper()
                return PartVerdict("keep" if exact else "respell", basis, settled)
            return PartVerdict("correct", basis, settled)
        if typed and len(candidates) == 1:
            only = next(iter(candidates))
            exact = typed.upper() == self.gaz.barangays[only].name.upper()
            return PartVerdict("keep" if exact else "respell", NOT_CONTRADICTED, only)
        return PartVerdict("flag", NO_BASIS, None)

    def _province(
        self, found: Resolution, town: Town | None, town_basis: str, typed: str
    ) -> PartVerdict:
        known, named = self.typed_province(typed) if typed else (False, None)
        if town is not None:
            basis = ADDRESS_BACKED if town_basis == ADDRESS_BACKED else NOT_CONTRADICTED
            expected = town.province  # None in Metro Manila
            if not typed:
                return PartVerdict("fill" if expected else "keep", basis, expected)
            if known and named == expected:
                exact = expected is not None and typed == expected
                return PartVerdict("keep" if exact else "respell", basis, expected)
            if known and basis == NOT_CONTRADICTED:
                # the typist's town and province disagree and the address settles neither
                return PartVerdict("correct", NO_BASIS, expected)
            return PartVerdict("correct", basis, expected)
        if found.province:
            # no town: a province the address writes confirms a typed one, but alone it fills or
            # corrects nothing, since a lone province word is often a street or a town's name
            # ("RIZAL", "QUEZON" beside Metro Manila); on seed 1 such fills were 96% right
            if typed and known and named == found.province:
                verdict = "keep" if typed == found.province else "respell"
                return PartVerdict(verdict, ADDRESS_BACKED, found.province)
            return PartVerdict("flag", NO_BASIS, None)
        if typed and known and named is not None:
            return PartVerdict("keep" if typed == named else "respell", NOT_CONTRADICTED, named)
        return PartVerdict("flag", NO_BASIS, None)

    def check_frame(
        self, frame: pd.DataFrame, address: str = "text", **typed: str | None
    ) -> pd.DataFrame:
        """Columns `<part> verdict`, `<part> basis` and `<part> value` for each part, in the
        frame's row order. `typed` maps a part to its column (town="staff_town", ...); a part
        without a column is judged as typed blank."""
        rows = []
        for index in range(len(frame)):
            values = {
                part: frame[column].iloc[index] if column else ""
                for part, column in ((p, typed.get(p)) for p in PARTS)
            }
            rows.append(self.check(frame[address].iloc[index], **values))
        out: dict[str, list[str | None]] = {}
        for part in PARTS:
            out[f"{part} verdict"] = [row[part].verdict for row in rows]
            out[f"{part} basis"] = [row[part].basis for row in rows]
            out[f"{part} value"] = [row[part].value for row in rows]
        return pd.DataFrame(out, index=frame.index)
