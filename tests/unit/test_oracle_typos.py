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
    return Generator(seed=3).oracle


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


def test_a_barangay_name_shared_within_its_town_is_abstain(oracle: Oracle, gaz: Gazetteer) -> None:
    # Lopez, Quezon has two barangays whose names read the same ("Rizal")
    town = gaz.towns[town_code(gaz, "Lopez", "Quezon")]
    shared = [b for b in gaz.barangays_by_town[town.code] if b.name.upper().startswith("RIZAL")]
    assert len(shared) >= 2
    truth = Truth(
        town=town,
        city_code=town.code,
        barangay=shared[0],
        region=gaz.region_of(town),
        province="Quezon",
        zip_code=None,
        profile="rural",
    )
    written = Written(
        style="formal",
        town_status="exact",
        town_text="LOPEZ",
        province="Quezon",
        barangay_status="exact",
        barangay_text="RIZAL",
    )
    assert oracle.expect(truth, written).barangay == ABSTAIN


def test_the_province_label_depends_on_the_text_not_the_truth(
    oracle: Oracle, gaz: Gazetteer
) -> None:
    # "SAN JUAN" alone: the readings span several provinces and Metro Manila
    written = Written(style="minimal", town_status="exact", town_text="SAN JUAN")
    labels = {
        oracle.expect(_truth(gaz, name, province), written).province
        for name, province in [("San Juan", "Batangas"), ("San Juan", "La Union")]
    }
    ncr = gaz.towns[town_code(gaz, "City of San Juan", None)]
    ncr_truth = Truth(
        town=ncr,
        city_code=ncr.code,
        barangay=gaz.barangays_by_town[ncr.code][0],
        region=gaz.region_of(ncr),
        province=None,
        zip_code=None,
        profile="urban",
    )
    labels.add(oracle.expect(ncr_truth, written).province)
    assert labels == {ABSTAIN}


def test_a_misspelled_barangay_that_points_to_one_town_makes_the_town_inferable() -> None:
    """Found by the blind label review: "MANGILUG SUR" (Mangilag Sur) with no town written
    points to Candelaria, Quezon, as a careful reader corrects it."""
    from ph_address.synth.generator import Generator

    generator = Generator(seed=3)
    inferred = 0
    for index in range(4000):
        _truth, written, _rendered, expect, _staff = generator.build(index)
        if (
            written.barangay_status == "typo"
            and written.town_status == "none"
            and expect.town == "either"
        ):
            inferred += 1
    assert inferred > 0


def test_a_misspelled_barangay_is_corrected_to_the_nearest_name_never_to_the_true_one(
    oracle: Oracle,
) -> None:
    """The correction can't read the truth: a misspelling equally near two names, or more than
    two letters off, is not corrected."""
    assert (
        oracle.nearest_barangay("MANGILUG SUR", {"MANGILAGSUR", "MANGILAGNORTE"}) == "MANGILAGSUR"
    )
    assert oracle.nearest_barangay("SIOALAN", {"SIBULAN", "SIPALAN"}) == "SIPALAN"
    assert oracle.nearest_barangay("SIOALAN", {"SIBULAN", "SHIOLAN", "SIGAYAN"}) is None
    assert oracle.nearest_barangay("MAEAGOK", {"MANAGOK"}) == "MANAGOK"
    assert oracle.nearest_barangay("LIOGOS", {"LONGOS", "LIGAS"}) is None


def test_the_town_label_of_a_misspelled_barangay_does_not_read_the_true_barangay() -> None:
    """Swap the true barangay for another of the same town: the same text keeps its town label."""
    import dataclasses

    generator = Generator(seed=3)
    checked = 0
    for index in range(6000):
        truth, written, _rendered, expect, _staff = generator.build(index)
        if written.barangay_status != "typo":
            continue
        others = [
            b for b in generator.gaz.barangays_by_town[truth.town.code] if b != truth.barangay
        ]
        if not others:
            continue
        swapped = dataclasses.replace(truth, barangay=others[0])
        assert generator.oracle.expect(swapped, written).town == expect.town
        checked += 1
    assert checked > 50


def test_a_misspelled_town_is_corrected_to_the_nearest_name_never_to_the_true_one(
    oracle: Oracle,
) -> None:
    """Found by the 22 December review: the correction used the true town's name."""
    near_two = Written(style="minimal", town_status="typo", town_text="BTUAN")  # BATUAN, BAUAN
    assert oracle.nearest_town(near_two) is None
    far = Written(style="minimal", town_status="typo", town_text="SOO. TIMAS")  # 4 letters off
    assert oracle.nearest_town(far) is None
    in_province = Written(
        style="formal", town_status="typo", town_text="BAYMBANG", province="Pangasinan"
    )
    assert oracle.nearest_town(in_province) == "BAYAMBANG"  # Bambang is in Nueva Vizcaya
