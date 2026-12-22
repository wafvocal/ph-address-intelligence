"""Properties every generated case must satisfy, for any seed and index (Hypothesis)."""

import json

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ph_address.reference.gazetteer import Gazetteer
from ph_address.synth.generator import Generator, generate

pytestmark = pytest.mark.slow
EXPECTATIONS = {"fill", "either", "abstain"}
ACTIONS = {"keep", "respell", "fill", "correct", "flag", "keep_valid_psgc"}
SETTINGS = settings(
    max_examples=150, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)


@SETTINGS
@given(index=st.integers(min_value=0, max_value=10**6))
def test_case_is_internally_consistent(realistic: Generator, gaz: Gazetteer, index: int) -> None:
    case = realistic.case(index)
    town = gaz.towns[case["truth_town_code"]]
    assert gaz.barangays[case["truth_barangay_code"]].town_code == town.code
    assert case["truth_province"] == town.province
    assert {case["expect_town"], case["expect_barangay"], case["expect_province"]} <= EXPECTATIONS
    assert case["expected_action"] in ACTIONS
    if case["expect_town"] == "fill":
        assert case["town_candidates"] == 1


@SETTINGS
@given(index=st.integers(min_value=0, max_value=10**6))
def test_spans_point_at_their_components(realistic: Generator, index: int) -> None:
    case = realistic.case(index)
    clean = case["clean_text"]
    for start, end, slot in json.loads(case["spans"]):
        assert 0 <= start < end <= len(clean)
        assert clean[start:end].strip() == clean[start:end], slot


@SETTINGS
@given(index=st.integers(min_value=0, max_value=10**6))
def test_cases_are_deterministic(realistic: Generator, index: int) -> None:
    assert realistic.case(index) == realistic.case(index)


def test_prefix_stability() -> None:
    small, _ = generate(5, seed=11)
    large, _ = generate(20, seed=11)
    assert small.equals(large.head(5))


def test_seeds_differ() -> None:
    first, _ = generate(20, seed=1)
    second, _ = generate(20, seed=2)
    assert not first["text"].equals(second["text"])


@SETTINGS
@given(index=st.integers(min_value=0, max_value=10**6))
def test_adversarial_cases_are_homonym_risky(adversarial: Generator, index: int) -> None:
    case = adversarial.case(index)
    assert case["risky_town"] or case["risky_barangay"]


def test_metro_manila_truth_has_no_province(realistic: Generator, gaz: Gazetteer) -> None:
    ncr = [
        c
        for c in (realistic.case(i) for i in range(400))
        if gaz.towns[c["truth_town_code"]].is_ncr
    ]
    assert ncr, "population weighting should produce Metro Manila cases"
    assert all(c["truth_province"] is None for c in ncr)


def test_shifted_cases_are_internally_consistent(gaz: Gazetteer) -> None:
    shifted = Generator(seed=3, suite="shifted")
    for index in range(200):
        case = shifted.case(index)
        town = gaz.towns[case["truth_town_code"]]
        assert gaz.barangays[case["truth_barangay_code"]].town_code == town.code
        if case["expect_town"] == "fill":
            assert case["town_candidates"] == 1


def test_fake_phone_numbers_never_look_like_real_mobile_numbers() -> None:
    import random
    import re

    from ph_address.synth.render import _fake_phone

    rng = random.Random(0)
    real_mobile = re.compile(r"^(?:\+?63|0)9(?!00)\d{2}[- ]?\d{3}[- ]?\d{4}$")
    assert not any(real_mobile.match(_fake_phone(rng)) for _ in range(2000))


def test_manifest_records_the_code_state() -> None:
    _, manifest = generate(5, seed=3)
    assert set(manifest) >= {"git_commit", "git_dirty", "package_version"}


def test_a_wrong_zip_is_a_real_zip_of_another_town(realistic: Generator) -> None:
    checked = 0
    for index in range(6000):
        truth, written, rendered, _expect, _staff = realistic.build(index)
        if "wrong_zip" not in written.ops:
            continue
        zips = realistic.zips
        assert written.zip_code in zips.towns_by_zip
        assert written.zip_code != truth.zip_code
        town = realistic.gaz.towns[zips.towns_by_zip[written.zip_code]]
        assert realistic.oracle.city(town) != truth.city_code
        assert written.zip_code in rendered.text
        checked += 1
    assert checked > 10  # about 1.3% of written ZIPs


def test_some_written_zips_are_wrong(realistic: Generator) -> None:
    built = [realistic.build(index)[1] for index in range(6000)]
    written = [w for w in built if w.zip_code]
    wrong = sum("wrong_zip" in w.ops for w in written)
    assert 0.004 < wrong / len(written) < 0.03  # the configured rate is 1.3%
