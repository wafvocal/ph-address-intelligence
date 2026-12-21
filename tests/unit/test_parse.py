"""The parser: roles read from the end, scored against the generator's own spans."""

import pytest

from ph_address.extract import extract
from ph_address.normalize import normalize
from ph_address.parse import parse
from ph_address.text import key


def test_a_full_address() -> None:
    parsed = parse("123 RIZAL ST, BRGY SAN ROQUE, LIPA CITY, 4217, BATANGAS, PHILIPPINES")
    assert parsed.site == ["123 RIZAL ST"]
    assert (parsed.barangay, parsed.barangay_labeled) == ("SAN ROQUE", True)
    assert (parsed.town, parsed.zip_code, parsed.province) == ("LIPA CITY", "4217", "BATANGAS")


def test_a_map_style_zip_and_a_lone_province_name() -> None:
    assert parse("CALAMBA, 4027 LAGUNA").province == "LAGUNA"
    # as in the oracle: a lone province name is the province and settles no town
    lone = parse("220 AGUINALDO RD., ILOILO")
    assert (lone.town, lone.province) == (None, "ILOILO")


@pytest.mark.slow
def test_roles_match_the_generator_spans() -> None:
    """Accuracy per role on generated text, after extraction and normalization: the share of
    cases whose town (and province, when written) the parser puts in the right role."""
    from ph_address.synth.generator import Generator

    generator = Generator(seed=5)
    hits = {"town": [0, 0], "province": [0, 0]}
    for index in range(2000):
        _truth, written, rendered, _expect, _staff = generator.build(index)
        if written.style == "reversed" or "placeholder" in written.ops:
            continue
        parsed = parse(normalize(extract(rendered.text).address))
        for role, fact in (("town", written.town_text), ("province", written.province)):
            if fact and getattr(written, f"{role}_status", "exact") == "exact":
                hits[role][1] += 1
                hits[role][0] += key(getattr(parsed, role) or "") == key(fact)
    for role, (right, total) in hits.items():
        assert right / total > 0.9, (role, right, total)
