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


def test_a_source_column_named_like_an_output_field_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "clash.csv"
    pd.DataFrame({"full": ["REAL ADDRESS"], "address": ["OTHER"]}).to_csv(path, index=False)
    with pytest.raises(IngestError, match="rename them"):
        read_addresses(path, column="full")


def test_a_stray_byte_falls_back_to_windows_1252_with_a_warning(tmp_path: Path) -> None:
    path = tmp_path / "mixed.csv"
    path.write_bytes("address\nSto. Niño, Parañaque\n".encode() + b"DO\xd1A, MANILA\n")
    ingested = read_addresses(path)
    assert ingested.source["encoding"] == "cp1252"
    assert any("line 3" in warning for warning in ingested.warnings)
    assert any("mix encodings" in warning for warning in ingested.warnings)


def test_utf16_and_blank_lines_keep_their_row_numbers(tmp_path: Path) -> None:
    path = tmp_path / "utf16.csv"
    path.write_text("address\nLIPA CITY\n\n12345\n", encoding="utf-16")
    ingested = read_addresses(path)
    assert ingested.source["encoding"] == "utf-16"
    assert ingested.quarantine["row_number"].tolist() == [3, 4]  # the blank line counts


def test_extra_sheets_and_code_columns_are_flagged(tmp_path: Path) -> None:
    path = tmp_path / "book.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame({"address": ["LIPA", "BAUAN"], "zip": [4217, 400]}).to_excel(
            writer, sheet_name="S1", index=False
        )
        pd.DataFrame({"address": ["X"]}).to_excel(writer, sheet_name="S2", index=False)
    warnings = read_addresses(path).warnings
    assert any("2 sheets" in warning for warning in warnings)
    assert any("different lengths" in warning for warning in warnings)


def test_unquoted_commas_in_a_one_column_file_stay_in_the_address(tmp_path) -> None:
    """Found by the v1.0 audit: pandas cut such rows or crashed."""
    from ph_address.io import _read_csv

    path = tmp_path / "rows.csv"
    path.write_text("address\n123 Rizal St, Makati\nPurok 2, Capas, Tarlac\n", encoding="utf-8")
    frame = _read_csv(path)[0]
    assert frame["address"].tolist() == ["123 Rizal St, Makati", "Purok 2, Capas, Tarlac"]


def test_a_row_wider_than_the_header_is_refused(tmp_path) -> None:
    import pytest

    from ph_address.io import IngestError, _read_csv

    path = tmp_path / "rows.csv"
    path.write_text("id,address\n1,123 Rizal St, Makati\n", encoding="utf-8")
    with pytest.raises(IngestError, match="line 2"):
        _read_csv(path)


def test_rows_whose_locality_names_a_town_of_the_other_half_are_flagged() -> None:
    import pandas as pd

    from ph_address.reference.gazetteer import load_gazetteer
    from ph_address.sources.osm import crosses_halves

    gaz = load_gazetteer()
    tanauan = next(t.code for t in gaz.towns.values() if t.name == "City of Tanauan")
    frame = pd.DataFrame(
        {
            "town_code": [tanauan, None, None],
            "half": ["calibration", "scoring", "calibration"],
            "locality": ["Tanauan", "Tanauan", "Tanauan"],
        }
    )
    assert crosses_halves(frame, "locality", gaz).tolist() == [False, True, False]


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('address\n"12 Mabini St, Makati\n34 Rizal St\n', "quote left open"),
        ("id,address,address\n1,a,b\n", "used more than once"),
        ('id,address\n1,"a\nb"\n2,"x", y\n', "line 4"),  # the line, not the row
    ],
)
def test_broken_csv_files_are_refused_with_where(tmp_path, content: str, message: str) -> None:
    from ph_address.io import IngestError, _read_csv

    path = tmp_path / "rows.csv"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(IngestError, match=message):
        _read_csv(path)


def test_a_locality_with_city_wording_also_crosses_halves() -> None:
    import pandas as pd

    from ph_address.reference.gazetteer import load_gazetteer
    from ph_address.sources.osm import crosses_halves

    gaz = load_gazetteer()
    tanauan = next(t.code for t in gaz.towns.values() if t.name == "City of Tanauan")
    frame = pd.DataFrame(
        {
            "town_code": [tanauan, None, None],
            "half": ["calibration", "scoring", "scoring"],
            "locality": ["Tanauan", "Tanauan City", "City of Tanauan"],
        }
    )
    assert crosses_halves(frame, "locality", gaz).tolist() == [False, True, True]


def test_empty_unnamed_trailing_columns_are_dropped(tmp_path) -> None:
    from ph_address.io import _read_csv

    path = tmp_path / "rows.csv"
    path.write_text("address,,\n123 Rizal St,,\nPurok 2,,\n", encoding="utf-8")
    assert _read_csv(path)[0]["address"].tolist() == ["123 Rizal St", "Purok 2"]
