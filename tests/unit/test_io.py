"""Reading address files as text, with quarantine and content-based record IDs."""

from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from ph_address.cli import app
from ph_address.io import IngestError, read_addresses, record_ids, write_ingested

ROWS = [
    {"address": "PUROK 2, BRGY. SAN JOSE, LIPA CITY, BATANGAS", "zip": "4217"},
    {"address": "", "zip": "4000"},
    {"address": "2024-01-05 00:00:00", "zip": "4000"},
    {"address": "12345", "zip": "1100"},
    {"address": "Sto. Niño, Parañaque", "zip": "1700"},
]


def _csv(tmp_path: Path, encoding: str = "utf-8") -> Path:
    path = tmp_path / "addresses.csv"
    pd.DataFrame(ROWS).to_csv(path, index=False, encoding=encoding)
    return path


def test_rows_that_cant_be_addresses_go_to_quarantine_with_a_reason(tmp_path: Path) -> None:
    ingested = read_addresses(_csv(tmp_path))
    assert len(ingested.records) == 2
    assert ingested.quarantine["reason"].tolist() == [
        "blank address",
        "looks like a date Excel made from the address",
        "only a number",
    ]
    assert ingested.quarantine["row_number"].tolist() == [3, 4, 5]  # as a spreadsheet shows them
    assert ingested.records["zip"].tolist() == ["4217", "1700"]  # text, leading digits kept


def test_windows_1252_files_are_read_and_the_encoding_recorded(tmp_path: Path) -> None:
    ingested = read_addresses(_csv(tmp_path, encoding="cp1252"))
    assert ingested.source["encoding"] == "cp1252"
    assert "Sto. Niño, Parañaque" in ingested.records["address"].tolist()


def test_xlsx_and_parquet_read_as_text(tmp_path: Path) -> None:
    frame = pd.DataFrame(ROWS)
    frame.to_excel(tmp_path / "a.xlsx", index=False)
    frame.to_parquet(tmp_path / "a.parquet", index=False)
    for name in ("a.xlsx", "a.parquet"):
        assert len(read_addresses(tmp_path / name).records) == 2


def test_codes_stored_as_numbers_are_flagged(tmp_path: Path) -> None:
    path = tmp_path / "codes.csv"
    pd.DataFrame(
        {"address": ["LIPA CITY", "BAUAN"], "psgc": ["401014000.0", "401005000.0"]}
    ).to_csv(path, index=False)
    assert any("leading zeros" in warning for warning in read_addresses(path).warnings)


def test_record_ids_follow_content_not_order() -> None:
    frame = pd.DataFrame({"address": ["A", "B", "A"]})
    ids = record_ids(frame)
    assert ids[0] != ids[1]
    assert ids[2] == ids[0] + "-2"  # an identical row gets a counter
    assert record_ids(frame.iloc[[1, 0]])[0] == ids[1]


def test_reading_the_same_file_twice_gives_identical_files(tmp_path: Path) -> None:
    source = _csv(tmp_path)
    first = write_ingested(read_addresses(source), tmp_path / "one")
    second = write_ingested(read_addresses(source), tmp_path / "two")
    for name in ("records.parquet", "quarantine.csv", "ingest.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


def test_a_missing_column_is_an_input_error(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="no column"):
        read_addresses(_csv(tmp_path), column="full_address")
    result = CliRunner().invoke(
        app, ["ingest", str(_csv(tmp_path)), "--out", str(tmp_path / "o"), "--column", "x"]
    )
    assert result.exit_code == 2
