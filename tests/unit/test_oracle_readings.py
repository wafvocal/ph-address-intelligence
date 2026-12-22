"""The oracle reads written parts without being told their roles (review finding B2)."""

import pytest

from ph_address.reference.gazetteer import Gazetteer
from ph_address.synth.compose import Written
from ph_address.synth.expectations import Oracle
from ph_address.synth.generator import Generator

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def oracle() -> Oracle:
    return Generator(seed=3).oracle


def _names(gaz: Gazetteer, codes: set[str]) -> set[str]:
    return {f"{gaz.towns[code].name} ({gaz.towns[code].province})" for code in codes}


def test_a_barangay_named_like_a_town_is_read_as_the_town(oracle: Oracle, gaz: Gazetteer) -> None:
    # Santa Maria is a barangay of Umingan and also a town in Pangasinan. With no town written,
    # the conventional reading is the town, and Umingan's ZIP doesn't override a named town.
    written = Written(
        style="formal",
        barangay_status="exact",
        barangay_text="SANTA MARIA",
        province="Pangasinan",
        zip_code="2443",
    )
    assert _names(gaz, oracle.candidates(written)) == {"Santa Maria (Pangasinan)"}


def test_a_zip_chooses_between_same_named_cities(oracle: Oracle, gaz: Gazetteer) -> None:
    written = Written(
        style="formal",
        town_status="exact",
        town_text="TALISAY CITY",
        town_city_form=True,
        zip_code="6045",
    )
    assert _names(gaz, oracle.candidates(written)) == {"City of Talisay (Cebu)"}


def test_city_wording_rules_out_barangays_of_that_name(oracle: Oracle, gaz: Gazetteer) -> None:
    written = Written(
        style="formal", town_status="exact", town_text="QUEZON CITY", town_city_form=True
    )
    assert _names(gaz, oracle.candidates(written)) == {"Quezon City (None)"}


def test_municipality_wording_names_only_a_municipality(oracle: Oracle, gaz: Gazetteer) -> None:
    # Tanauan is a city in Batangas and a municipality in Leyte; "BULACAN" is also a province
    written = Written(
        style="formal",
        town_status="exact",
        town_text="MUNICIPALITY OF TANAUAN",
        town_municipality_form=True,
    )
    assert _names(gaz, oracle.candidates(written)) == {"Tanauan (Leyte)"}
    written = Written(
        style="formal",
        town_status="exact",
        town_text="MUNICIPALITY OF BULACAN",
        town_municipality_form=True,
    )
    assert _names(gaz, oracle.candidates(written)) == {"Bulacan (Bulacan)"}


def test_a_shared_town_name_without_province_stays_ambiguous(oracle: Oracle) -> None:
    written = Written(style="minimal", town_status="exact", town_text="SAN ISIDRO")
    assert len(oracle.candidates(written)) > 1


def test_roman_numerals_and_digits_name_the_same_barangay(oracle: Oracle, gaz: Gazetteer) -> None:
    written = Written(
        style="formal",
        barangay_status="exact",
        barangay_text="BUCANDALA 3",
        town_status="exact",
        town_text="IMUS CITY",
        town_city_form=True,
        province="Cavite",
    )
    assert _names(gaz, oracle.candidates(written)) == {"City of Imus (Cavite)"}


def test_an_unplaceable_barangay_does_not_empty_the_reading(
    oracle: Oracle, gaz: Gazetteer
) -> None:
    written = Written(
        style="formal",
        barangay_status="exact",
        barangay_text="NOWHERE VILLE",
        town_status="exact",
        town_text="GUIGUINTO",
        province="Bulacan",
    )
    assert _names(gaz, oracle.candidates(written)) == {"Guiguinto (Bulacan)"}


def test_the_province_part_is_never_read_as_a_barangay(oracle: Oracle, gaz: Gazetteer) -> None:
    # Baras in Catanduanes has a barangay named Rizal; "RIZAL" here is the province
    written = Written(style="formal", town_status="exact", town_text="BARAS", province="Rizal")
    assert _names(gaz, oracle.candidates(written)) == {"Baras (Rizal)"}


def test_a_wrongly_added_metro_manila_makes_the_town_optional(
    oracle: Oracle, gaz: Gazetteer
) -> None:
    # town and province agree; only the appended "METRO MANILA" contradicts them
    written = Written(
        style="formal",
        town_status="exact",
        town_text="CALAMBA CITY",
        town_city_form=True,
        province="Laguna",
        wrong_metro_manila=True,
    )
    codes = oracle.candidates(written)
    assert _names(gaz, codes) == {"City of Calamba (Laguna)"}
    assert oracle.metro_conflict(written, codes)


@pytest.mark.parametrize(
    ("short", "city"),
    [
        ("QC", "Quezon City"),
        ("Q.C.", "Quezon City"),
        ("GENSAN", "City of General Santos"),
        ("GEN. SANTOS", "City of General Santos"),
        ("CDO", "City of Cagayan De Oro"),
        ("SJDM", "City of San Jose Del Monte"),
    ],
)
def test_a_short_form_names_its_city(
    oracle: Oracle, gaz: Gazetteer, short: str, city: str
) -> None:
    written = Written(style="formal", town_status="exact", town_text=short, town_city_form=True)
    assert _names(gaz, oracle.candidates(written)) == {f"{city} ({gaz_province(gaz, city)})"}


def gaz_province(gaz: Gazetteer, name: str) -> str | None:
    return next(town.province for town in gaz.towns.values() if town.name == name)


def test_the_same_text_reads_the_same_whatever_it_really_is(
    oracle: Oracle, gaz: Gazetteer
) -> None:
    # "BALETE, BATANGAS" from the town of Balete in Batangas, and from barangay Balete of
    # Batangas City with the province left out: a reader sees the same two parts either way
    town_and_province = Written(
        style="formal",
        components=[("town", "BALETE"), ("province", "BATANGAS")],
        town_status="exact",
        town_text="BALETE",
        province="Batangas",
    )
    barangay_and_city = Written(
        style="formal",
        components=[("barangay", "BALETE"), ("town", "BATANGAS")],
        barangay_status="exact",
        barangay_text="BALETE",
        town_status="exact",
        town_text="BATANGAS",
    )
    first, second = oracle.candidates(town_and_province), oracle.candidates(barangay_and_city)
    assert first == second
    assert _names(gaz, first) == {"Balete (Batangas)"}


def test_a_town_only_the_convention_picks_is_inferred_whatever_it_really_is(
    oracle: Oracle, gaz: Gazetteer
) -> None:
    import dataclasses
    import random

    from ph_address.synth.generator import Generator

    city = next(t for t in gaz.towns.values() if t.name == "Batangas City")
    balete_town = next(t for t in gaz.towns.values() if t.name == "Balete")
    balete_bgy = next(
        b for b in gaz.barangays.values() if b.town_code == city.code and b.name == "Balete"
    )
    sampled = Generator(seed=3).sampler.sample(random.Random(0))
    as_barangay = dataclasses.replace(
        sampled, town=city, city_code=city.code, barangay=balete_bgy, province=city.province
    )
    as_town = dataclasses.replace(
        sampled, town=balete_town, city_code=balete_town.code, province=balete_town.province
    )
    # "BALETE, BATANGAS" read by the usual order is the town of Balete; read without it, it
    # may also be barangay Balete of Batangas City. Only the convention decides, so it's
    # `either` for both: the same text, the same label
    written = Written(
        style="formal",
        components=[("town", "BALETE"), ("province", "BATANGAS")],
        town_status="exact",
        town_text="BALETE",
        province="Batangas",
    )
    assert oracle.expect(as_town, written).town == "either"
    assert oracle.expect(as_barangay, written).town == "either"


def test_a_labeled_barangay_is_read_only_as_a_barangay(oracle: Oracle, gaz: Gazetteer) -> None:
    written = Written(
        style="formal",
        components=[("barangay", "BRGY SAN ROQUE")],
        barangay_status="exact",
        barangay_text="SAN ROQUE",
        barangay_labeled=True,
    )
    # San Roque in Northern Samar is a town; a labeled part can't be read as it
    assert "San Roque (Northern Samar)" not in _names(gaz, oracle.candidates(written))


def test_a_written_bracket_tells_shared_barangay_names_apart(
    oracle: Oracle, gaz: Gazetteer
) -> None:
    import dataclasses
    import random

    from ph_address.synth.generator import Generator

    city = next(t for t in gaz.towns.values() if t.name == "City of Iloilo")
    jaro = next(
        b
        for b in gaz.barangays.values()
        if b.town_code == city.code and b.name.startswith("San Jose") and "Jaro" in b.name
    )
    sampled = Generator(seed=3).sampler.sample(random.Random(0))
    truth = dataclasses.replace(
        sampled, town=city, city_code=city.code, barangay=jaro, province=city.province
    )

    def written(barangay_text: str) -> Written:
        return Written(
            style="formal",
            barangay_status="exact",
            barangay_text=barangay_text,
            town_status="exact",
            town_text="CITY OF ILOILO",
            town_city_form=True,
            province="Iloilo",
        )

    assert oracle.expect(truth, written(jaro.name.upper())).barangay == "fill"
    assert oracle.expect(truth, written("SAN JOSE")).barangay == "abstain"


def test_a_lone_province_name_settles_no_town(oracle: Oracle, gaz: Gazetteer) -> None:
    # "220 AGUINALDO RD., ILOILO": the last part may be the province or the city, so a reader
    # can't settle the town; with city wording it can only be the city
    alone = Written(
        style="formal", components=[("town", "ILOILO")], town_status="exact", town_text="ILOILO"
    )
    assert len(oracle.candidates(alone)) != 1
    worded = Written(
        style="formal",
        components=[("town", "ILOILO CITY")],
        town_status="exact",
        town_text="ILOILO CITY",
        town_city_form=True,
    )
    assert _names(gaz, oracle.candidates(worded)) == {"City of Iloilo (Iloilo)"}
