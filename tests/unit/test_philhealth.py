"""The PhilHealth source's checks that don't need the PDFs: matching headings to PSGC,
the personal-data scan of street text, and the committed manifest."""

import pytest

from ph_address.reference.gazetteer import Gazetteer
from ph_address.sources import philhealth


@pytest.mark.parametrize(
    ("heading", "province"),
    [
        ("BATANGAS", "Batangas"),
        ("PROVINCE OF RIZAL", "Rizal"),
        ("CEBU PROVINCE", "Cebu"),
        ("NORTH COTABATO", "Cotabato"),
        ("MOUNTAIN PROVINCE", "Mountain Province"),
        ("ANGELES CITY", "Pampanga"),
        ("QUEZON CITY", philhealth.METRO_MANILA),
        ("CITY OF MANILA", philhealth.METRO_MANILA),
        ("LAS PI�AS CITY", philhealth.METRO_MANILA),  # damaged in the PDF itself
    ],
)
def test_headings_are_matched_to_psgc(gaz: Gazetteer, heading: str, province: str) -> None:
    assert philhealth._province_of(heading, gaz) == province


def test_an_unknown_heading_is_not_guessed(gaz: Gazetteer) -> None:
    assert philhealth._province_of("REGION OF NOWHERE", gaz) is None


@pytest.mark.parametrize(
    ("street", "reason"),
    [
        ("BLK 2 LOT 3, CALL 0917-123-4567", "phone number in the street text"),
        ("c/o clinic@example.com, POBLACION", "email in the street text"),
        ("DR. CRUZ RESIDENCE, ZONE 4", "personal title in the street text"),
        ("RIZAL ST., BRGY. POBLACION", None),
    ],
)
def test_street_text_with_personal_data_is_caught(street: str, reason: str | None) -> None:
    assert philhealth._personal(street) == reason


def test_every_file_in_the_manifest_has_a_checksum_and_a_date() -> None:
    for entry in philhealth.manifest()["files"]:  # type: ignore[attr-defined]
        assert len(entry["sha256"]) == 64
        assert entry["list_date"].startswith("2026-")
