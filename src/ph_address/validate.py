"""Row checks: a filled row's places must fit together.

Whatever rule filled a row, its barangay must lie in its town, its town must be a PSGC town, and
the province beside the town must be the town's own. These checks don't say whether a value is
right, only whether the values can all be true at once, so a run with any problem has a bug. The
test suite holds R1's output on synthetic addresses to zero problems, and `dataset.run` writes
the problems of each row in its `row checks` column.
"""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd

from ph_address.reference.gazetteer import Gazetteer, Town, load_gazetteer


def _in_town(town: Town, barangay_town: str) -> bool:
    """The barangay's parent is the town, or one of its districts (Manila's barangays belong to
    its sub-municipalities, which share the city's code prefix)."""
    if barangay_town == town.code:
        return True
    return town.level == "City" and town.is_ncr and barangay_town[:5] == town.code[:5]


def check_row(
    town_code: object, barangay_code: object, province: object, gaz: Gazetteer | None = None
) -> list[str]:
    """The problems of one row's places; empty when they fit together."""
    gaz = gaz or load_gazetteer()
    problems: list[str] = []
    town = gaz.towns.get(town_code) if isinstance(town_code, str) else None
    if isinstance(town_code, str) and town is None:
        problems.append("town code not in the PSGC")
    if isinstance(barangay_code, str):
        barangay = gaz.barangays.get(barangay_code)
        if barangay is None:
            problems.append("barangay code not in the PSGC")
        elif town is None:
            problems.append("barangay without a town")
        elif not _in_town(town, barangay.town_code):
            problems.append("barangay outside the town")
    written = isinstance(province, str) and bool(province)
    own = (town.province or "Metro Manila") if town is not None else None  # NCR: no province
    if town is not None and written and province != own:
        problems.append("province is not the town's")
    return problems


def check_rows(
    frame: pd.DataFrame,
    *,
    town: str = "pred_city_code",
    barangay: str = "pred_barangay_code",
    province: str = "pred_province",
) -> pd.Series:
    """Each row's problems, joined with "; " (empty when the row's places fit together)."""
    gaz = load_gazetteer()
    columns: Iterable[object] = (
        frame[name] if name in frame else [None] * len(frame)
        for name in (town, barangay, province)
    )
    problems = ["; ".join(check_row(t, b, p, gaz)) for t, b, p in zip(*columns, strict=True)]
    return pd.Series(problems, index=frame.index, dtype=object)
