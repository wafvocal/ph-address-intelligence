"""M1's candidates and decision rule, with a stand-in model (scikit-learn isn't needed here)."""

from __future__ import annotations

import numpy as np
import pytest

from ph_address.baselines.learned import FEATURES, LearnedResolver
from ph_address.reference.gazetteer import load_gazetteer


class ByScore:
    """Stands in for the classifier: a candidate's chance is its match score over 100, plus a
    bonus when the written province agrees."""

    def predict_proba(self, rows: np.ndarray) -> np.ndarray:
        score = rows[:, FEATURES.index("score")] / 100 * 0.8
        chance = np.clip(score + 0.2 * (rows[:, FEATURES.index("province")] > 0), 0, 1)
        return np.column_stack([1 - chance, chance])


@pytest.fixture(scope="module")
def m1() -> LearnedResolver:
    return LearnedResolver(load_gazetteer(), model=ByScore(), threshold=0.95)


def test_candidates_carry_every_feature(m1: LearnedResolver) -> None:
    towns, features = m1.candidates("Brgy. Cristo Rey, Capas, Tarlac 2315")
    assert "Capas" in [t.name for t in towns]
    assert features.columns.tolist() == FEATURES
    capas = features.iloc[[t.name for t in towns].index("Capas")]
    assert capas["province"] == 1.0
    assert capas["zip"] == 1.0
    assert capas["barangay"] == 1.0


def test_it_fills_only_above_the_threshold(m1: LearnedResolver) -> None:
    town = m1.resolve("Brgy. Cristo Rey, Capas, Tarlac")["pred_city_code"]
    assert load_gazetteer().towns[town].name == "Capas"
    assert m1.resolve("Purok 2, San Isidro")["pred_city_code"] is None  # no province: 0.8


def test_without_a_model_it_fills_nothing() -> None:
    assert LearnedResolver(load_gazetteer()).resolve("Capas, Tarlac")["pred_city_code"] is None
