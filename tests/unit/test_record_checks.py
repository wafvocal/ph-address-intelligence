import pandas as pd
import pytest

from ph_address.triage import audit_parts, load_cleared, load_cleared_parts, triage_parts
from ph_address.verdicts import (
    ADDRESS_BACKED,
    NO_BASIS,
    NOT_CHECKED,
    NOT_CONTRADICTED,
    PARTS,
    RecordChecker,
)

pytestmark = pytest.mark.slow
BALAGTAS, SANTOL = "0301402000", "0301402010"


@pytest.fixture(scope="module")
def checker() -> RecordChecker:
    return RecordChecker()


def _verdicts(checker: RecordChecker, *args: str) -> dict[str, tuple[str, str, str | None]]:
    return {part: (v.verdict, v.basis, v.value) for part, v in checker.check(*args).items()}


def test_every_part_backed_by_the_address(checker: RecordChecker) -> None:
    found = _verdicts(
        checker, "PUROK 2, SANTOL, BALAGTAS, BULACAN", "Balagtas", "Santol", "Bulacan"
    )
    assert found["town"] == ("keep", ADDRESS_BACKED, BALAGTAS)
    assert found["barangay"] == ("keep", ADDRESS_BACKED, SANTOL)
    assert found["province"] == ("keep", ADDRESS_BACKED, "Bulacan")


def test_a_wrong_province_is_corrected_from_the_town(checker: RecordChecker) -> None:
    # audit case 24: the value written is Tarlac's, never Cebu's
    found = _verdicts(checker, "PUROK 1, PANIQUI, TARLAC", "", "", "CEBU")
    assert found["province"] == ("correct", ADDRESS_BACKED, "Tarlac")


def test_metro_manila_has_no_province(checker: RecordChecker) -> None:
    found = _verdicts(checker, "BRGY SAN ANTONIO, PASIG CITY", "", "", "METRO MANILA")
    assert found["province"] == ("respell", ADDRESS_BACKED, None)
    assert _verdicts(checker, "BRGY SAN ANTONIO, PASIG CITY")["province"][0] == "keep"


def test_lower_parts_rest_on_the_town(checker: RecordChecker) -> None:
    # the address settles nothing: the typed town carries the barangay and province, unverified
    found = _verdicts(checker, "PUROK 2", "Balagtas", "Santol", "Bulacan")
    assert found["barangay"] == ("keep", NOT_CONTRADICTED, SANTOL)
    assert found["province"] == ("keep", NOT_CONTRADICTED, "Bulacan")
    # with no town at all, a typed barangay can't be judged
    assert _verdicts(checker, "PUROK 2", "", "Santol", "")["barangay"][1] == NOT_CHECKED


def test_a_lone_province_word_fills_nothing(checker: RecordChecker) -> None:
    # "RIZAL" may be a street: with no town it confirms a typed province but fills none
    assert _verdicts(checker, "307 DEL PILAR DRIVE, RIZAL")["province"] == ("flag", NO_BASIS, None)
    found = _verdicts(checker, "12 MABINI ST, BULACAN", "", "", "Bulacan")
    assert found["province"] == ("keep", ADDRESS_BACKED, "Bulacan")


def test_a_row_takes_its_worst_part() -> None:
    checked = pd.DataFrame(
        {
            "town verdict": ["keep", "keep", "keep", "flag"],
            "town basis": [ADDRESS_BACKED, ADDRESS_BACKED, ADDRESS_BACKED, NO_BASIS],
            "barangay verdict": ["keep", "flag", "keep", "flag"],
            "barangay basis": [ADDRESS_BACKED, NO_BASIS, NOT_CONTRADICTED, NO_BASIS],
            "province verdict": ["keep", "keep", "keep", "flag"],
            "province basis": [ADDRESS_BACKED, ADDRESS_BACKED, ADDRESS_BACKED, NO_BASIS],
        }
    )
    cleared = {(part, "keep", ADDRESS_BACKED) for part in PARTS}
    typed = {
        "town": pd.Series(["X", "X", "X", ""]),
        "barangay": pd.Series(["Y", "", "Y", ""]),
        "province": pd.Series(["Z", "Z", "Z", ""]),
    }
    addresses = pd.Series(["a", "a", "a", ""])
    out = triage_parts(checked, addresses, typed, cleared)
    assert out["group"].tolist() == ["ready", "ready", "not verified", "missing"]
    assert out["blank parts"].tolist()[1] == "barangay"


def test_the_audit_scores_each_part_and_blanks_match() -> None:
    checked = pd.DataFrame(
        {
            "town verdict": ["keep", "keep"],
            "town basis": [ADDRESS_BACKED] * 2,
            "town value": ["A", "B"],
            "province verdict": ["keep", "keep"],
            "province basis": [ADDRESS_BACKED] * 2,
            "province value": [None, "Bulacan"],
        }
    )
    truth = {"town": pd.Series(["A", "A"]), "province": pd.Series([float("nan"), "Bulacan"])}
    table = audit_parts(checked, truth)
    assert table.loc[("town", "keep", ADDRESS_BACKED), "accuracy"] == 0.5
    assert table.loc[("province", "keep", ADDRESS_BACKED), "accuracy"] == 1.0


def test_the_shipped_audit_covers_every_part() -> None:
    parts = {part for part, _, _ in load_cleared_parts()}
    assert parts == set(PARTS)
    assert load_cleared() == {(v, b) for p, v, b in load_cleared_parts() if p == "town"}


def test_consistent_rows_are_ready_only_on_request() -> None:
    checked = pd.DataFrame(
        {
            f"{part} {field}": [value]
            for part in PARTS
            for field, value in (("verdict", "keep"), ("basis", NOT_CONTRADICTED))
        }
    )
    typed = {part: pd.Series(["x"]) for part in PARTS}
    args = (checked, pd.Series(["a"]), typed, set())
    assert triage_parts(*args)["group"].iloc[0] == "not verified"
    assert triage_parts(*args, consistent_ready=True)["group"].iloc[0] == "ready"
