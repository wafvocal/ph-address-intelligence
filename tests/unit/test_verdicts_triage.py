"""Value checking and triage: verdicts on typed towns, scored against the true town."""

import pandas as pd
import pytest

from ph_address.reference.gazetteer import Gazetteer
from ph_address.resolve import Resolution, Resolver
from ph_address.triage import (
    ADOPTION_BAR,
    AUDIT_FILE,
    audit,
    load_cleared,
    review_queue,
    triage,
)
from ph_address.verdicts import ADDRESS_BACKED, NO_BASIS, NOT_CONTRADICTED, TownChecker

LIPA = "123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS"


@pytest.fixture(scope="module")
def checker(gaz: Gazetteer) -> TownChecker:
    return TownChecker(Resolver(gaz))


def _name(checker: TownChecker, code: str | None) -> str | None:
    return checker.gaz.towns[code].name if code else None


@pytest.mark.parametrize(
    ("address", "typed", "verdict", "basis", "town"),
    [
        (LIPA, "City of Lipa", "keep", ADDRESS_BACKED, "City of Lipa"),
        (LIPA, "LIPA CITY", "respell", ADDRESS_BACKED, "City of Lipa"),
        (LIPA, "", "fill", ADDRESS_BACKED, "City of Lipa"),
        (LIPA, "Tanauan", "correct", ADDRESS_BACKED, "City of Lipa"),
        (LIPA, "LIPAA", "correct", ADDRESS_BACKED, "City of Lipa"),
        # a typed name that is other towns' ("QUEZON") isn't a respelling of Quezon City
        ("12 MABINI ST, QC", "QUEZON", "correct", ADDRESS_BACKED, "Quezon City"),
        # city wording names a city: San Juan in Metro Manila, not San Juan, Batangas
        ("12 RIZAL, SAN JUAN, BATANGAS", "SAN JUAN CITY", "correct", ADDRESS_BACKED, "San Juan"),
        ("12 RIZAL, SAN JUAN, BATANGAS", "San Juan", "keep", ADDRESS_BACKED, "San Juan"),
        # a Manila district, as PSGC writes it or not, is a respelling of the City of Manila
        ("BRGY 649, TONDO, MANILA", "TONDO", "respell", ADDRESS_BACKED, "City of Manila"),
        ("BRGY 649, TONDO, MANILA", "Tondo I/II", "respell", ADDRESS_BACKED, "City of Manila"),
        ("PUROK 2, SAN ISIDRO", "", "flag", NO_BASIS, None),
        ("PUROK 2, SAN ISIDRO", "NOT A TOWN", "flag", NO_BASIS, None),
        ("PUROK 2, SAN ISIDRO", "San Isidro", "flag", NO_BASIS, None),  # several towns
        ("BRGY 5, BATANGAS", "City of Lipa", "keep", NOT_CONTRADICTED, "City of Lipa"),
        ("BRGY 5, BATANGAS", "City of Cebu", "flag", NO_BASIS, None),  # the province says no
    ],
)
def test_verdicts(  # noqa: PLR0917 (one parameter per column of the table above)
    checker: TownChecker, address: str, typed: str, verdict: str, basis: str, town: str | None
) -> None:
    found = checker.check(address, typed)
    assert (found.verdict, found.basis) == (verdict, basis)
    assert _name(checker, found.town_code) == town


def test_a_review_candidate_contradicts_another_typed_town(
    checker: TownChecker, gaz: Gazetteer
) -> None:
    lipa = next(t.code for t in gaz.towns.values() if t.name == "City of Lipa")
    withheld = Resolution(
        town_code=None, barangay_code=None, province=None, evidence="none", review_town_code=lipa
    )
    assert checker.judge(withheld, "Tanauan").verdict == "flag"
    assert checker.judge(withheld, "City of Lipa").verdict == "keep"


@pytest.mark.parametrize("typed", [None, float("nan"), pd.NA])
def test_a_blank_typed_value_is_blank(checker: TownChecker, typed: object) -> None:
    assert checker.check(LIPA, typed).verdict == "fill"
    assert checker.check(None, typed).verdict == "flag"


def test_a_number_read_from_a_file_is_a_typed_value(checker: TownChecker) -> None:
    # a number is what was typed (review of 28 December): it is judged, never dropped
    assert checker.check(LIPA, 42).verdict == "correct"


def test_triage_routes_by_verdict_basis_and_reference() -> None:
    checked = pd.DataFrame(
        {
            "verdict": ["keep", "keep", "flag", "correct", "flag"],
            "basis": [ADDRESS_BACKED, NOT_CONTRADICTED, NO_BASIS, ADDRESS_BACKED, NO_BASIS],
            "town_code": ["1", "2", None, "3", None],
        },
        index=[7, 7, 8, 9, 10],  # labels may repeat: triage aligns by position
    )
    addresses = pd.Series(["A ST, LIPA", "B ST", "N/A", "C ST, X", ""])
    typed = pd.Series(["Lipa", "Lipa", "", "Y", ""])
    groups = triage(checked, addresses, typed, cleared={("keep", ADDRESS_BACKED)})
    assert groups.tolist() == [
        "ready",
        "not verified",
        "needs checking",
        "needs checking",
        "missing",
    ]
    assert review_queue(groups, addresses)["rows"].sum() == 2


def test_audit_scores_the_town_written_and_needs_a_unique_index() -> None:
    checked = pd.DataFrame(
        {
            "verdict": ["keep"] * 300 + ["correct"] * 100 + ["flag"] * 5,
            "basis": [ADDRESS_BACKED] * 400 + [NO_BASIS] * 5,
            "town_code": ["A"] * 300 + ["B"] * 90 + ["X"] * 10 + [None] * 5,
        }
    )
    truth = pd.Series(["A"] * 300 + ["B"] * 100 + ["C"] * 5)
    table = audit(checked, truth)
    assert pytest.approx(0.98) == ADOPTION_BAR
    assert bool(table.loc[("keep", ADDRESS_BACKED), "cleared"])
    assert not bool(table.loc[("correct", ADDRESS_BACKED), "cleared"])
    assert "flag" not in table.index.get_level_values("verdict")
    with pytest.raises(ValueError, match="unique index"):
        audit(checked.set_axis([0] * len(checked)), truth)


def test_audit_of_nothing_but_flags_is_empty() -> None:
    checked = pd.DataFrame({"verdict": ["flag"], "basis": [NO_BASIS], "town_code": [None]})
    assert audit(checked, pd.Series(["A"])).empty


def test_a_typist_only_keep_never_clears(checker: TownChecker) -> None:
    checked = pd.DataFrame(
        {"verdict": ["keep"] * 400, "basis": [NOT_CONTRADICTED] * 400, "town_code": ["A"] * 400}
    )
    assert not bool(audit(checked, pd.Series(["A"] * 400)).iloc[0]["cleared"])


def test_the_shipped_reference_audit_clears_the_address_backed_verdicts() -> None:
    cleared = load_cleared(AUDIT_FILE)
    assert {("keep", ADDRESS_BACKED), ("fill", ADDRESS_BACKED)} <= cleared
    assert all(basis == ADDRESS_BACKED for _, basis in cleared)


def test_check_frame_keeps_row_order_and_empty_frames(checker: TownChecker) -> None:
    frame = pd.DataFrame(
        {"text": [LIPA, "PUROK 2, SAN ISIDRO"], "staff_town": ["", ""]}, index=[5, 5]
    )
    checked = checker.check_frame(frame)
    assert checked["verdict"].tolist() == ["fill", "flag"]
    assert checker.check_frame(frame.iloc[:0]).empty


@pytest.mark.slow
def test_address_backed_verdicts_on_a_development_run(checker: TownChecker) -> None:
    """Address-backed verdicts write the true town at least 98% of the time on a 3,000-case
    run (seed 3); a keep that rests on the typist alone doesn't, which is why triage keeps it
    apart."""
    from ph_address.synth.generator import generate

    cases, _ = generate(3000, seed=3)
    table = audit(checker.check_frame(cases), cases["truth_city_code"])
    for verdict in ("keep", "fill", "correct"):
        assert table.loc[(verdict, ADDRESS_BACKED), "accuracy"] >= 0.98, table
    assert table.loc[("keep", NOT_CONTRADICTED), "accuracy"] < 0.98
