"""Checking a whole file (ph_address.dataset) and the file types the reader takes."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from ph_address import dataset
from ph_address.io import IngestError, read_addresses, read_table

ROWS = [
    {"addr": "Purok 2, Brgy. Cristo Rey", "town": "Capas", "prov": "Tarlac"},
    {"addr": "123 Rizal St, Capas", "town": "", "prov": ""},
    {"addr": "Blk 4 Lot 2, Mabini St", "town": "Lipa", "prov": "Batangas"},
    {"addr": "N/A", "town": "", "prov": ""},
    {"addr": "Lot 1, Purok 3, Brgy. San Jose, Lipa City, Batangas 4217", "town": "", "prov": ""},
]


@pytest.fixture
def csv_file(tmp_path: Path) -> Path:
    path = tmp_path / "addresses.csv"
    pd.DataFrame(ROWS).to_csv(path, index=False)
    return path


def test_preview_puts_the_address_column_first_and_names_the_others(csv_file: Path) -> None:
    table, _ = dataset.preview(csv_file)
    kinds = dict(zip(table["column"], table["looks like"], strict=True))
    assert table.loc[0, "column"] == "addr"
    assert kinds["town"] == "town"
    assert kinds["prov"] == "province"


def test_join_appends_columns_in_order_and_skips_blanks(csv_file: Path) -> None:
    data = dataset.load(csv_file, "addr", join=["town", "prov"])
    texts = data.rows.set_index("address")["text"]
    assert texts["Purok 2, Brgy. Cristo Rey"] == "Purok 2, Brgy. Cristo Rey, Capas, Tarlac"
    assert texts["123 Rizal St, Capas"] == "123 Rizal St, Capas"
    with pytest.raises(ValueError, match="no column"):
        dataset.load(csv_file, "addr", join=["city"])


def test_run_gives_each_row_a_status(csv_file: Path) -> None:
    results = dataset.run(dataset.load(csv_file, "addr", join=["town", "prov"]))
    status = results.set_index("address")["status"]
    assert status["Purok 2, Brgy. Cristo Rey"] == "filled"
    assert status["123 Rizal St, Capas"] == "for review"
    assert status["N/A"] == "blank"
    filled = results.set_index("address").loc["Purok 2, Brgy. Cristo Rey"]
    assert filled["town or city"] == "Capas"
    assert filled["province"] == "Tarlac"
    assert filled["region"].startswith("Region III")
    assert results["status"].isin({"filled", "for review", "blank"}).all()


def test_profile_counts_placeholders_and_duplicates(csv_file: Path) -> None:
    table = dataset.profile(dataset.load(csv_file, "addr")).set_index("rows with")
    assert table.loc["not an address", "rows"] == "1"
    assert table.loc["the same text as an earlier row", "rows"] == "0"


def test_advice_measures_what_a_join_adds(csv_file: Path) -> None:
    data = dataset.load(csv_file, "addr")
    lines = dataset.advice(data, dataset.run(data))
    join = next(line for line in lines if line.startswith("**Join a column.**"))
    assert "'town'" in join
    assert "'prov'" in join
    assert any(line.startswith("**Check it yourself.**") for line in lines)
    joined = dataset.load(csv_file, "addr", join=["town", "prov"])
    assert not any(
        line.startswith("**Join") for line in dataset.advice(joined, dataset.run(joined))
    )


def test_why_not_filled_reads_the_text() -> None:
    assert dataset.why_not_filled("123 Rizal St, Capas", "for review").startswith("a lone town")
    assert "towns have one" in dataset.why_not_filled("Brgy. Poblacion", "blank")
    banded = dataset.why_not_filled("Brgy. Poblacion", "blank", exact=False)
    assert "more than 50" in banded


def test_zip_check_counts_a_zip_that_names_another_town(tmp_path: Path) -> None:
    path = tmp_path / "z.csv"
    pd.DataFrame(
        {"a": ["Brgy. Cristo Rey, Capas, Tarlac 2315", "Brgy. San Jose, Lipa, Batangas 2315"]}
    ).to_csv(path, index=False)
    check = dataset.zip_check(dataset.run(dataset.load(path, "a")))
    assert check.checked == 2
    assert check.disagree == 1


def test_spot_check_round_trip(csv_file: Path, tmp_path: Path) -> None:
    data = dataset.load(csv_file, "addr", join=["town", "prov"])
    results = dataset.run(data)
    files = dataset.export(data, results, tmp_path / "out")
    assert {f.name for f in files} == {
        "results.csv", "review.csv", "spot_check.csv", "quarantine.csv"
    }  # fmt: skip
    sheet = pd.read_csv(tmp_path / "out" / "spot_check.csv", dtype=str, keep_default_na=False)
    assert len(sheet) == (results["status"] == "filled").sum()
    sheet["town right? (yes/no)"] = ["yes"] * (len(sheet) - 1) + ["no"]
    sheet.to_csv(tmp_path / "marked.csv", index=False)
    scored = dataset.score_spot_check(tmp_path / "marked.csv")
    assert scored["marked"] == len(sheet)
    assert scored["right"] == len(sheet) - 1
    assert scored["clears 98%"] is False
    # Excel needs the byte-order mark to show Ñ
    assert (tmp_path / "out" / "results.csv").read_bytes().startswith(b"\xef\xbb\xbf")


def test_switch_effects_compares_on_a_sample(csv_file: Path) -> None:
    data = dataset.load(csv_file, "addr", join=["town", "prov"])
    table = dataset.switch_effects(data, rows=3)
    assert table.attrs["rows compared"] == 3
    assert table.loc[0, "towns changed from the default"] == "0"


@pytest.mark.parametrize("suffix", [".tsv", ".txt", ".json", ".jsonl"])
def test_the_reader_takes_more_file_types(tmp_path: Path, suffix: str) -> None:
    addresses = ["Brgy. Cristo Rey, Capas, Tarlac", "Lipa City, Batangas"]
    path = tmp_path / f"a{suffix}"
    if suffix == ".tsv":
        path.write_text("address\tnote\n" + "".join(f"{a}\tx\n" for a in addresses), "utf-8")
    elif suffix == ".txt":
        path.write_text("\n".join(addresses) + "\n", "utf-8")
    elif suffix == ".json":
        path.write_text(json.dumps([{"address": a, "n": 1} for a in addresses]), "utf-8")
    else:
        path.write_text("".join(json.dumps({"address": a}) + "\n" for a in addresses), "utf-8")
    ingested = read_addresses(path, column="address")
    assert ingested.records["address"].tolist() == addresses
    first = 2 if suffix == ".tsv" else 1
    assert ingested.records["row_number"].tolist() == [first, first + 1]


def test_old_excel_files_are_refused_with_advice(tmp_path: Path) -> None:
    path = tmp_path / "old.xls"
    path.write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(IngestError, match=r"save it as \.xlsx"):
        read_table(path)


def test_a_workbook_sheet_can_be_chosen(tmp_path: Path) -> None:
    pytest.importorskip("openpyxl")
    path = tmp_path / "book.xlsx"
    with pd.ExcelWriter(path) as writer:
        pd.DataFrame({"x": ["1"]}).to_excel(writer, sheet_name="notes", index=False)
        pd.DataFrame({"address": ["Capas, Tarlac"]}).to_excel(
            writer, sheet_name="list", index=False
        )
    assert read_addresses(path, sheet="list").records["address"].tolist() == ["Capas, Tarlac"]
    with pytest.raises(IngestError, match="no sheet"):
        read_addresses(path, sheet="missing")


def test_a_blank_address_with_a_joined_town_is_kept(tmp_path: Path) -> None:
    path = tmp_path / "split.csv"
    pd.DataFrame(
        {"addr": ["", "", "Purok 2, Brgy. Cristo Rey"], "town": ["Capas", "", "Capas"]}
    ).to_csv(path, index=False)
    plain = dataset.load(path, "addr")
    assert len(plain.rows) == 1
    assert len(plain.quarantine) == 2
    joined = dataset.load(path, "addr", join=["town"])
    assert joined.rows["row_number"].tolist() == [2, 4]
    assert joined.rows.loc[0, "text"] == "Capas"
    assert joined.quarantine["row_number"].tolist() == [3]


def test_jsonl_row_numbers_follow_the_file_lines(tmp_path) -> None:
    path = tmp_path / "a.jsonl"
    path.write_text(
        '{"address": "A, MAKATI"}\n\n{"address": ""}\n{"address": "C, PASIG"}\n', encoding="utf-8"
    )
    ingested = read_addresses(path)
    assert ingested.quarantine["row_number"].tolist() == [3]
    assert ingested.records["row_number"].tolist() == [1, 4]


def test_json_integers_stay_integers_beside_nulls(tmp_path) -> None:
    path = tmp_path / "a.json"
    path.write_text('[{"address": "A", "zip": 1209}, {"address": "B", "zip": null}]')
    frame, _ = read_table(path)
    assert frame["zip"].tolist() == ["1209", ""]


def test_utf16_text_file_is_read(tmp_path) -> None:
    path = tmp_path / "a.txt"
    path.write_bytes("STO. NIÑO, MAKATI\nBRGY 1, PASIG\n".encode("utf-16"))
    frame, _ = read_table(path)
    assert frame["address"].tolist() == ["STO. NIÑO, MAKATI", "BRGY 1, PASIG"]


def test_join_gain_keeps_columns_already_joined(tmp_path) -> None:
    path = tmp_path / "a.csv"
    rows = [("N RIZAL ST POBLACION", "SAN JOSE", "NUEVA ECIJA")] * 20 + [
        ("N RIZAL ST POBLACION", "SAN JOSE", "BATANGAS")
    ] * 20
    pd.DataFrame(rows, columns=["address", "City", "Province"]).to_csv(path, index=False)
    data = dataset.load(path, "address", join=["City"])
    before, after = dataset.join_gain(data, path, ["Province"])
    assert after > before


def test_spot_check_saved_by_excel_as_windows_1252(tmp_path) -> None:
    path = tmp_path / "spot.csv"
    pd.DataFrame({"address": ["STO. NIÑO, MAKATI"], "town right? (yes/no)": ["yes"]}).to_csv(
        path, index=False, encoding="cp1252"
    )
    assert dataset.score_spot_check(path)["right"] == 1


def test_exports_are_formula_safe() -> None:
    import pandas as pd

    from ph_address.dataset import formula_safe

    frame = pd.DataFrame({"text": ['=HYPERLINK("x")', "@SUM(1)", "12 Mabini St"], "n": [1, 2, 3]})
    safe = formula_safe(frame)
    assert safe["text"].tolist() == ['\'=HYPERLINK("x")', "'@SUM(1)", "12 Mabini St"]
    assert safe["n"].tolist() == [1, 2, 3]
