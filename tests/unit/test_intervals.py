import math

import pytest

from ph_address.eval.intervals import stratified, wilson


def test_wilson_all_right_small_sample_is_not_100_percent() -> None:
    # 43/43 looks perfect, but its lower bound is 91.8%: below a 94% adoption bar.
    interval = wilson(43, 43)
    assert interval.estimate == 1.0
    assert interval.low == pytest.approx(43 / (43 + 1.959963984540054**2), abs=1e-9)
    assert interval.low < 0.94


def test_wilson_known_value() -> None:
    interval = wilson(81, 100)
    assert interval.low == pytest.approx(0.7222, abs=1e-3)
    assert interval.high == pytest.approx(0.8749, abs=1e-3)


def test_wilson_empty_is_nan() -> None:
    assert math.isnan(wilson(0, 0).estimate)


def test_stratified_weights_by_population_not_by_sample() -> None:
    # equal samples per stratum; the big stratum must dominate the estimate
    result = stratified(successes=[99, 50], sampled=[100, 100], population=[9900, 100])
    assert result.estimate == pytest.approx(0.99 * 0.99 + 0.01 * 0.5)
    assert result.low < result.estimate < result.high


def test_stratified_census_has_no_variance() -> None:
    result = stratified(successes=[90], sampled=[100], population=[100])
    assert result.low == result.high == pytest.approx(0.9)
