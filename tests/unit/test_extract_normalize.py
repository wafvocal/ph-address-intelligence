"""Extraction and normalization: what isn't the address comes out, and noise never changes
what the address says."""

import re

import pytest

from ph_address.extract import extract
from ph_address.normalize import normalize, repair
from ph_address.text import key


def test_contacts_links_notes_landmarks_and_old_addresses_come_out() -> None:
    parts = extract(
        "123 RIZAL ST., BRGY SAN ROQUE, LIPA CITY, BATANGAS | CONTACT PERSON: ANA REYES "
        "0917-123-4567 https://maps.google.com/?q=13.9,121.1 (OLD ADDRESS: BAUAN, BATANGAS), "
        "NEAR CHAPEL - RECOMMENDED FOR SURVEY"
    )
    assert parts.address == "123 RIZAL ST., BRGY SAN ROQUE, LIPA CITY, BATANGAS"
    assert parts.links
    assert parts.old_addresses
    assert parts.landmarks
    assert parts.notes
    assert any("ANA REYES" in contact for contact in parts.contacts)


@pytest.mark.parametrize("street", ["TELESFORO ST., LIPA", "CELESTE ST., BAUAN", "CPU HOMES"])
def test_words_that_start_like_labels_stay_in_the_address(street: str) -> None:
    assert extract(street).address == street


def test_normalization_repairs_damage_and_drops_labels_and_fillers() -> None:
    assert repair("PARA\u00c3\u2018AQUE") == "PARAÑAQUE"
    assert repair("BI?AN") == "BIÑAN"
    assert normalize("N/A, brgy.san jose,CITY/MUN: lipa_city\nPROVINCE: batangas,") == (
        "BRGY SAN JOSE, LIPA CITY, BATANGAS"
    )


# Written by hand, not taken from the generator's word lists: how people really add things to
# an address cell. (address as it should come out, cell as typed)
HAND_WRITTEN = [
    ("PUROK 3, LIPA, BATANGAS", "PUROK 3, MALAPIT SA SIMBAHAN, LIPA, BATANGAS"),
    ("123 MABINI ST, BAUAN", "123 MABINI ST, TAPAT NG PALENGKE, BAUAN"),
    ("ZONE 4, CALAMBA, LAGUNA", "ZONE 4, LIKOD NG MUNISIPYO, CALAMBA, LAGUNA"),
    ("SITIO KABILA, TANAY, RIZAL", "SITIO KABILA, TABI NG ILOG, TANAY, RIZAL"),
    ("BRGY STA. CRUZ, NAGA", "INFRONT OF 7-11, BRGY STA. CRUZ, NAGA"),
    ("5 RIZAL AVE, DAGUPAN", "5 RIZAL AVE, OPP. CITY HALL, DAGUPAN"),
    ("LOT 2 BLK 7, IMUS, CAVITE", "LOT 2 BLK 7, NEXT TO SARI-SARI STORE, IMUS, CAVITE"),
    ("MAGALLANES ST, CEBU CITY", "MAGALLANES ST, LM: JOLLIBEE, CEBU CITY"),
    ("2 LUNA ST, ILOILO CITY", "2 LUNA ST, ILOILO CITY | MOBILE: 0917 555 0101"),
    ("PUROK 1, TAGUM", "PUROK 1, TAGUM, LANDLINE (082) 555-0101"),
    ("8 BONIFACIO ST, BAGUIO", "8 BONIFACIO ST, BAGUIO https://maps.app.goo.gl/AbC123"),
    ("POBLACION, ALAMINOS", "POBLACION, ALAMINOS, 7Q63+XJ"),
    ("KM 5, LA TRINIDAD", "KM 5, LA TRINIDAD 16.4567, 120.5912"),
    ("12 OSMENA BLVD, CEBU CITY", "12 OSMENA BLVD - PLS CALL BEFORE DELIVERY, CEBU CITY"),
    ("BRGY SAN ROQUE, LIPA", "OLD ADDRESS: BAUAN, NEW ADDRESS: BRGY SAN ROQUE, LIPA"),
    ("123 RIZAL ST, LIPA CITY", "CONTACT PERSON: ANA REYES 0917-123-4567 123 RIZAL ST, LIPA CITY"),
    ("3 RIZAL ST, LIPA CITY", "3 RIZAL ST - FOR SURVEY, LIPA CITY"),
    ("BRGY X, LIPA", "BRGY X,www.site.com,LIPA"),
    ("3 RIZAL ST, LIPA", "3 RIZAL ST, LIPA (032) 234-5678"),
]
# address text that looks like noise and must stay: (cell)
KEEP = [
    "45 CP GARCIA AVE., DILIMAN, QUEZON CITY",
    "12 TEL-AVIV ST., MARIKINA",
    "UNIT 5 CONTACT CENTER BLDG, PASIG",
    "NEAR EAST SUBD, BRGY 4, LIPA",
    "ACROSS THE RIVER ST, MARIKINA",
    "MATAAS NA KAHOY, BATANGAS",
    "CP GARCIA AVE., DILIMAN, QUEZON CITY",
    "TEL AVIV ST, MARIKINA",
    "BRGY BEHIND THE CLOUDS, BATUAN, BOHOL",
    "C/O CITY HALL ANNEX, BAUAN",
    "LOT 8123-4567, LIPA",
    "OLD ROAD, BRGY CATANGNAN",
]


@pytest.mark.parametrize(("expected", "cell"), HAND_WRITTEN)
def test_hand_written_noise_comes_out(expected: str, cell: str) -> None:
    assert normalize(extract(cell).address) == normalize(expected)


@pytest.mark.parametrize("cell", KEEP)
def test_address_text_that_looks_like_noise_stays(cell: str) -> None:
    assert normalize(extract(cell).address) == normalize(cell)


def test_a_lost_apostrophe_is_restored_where_a_name_has_one() -> None:
    assert repair("IBA O?ESTE") == "IBA O'ESTE"
    assert repair("PARA?AQUE") == "PARAÑAQUE"
    assert repair("PARA\u00c3\u0091AQUE") == "PARAÑAQUE"  # read as Latin-1
    assert repair("D?ANGELO ST") == "D?ANGELO ST"  # not between vowels: left as is
    assert repair("bi?an") == "biñan"
    assert (
        normalize("\uff22\uff32\uff27\uff39 SAN\u00a0JOSE,\u200bN/A, LIPA")
        == "BRGY SAN JOSE, LIPA"
    )
    assert (
        normalize("QUEZON CITY: BRGY X") == "QUEZON CITY: BRGY X"
    )  # a label only at a part's start


def _letters(text: str) -> str:
    """Letters and digits only. A fused "NA" (a filler, or the linker in names like MATAAS NA
    KAHOY) is dropped on both sides: normalization keeps it, since it can't tell them apart."""
    words = [w for w in key(text).upper().split() if w != "NA"]
    return re.sub(r"[^A-Z0-9]", "", "".join(words))


def _cases(suite: str, n: int = 1500):
    from ph_address.synth.generator import Generator

    generator = Generator(seed=5, suite=suite)
    return [generator.build(index) for index in range(n)]


@pytest.mark.slow
@pytest.mark.parametrize("suite", ["realistic", "shifted"])
def test_every_written_fact_survives_extraction_and_normalization(suite: str) -> None:
    """Not circular: each fact the generator wrote (town, barangay, province, ZIP) must still be
    in the processed text. A note is also put in the middle of each cell, since the generator
    only ever appends notes, and a note must never take the rest of the address with it."""
    import random

    rng = random.Random(1)
    notes = [" - PLS CALL FIRST", " - FOR SITE SURVEY", " - VERIFY ADDRESS"]
    missing = []
    for _truth, written, rendered, _expect, _staff in _cases(suite):
        parts = rendered.text.split(", ")
        cut = rng.randrange(1, len(parts)) if len(parts) > 1 else 1
        cell = ", ".join(parts[:cut]) + rng.choice(notes) + ", " + ", ".join(parts[cut:])
        text = _letters(normalize(extract(cell).address))
        facts = [written.province, written.zip_code]
        facts += [written.town_text] if written.town_status != "none" else []
        facts += [written.barangay_text] if written.barangay_status != "none" else []
        damaged = any(op in rendered.surface_ops for op in ("mojibake", "replacement_char"))
        for fact in filter(None, facts):
            if not damaged and _letters(fact) not in text:
                missing.append((fact, cell))
    assert not missing, missing[:3]


@pytest.mark.slow
@pytest.mark.parametrize("suite", ["realistic", "shifted"])
def test_noise_never_changes_the_letters_of_the_address(suite: str) -> None:
    """Metamorphic: after extraction and normalization, noisy and clean text match letter for
    letter (2 x 1,500 cases, seed 5). Part boundaries can still differ, since a dropped comma
    merges two parts; that rate is measured separately."""
    failures = []
    for _truth, _written, rendered, _expect, _staff in _cases(suite):
        noisy = _letters(normalize(extract(rendered.text).address))
        clean = _letters(normalize(extract(rendered.clean_text).address))
        if noisy != clean:
            failures.append((rendered.text, rendered.clean_text))
    assert not failures, failures[:3]


@pytest.mark.parametrize(
    ("cell", "contact"),
    [
        ("owner@example.com / 12 Mabini St, Balagtas, Bulacan", "owner@example.com"),
        ("Acct# 123456 12 Mabini St, Balagtas, Bulacan", "Acct# 123456"),
        ("Account no. 1234-5678, Purok 2, Santol, Balagtas, Bulacan", "Account no. 1234-5678"),
        ("CID: 1234, 12 Mabini St, Balagtas", "CID: 1234"),
    ],
)
def test_emails_and_account_numbers_are_contacts(cell: str, contact: str) -> None:
    parts = extract(cell)
    assert parts.contacts == [contact]
    assert contact not in parts.address


def test_a_customer_service_building_is_kept() -> None:
    assert extract("Customer Service Bldg, Mabini St").contacts == []


def test_spreadsheet_error_values_are_dropped() -> None:
    assert extract("#NAME?").address == ""
    assert extract("#REF!, 12 Mabini St, Balagtas").address == "12 Mabini St, Balagtas"


@pytest.mark.parametrize(
    ("text", "normalized"),
    [
        ("12 San Marcelino St.Ermita, Manila", "12 SAN MARCELINO ST. ERMITA, MANILA"),
        ("45 Mabini St, Bulacan.3022", "45 MABINI ST, BULACAN. 3022"),
        ("1.Barangay Santol, Balagtas", "1. BARANGAY SANTOL, BALAGTAS"),
        ("J.P.Rizal St, Lipa City", "J.P.RIZAL ST, LIPA CITY"),  # initials keep their periods
    ],
)
def test_glued_periods_are_split(text: str, normalized: str) -> None:
    assert normalize(text) == normalized
