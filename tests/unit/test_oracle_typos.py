"""Typos are recoverable only when the corrected name settles the place (review finding B3)."""

import random

import pytest
from tests.conftest import town_code

from ph_address.reference.gazetteer import Gazetteer
from ph_address.synth.compose import Written, _typo_not_a_place
from ph_address.synth.expectations import ABSTAIN, EITHER, Oracle
from ph_address.synth.generator import Generator
from ph_address.synth.sampler import Truth

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def oracle() -> Oracle:
    return Generator(seed=7).oracle


def _truth(gaz: Gazetteer, name: str, province: str) -> Truth:
    town = gaz.towns[town_code(gaz, name, province)]
    return Truth(
        town=town,
        city_code=town.code,
        barangay=gaz.barangays_by_town[town.code][0],
        region=gaz.region_of(town),
        province=province,
        zip_code=None,
        profile="rural",
    )


def test_typo_in_an_ambiguous_town_name_is_abstain(oracle: Oracle, gaz: Gazetteer) -> None:
    truth = _truth(gaz, "Guiguinto", "Bulacan")
    written = Written(style="minimal", town_status="typo", town_text="GUIGUNTO")
    assert oracle.expect(truth, written).town == EITHER  # unique name: recoverable

    shared = _truth(gaz, "Calamba", "Misamis Occidental")
    written = Written(style="minimal", town_status="typo", town_text="CALAMBAA")
    assert oracle.expect(shared, written).town == ABSTAIN  # two Calambas, no province


def test_typo_with_its_province_written_is_either(oracle: Oracle, gaz: Gazetteer) -> None:
    truth = _truth(gaz, "Calamba", "Misamis Occidental")
    written = Written(
        style="formal", town_status="typo", town_text="CALAMBAA", province="Misamis Occidental"
    )
    assert oracle.expect(truth, written).town == EITHER


def test_typos_that_spell_a_real_place_are_not_used() -> None:
    rng = random.Random(1)
    assert _typo_not_a_place("GUIGUINTO", rng, lambda _text: True) == "GUIGUINTO"
    typed = _typo_not_a_place("GUIGUINTO", rng, lambda _text: False)
    assert typed != "GUIGUINTO"
