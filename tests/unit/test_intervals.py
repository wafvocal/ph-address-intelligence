import math

import pytest

from ph_address.eval.intervals import cluster_bootstrap, stratified, wilson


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


def test_stratified_refuses_an_unsampled_stratum() -> None:
    with pytest.raises(ValueError, match="no sample"):
        stratified(successes=[9, 0], sampled=[10, 0], population=[100, 900])


def test_cluster_bootstrap_is_wider_when_cases_cluster() -> None:
    import random

    rng = random.Random(0)
    clusters, events = [], []
    for town in range(60):  # every case in a town shares the town's outcome
        outcome = rng.random() < 0.2
        clusters += [f"t{town}"] * 50
        events += [outcome] * 50
    clustered = cluster_bootstrap(events, clusters, draws=500)
    independent = wilson(sum(events), len(events))
    assert clustered.high - clustered.low > 2 * (independent.high - independent.low)
    assert clustered.low <= clustered.estimate <= clustered.high
