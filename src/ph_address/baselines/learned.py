"""M1, a learned resolver: candidate towns from string matching, scored by a trained classifier,
filled only above a threshold set for the 98% bar.

For each address, every town whose name is close to a comma-separated part is a candidate. Each
candidate gets plain features (how well and where its name matches, how many towns share the
name, whether the province, Metro Manila, the ZIP or a barangay of the town agrees). A
gradient-boosted classifier, trained on synthetic cases, gives each candidate a probability of
being the true town. M1 fills the most likely candidate when that probability clears a threshold
chosen on separate cases so the upper 95% bound on wrong fills is under 2%.

It is here to answer "would a model do better than R1's rules?" with a measurement, not to
replace R1. Training and evaluation: `scripts/train_model.py`. Needs the `model` extra.
"""

from __future__ import annotations

import math
import re
from functools import cached_property
from typing import Any

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

from ph_address.baselines.outside import _LABEL, EMPTY, _Base
from ph_address.reference.gazetteer import Gazetteer, Town
from ph_address.reference.zips import load_zip_index
from ph_address.text import key, town_key

FEATURES = [
    "score", "exact", "from_end", "parts", "shared", "province", "metro", "zip",
    "barangay", "city_word", "is_city", "candidates", "barangay_elsewhere", "first_match",
]  # fmt: skip
MIN_CANDIDATE_SCORE = 85.0
_NUMBERS = re.compile(r"\b\d{4}\b")
_CITY = re.compile(r"\bCITY\b")
_METRO = re.compile(r"\b(?:METRO MANILA|NCR|M\.?\s?M\.?)\b")


class LearnedResolver(_Base):
    """M1: a trained candidate scorer with a fill threshold."""

    name = "M1-learned"

    def __init__(
        self, gaz: Gazetteer | None = None, model: Any = None, threshold: float = 0.5
    ) -> None:
        super().__init__(gaz)
        self.model = model
        self.threshold = threshold

    @cached_property
    def names(self) -> list[str]:
        return list(self.towns_by_name)

    @cached_property
    def zip_town(self) -> dict[str, str]:
        return load_zip_index().towns_by_zip

    @cached_property
    def barangay_population(self) -> dict[str, int]:
        totals: dict[str, int] = {}
        for bgy in self.gaz.barangays.values():
            totals[key(bgy.name)] = totals.get(key(bgy.name), 0) + bgy.population
        return totals

    def candidates(self, text: str) -> tuple[list[Town], pd.DataFrame]:
        """Candidate towns and one feature row each."""
        zips = _NUMBERS.findall(text)
        parts = [p.strip() for p in _NUMBERS.sub(" ", text.replace("\n", ",")).split(",")]
        parts = [p for p in parts if p]
        keys = [key(p) for p in parts]
        named_provinces = {self.provinces[k] for k in keys if k in self.provinces}
        metro = bool(_METRO.search(key(text)))
        found: dict[str, dict[str, float]] = {}
        towns: dict[str, Town] = {}
        for index, part in enumerate(parts):
            queries = dict.fromkeys([keys[index], town_key(part)])
            for query in queries:
                if not query:
                    continue
                for name, score, _ in process.extract(
                    query, self.names, scorer=fuzz.ratio, limit=3
                ):
                    if score < MIN_CANDIDATE_SCORE:
                        continue
                    for town in self.towns_by_name[name]:
                        row = found.get(town.code)
                        if row is None or score > row["score"]:
                            found[town.code] = {
                                "score": score,
                                "exact": float(score == 100),
                                "from_end": float(len(parts) - 1 - index),
                                "shared": math.log1p(len(self.towns_by_name[name])),
                                "city_word": float(bool(_CITY.search(keys[index]))),
                                "barangay_elsewhere": math.log1p(
                                    self.barangay_population.get(keys[index], 0)
                                    / max(town.population, 1)
                                ),
                                "first_match": float(index),
                            }
                            towns[town.code] = town
        rows = []
        for code, row in found.items():
            town = towns[code]
            in_province = town.province in named_provinces
            other_province = bool(named_provinces) and not in_province
            zip_codes = [self.zip_town.get(z) for z in zips if z in self.zip_town]
            own_barangays = self.barangays_by_town.get(code, {})
            rows.append(
                row
                | {
                    "parts": float(len(parts)),
                    "province": 1.0 if in_province else (-1.0 if other_province else 0.0),
                    "metro": (1.0 if town.province is None else -1.0) if metro else 0.0,
                    "zip": (1.0 if code in zip_codes else -1.0) if zip_codes else 0.0,
                    "barangay": float(any(_LABEL.sub("", k) in own_barangays for k in keys)),
                    "is_city": float(town.is_city),
                    "candidates": float(len(found)),
                }
            )
        frame = pd.DataFrame(rows, columns=FEATURES) if rows else pd.DataFrame(columns=FEATURES)
        return [towns[c] for c in found], frame

    def resolve(self, text: str) -> dict[str, str | None]:
        towns, features = self.candidates(text)
        if not towns or self.model is None:
            return dict(EMPTY)
        chances = self.model.predict_proba(features[FEATURES].to_numpy())[:, 1]
        best = int(np.argmax(chances))
        if chances[best] < self.threshold:
            return dict(EMPTY)
        parts = [p.strip() for p in text.split(",") if p.strip()]
        barangay = next(
            (
                p
                for p in parts
                if _LABEL.sub("", key(p)) in self.barangays_by_town.get(towns[best].code, {})
            ),
            None,
        )
        return self._answer(towns[best], barangay)
