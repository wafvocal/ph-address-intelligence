"""Step 6: simulated hand-filled columns with a *known* error process.

Real files arrive with Region / Province / City / Barangay already typed by staff. Checking
those values (keep, respell, fill, correct, flag) is the core business feature, and it can only
be scored exactly when we know which values are wrong and why.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, replace

from ph_address.reference.gazetteer import Gazetteer, Town
from ph_address.synth.compose import typo
from ph_address.synth.expectations import FILL, Expectation
from ph_address.synth.sampler import Truth
from ph_address.text import town_key

# Provinces moved to the Negros Island Region (RA 12000, 2024) and the region they left.
NIR_PREVIOUS_REGION = {
    "Negros Occidental": "Region VI (Western Visayas)",
    "Negros Oriental": "Region VII (Central Visayas)",
    "Siquijor": "Region VII (Central Visayas)",
}


@dataclass(frozen=True, slots=True)
class StaffValues:
    region: str | None
    province: str | None
    town: str | None
    town_code: str | None  # what the staff value really points to (None if not a place)
    barangay: str | None
    error: str
    expected_action: str  # keep | respell | fill | correct | flag | keep_valid_psgc


class StaffSimulator:
    def __init__(self, gaz: Gazetteer, weights: dict[str, float]) -> None:
        self.gaz, self.weights = gaz, weights
        self.all_towns = sorted(gaz.towns.values(), key=lambda town: town.code)

    def _values(
        self, town: Town, error: str, expected_action: str, rng: random.Random
    ) -> StaffValues:
        bgys = self.gaz.barangays_by_town.get(town.code, [])
        return StaffValues(
            region=self.gaz.region_of(town),
            province=town.province,
            town=town.name,
            town_code=town.code,
            barangay=rng.choice(bgys).name if bgys else None,
            error=error,
            expected_action=expected_action,
        )

    def simulate(
        self, truth: Truth, expect: Expectation, rng: random.Random, no_address: bool = False
    ) -> StaffValues:
        """The staff-typed values for one case. When the address says nothing about the place
        (a placeholder), no typed value can be checked against it, so whatever was typed the
        row goes to review ("flag"): the text can't tell a right value from a wrong one."""
        values = self._simulate(truth, expect, rng)
        return replace(values, expected_action="flag") if no_address else values

    def _simulate(self, truth: Truth, expect: Expectation, rng: random.Random) -> StaffValues:
        names = list(self.weights)
        error = rng.choices(names, weights=[self.weights[name] for name in names])[0]
        town = truth.town
        wrong_action = "correct" if expect.town == FILL else "flag"

        if error == "stale_region" and truth.province in NIR_PREVIOUS_REGION:
            return StaffValues(
                region=NIR_PREVIOUS_REGION[truth.province],
                province=truth.province,
                town=town.name,
                town_code=town.code,
                barangay=truth.barangay.name,
                error=error,
                expected_action="keep_valid_psgc",
            )
        if error == "blank":
            return StaffValues(None, None, None, None, None, error, "fill")
        if error == "correct_variant":
            return StaffValues(
                region=self.gaz.region_of(town).upper(),
                province=truth.province.upper() if truth.province else None,
                town=rng.choice(
                    [f"{town.base.upper()} CITY" if town.is_city else town.base, town.base.upper()]
                ),
                town_code=town.code,
                barangay=truth.barangay.name.upper(),
                error=error,
                expected_action="respell",
            )
        if error == "typo":
            typed = typo(town.base.upper(), rng)
            if typed != town.base.upper():
                return StaffValues(
                    self.gaz.region_of(town),
                    truth.province,
                    typed,
                    None,
                    truth.barangay.name,
                    error,
                    "correct",
                )
        if error == "copy_paste":
            other = rng.choice(self.all_towns)
            if other.code != town.code:
                return self._values(other, error, wrong_action, rng)
        if error in ("nearby_wrong", "homonym_wrong"):
            pool = (
                self.gaz.towns_by_key.get(town_key(town.name), [])
                if error == "homonym_wrong"
                else []
            )
            pool = (
                [other for other in pool if other.code != town.code]
                or [
                    other
                    for other in self.gaz.towns_by_province.get(town.province or "", [])
                    if other.code != town.code
                ]
                or [
                    other
                    for other in self.all_towns
                    if other.is_ncr == town.is_ncr and other.code != town.code
                ]
            )
            return self._values(rng.choice(pool), error, wrong_action, rng)
        return StaffValues(
            self.gaz.region_of(town),
            truth.province,
            town.name,
            town.code,
            truth.barangay.name,
            "correct",
            "keep",
        )
