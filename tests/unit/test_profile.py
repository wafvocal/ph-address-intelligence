"""The gate 0 instrument: its detectors, both agreement rules and the street part."""

import pytest

from ph_address.eval.profile import DETECTORS, compare, odds_ratio, rates, street_part


@pytest.mark.parametrize(
    ("feature", "text", "expected"),
    [
        ("barangay label (BRGY, BGY, BARANGAY)", "BRGY. SAN ROQUE", True),
        ("barangay label (BRGY, BGY, BARANGAY)", "SAN ROQUE", False),
        ("Poblacion written as POB.", "POB., LIPA", True),
        ("Poblacion written as POB.", "POBLACION, LIPA", False),
        ("ends with a stray comma", "RIZAL ST.,", True),
        ("damaged letters (mojibake, ?, replacement char)", "DO\u00c3\u2018A", True),
        ("damaged letters (mojibake, ?, replacement char)", "DO\ufffdA", True),
        ("damaged letters (mojibake, ?, replacement char)", "DOÑA", False),
        ("all upper case", "RIZAL ST.", True),
        ("all upper case", "Rizal St.", False),
    ],
)
def test_detectors(feature: str, text: str, expected: bool) -> None:
    assert bool(DETECTORS[feature].search(text)) is expected


def test_rates_count_shares_with_intervals() -> None:
    rate, low, high, n = rates(["BRGY 1", "ZONE 2", "BRGY 3", "X"])[
        "barangay label (BRGY, BGY, BARANGAY)"
    ]
    assert (rate, n) == (0.5, 4)
    assert low < rate < high


def test_the_odds_rule_catches_a_gap_near_one_that_the_rate_rule_misses() -> None:
    real, synthetic = ["ABC"] * 999 + ["abc"], ["ABC"] * 600 + ["abc"] * 400
    row = compare(real, synthetic).set_index("feature").loc["all upper case"]
    assert bool(row["agrees"])  # 99.9% vs 60%: within a factor of two as rates
    assert not bool(row["agrees_by_odds"])
    assert odds_ratio(0.5, 0.5, 100, 100) == pytest.approx(1.0)


def test_the_street_part_stops_before_the_town() -> None:
    text = "PUROK 2, BRGY SAN ROQUE, LIPA CITY, BATANGAS"
    start = text.index("LIPA")
    spans = [[9, 23, "barangay"], [start, start + 9, "town"], [start + 11, len(text), "province"]]
    assert street_part(text, spans) == "PUROK 2, BRGY SAN ROQUE"
