"""Step 5: what an ideal *no-guess* resolver can know from the written facts.

Each field gets one expectation:

* ``fill``    - the text settles it; the resolver should output the true value.
* ``either``  - recoverable only with inference (a typo, a town implied by a unique
                barangay); the true value or a blank are both acceptable.
* ``abstain`` - the text does not settle it (a shared town name with no province); the only
                correct output is a blank. Filling it, even correctly, is a lucky guess.

With these, the benchmark gives credit for leaving a field blank when the address is
ambiguous. A plain accuracy score against the true place would count that blank as a miss.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from ph_address.reference.gazetteer import Gazetteer, Town
from ph_address.reference.zips import ZipIndex
from ph_address.synth.compose import Written, barangay_key
from ph_address.synth.sampler import Truth
from ph_address.text import town_key

FILL, EITHER, ABSTAIN = "fill", "either", "abstain"


def compact(text: str) -> str:
    """'LAPU LAPU' and 'LAPULAPU' compare equal."""
    return text.replace(" ", "")


@dataclass(frozen=True, slots=True)
class Expectation:
    town: str
    barangay: str
    province: str
    town_candidates: int


class Oracle:
    def __init__(self, gaz: Gazetteer, zips: ZipIndex, manila_code: str) -> None:
        self.gaz, self.zips, self.manila_code = gaz, zips, manila_code
        self.towns_by_key: dict[str, list[Town]] = defaultdict(list)
        for town in gaz.towns.values():
            if not town.is_manila_district:
                self.towns_by_key[compact(town_key(town.name))].append(town)
        # city-level town code -> compact barangay keys, and key -> how many in that city
        self.bgy_keys: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        for bgy in gaz.barangays.values():
            self.bgy_keys[self.city(gaz.towns[bgy.town_code])][
                compact(barangay_key(bgy.name))
            ] += 1
        self.bgy_count = {code: sum(keys.values()) for code, keys in self.bgy_keys.items()}

    def city(self, town: Town) -> str:
        return self.manila_code if town.is_manila_district else town.code

    def _candidates(self, written: Written) -> set[str] | None:
        """City-level codes consistent with every written fact; None = no town evidence."""
        towns: list[Town] | None = None
        if written.town_status == "exact":
            towns = list(self.towns_by_key.get(compact(written.town_key), []))
            if written.town_city_form:
                towns = [town for town in towns if town.is_city] or towns
        if written.province:
            pool = (
                towns
                if towns is not None
                else self.gaz.towns_by_province.get(written.province, [])
            )
            towns = [town for town in pool if town.province == written.province]
        elif written.ncr_written and towns is not None:
            towns = [town for town in towns if town.is_ncr] or towns
        codes = None if towns is None else {self.city(town) for town in towns}
        if written.zip_code and written.zip_code in self.zips.towns_by_zip:
            zip_town = self.gaz.towns[self.zips.towns_by_zip[written.zip_code]]
            zip_city = self.city(zip_town)
            if codes is None or zip_city in codes:
                codes = {zip_city}
        if written.barangay_status == "exact":
            bkey = compact(written.barangay_key)
            pool_codes = codes if codes is not None else set(self.bgy_keys)
            narrowed = {code for code in pool_codes if self.bgy_keys[code].get(bkey)}
            if codes is not None:
                codes = narrowed or codes
            elif written.town_status == "none" and len(narrowed) == 1:
                codes = narrowed  # a barangay name found in only one town
        return codes

    def expect(self, truth: Truth, written: Written) -> Expectation:
        codes = self._candidates(written)
        settled = codes is not None and codes == {truth.city_code}
        if written.town_status == "exact":
            town = FILL if settled else ABSTAIN
        elif written.town_status == "typo":
            town = EITHER
        else:
            town = EITHER if settled else ABSTAIN

        bkey = compact(written.barangay_key)
        unique_in_town = self.bgy_keys[truth.city_code].get(bkey) == 1
        if written.barangay_status == "exact" and town != ABSTAIN and unique_in_town:
            barangay = FILL if town == FILL else EITHER
        elif written.barangay_status != "none" and town != ABSTAIN:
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
            provinces = {self.gaz.towns[code].province for code in (codes or set())}
            province = EITHER if provinces == {truth.province} else ABSTAIN
        return Expectation(
            town=town,
            barangay=barangay,
            province=province,
            town_candidates=len(codes) if codes is not None else 0,
        )
