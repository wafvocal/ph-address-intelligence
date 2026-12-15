import pandas as pd
import pytest
from hypothesis import given
from hypothesis import strategies as st
from scipy.stats import binomtest

from ph_address.eval.compare import holm, mcnemar, paired_comparison


@given(b=st.integers(0, 300), c=st.integers(0, 300))
def test_exact_mcnemar_matches_scipy_binomial(b: int, c: int) -> None:
    if b + c == 0:
        assert mcnemar(b, c) == 1.0
        return
    expected = binomtest(min(b, c), b + c, 0.5).pvalue
    assert mcnemar(b, c) == pytest.approx(expected, rel=1e-9, abs=1e-12)


@pytest.mark.parametrize(("b", "c"), [(600, 450), (1_000, 999), (1_200, 800)])
def test_exact_test_handles_counts_beyond_float_range(b: int, c: int) -> None:
    # 2**n overflows a float once n reaches 1,024 discordant pairs
    expected = binomtest(min(b, c), b + c, 0.5).pvalue
    assert mcnemar(b, c) == pytest.approx(expected, rel=1e-9, abs=1e-300)


def test_large_counts_use_the_normal_approximation() -> None:
    assert mcnemar(1_500, 1_500) == pytest.approx(1.0, abs=0.02)
    assert mcnemar(1_700, 1_300) < 1e-10


def test_holm_known_values() -> None:
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.5, 0.5]) == pytest.approx([1.0, 1.0])


def test_paired_comparison_counts_discordant_cases() -> None:
    base = {"field": "town", "expectation": "fill"}
    a = pd.DataFrame(
        [
            {**base, "case_id": i, "outcome": o}
            for i, o in enumerate(["wrong", "wrong", "right", "right"])
        ]
    )
    b = pd.DataFrame(
        [
            {**base, "case_id": i, "outcome": o}
            for i, o in enumerate(["right", "wrong", "right", "missed"])
        ]
    )
    result = paired_comparison(a, b).set_index("event")
    bad = result.loc["bad fill (wrong or guessed)"]
    assert (bad["a_only"], bad["b_only"]) == (1, 0)
    miss = result.loc["miss on a settled case"]
    assert (miss["a_only"], miss["b_only"]) == (1, 1)
    assert (result["p_holm"] >= result["p_value"]).all()
