"""Regressions for the end-of-day review of 28 December 2026 (docs: daily log)."""

from pathlib import Path

import pandas as pd
import pytest
from typer.testing import CliRunner

from ph_address.cli import app
from ph_address.consistency import apply_same_address
from ph_address.street import street
from ph_address.verdicts import NO_BASIS, SAME_ADDRESS, RecordChecker, cell_text
from ph_address.workbook import change_report, write_xlsx

pytestmark = pytest.mark.slow
TONDO_BRGY_20 = "1380601020"


@pytest.fixture(scope="module")
def checker() -> RecordChecker:
    return RecordChecker()


def test_a_typed_province_against_the_typed_town_needs_checking(checker: RecordChecker) -> None:
    province = checker.check("", "LIPA CITY", "", "LAGUNA")["province"]
    assert (province.verdict, province.basis, province.value) == ("correct", NO_BASIS, "Batangas")


def test_a_typed_barangay_must_lie_in_the_district_written(checker: RecordChecker) -> None:
    elsewhere = checker.check("Ermita, Manila", "MANILA", "BARANGAY 20")["barangay"]
    assert elsewhere.verdict == "flag"
    inside = checker.check("Tondo, Manila", "MANILA", "BARANGAY 20")["barangay"]
    assert (inside.verdict, inside.value) == ("keep", TONDO_BRGY_20)


def test_short_forms_and_province_wording_are_read(checker: RecordChecker) -> None:
    assert [t.name for t in checker.towns.typed_towns("QC")] == ["Quezon City"]
    assert checker.typed_province("BATANGAS PROVINCE") == (True, "Batangas")
    province = checker.check("Lipa City, Batangas", "LIPA CITY", "", "BATANGAS PROVINCE")
    assert province["province"].verdict == "respell"


@pytest.mark.parametrize(
    ("value", "text"),
    [(20, "20"), (20.0, "20"), (float("nan"), ""), (None, ""), (pd.NA, ""), (" Lipa ", "Lipa")],
)
def test_typed_cells_from_files_are_read_as_text(value: object, text: str) -> None:
    assert cell_text(value) == text


def test_a_fill_never_contradicts_a_typed_province(checker: RecordChecker) -> None:
    frame = pd.DataFrame(
        {
            "text": [
                "UNIT 4, GOLDEN SAMPAGUITA BLDG, BRGY SANTOL, BALAGTAS, BULACAN",
                "UNIT 4, GOLDEN SAMPAGUITA BLDG",
            ],
            "town": ["Balagtas", ""],
            "province": ["Bulacan", "Laguna"],
        }
    )
    checked = checker.check_frame(frame, town="town", province="province")
    filled = apply_same_address(checked, frame["text"], frame["town"], checker)
    assert filled["town basis"].iloc[1] != SAME_ADDRESS


def test_control_characters_and_long_text_fit_a_sheet(tmp_path: Path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    path = tmp_path / "out.xlsx"
    write_xlsx({"Results": pd.DataFrame({"a": ["Brgy Sabang\x0b Lipa City", "x" * 40_000]})}, path)
    sheet = openpyxl.load_workbook(path)["Results"]
    assert sheet["A2"].value == "Brgy Sabang  Lipa City"
    assert len(sheet["A3"].value) == 32_767


def test_compare_runs_refuses_repeated_keys() -> None:
    run = pd.DataFrame({"record_id": ["1", "1", "2"], "town": ["a", "b", "c"]})
    with pytest.raises(ValueError, match="repeats"):
        change_report(run, run)


def test_per_part_options_need_a_typed_part(tmp_path: Path) -> None:
    rows = tmp_path / "rows.csv"
    pd.DataFrame({"address": ["Lipa City, Batangas"], "town": ["Lipa"]}).to_csv(rows, index=False)
    result = CliRunner().invoke(
        app,
        ["check", str(rows), "--out", str(tmp_path / "out.parquet"), "--consistent-ready"],
    )
    assert result.exit_code == 2
    assert not (tmp_path / "out.parquet").exists()


def test_text_cut_for_length_is_reported_lost() -> None:
    cell = "12 MABINI ST, LIPA CITY, BATANGAS, " + "NEAR THE OLD MARKET " * 120
    assert len(cell) > 2000
    assert "MARKET" in street(cell).lost


@pytest.fixture(scope="module")
def resolver():
    from ph_address.resolve import Resolver

    return Resolver()


@pytest.mark.parametrize(
    "text",
    [
        "PUROK 1, TAMBOGON, CEBU 6011",  # a barangay of San Remigio, one letter off
        "PUROK 1, PALACAN, ISABELA",
        "PUROK 1, BAACAY, ALBAY",
        "PUROK 1 SAN MIGUEL CITY",  # a Manila district's name with city wording is no city
        "PUROK 1, SAN MIGUEL CITY",
    ],
)
def test_no_town_from_a_misspelled_barangay_or_a_district_called_city(resolver, text) -> None:
    assert resolver.resolve(text).town_code is None


@pytest.mark.parametrize(
    ("text", "town"),
    [("GUBAT, SORSOGOM", "Gubat"), ("ODIONGAN, ROMBLOM", "Odiongan")],
)
def test_a_misspelled_province_is_no_town(resolver, text, town) -> None:
    found = resolver.resolve(text)
    code = found.town_code or found.review_town_code
    assert resolver.gaz.towns[code].name == town


@pytest.mark.parametrize(
    ("text", "barangay"),
    [
        ("45 SAN JOAQUIN, SANTOLN, PASIG CITY", "Santolan"),
        ("123 SANTA ANA, BAGUMBAYN, TAGUIG CITY", "Bagumbayan"),
        ("PUROK 1, SAN SIMON, CURRIMAO, ILOCOS NORTE", "San Simeon"),
        ("1040 METROPOLITAN AVE ZAPOTE ST COR 2631 STA CRUZ 1205 MAKATI CITY", "Santa Cruz"),
    ],
)
def test_the_written_barangay_is_corrected_before_a_street(resolver, text, barangay) -> None:
    found = resolver.resolve(text)
    assert resolver.gaz.barangays[found.barangay_code].name == barangay
