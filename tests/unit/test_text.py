import pytest

from ph_address.text import fold, key, town_base, town_key


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Las Piñas", "LAS PINAS"),
        ("  Brgy.  Sta. Cruz ", "BRGY STA CRUZ"),
        ("LAPU-LAPU", "LAPU LAPU"),
    ],
)
def test_fold(raw: str, expected: str) -> None:
    assert fold(raw) == expected


def test_key_expands_saint_abbreviations() -> None:
    assert key("Sta. Rosa") == key("Santa Rosa") == "SANTA ROSA"
    assert key("Sto. Tomas") == "SANTO TOMAS"


@pytest.mark.parametrize(
    ("name", "base"),
    [("City of Makati", "Makati"), ("Tarlac City", "Tarlac"), ("Adams", "Adams")],
)
def test_town_base(name: str, base: str) -> None:
    assert town_base(name) == base


def test_town_key_ignores_city_wording() -> None:
    assert town_key("CITY OF MAKATI") == town_key("Makati City") == town_key("makati") == "MAKATI"
