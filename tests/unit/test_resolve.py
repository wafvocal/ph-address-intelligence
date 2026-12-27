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


def test_a_town_written_with_municipality_of_is_read(resolver: Resolver) -> None:
    assert _town(resolver, "SITIO YAKAL, MANALUPONG, MUNICIPALITY OF BAUAN, BATANGAS") == "Bauan"
    # the ZIP (Alitagtag's) doesn't override the town that is written
    assert _town(resolver, "SITIO YAKAL, MUNICIPALITY OF BAUAN, 4205, BATANGAS") == "Bauan"
    # the wording rules out the city of that name: Tanauan, Leyte, not Tanauan City, Batangas
    assert _town(resolver, "12 RIZAL ST, MUNICIPALITY OF TANAUAN") == "Tanauan"
    found = resolver.resolve("12 RIZAL ST, MUNICIPALITY OF TANAUAN")
    assert found.province == "Leyte"


def test_a_zip_must_agree_with_a_written_town_it_cannot_read(resolver: Resolver) -> None:
    # a misspelled city with its own ZIP, then with a neighbor's (Tagoloan's)
    assert _town(resolver, "PUROK 2, CITY OF CGAYAN DE ORO, 9000") == "City of Cagayan De Oro"
    assert _town(resolver, "PUROK 2, CITY OF CGAYAN DE ORO, 9001") is None
    # a plain name may be a barangay or a district, so it doesn't overrule the ZIP
    assert _town(resolver, "ZONE 3, POBLACION, MALIGAYA, 9000") == "City of Cagayan De Oro"


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("TONDO, MANILA", "City of Manila"),
        ("123 RIZAL ST, MALATE, MANILA", "City of Manila"),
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


def _barangay(resolver: Resolver, text: str) -> str | None:
    code = resolver.resolve(text).barangay_code
    return resolver.gaz.barangays[code].name if code else None


@pytest.mark.parametrize(
    ("text", "barangay"),
    [
        # numbered names carry the word BARANGAY, and "Bgy. No. 61, Cataban" has three spellings
        ("EVERGREEN HIGHWAY, BARANGAY 7, NASIPIT, AGUSAN DEL NORTE", "Barangay 7"),
        # a numbered Manila barangay written before its district
        ("BRGY 649, TONDO, MANILA", "Barangay 649"),
        ("BARANGAY 123, TONDO I/II, CITY OF MANILA", "Barangay 123"),
        ("PUROK 2, BRGY 61, LAOAG CITY", "Bgy. No. 61, Cataban"),
        ("PUROK 2, BRGY NO. 61, CATABAN, LAOAG CITY", "Bgy. No. 61, Cataban"),
        # glued to the part before it, or to the town, when a comma was dropped
        ("3699 PEACE STREET GUADALUPE, ALEGRIA, CEBU", "Guadalupe"),
        ("DAMA DE NOCHE HOMES BRGY: SIDEM, MUNICIPALITY: GATTARAN", "Sidem"),
        ("SITIO MOLAVE, ASTURIAS JOLO, SULU", "Asturias"),
        # misspelled, up to two letters off
        ("STALL 40, BARANGAY BIBINCAAAN, CITY OF SORSOGON, SORSOGON", "Bibincahan"),
    ],
)
def test_barangays_r1_finds(resolver: Resolver, text: str, barangay: str) -> None:
    assert _barangay(resolver, text) == barangay


@pytest.mark.parametrize(
    "text",
    [
        "384, SANTA CRUZ",  # a house number, not Barangay 384 of Manila's Santa Cruz
        "RIZAL STREET, BRGY. 2, SAN NICOLAS",  # a number doesn't choose among the San Nicolases
        "7998 DAMA DE NOCHE ST, BARANGAY 3, ISABELA",  # the province, or the City of Isabela
    ],
)
def test_numbers_never_choose_the_town(resolver: Resolver, text: str) -> None:
    assert resolver.resolve(text).town_code is None


def test_a_numbered_barangay_is_recognized() -> None:
    from ph_address.resolve import _numbered

    assert _numbered("2")
    assert _numbered("BRGY. 2")
    assert _numbered("Bgy. No. 61, Cataban")
    assert not _numbered("SAN NICOLAS")
    assert not _numbered("ZONE 4-A")


def test_a_number_alone_would_have_chosen_manila(resolver: Resolver) -> None:
    """Without the rule, "BRGY 2" is Barangay 2 of Manila's San Nicolas district, the only
    San Nicolas with one: the rule, not a missing match, keeps it blank."""
    manila = resolver.manila
    towns = resolver._towns_named("SAN NICOLAS")
    assert manila in towns
    assert resolver._with_barangay(towns, "2", labeled=True) == [manila]
    assert resolver.resolve("RIZAL STREET, BRGY. 2, SAN NICOLAS").town_code is None


@pytest.mark.parametrize(
    ("text", "town"), [("PASIG", "City of Pasig"), ("LAS PIÑAS", "City of Las Piñas")]
)
def test_a_lone_name_is_withheld_for_review_unless_permissive(
    gaz: Gazetteer, resolver: Resolver, text: str, town: str
) -> None:
    """Cautious (the default): nothing backs a lone name, which on real entries is often a
    barangay or district of a town left out, so it goes to review instead of the field."""
    found = resolver.resolve(text)
    assert found.town_code is None
    assert found.review_town_code is not None
    assert gaz.towns[found.review_town_code].name == town
    assert _town(Resolver(gaz, cautious=False), text) == town


def test_a_lone_name_with_support_is_filled_when_cautious(resolver: Resolver) -> None:
    assert _town(resolver, "TONDO, MANILA") == "City of Manila"  # a district of the city
    assert _town(resolver, "12 RIZAL ST, LIPA CITY") == "City of Lipa"  # city wording
    assert _town(resolver, "BRGY SAN CARLOS, LIPA") == "City of Lipa"  # its own barangay


def test_cautious_mode_counts_only_real_support(gaz: Gazetteer, resolver: Resolver) -> None:
    # support: a ZIP of that town, city wording, a short form
    assert _town(resolver, "12 RIZAL ST, PASIG, 1600") == "City of Pasig"
    assert _town(resolver, "12 RIZAL ST, PASIG CITY") == "City of Pasig"
    assert _town(resolver, "12 RIZAL ST, QC") == "Quezon City"
    # a misspelled barangay is not support: only one written exactly
    found = resolver.resolve("SAN CARLSO, LIPA")
    assert found.town_code is None
    assert found.review_town_code is not None
    # a place inside Manila that isn't one of its districts doesn't back "MANILA"
    assert resolver.resolve("STA. MESA, MANILA").review_town_code == resolver.manila.code


def test_the_reverse_reading_keeps_its_review_candidate(resolver: Resolver) -> None:
    found = resolver.resolve("CAINTA, 5372 DEL PILAR DRIVE, TRIPLE A BAKERY, UNIT 1778")
    assert found.town_code is None
    assert found.review_town_code is not None


def test_resolve_frame_has_a_review_column(gaz: Gazetteer) -> None:
    import pandas as pd

    cases = pd.DataFrame({"case_id": ["a", "b"], "text": ["PASIG", "12 RIZAL ST, PASIG CITY"]})
    cautious = Resolver(gaz).resolve_frame(cases)
    assert cautious["pred_city_code"].isna().tolist() == [True, False]
    assert cautious["review_city_code"].notna().tolist() == [True, False]
    permissive = Resolver(gaz, cautious=False).resolve_frame(cases)
    assert permissive["pred_city_code"].notna().all()


@pytest.mark.parametrize(
    "text",
    [
        "5012, 5th Level, East Wing, Sampaguita Mall, Mabini Avenue",
        "4213, Mabini St",
        "2000, 1004 Rizal St",
    ],
)
def test_a_number_that_opens_the_entry_is_not_a_zip(resolver: Resolver, text: str) -> None:
    """Found by the gold set: the reverse reading put a leading unit or house number at the end,
    where a ZIP sits, and filled that ZIP's town."""
    assert resolver.resolve(text).town_code is None


def test_what_the_leading_number_rule_keeps_and_gives_up(resolver: Resolver) -> None:
    """The trade-off of fc31ff2, pinned: a written town and a lone ZIP still settle the town; a
    province-first entry whose only evidence is a leading ZIP no longer does."""
    assert _town(resolver, "4217, BATANGAS, LIPA CITY") == "City of Lipa"  # the town is written
    assert _town(resolver, "4217") == "City of Lipa"  # one part: read as it stands
    assert resolver.resolve("4217, BATANGAS, SITIO MALINIS").town_code is None


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("San Antonio, Quezon City 1105", "Quezon City"),
        ("Brgy. San Antonio, Quezon City, Metro Manila 1105", "Quezon City"),
        ("PUROK 2, LIPA CITY, BATANGAS 4217", "City of Lipa"),
    ],
)
def test_a_zip_written_after_the_place_is_split_off(
    resolver: Resolver, text: str, town: str
) -> None:
    """Found by the v1.0 audit: "QUEZON CITY 1105" was read as one name and nothing resolved."""
    assert _town(resolver, text) == town


def test_a_site_part_ending_in_a_number_is_not_split(resolver: Resolver) -> None:
    assert resolver.resolve("BLK 4 LOT 1234").town_code is None


def test_barangay_population_and_index_share_one_key(resolver) -> None:
    """Found by the v1.0 audit: "POBLACION I" was keyed POBLACIONI in one table and POBLACION1
    in the other, so a town's own barangays of that name weren't subtracted."""
    from ph_address.resolve import _barangay_key

    assert _barangay_key("Poblacion I") in resolver.barangay_population


def test_a_reverse_review_candidate_never_contradicts_a_named_city(resolver) -> None:
    """Found by the v1.0 audit: the reverse reading offered a town of Sultan Kudarat for review
    although the entry names Quezon City ("QC")."""
    found = resolver.resolve("Bagumbayan, QC, Sultan Kudarat St")
    assert found.review_town_code is None


@pytest.mark.parametrize(
    "text",
    [
        "12 Mabini St, Brgy San Antonio, Makati City 1203, 1203",  # a second ZIP after it
        "Brgy San Antonio, Makati City, Philippines 1200",  # a ZIP glued to the country
    ],
)
def test_a_glued_zip_is_split_off_wherever_it_stands(resolver, text: str) -> None:
    assert _town(resolver, text) == "City of Makati"


def test_parallel_resolving_gives_the_same_rows_in_order() -> None:
    import pandas as pd

    from ph_address.resolve import Resolver, resolve_parallel

    texts = ["Brgy. Cristo Rey, Capas, Tarlac", "Lot 4, Mabini St, San Pedro", "Zone 4, Cebu"] * 20
    cases = pd.DataFrame({"case_id": [f"c{i}" for i in range(len(texts))], "text": texts})
    serial = Resolver().resolve_frame(cases)
    parallel = resolve_parallel(cases, workers=2, chunk_size=25)
    pd.testing.assert_frame_equal(serial, parallel)


@pytest.mark.parametrize(
    ("text", "town"),
    [
        # the project owner's rules: a poblacion backs no town whose name is also a barangay's
        ("Purok 3, Poblacion, San Pedro", None),
        ("Poblacion, Bagabag, Nueva Vizcaya", "Bagabag"),  # the province backs it
        # two towns written: a barangay decides, otherwise no town
        ("Mataas na Bayan, Lemery, Calaca, Batangas", "Lemery"),
        ("Rizal St, Lemery, Calaca, Batangas", None),
        ("832 Peace Rd, Cabungahan, 6004, Cebu, City of Danao", "Danao City"),  # not a rival
        # a province cut short at the end
        ("Mabini St, Cainta, Riza", "Cainta"),
        ("Zone 2, Nabua, Camarines", "Nabua"),
        # the reverse reading keeps to a written province
        ("San Isidro, San Jose, Nueva Ecija", None),
        ("Batangas, Lipa City, Brgy Sabang", "City of Lipa"),
    ],
)
def test_rules_from_the_owners_observations(resolver, text: str, town) -> None:
    assert _town(resolver, text) == town


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("San Manuel Tarlac 2309", "San Manuel"),  # the owner's rule: town right before province
        ("Purok 2 Capas Tarlac", "Capas"),
        ("Brgy Ibaba Lemery Batangas", "Lemery"),
        ("Lot 3 San Pablo St Laguna", None),  # part of a street name
        (
            "Mauban Quezon City",
            "Quezon City",
        ),  # the city wording backs Quezon City (audit case 15)
        ("Pulong Sta Cruz Laguna", None),  # with the word before, a barangay's name
        ("J P Rizal Batangas", None),  # after an initial
    ],
)
def test_a_town_written_right_before_its_province(resolver, text: str, town) -> None:
    assert _town(resolver, text) == town


def test_the_strict_zip_rule_withholds_an_unbacked_zip() -> None:
    from ph_address.resolve import Resolver

    strict = Resolver(strict_zip=True).resolve("Sarroca Compound, Villa Amparo Subdivision, 3320")
    assert strict.town_code is None
    assert strict.review_town_code is not None  # the ZIP's town, for review
    assert Resolver().resolve("Sarroca Compound, Villa Amparo Subdivision, 3320").evidence == "zip"
    # the two switches are independent: permissive mode doesn't turn the ZIP rule off
    both = Resolver(cautious=False, strict_zip=True)
    assert both.resolve("Sarroca Compound, Villa Amparo Subdivision, 3320").town_code is None


@pytest.mark.parametrize(
    ("text", "town"),
    [
        # the owner's rules run before a review candidate from the reverse reading is kept
        ("CAINTA, RIZA", "0405805000"),
        ("CAINTA, RIZA 1900", "0405805000"),
        ("SAN ROQUE, NABUA, CAMARINES", "0501723000"),
        # a part labeled a barangay names no rival town
        ("BRGY. ROSARIO, TANAUAN CITY, BATANGAS", "0401031000"),
        ("BRGY. TAAL, LIPA CITY, BATANGAS", "0401014000"),
    ],
)
def test_owner_rules_after_review_fixes(text: str, town: str) -> None:
    assert Resolver().resolve(text).town_code == town


@pytest.mark.parametrize(
    "text", ["BRGY SAN NICOLAS, ILOCOS NORTE", "BARANGAY SAN JUAN ILOCOS SUR"]
)
def test_labeled_barangay_is_not_a_town_before_its_province(text: str) -> None:
    # San Nicolas is a barangay of two Ilocos Norte towns and a town too: the label says which
    assert Resolver().resolve(text).town_code is None


@pytest.mark.parametrize(
    "text",
    [
        # a town written with its city wording, the comma before it left out
        "1040 Metropolitan Ave Zapote St cor 2631, Sta Cruz 1205 Makati City",
        "1040 Metropolitan Ave Zapote St cor 2631 Sta Cruz Makati City 1205",
        "1040 METROPOLITAN AVE, STA CRUZ MAKATI CITY METRO MANILA",
    ],
)
def test_worded_town_without_a_comma(text: str) -> None:
    found = Resolver().resolve(text)
    assert found.town_code == "1380300000"  # City of Makati
    assert found.barangay_code is not None  # Santa Cruz


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("BRGY SAN ANTONIO PASIG CITY METRO MANILA", "1381200000"),  # City of Pasig
        ("12 SAMPAGUITA ST, MAUBAN QUEZON CITY", "1381300000"),  # Quezon City, not Mauban
    ],
)
def test_worded_town_at_the_end_of_a_part(text: str, town: str) -> None:
    assert Resolver().resolve(text).town_code == town


def test_a_city_hall_is_no_town() -> None:
    assert Resolver().resolve("QUEZON CITY HALL").town_code is None


def test_one_word_after_a_number_is_a_street() -> None:
    # "MABINI" after a house number names a street, even where a barangay shares the name
    found = Resolver().resolve("123 MABINI, LIPA CITY, BATANGAS")
    assert found.town_code == "0401014000"


def test_a_street_after_a_number_is_no_barangay() -> None:
    # Cabanatuan has a barangay "Mabini Extension"; after a house number it is the street
    found = Resolver().resolve("RM 1252 GROUND FLOOR, 4833 MABINI EXTENSION, CABANATUAN CITY")
    assert found.barangay_code != "0304903046"


def test_a_province_name_is_never_respelled_a_barangay() -> None:
    found = Resolver().resolve("pampanga angeles city, lourdes north west")
    assert found.town_code == "0330100000"  # Angeles City
    assert found.barangay_code != "0330100017"  # Pampang


def test_a_province_named_twice_with_another_towns_zip_names_no_town() -> None:
    # 4116 is another Cavite town's ZIP and Lantic is not Cavite City's barangay: the second
    # "CAVITE" is the province alone (audit case 13)
    found = Resolver().resolve("PUROK 3, LANTIC, CAVITE, 4116 CAVITE")
    assert found.town_code is None
    assert found.province == "Cavite"


def test_a_barangay_of_the_town_outweighs_the_zip_veto() -> None:
    found = Resolver().resolve("9 Del Pilar St, Calahunan, Iloilo, 5005, Iloilo")
    assert found.town_code == "0631000000"  # Iloilo City, backed by its barangay Calahunan


@pytest.mark.parametrize(
    "text",
    [
        "12 SAN MARCELINO ST.ERMITA, MANILA",  # a glued period, a district after a street word
        "BRGY 770 ZONE 84, SAN ANDRES BUKID, MANILA",  # San Andres Bukid is in Santa Ana
        "BOUGAINVILLEA HOMES SANTA ANA, MANILA",
    ],
)
def test_a_manila_district_backs_the_city_of_manila(text: str) -> None:
    assert Resolver().resolve(text).town_code == "1380600000"


def test_a_glued_period_before_a_zip_is_split() -> None:
    assert Resolver().resolve("45 MABINI ST, BULACAN.3022").evidence == "zip"


def test_a_town_with_one_barangay_fills_it() -> None:
    found = Resolver().resolve("PUROK 2, ADAMS, ILOCOS NORTE")
    assert found.barangay_code is not None


@pytest.mark.parametrize(
    ("text", "town"),
    [
        ("PUROK 2, BALAGTS, BULACAN", "0301402000"),  # one letter off Balagtas
        ("PUROK 1, TANAUN, BATANGAS", "0401031000"),  # the province picks Tanauan, Batangas
        ("12 MABINI ST, PARANAQE, METRO MANILA", "1381000000"),
        ("PUROK 1, TANAUN", None),  # Tanauan in Batangas and in Leyte: nothing picks one
    ],
)
def test_a_town_misspelled_by_one_letter(text: str, town: str | None) -> None:
    assert Resolver().resolve(text).town_code == town


@pytest.mark.parametrize(
    ("text", "country"),
    [
        ("123 RIZAL ST, SAN JUAN, BATANGAS, JAPAN", "JAPAN"),
        ("12 ORCHARD RD, SINGAPORE 238801", "SINGAPORE"),
        ("FLAT 3, 8 NATHAN RD, KOWLOON, HONG KONG", "HONG KONG"),
    ],
)
def test_a_foreign_address_fills_no_town(text: str, country: str) -> None:
    found = Resolver().resolve(text)
    assert found.town_code is None
    assert found.country == country


@pytest.mark.parametrize("text", ["BRGY SAN JOSE, MEXICO, PAMPANGA", "PUROK 2, JORDAN, GUIMARAS"])
def test_a_country_named_like_a_town_is_the_town(text: str) -> None:
    assert Resolver().resolve(text).town_code is not None
