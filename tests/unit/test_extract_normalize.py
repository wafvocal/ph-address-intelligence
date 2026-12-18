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


def _letters(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", key(text).upper())


@pytest.mark.slow
@pytest.mark.parametrize("suite", ["realistic", "shifted"])
def test_noise_never_changes_what_the_address_says(suite: str) -> None:
    """Metamorphic: after extraction and normalization, the noisy text and the clean text
    read the same, letter for letter. Texts with an apostrophe are skipped: a lost apostrophe
    and a lost Ñ both become "?", and only the Ñ can be restored."""
    from ph_address.synth.generator import Generator

    generator = Generator(seed=5, suite=suite)
    failures = []
    for index in range(1500):
        _truth, _written, rendered, _expect, _staff = generator.build(index)
        if "'" in rendered.clean_text:
            continue
        noisy = _letters(normalize(extract(rendered.text).address))
        clean = _letters(normalize(extract(rendered.clean_text).address))
        if noisy != clean:
            failures.append((rendered.text, rendered.clean_text))
    assert not failures, failures[:3]
