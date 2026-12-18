import pandas as pd
import pytest

from ph_address.baselines.exact import ExactResolver
from ph_address.reference.gazetteer import Gazetteer

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def resolver(gaz: Gazetteer) -> ExactResolver:
    return ExactResolver(gaz)


def _name(gaz: Gazetteer, code: str | None) -> str | None:
    return gaz.towns[code].name if code else None


def test_town_and_province(resolver: ExactResolver, gaz: Gazetteer) -> None:
    got = resolver.resolve("12 NARRA ST., LITTLE BAGUIO, MALITA, DAVAO OCCIDENTAL")
    assert _name(gaz, got["pred_city_code"]) == "Malita"
    assert got["pred_province"] == "Davao Occidental"
    assert got["pred_barangay_code"] is not None


def test_shared_town_name_without_province_is_left_blank(resolver: ExactResolver) -> None:
    assert resolver.resolve("PUROK 2, SAN ISIDRO")["pred_city_code"] is None


def test_tautonym_trap_is_a_known_b0_weakness(resolver: ExactResolver, gaz: Gazetteer) -> None:
    # B0 reads the province part "BULACAN" as the town Bulacan, Bulacan. The real resolver
    # must not; this test pins the baseline's documented behavior.
    got = resolver.resolve("PANGINAY, BALAGTAS, BULACAN")
    assert _name(gaz, got["pred_city_code"]) == "Bulacan"


def test_metamorphic_case_and_country_do_not_change_the_answer(resolver: ExactResolver) -> None:
    base = resolver.resolve("Little Baguio, Malita, Davao Occidental")
    assert base["pred_city_code"] is not None
    assert resolver.resolve("LITTLE BAGUIO, MALITA, DAVAO OCCIDENTAL, PHILIPPINES") == base


@pytest.mark.parametrize("blank", [None, float("nan"), pd.NA, ""])
def test_a_blank_address_gives_blank_fields(resolver: ExactResolver, blank: object) -> None:
    assert resolver.resolve(blank) == {
        "pred_city_code": None,
        "pred_barangay_code": None,
        "pred_province": None,
    }


def test_b0_prime_doesnt_read_the_province_as_a_town() -> None:
    from ph_address.baselines.exact import ExactResolver

    text = "PUROK 2, CANDELARIA, QUEZON"
    b0, prime = ExactResolver(), ExactResolver(skip_province_part=True)
    gaz = b0.gaz
    name = lambda code: gaz.towns[code].name if code else None  # noqa: E731
    assert name(b0.resolve(text)["pred_city_code"]) == "Quezon"  # the flaw, kept in B0
    assert name(prime.resolve(text)["pred_city_code"]) == "Candelaria"
    # a tautonym written alone still resolves: the province part is the last resort
    assert name(prime.resolve("POBLACION, BULACAN, BULACAN")["pred_city_code"]) == "Bulacan"
