"""The PSGC hierarchy (region > province > city/municipality > barangay) as plain records.

Source: the `psgc` package (MIT), which ships PSA's PSGC release as JSON. The edition is pinned
in `pyproject.toml` and recorded in every output manifest, because the right answer for an
address depends on it (barangays merge, regions are created: NIR in 2024).
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from pathlib import Path

from ph_address.text import key, town_base, town_key

NCR_REGION_CODE = "1300000000"
MANILA_SUBMUN_PREFIX = "13806"  # Tondo, Binondo, Ermita ...: sub-municipalities of Manila


@dataclass(frozen=True, slots=True)
class Town:
    """A city, municipality or Manila sub-municipality."""

    code: str
    name: str  # PSGC spelling: "City of Makati", "Adams"
    level: str  # "City" | "Mun" | "SubMun"
    region_code: str
    province_code: str  # PSGC parent: a real province, an independent-city code, or NCR
    province: str | None  # geographic province people write; None in Metro Manila
    population: int

    @property
    def base(self) -> str:
        """The name without "City of" / "City": what people mostly write."""
        return town_base(self.name)

    @property
    def is_ncr(self) -> bool:
        return self.region_code == NCR_REGION_CODE

    @property
    def is_city(self) -> bool:
        return self.level == "City"

    @property
    def is_manila_district(self) -> bool:
        return self.level == "SubMun" and self.code.startswith(MANILA_SUBMUN_PREFIX)


@dataclass(frozen=True, slots=True)
class Barangay:
    code: str
    name: str
    town_code: str
    population: int
    urban: bool
    poblacion: bool


@dataclass(slots=True)
class Gazetteer:
    edition: str
    data_date: str
    regions: dict[str, str]
    provinces: dict[str, str]  # real provinces only (no NCR, no independent-city codes)
    towns: dict[str, Town]
    barangays: dict[str, Barangay]
    barangays_by_town: dict[str, list[Barangay]] = field(default_factory=dict)
    towns_by_key: dict[str, list[Town]] = field(default_factory=dict)
    towns_by_province: dict[str, list[Town]] = field(default_factory=dict)
    barangays_by_key: dict[str, list[Barangay]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        by_town: dict[str, list[Barangay]] = defaultdict(list)
        by_bkey: dict[str, list[Barangay]] = defaultdict(list)
        for bgy in self.barangays.values():
            by_town[bgy.town_code].append(bgy)
            by_bkey[key(bgy.name)].append(bgy)
        by_tkey: dict[str, list[Town]] = defaultdict(list)
        by_prov: dict[str, list[Town]] = defaultdict(list)
        for town in self.towns.values():
            by_tkey[town_key(town.name)].append(town)
            if town.province:
                by_prov[town.province].append(town)
        self.barangays_by_town = dict(by_town)
        self.barangays_by_key = dict(by_bkey)
        self.towns_by_key = dict(by_tkey)
        self.towns_by_province = dict(by_prov)

    def region_of(self, town: Town) -> str:
        return self.regions[town.region_code]


def _independent_city_provinces() -> dict[str, str]:
    path = resources.files("ph_address.reference") / "data" / "independent_city_provinces.csv"
    with path.open(encoding="utf-8") as handle:
        return {
            row["pseudo_province_code"]: row["geographic_province"]
            for row in csv.DictReader(handle)
        }


def _psgc_data_dir() -> Path:
    from psgc.config import config  # imported lazily: the package loads data on first use

    return Path(config.core_data_dir)


def _read(folder: Path, name: str) -> list[dict[str, object]]:
    with (folder / f"{name}.json").open(encoding="utf-8") as handle:
        data: list[dict[str, object]] = json.load(handle)
    return data


@lru_cache(maxsize=1)
def load_gazetteer() -> Gazetteer:
    """Load the pinned PSGC edition once per process (about 2 s, 42k barangays)."""
    import psgc

    folder = _psgc_data_dir()
    independent = _independent_city_provinces()
    regions = {str(row["psgc_code"]): str(row["name"]) for row in _read(folder, "regions")}
    raw_provinces = {str(row["psgc_code"]): str(row["name"]) for row in _read(folder, "provinces")}
    provinces = {
        code: name
        for code, name in raw_provinces.items()
        if code != NCR_REGION_CODE and code not in independent
    }

    towns: dict[str, Town] = {}
    for row in _read(folder, "cities"):
        prov_code = str(row["province_code"])
        if prov_code == NCR_REGION_CODE:
            province = None
        elif prov_code in independent:
            province = independent[prov_code]
        else:
            province = provinces[prov_code]
        towns[str(row["psgc_code"])] = Town(
            code=str(row["psgc_code"]),
            name=str(row["name"]),
            level=str(row["geographic_level"]),
            region_code=str(row["region_code"]),
            province_code=prov_code,
            province=province,
            population=int(str(row.get("population") or 0)),
        )

    barangays = {
        str(row["psgc_code"]): Barangay(
            code=str(row["psgc_code"]),
            name=str(row["name"]),
            town_code=str(row["city_code"]),
            population=int(str(row.get("population") or 0)),
            urban=row.get("urban_rural") == "U",
            poblacion=row.get("status") == "Pob.",
        )
        for row in _read(folder, "barangays")
        if str(row["city_code"]) in towns
    }
    gaz = Gazetteer(
        edition=str(getattr(psgc, "PSGC_VERSION", "unknown")),
        data_date=str(getattr(psgc, "PSGC_DATA_DATE", "unknown")),
        regions=regions,
        provinces=provinces,
        towns=towns,
        barangays=barangays,
    )
    _self_check(gaz)
    return gaz


def _self_check(gaz: Gazetteer) -> None:
    """Fail loudly on a half-loaded reference instead of parsing against it."""
    problems = []
    if not 1600 <= len(gaz.towns) <= 1750:
        problems.append(f"{len(gaz.towns)} towns (expected about 1,650)")
    if not 41_000 <= len(gaz.barangays) <= 43_000:
        problems.append(f"{len(gaz.barangays)} barangays (expected about 42,000)")
    if sum(town.is_ncr for town in gaz.towns.values()) < 17:
        problems.append("fewer than 17 NCR towns")
    if problems:
        raise RuntimeError(f"PSGC {gaz.edition} did not load correctly: " + "; ".join(problems))
