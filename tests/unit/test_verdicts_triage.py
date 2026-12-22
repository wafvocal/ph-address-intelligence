"""Value checking and triage: verdicts on typed towns, scored against known right actions."""

import pandas as pd
import pytest

from ph_address.reference.gazetteer import Gazetteer
from ph_address.resolve import Resolver
from ph_address.triage import ADOPTION_BAR, audit, review_queue, triage
from ph_address.verdicts import ADDRESS_BACKED, NOT_CONTRADICTED, TownChecker


@pytest.fixture(scope="module")
def checker(gaz: Gazetteer) -> TownChecker:
    return TownChecker(Resolver(gaz))


@pytest.mark.parametrize(
    ("address", "typed", "verdict", "basis"),
    [
        (
            "123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS",
            "City of Lipa",
            "keep",
            ADDRESS_BACKED,
        ),
        (
            "123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS",
            "LIPA CITY",
            "respell",
            ADDRESS_BACKED,
        ),
        ("123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS", "", "fill", ADDRESS_BACKED),
        (
            "123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS",
            "Tanauan",
            "correct",
            ADDRESS_BACKED,
        ),
        ("123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS", "LIPAA", "correct", ADDRESS_BACKED),
        ("PUROK 2, SAN ISIDRO", "", "flag", "none"),
        ("PUROK 2, SAN ISIDRO", "NOT A TOWN", "flag", "none"),
        ("PUROK 2, SAN ISIDRO", "San Isidro", "flag", "none"),  # several towns share the name
        ("BRGY 5, BATANGAS", "City of Lipa", "keep", NOT_CONTRADICTED),  # province agrees
        ("BRGY 5, BATANGAS", "City of Cebu", "flag", "none"),  # the province contradicts it
        ("TONDO, MANILA", "Tondo I/II", "keep", ADDRESS_BACKED),  # a district names Manila
    ],
)
def test_verdicts(
    checker: TownChecker, address: str, typed: str, verdict: str, basis: str
) -> None:
    found = checker.check(address, typed)
    assert (found.verdict, found.basis) == (verdict, basis)


def test_triage_routes_by_verdict_basis_and_audit() -> None:
    checked = pd.DataFrame(
        {
            "verdict": ["keep", "keep", "flag", "correct", "flag"],
            "basis": [ADDRESS_BACKED, NOT_CONTRADICTED, "none", ADDRESS_BACKED, "none"],
            "town_code": ["1", "2", None, "3", None],
        }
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


def test_audit_scores_the_town_written_and_clears_only_above_the_bar() -> None:
    checked = pd.DataFrame(
        {
            "verdict": ["keep"] * 300 + ["correct"] * 100 + ["flag"] * 5,
            "basis": [ADDRESS_BACKED] * 400 + ["none"] * 5,
            "town_code": ["A"] * 300 + ["B"] * 90 + ["X"] * 10 + [None] * 5,
        }
    )
    truth = pd.Series(["A"] * 300 + ["B"] * 100 + ["C"] * 5)
    table = audit(checked, truth)
    assert pytest.approx(0.98) == ADOPTION_BAR
    assert bool(table.loc[("keep", ADDRESS_BACKED), "cleared"])
    assert not bool(table.loc[("correct", ADDRESS_BACKED), "cleared"])
    assert "flag" not in table.index.get_level_values("verdict")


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
