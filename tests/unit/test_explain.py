"""The one-address table behind notebooks/02_try_an_address.ipynb."""

from __future__ import annotations

from ph_address.explain import COLUMNS, look_up, look_up_many


def _row(table, part: str) -> dict[str, str]:
    return table.set_index("part").loc[part].to_dict()


def test_a_settled_address_gives_every_part_with_its_code() -> None:
    table = look_up("Purok 2, Brgy. Cristo Rey, Capas, Tarlac 2315")
    assert table.columns.tolist() == COLUMNS
    assert _row(table, "town or city")["resolved to"] == "Capas"
    assert _row(table, "barangay")["resolved to"] == "Cristo Rey"
    assert _row(table, "province")["PSGC code"] == "0306900000"
    assert "out of scope" in _row(table, "district")["how"]


def test_a_lone_town_name_is_held_for_review_not_filled() -> None:
    town = _row(look_up("Lot 4, Mabini St, San Pedro"), "town or city")
    assert town["resolved to"] == ""
    assert "for review" in town["how"]


def test_a_manila_barangay_names_its_district() -> None:
    table = look_up("Blk 3 Lot 7, Brgy 123, Tondo, Manila")
    assert _row(table, "town or city")["resolved to"] == "City of Manila"
    assert _row(table, "district")["resolved to"].startswith("Tondo")
    assert _row(table, "province")["how"] == "Metro Manila has no province"


def test_many_addresses_give_one_row_each() -> None:
    table = look_up_many(["Lot 4, Mabini St, San Pedro", "Brgy. Cristo Rey, Capas, Tarlac"])
    assert table["town or city"].tolist() == ["", "Capas"]
    assert table["for review"].iloc[0].startswith("City of San Pedro")


def test_a_written_manila_district_fills_the_district_row() -> None:
    table = look_up("Sampaloc, Manila 1008")
    assert _row(table, "district")["resolved to"] == "Sampaloc"
    assert "district of Manila" in _row(table, "barangay")["how"]


def test_a_zip_matched_through_its_city_fills_no_town_alone() -> None:
    table = look_up("1203")
    assert _row(table, "town or city")["resolved to"] == ""
    assert "fills none alone" in _row(table, "ZIP")["how"]


def test_compare_switches_marks_a_changed_town() -> None:
    from ph_address.explain import compare_switches

    table = compare_switches(["123 Rizal St, Capas"], cautious=False)
    assert table.loc[0, "default: town"] == ""
    assert table.loc[0, "chosen: town"] == "Capas, Tarlac"
    assert table.loc[0, "changed"] == "yes"
    assert compare_switches(["123 Rizal St, Capas"]).loc[0, "changed"] == ""


def test_stored_switch_effects_cover_every_setting_and_rate() -> None:
    from ph_address.explain import switch_effects, zip_break_even
    from ph_address.synth.generator import GENERATOR_VERSION

    effects = switch_effects()
    assert set(effects["setting"]) == {"default", "strict_zip", "permissive"}
    assert set(effects["suite"]) == {"realistic", "adversarial", "shifted"}
    sweep = zip_break_even()
    assert set(sweep["cheaper"]) <= {"on", "off"}
    # the stored numbers are tied to a generator version; rerun scripts/measure_switches.py
    from ph_address.explain import _effects

    assert _effects()["generator_version"] == GENERATOR_VERSION
