from pathlib import Path

import pytest
from pydantic import ValidationError

from ph_address.synth.config import SynthConfig

ROOT = Path(__file__).resolve().parents[2]


def test_shipped_yaml_equals_code_defaults() -> None:
    assert SynthConfig.from_yaml(ROOT / "config" / "synth.yaml") == SynthConfig()


def test_unknown_keys_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("surface:\n  uppr: 0.5\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        SynthConfig.from_yaml(path)


def test_fingerprint_changes_with_settings() -> None:
    changed = SynthConfig.model_validate({"content": {"typo_town": 0.2}})
    assert changed.fingerprint() != SynthConfig().fingerprint()


def test_shifted_config_doubles_noise_and_adds_reversed_layout() -> None:
    base, shifted = SynthConfig(), SynthConfig().shifted()
    assert shifted.content.typo_town == pytest.approx(2 * base.content.typo_town)
    assert shifted.surface.drop_comma == pytest.approx(2 * base.surface.drop_comma)
    assert shifted.style.weights["reversed"] > 0
    assert shifted.fingerprint() != base.fingerprint()


def test_a_zip_shared_by_several_towns_names_none() -> None:
    """PHLPost lists 4606 as "Capalonga / Jose Panganiban"; the index took the first name."""
    from ph_address.reference.zips import load_zip_index

    assert "4606" not in load_zip_index().towns_by_zip


def test_the_shifted_suite_keeps_the_detailed_site_rates() -> None:
    from ph_address.synth.config import DETAILED_SITE

    assert SynthConfig().shifted().site.model_dump() == DETAILED_SITE
    assert SynthConfig().site.model_dump() != DETAILED_SITE


@pytest.mark.parametrize(
    ("zip_code", "town"),
    [
        ("1012", "City of Manila"),  # an area of Manila ("Tondo"): the city is used
        ("1101", "Quezon City"),  # "Diliman, Quezon City"
        ("4114", "City of Dasmariñas"),  # misspelled "Dasmarinias" in the PHLPost list
        ("5802", "Pontevedra"),  # misspelled "Puntevedra"
    ],
)
def test_zip_entries_fall_back_to_their_city_and_close_spellings(zip_code: str, town: str) -> None:
    from ph_address.reference.gazetteer import load_gazetteer
    from ph_address.reference.zips import load_zip_index

    code = load_zip_index().towns_by_zip[zip_code]
    assert load_gazetteer().towns[code].name == town


def test_only_entries_matched_by_their_own_area_name_fill_a_town_alone() -> None:
    from ph_address.reference.zips import load_zip_index

    index = load_zip_index()
    assert "1101" not in index.exact_zips  # "Diliman": matched through its city
    assert "4114" not in index.exact_zips  # "Dasmarinias": a close spelling
    assert "1850" in index.exact_zips  # "San Mateo"
