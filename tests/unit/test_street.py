import pytest

from ph_address.resolve import Resolver
from ph_address.street import street
from ph_address.synth.generator import generate

pytestmark = pytest.mark.slow


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        # the project owner's audit, cases 25 to 28
        (
            "Unit 2 (Ground Floor), 12 Mabini Street, Brgy. Santol, Balagtas, Bulacan 3016",
            "Unit 2 (Ground Floor), 12 Mabini St.",
        ),
        ("Brgy. Rizal, Rizal, Laguna", "Brgy. Rizal"),  # a barangay named like the town stays
        ("PILA PILA ST, BRGY SAN JUAN, CAINTA, RIZAL", "PILA PILA ST"),  # a doubled name stays
        ("12 CITIMART-BAUAN RD, BAUAN, BATANGAS", "12 CITIMART-BAUAN RD."),  # cut between words
        # the comma before the town left out
        ("1040 Metropolitan Ave Zapote St cor 2631 Sta Cruz Makati City 1205",
         "1040 Metropolitan Ave. Zapote St cor 2631"),
        ("PUROK 2, SAN ISIDRO", "PRK. 2, SAN ISIDRO"),  # an unsettled town stays
        ("QUEZON CITY HALL, ELLIPTICAL RD, QUEZON CITY", "QUEZON CITY HALL, ELLIPTICAL RD."),
        ("J. LUNA ST, LIPA CITY, BATANGAS", "J. LUNA ST"),  # a name after an initial stays
        ("MUNICIPALITY: ALAMINOS, PROVINCE: LAGUNA, Rizal St", "Rizal St"),
    ],
)  # fmt: skip
def test_the_street_is_what_the_settled_places_leave(cell: str, expected: str) -> None:
    found = street(cell)
    assert found.street == expected
    assert found.lost == []


def test_contacts_never_reach_the_street_and_notes_go_last() -> None:
    found = street("Lot 3 Purok 2 near chapel, Santol, Balagtas Bulacan 0917 123 4567")
    assert "0917" not in found.street
    assert found.street.endswith("near chapel")


@pytest.mark.parametrize("suite", ["realistic", "adversarial", "shifted"])
def test_no_word_of_the_address_is_lost(suite: str) -> None:
    # the audit's case 29: the words of the address equal the street, the places taken out and
    # the fillers dropped, on every generated address
    resolver = Resolver()
    cases, _ = generate(1_000, seed=3, suite=suite)
    lost = {
        text: found.lost
        for text in cases["text"]
        if (found := street(text, resolver.resolve(text), resolver=resolver)).lost
    }
    assert lost == {}
