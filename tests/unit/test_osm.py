"""The OpenStreetMap source: town matching and extraction, on a tiny hand-made download."""

from pathlib import Path

from ph_address.reference.gazetteer import Gazetteer
from ph_address.sources import osm

HEADER = "@type\t@id\t" + "\t".join(osm.TAGS)


def _row(osm_id: int, **tags: str) -> str:
    values = [tags.get(tag.replace("addr:", ""), "") for tag in osm.TAGS]
    return "\t".join(["node", str(osm_id), *values])


def test_towns_are_matched_with_city_wording_and_postcodes(gaz: Gazetteer, tmp_path: Path) -> None:
    raw = tmp_path / "addresses.tsv"
    raw.write_text(
        "\n".join(
            [
                HEADER,
                _row(1, housenumber="12", street="Rizal St", city="Quezon City"),
                _row(2, housenumber="5", street="Mabini St", city="San Pablo", postcode="4000"),
                _row(3, street="Mabini St", city="San Pablo"),  # several towns of that name
                _row(4, housenumber="12", street="Rizal St", city="Quezon City"),  # duplicate
                _row(5, street="Luna St", city="Ayala Alabang"),  # a village, not a PSGC town
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    rows = osm.extract(raw, gaz).set_index("osm_id")
    names = {
        i: gaz.towns[c].name if isinstance(c, str) else None for i, c in rows["town_code"].items()
    }
    assert names["1"] == "Quezon City"
    assert names["2"] == "City of San Pablo"
    assert names["3"] is None
    assert names["5"] is None
    assert "4" not in rows.index  # the same address counts once
    assert rows.loc["1", "site"] == "12, Rizal St"


def test_the_manifest_records_the_license_and_checksum() -> None:
    manifest = osm.manifest()
    assert "ODbL" in str(manifest["license"])
    assert len(str(manifest["sha256"])) == 64


def test_a_locality_named_like_a_province_or_with_another_provinces_postcode_is_not_matched(
    gaz: Gazetteer,
) -> None:
    index = osm._town_index(gaz)
    tables = osm.matching_tables(gaz)
    assert osm._town_code("Cebu", None, "", index, {}, **tables) is None  # type: ignore[arg-type]
    samal = osm._town_code("Samal", None, "", index, {}, **tables)  # type: ignore[arg-type]
    assert samal is not None
    assert gaz.towns[samal].province == "Davao del Norte"
