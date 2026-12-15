import pytest

from ph_address.eval.metrics import outcomes
from ph_address.eval.slices import SLICES, slice_table
from ph_address.synth.generator import generate

pytestmark = pytest.mark.slow


def test_slice_table_covers_every_dimension() -> None:
    cases, _ = generate(300, seed=3)
    predictions = cases[["case_id"]].assign(
        pred_city_code=cases["truth_city_code"], pred_barangay_code=None, pred_province=None
    )
    table = slice_table(cases, outcomes(cases, predictions))
    assert set(table["dimension"]) == set(SLICES)
    # predictions equal the truth: never wrong (ambiguous cases still count as guesses)
    false_fill = table[table["metric"] == "False-fill rate"]
    assert false_fill["rate"].dropna().eq(0.0).all()
