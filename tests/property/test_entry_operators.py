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
