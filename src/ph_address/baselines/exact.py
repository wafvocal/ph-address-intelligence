"""B0: the exact-match baseline that any real resolver has to beat.

It splits the address on separators and accepts a town only when one part is exactly a town
name (after removing "CITY OF", "CITY" or "MUNICIPALITY OF"), and, if a province is written,
the town is in that province. It accepts a barangay only when a part is exactly one barangay
name of that town. There is no fuzzy matching and no inference, so it does well on clean input
and misses a lot on messy input.

B0 has one flaw that causes most of its wrong towns: the part it read as the province is also
tried as a town, so `CANDELARIA, QUEZON` becomes the town of Quezon. B0' (`skip_province_part`)
is the same resolver without that flaw, a fairer floor for comparing real resolvers.
"""

from __future__ import annotations

import re
from collections import defaultdict

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer, Town, load_gazetteer
from ph_address.text import fold, key

_SEPARATORS = re.compile(r"[,\n|;_]+")
_TOWN_LABEL = re.compile(r"^(?:CITY OF|MUNICIPALITY OF)\s+|\s+CITY$")
_BGY_LABEL = re.compile(r"^(?:BRGY|BGY|BARANGAY)\s+")
_PAREN = re.compile(r"\s*\([^)]*\)")


def _compact(text: str) -> str:
    return key(text).replace(" ", "")


class ExactResolver:
    name = "B0"

    def __init__(self, gaz: Gazetteer | None = None, skip_province_part: bool = False) -> None:
        self.gaz = gaz or load_gazetteer()
        self.skip_province_part = skip_province_part
        if skip_province_part:
            self.name = "B0'"
        manila = [town for town in self.gaz.towns.values() if town.name == "City of Manila"]
        self.manila = manila[0] if manila else None
        self.towns: dict[str, list[Town]] = defaultdict(list)
        for town in self.gaz.towns.values():
            if not town.is_manila_district:
                self.towns[_compact(_TOWN_LABEL.sub("", fold(town.name)))].append(town)
        self.provinces = {_compact(name): name for name in self.gaz.towns_by_province}
        self.barangays: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
        for bgy in self.gaz.barangays.values():
            town = self.gaz.towns[bgy.town_code]
            city = self.manila.code if town.is_manila_district and self.manila else town.code
            self.barangays[city][_compact(_PAREN.sub("", bgy.name))].append(bgy.code)

    def resolve(self, text: object) -> dict[str, str | None]:
        text = text if isinstance(text, str) else ""  # None, NaN and pd.NA are a blank address
        parts = [fold(part) for part in _SEPARATORS.split(text) if fold(part)]
        province, province_at = None, None
        for index, part in enumerate(parts):
            found = self.provinces.get(_compact(re.sub(r"^PROVINCE OF\s+", "", part)))
            if found:
                province, province_at = found, index
        order = list(reversed(range(len(parts))))
        if self.skip_province_part and province_at is not None:
            # B0': the province part is tried last, only if no other part names a town
            order = [i for i in order if i != province_at] + [province_at]
        town: Town | None = None
        for index in order:
            candidates = self.towns.get(_compact(_TOWN_LABEL.sub("", parts[index])), [])
            if province:
                candidates = [cand for cand in candidates if cand.province == province]
            if len(candidates) == 1:
                town = candidates[0]
                break
        barangay = None
        if town:
            for part in parts:
                codes = self.barangays[town.code].get(_compact(_BGY_LABEL.sub("", part)), [])
                if len(codes) == 1:
                    barangay = codes[0]
        return {
            "pred_city_code": town.code if town else None,
            "pred_barangay_code": barangay,
            "pred_province": town.province if town else province,
        }

    def resolve_frame(self, cases: pd.DataFrame, text_col: str = "text") -> pd.DataFrame:
        rows = [
            {"case_id": case_id, **self.resolve(text)}
            for case_id, text in zip(cases["case_id"], cases[text_col], strict=True)
        ]
        return pd.DataFrame(rows)
