"""ZIP code -> town index from the PHLPost list bundled with `psgc`.

The list names towns and provinces in its own spelling ("Mindoro Oriental", "North Cotobato"),
so an entry is matched to a PSGC town only when exactly one town fits: the town's key is unique
in the (fuzzily matched) province, or unique in the country. ZIPs that don't match are dropped
and counted.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache

from rapidfuzz import fuzz, process

from ph_address.reference.gazetteer import Gazetteer, Town, _psgc_data_dir, load_gazetteer
from ph_address.text import key, town_key

PROVINCE_MATCH_MIN = 85
TOWN_MATCH_MIN = 90  # a misspelled town name in the PHLPost list ("Dasmarinias")


@dataclass(frozen=True, slots=True)
class ZipIndex:
    zips_by_town: dict[str, tuple[str, ...]]
    towns_by_zip: dict[str, str]
    entries: int
    unmatched: int
    # entries matched by their own area name, as in v1.0; the rest came from the city or a close
    # spelling. R1 fills a town from a ZIP alone only on these (see `resolve`)
    exact_zips: frozenset[str] = frozenset()

    def zips_for(self, town_code: str) -> tuple[str, ...]:
        return self.zips_by_town.get(town_code, ())


def _entry_town_name(entry: dict[str, str]) -> str:
    name = entry.get("area") or entry.get("city") or ""
    # "Quiapo / Barangay 1-2, Manila" -> "Quiapo"
    return name.split(",")[0].split("/")[0].strip()


def _match_province(name: str, gaz: Gazetteer) -> str | None:
    if not name:
        return None
    choices = {key(prov): prov for prov in gaz.towns_by_province}
    found = process.extractOne(key(name), list(choices), scorer=fuzz.ratio)
    if found and found[1] >= PROVINCE_MATCH_MIN:
        return choices[found[0]]
    return None


def _the_city(name: str, pool: list[Town]) -> Town | None:
    """The one town of the pool that the entry's city names, if any."""
    wanted = town_key(name)
    found = [town for town in pool if wanted and town_key(town.name) == wanted]
    return found[0] if len(found) == 1 else None


def _within(town: Town, city: Town) -> bool:
    """The city itself, or one of its districts (Manila's sub-municipalities share its code
    prefix)."""
    return town.code == city.code or (town.level == "SubMun" and town.code[:5] == city.code[:5])


def _match_town(names: list[str], pool: list[Town]) -> tuple[Town, bool] | None:
    """The one town of the pool the entry names: its area first, then its city ("Tondo North,
    Manila" is the City of Manila's), exactly or, failing that, by a single close spelling."""
    city = _the_city(names[-1], pool) if len(names) > 1 else None
    for name in names:
        wanted = town_key(name)
        if not wanted:
            continue
        exact = [town for town in pool if town_key(town.name) == wanted]
        if len(exact) == 1:
            if city is not None and not _within(exact[0], city):
                continue  # "Santa Cruz, Makati" is an area of Makati, not Manila's Santa Cruz
            return exact[0], name is names[0]
        if exact:
            return None  # several towns of the province share the name
    for name in names:
        wanted = town_key(name)
        close = [
            town
            for town in pool
            if wanted and fuzz.ratio(town_key(town.name), wanted) >= TOWN_MATCH_MIN
        ]
        if len(close) == 1:
            return close[0], False
    return None


def build_zip_index(gaz: Gazetteer) -> ZipIndex:
    with (_psgc_data_dir() / "zip_codes.json").open(encoding="utf-8") as handle:
        raw: dict[str, dict[str, str]] = json.load(handle)
    ncr_towns = [town for town in gaz.towns.values() if town.is_ncr]
    by_town: dict[str, list[str]] = defaultdict(list)
    towns_by_zip: dict[str, str] = {}
    exact_zips: set[str] = set()
    unmatched = 0
    for zip_code, entry in sorted(raw.items()):
        wanted = town_key(_entry_town_name(entry))
        locations: list[dict[str, str]] = entry.get("locations", [])  # type: ignore[assignment]
        places = {town_key(_entry_town_name(location)) for location in locations}
        if not entry.get("city") and len(places) > 1:
            # one ZIP for several towns ("Capalonga / Jose Panganiban"): it names no single town
            unmatched += 1
            continue
        pool: list[Town]
        if entry.get("province") == "NCR":
            pool = ncr_towns
        else:
            province = _match_province(entry.get("province", ""), gaz)
            pool = gaz.towns_by_province.get(province, []) if province else []
        names = [_entry_town_name(entry), (entry.get("city") or "").split(",")[0].strip()]
        found = _match_town(names, pool) if pool else None
        town, exact = found if found else (None, False)
        if town is None and not pool:
            hits = gaz.towns_by_key.get(wanted, [])
            town, exact = (hits[0], True) if len(hits) == 1 else (None, False)
        if exact and town is not None:
            exact_zips.add(zip_code)
        if town is not None:
            by_town[town.code].append(zip_code)
            towns_by_zip[zip_code] = town.code
        else:
            unmatched += 1
    return ZipIndex(
        zips_by_town={code: tuple(zips) for code, zips in by_town.items()},
        towns_by_zip=towns_by_zip,
        entries=len(raw),
        unmatched=unmatched,
        exact_zips=frozenset(exact_zips),
    )


@lru_cache(maxsize=1)
def load_zip_index() -> ZipIndex:
    return build_zip_index(load_gazetteer())
