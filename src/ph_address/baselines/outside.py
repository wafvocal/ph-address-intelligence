"""Outside baselines: methods this project didn't design, scored on the same contract as R1.

- **B1, fuzzy matching** (RapidFuzz): each comma-separated part, from the end, is matched to the
  closest town name, within the province if a part names one. It fills when the best match
  scores at least `min_score` and no other town ties it. This is the usual first thing a data
  team writes.
- **B2, the `psgc` package's own parser** (`psgc.parse_address`, the package that also supplies
  this project's reference data): its city and province are mapped to PSGC codes by name.
  `min_confidence` keeps only answers the package scores at least that high, which gives it an
  abstain option of its own.

Neither reads the oracle or the truth; both are scored exactly like R1 (`ph-address evaluate`).
"""

from __future__ import annotations

import re
from functools import cached_property

import pandas as pd
from rapidfuzz import fuzz, process

from ph_address.reference.gazetteer import Gazetteer, Town, load_gazetteer
from ph_address.text import key, town_key

_LABEL = re.compile(r"^(?:BARANGAY|BRGY|BGY)\.?\s+")
_NUMBERS = re.compile(r"\b\d{4}\b")

EMPTY = {"pred_city_code": None, "pred_barangay_code": None, "pred_province": None}


class _Base:
    name = "outside"

    def __init__(self, gaz: Gazetteer | None = None) -> None:
        self.gaz = gaz or load_gazetteer()

    @cached_property
    def provinces(self) -> dict[str, str]:
        return {key(name): name for name in self.gaz.towns_by_province}

    @cached_property
    def towns_by_name(self) -> dict[str, list[Town]]:
        index: dict[str, list[Town]] = {}
        for town in self.gaz.towns.values():
            if town.is_manila_district:
                continue  # Manila's districts are scored as the City of Manila
            for name in {town_key(town.name), town_key(town.base), key(town.name)}:
                index.setdefault(name, []).append(town)
        return index

    @cached_property
    def barangays_by_town(self) -> dict[str, dict[str, list[str]]]:
        manila = next(t.code for t in self.gaz.towns.values() if t.name == "City of Manila")
        index: dict[str, dict[str, list[str]]] = {}
        for bgy in self.gaz.barangays.values():
            town = self.gaz.towns.get(bgy.town_code)
            owner = manila if town is not None and town.is_manila_district else bgy.town_code
            index.setdefault(owner, {}).setdefault(key(bgy.name), []).append(bgy.code)
        return index

    def _answer(self, town: Town | None, barangay: str | None) -> dict[str, str | None]:
        if town is None:
            return dict(EMPTY)
        name = _LABEL.sub("", key(barangay or ""))
        codes = self.barangays_by_town.get(town.code, {}).get(name, [])
        return {
            "pred_city_code": town.code,
            "pred_barangay_code": codes[0] if len(codes) == 1 else None,
            "pred_province": town.province,
        }

    def resolve(self, text: str) -> dict[str, str | None]:
        raise NotImplementedError

    def resolve_frame(self, cases: pd.DataFrame, text_col: str = "text") -> pd.DataFrame:
        rows = [
            {"case_id": case_id, **self.resolve(str(text))}
            for case_id, text in zip(cases["case_id"], cases[text_col], strict=True)
        ]
        return pd.DataFrame(rows)


class FuzzyResolver(_Base):
    """B1: the closest town name to any part, within a named province, if it scores high enough
    and nothing ties it."""

    name = "B1-fuzzy"

    def __init__(self, gaz: Gazetteer | None = None, min_score: float = 90.0) -> None:
        super().__init__(gaz)
        self.min_score = min_score

    def resolve(self, text: str) -> dict[str, str | None]:
        # a fair version of the usual first attempt: ZIPs dropped, parts matched from the end
        text = _NUMBERS.sub(" ", text.replace("\n", ","))
        parts = [p.strip() for p in text.split(",") if p.strip()]
        province, province_part = None, None
        for index in range(len(parts) - 1, -1, -1):
            found = process.extractOne(key(parts[index]), list(self.provinces), scorer=fuzz.ratio)
            if found and found[1] >= self.min_score:
                province, province_part = self.provinces[found[0]], index
                break
        names = [
            name
            for name, towns in self.towns_by_name.items()
            if province is None or any(t.province == province for t in towns)
        ]
        for index in range(len(parts) - 1, -1, -1):
            # only the part read as the province is skipped: "QUEZON, BUKIDNON" is the town Quezon
            if not town_key(parts[index]) or index == province_part:
                continue
            # the part as written ("QUEZON CITY") and without city wording ("LIPA CITY" -> LIPA)
            tries = [
                process.extract(query, names, scorer=fuzz.ratio, limit=2)
                for query in dict.fromkeys([key(parts[index]), town_key(parts[index])])
            ]
            hits = max(tries, key=lambda found: found[0][1] if found else -1)
            if not hits or hits[0][1] < self.min_score:
                continue
            if len(hits) > 1 and hits[1][1] == hits[0][1]:
                return dict(EMPTY)  # two names tie: no single town
            towns = [
                t
                for t in self.towns_by_name[hits[0][0]]
                if province is None or t.province == province
            ]
            if len(towns) != 1:
                return dict(EMPTY)  # the name is shared and nothing picks one
            barangay = parts[index - 1] if index > 0 else None
            return self._answer(towns[0], barangay)
        return dict(EMPTY)


class PsgcPackageResolver(_Base):
    """B2: `psgc.parse_address`, its city and province mapped to PSGC codes by name."""

    name = "B2-psgc"

    def __init__(self, gaz: Gazetteer | None = None, min_confidence: float = 0.0) -> None:
        super().__init__(gaz)
        self.min_confidence = min_confidence

    def resolve(self, text: str) -> dict[str, str | None]:
        import psgc

        try:
            parsed = psgc.parse_address(text)
        except Exception:  # the package raises on input it can't read
            return dict(EMPTY)
        if not parsed.city or (parsed.confidence or 0.0) < self.min_confidence:
            return dict(EMPTY)
        towns = self.towns_by_name.get(town_key(parsed.city), [])
        if parsed.province and len(towns) > 1:
            province = key(parsed.province)
            towns = [
                t
                for t in towns
                if (t.province and key(t.province) == province)
                or (t.province is None and "NCR" in province)
            ]
        if len(towns) != 1:
            return dict(EMPTY)
        return self._answer(towns[0], parsed.barangay)


METHODS = {"fuzzy": FuzzyResolver, "psgc": PsgcPackageResolver}
