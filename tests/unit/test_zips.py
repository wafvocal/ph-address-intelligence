import pytest
from tests.conftest import town_code

from ph_address.reference.gazetteer import Gazetteer
from ph_address.reference.zips import load_zip_index

pytestmark = pytest.mark.slow


def test_zip_index_matches_unambiguous_towns(gaz: Gazetteer) -> None:
    zips = load_zip_index()
    assert "3015" in zips.zips_for(town_code(gaz, "Guiguinto", "Bulacan"))


def test_unmatched_entries_are_counted_not_assigned() -> None:
    zips = load_zip_index()
    assert zips.unmatched / zips.entries < 0.35
    assert len(zips.towns_by_zip) == zips.entries - zips.unmatched


def test_an_area_named_like_another_town_stays_in_its_city() -> None:
    # PHLPost lists "Santa Cruz, Makati" (1205), "Valenzuela, Makati" (1208) and "Santa Ana,
    # Pateros" (1621): areas of those cities, never Manila's Santa Cruz district or Valenzuela
    zips = load_zip_index()
    assert zips.towns_by_zip["1205"] == "1380300000"  # City of Makati
    assert zips.towns_by_zip["1208"] == "1380300000"
    assert zips.towns_by_zip["1621"] == "1381701000"  # Pateros
