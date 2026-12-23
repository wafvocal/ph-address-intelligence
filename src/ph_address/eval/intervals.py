"""Confidence intervals for proportions, including stratified (verdict-weighted) samples."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Z95 = 1.959963984540054


@dataclass(frozen=True, slots=True)
class Interval:
    estimate: float
    low: float
    high: float

    def __str__(self) -> str:
        return f"{self.estimate:.1%} [{self.low:.1%}, {self.high:.1%}]"


def clustered_high(
    counts: Sequence[int], totals: Sequence[int], resamples: int = 400, seed: int = 0
) -> float:
    """Upper 95% bound of a rate whose cases come in clusters (here, towns), by resampling whole
    clusters (percentile bootstrap). Cases of one town share its name and spelling, so they
    aren't independent and the Wilson bound, which assumes they are, can be too narrow."""
    import numpy as np

    k, n = np.asarray(counts, dtype=float), np.asarray(totals, dtype=float)
    if n.sum() <= 0:
        return math.nan
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(n), size=(resamples, len(n)))
    rates = k[draws].sum(axis=1) / np.maximum(n[draws].sum(axis=1), 1)
    return float(np.quantile(rates, 0.975))


def wilson(successes: int, total: int, z: float = Z95) -> Interval:
    """Wilson score interval: well behaved near 0% and 100% and for small n."""
    if total <= 0:
        return Interval(math.nan, math.nan, math.nan)
    share = successes / total
    denom = 1 + z * z / total
    center = (share + z * z / (2 * total)) / denom
    half = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / denom
    return Interval(share, max(0.0, center - half), min(1.0, center + half))


def stratified(
    successes: Sequence[int], sampled: Sequence[int], population: Sequence[int], z: float = Z95
) -> Interval:
    """Population-weighted accuracy from a stratified sample (e.g. equal rows per verdict).

    Var = sum W_h^2 * p_h (1 - p_h) / n_h * (1 - n_h / N_h)   (finite-population corrected).
    An unweighted mean of a stratified sample is biased toward the small strata. A stratum
    reviewed without a single error has zero estimated variance, so with small samples prefer
    reviewing more rows to reading a narrow interval as precise.
    """
    for index, (right, n_h, big_n) in enumerate(zip(successes, sampled, population, strict=True)):
        if not 0 <= right <= n_h <= big_n:
            raise ValueError(
                f"stratum {index} needs 0 <= successes <= sampled <= population, got "
                f"{right}, {n_h}, {big_n}"
            )
    total = sum(population)
    if total <= 0 or not any(sampled):
        raise ValueError("nothing was sampled, so there is no estimate")
    unsampled = [
        index
        for index, (n_h, big_n) in enumerate(zip(sampled, population, strict=True))
        if n_h == 0 and big_n > 0
    ]
    if unsampled:
        raise ValueError(
            f"strata {unsampled} have rows but no sample, so their accuracy is "
            "unknown and the estimate would leave them out"
        )
    estimate, variance = 0.0, 0.0
    for right, n_h, big_n in zip(successes, sampled, population, strict=True):
        if n_h == 0:
            continue
        weight, share = big_n / total, right / n_h
        estimate += weight * share
        fpc = 1 - n_h / big_n if big_n else 0.0
        variance += weight * weight * share * (1 - share) / n_h * fpc
    half = z * math.sqrt(variance)
    return Interval(estimate, max(0.0, estimate - half), min(1.0, estimate + half))


MIN_CLUSTERS = 20  # below this a percentile bootstrap undercovers (83% at 5, 86% at 10)


def cluster_bootstrap(
    events: Sequence[bool],
    clusters: Sequence[str],
    draws: int = 2000,
    seed: int = 0,
    level: float = 0.95,
) -> Interval:
    """Percentile bootstrap of a rate, resampling whole clusters (e.g. towns) with replacement.

    Cases from the same town share their name and their neighbors, so they aren't independent:
    a Wilson interval treats them as if they were and comes out too narrow for claims about
    towns in general. Resampling towns keeps that dependence.
    """
    import numpy as np

    frame = np.asarray(events, dtype=float)
    if not len(frame):
        return Interval(math.nan, math.nan, math.nan)
    labels, index = np.unique(np.asarray(clusters, dtype=str), return_inverse=True)
    if len(labels) < MIN_CLUSTERS:
        # with few clusters the percentile interval covers far less than its stated level
        raise ValueError(
            f"{len(labels)} clusters is too few for a cluster bootstrap (need {MIN_CLUSTERS}); "
            "report the per-cluster rates instead"
        )
    hits = np.bincount(index, weights=frame, minlength=len(labels))
    sizes = np.bincount(index, minlength=len(labels)).astype(float)
    rng = np.random.default_rng(seed)
    picks = rng.integers(0, len(labels), size=(draws, len(labels)))
    rates = hits[picks].sum(axis=1) / sizes[picks].sum(axis=1)
    tail = (1 - level) / 2
    low, high = np.quantile(rates, [tail, 1 - tail])
    return Interval(float(frame.mean()), float(low), float(high))
