from pathlib import Path

import pytest
from pydantic import ValidationError

from ph_address.synth.config import SynthConfig

ROOT = Path(__file__).resolve().parents[2]


def test_shipped_yaml_equals_code_defaults() -> None:
    assert SynthConfig.from_yaml(ROOT / "config" / "synth.yaml") == SynthConfig()


def test_unknown_keys_are_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.yaml"
    path.write_text("surface:\n  uppr: 0.5\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        SynthConfig.from_yaml(path)


def test_fingerprint_changes_with_settings() -> None:
    changed = SynthConfig.model_validate({"content": {"typo_town": 0.2}})
    assert changed.fingerprint() != SynthConfig().fingerprint()


def test_shifted_config_doubles_noise_and_adds_reversed_layout() -> None:
    base, shifted = SynthConfig(), SynthConfig().shifted()
    assert shifted.content.typo_town == pytest.approx(2 * base.content.typo_town)
    assert shifted.surface.drop_comma == pytest.approx(2 * base.surface.drop_comma)
    assert shifted.style.weights["reversed"] > 0
    assert shifted.fingerprint() != base.fingerprint()
