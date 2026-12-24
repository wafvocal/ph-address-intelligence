"""The Plotly house style refuses text that would overflow a figure."""

import pytest

from ph_address.viz import plotly_theme as theme


def test_long_title_is_refused() -> None:
    with pytest.raises(ValueError, match="title"):
        theme.check_text("x" * 80, "subtitle", "source")


def test_lowercase_title_is_refused() -> None:
    with pytest.raises(ValueError, match="capital"):
        theme.check_text("rural towns", "subtitle", "source")


def test_short_text_passes() -> None:
    theme.check_text("Resolver R1 fills about 1 wrong town per 1,000", "What was measured", "Data")
