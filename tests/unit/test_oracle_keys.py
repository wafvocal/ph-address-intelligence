"""The oracle's normalizer and the resolver's (`ph_address.text`) are separate code. They must
agree on every PSGC name; a disagreement means one of them folds names it shouldn't."""

import re

import pytest

from ph_address.reference.gazetteer import Gazetteer
from ph_address.synth import oracle_keys
from ph_address.text import key, town_key

pytestmark = pytest.mark.slow


def _compact(text: str) -> str:
    return text.replace(" ", "")


def test_town_keys_agree_on_every_psgc_town(gaz: Gazetteer) -> None:
    disagree = {
        town.name: (oracle_keys.town(town.name), _compact(town_key(town.name)))
        for town in gaz.towns.values()
        if oracle_keys.town(town.name) != _compact(town_key(town.name))
    }
    assert not disagree, f"{len(disagree)} towns differ, e.g. {list(disagree.items())[:5]}"


def test_barangay_keys_agree_on_every_psgc_barangay(gaz: Gazetteer) -> None:
    # The oracle also treats Roman numerals and digits as the same ("III" = "3"); the resolver
    # must learn that too, so the comparison folds numerals on its side the same way.
    roman = {
        "I": "1",
        "II": "2",
        "III": "3",
        "IV": "4",
        "V": "5",
        "VI": "6",
        "VII": "7",
        "VIII": "8",
        "IX": "9",
        "X": "10",
    }

    def resolver_key(name: str) -> str:  # the resolver's key, brackets removed
        words = key(re.sub(r"\([^)]*\)", " ", name)).split()
        return "".join(roman.get(word, word) for word in words)

    disagree = {
        bgy.name: (oracle_keys.barangay(bgy.name), resolver_key(bgy.name))
        for bgy in gaz.barangays.values()
        if oracle_keys.barangay(bgy.name) != resolver_key(bgy.name)
    }
    assert not disagree, f"{len(disagree)} barangays differ, e.g. {list(disagree.items())[:5]}"


def test_province_keys_agree(gaz: Gazetteer) -> None:
    for name in gaz.towns_by_province:
        assert oracle_keys.province(name) == _compact(key(name))
        assert oracle_keys.province(f"Province of {name}") == oracle_keys.province(name)


@pytest.mark.parametrize(
    ("written", "official"),
    [
        ("CITY OF STA. ROSA", "City of Santa Rosa"),
        ("Lapu Lapu City", "City of Lapu-Lapu"),
        ("PARANAQUE", "City of Parañaque"),
        ("MUNICIPALITY OF BALAGTAS", "Balagtas"),
    ],
)
def test_written_forms_match_official_names(written: str, official: str) -> None:
    assert oracle_keys.town(written) == oracle_keys.town(official)
