"""Step 5: what an ideal *no-guess* resolver can know from the written facts.

Each field gets one expectation:

* ``fill``    - the text settles it; the resolver should output the true value.
* ``either``  - recoverable only with inference (a typo, a town implied by a unique
                barangay); the true value or a blank are both acceptable.
* ``abstain`` - the text does not settle it (a shared town name with no province); the only
                correct output is a blank. Filling it, even correctly, is a lucky guess.

With these, the benchmark gives credit for leaving a field blank when the address is
ambiguous. A plain accuracy score against the true place would count that blank as a miss.

The oracle reads the written parts the way a resolver must: without being told which part is
the town (see `Oracle`).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from ph_address.reference.gazetteer import Gazetteer, Town
from ph_address.reference.zips import ZipIndex
from ph_address.synth import oracle_keys
from ph_address.synth.compose import Written
from ph_address.synth.sampler import Truth

FILL, EITHER, ABSTAIN = "fill", "either", "abstain"


@dataclass(frozen=True, slots=True)
class Expectation:
    town: str
    barangay: str
    province: str
    town_candidates: int


class Oracle:
    """Finds the towns a careful reader could conclude from the written parts alone.

    The reader isn't told which part is the town, the province or the barangay. Every part
    written exactly may be read as any place type, and a town is a candidate when every
    written part has a consistent reading under it: the part is the town's name, its
    province's name, or one of its barangays. A ZIP narrows the candidates only when it
    agrees with every town named in the text; when it contradicts a named town, the address
    is treated as conflicting, not settled by the ZIP.
    """

    def __init__(self, gaz: Gazetteer, zips: ZipIndex, manila_code: str) -> None:
        self.gaz, self.zips, self.manila_code = gaz, zips, manila_code
        self.name_key: dict[str, str] = {}
        self.province_key: dict[str, str] = {}
        self.is_city: dict[str, bool] = {}
        self.is_ncr: dict[str, bool] = {}
        self.cities_by_name: dict[str, set[str]] = defaultdict(set)
        for town in gaz.towns.values():
            if town.is_manila_district:
                continue
            code = town.code
            self.name_key[code] = oracle_keys.town(town.name)
            self.province_key[code] = oracle_keys.province(town.province) if town.province else ""
            self.is_city[code], self.is_ncr[code] = town.is_city, town.is_ncr
            self.cities_by_name[self.name_key[code]].add(code)
        # city-level code -> barangay key -> how many barangays of that city share the key
        self.bgy_keys: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.cities_by_barangay: dict[str, set[str]] = defaultdict(set)
        for bgy in gaz.barangays.values():
            city, bkey = self.city(gaz.towns[bgy.town_code]), oracle_keys.barangay(bgy.name)
            self.bgy_keys[city][bkey] += 1
            self.cities_by_barangay[bkey].add(city)
        self.bgy_count = {code: sum(keys.values()) for code, keys in self.bgy_keys.items()}
        self.province_names = {key for key in self.province_key.values() if key}

    def city(self, town: Town) -> str:
        return self.manila_code if town.is_manila_district else town.code

    def _parts(self, written: Written) -> list[tuple[str, str]]:
        """(role in the truth, key) of each admin part written exactly."""
        parts = []
        if written.barangay_status == "exact":
            parts.append(("barangay", oracle_keys.barangay(written.barangay_text)))
        if written.town_status == "exact":
            parts.append(("town", oracle_keys.town(written.town_text)))
        if written.province:
            parts.append(("province", oracle_keys.province(written.province)))
        return parts

    def candidates(self, written: Written, parts: list[tuple[str, str]] | None = None) -> set[str]:
        """City-level codes for which every written part has a consistent reading.

        Three rules a careful reader applies, in order:

        1. A part written with city wording ("QUEZON CITY") can only be a city's name.
        2. By convention the last place part before the province is the town; if some
           consistent town is named by that part, only those towns remain.
        3. A ZIP may choose among the towns named in the text, or narrow an unnamed reading,
           but never overrides a named town.

        If no town fits every part, the barangay part is dropped (it may be one the reader
        can't place) and the rest is read again.
        """
        parts = self._parts(written) if parts is None else parts
        found = self._consistent(written, parts)
        if not found and any(role == "barangay" for role, _ in parts):
            found = self._consistent(written, [p for p in parts if p[0] != "barangay"])
        return found

    def _consistent(self, written: Written, parts: list[tuple[str, str]]) -> set[str]:
        zip_city = self._zip_city(written.zip_code)
        if not any(role != "province" for role, _ in parts):
            return {zip_city} if zip_city else set()
        town_key = next((k for role, k in parts if role == "town"), None)
        city_form = written.town_city_form and town_key is not None
        pool: set[str] = set()
        for role, part_key in parts:
            if role == "province":
                continue
            pool |= self.cities_by_name.get(part_key, set())
            if not (city_form and role == "town"):
                pool |= self.cities_by_barangay.get(part_key, set())
        found = {
            city
            for city in pool
            if all(
                self._explains(city, part_key, city_form and role == "town")
                for role, part_key in parts
            )
        }
        if written.ncr_written and any(self.is_ncr.get(city) for city in found):
            found = {city for city in found if self.is_ncr.get(city)}
        position_key = town_key or next((k for role, k in parts if role == "barangay"), None)
        by_position = {city for city in found if self.name_key.get(city) == position_key}
        if by_position:
            found = by_position
        named = {city for city in found if self.name_key.get(city) in {k for _, k in parts}}
        if zip_city in found and (not named or zip_city in named):
            found = {zip_city}
        return found

    def _explains(self, city: str, part_key: str, name_only: bool = False) -> bool:
        if part_key == self.name_key.get(city) and (not name_only or self.is_city.get(city)):
            return True
        if name_only:
            return False
        return part_key == self.province_key.get(city) or part_key in self.bgy_keys[city]

    def is_place(self, text: str) -> bool:
        """True if the text reads as a real town, barangay or province name."""
        return (
            oracle_keys.town(text) in self.cities_by_name
            or oracle_keys.barangay(text) in self.cities_by_barangay
            or oracle_keys.province(text) in self.province_names
        )

    def _zip_city(self, zip_code: str | None) -> str | None:
        if not zip_code or zip_code not in self.zips.towns_by_zip:
            return None
        return self.city(self.gaz.towns[self.zips.towns_by_zip[zip_code]])

    def expect(self, truth: Truth, written: Written) -> Expectation:
        codes = self.candidates(written)
        settled = codes == {truth.city_code}
        if written.town_status == "exact":
            town = FILL if settled else ABSTAIN
        elif written.town_status == "typo":
            # recoverable only if the corrected name would settle the town
            corrected = [p for p in self._parts(written) if p[0] != "town"]
            corrected.append(("town", self.name_key.get(truth.city_code, "")))
            codes = self.candidates(written, corrected)
            town = EITHER if codes == {truth.city_code} else ABSTAIN
        else:
            town = EITHER if settled else ABSTAIN

        bkey = oracle_keys.barangay(written.barangay_text)
        unique_in_town = self.bgy_keys[truth.city_code].get(bkey) == 1
        if written.barangay_status == "exact" and town != ABSTAIN and unique_in_town:
            barangay = FILL if town == FILL else EITHER
        elif written.barangay_status == "typo" and town != ABSTAIN:
            # recoverable only if the true name is unique in the town
            true_key = oracle_keys.barangay(truth.barangay.name)
            unique = self.bgy_keys[truth.city_code].get(true_key) == 1
            barangay = EITHER if unique else ABSTAIN
        elif written.barangay_status == "exact" and town != ABSTAIN:
            barangay = EITHER
        elif self.bgy_count.get(truth.city_code) == 1 and town != ABSTAIN:
            barangay = EITHER  # the town has a single barangay
        else:
            barangay = ABSTAIN

        if truth.province is None:  # Metro Manila: no province; a blank is the answer
            province = FILL if (town != ABSTAIN or written.ncr_written) else EITHER
        elif written.province or town == FILL:
            province = FILL
        elif town == EITHER:
            province = EITHER
        else:
            provinces = {self.gaz.towns[code].province for code in codes}
            province = EITHER if provinces == {truth.province} else ABSTAIN
        return Expectation(
            town=town,
            barangay=barangay,
            province=province,
            town_candidates=len(codes),
        )
