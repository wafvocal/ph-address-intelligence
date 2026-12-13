"""Synthetic Philippine addresses with known answers.

Pipeline per case: sample a true place (GoldSampler) -> decide what gets written and how
(content noise, at component level) -> render text with spans -> apply surface noise (format
only, information-preserving) -> compute what an ideal no-guess resolver *can* know from the
written text (expectations) -> simulate a staff-filled value with a known error type.
See docs/SYNTHETIC_DATA.md.
"""

from ph_address.synth.config import SynthConfig
from ph_address.synth.generator import generate

__all__ = ["SynthConfig", "generate"]
