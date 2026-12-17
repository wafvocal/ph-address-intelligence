"""The PhilHealth source's checks that don't need the PDFs: matching headings to PSGC,
the personal-data scan of street text, and the committed manifest."""

from pathlib import Path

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


@pytest.mark.parametrize(
    "street",
    ["UNIT 101-1023, TOWER 2", "LOT 123-4567, PHASE 2", "DR. SIXTO ANTONIO AVE., CANIOGAN"],
)
def test_unit_ranges_and_streets_named_after_people_are_kept(street: str) -> None:
    assert philhealth._personal(street) is None


@pytest.mark.parametrize(
    "street", ["BRGY 1, CEL 0917 555 0101", "TEL. NO. 8123-4567", "02-8123-4567"]
)
def test_phone_numbers_in_street_text_are_caught(street: str) -> None:
    assert philhealth._personal(street) == "phone number in the street text"


class _FakePage:
    def __init__(self, table: list[list[str | None]]) -> None:
        self.table = table

    def extract_table(self) -> list[list[str | None]]:
        return self.table


class _FakePdf:
    def __init__(self, pages: list[list[list[str | None]]]) -> None:
        self.pages = [_FakePage(table) for table in pages]

    def __enter__(self) -> "_FakePdf":
        return self

    def __exit__(self, *args: object) -> None:
        return None


HEADER = [
    "",
    "NAME OF HEALTH FACILITY",
    "TEL_NO",
    "EMAIL",
    "STREET",
    "MUNICIPALITY",
    "EXPIRE",
    "SEC",
]
TABLE = [
    HEADER,
    ["REGION IV-A (CALABARZON)", None, None, None, None, None, None, None],
    ["BATANGAS", None, None, None, None, None, None, None],
    ["1", "A CLINIC", "0917 000 0000", "a@b.c", "P. BURGOS ST., POBLACION", "LIPA CITY", "x", "P"],
    ["2", "B CLINIC", "", "", "P. Burgos St, Poblacion", "Lipa City", "x", "P"],  # near-duplicate
    ["3", "C CLINIC", "", "", "TEL. NO. 8123-4567, ZONE 1", "BAUAN", "x", "P"],
]


def test_extraction_keeps_only_address_columns_and_drops_what_it_must(
    gaz: Gazetteer, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import sys
    import types

    fake = types.ModuleType("pdfplumber")
    fake.open = lambda path: _FakePdf([TABLE])  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pdfplumber", fake)
    files = philhealth.manifest()["files"]  # type: ignore[index]
    monkeypatch.setattr(
        philhealth,
        "manifest",
        lambda: {"files": files[:1], "halves": {"province: Batangas": "scoring"}},
    )
    extracted = philhealth.extract([tmp_path / "x.pdf"], gaz)
    rows = extracted.rows
    assert rows[["street", "town", "province", "half"]].values.tolist() == [
        ["P. BURGOS ST., POBLACION", "LIPA CITY", "Batangas", "scoring"]
    ]
    assert extracted.dropped == {
        "phone number in the street text": 1,
        "duplicate of another row": 1,
    }
    assert "TEL_NO" not in rows.columns
    assert "EMAIL" not in rows.columns


def test_a_list_whose_columns_moved_is_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import sys
    import types

    moved = [
        ["", "NAME OF HEALTH FACILITY", "STREET", "MUNICIPALITY", "TEL_NO", "EMAIL", "X", "Y"]
    ]
    fake = types.ModuleType("pdfplumber")
    fake.open = lambda path: _FakePdf([moved])  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "pdfplumber", fake)
    with pytest.raises(philhealth.SourceError, match="unexpected columns"):
        philhealth._rows(tmp_path / "x.pdf", "hospitals")
