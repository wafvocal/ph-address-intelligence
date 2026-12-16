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


def test_stratified_rejects_impossible_counts() -> None:
    with pytest.raises(ValueError, match="successes <= sampled <= population"):
        stratified(successes=[12], sampled=[10], population=[100])
    with pytest.raises(ValueError, match="successes <= sampled <= population"):
        stratified(successes=[5], sampled=[10], population=[5])
    with pytest.raises(ValueError, match="nothing was sampled"):
        stratified(successes=[0, 0], sampled=[0, 0], population=[0, 0])


def test_the_cluster_bootstrap_refuses_too_few_clusters() -> None:
    with pytest.raises(ValueError, match="too few"):
        cluster_bootstrap([True, False] * 10, [str(i % 5) for i in range(20)])


def test_mcnemar_never_exceeds_one() -> None:
    from ph_address.eval.compare import mcnemar

    assert mcnemar(1001, 1001) == 1.0
    assert mcnemar(1050, 1050) == 1.0


def test_the_code_state_on_ci_is_the_commit_being_built(monkeypatch: pytest.MonkeyPatch) -> None:
    from ph_address.synth.generator import _code_state

    monkeypatch.setenv("GITHUB_SHA", "a" * 40)
    assert _code_state() == {"git_commit": "a" * 40, "git_dirty": False}
