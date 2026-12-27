"""Excel output: a workbook of tables, a change report between two runs, and the verdict workbook.

- `write_xlsx` writes one sheet per table. A table longer than a sheet holds (1,048,575 rows
  below the header) goes to a CSV file beside the workbook, and its sheet points to it. Every
  text cell is stored as text, so "=HYPERLINK(...)" typed in an address never runs as a
  formula.
- `change_report` compares two runs of the same file row by row (by `record_id`) and counts,
  for each column, the rows whose value changed, with the changed rows themselves.
- `verdict_workbook` turns `ph-address check` output into the file a data team hands over: a
  Summary sheet (rows per group, verdicts per part, groups per province and town), a Ready
  sheet, and a Spot check sheet with the rows that need checking first, then those not
  verified, then those missing, each with the parts to check.

openpyxl is needed (`uv sync --extra io`).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pandas as pd

MAX_SHEET_ROWS = 1_048_575  # an Excel sheet's rows, less the header
MAX_CELL_TEXT = 32_767  # the most characters an Excel cell holds
PRIORITY = {"needs checking": 1, "not verified": 2, "missing": 3}


def _openpyxl() -> Any:
    try:
        import openpyxl  # type: ignore[import-untyped]
    except ImportError as error:  # pragma: no cover - depends on the extra
        raise ImportError("writing Excel needs openpyxl: uv sync --extra io") from error
    return openpyxl


def _cell(sheet: Any, value: object) -> Any:
    from openpyxl.cell import WriteOnlyCell  # type: ignore[import-untyped]
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE  # type: ignore[import-untyped]

    if value is None or (isinstance(value, float) and pd.isna(value)):  # NaN is blank
        return WriteOnlyCell(sheet, value=None)
    if not isinstance(value, (int, float)):
        # control characters an XML sheet can't hold become spaces; Excel holds 32,767 per cell
        value = ILLEGAL_CHARACTERS_RE.sub(" ", str(value))[:MAX_CELL_TEXT]
    cell = WriteOnlyCell(sheet, value=value)
    if isinstance(cell.value, str):
        cell.data_type = "s"  # text stays text, even "=..."
    return cell


def write_xlsx(tables: Mapping[str, pd.DataFrame], path: str | Path) -> list[Path]:
    """One sheet per table, in order; the files written (the workbook and any CSV overflow)."""
    openpyxl = _openpyxl()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    book = openpyxl.Workbook(write_only=True)
    written = [path]
    for name, frame in tables.items():
        sheet = book.create_sheet(title=name[:31])
        if len(frame) > MAX_SHEET_ROWS:
            overflow = path.with_name(f"{path.stem}_{name.replace(' ', '_')}.csv")
            from ph_address.dataset import formula_safe

            formula_safe(frame).to_csv(overflow, index=False, encoding="utf-8-sig")
            written.append(overflow)
            sheet.append([_cell(sheet, f"{len(frame):,} rows: more than a sheet holds.")])
            sheet.append([_cell(sheet, f"See {overflow.name}, next to this workbook.")])
            continue
        sheet.append([_cell(sheet, column) for column in frame.columns])
        for row in frame.itertuples(index=False):
            sheet.append([_cell(sheet, value) for value in row])
    book.save(path)
    return written


def change_report(
    old: pd.DataFrame, new: pd.DataFrame, key: str = "record_id"
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(summary, changes): for each column the two runs share, how many rows changed value, and
    one line per changed cell (record, column, old value, new value). Rows only one run has
    are counted as added or removed."""
    if key not in old or key not in new:
        raise ValueError(f"both runs need the {key!r} column")
    for name, run in (("old", old), ("new", new)):
        if run[key].duplicated().any():
            raise ValueError(f"the {name} run repeats values of {key!r}; pick a unique key")
    columns = [c for c in new.columns if c in old.columns and c != key]
    merged = old[[key, *columns]].merge(
        new[[key, *columns]], on=key, how="outer", suffixes=(" (old)", " (new)"), indicator=True
    )
    both = merged[merged["_merge"] == "both"]
    summary, changes = [], []
    for column in columns:
        before = both[f"{column} (old)"].astype("string").fillna("")
        after = both[f"{column} (new)"].astype("string").fillna("")
        changed = before != after
        summary.append({"column": column, "rows changed": int(changed.sum())})
        for record, a, b in zip(
            both.loc[changed, key], before[changed], after[changed], strict=True
        ):
            changes.append({key: record, "column": column, "old": a, "new": b})
    summary.append(
        {"column": "(rows added)", "rows changed": int((merged["_merge"] == "right_only").sum())}
    )
    summary.append(
        {"column": "(rows removed)", "rows changed": int((merged["_merge"] == "left_only").sum())}
    )
    return pd.DataFrame(summary), pd.DataFrame(changes, columns=[key, "column", "old", "new"])


def _parts(checked: pd.DataFrame) -> list[str]:
    return [c.removesuffix(" group") for c in checked.columns if c.endswith(" group")]


def verdict_workbook(
    checked: pd.DataFrame, rows: pd.DataFrame, path: str | Path, gazetteer: Any | None = None
) -> list[Path]:
    """The verdict workbook of a `ph-address check` run in per-part mode: `checked` its output,
    `rows` the input rows (same order). Writes Summary, By place, Ready and Spot check sheets."""
    from ph_address.reference.gazetteer import load_gazetteer

    gaz = gazetteer or load_gazetteer()
    extra = checked.reset_index(drop=True)
    extra.columns = [f"{c} (check)" if c in rows.columns else c for c in extra.columns]
    table = pd.concat([rows.reset_index(drop=True), extra], axis=1)
    parts = _parts(checked)

    def town_name(code: object) -> str:
        return gaz.towns[code].name if isinstance(code, str) and code in gaz.towns else ""

    table["town (result)"] = table.get("town value", pd.Series(dtype=object)).map(town_name)
    if "province value" in table:
        table["province (result)"] = table["province value"].fillna("")
    groups = (
        table["group"]
        .value_counts()
        .reindex(["ready", "not verified", "needs checking", "missing"], fill_value=0)
    )
    summary = [{"what": "rows", "value": f"{len(table):,}"}]
    summary += [
        {"what": f"rows {group}", "value": f"{n:,} ({n / max(len(table), 1):.1%})"}
        for group, n in groups.items()
    ]
    for part in parts:
        counts = table[f"{part} verdict"].value_counts()
        summary += [
            {"what": f"{part}: {verdict}", "value": f"{n:,}"} for verdict, n in counts.items()
        ]
    by_place = (
        table.assign(province=table.get("province (result)", ""), town=table["town (result)"])
        .groupby(["province", "town"], dropna=False)["group"]
        .value_counts()
        .unstack(fill_value=0)
        .reset_index()
    )
    by_place["rows"] = by_place.drop(columns=["province", "town"]).sum(axis=1)
    by_place = by_place.sort_values("rows", ascending=False)

    def to_check(row: pd.Series) -> str:
        return "; ".join(
            f"{part}: {row[f'{part} verdict']} ({row[f'{part} basis']})"
            for part in parts
            if row[f"{part} group"] not in ("ready", "missing")
        )

    ready = table[table["group"] == "ready"]
    spot = table[table["group"] != "ready"].copy()
    spot.insert(0, "check priority", spot["group"].map(PRIORITY))
    spot.insert(1, "parts to check", spot.apply(to_check, axis=1) if len(spot) else [])
    address = rows.columns[0] if "text" not in rows else "text"
    spot = spot.sort_values(["check priority", address])
    return write_xlsx(
        {
            "Summary": pd.DataFrame(summary),
            "By place": by_place,
            "Ready": ready,
            "Spot check": spot,
        },
        path,
    )
