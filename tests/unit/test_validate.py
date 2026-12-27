import pytest

from ph_address.resolve import Resolver
from ph_address.synth.generator import generate
from ph_address.validate import check_row, check_rows

pytestmark = pytest.mark.slow


def test_places_that_fit_together_pass() -> None:
    # barangay San Carlos of the City of Lipa, Batangas
    resolved = Resolver().resolve("BRGY SAN CARLOS, LIPA CITY, BATANGAS")
    assert check_row(resolved.town_code, resolved.barangay_code, resolved.province) == []


def test_a_barangay_of_a_manila_district_fits_the_city_of_manila() -> None:
    resolved = Resolver().resolve("BRGY 649, TONDO, MANILA")
    assert resolved.barangay_code is not None
    assert check_row(resolved.town_code, resolved.barangay_code, resolved.province) == []


def test_impossible_rows_are_flagged() -> None:
    lipa = Resolver().resolve("BRGY SAN CARLOS, LIPA CITY, BATANGAS")
    makati = "1380300000"
    assert check_row(makati, lipa.barangay_code, None) == ["barangay outside the town"]
    assert check_row(lipa.town_code, None, "Cebu") == ["province is not the town's"]
    assert check_row(None, lipa.barangay_code, None) == ["barangay without a town"]
    assert check_row("9999999999", None, None) == ["town code not in the PSGC"]


@pytest.mark.parametrize("suite", ["realistic", "adversarial", "shifted"])
def test_r1_never_writes_an_impossible_row(suite: str) -> None:
    cases, _ = generate(1_500, seed=3, suite=suite)
    predictions = Resolver().resolve_frame(cases)
    problems = check_rows(predictions)
    assert (problems == "").all(), problems[problems != ""].value_counts().to_dict()
