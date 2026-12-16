"""Scaling the noise rates, which the shifted suite and the sweeps both rely on."""

import pytest

from ph_address.synth.config import SynthConfig


def test_scale_one_changes_nothing() -> None:
    assert SynthConfig().scaled(1) == SynthConfig()


def test_scaling_multiplies_rates_caps_them_and_keeps_the_case_mix() -> None:
    base, doubled = SynthConfig(), SynthConfig().scaled(2)
    assert doubled.content.drop_town == pytest.approx(2 * base.content.drop_town)
    assert doubled.surface.landmark == pytest.approx(2 * base.surface.landmark)
    assert doubled.content.numeral_style == base.content.numeral_style  # a style choice
    assert (doubled.surface.upper, doubled.surface.lower) == (
        base.surface.upper,
        base.surface.lower,
    )
    assert SynthConfig().scaled(0).surface.landmark == 0


@pytest.mark.parametrize("factor", [-1.0, float("inf"), float("nan")])
def test_impossible_scales_are_refused(factor: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        SynthConfig().scaled(factor)


def test_a_rate_outside_zero_to_one_is_refused() -> None:
    data = SynthConfig().model_dump()
    data["content"]["drop_town"] = 1.7
    with pytest.raises(ValueError, match="less than or equal to 1"):
        SynthConfig.model_validate(data)


def test_the_case_mix_must_leave_room_for_title_case() -> None:
    data = SynthConfig().model_dump()
    data["surface"].update(upper=0.9, lower=0.5)
    with pytest.raises(ValueError, match="title case"):
        SynthConfig.model_validate(data)
