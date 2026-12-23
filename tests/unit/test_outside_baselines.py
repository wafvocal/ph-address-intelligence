"""The outside baselines (B1 fuzzy, B2 the psgc package) on the prediction contract."""

from __future__ import annotations

import pandas as pd
import pytest

from ph_address.baselines.outside import FuzzyResolver, PsgcPackageResolver
from ph_address.reference.gazetteer import load_gazetteer


@pytest.fixture(scope="module")
def fuzzy() -> FuzzyResolver:
    return FuzzyResolver(load_gazetteer())


def _town(answer: dict[str, str | None]) -> str | None:
    code = answer["pred_city_code"]
    return load_gazetteer().towns[code].name if code else None


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("Purok 2, Brgy. Cristo Rey, Capas, Tarlac 2315", "Capas"),
        ("Brgy San Antonio, Quezon City 1105", "Quezon City"),  # written with city wording
        ("45 Burgos St, Lipa City, Batangas", "City of Lipa"),
        ("Zone 4, Poblacion, Cebu", None),  # no town written
    ],
)
def test_fuzzy_matching_fills_a_single_close_town(fuzzy: FuzzyResolver, text: str, town) -> None:
    assert _town(fuzzy.resolve(text)) == town


def test_baselines_write_the_prediction_columns(fuzzy: FuzzyResolver) -> None:
    cases = pd.DataFrame({"case_id": ["a"], "text": ["Brgy. Cristo Rey, Capas, Tarlac"]})
    frame = fuzzy.resolve_frame(cases)
    assert frame.columns.tolist() == [
        "case_id",
        "pred_city_code",
        "pred_barangay_code",
        "pred_province",
    ]
    assert frame.loc[0, "pred_barangay_code"] == "0306904025"


def test_the_psgc_package_is_mapped_to_codes() -> None:
    answer = PsgcPackageResolver(load_gazetteer()).resolve("Brgy. Cristo Rey, Capas, Tarlac 2315")
    assert _town(answer) == "Capas"


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("Brgy Poblacion, Quezon, Bukidnon", "Quezon"),  # a town named like a province
        ("Poblacion, Lipa City, Batangs", "City of Lipa"),  # the province misspelled
    ],
)
def test_only_the_part_read_as_the_province_is_skipped(fuzzy: FuzzyResolver, text, town) -> None:
    assert _town(fuzzy.resolve(text)) == town
