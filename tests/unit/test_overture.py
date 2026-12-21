"""The Overture source: only address fields are read, personal data is dropped, towns match."""

from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ph_address.reference.gazetteer import Gazetteer
from ph_address.sources import overture

SOURCE = {"dataset": "meta", "license": "CDLA-Permissive-2.0"}


def _place(place_id: str, freeform: str, locality: str, country: str = "PH") -> dict[str, object]:
    return {
        "id": place_id,
        "addresses": [
            {
                "freeform": freeform,
                "locality": locality,
                "postcode": "",
                "region": None,
                "country": country,
            }
        ],
        "sources": [SOURCE],
        "phones": ["0917 000 0000"],  # in the file, but never read
    }


def test_extraction_keeps_ph_address_lines_and_drops_personal_data(
    gaz: Gazetteer, tmp_path: Path
) -> None:
    raw = tmp_path / "places.parquet"
    pq.write_table(
        pa.Table.from_pylist(
            [
                _place("a", "12 Rizal St", "Marikina"),
                _place("b", "Jalan Keningau", "Tongod", country="MY"),
                _place("c", "Purok 2, call 0917-123-4567", "Imus"),
                _place("d", "", "Imus"),
            ]
        ),
        raw,
    )
    rows = overture.extract(raw, gaz)
    assert len(rows) == 1
    assert "overture_id" not in rows.columns  # Overture's own ID would link back to names
    assert gaz.towns[rows.loc[0, "town_code"]].name == "City of Marikina"
    assert rows.loc[0, "license"] == "CDLA-Permissive-2.0"
    assert rows.attrs["dropped"] == {"phone number in the street text": 1}


def test_the_manifest_records_the_release_and_checksum() -> None:
    manifest = overture.manifest()
    assert manifest["release"] == "2026-12-16.0"
    assert len(str(manifest["sha256"])) == 64


def test_only_address_fields_are_read(gaz: Gazetteer, tmp_path: Path, monkeypatch) -> None:
    raw = tmp_path / "places.parquet"
    pq.write_table(pa.Table.from_pylist([_place("a", "12 Rizal St", "Marikina")]), raw)
    asked: list[list[str]] = []
    real = pq.read_table

    def spy(path: object, columns: list[str]) -> object:
        asked.append(columns)
        return real(path, columns=columns)

    monkeypatch.setattr(pq, "read_table", spy)
    overture.extract(raw, gaz)
    assert asked == [overture.READ]
