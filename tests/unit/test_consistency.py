import pandas as pd
import pytest

from ph_address.consistency import apply_same_address, disagreements, generic
from ph_address.triage import triage_parts
from ph_address.verdicts import SAME_ADDRESS, RecordChecker

pytestmark = pytest.mark.slow
BALAGTAS = "0301402000"


@pytest.mark.parametrize(
    ("text", "is_generic"),
    [
        ("NATIONAL ROAD", True),
        ("PUROK 4", True),
        ("SAN ISIDRO NATIONAL HIGH SCHOOL", True),
        ("WALING-WALING RD., PRK. 4", True),  # a doubled name counts once
        ("-", True),
        ("UNIT 4, GOLDEN SAMPAGUITA BLDG", False),
    ],
)
def test_generic_addresses(text: str, is_generic: bool) -> None:
    assert generic(text) is is_generic


def test_a_generic_address_is_no_conflict() -> None:
    # audit case 21: three rows of "NATIONAL ROAD" typed with three towns
    notes = disagreements(pd.Series(["NATIONAL ROAD"] * 3), pd.Series(["A", "B", "C"]))
    assert all("not a conflict" in note for note in notes)


def test_rows_of_one_address_typed_with_two_towns_are_noted() -> None:
    addresses = pd.Series(["12 GOLDEN SAMPAGUITA BLDG, BALAGTAS"] * 2 + ["OTHER ADDRESS ONE"])
    notes = disagreements(addresses, pd.Series(["Balagtas", "Hagonoy", "Bulacan"]))
    assert notes.tolist()[:2] == ["rows with this address were typed BALAGTAS / HAGONOY"] * 2
    assert notes.tolist()[2] == ""


@pytest.fixture(scope="module")
def checker() -> RecordChecker:
    return RecordChecker()


def _run(checker: RecordChecker, addresses: list[str], towns: list[str]) -> pd.DataFrame:
    frame = pd.DataFrame({"text": addresses, "town": towns})
    checked = checker.check_frame(frame, town="town")
    return apply_same_address(checked, frame["text"], frame["town"], checker)


def test_a_blank_town_is_filled_from_the_same_street_line(checker: RecordChecker) -> None:
    # audit case 22
    checked = _run(
        checker,
        [
            "UNIT 4, GOLDEN SAMPAGUITA BLDG, BRGY SANTOL, BALAGTAS, BULACAN",
            "UNIT 4, GOLDEN SAMPAGUITA BLDG",
        ],
        ["Balagtas", ""],
    )
    second = checked.iloc[1]
    assert (second["town verdict"], second["town basis"], second["town value"]) == (
        "fill",
        SAME_ADDRESS,
        BALAGTAS,
    )
    assert second["province value"] == "Bulacan"
    groups = triage_parts(
        checked, pd.Series(["a", "b"]), {"town": pd.Series(["Balagtas", ""])}, set()
    )
    assert groups["town group"].iloc[1] == "not verified"


def test_a_typed_town_that_disagrees_blocks_the_fill(checker: RecordChecker) -> None:
    checked = _run(
        checker,
        [
            "UNIT 4, GOLDEN SAMPAGUITA BLDG, BRGY SANTOL, BALAGTAS, BULACAN",
            "UNIT 4, GOLDEN SAMPAGUITA BLDG",
            "UNIT 4, GOLDEN SAMPAGUITA BLDG",
        ],
        ["Balagtas", "", "Hagonoy"],
    )
    assert checked["town basis"].iloc[1] != SAME_ADDRESS
