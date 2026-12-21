"""The resolver fills only what the text settles, and leaves the rest blank."""

import pytest

from ph_address.reference.gazetteer import Gazetteer
from ph_address.resolve import Resolver


@pytest.fixture(scope="module")
def resolver(gaz: Gazetteer) -> Resolver:
    return Resolver(gaz)


def _town(resolver: Resolver, text: str) -> str | None:
    code = resolver.resolve(text).town_code
    return resolver.gaz.towns[code].name if code else None


def test_a_settled_town_is_filled_with_its_province_and_barangay(resolver: Resolver) -> None:
    found = resolver.resolve("123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS")
    assert resolver.gaz.towns[found.town_code].name == "City of Lipa"  # type: ignore[index]
    assert found.province == "Batangas"
    assert found.barangay_code is not None


def test_the_province_part_is_never_read_as_the_town(resolver: Resolver) -> None:
    assert _town(resolver, "PUROK 2, CANDELARIA, QUEZON") == "Candelaria"


def test_a_shared_name_without_a_province_stays_blank(resolver: Resolver) -> None:
    assert _town(resolver, "PUROK 2, SAN ISIDRO") is None


def test_short_forms_and_province_first_layouts(resolver: Resolver) -> None:
    assert _town(resolver, "12 MABINI ST, QC") == "Quezon City"
    assert _town(resolver, "BATANGAS, LIPA CITY, BRGY SAN CARLOS") == "City of Lipa"


@pytest.mark.slow
def test_the_development_suite_stays_under_the_targets(resolver: Resolver) -> None:
    from ph_address.eval.aggregate import metric_table
    from ph_address.eval.metrics import outcomes
    from ph_address.synth.generator import generate

    cases, _ = generate(3000, seed=3)
    predictions = resolver.resolve_frame(cases).drop(columns="evidence")
    table = metric_table(outcomes(cases, predictions), by=["field"]).set_index(["field", "metric"])
    assert table.loc[("town", "False-fill rate"), "high"] < 0.02
    assert table.loc[("town", "Recall"), "low"] > 0.70


def test_a_zip_alone_names_the_town_unless_the_province_disagrees(resolver: Resolver) -> None:
    assert _town(resolver, "SITIO WALING-WALING, 4027, LAGUNA") == "City of Calamba"
    assert _town(resolver, "SITIO WALING-WALING, 4027, CEBU") is None


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("TONDO, MANILA", "City of Manila"),
        ("123 RIZAL ST, MALATE, MANILA", "City of Manila"),
        ("PASIG", "City of Pasig"),
        ("LAS PIÑAS", "City of Las Piñas"),
        ("Q.C.", "Quezon City"),
        ("12 MABINI ST, GEN. SANTOS", "City of General Santos"),
        ("STA. ANA, BULACAN, BULACAN", "Bulacan"),
        ("RIZAL ST, DARAGA (LOCSIN), ALBAY", "Daraga"),
        ("LIPA CITY, BATANGAS, LIPA CITY", "City of Lipa"),
    ],
)
def test_settled_towns(resolver: Resolver, text: str, town: str) -> None:
    assert _town(resolver, text) == town


@pytest.mark.parametrize(
    "text",
    [
        "BATANGAS",  # a lone province name names no town, as in the oracle
        "ILOILO, PHILIPPINES",
        "HALANG, SAN PEDRO",  # a name shared by many barangays, nothing backing the town
        "SAN PEDRO, 4406",  # the ZIP belongs to another province
        "ERMITA",  # a Manila district alone is weighed by the district, not the city
        None,
        12345,
        ",,,,",
    ],
)
def test_unsettled_entries_stay_blank(resolver: Resolver, text: object) -> None:
    assert resolver.resolve(text).town_code is None
