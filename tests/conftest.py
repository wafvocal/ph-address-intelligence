from __future__ import annotations

import pytest

from ph_address.reference.gazetteer import Gazetteer, load_gazetteer


@pytest.fixture(scope="session")
def gaz() -> Gazetteer:
    return load_gazetteer()


def town_code(gaz: Gazetteer, name: str, province: str | None) -> str:
    """PSGC code of the town with this PSGC name in this province."""
    return next(t.code for t in gaz.towns.values() if t.name == name and t.province == province)
