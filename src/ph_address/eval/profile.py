"""Measure the features of address text that the generator imitates, so synthetic and real
text can be compared (gate 0). Each detector is a plain pattern applied to the raw text, the
same way to both sets, and gives the share of rows that have the feature."""

from __future__ import annotations

import re
from collections.abc import Iterable

import pandas as pd

from ph_address.eval.intervals import wilson

DETECTORS: dict[str, re.Pattern[str]] = {
    "barangay label (BRGY, BGY, BARANGAY)": re.compile(r"\b(BRGY|BGY|BARANGAY)\b\.?", re.I),
    "Poblacion written as POB.": re.compile(r"\bPOB\b\.?", re.I),
    "purok, sitio or zone": re.compile(r"\b(PUROK|PRK|SITIO|ZONE)\b", re.I),
    "a house or lot number": re.compile(r"\d"),
    "all upper case": re.compile(r"^[^a-z]*[A-Z][^a-z]*$"),
    "ends with a stray comma": re.compile(r",\s*$"),
    "damaged letters (mojibake, ?, replacement char)": re.compile(r"Ã|�|\w\?\w"),
    "block and lot (BLK, LOT)": re.compile(r"\b(BLK|BLOCK|LOT|LT)\b\.?", re.I),
    "street word (ST., AVE., RD., HI-WAY)": re.compile(
        r"\b(ST|STREET|AVE|AVENUE|RD|ROAD|HIGHWAY|HI-WAY|HWY|DRIVE|DR)\b\.?", re.I
    ),
    "subdivision or village": re.compile(
        r"\b(SUBD|SUBDIVISION|VILLAGE|VILL|HOMES|HEIGHTS|HTS)\b", re.I
    ),
}
MIN_RATE = 0.01  # below this in both sets, a feature counts as rare in both
FACTOR = 2.0  # the pre-registered tolerance: within a factor of two


def rates(texts: Iterable[str]) -> dict[str, tuple[float, float, float, int]]:
    """Share of texts with each feature, with a Wilson interval.

    Returns {feature: (rate, low, high, n)}."""
    values = [text for text in texts if isinstance(text, str)]
    out = {}
    for name, pattern in DETECTORS.items():
        hits = sum(bool(pattern.search(text)) for text in values)
        interval = wilson(hits, len(values))
        out[name] = (interval.estimate, interval.low, interval.high, len(values))
    return out


def odds_ratio(real: float, synthetic: float, n_real: int, n_synthetic: int) -> float:
    """Odds ratio of synthetic to real, with half a case added to every cell, so 0% and 100%
    stay finite. Unlike a ratio of rates it treats 99% vs 60% as the big gap it is."""
    a, b = synthetic * n_synthetic + 0.5, (1 - synthetic) * n_synthetic + 0.5
    c, d = real * n_real + 0.5, (1 - real) * n_real + 0.5
    return float((a / b) / (c / d))


def compare(real: Iterable[str], synthetic: Iterable[str]) -> pd.DataFrame:
    """One row per feature: both rates and whether they agree under the pre-registered rule
    (within a factor of two, or both below 1%)."""
    real_rates, synthetic_rates = rates(list(real)), rates(list(synthetic))
    rows = []
    for name in DETECTORS:
        r, s = real_rates[name][0], synthetic_rates[name][0]
        rare = r < MIN_RATE and s < MIN_RATE
        within = r > 0 and s > 0 and max(r, s) / min(r, s) <= FACTOR
        rows.append(
            {
                "feature": name,
                "real": r,
                "synthetic": s,
                "ratio": (s / r) if r else float("inf"),
                "agrees": rare or within,
                # the rule pre-registered for later gates: odds ratio within a factor of two
                "odds_ratio": odds_ratio(r, s, real_rates[name][3], synthetic_rates[name][3]),
            }
        )
    frame = pd.DataFrame(rows)
    frame["agrees_by_odds"] = frame["odds_ratio"].between(1 / FACTOR, FACTOR)
    return frame


STYLE = (
    "all upper case",
    "ends with a stray comma",
    "damaged letters (mojibake, ?, replacement char)",
)
_AFTER_STREET = {"town", "zip", "province", "region", "country"}


def street_part(clean_text: str, spans: list[list[object]]) -> str:
    """The part of a synthetic address before its town, ZIP or province: what a real form's
    separate street column holds."""
    starts = [int(start) for start, _end, slot in spans if slot in _AFTER_STREET]  # type: ignore[call-overload]
    return clean_text[: min(starts)].rstrip(", ") if starts else clean_text


def compare_with_generator(real_street: list[str], cases: pd.DataFrame) -> pd.DataFrame:
    """Structural features against the synthetic text before the town; style features (case,
    stray commas, damage) against the whole noisy synthetic entry, since surface noise is
    applied to the whole entry."""
    import json

    street = [
        street_part(t, json.loads(s))
        for t, s in zip(cases["clean_text"], cases["spans"], strict=True)
    ]
    structural = compare(real_street, street)
    style = compare(real_street, cases["text"].tolist())
    return pd.concat(
        [structural[~structural["feature"].isin(STYLE)], style[style["feature"].isin(STYLE)]],
        ignore_index=True,
    )
