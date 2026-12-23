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
from ph_address.verdicts import ADDRESS_BACKED, NOT_CONTRADICTED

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


def save_audit(table: pd.DataFrame, path: Path = AUDIT_FILE, **provenance: object) -> None:
    rows = []
    for (verdict, basis), row in zip(table.index, table.to_dict("records"), strict=True):
        rows.append(
            {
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
    data = json.loads(path.read_text(encoding="utf-8"))
    return {(row["verdict"], row["basis"]) for row in data["pairs"] if row["cleared"]}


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
