"""Scaling the noise rates, which the shifted suite and the sweeps both rely on."""

import pytest

from ph_address.synth.config import SynthConfig


def test_scale_one_changes_nothing() -> None:
    assert SynthConfig().scaled(1) == SynthConfig()


def test_scaling_multiplies_rates_caps_them_and_keeps_the_case_mix() -> None:
    base, doubled = SynthConfig(), SynthConfig().scaled(2)
    assert doubled.content.drop_town == pytest.approx(2 * base.content.drop_town)
    assert doubled.content.numeral_style == 1.0  # 0.5 doubled, capped at 1
    assert (doubled.surface.upper, doubled.surface.lower) == (
        base.surface.upper,
        base.surface.lower,
    )
    assert SynthConfig().scaled(0).surface.landmark == 0


def test_a_negative_scale_is_refused() -> None:
    with pytest.raises(ValueError, match="negative"):
        SynthConfig().scaled(-1)
