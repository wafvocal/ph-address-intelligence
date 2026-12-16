"""The real-world entry errors: each operator does what it says and labels follow the text."""

from __future__ import annotations

import json
from typing import Any

import pytest

from ph_address.synth import vocab
from ph_address.synth.config import SynthConfig
from ph_address.synth.generator import Generator

pytestmark = pytest.mark.slow


def forced(**groups: dict[str, Any]) -> SynthConfig:
    """The default configuration with some rates overridden, e.g. content={"placeholder": 1}."""
    base = SynthConfig().model_dump()
    for group, values in groups.items():
        base[group].update(values)
    return SynthConfig.model_validate(base)


def cases(config: SynthConfig, n: int = 60) -> list[dict[str, Any]]:
    generator = Generator(seed=3, config=config)
    return [generator.case(index) for index in range(n)]


def test_a_placeholder_entry_says_nothing_so_every_field_abstains() -> None:
    for case in cases(forced(content={"placeholder": 1.0})):
        assert case["clean_text"] in vocab.PLACEHOLDERS
        assert json.loads(case["spans"]) == []
        assert (case["expect_town"], case["expect_barangay"], case["expect_province"]) == (
            "abstain",
            "abstain",
            "abstain",
        )


def test_form_labels_come_before_the_parts_and_stay_out_of_the_spans() -> None:
    labels = {label for options in vocab.FORM_LABELS.values() for label in options}
    labeled = 0
    for case in cases(forced(surface={"form_labels": 1.0})):
        assert "form_labels" in case["surface_noise"]
        clean = case["clean_text"]
        labeled += any(label in clean for label in labels)
        for start, end, _slot in json.loads(case["spans"]):
            assert ":" not in clean[start:end]
    assert labeled > 40


def test_form_labels_never_change_the_labels() -> None:
    plain = cases(forced(surface={"form_labels": 0.0}))
    labeled = cases(forced(surface={"form_labels": 1.0}))
    fields = ("expect_town", "expect_barangay", "expect_province")
    assert [[c[f] for f in fields] for c in plain] == [[c[f] for f in fields] for c in labeled]


def test_glued_words_and_a_repeated_town_never_change_the_labels() -> None:
    fields = ("expect_town", "expect_barangay", "expect_province")
    plain = cases(forced(content={"repeated_part": 0.0}, surface={"glued_words": 0.0}))
    noisy = cases(forced(content={"repeated_part": 1.0}, surface={"glued_words": 1.0}))
    assert [[c[f] for f in fields] for c in plain] == [[c[f] for f in fields] for c in noisy]
    assert all("glued_words" in case["surface_noise"] for case in noisy)


def test_a_short_form_is_read_as_its_city() -> None:
    config = forced(content={"town_short_form": 1.0, "typo_town": 0.0, "drop_town": 0.0})
    generator = Generator(seed=5, config=config)
    found = [generator.case(index) for index in range(4000)]
    short = [case for case in found if "town_short_form" in case["content_noise"]]
    assert short, "Quezon City is common enough to appear"
    # nothing else about the place is lost, so the town is settled
    plain = [c for c in short if c["content_noise"] == "town_short_form"]
    assert plain
    assert all(case["expect_town"] == "fill" for case in plain)


def test_measured_rates_match_the_configured_ones() -> None:
    """For operators that apply to every case, the share of cases that got the operator must
    match its configured rate within four standard errors."""
    config = SynthConfig()
    generator = Generator(seed=4, config=config)
    found = [generator.case(index) for index in range(4000)]
    checked = {
        "content_noise": ["placeholder", "drop_town"],
        "surface_noise": ["landmark", "leading_null", "form_labels", "glued_words", "drop_comma"],
    }
    group = {"content_noise": config.content, "surface_noise": config.surface}
    for column, operators in checked.items():
        for operator in operators:
            rate = float(getattr(group[column], operator))
            share = sum(operator in case[column].split("|") for case in found) / len(found)
            bound = 4 * (rate * (1 - rate) / len(found)) ** 0.5 + 0.002
            assert abs(share - rate) <= bound, (operator, share, rate)
