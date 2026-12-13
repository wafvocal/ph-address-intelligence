"""Place names shared by more than one place, which cause most wrong fills in PH addresses.

The sets are built from PSGC alone, so they're reproducible and nobody maintains them by hand:

* shared town names - "San Isidro" is a town in several provinces;
* tautonyms - a town named like its own province ("Tarlac, Tarlac");
* towns named like another province ("Quezon" in Bukidnon, Isabela, Nueva Vizcaya, ...);
* barangays named like a province or like a town elsewhere ("Rizal", "Baybay").
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from ph_address.reference.gazetteer import Gazetteer, load_gazetteer
from ph_address.text import key


@dataclass(frozen=True, slots=True)
class HomonymIndex:
    shared_town_names: frozenset[str]  # town codes whose base name is used by another town
    tautonyms: frozenset[str]  # town codes named like their own province
    town_named_like_other_province: frozenset[str]
    barangay_named_like_province: frozenset[str]  # barangay codes
    barangay_named_like_town: frozenset[str]  # barangay codes named like a town elsewhere

    def risky_towns(self) -> frozenset[str]:
        return self.shared_town_names | self.tautonyms | self.town_named_like_other_province

    def risky_barangays(self) -> frozenset[str]:
        return self.barangay_named_like_province | self.barangay_named_like_town


def build_homonym_index(gaz: Gazetteer) -> HomonymIndex:
    province_keys = {key(name) for name in gaz.towns_by_province}
    shared, tautonyms, other_province = set(), set(), set()
    for tkey, towns in gaz.towns_by_key.items():
        for town in towns:
            if len(towns) > 1:
                shared.add(town.code)
            if town.province and tkey == key(town.province):
                tautonyms.add(town.code)
            elif tkey in province_keys:
                other_province.add(town.code)
    bgy_province, bgy_town = set(), set()
    for bgy in gaz.barangays.values():
        bkey = key(bgy.name)
        if bkey in province_keys:
            bgy_province.add(bgy.code)
        towns = gaz.towns_by_key.get(bkey, [])
        if any(town.code != bgy.town_code for town in towns):
            bgy_town.add(bgy.code)
    return HomonymIndex(
        shared_town_names=frozenset(shared),
        tautonyms=frozenset(tautonyms),
        town_named_like_other_province=frozenset(other_province),
        barangay_named_like_province=frozenset(bgy_province),
        barangay_named_like_town=frozenset(bgy_town),
    )


@lru_cache(maxsize=1)
def load_homonym_index() -> HomonymIndex:
    return build_homonym_index(load_gazetteer())


__all__ = ["HomonymIndex", "build_homonym_index", "load_homonym_index"]
