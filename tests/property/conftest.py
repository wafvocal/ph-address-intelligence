from __future__ import annotations

import pytest

from ph_address.synth.generator import Generator


@pytest.fixture(scope="session")
def realistic() -> Generator:
    return Generator(seed=3, suite="realistic")


@pytest.fixture(scope="session")
def adversarial() -> Generator:
    return Generator(seed=3, suite="adversarial")
