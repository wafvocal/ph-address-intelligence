import pandas as pd
import pytest

from ph_address import workbook
from ph_address.workbook import change_report, write_xlsx

openpyxl = pytest.importorskip("openpyxl")


def test_text_that_looks_like_a_formula_stays_text(tmp_path) -> None:
    path = tmp_path / "out.xlsx"
    write_xlsx(
        {
            "Results": pd.DataFrame(
                {"address": ['=HYPERLINK("x")', "12 Mabini St"], "n": [1, None]}
            )
        },
        path,
    )
    sheet = openpyxl.load_workbook(path)["Results"]
    assert sheet["A2"].value == '=HYPERLINK("x")'
    assert sheet["A2"].data_type == "s"  # text, never a formula
    assert sheet["B3"].value is None


def test_a_table_too_long_for_a_sheet_goes_to_a_csv(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(workbook, "MAX_SHEET_ROWS", 2)
    written = write_xlsx({"Results": pd.DataFrame({"a": [1, 2, 3]})}, tmp_path / "out.xlsx")
    assert [p.name for p in written] == ["out.xlsx", "out_Results.csv"]
    sheet = openpyxl.load_workbook(written[0])["Results"]
    assert "out_Results.csv" in sheet["A2"].value


def test_the_change_report_counts_changed_values() -> None:
    old = pd.DataFrame(
        {"record_id": ["1", "2", "3"], "town": ["Lipa", "", "Bauan"], "x": [1, 2, 3]}
    )
    new = pd.DataFrame(
        {"record_id": ["1", "2", "4"], "town": ["Lipa", "Taal", "Lemery"], "x": [1, 2, 3]}
    )
    summary, changes = change_report(old, new)
    counts = dict(zip(summary["column"], summary["rows changed"], strict=True))
    assert counts == {"town": 1, "x": 0, "(rows added)": 1, "(rows removed)": 1}
    assert changes.to_dict("records") == [
        {"record_id": "2", "column": "town", "old": "", "new": "Taal"}
    ]


@pytest.mark.slow
def test_the_verdict_workbook_puts_the_worst_rows_first(tmp_path) -> None:
    from ph_address.triage import triage_parts
    from ph_address.verdicts import RecordChecker

    rows = pd.DataFrame(
        {
            "text": ["PUROK 2, SANTOL, BALAGTAS, BULACAN", "PUROK 2", "PUROK 9"],
            "town": ["Balagtas", "Balagtas", ""],
            "barangay": ["Santol", "Santol", "Nowhere"],
        }
    )
    checked = RecordChecker().check_frame(rows, town="town", barangay="barangay")
    checked = checked.join(
        triage_parts(
            checked, rows["text"], {"town": rows["town"], "barangay": rows["barangay"]}, set()
        )
    )
    path = tmp_path / "verdicts.xlsx"
    workbook.verdict_workbook(checked, rows, path)
    book = openpyxl.load_workbook(path)
    assert book.sheetnames == ["Summary", "By place", "Ready", "Spot check"]
    spot = list(book["Spot check"].iter_rows(values_only=True))
    assert spot[0][:2] == ("check priority", "parts to check")
    assert [row[0] for row in spot[1:]] == sorted(row[0] for row in spot[1:])
