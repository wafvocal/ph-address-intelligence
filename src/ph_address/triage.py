"""Triage: route each row by its town verdict, and queue what a person must check.

- `ready`: an address-backed verdict (keep, respell, fill, correct) whose audited accuracy
  clears the adoption bar;
- `not verified`: a keep or respell that rests on the typist alone (the address doesn't
  contradict it, but doesn't settle it either). It is never ready, whatever its audit says: a
  synthetic audit only restates the generator's assumed mix of typing errors;
- `needs checking`: a flag, or an address-backed verdict whose audited accuracy doesn't clear
  the bar;
- `missing`: no address and nothing typed.

Readiness comes from a reference audit, never from the file being triaged: `audit` measures
each (verdict, basis) on rows whose true town is known (development seeds, `make
audit-verdicts`, or a hand-checked sample), and `ph_address/data/verdict_audit.json` records which
cleared. A pair clears when the lower bound of its accuracy is at least the adoption bar of
docs/EVALUATION.md (49 / (49 + 1) = 98%), at a confidence level adjusted (Bonferroni) for the
number of pairs tested at once. A verdict is scored by whether the town written after it is
the true town; whether it was the right *kind* of verdict (keep against respell) is reported
apart, against the generator's expected actions, since those labels are only a guide.
"""

from __future__ import annotations

import json
from pathlib import Path
from statistics import NormalDist

import pandas as pd

from ph_address.eval.gate import COST_WRONG
from ph_address.eval.intervals import wilson
from ph_address.normalize import normalize
from ph_address.verdicts import (
    ADDRESS_BACKED,
    NOT_CHECKED,
    NOT_CONTRADICTED,
    PARTS,
    SAME_ADDRESS,
)

ADOPTION_BAR = COST_WRONG / (COST_WRONG + 1)  # 98%
GROUPS = ("ready", "not verified", "needs checking", "missing")
AUDIT_FILE = Path(__file__).parent / "data" / "verdict_audit.json"  # shipped with the package


def _unique(index: pd.Index) -> None:
    if not index.is_unique:
        raise ValueError("rows must have a unique index; reset it first")


def audit(checked: pd.DataFrame, truth: pd.Series, bar: float = ADOPTION_BAR) -> pd.DataFrame:
    """Accuracy of each (verdict, basis) that writes a town: the share of its rows where the town
    written is the true town, with a Wilson interval at a Bonferroni-adjusted level for the
    number of pairs, and whether its lower bound clears the bar. Flags write nothing and aren't
    audited; an empty or all-flag input gives an empty table."""
    _unique(checked.index)
    columns = ["verdict", "basis", "rows", "accuracy", "low", "high", "cleared"]
    writes = checked[checked["verdict"] != "flag"]
    if writes.empty:
        return pd.DataFrame(columns=columns).set_index(["verdict", "basis"])
    pairs = writes.groupby(["verdict", "basis"], sort=True)
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * pairs.ngroups))
    truth = truth.reindex(checked.index)
    rows = []
    for (verdict, basis), group in pairs:
        right = int((group["town_code"] == truth.loc[group.index]).sum())
        w = wilson(right, len(group), z=z)
        rows.append(
            {
                "verdict": verdict,
                "basis": basis,
                "rows": len(group),
                "accuracy": w.estimate,
                "low": w.low,
                "high": w.high,
                "cleared": bool(basis == ADDRESS_BACKED and w.low >= bar),
            }
        )
    return pd.DataFrame(rows, columns=columns).set_index(["verdict", "basis"])


def _same(written: object, true: object) -> bool:
    """A written value against the true one; a blank against a blank (Metro Manila's province)
    is right."""

    def plain(value: object) -> object:
        return None if value is None or value == "" or pd.isna(value) else value

    return plain(written) == plain(true)


def audit_parts(
    checked: pd.DataFrame, truth: dict[str, pd.Series], bar: float = ADOPTION_BAR
) -> pd.DataFrame:
    """`audit` for every part of `verdicts.RecordChecker.check_frame` output: the accuracy of
    each (part, verdict, basis) that writes a value, against `truth[part]` (true codes for the
    town and barangay, the true province's name), at one Bonferroni level for all pairs."""
    _unique(checked.index)
    columns = ["part", "verdict", "basis", "rows", "accuracy", "low", "high", "cleared"]
    groups = []
    for part in PARTS:
        if part not in truth:
            continue
        frame = checked[[f"{part} verdict", f"{part} basis", f"{part} value"]]
        frame = frame[frame[f"{part} verdict"] != "flag"]
        for (verdict, basis), group in frame.groupby([f"{part} verdict", f"{part} basis"]):
            true = truth[part].reindex(group.index)
            right = sum(_same(w, t) for w, t in zip(group[f"{part} value"], true, strict=True))
            groups.append((part, verdict, basis, right, len(group)))
    if not groups:
        return pd.DataFrame(columns=columns).set_index(["part", "verdict", "basis"])
    z = NormalDist().inv_cdf(1 - 0.05 / (2 * len(groups)))
    rows = []
    for part, verdict, basis, right, n in groups:
        w = wilson(right, n, z=z)
        rows.append(
            {
                "part": part,
                "verdict": verdict,
                "basis": basis,
                "rows": n,
                "accuracy": w.estimate,
                "low": w.low,
                "high": w.high,
                "cleared": bool(basis == ADDRESS_BACKED and w.low >= bar),
            }
        )
    return pd.DataFrame(rows, columns=columns).set_index(["part", "verdict", "basis"])


def save_audit(table: pd.DataFrame, path: Path = AUDIT_FILE, **provenance: object) -> None:
    """Writes an `audit` (town only) or `audit_parts` table."""
    rows = []
    for index, row in zip(table.index, table.to_dict("records"), strict=True):
        part, verdict, basis = index if len(index) == 3 else ("town", *index)
        rows.append(
            {
                "part": str(part),
                "verdict": str(verdict),
                "basis": str(basis),
                "rows": int(row["rows"]),
                "accuracy": float(row["accuracy"]),
                "low": float(row["low"]),
                "high": float(row["high"]),
                "cleared": bool(row["cleared"]),
            }
        )
    path.write_text(
        json.dumps({"provenance": provenance, "pairs": rows}, indent=2) + "\n", encoding="utf-8"
    )


def load_cleared(path: Path = AUDIT_FILE) -> set[tuple[str, str]]:
    """The town's cleared (verdict, basis) pairs."""
    return {
        (verdict, basis) for part, verdict, basis in load_cleared_parts(path) if part == "town"
    }


def load_cleared_parts(path: Path = AUDIT_FILE) -> set[tuple[str, str, str]]:
    """Every cleared (part, verdict, basis); an audit written before parts were checked is the
    town's."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        (row.get("part", "town"), row["verdict"], row["basis"])
        for row in data["pairs"]
        if row["cleared"]
    }


def triage(
    checked: pd.DataFrame, addresses: pd.Series, typed: pd.Series, cleared: set[tuple[str, str]]
) -> pd.Series:
    """The group of each row, from `verdicts.TownChecker.check_frame` output, aligned by
    position. `cleared` holds the (verdict, basis) pairs a reference audit cleared."""
    if not (len(checked) == len(addresses) == len(typed)):
        raise ValueError("checked, addresses and typed must have one entry per row")
    groups = []
    for verdict, basis, address, value in zip(
        checked["verdict"], checked["basis"], addresses, typed, strict=True
    ):
        if not (isinstance(address, str) and address.strip()) and not (
            isinstance(value, str) and value.strip()
        ):
            groups.append("missing")
        elif basis == NOT_CONTRADICTED:
            groups.append("not verified")
        elif verdict == "flag" or (verdict, basis) not in cleared:
            groups.append("needs checking")
        else:
            groups.append("ready")
    return pd.Series(groups, index=checked.index, name="group")


ORDER = ("needs checking", "not verified", "ready")  # worst first


def _part_group(  # noqa: PLR0917
    part: str,
    verdict: str,
    basis: str,
    typed: bool,
    cleared: set[tuple[str, str, str]],
    consistent_ready: bool = False,
) -> str:
    if basis == NOT_CONTRADICTED and consistent_ready:
        return "ready"  # the owner's private policy, opt-in only
    if basis in (NOT_CONTRADICTED, NOT_CHECKED, SAME_ADDRESS):
        return "not verified"
    if verdict == "flag":
        # a blank barangay or province that nothing settles is a blank, not a problem
        return "missing" if part != "town" and not typed else "needs checking"
    return "ready" if (part, verdict, basis) in cleared else "needs checking"


def triage_parts(
    checked: pd.DataFrame,
    addresses: pd.Series,
    typed: dict[str, pd.Series],
    cleared: set[tuple[str, str, str]],
    *,
    consistent_ready: bool = False,
) -> pd.DataFrame:
    """Each part's group and the row's: the worst group among its parts (needs checking, then
    not verified, then ready), leaving out parts that are blank on purpose, which `blank parts`
    lists. A row whose parts are all blank, or with no address and nothing typed, is missing.
    `checked` is `verdicts.RecordChecker.check_frame` output; `typed` maps a part to its typed
    column, aligned by position. `consistent_ready` calls a "not contradicted" keep ready, a
    policy some teams choose; off by default, since such a keep rests on the typist alone."""
    n = len(checked)
    if len(addresses) != n or any(len(column) != n for column in typed.values()):
        raise ValueError("checked, addresses and typed columns must have one entry per row")

    def filled(value: object) -> bool:
        return isinstance(value, str) and bool(value.strip())

    columns: dict[str, list[str]] = {f"{part} group": [] for part in PARTS}
    rows, blanks = [], []
    for i in range(n):
        typed_here = {
            part: filled(typed[part].iloc[i]) if part in typed else False for part in PARTS
        }
        groups = {
            part: _part_group(
                part,
                checked[f"{part} verdict"].iloc[i],
                checked[f"{part} basis"].iloc[i],
                typed_here[part],
                cleared,
                consistent_ready,
            )
            for part in PARTS
        }
        for part in PARTS:
            columns[f"{part} group"].append(groups[part])
        present = [g for g in groups.values() if g != "missing"]
        if not filled(addresses.iloc[i]) and not any(typed_here.values()):
            rows.append("missing")
        else:
            rows.append(next((g for g in ORDER if g in present), "missing"))
        blanks.append(", ".join(part for part, g in groups.items() if g == "missing"))
    return pd.DataFrame({**columns, "group": rows, "blank parts": blanks}, index=checked.index)


def review_queue(groups: pd.Series, addresses: pd.Series) -> pd.DataFrame:
    """One line per distinct address among the rows that need checking, most rows first."""
    pick = [
        address
        for group, address in zip(groups, addresses, strict=True)
        if group == "needs checking"
    ]
    normalized = [normalize(text) if isinstance(text, str) else "" for text in pick]
    counts = pd.Series(normalized, dtype="object").value_counts()
    return pd.DataFrame({"rows": counts.to_numpy()}, index=pd.Index(counts.index, name="address"))
