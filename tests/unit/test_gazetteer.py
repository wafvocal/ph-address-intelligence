import pytest
from tests.conftest import town_code

from ph_address.reference.gazetteer import Gazetteer

pytestmark = pytest.mark.slow


def test_gazetteer_size_and_edition(gaz: Gazetteer) -> None:
    assert 41_000 <= len(gaz.barangays) <= 43_000
    assert gaz.edition.startswith("2026")


def test_ncr_towns_have_no_province(gaz: Gazetteer) -> None:
    ncr = [town for town in gaz.towns.values() if town.is_ncr]
    assert len(ncr) >= 17
    assert all(town.province is None for town in ncr)


def test_independent_cities_get_their_geographic_province(gaz: Gazetteer) -> None:
    assert gaz.towns[town_code(gaz, "City of Cebu", "Cebu")].province == "Cebu"
    assert any(
        t.name == "City of Bacolod" and t.province == "Negros Occidental"
        for t in gaz.towns.values()
    )


def test_every_barangay_points_to_a_town(gaz: Gazetteer) -> None:
    assert all(bgy.town_code in gaz.towns for bgy in gaz.barangays.values())
