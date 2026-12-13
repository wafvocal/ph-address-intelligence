"""Check our Wilson interval against SciPy's independent implementation."""

import pytest
from hypothesis import given
from hypothesis import strategies as st
from scipy.stats import binomtest

from ph_address.eval.intervals import wilson


@given(total=st.integers(min_value=1, max_value=20_000), share=st.floats(0, 1))
def test_wilson_matches_scipy(total: int, share: float) -> None:
    successes = round(share * total)
    expected = binomtest(successes, total).proportion_ci(confidence_level=0.95, method="wilson")
    got = wilson(successes, total)
    assert got.low == pytest.approx(expected.low, abs=1e-9)
    assert got.high == pytest.approx(expected.high, abs=1e-9)
