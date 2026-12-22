"""Triage: route each row by its town verdict, and queue what a person must check.

- `ready`: an address-backed verdict (keep, respell, fill, correct) whose audited accuracy clears
  the adoption bar;
- `not verified`: a keep or respell that rests on the typist alone (the address doesn't
  contradict it, but doesn't settle it either);
- `needs checking`: a flag, or an address-backed verdict whose audited accuracy doesn't clear
  the bar;
- `missing`: no address and nothing typed.

A verdict counts as ready only if the lower 95% Wilson bound of its audited accuracy is at least
the adoption bar of docs/EVALUATION.md (49 / (49 + 1) = 98%): `audit` measures it on rows whose
right action is known (a synthetic run, or a hand-checked sample). The review queue groups the
rows that need checking by their normalized address, so one look settles every row that shares
it.
"""

from __future__ import annotations

import pandas as pd

from ph_address.eval.gate import COST_WRONG
from ph_address.eval.intervals import wilson
from ph_address.normalize import normalize
from ph_address.verdicts import NOT_CONTRADICTED

ADOPTION_BAR = COST_WRONG / (COST_WRONG + 1)  # 98%
GROUPS = ("ready", "not verified", "needs checking", "missing")


def audit(checked: pd.DataFrame, truth: pd.Series, bar: float = ADOPTION_BAR) -> pd.DataFrame:
    """Accuracy of each verdict that writes a town: the share of its rows where the town written
    after the verdict is the true town (from a synthetic run, or a hand-checked sample), with a
    Wilson interval and whether the lower bound clears the bar. Separately by basis, since a keep
    the address backs and one it merely doesn't contradict are different claims. Flags write
    nothing, so they aren't audited."""
    rows = []
    writes = checked[checked["verdict"] != "flag"]
    for (verdict, basis), group in writes.groupby(["verdict", "basis"], sort=True):
        right = int((group["town_code"] == truth.loc[group.index]).sum())
        w = wilson(right, len(group))
        rows.append(
            {
                "verdict": verdict,
                "basis": basis,
                "rows": len(group),
                "accuracy": w.estimate,
                "low": w.low,
                "high": w.high,
                "cleared": w.low >= bar,
            }
        )
    return pd.DataFrame(rows).set_index(["verdict", "basis"])


def triage(
    checked: pd.DataFrame, addresses: pd.Series, typed: pd.Series, cleared: set[tuple[str, str]]
) -> pd.Series:
    """The group of each row, from `verdicts.TownChecker.check_frame` output. `cleared` holds the
    (verdict, basis) pairs whose audited accuracy clears the bar (from `audit`)."""

    groups = []
    for index, verdict, basis in zip(
        checked.index, checked["verdict"], checked["basis"], strict=True
    ):
        address, value = addresses.at[index], typed.at[index]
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
    pick = groups[groups == "needs checking"].index
    normalized = [normalize(text) if isinstance(text, str) else "" for text in addresses.loc[pick]]
    counts = pd.Series(normalized, dtype="object").value_counts()
    return pd.DataFrame({"rows": counts.to_numpy()}, index=pd.Index(counts.index, name="address"))
