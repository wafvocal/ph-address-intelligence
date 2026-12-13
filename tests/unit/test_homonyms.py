import pytest
from tests.conftest import town_code

from ph_address.reference.gazetteer import Gazetteer
from ph_address.reference.homonyms import load_homonym_index

pytestmark = pytest.mark.slow


def test_tautonyms_are_found(gaz: Gazetteer) -> None:
    index = load_homonym_index()
    assert town_code(gaz, "City of Tarlac", "Tarlac") in index.tautonyms
    assert town_code(gaz, "Bulacan", "Bulacan") in index.tautonyms


def test_unique_names_are_not_risky(gaz: Gazetteer) -> None:
    assert town_code(gaz, "Guiguinto", "Bulacan") not in load_homonym_index().risky_towns()
