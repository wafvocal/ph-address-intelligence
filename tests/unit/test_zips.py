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
