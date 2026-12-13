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


def wilson(successes: int, total: int, z: float = Z95) -> Interval:
    """Wilson score interval: well behaved near 0% and 100% and for small n."""
    if total <= 0:
        return Interval(math.nan, math.nan, math.nan)
    share = successes / total
    denom = 1 + z * z / total
    centre = (share + z * z / (2 * total)) / denom
    half = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / denom
    return Interval(share, max(0.0, centre - half), min(1.0, centre + half))


def stratified(
    successes: Sequence[int], sampled: Sequence[int], population: Sequence[int], z: float = Z95
) -> Interval:
    """Population-weighted accuracy from a stratified sample (e.g. equal rows per verdict).

    Var = sum W_h^2 * p_h (1 - p_h) / n_h * (1 - n_h / N_h)   (finite-population corrected).
    An unweighted mean of a stratified sample is biased toward the small strata.
    """
    total = sum(population)
    if total <= 0 or not any(sampled):
        return Interval(math.nan, math.nan, math.nan)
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
